"""Generadores ligeros y sin dependencias externas para Excel (.xlsx) y PDF tabular.

- ``build_xlsx`` produce libros OOXML (.xlsx) válidos multi-hoja con estilos
  corporativos (encabezado teal, filas cebradas, totales en negrita, celdas
  numéricas reales y protección contra inyección de fórmulas en celdas de texto).
- ``build_tabular_pdf`` produce documentos PDF 1.4 multipágina en A4 horizontal
  (o vertical) con encabezado Flowly, cabeceras repetidas por página y pie con
  numeración de página.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from app.core.csv_security import sanitize_csv_cell


@dataclass(slots=True)
class ExportSheet:
    name: str
    headers: list[str]
    rows: list[list[Any]]
    subtitle: str = ""
    numeric_cols: set[int] = field(default_factory=set)


# ---------------------------------------------------------------------------
# Helpers compartidos
# ---------------------------------------------------------------------------
_SHEET_INVALID_RE = re.compile(r"[\[\]:*?/\\]")


def _clean_sheet_name(name: str, used: set[str]) -> str:
    base = _SHEET_INVALID_RE.sub(" ", name).strip()[:31] or "Hoja"
    candidate = base
    idx = 2
    while candidate.lower() in used:
        suffix = f" ({idx})"
        candidate = f"{base[: 31 - len(suffix)]}{suffix}"
        idx += 1
    used.add(candidate.lower())
    return candidate


def _col_letter(idx: int) -> str:
    """Convierte índice 0-based (0 -> A, 25 -> Z, 26 -> AA)."""
    n = idx + 1
    chars: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(65 + rem))
    return "".join(reversed(chars))


def _format_cell_text(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "Sí" if val else "No"
    if isinstance(val, Decimal):
        return f"{val:,.2f}"
    if isinstance(val, float):
        return f"{val:,.2f}"
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    return str(val)


def _as_excel_number(val: Any) -> str | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float, Decimal)):
        return str(val)
    return None


def safe_filename(name: str, ext: str) -> str:
    clean = "".join(ch for ch in name if ch.isalnum() or ch in "-_ ").strip()
    clean = re.sub(r"\s+", "_", clean) or "reporte"
    return f"{clean[:80]}.{ext}"


# ---------------------------------------------------------------------------
# Generador nativo OOXML (.xlsx)
# ---------------------------------------------------------------------------
_XLSX_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="4">
    <font><sz val="10"/><color rgb="FF0F172A"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
    <font><b/><sz val="12"/><color rgb="FF0F766E"/><name val="Calibri"/></font>
    <font><i/><sz val="9"/><color rgb="FF475569"/><name val="Calibri"/></font>
  </fonts>
  <fills count="4">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill>
      <patternFill patternType="solid">
        <fgColor rgb="FF0F766E"/><bgColor indexed="64"/>
      </patternFill>
    </fill>
    <fill>
      <patternFill patternType="solid">
        <fgColor rgb="FFF8FAFC"/><bgColor indexed="64"/>
      </patternFill>
    </fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFE2E8F0"/></left>
      <right style="thin"><color rgb="FFE2E8F0"/></right>
      <top style="thin"><color rgb="FFE2E8F0"/></top>
      <bottom style="thin"><color rgb="FFE2E8F0"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="6">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0"
        applyFont="1" applyFill="1" applyAlignment="1">
      <alignment vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>
    <xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFill="1"/>
    <xf numFmtId="4" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1"/>
    <xf numFmtId="4" fontId="0" fillId="3" borderId="1" xfId="0"
        applyNumberFormat="1" applyFill="1"/>
  </cellXfs>
</styleSheet>"""


