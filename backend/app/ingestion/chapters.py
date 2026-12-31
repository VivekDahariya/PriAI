"""
Finds the chapters of a PDF.

Most books have an outline, the list that PDF viewers show beside the pages.
Without one, chapters are found by their headings. It is better to find no
chapters than wrong ones, so anything that does not look like the chapters of
a book gives an empty list.
"""

import re
from collections import Counter
from dataclasses import dataclass

import fitz

LONGEST_TITLE = 120

# Shorter parts than this are sections or slides, and not chapters.
FEWEST_PAGES_EACH = 1.5

# A letter or an article has headings, but no chapters.
FEWEST_PAGES = 10

# In letters, for files without pages.
SHORTEST_TEXT = 1000

NUMBER = r"\d{1,3}|[IVXLC]{1,7}"

PART = re.compile(r"(?i:part|book|volume)\s+\w+\b|[IVX]{1,5}[\s.:]")

CHAPTER = re.compile(
    rf"(?P<kind>chapter|unit|lesson|module|lecture)\s+(?P<number>{NUMBER})\b[\s.:\-–—]*(?P<title>.*)",
    re.IGNORECASE
)


@dataclass
class Chapter:
    title: str
    # Counted from 1, as PDF viewers do.
    page: int


def find_text_chapters(text: str) -> list[tuple[int, str]]:
    """
    Find lines like "Chapter 3: Gauss's law" in a text file, as (position,
    title).
    """
    found = []

    for match in re.finditer(r"[^\n]+", text):
        chapter = CHAPTER.fullmatch(match[0].strip())

        if chapter and len(match[0]) <= LONGEST_TITLE:
            found.append((match.start(), chapter))

    # In a table of contents, they follow each other.
    ends = [position for position, _ in found[1:]] + [len(text)]
    found = [
        place for place, end in zip(found, ends) if end - place[0] >= SHORTEST_TEXT
    ]
    numbers = [_number(chapter["number"]) for _, chapter in found]

    if len(found) < 2 or numbers != sorted(set(numbers)):
        return []

    return [
        (position, _label(chapter["kind"], number, chapter["title"]))
        for (position, chapter), number in zip(found, numbers)
    ]


@dataclass
class _Line:
    page: int
    size: float
    text: str


def find_chapters(document: fitz.Document) -> list[Chapter]:

    return _from_outline(document) or _from_headings(document)


def _from_outline(document: fitz.Document) -> list[Chapter]:

    entries = [
        (level, _clean(title), page)
        for level, title, page in document.get_toc()
        if page > 0 and _clean(title)
    ]

    chapters = [Chapter(title, page) for title, page in _top_entries(entries)]

    # "Exercises" after every chapter belongs to that chapter.
    times = Counter(chapter.title.lower() for chapter in chapters)
    chapters = [c for c in chapters if times[c.title.lower()] == 1]

    chapters.sort(key=lambda chapter: chapter.page)

    if len(chapters) < 2 or len(document) / len(chapters) < FEWEST_PAGES_EACH:
        return []

    return chapters


def _top_entries(entries: list[tuple[int, str, int]]) -> list[tuple[str, int]]:
    """
    The highest entries of an outline. What only holds chapters together, like
    the title of the book or "Part II", is replaced by what is in it.
    """
    if not entries:
        return []

    top = min(level for level, _, _ in entries)
    starts = [i for i, entry in enumerate(entries) if entry[0] == top]
    found = []

    for start, end in zip(starts, [*starts[1:], len(entries)]):
        _, title, page = entries[start]
        inside = entries[start + 1:end]

        if inside and (len(starts) == 1 or PART.match(title)):
            found += _top_entries(inside)
        else:
            found.append((title, page))

    return found


def _from_headings(document: fitz.Document) -> list[Chapter]:

    if len(document) < FEWEST_PAGES:
        return []

    lines = _read_lines(document)

    if not lines:
        return []

    letters = Counter()

    for line in lines:
        letters[line.size] += len(line.text)

    body = letters.most_common(1)[0][0]

    return _by_number(lines, body) or _by_size(lines, body, len(document))


