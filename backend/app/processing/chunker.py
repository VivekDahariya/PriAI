import re


def split_sentences(text: str) -> list[tuple[int, str]]:
    """
    Split cleaned text into (start position, sentence) pairs.

    This is intentionally lightweight and deterministic.
    It avoids introducing a heavyweight NLP dependency at this stage.
    """
    sentences = []
    start = 0

    breaks = [
        (match.start(), match.end())
        for match in re.finditer(r"(?<=[.!?])\s+", text)
    ]

    for end, next_start in [*breaks, (len(text), len(text))]:
        part = text[start:end]
        sentence = part.strip()

        if sentence:
            sentences.append((start + part.index(sentence), sentence))

        start = next_start

    return sentences


def chunk_text(
    text: str,
    chunk_size: int = 600,
    overlap: int = 100,
) -> list[str]:
    return [
        chunk
        for chunk, _, _ in chunk_text_with_positions(text, chunk_size, overlap)
    ]


def chunk_text_with_positions(
    text: str,
    chunk_size: int = 600,
    overlap: int = 100,
) -> list[tuple[str, int, int]]:
    """
    Create sentence-aware chunks as (chunk, start, end).

    We try to keep complete sentences together instead of
    cutting arbitrary character ranges in the middle of words.

    chunk_size:
        Approximate maximum number of characters per chunk.

    overlap:
        Approximate character overlap between neighboring chunks.
    """
    chunks = []
    current = []
    length = 0

    def add_current():
        last_start, last_sentence = current[-1]
        chunks.append((
            " ".join(sentence for _, sentence in current),
            current[0][0],
            last_start + len(last_sentence),
        ))

    for start, sentence in split_sentences(text):

        if current and length + 1 + len(sentence) > chunk_size:
            add_current()

            # Repeat the last sentences that fit in the overlap.
            kept = []
            length = 0

            for previous in reversed(current):
                if length + len(previous[1]) + 1 > overlap:
                    break
                kept.insert(0, previous)
                length += len(previous[1]) + 1

            current = kept

        # A single sentence longer than a chunk is cut into pieces.
        if not current and len(sentence) > chunk_size:
            for cut in range(0, len(sentence), chunk_size - overlap):
                piece = sentence[cut:cut + chunk_size]
                chunks.append((piece, start + cut, start + cut + len(piece)))

            length = 0
            continue

        if current:
            length += 1

        current.append((start, sentence))
        length += len(sentence)

    if current:
        add_current()

    return chunks