def _render_worksheet_xml(sheet: ExportSheet, title: str) -> str:
    col_count = max(len(sheet.headers), 1)
    widths = [max(len(str(h)) + 4, 12) for h in sheet.headers]
    if not widths:
        widths = [24]

    rows_xml: list[str] = []
    row_num = 1

    # Fila 1: título
    safe_title = xml_escape(str(sanitize_csv_cell(title)))
    rows_xml.append(
        f'<row r="{row_num}" ht="22" customHeight="1">'
        f'<c r="A{row_num}" t="inlineStr" s="2"><is><t>{safe_title}</t></is></c>'
        "</row>"
    )
    row_num += 1

    if sheet.subtitle:
        safe_sub = xml_escape(str(sanitize_csv_cell(sheet.subtitle)))
        rows_xml.append(
            f'<row r="{row_num}">'
            f'<c r="A{row_num}" t="inlineStr"><is><t>{safe_sub}</t></is></c>'
            "</row>"
        )
        row_num += 1

    # Encabezados de tabla
    header_cells: list[str] = []
    for c_idx, header in enumerate(sheet.headers):
        ref = f"{_col_letter(c_idx)}{row_num}"
        txt = xml_escape(str(sanitize_csv_cell(header)))
        header_cells.append(f'<c r="{ref}" t="inlineStr" s="1"><is><t>{txt}</t></is></c>')
    rows_xml.append(f'<row r="{row_num}" ht="22" customHeight="1">{"".join(header_cells)}</row>')
    row_num += 1

    # Filas de datos
    for r_idx, row in enumerate(sheet.rows):
        zebra = r_idx % 2 == 1
        cells: list[str] = []
        for c_idx in range(col_count):
            val = row[c_idx] if c_idx < len(row) else ""
            ref = f"{_col_letter(c_idx)}{row_num}"
            num_str = _as_excel_number(val)
            if num_str is not None:
                style_id = 5 if zebra else 4
                cells.append(f'<c r="{ref}" s="{style_id}"><v>{num_str}</v></c>')
                widths[c_idx] = max(widths[c_idx], min(len(num_str) + 4, 24))
            else:
                text = str(sanitize_csv_cell(_format_cell_text(val)))
                widths[c_idx] = max(widths[c_idx], min(len(text) + 3, 44))
                style_id = 3 if zebra else 0
                escaped_txt = xml_escape(text)
                cells.append(
                    f'<c r="{ref}" t="inlineStr" s="{style_id}"><is><t>{escaped_txt}</t></is></c>'
                )
        rows_xml.append(f'<row r="{row_num}">{"".join(cells)}</row>')
        row_num += 1

    cols_xml = "".join(
        f'<col min="{i + 1}" max="{i + 1}" width="{min(w, 46)}" customWidth="1"/>'
        for i, w in enumerate(widths)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<cols>{cols_xml}</cols>"
        f"<sheetData>{''.join(rows_xml)}</sheetData>"
        "</worksheet>"
    )


def build_xlsx(sheets: list[ExportSheet], *, title: str = "Flowly · Reporte") -> bytes:
    """Genera un archivo .xlsx válido con una o más hojas."""
    if not sheets:
        sheets = [ExportSheet(name="Datos", headers=["Información"], rows=[["Sin registros"]])]

    used_names: set[str] = set()
    clean_sheets = [(_clean_sheet_name(s.name, used_names), s) for s in sheets]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        overrides = "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(clean_sheets) + 1)
        )
        rel_ct = "application/vnd.openxmlformats-package.relationships+xml"
        doc_rel = (
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
        )
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            f'<Default Extension="rels" ContentType="{rel_ct}"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            f"{overrides}</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{doc_rel}" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        sheet_tags = "".join(
            f'<sheet name="{xml_escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
            for i, (name, _) in enumerate(clean_sheets, start=1)
        )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<sheets>{sheet_tags}</sheets>"
            "</workbook>",
        )
        rel_tags = "".join(
            f'<Relationship Id="rId{i}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(clean_sheets) + 1)
        )
        style_rid = len(clean_sheets) + 1
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{rel_tags}"
            f'<Relationship Id="rId{style_rid}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>'
            "</Relationships>",
        )
        zf.writestr("xl/styles.xml", _XLSX_STYLES)
        for i, (name, sheet) in enumerate(clean_sheets, start=1):
            sheet_title = f"{title} — {name}" if len(clean_sheets) > 1 else title
            zf.writestr(f"xl/worksheets/sheet{i}.xml", _render_worksheet_xml(sheet, sheet_title))

    return buf.getvalue()


