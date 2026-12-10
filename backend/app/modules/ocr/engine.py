"""Extracción de texto con Tesseract (local), pypdfium2 para PDF y respaldo Gemini Vision.

- PDF con capa de texto (p. ej. el RIF descargado del SENIAT): se usa el
  texto digital, más rápido y exacto que el OCR.
- PDF escaneado o imagen:
  1. Se valida y acota tamaño/píxeles (protección anti-OOM / CWE-400).
  2. Se intenta OCR local con Tesseract (on-premise).
  3. Si Tesseract no está instalado en el servidor (p. ej. PaaS Python como
     Seenode sin paquetes apt) y ``GEMINI_API_KEY`` está configurado, se usa
     Gemini Vision como respaldo automático.
"""

from __future__ import annotations

import base64
import io
from functools import lru_cache
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import log

# Límites de seguridad anti-OOM / bomba de descompresión (SEC-01).
MAX_IMAGE_PIXELS = 20_000_000  # 20 MP máximo tanto en entrada como tras escalado
MAX_IMAGE_SIDE_PX = 4_000
MAX_UPSCALE_FACTOR = 2.5
MAX_ASPECT_RATIO = 20.0

_GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
_GEMINI_OCR_PROMPT = (
    "Transcribe literalmente todo el texto visible en esta imagen de documento "
    "(cédula de identidad, RIF, constancia o factura). Conserva exactamente los "
    "números de documento, prefijos (V-, E-, J-, G-), nombres y todas las fechas "
    "(expedición, vencimiento, emisión) tal como aparecen. Devuelve únicamente el "
    "texto transcrito, sin explicaciones ni formato Markdown."
)


class OcrUnavailableError(Exception):
    """Tesseract o sus dependencias no están instalados."""


@lru_cache
def _languages() -> str:
    try:
        import pytesseract
    except ImportError as exc:  # imagen sin reconstruir tras agregar el OCR
        raise OcrUnavailableError(
            "OCR no instalado: reconstruya el backend (docker compose up --build)"
        ) from exc

    if settings.TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
    try:
        available = set(pytesseract.get_languages(config=""))
    except Exception as exc:  # pragma: no cover - depende del sistema
        raise OcrUnavailableError(f"Tesseract no disponible: {exc}") from exc
    wanted = [lang for lang in settings.OCR_LANG.split("+") if lang in available]
    if not wanted:
        log.warning("ocr.lang_missing", wanted=settings.OCR_LANG, available=sorted(available))
        wanted = ["eng"] if "eng" in available else sorted(available)[:1]
    return "+".join(wanted)


def _validate_dimensions(width: int, height: int) -> None:
    if width <= 0 or height <= 0:
        raise ValueError("Dimensiones de imagen inválidas para OCR")
    if width * height > MAX_IMAGE_PIXELS:
        raise ValueError("La imagen excede el límite seguro de píxeles para OCR")
    ratio = max(width, height) / max(1, min(width, height))
    if ratio > MAX_ASPECT_RATIO:
        raise ValueError("Proporción de imagen inválida para OCR")


def _safe_target_size(width: int, height: int) -> tuple[int, int]:
    """Calcula un tamaño objetivo acotado para mejorar OCR sin riesgo de OOM."""
    _validate_dimensions(width, height)
    if width >= 1600:
        if max(width, height) <= MAX_IMAGE_SIDE_PX:
            return width, height
        down = MAX_IMAGE_SIDE_PX / max(width, height)
        return max(1, int(width * down)), max(1, int(height * down))

    factor = min(MAX_UPSCALE_FACTOR, 1600.0 / width)
    max_side = max(width, height)
    if max_side * factor > MAX_IMAGE_SIDE_PX:
        factor = min(factor, MAX_IMAGE_SIDE_PX / max_side)
    area = width * height
    if area * factor * factor > MAX_IMAGE_PIXELS:
        factor = min(factor, (MAX_IMAGE_PIXELS / area) ** 0.5)
    factor = max(1.0, factor)
    new_w = max(1, int(width * factor))
    new_h = max(1, int(height * factor))
    if new_w * new_h > MAX_IMAGE_PIXELS:
        raise ValueError("La imagen excede el límite seguro de memoria para OCR")
    return new_w, new_h


def _extract_gemini_text(data: dict[str, Any]) -> str:
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ""
    first = candidates[0]
    if not isinstance(first, dict):
        return ""
    content = first.get("content")
    if not isinstance(content, dict):
        return ""
    parts = content.get("parts")
    if not isinstance(parts, list):
        return ""
    chunks: list[str] = []
    for part in parts:
        if not isinstance(part, dict) or part.get("thought") is True:
            continue
        txt = part.get("text")
        if isinstance(txt, str) and txt.strip():
            chunks.append(txt.strip())
    return "\n".join(chunks).strip()


