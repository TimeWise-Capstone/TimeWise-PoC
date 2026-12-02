"""Read the text layer of an uploaded PDF (FA1 document intake)."""

from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError


MAX_PAGES = 30


class UnreadablePdf(ValueError):
    """The file is not a readable PDF or has no text layer."""


def extract_pdf_text(data: bytes) -> str:
    """Return the text of the first pages of a PDF.

    Scanned PDFs (images only) have no text layer, so they are
    reported as unreadable instead of returning nothing.
    """

    if not data.startswith(b"%PDF"):
        raise UnreadablePdf("File is not a PDF document.")

    try:
        reader = PdfReader(BytesIO(data))

        if reader.is_encrypted:
            raise UnreadablePdf("Password-protected PDFs are not supported.")

        pages = reader.pages[:MAX_PAGES]
        text = "\n".join(page.extract_text() or "" for page in pages)
    except UnreadablePdf:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise UnreadablePdf("The PDF could not be read.") from exc

    if not text.strip():
        raise UnreadablePdf(
            "No readable text found. Scanned PDFs are not supported; "
            "enter the assessments manually."
        )

    return text