# ---------------------------------------------------------------------------
# Generador nativo PDF 1.4 tabular multipágina
# ---------------------------------------------------------------------------
def _pdf_escape(text: str) -> bytes:
    clean = (
        text.replace("\r", " ")
        .replace("\n", " ")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("«", '"')
        .replace("»", '"')
        .replace("•", "-")
        .replace("·", "-")
    )
    encoded = clean.encode("cp1252", errors="replace")
    out = bytearray()
    for b in encoded:
        if b in (ord("\\"), ord("("), ord(")")):
            out.append(ord("\\"))
        out.append(b)
    return bytes(out)


def _truncate(text: str, max_chars: int) -> str:
    if max_chars <= 3:
        return text[:max_chars]
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "…"


def build_tabular_pdf(
    title: str,
    subtitle: str,
    sections: list[ExportSheet],
    *,
    landscape: bool = True,
) -> bytes:
    """Genera un PDF 1.4 multipágina limpio con tablas estilizadas."""
    page_w, page_h = (842.0, 595.0) if landscape else (595.0, 842.0)
    margin = 34.0
    usable_w = page_w - 2 * margin
    bottom_limit = 42.0
    generated = datetime.now(UTC).strftime("%d/%m/%Y %H:%M UTC")

    pages: list[list[bytes]] = []
    ops: list[bytes] = []
    y = 0.0

    def text_at(
        x: float,
        yy: float,
        txt: str,
        *,
        size: float = 8.5,
        bold: bool = False,
        rgb: tuple[float, float, float] = (0.06, 0.09, 0.16),
    ) -> None:
        font = b"/F2" if bold else b"/F1"
        r, g, b = rgb
        ops.append(
            f"q {r:.3f} {g:.3f} {b:.3f} rg BT ".encode("ascii")
            + font
            + f" {size:.1f} Tf 1 0 0 1 {x:.1f} {yy:.1f} Tm (".encode("ascii")
            + _pdf_escape(txt)
            + b") Tj ET Q"
        )

    def rect_fill(x: float, yy: float, w: float, h: float, rgb: tuple[float, float, float]) -> None:
        r, g, b = rgb
        ops.append(
            f"q {r:.3f} {g:.3f} {b:.3f} rg {x:.1f} {yy:.1f} {w:.1f} {h:.1f} re f Q".encode("ascii")
        )

    def line(x1: float, y1: float, x2: float, y2: float, *, width: float = 0.5) -> None:
        ops.append(
            f"q 0.85 0.88 0.91 RG {width:.2f} w {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S Q".encode(
                "ascii"
            )
        )

    def start_page() -> None:
        nonlocal ops, y
        ops = []
        pages.append(ops)
        # Encabezado corporativo
        rect_fill(0, page_h - 56, page_w, 56, (0.059, 0.463, 0.431))
        text_at(margin, page_h - 26, _truncate(title, 92), size=13.5, bold=True, rgb=(1, 1, 1))
        text_at(
            margin,
            page_h - 44,
            _truncate(subtitle or "Flowly · Gestión documental y tesorería", 115),
            size=8.5,
            rgb=(0.86, 0.96, 0.95),
        )
        text_at(
            page_w - margin - 135,
            page_h - 26,
            f"Emitido: {generated}",
            size=8.0,
            rgb=(0.86, 0.96, 0.95),
        )
        y = page_h - 74

    def draw_table_header(headers: list[str], col_widths: list[float]) -> None:
        nonlocal y
        rect_fill(margin, y - 16, usable_w, 18, (0.09, 0.51, 0.47))
        cx = margin + 4
        for header, w in zip(headers, col_widths, strict=False):
            max_ch = max(int((w - 8) / 4.8), 4)
            text_at(cx, y - 11, _truncate(str(header), max_ch), size=8.0, bold=True, rgb=(1, 1, 1))
            cx += w
        y -= 18

    start_page()

    if not sections:
        sections = [ExportSheet(name="Reporte", headers=["Estado"], rows=[["Sin datos"]])]

    for sec_idx, sec in enumerate(sections):
        if y < bottom_limit + 56:
            start_page()
        elif sec_idx > 0:
            y -= 10

        text_at(margin, y, _truncate(sec.name, 95), size=10.5, bold=True, rgb=(0.06, 0.46, 0.43))
        if sec.subtitle:
            text_at(
                margin + min(len(sec.name) * 6.0 + 16, 260),
                y,
                _truncate(sec.subtitle, 80),
                size=8.0,
                rgb=(0.35, 0.42, 0.50),
            )
        y -= 10

        headers = sec.headers or ["Detalle"]
        n_cols = len(headers)
        # Calcula anchos proporcionales según longitud promedio de cabecera y primeras filas
        weights = [max(len(str(h)), 6) for h in headers]
        for sample in sec.rows[:30]:
            for i in range(n_cols):
                txt = _format_cell_text(sample[i] if i < len(sample) else "")
                weights[i] = max(weights[i], min(len(txt), 34))
        total_weight = float(sum(weights)) or 1.0
        col_widths = [usable_w * (w / total_weight) for w in weights]

        draw_table_header(headers, col_widths)

        if not sec.rows:
            text_at(
                margin + 6, y - 12, "Sin registros para mostrar.", size=8.5, rgb=(0.45, 0.5, 0.58)
            )
            y -= 20
            continue

        for r_idx, row in enumerate(sec.rows):
            if y - 16 < bottom_limit:
                start_page()
                text_at(
                    margin,
                    y,
                    f"{_truncate(sec.name, 85)} (continuación)",
                    size=9.5,
                    bold=True,
                    rgb=(0.06, 0.46, 0.43),
                )
                y -= 10
                draw_table_header(headers, col_widths)

            if r_idx % 2 == 1:
                rect_fill(margin, y - 15, usable_w, 16, (0.965, 0.975, 0.985))
            cx = margin + 4
            for i, w in enumerate(col_widths):
                raw_val = row[i] if i < len(row) else ""
                txt = _format_cell_text(raw_val)
                max_ch = max(int((w - 8) / 4.4), 4)
                text_at(cx, y - 11, _truncate(txt, max_ch), size=7.8)
                cx += w
            line(margin, y - 15.5, margin + usable_w, y - 15.5, width=0.35)
            y -= 16

    # Pie de página en todas las páginas
    total_pages = len(pages)
    for idx, p_ops in enumerate(pages, start=1):
        footer_left = _pdf_escape("Flowly · Documento generado automáticamente")
        footer_right = _pdf_escape(f"Página {idx} de {total_pages}")
        right_x = page_w - margin
        p_ops.append(
            f"q 0.82 0.85 0.89 RG 0.5 w {margin:.1f} 28.0 m {right_x:.1f} 28.0 l S Q".encode(
                "ascii"
            )
        )
        p_ops.append(
            b"q 0.45 0.50 0.58 rg BT /F1 7.5 Tf 1 0 0 1 "
            + f"{margin:.1f} 16.0 Tm (".encode("ascii")
            + footer_left
            + b") Tj ET Q"
        )
        p_ops.append(
            b"q 0.45 0.50 0.58 rg BT /F1 7.5 Tf 1 0 0 1 "
            + f"{page_w - margin - 68:.1f} 16.0 Tm (".encode("ascii")
            + footer_right
            + b") Tj ET Q"
        )

    # Ensamblar PDF 1.4 multipágina
    # Objetos:
    # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold,
    # luego por cada página: Page obj + Content stream obj
    objects: list[bytes] = []
    page_ids: list[int] = []
    first_page_obj = 5
    for idx in range(total_pages):
        page_ids.append(first_page_obj + idx * 2)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids).encode("ascii")
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(
        b"<< /Type /Pages /Kids [" + kids_str + f"] /Count {total_pages} >>".encode("ascii")
    )
    objects.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    objects.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )

    for idx, p_ops in enumerate(pages):
        content_id = first_page_obj + idx * 2 + 1
        stream = b"\n".join(p_ops)
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w:.0f} {page_h:.0f}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{obj_num} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)
