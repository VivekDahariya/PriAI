"""
Finds the figures of a PDF that have a caption, like "Fig. 2.3: A lens".

The caption is what a figure is found by later, so pictures without one are
skipped. Many of those are logos or decoration anyway.
"""

import re
from dataclasses import dataclass

import fitz

LONGEST_CAPTION = 400

CAPTION = re.compile(
    r"(?P<kind>fig(?:ure)?\.?|diagram|illustration|table)\s*(?P<number>(?>[A-Z]?\d+(?:[.\-]\d+)*[a-z]?))(?P<end>\s*[.:–—|-]|\s|$)\s*(?P<text>.*)",
    re.IGNORECASE | re.DOTALL
)

# In points. A printed line is about 12 high.
SMALLEST_SIDE = 36
FARTHEST_ABOVE_OR_BELOW = 60
FARTHEST_BESIDE = 140
MARGIN = 5

# From the end of a line to the name of what it points at.
FARTHEST_LABEL = 6

# Between "(a)" and "(b)" of the same figure. Parts are only joined if there
# is no paragraph and no other caption between them.
GAP_BETWEEN_PARTS = 75

# Text with this many words is a paragraph, not a label in a figure.
PARAGRAPH = 15

# A box with more words than this is text with a frame around it.
MOST_WORDS_INSIDE = 120

# Numbers and letters in a figure are not words.
WORD = re.compile(r"[^\W\d_]{3,}")


@dataclass
class _Part:
    area: fitz.Rect
    # Only a box with text in it. It can be a part of a figure, but not all of it.
    is_frame: bool


@dataclass
class Figure:
    # Counted from 1, as PDF viewers do.
    page: int
    caption: str
    # left, top, right, bottom in points
    box: tuple[float, float, float, float]


def find_figures(document: fitz.Document) -> list[Figure]:

    return [
        figure
        for number, page in enumerate(document, start=1)
        for figure in _on_page(page, number)
    ]


def draw_figure(document: fitz.Document, page: int, box: list[float], width: int = 1000) -> bytes:
    """
    Return the figure as a PNG that is as wide as asked, or a bit narrower.
    """
    area = fitz.Rect(box)
    scale = min(width / area.width, 4)

    return document[page - 1].get_pixmap(
        matrix=fitz.Matrix(scale, scale),
        clip=area,
        alpha=False
    ).tobytes("png")


def _on_page(page: fitz.Page, number: int) -> list[Figure]:

    blocks = [
        (fitz.Rect(block[:4]), block[4])
        for block in page.get_text("blocks") if block[6] == 0
    ]
    captions = [
        (area, text) for area, block in blocks if (text := _caption(block))
    ]

    # Reading the drawings of a page is slow, and most pages have no figure.
    if all(_is_table(text) for _, text in captions):
        return []

    texts = [
        (area, len(WORD.findall(text))) for area, text in blocks
        if not any(area == caption for caption, _ in captions)
    ]
    parts = _parts(page, texts)
    paragraphs = [area for area, words in texts if words >= PARAGRAPH]
    labels = [area for area, words in texts if words < PARAGRAPH]

    # The nearest pairs first, so two captions never get the same part.
    pairs = sorted(
        (part.is_frame, gap, i, j)
        for i, (caption, _) in enumerate(captions)
        for j, part in enumerate(parts)
        if min(part.area.width, part.area.height) >= SMALLEST_SIDE
        and (gap := _gap(caption, part.area)) is not None
    )
    first_part = {}

    for _, _, i, j in pairs:
        if i not in first_part and j not in first_part.values():
            first_part[i] = j

    free = {
        j for j, part in enumerate(parts)
        if j not in first_part.values()
    }
    figures = []

    for i, j in sorted(first_part.items()):
        caption, text = captions[i]

        # A table's caption is only used to know which part is not a figure.
        if _is_table(text):
            continue

        box = fitz.Rect(parts[j].area)
        is_frame = parts[j].is_frame

        # Figures are often drawn as several pictures next to each other.
        grown = True

        while grown:
            grown = False

            for k in sorted(free):
                near = _grow(parts[k].area, GAP_BETWEEN_PARTS)
                together = box | parts[k].area

                if near.intersects(box) and not any(
                    _overlap(together, other) > 0.2
                    for other in [*paragraphs, *(area for area, _ in captions)]
                ):
                    box = together
                    is_frame = False
                    free.discard(k)
                    grown = True

        if is_frame:
            continue

        # Those that touch it, one after the other: first the numbers of an axis,
        # then its title.
        for label in labels:
            if _grow(label, 3).intersects(box):
                box |= label

        # Then those a little further away, but not what is next to them.
        near = _grow(box, FARTHEST_LABEL)

        for label in labels:
            if near.intersects(label):
                box |= label

        box = _grow(box, MARGIN) & page.rect

        figures.append(Figure(number, text, tuple(round(side, 1) for side in _without(caption, box))))

    return figures


