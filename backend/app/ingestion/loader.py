from pathlib import Path

import fitz

from .chapters import Chapter, find_chapters
from .excel_loader import SheetRow, read_excel_rows
from .extractor import extract_pages_from_pdf
from .figures import Figure, find_figures
from .text_loader import read_text_file


SUPPORTED_TYPES = {
    ".pdf": extract_pages_from_pdf,
    ".txt": read_text_file,
    ".xlsx": read_excel_rows,
}


def load_file(file_path: str) -> list[str] | str | list[SheetRow]:
    """
    Read a file: PDF as pages, text as one string, Excel as rows.
    """
    extension = Path(file_path).suffix.lower()

    if extension not in SUPPORTED_TYPES:
        raise ValueError(
            f"{extension or 'This'} files are not supported yet. "
            "Please use PDF, TXT or XLSX."
        )

    try:
        return SUPPORTED_TYPES[extension](file_path)

    except FileNotFoundError:
        raise

    except Exception as error:
        raise ValueError(
            "The file could not be read. It may be damaged or "
            "protected with a password."
        ) from error


def load_chapters(file_path: str) -> list[Chapter]:
    """
    Find the chapters of a PDF. Other files have none here.
    """
    if Path(file_path).suffix.lower() != ".pdf":
        return []

    try:
        with fitz.open(file_path) as document:
            return find_chapters(document)

    except Exception as error:
        # The text is what matters. A strange outline must not stop a build.
        print(f"Could not look for chapters: {error}")
        return []


def load_figures(file_path: str) -> list[Figure]:
    """
    Find the figures of a PDF that have a caption. Other files have none here.
    """
    if Path(file_path).suffix.lower() != ".pdf":
        return []

    try:
        with fitz.open(file_path) as document:
            return find_figures(document)

    except Exception as error:
        # Answers work without pictures too.
        print(f"Could not look for figures: {error}")
        return []


def load_document(file_path: str) -> str:
    """
    Return the whole text of a PDF or text file.
    """
    content = load_file(file_path)

    return content if isinstance(content, str) else "".join(content)
