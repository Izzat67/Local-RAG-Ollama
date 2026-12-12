from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PyPdfError


class PdfError(Exception):
    """The message is shown to the user."""


class ScannedPdfError(PdfError):
    pass


@dataclass(frozen=True)
class Page:
    number: int
    text: str


def read_pages(path):
    """Every page with its 1-based number, including pages without text."""
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise PdfError("This PDF is password protected.")
        pages = [
            Page(number, (page.extract_text() or "").strip())
            for number, page in enumerate(reader.pages, start=1)
        ]
    except (PyPdfError, ValueError, KeyError, OSError) as error:
        raise PdfError("This file couldn't be read as a PDF.") from error

    if not any(page.text for page in pages):
        raise ScannedPdfError(
            "This PDF has no extractable text. It may be scanned. OCR isn't supported yet."
        )
    return pages