def _without(caption: fitz.Rect, box: fitz.Rect) -> fitz.Rect:
    """
    The caption is shown as text, so cut it off, on the side where least is lost.
    """
    if not box.intersects(caption):
        return box

    cuts = [
        fitz.Rect(box.x0, box.y0, box.x1, caption.y0),
        fitz.Rect(box.x0, caption.y1, box.x1, box.y1),
        fitz.Rect(box.x0, box.y0, caption.x0, box.y1),
        fitz.Rect(caption.x1, box.y0, box.x1, box.y1)
    ]

    return max(cuts, key=lambda cut: max(cut.width, 0) * max(cut.height, 0))


def _is_table(caption: str) -> bool:

    return caption.lower().startswith("table")


def _caption(block: str) -> str | None:

    # Words that are cut in two at the end of a line.
    text = re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", block)
    text = " ".join(text.split())
    match = CAPTION.match(text)

    if not match:
        return None

    # "Figure 2 shows that ..." is a sentence about a figure.
    if not match["end"].strip() and match["text"][:1].islower():
        return None

    return text[:LONGEST_CAPTION]


def _parts(page: fitz.Page, texts: list[tuple[fitz.Rect, int]]) -> list[_Part]:

    # Without the colour behind a paragraph, or every figure on it is lost.
    drawings = [
        drawing for drawing in page.get_drawings()
        if not any(
            words >= PARAGRAPH and drawing["rect"].contains(text) for text, words in texts
        )
    ]

    # Each with the number of lines and shapes it is made of.
    areas = [(fitz.Rect(image["bbox"]), None) for image in page.get_image_info()]
    areas += [
        (area, sum(area.contains(drawing["rect"]) for drawing in drawings))
        for area in page.cluster_drawings(drawings=drawings, x_tolerance=8, y_tolerance=8)
    ]

    parts = []

    for area, shapes in areas:
        area &= page.rect

        # A scale beside a plot is narrow, but a line across the page is flat.
        if max(area.width, area.height) < SMALLEST_SIDE or min(area.width, area.height) < 8:
            continue

        if area.get_area() > 0.9 * page.rect.get_area():
            continue

        words = sum(count for text, count in texts if area.contains(text))

        if words <= MOST_WORDS_INSIDE:
            parts.append(_Part(area, is_frame=bool(words) and shapes is not None and shapes <= 2))

    return parts


def _gap(caption: fitz.Rect, part: fitz.Rect) -> float | None:
    """
    How far a caption is from a picture above, below or beside it, or None if
    that is too far to belong together.
    """
    is_over = min(caption.x1, part.x1) > max(caption.x0, part.x0)
    is_beside = min(caption.y1, part.y1) > max(caption.y0, part.y0)

    if is_over and is_beside:
        return 0

    if is_over:
        gap, farthest = max(caption.y0 - part.y1, part.y0 - caption.y1), FARTHEST_ABOVE_OR_BELOW

    elif is_beside:
        gap, farthest = max(caption.x0 - part.x1, part.x0 - caption.x1), FARTHEST_BESIDE

    else:
        return None

    return gap if gap <= farthest else None


def _overlap(box: fitz.Rect, other: fitz.Rect) -> float:

    return (box & other).get_area() / other.get_area() if box.intersects(other) and other.get_area() else 0


def _grow(box: fitz.Rect, by: float) -> fitz.Rect:

    return box + (-by, -by, by, by)
