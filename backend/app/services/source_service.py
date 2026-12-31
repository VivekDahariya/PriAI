import re
from pathlib import Path

import numpy

from app.processing.chunker import split_sentences
from app.utils.file_manager import original_name


class SourceService:
    """
    Finds which of the texts an answer came from, and the sentence in them.

    The model saw up to eight texts, but usually used one or two. Asking a
    small model to name them is unreliable, so its answer is compared with
    every sentence it saw.
    """

    def __init__(self, embedding_model):

        self.embedding_model = embedding_model

    def find(self, answer: str, chunks: list[dict]) -> list[dict]:
        """Return the sources, that of the first sentence first."""

        claims = _sentences(answer)

        sentences = [
            (chunk, sentence)
            for chunk in chunks
            for sentence in _sentences(chunk["text"])
        ]

        if not claims or not sentences:
            return []

        vectors = numpy.asarray(
            self.embedding_model.encode(
                claims + [sentence for _, sentence in sentences]
            )
        )
        scores = vectors[:len(claims)] @ vectors[len(claims):].T

        for row, claim in enumerate(claims):
            for column, (_, sentence) in enumerate(sentences):
                scores[row, column] += _shared_numbers(claim, sentence)

        sources = {}

        # The first of equals wins, which is the text that ranked higher.
        for column in scores.argmax(axis=1):

            chunk, sentence = sentences[column]
            sources.setdefault(id(chunk), describe(chunk, sentence))

        return list(sources.values())


def _sentences(text: str) -> list[str]:

    # Lines of a PDF end in the middle of sentences, so only empty lines and
    # the points of a list are breaks.
    return [
        sentence
        for part in re.split(r"\n\s*\n|\n(?=- )|^- ", text)
        for _, sentence in split_sentences(part.removeprefix("- "))
        if any(letter.isalnum() for letter in sentence)
    ]


def _shared_numbers(claim: str, sentence: str) -> float:

    # Sentences about 1774 and 1775 mean nearly the same to the model that
    # compares them, but only one of them can be the source.
    numbers = set(re.findall(r"\d+(?:[.,]\d+)*", claim))

    if not numbers:
        return 0

    found = set(re.findall(r"\d+(?:[.,]\d+)*", sentence))

    return 0.1 * len(numbers & found) / len(numbers)


def describe(chunk: dict, key: str) -> dict:
    """What the app shows about a source. key is the sentence that matters."""

    return {
        "file": chunk.get("name") or original_name(chunk.get("source") or "Unknown file"),
        "place": _place(chunk),
        "chapter": chunk.get("chapter"),
        "text": chunk["text"],
        "key": key
    }


def file_title(name: str) -> str:

    return Path(name).stem


def _place(chunk: dict) -> str:

    if chunk.get("page"):
        return _span("page", chunk["page"], chunk.get("last_page"))

    if chunk.get("sheet"):
        rows = _span("row", chunk["row"], chunk.get("last_row"))
        return f"{chunk['sheet']}, {rows}"

    return f"part {(chunk.get('chunk') or 0) + 1}"


def _span(thing: str, first: int, last: int | None) -> str:

    if last is None or last == first:
        return f"{thing} {first}"

    return f"{thing}s {first}–{last}"
