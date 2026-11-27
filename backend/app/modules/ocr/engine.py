"""Extracción de texto con Tesseract (local) y pypdfium2 para PDF.

- PDF con capa de texto (p. ej. el RIF descargado del SENIAT): se usa el
  texto digital, más rápido y exacto que el OCR.
- PDF escaneado o imagen: se rasteriza a 300 dpi y se aplica Tesseract en
  español con preprocesamiento (escala de grises, autocontraste, escalado).
Ningún archivo sale del servidor.
"""

from __future__ import annotations

import io
from functools import lru_cache

from app.core.config import settings
from app.core.logging import log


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


def _ocr_image(image: object) -> str:
    import pytesseract
    from PIL import Image, ImageOps

    assert isinstance(image, Image.Image)
    img = ImageOps.exif_transpose(image) or image
    img = img.convert("L")
    if img.width < 1600:
        factor = 1600 / img.width
        img = img.resize(
            (int(img.width * factor), int(img.height * factor)), Image.Resampling.LANCZOS
        )
    img = ImageOps.autocontrast(img, cutoff=1)
    text: str = pytesseract.image_to_string(
        img, lang=_languages(), config="--oem 1 --psm 3", timeout=settings.OCR_TIMEOUT_SECONDS
    )
    return text


def extract_text(data: bytes, mime_type: str) -> tuple[str, str]:
    """Devuelve (texto, método). Método: ``pdf_texto`` | ``ocr``."""
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover
        raise OcrUnavailableError(
            "OCR no instalado: reconstruya el backend (docker compose up --build)"
        ) from exc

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
                bitmap = pdf[i].render(scale=300 / 72)
                texts.append(_ocr_image(bitmap.to_pil()))
            return "\n".join(texts), "ocr"
        finally:
            pdf.close()

    if mime_type.startswith("image/"):
        with Image.open(io.BytesIO(data)) as img:
            frames = []
            for index in range(min(getattr(img, "n_frames", 1), settings.OCR_MAX_PAGES)):
                img.seek(index)
                frames.append(_ocr_image(img.copy()))
        return "\n".join(frames), "ocr"

    raise ValueError("Tipo de archivo no soportado para OCR (use PDF o imagen)")
