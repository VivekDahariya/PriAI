import re
from bisect import bisect_right
from dataclasses import dataclass, field

from app.ingestion.chapters import Chapter, find_text_chapters
from app.ingestion.excel_loader import SheetRow
from app.ingestion.loader import load_chapters, load_file
from app.processing.cleaner import clean_text
from app.processing.chunker import chunk_text, chunk_text_with_positions


@dataclass
class PageChunk:
    text: str
    first_page: int
    last_page: int
    chapter: str | None = None


@dataclass
class FileChunk:
    """
    A chunk and where it is in its file.

    groups are what it shares with its neighbours, from large to small, like
    [{"chapter": "Optics"}, {"page": 3}] or [{"sheet": "Marks"}]. The list is
    empty for files without such parts. place is only about this chunk, like
    {"row": 2, "last_row": 9}.
    """
    text: str
    groups: list[dict] = field(default_factory=list)
    place: dict = field(default_factory=dict)

    @property
    def group(self) -> dict:
        return {key: value for group in self.groups for key, value in group.items()}


def process_document(text: str):

    cleaned = clean_text(text)

    chunks = chunk_text(cleaned)

    return chunks


def _chunk_by_chapter(
    text: str,
    chapters: list[tuple[int, str]]
) -> list[tuple[str, int, int, str | None]]:
    """
    Create chunks as (chunk, start, end, chapter). chapters are given as
    (position, title) in order, and no chunk belongs to two of them.
    """
    starts = [(0, None), *chapters]
    ends = [position for position, _ in starts[1:]] + [len(text)]

    return [
        (chunk, first + start, first + end, title)
        for (first, title), last in zip(starts, ends)
        for chunk, start, end in chunk_text_with_positions(text[first:last])
    ]


def _find_title(title: str, page: str) -> int:
    """
    Where a chapter starts on its page. That is the top of the page if its
    title is not found.
    """
    letters = lambda words: re.sub(r"[\W_]", "", words).lower()

    lines = list(re.finditer(r"[^\n]+", page))
    wanted = letters(title)

    # A title can be spread over lines, like "Chapter 3" and "Optics", and its
    # number can be missing.
    without_number = letters(re.sub(r"^(?:\w+ )?[\dIVXLC]+[\s.:]+", "", title))

    for i, line in enumerate(lines):
        joined = ""

        for next_line in lines[i:i + 5]:
            joined += letters(next_line[0])

            if joined and joined in (wanted, without_number):
                return line.start()

    return 0


def process_pages(pages: list[str], chapters: list[Chapter] = ()) -> list[PageChunk]:
    """
    Split a document into chunks that know which pages they came from.

    Pages are counted from 1, as PDF viewers do. Chunks may cross a page
    break, so sentences that continue on the next page stay whole.
    """
    text = ""
    starts = []
    numbers = []

    for number, page in enumerate(pages, start=1):
        cleaned = clean_text(page)

        if not cleaned:
            continue

        if text:
            text += "\n"

        starts.append(len(text))
        numbers.append(number)
        text += cleaned

    def page_at(position: int) -> int:
        return numbers[bisect_right(starts, position) - 1]

    places = []

    for chapter in chapters:
        # The page itself can be a picture.
        i = next((i for i, number in enumerate(numbers) if number >= chapter.page), None)

        if i is not None:
            page = text[starts[i]:starts[i + 1] if i + 1 < len(starts) else None]
            offset = _find_title(chapter.title, page) if numbers[i] == chapter.page else 0
            position = starts[i] + offset

            # Two chapters can share a page, but they stay in order.
            places.append((
                max(position, places[-1][0]) if places else position,
                chapter.title
            ))

    return [
        PageChunk(chunk, page_at(start), page_at(end - 1), title)
        for chunk, start, end, title in _chunk_by_chapter(text, places)
    ]


# Rows look alike, so a question about one row finds it far better when few
# rows share a chunk. Measured on 1,500 rows: the right row was among the
# results for every question at 150, but for only 4 in 10 at 600.
ROWS_CHUNK_SIZE = 150
LONGEST_ROW = 600


def process_rows(rows: list[SheetRow]) -> list[FileChunk]:
    """
    Combine short Excel rows into chunks, without mixing sheets.

    Only a very long row is split. That happens between cells, and its first
    cell is repeated because it usually says what the row is about.
    """
    chunks = []
    lines = []
    size = 0

    def finish():
        nonlocal lines, size

        if lines:
            first, last = lines[0][0], lines[-1][0]
            chunks.append(FileChunk(
                text="\n".join([f"Sheet: {first.sheet}", *(text for _, text in lines)]),
                groups=[{"sheet": first.sheet}],
                place={
                    "row": first.number,
                    **({"last_row": last.number} if last is not first else {})
                }
            ))

        lines, size = [], 0

    for row in rows:
        for text in _row_texts(row, LONGEST_ROW):
            other_sheet = lines and lines[-1][0].sheet != row.sheet

            if other_sheet or size + len(text) > ROWS_CHUNK_SIZE:
                finish()

            lines.append((row, text))
            size += len(text) + 1

    finish()

    return chunks


def _row_texts(row: SheetRow, limit: int) -> list[str]:
    parts = []
    cells = []

    for cell in row.cells:
        # Only a cell that is itself too long is cut.
        for start in range(0, len(cell), limit):
            piece = cell[start:start + limit]

            if cells and len("; ".join([*cells, piece])) > limit:
                parts.append(cells)
                cells = [row.cells[0][:limit // 4]]

            cells.append(piece)

    parts.append(cells)

    texts = ["; ".join(part) for part in parts]

    return [
        text if text.endswith((".", "!", "?")) else text + "."
        for text in texts
    ]


def pages_without_text(content) -> list[int]:
    """
    Page numbers of a loaded PDF that gave no text, like scanned pages.
    """
    if not isinstance(content, list) or not content or isinstance(content[0], SheetRow):
        return []

    return [
        number
        for number, page in enumerate(content, start=1)
        if not clean_text(page)
    ]


def process_file(file_path: str) -> list[FileChunk]:
    """
    Read a file of any supported type and split it into chunks.
    """
    return process_content(load_file(file_path), load_chapters(file_path))


def process_content(
    content: list[str] | str | list[SheetRow],
    chapters: list[Chapter] = ()
) -> list[FileChunk]:
    """
    Split what load_file() returned into chunks.
    """
    if isinstance(content, str):
        text = clean_text(content)

        return [
            FileChunk(chunk, groups=_chapter_group(title))
            for chunk, _, _, title in _chunk_by_chapter(text, find_text_chapters(text))
        ]

    if content and isinstance(content[0], SheetRow):
        return process_rows(content)

    return [
        FileChunk(
            chunk.text,
            groups=[*_chapter_group(chunk.chapter), {"page": chunk.first_page}],
            place=(
                {"last_page": chunk.last_page}
                if chunk.last_page != chunk.first_page
                else {}
            )
        )
        for chunk in process_pages(content, chapters)
    ]


def _chapter_group(title: str | None) -> list[dict]:

    return [{"chapter": title}] if title else []
