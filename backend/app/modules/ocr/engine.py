"""Extracción de texto con Tesseract (local) y pypdfium2 para PDF.

- PDF con capa de texto (p. ej. el RIF descargado del SENIAT): se usa el
  texto digital, más rápido y exacto que el OCR.
- PDF escaneado o imagen: se rasteriza con límites estrictos de píxeles/escala
  (protección anti-OOM / CWE-400) y se aplica Tesseract en español.
Ningún archivo sale del servidor.
"""

from __future__ import annotations

import io
from functools import lru_cache

from app.core.config import settings
from app.core.logging import log

# Límites de seguridad anti-OOM / bomba de descompresión (SEC-01).
MAX_IMAGE_PIXELS = 20_000_000  # 20 MP máximo tanto en entrada como tras escalado
MAX_IMAGE_SIDE_PX = 4_000
MAX_UPSCALE_FACTOR = 2.5
MAX_ASPECT_RATIO = 20.0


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


def _ocr_image(image: object) -> str:
    import pytesseract
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    assert isinstance(image, Image.Image)
    _validate_dimensions(image.width, image.height)
    img = ImageOps.exif_transpose(image) or image
    img = img.convert("L")
    target_w, target_h = _safe_target_size(img.width, img.height)
    if (target_w, target_h) != (img.width, img.height):
        img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    img = ImageOps.autocontrast(img, cutoff=1)
    text: str = pytesseract.image_to_string(
        img, lang=_languages(), config="--oem 1 --psm 3", timeout=settings.OCR_TIMEOUT_SECONDS
    )
    return text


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
    """Devuelve (texto, método). Método: ``pdf_texto`` | ``ocr``."""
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
            for i in range(pages):
                page = pdf[i]
                w_pt, h_pt = page.get_size()
                scale = _safe_pdf_scale(float(w_pt), float(h_pt))
                bitmap = page.render(scale=scale)
                texts.append(_ocr_image(bitmap.to_pil()))
            return "\n".join(texts), "ocr"
        finally:
            pdf.close()

    if mime_type.startswith("image/"):
        try:
            with Image.open(io.BytesIO(data)) as img:
                _validate_dimensions(img.width, img.height)
                frames = []
                for index in range(min(getattr(img, "n_frames", 1), settings.OCR_MAX_PAGES)):
                    img.seek(index)
                    frames.append(_ocr_image(img.copy()))
        except Image.DecompressionBombError as exc:
            raise ValueError("La imagen excede el tamaño seguro permitido para OCR") from exc
        return "\n".join(frames), "ocr"

    raise ValueError("Tipo de archivo no soportado para OCR (use PDF o imagen)")