def _ocr_image_gemini(image: object) -> str:
    """Respaldo OCR con Gemini Vision cuando Tesseract no está disponible en el servidor."""
    from PIL import Image, ImageOps

    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key:
        raise OcrUnavailableError(
            "El motor OCR local (Tesseract) no está instalado en este servidor. "
            "Configure GEMINI_API_KEY en Entornos o despliegue con Docker para leer imágenes."
        )
    assert isinstance(image, Image.Image)
    img = ImageOps.exif_transpose(image) or image
    if img.mode != "RGB":
        img = img.convert("RGB")
    img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    model = settings.GEMINI_MODEL.strip() or "gemini-2.5-flash-lite"
    url = f"{_GEMINI_API_BASE}/{model}:generateContent"
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": _GEMINI_OCR_PROMPT},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
                ],
            }
        ],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 900},
    }
    try:
        resp = httpx.post(
            url,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=float(settings.GEMINI_TIMEOUT_SECONDS),
        )
    except httpx.TimeoutException as exc:
        raise RuntimeError("El servicio de lectura OCR (IA) tardó demasiado") from exc
    except httpx.HTTPError as exc:
        log.warning("ocr.gemini_network_error", error=str(exc))
        raise OcrUnavailableError(
            "No se pudo conectar con el servicio de lectura OCR (Gemini)."
        ) from exc

    if resp.status_code != 200:
        log.warning("ocr.gemini_http_error", status=resp.status_code, body=resp.text[:300])
        raise OcrUnavailableError(
            f"El servicio OCR (Gemini) devolvió error {resp.status_code}. "
            "Verifique GEMINI_API_KEY y GEMINI_MODEL en el servidor."
        )
    return _extract_gemini_text(resp.json())


def _ocr_image(image: object) -> tuple[str, str]:
    """Ejecuta OCR sobre una imagen PIL. Devuelve ``(texto, metodo)``."""
    import pytesseract
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    assert isinstance(image, Image.Image)
    _validate_dimensions(image.width, image.height)

    try:
        langs = _languages()
    except OcrUnavailableError:
        log.info("ocr.tesseract_missing_using_gemini_fallback")
        return _ocr_image_gemini(image), "ocr_ia"

    img = ImageOps.exif_transpose(image) or image
    img = img.convert("L")
    target_w, target_h = _safe_target_size(img.width, img.height)
    if (target_w, target_h) != (img.width, img.height):
        img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    img = ImageOps.autocontrast(img, cutoff=1)
    try:
        text: str = pytesseract.image_to_string(
            img, lang=langs, config="--oem 1 --psm 3", timeout=settings.OCR_TIMEOUT_SECONDS
        )
    except pytesseract.TesseractNotFoundError:
        log.info("ocr.tesseract_not_found_using_gemini_fallback")
        return _ocr_image_gemini(image), "ocr_ia"
    return text, "ocr"


def _safe_pdf_scale(width_pt: float, height_pt: float) -> float:
    if width_pt <= 0 or height_pt <= 0:
        raise ValueError("Página PDF con dimensiones inválidas para OCR")
    ratio = max(width_pt, height_pt) / max(1.0, min(width_pt, height_pt))
    if ratio > MAX_ASPECT_RATIO:
        raise ValueError("Página PDF con proporción inválida para OCR")
    scale = 300.0 / 72.0
    max_pt = max(width_pt, height_pt)
    if max_pt * scale > MAX_IMAGE_SIDE_PX:
        scale = min(scale, MAX_IMAGE_SIDE_PX / max_pt)
    area_pt = width_pt * height_pt
    if area_pt * scale * scale > MAX_IMAGE_PIXELS:
        scale = min(scale, (MAX_IMAGE_PIXELS / area_pt) ** 0.5)
    if scale <= 0:
        raise ValueError("Página PDF excede el tamaño seguro permitido para OCR")
    return scale


def extract_text(data: bytes, mime_type: str) -> tuple[str, str]:
    """Devuelve (texto, método). Método: ``pdf_texto`` | ``ocr`` | ``ocr_ia``."""
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover
        raise OcrUnavailableError(
            "OCR no instalado: reconstruya el backend (docker compose up --build)"
        ) from exc

    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

    if mime_type == "application/pdf":
        try:
            import pypdfium2 as pdfium
        except ImportError as exc:
            raise OcrUnavailableError(
                "OCR no instalado: reconstruya el backend (docker compose up --build)"
            ) from exc

        pdf = pdfium.PdfDocument(data)
        try:
            pages = min(len(pdf), settings.OCR_MAX_PAGES)
            digital = "\n".join(pdf[i].get_textpage().get_text_range() for i in range(pages))
            if len(digital.strip()) >= 40:
                return digital, "pdf_texto"
            texts = []
            method_used = "ocr"
            for i in range(pages):
                page = pdf[i]
                w_pt, h_pt = page.get_size()
                scale = _safe_pdf_scale(float(w_pt), float(h_pt))
                bitmap = page.render(scale=scale)
                page_text, method_used = _ocr_image(bitmap.to_pil())
                texts.append(page_text)
            return "\n".join(texts), method_used
        finally:
            pdf.close()

    if mime_type.startswith("image/"):
        try:
            with Image.open(io.BytesIO(data)) as img:
                _validate_dimensions(img.width, img.height)
                frames = []
                method_used = "ocr"
                for index in range(min(getattr(img, "n_frames", 1), settings.OCR_MAX_PAGES)):
                    img.seek(index)
                    frame_text, method_used = _ocr_image(img.copy())
                    frames.append(frame_text)
        except Image.DecompressionBombError as exc:
            raise ValueError("La imagen excede el tamaño seguro permitido para OCR") from exc
        return "\n".join(frames), method_used

    raise ValueError("Tipo de archivo no soportado para OCR (use PDF o imagen)")