def _read_lines(document: fitz.Document) -> list[_Line]:

    lines = []

    for number, page in enumerate(document, start=1):
        for block in page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]:
            for line in block.get("lines", []):
                spans = [span for span in line["spans"] if span["text"].strip()]

                if spans:
                    longest = max(spans, key=lambda span: len(span["text"]))
                    lines.append(_Line(
                        page=number,
                        size=round(longest["size"] * 2) / 2,
                        text=_clean("".join(span["text"] for span in line["spans"]))
                    ))

    return lines


def _by_number(lines: list[_Line], body: float) -> list[Chapter]:
    """
    Headings that say what they are, like "Chapter 3: Gauss's law".
    """
    found = {}

    for i, line in enumerate(lines):
        match = CHAPTER.fullmatch(line.text)

        if match and len(line.text) <= LONGEST_TITLE:
            key = (match["kind"].lower(), _number(match["number"]))
            found.setdefault(key, []).append((i, line, match["title"].strip()))

    # A page with many of them is a table of contents.
    on_page = Counter(
        page
        for places in found.values()
        for page in {line.page for _, line, _ in places}
    )

    chapters = []

    for (kind, number), places in sorted(found.items(), key=lambda item: item[0][1]):
        places = [place for place in places if on_page[place[1].page] < 3]

        if not places:
            continue

        # The heading is larger than the same words at the top of each page.
        largest = max(line.size for _, line, _ in places)

        if largest <= body * 1.1:
            continue

        i, line, title = next(place for place in places if place[1].size == largest)
        title = title or _title_after(lines, i, body)

        chapters.append(Chapter(_label(kind, number, title), line.page))

    pages = [chapter.page for chapter in chapters]

    if len(chapters) < 2 or pages != sorted(set(pages)):
        return []

    return chapters


def _label(kind: str, number: int, title: str) -> str:

    label = f"{kind.capitalize()} {number}"

    return f"{label}: {title.strip()}" if title.strip() else label


def _title_after(lines: list[_Line], i: int, body: float) -> str:

    # "Chapter 3" often stands alone, with the title in the next lines.
    title = []

    for line in lines[i + 1:i + 4]:
        if line.page != lines[i].page or line.size <= body * 1.1:
            break

        if title and line.size != size:
            break

        size = line.size
        title.append(line.text)

    return " ".join(title)[:LONGEST_TITLE]


def _by_size(lines: list[_Line], body: float, pages: int) -> list[Chapter]:
    """
    Headings in the same large letters, each on its own page.
    """
    headings = {}
    previous = None

    for line in lines:
        if line.size >= body * 1.3:
            same = headings.setdefault(line.size, [])

            # A long title has more than one line.
            if previous and previous.page == line.page and previous.size == line.size:
                same[-1] = _Line(line.page, line.size, f"{same[-1].text} {line.text}")
            else:
                same.append(line)

        previous = line

    for size in sorted(headings, reverse=True):
        same = [
            line for line in headings[size]
            if len(line.text) <= LONGEST_TITLE and sum(c.isalpha() for c in line.text) >= 3
        ]
        times = Counter(line.text.lower() for line in same)
        same = [line for line in same if times[line.text.lower()] == 1]

        # On a cover, there is something larger above or below it.
        if same and same[0].page == 1 and any(
            line.page == 1 and line.size > size for line in lines
        ):
            same = same[1:]

        if len(same) < 3:
            continue

        on_own_page = len({line.page for line in same}) == len(same)

        if on_own_page and pages / len(same) >= FEWEST_PAGES_EACH:
            return [Chapter(line.text, line.page) for line in same]

        return []

    return []


def _number(text: str) -> int:

    if text.isdigit():
        return int(text)

    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    digits = [values[letter] for letter in text.upper()]

    return sum(
        -digit if any(digit < later for later in digits[i + 1:]) else digit
        for i, digit in enumerate(digits)
    )


def _clean(text: str) -> str:

    # Old PDFs have control characters and soft hyphens in titles.
    return re.sub(r"[\s\x00-\x1f\u00ad\ufeff]+", " ", text).strip()
