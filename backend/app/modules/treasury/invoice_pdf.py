"""Generador ligero de comprobante fiscal en formato PDF 1.4 (sin dependencias externas).

Produce un PDF válido con tipografía Helvetica (WinAnsiEncoding para tildes y ñ)
que el visor emergente de Flowly muestra directamente sin descarga obligatoria.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.modules.treasury.models import DeliveryNote, FiscalConfig, FiscalInvoice


def _pdf_escape(text: str) -> bytes:
    """Escapa paréntesis y barras y codifica a cp1252 (WinAnsiEncoding)."""
    clean = (
        text.replace("\r", " ")
        .replace("\n", " ")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("«", '"')
        .replace("»", '"')
    )
    encoded = clean.encode("cp1252", errors="replace")
    out = bytearray()
    for b in encoded:
        if b in (ord("\\"), ord("("), ord(")")):
            out.append(ord("\\"))
        out.append(b)
    return bytes(out)


def _money(val: Decimal | str | float, currency: str) -> str:
    num = float(val)
    formatted = f"{num:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"Bs {formatted}" if currency == "VES" else f"{currency} {formatted}"


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= width:
            cur = f"{cur} {w}"
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def render_fiscal_invoice_pdf(
    invoice: FiscalInvoice, field_labels: dict[str, str] | None = None
) -> bytes:
    """Renderiza la factura fiscal en un PDF A4 limpio de una página."""
    labels = field_labels or {}
    ops: list[bytes] = []

    def text_at(x: float, y: float, text: str, *, size: int = 10, bold: bool = False) -> None:
        font = b"/F2" if bold else b"/F1"
        ops.append(
            b"BT "
            + font
            + f" {size} Tf 1 0 0 1 {x:.1f} {y:.1f} Tm (".encode("ascii")
            + _pdf_escape(text)
            + b") Tj ET"
        )

    def line(x1: float, y1: float, x2: float, y2: float, *, width: float = 0.8) -> None:
        ops.append(f"{width:.2f} w {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S".encode("ascii"))

    def rect_fill(x: float, y: float, w: float, h: float, rgb: tuple[float, float, float]) -> None:
        r, g, b = rgb
        ops.append(
            f"q {r:.3f} {g:.3f} {b:.3f} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f Q".encode("ascii")
        )

    # Franja superior
    rect_fill(40, 760, 515, 48, (0.051, 0.580, 0.533))
    ops.append(b"q 1 1 1 rg")
    title = "FACTURA FISCAL DE VENTA" if invoice.modo == "venta" else "FACTURA FISCAL DE COMPRA"
    text_at(54, 786, title, size=14, bold=True)
    text_at(
        54,
        770,
        f"No. Factura: {invoice.numero_factura}   |   No. Control: {invoice.numero_control or '-'}",
        size=9,
    )
    ops.append(b"Q")

    # Datos de emisor y fechas
    y = 740.0
    text_at(44, y, "EMISOR", size=8, bold=True)
    text_at(380, y, "DATOS DEL DOCUMENTO", size=8, bold=True)
    y -= 14
    text_at(44, y, invoice.emisor_nombre[:58], size=11, bold=True)
    text_at(380, y, f"Emision: {invoice.fecha_emision.isoformat()}", size=9)
    y -= 13
    text_at(44, y, f"RIF: {invoice.emisor_rif or '-'}", size=9)
    vence = invoice.fecha_vencimiento.isoformat() if invoice.fecha_vencimiento else "-"
    text_at(380, y, f"Vencimiento: {vence}", size=9)
    if invoice.emisor_direccion:
        y -= 12
        text_at(44, y, invoice.emisor_direccion[:64], size=8)
    text_at(380, y, f"Moneda: {invoice.moneda}   IVA: {invoice.alicuota_iva}%", size=9)

    y -= 12
    line(40, y, 555, y, width=0.6)

    # Receptor
    y -= 16
    text_at(44, y, "RECEPTOR / CONTRAPARTE", size=8, bold=True)
    y -= 13
    text_at(44, y, invoice.receptor_nombre[:70], size=10, bold=True)
    y -= 12
    text_at(44, y, f"RIF / Cedula: {invoice.receptor_rif or '-'}", size=9)
    if invoice.receptor_direccion:
        y -= 12
        text_at(44, y, f"Direccion: {invoice.receptor_direccion[:75]}", size=8)

    # Campos dinámicos fiscales
    dyn_items = [
        (labels.get(k, k), str(v))
        for k, v in (invoice.campos_dinamicos or {}).items()
        if v is not None and str(v).strip() != ""
    ]
    if dyn_items:
        y -= 14
        rect_fill(
            40,
            y - 16 - 12 * max(0, (len(dyn_items) - 1) // 2),
            515,
            22 + 12 * ((len(dyn_items) - 1) // 2),
            (0.945, 0.985, 0.980),
        )
        text_at(46, y - 6, "CAMPOS FISCALES DINAMICOS", size=8, bold=True)
        y -= 18
        for idx, (k_label, val) in enumerate(dyn_items[:8]):
            col_x = 46 if idx % 2 == 0 else 305
            text_at(col_x, y, f"{k_label}: {val[:34]}", size=8)
            if idx % 2 == 1:
                y -= 12
        if len(dyn_items) % 2 == 1:
            y -= 12

    # Encabezado de tabla de ítems
    y -= 16
    rect_fill(40, y - 5, 515, 18, (0.94, 0.96, 0.98))
    text_at(45, y, "SKU", size=8, bold=True)
    text_at(105, y, "Descripcion", size=8, bold=True)
    text_at(310, y, "Cant.", size=8, bold=True)
    text_at(365, y, "P. Unit.", size=8, bold=True)
    text_at(435, y, "IVA", size=8, bold=True)
    text_at(492, y, "Total", size=8, bold=True)
    y -= 16

    for item in (invoice.items or [])[:18]:
        if y < 180:
            break
        sku = str(item.get("sku", ""))[:10]
        nombre = str(item.get("nombre", ""))[:36]
        qty = str(item.get("cantidad", ""))[:8]
        unit = _money(item.get("precio_unitario", 0), invoice.moneda)
        iva_v = _money(item.get("iva", 0), invoice.moneda)
        tot_v = _money(item.get("total", 0), invoice.moneda)
        text_at(45, y, sku, size=8)
        text_at(105, y, nombre, size=8)
        text_at(310, y, qty, size=8)
        text_at(365, y, unit, size=8)
        text_at(435, y, iva_v, size=8)
        text_at(492, y, tot_v, size=8)
        y -= 14

    y -= 6
    line(40, y, 555, y, width=0.6)

    # Totales
    y -= 18
    text_at(350, y, "Base imponible gravada:", size=9)
    text_at(475, y, _money(invoice.subtotal_gravado, invoice.moneda), size=9)
    y -= 14
    text_at(350, y, "Monto exento:", size=9)
    text_at(475, y, _money(invoice.subtotal_exento, invoice.moneda), size=9)
    y -= 14
    text_at(350, y, f"IVA ({invoice.alicuota_iva}%):", size=9)
    text_at(475, y, _money(invoice.monto_iva, invoice.moneda), size=9)
    y -= 16
    line(345, y + 12, 555, y + 12, width=1.0)
    text_at(350, y, "TOTAL DOCUMENTO:", size=10, bold=True)
    text_at(470, y, _money(invoice.total, invoice.moneda), size=10, bold=True)

    # Pie legal
    if invoice.pie_legal:
        foot_y = 72.0
        line(40, foot_y + 12, 555, foot_y + 12, width=0.4)
        for ln in _wrap(invoice.pie_legal, 95)[:3]:
            text_at(44, foot_y, ln, size=7)
            foot_y -= 10

    stream = b"\n".join(ops) + b"\n"

    objects: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >> endobj\n"
        ),
        (
            b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
            b"/Encoding /WinAnsiEncoding >> endobj\n"
        ),
        (
            b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
            b"/Encoding /WinAnsiEncoding >> endobj\n"
        ),
        (
            f"6 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
            + stream
            + b"endstream endobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)


def render_delivery_note_pdf(note: DeliveryNote, cfg: FiscalConfig) -> bytes:
    """Renderiza una Nota de Entrega en PDF A4 con bloques de conformidad y firma."""
    ops: list[bytes] = []

    def text_at(x: float, y: float, text: str, *, size: int = 10, bold: bool = False) -> None:
        font = b"/F2" if bold else b"/F1"
        ops.append(
            b"BT "
            + font
            + f" {size} Tf 1 0 0 1 {x:.1f} {y:.1f} Tm (".encode("ascii")
            + _pdf_escape(text)
            + b") Tj ET"
        )

    def line(x1: float, y1: float, x2: float, y2: float, *, width: float = 0.8) -> None:
        ops.append(f"{width:.2f} w {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S".encode("ascii"))

    def rect_fill(x: float, y: float, w: float, h: float, rgb: tuple[float, float, float]) -> None:
        r, g, b = rgb
        ops.append(
            f"q {r:.3f} {g:.3f} {b:.3f} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f Q".encode("ascii")
        )

    rect_fill(40, 760, 515, 48, (0.059, 0.463, 0.431))
    ops.append(b"q 1 1 1 rg")
    subtitle = "DESPACHO DE MERCANCIA (VENTA)" if note.modo == "venta" else "RECEPCION DE PROVEEDOR"
    text_at(54, 786, f"NOTA DE ENTREGA - {subtitle}", size=13, bold=True)
    text_at(
        54,
        770,
        f"No. Nota: {note.numero_nota}   |   Emision: {note.fecha_emision.isoformat()}",
        size=9,
    )
    ops.append(b"Q")

    y = 740.0
    text_at(44, y, "EMPRESA EMISORA", size=8, bold=True)
    text_at(350, y, "DATOS DE ENTREGA", size=8, bold=True)
    y -= 14
    text_at(44, y, cfg.razon_social[:50], size=10, bold=True)
    text_at(350, y, f"Estado: {note.estado.upper()}", size=9, bold=True)
    y -= 13
    text_at(44, y, f"RIF: {cfg.rif}", size=9)
    f_ent = note.fecha_entrega.isoformat() if note.fecha_entrega else "Pendiente"
    text_at(350, y, f"Fecha entrega: {f_ent}", size=9)
    y -= 13
    text_at(44, y, (cfg.direccion_fiscal or "")[:52], size=8)
    text_at(350, y, f"Transportista: {(note.transportista or '-')[:32]}", size=9)

    y -= 14
    line(40, y, 555, y, width=0.6)

    y -= 16
    party_lbl = "DESTINATARIO / CLIENTE" if note.modo == "venta" else "PROVEEDOR"
    text_at(44, y, party_lbl, size=8, bold=True)
    y -= 13
    text_at(44, y, note.contraparte_nombre[:70], size=10, bold=True)
    y -= 12
    text_at(44, y, f"RIF / Cedula: {note.contraparte_rif or '-'}", size=9)
    if note.direccion_entrega:
        y -= 12
        text_at(44, y, f"Direccion de entrega: {note.direccion_entrega[:76]}", size=8)

    y -= 18
    rect_fill(40, y - 5, 515, 18, (0.94, 0.96, 0.98))
    text_at(45, y, "SKU", size=8, bold=True)
    text_at(115, y, "Producto / Descripcion", size=8, bold=True)
    text_at(335, y, "Cantidad", size=8, bold=True)
    text_at(405, y, "Unidad", size=8, bold=True)
    text_at(460, y, "Observacion", size=8, bold=True)
    y -= 16

    for item in (note.items or [])[:22]:
        if y < 190:
            break
        text_at(45, y, str(item.get("sku", ""))[:12], size=8)
        text_at(115, y, str(item.get("nombre", ""))[:40], size=8)
        text_at(335, y, str(item.get("cantidad", ""))[:10], size=8)
        text_at(405, y, str(item.get("unidad", "unidad"))[:10], size=8)
        text_at(460, y, str(item.get("observacion", ""))[:20], size=8)
        y -= 14

    if note.observaciones:
        y -= 12
        line(40, y + 6, 555, y + 6, width=0.5)
        text_at(44, y - 6, "OBSERVACIONES:", size=8, bold=True)
        obs_y = y - 18
        for ln in _wrap(note.observaciones, 92)[:3]:
            text_at(44, obs_y, ln, size=8)
            obs_y -= 11

    sig_y = 115.0
    line(44, sig_y, 195, sig_y, width=0.7)
    line(220, sig_y, 375, sig_y, width=0.7)
    line(400, sig_y, 551, sig_y, width=0.7)
    text_at(44, sig_y - 12, "Despachado por", size=8, bold=True)
    text_at(220, sig_y - 12, "Transportista", size=8, bold=True)
    text_at(400, sig_y - 12, "Recibido conforme", size=8, bold=True)
    if note.transportista:
        text_at(220, sig_y - 23, note.transportista[:28], size=7)
    if note.recibido_por:
        text_at(400, sig_y - 23, note.recibido_por[:28], size=7)

    stream = b"\n".join(ops) + b"\n"
    objects: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >> endobj\n"
        ),
        (
            b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
            b"/Encoding /WinAnsiEncoding >> endobj\n"
        ),
        (
            b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
            b"/Encoding /WinAnsiEncoding >> endobj\n"
        ),
        (
            f"6 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
            + stream
            + b"endstream endobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)
