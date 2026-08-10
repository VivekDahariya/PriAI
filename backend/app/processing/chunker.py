import re


def split_sentences(text: str) -> list[str]:
    """
    Split cleaned text into sentences.

    This is intentionally lightweight and deterministic.
    It avoids introducing a heavyweight NLP dependency at this stage.
    """

    sentences = re.split(
        r"(?<=[.!?])\s+",
        text.strip()
    )

    return [
        sentence.strip()
        for sentence in sentences
        if sentence.strip()
    ]


def chunk_text(
    text: str,
    chunk_size: int = 600,
    overlap: int = 100,
):
    """
    Create sentence-aware chunks.

    We try to keep complete sentences together instead of
    cutting arbitrary character ranges in the middle of words.

    chunk_size:
        Approximate maximum number of characters per chunk.

    overlap:
        Approximate character overlap between neighboring chunks.
    """

    sentences = split_sentences(text)

    if not sentences:
        return []

    chunks = []

    current_sentences = []
    current_length = 0

    for sentence in sentences:

        sentence_length = len(sentence)

        # -------------------------------------------------
        # Normal case: sentence fits in current chunk
        # -------------------------------------------------

        if (
            current_sentences
            and
            current_length + 1 + sentence_length
            > chunk_size
        ):

            chunks.append(
                " ".join(current_sentences)
            )

            # ---------------------------------------------
            # Preserve sentence-based overlap
            # ---------------------------------------------

            overlap_sentences = []
            overlap_length = 0

            for previous in reversed(
                current_sentences
            ):

                if (
                    overlap_length
                    + len(previous)
                    + 1
                    > overlap
                ):
                    break

                overlap_sentences.insert(
                    0,
                    previous
                )

                overlap_length += (
                    len(previous) + 1
                )

            current_sentences = (
                overlap_sentences
            )

            current_length = (
                overlap_length
            )

        # -------------------------------------------------
        # Very long individual sentence
        # -------------------------------------------------

        if (
            not current_sentences
            and sentence_length > chunk_size
        ):

            start = 0

            while start < sentence_length:

                end = start + chunk_size

                chunks.append(
                    sentence[start:end]
                )

                start += (
                    chunk_size - overlap
                )

            current_sentences = []
            current_length = 0

            continue

        # -------------------------------------------------
        # Add sentence to current chunk
        # -------------------------------------------------

        if current_sentences:

            current_length += 1

        current_sentences.append(
            sentence
        )

        current_length += sentence_length

    # -----------------------------------------------------
    # Flush final chunk
    # -----------------------------------------------------

    if current_sentences:

        chunks.append(
            " ".join(current_sentences)
        )

    return chunks