import fitz


def extract_pages_from_pdf(file_path: str) -> list[str]:
    """
    Extract the text of each page of a PDF file, in order.
    """
    with fitz.open(file_path) as document:
        return [page.get_text() for page in document]


def find_picture_pages(file_path: str, pages: list[int]) -> list[int]:
    """
    Of the given pages, return those that show something. The others are blank.
    """
    with fitz.open(file_path) as document:
        return [
            number
            for number in pages
            if document[number - 1].get_images()
            or document[number - 1].get_drawings()
        ]
