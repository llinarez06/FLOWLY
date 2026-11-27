"""Interpretación del texto OCR de cédula de identidad y RIF venezolanos.

Dominio puro (sin BD ni Tesseract): recibe texto y devuelve tipo de documento,
número y fecha de vencimiento con un nivel de confianza.

Estrategia para la fecha de vencimiento:
1. ``alta``: fecha que aparece tras una etiqueta de vencimiento
   ("F. VENCIMIENTO", "FECHA DE VENCIMIENTO", "VENCE", "VÁLIDO HASTA").
2. ``media``: documento reconocido pero sin etiqueta legible; se toma la fecha
   más tardía (en cédula y RIF la de vencimiento siempre es la última).
3. ``baja``: documento no reconocido; misma heurística, requiere revisión humana.

Formatos soportados: DD/MM/AAAA, DD-MM-AA, DD.MM.AAAA, MM/AAAA (se toma el
último día del mes) y "15 de marzo de 2027". Corrige confusiones típicas de
OCR dentro de las fechas (O→0, I/l→1, S→5, B→8).
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

MONTHS = {
    "ENERO": 1,
    "FEBRERO": 2,
    "MARZO": 3,
    "ABRIL": 4,
    "MAYO": 5,
    "JUNIO": 6,
    "JULIO": 7,
    "AGOSTO": 8,
    "SEPTIEMBRE": 9,
    "SETIEMBRE": 9,
    "OCTUBRE": 10,
    "NOVIEMBRE": 11,
    "DICIEMBRE": 12,
}

_EXPIRY_LABEL = re.compile(
    r"(F(?:ECHA)?\s*\.?\s*(?:DE\s*)?VENC\w*|VENCE\w*|VALID[OA]\s+HASTA|EXPIRA\w*|VTO\.?)"
)
_ISSUE_LABEL = re.compile(
    r"(F(?:ECHA)?\s*\.?\s*(?:DE\s*)?EXPEDICI\w*|\b[AE]?X?PEDICI\w*|EMISI\w*|INSCRIPCI\w*)"
)

_DATE_DMY = re.compile(r"\b([0-3]?\d)\s*[/\-.]\s*([01]?\d)\s*[/\-.]\s*((?:19|20)?\d{2})\b")
_DATE_MY = re.compile(r"(?<![\d/\-.])([01]?\d)\s*[/\-.]\s*((?:19|20)\d{2})\b")
_DATE_WORDS = re.compile(
    r"\b([0-3]?\d)\s+DE\s+(" + "|".join(MONTHS) + r")\s+(?:DE|DEL)\s+((?:19|20)\d{2})\b"
)

_CEDULA_NUM = re.compile(r"\b([VE])\s*[-.:]?\s*(\d{1,2})[.\s]?(\d{3})[.\s]?(\d{3})\b")
_RIF_NUM = re.compile(r"\b([VEJPGC])\s*[-.]?\s*(\d{8})\s*[-.]?\s*(\d)\b")

_OCR_DIGIT_FIX = str.maketrans(
    {"O": "0", "D": "0", "Q": "0", "I": "1", "L": "1", "|": "1", "S": "5", "B": "8", "Z": "2"}
)


@dataclass(slots=True)
class IdDocumentResult:
    tipo: str  # cedula | rif | desconocido
    numero: str | None = None
    fecha_vencimiento: date | None = None
    fecha_expedicion: date | None = None
    confianza: str = "baja"  # alta | media | baja
    fechas_detectadas: list[date] = field(default_factory=list)
    advertencias: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key in ("fecha_vencimiento", "fecha_expedicion"):
            value = data[key]
            data[key] = value.isoformat() if value else None
        data["fechas_detectadas"] = [d.isoformat() for d in self.fechas_detectadas]
        return data


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[ \t]+", " ", text.upper())


def _fix_date_tokens(text: str) -> str:
    """Corrige letras confundidas por dígitos solo en tokens con forma de fecha."""

    def _fix(match: re.Match[str]) -> str:
        return match.group(0).translate(_OCR_DIGIT_FIX)

    return re.sub(
        r"\b[0-9OILSBDQZ|]{1,2}[/\-.][0-9OILSBDQZ|]{1,4}(?:[/\-.][0-9OILSBDQZ|]{2,4})?\b",
        _fix,
        text,
    )


def _year(raw: str) -> int:
    y = int(raw)
    if y < 100:
        y += 2000 if y < 70 else 1900
    return y


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _dates_in(text: str) -> list[tuple[int, date]]:
    """(posición, fecha) de todas las fechas reconocibles del texto."""
    found: list[tuple[int, date]] = []
    taken: list[tuple[int, int]] = []

    def _free(start: int, end: int) -> bool:
        return all(end <= s or start >= e for s, e in taken)

    for m in _DATE_WORDS.finditer(text):
        d = _safe_date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
        if d:
            found.append((m.start(), d))
            taken.append(m.span())
    for m in _DATE_DMY.finditer(text):
        if not _free(*m.span()):
            continue
        d = _safe_date(_year(m.group(3)), int(m.group(2)), int(m.group(1)))
        if d:
            found.append((m.start(), d))
            taken.append(m.span())
    for m in _DATE_MY.finditer(text):
        if not _free(*m.span()):
            continue
        month, year = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            last = calendar.monthrange(year, month)[1]
            found.append((m.start(), date(year, month, last)))
            taken.append(m.span())
    return sorted(found)


def _date_near_label(
    text: str,
    label: re.Pattern[str],
    dates: list[tuple[int, date]],
    *,
    prefer_before: str = "last",
) -> date | None:
    """Busca la fecha asociada a una etiqueta (primero después; si no hay, justo encima).

    En el RIF las fechas van después de la etiqueta («FECHA DE VENCIMIENTO: 02/02/2029»);
    en la cédula venezolana impresa las fechas aparecen en la línea encima de la etiqueta
    («18-10-19  10-2029» sobre «F. EXPEDICION  F. VENCIMIENTO»).
    """
    for m in label.finditer(text):
        for pos, d in dates:
            if m.end() <= pos <= m.end() + 60:
                return d
    for m in label.finditer(text):
        same_line_start = text.rfind("\n", 0, m.start()) + 1
        before = [d for pos, d in dates if max(same_line_start, m.start() - 60) <= pos < m.start()]
        if not before:
            above = text[:same_line_start].rstrip("\r\n")
            prev_line_start = above.rfind("\n") + 1
            before = [d for pos, d in dates if prev_line_start <= pos < len(above)]
        if before:
            return before[0] if prefer_before == "first" else before[-1]
    return None


def detect_type(text: str) -> str:
    if "INFORMACION FISCAL" in text or "REGISTRO UNICO" in text or "SENIAT" in text:
        return "rif"
    if "CEDULA" in text and "IDENTIDAD" in text:
        return "cedula"
    if re.search(r"\bRIF\b", text) and _RIF_NUM.search(text):
        return "rif"
    if "VENEZOLAN" in text and _CEDULA_NUM.search(text):
        return "cedula"
    return "desconocido"


def parse_id_document(raw_text: str, *, today: date | None = None) -> IdDocumentResult:
    text = _fix_date_tokens(normalize(raw_text))
    tipo = detect_type(text)
    result = IdDocumentResult(tipo=tipo)

    if tipo == "rif":
        m = _RIF_NUM.search(text)
        if m:
            result.numero = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    elif tipo == "cedula":
        m = _CEDULA_NUM.search(text)
        if m:
            digits = f"{m.group(2)}{m.group(3)}{m.group(4)}"
            result.numero = f"{m.group(1)}-{int(digits):,}".replace(",", ".")
    else:
        m_rif = _RIF_NUM.search(text)
        if m_rif:
            result.numero = f"{m_rif.group(1)}-{m_rif.group(2)}-{m_rif.group(3)}"

    dates = _dates_in(text)
    result.fechas_detectadas = sorted({d for _, d in dates})
    result.fecha_expedicion = _date_near_label(text, _ISSUE_LABEL, dates, prefer_before="first")

    labelled = _date_near_label(text, _EXPIRY_LABEL, dates, prefer_before="last")
    if labelled:
        result.fecha_vencimiento = labelled
        result.confianza = "alta" if tipo != "desconocido" else "media"
    elif dates:
        result.fecha_vencimiento = max(d for _, d in dates)
        result.confianza = "media" if tipo != "desconocido" else "baja"
        result.advertencias.append(
            "No se encontró la etiqueta de vencimiento; se tomó la fecha más reciente"
        )
    else:
        result.advertencias.append("No se detectó ninguna fecha en el documento")

    if result.numero is None and tipo != "desconocido":
        result.advertencias.append("No se pudo leer el número del documento")
    if (
        result.fecha_vencimiento
        and result.fecha_expedicion
        and result.fecha_vencimiento <= result.fecha_expedicion
    ):
        result.advertencias.append("La fecha de vencimiento es anterior a la de expedición")
        result.confianza = "baja"
    ref = today or date.today()
    if result.fecha_vencimiento and result.fecha_vencimiento < ref:
        result.advertencias.append("El documento está vencido")
    return result
