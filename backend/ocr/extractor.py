"""Extract page-aware text from supported synthetic loan documents."""

from dataclasses import dataclass
from io import BytesIO

import pymupdf as fitz
from PIL import Image, UnidentifiedImageError
import pytesseract
from pytesseract import TesseractError, TesseractNotFoundError


MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 20
MAX_IMAGE_PIXELS = 25_000_000


class DocumentInputError(ValueError):
    """Raised when an uploaded document is invalid or unsupported."""


class TextExtractionError(RuntimeError):
    """Raised when a valid document cannot be read."""


@dataclass(frozen=True)
class PageText:
    page: int
    text: str


def _ocr_image(image: Image.Image) -> str:
    try:
        return pytesseract.image_to_string(image)
    except TesseractNotFoundError as exc:
        raise TextExtractionError(
            "OCR requires the Tesseract executable to be installed and available on PATH."
        ) from exc
    except TesseractError as exc:
        raise TextExtractionError("Tesseract could not extract text from the document.") from exc


def extract_document_text(
    content: bytes,
    filename: str,
    content_type: str | None = None,
) -> list[PageText]:
    """Read PDF text or OCR a PDF page/image, preserving 1-based page numbers."""
    if not content:
        raise DocumentInputError("The uploaded document is empty.")
    if len(content) > MAX_DOCUMENT_BYTES:
        raise DocumentInputError("Documents must be 5 MB or smaller.")

    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix == "pdf":
        if content_type and content_type not in {"application/pdf", "application/octet-stream"}:
            raise DocumentInputError("The PDF file extension and content type do not match.")
        if not content.startswith(b"%PDF-"):
            raise DocumentInputError("The file extension and PDF content do not match.")
        try:
            with fitz.open(stream=content, filetype="pdf") as document:
                if document.is_encrypted:
                    raise DocumentInputError("Password-protected PDFs are not supported.")
                if document.page_count > MAX_PDF_PAGES:
                    raise DocumentInputError("PDFs must contain 20 pages or fewer.")
                pages: list[PageText] = []
                for page_number, page in enumerate(document, start=1):
                    text = page.get_text("text").strip()
                    if not text:
                        rendered_width = page.rect.width * 2
                        rendered_height = page.rect.height * 2
                        if rendered_width * rendered_height > MAX_IMAGE_PIXELS:
                            raise DocumentInputError(
                                "Scanned PDF pages must contain 25 megapixels or fewer."
                            )
                        pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                        image = Image.open(BytesIO(pixmap.tobytes("png")))
                        text = _ocr_image(image).strip()
                    pages.append(PageText(page=page_number, text=text))
        except fitz.FileDataError as exc:
            raise DocumentInputError("The uploaded PDF could not be opened.") from exc
        except TextExtractionError:
            raise
        except RuntimeError as exc:
            raise TextExtractionError("Text could not be extracted from the PDF.") from exc
        return pages

    if suffix not in {"png", "jpg", "jpeg"}:
        raise DocumentInputError("Supported file types are PDF, PNG, JPG, and JPEG.")
    expected_types = {
        "png": {"image/png"},
        "jpg": {"image/jpeg"},
        "jpeg": {"image/jpeg"},
    }
    if content_type and content_type not in expected_types[suffix]:
        raise DocumentInputError("The file extension and image content type do not match.")

    try:
        with Image.open(BytesIO(content)) as image:
            if image.format not in {"PNG", "JPEG"}:
                raise DocumentInputError("Supported image formats are PNG and JPEG.")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise DocumentInputError("Images must contain 25 megapixels or fewer.")
            image.load()
            text = _ocr_image(image)
    except UnidentifiedImageError as exc:
        raise DocumentInputError("The uploaded image could not be opened.") from exc
    except Image.DecompressionBombError as exc:
        raise DocumentInputError("The uploaded image exceeds the supported pixel limit.") from exc
    return [PageText(page=1, text=text.strip())]
