import re

import numpy

from app.storage.chroma import ChromaVectorStore
from app.utils.file_manager import original_name

MOST_FIGURES = 2

# The first sources are about the main statement. A long answer has more, and
# then every figure of a chapter would be near one of them.
MOST_SOURCES = 3

# A figure stands near the text about it, but often on the page before or after.
MOST_PAGES_AWAY = 2

# Measured on questions about five real books. A wrong picture is worse than
# none, and a second one has to fit even better.
GOOD_FIT = 0.68
VERY_GOOD_FIT = 0.74

FOR_EACH_PAGE_AWAY = 0.03
IF_NAMED = 0.05

# "Fig. 2.3" and "Figure 2.3" are the same figure.
NAME = re.compile(
    r"\b(?:fig(?:ure)?s?\.?|diagram|illustration)\s*([A-Z]?\d+(?:[.\-]\d+)*[a-z]?)",
    re.IGNORECASE
)


class FigureService:
    """
    Finds the figures that belong to an answer.

    A figure has to stand near the text that the answer came from, and what
    is written under it has to be about the question. Only one of both is not
    enough: books have many figures on one page, and many about one subject.
    """

    def __init__(self, embedding_model):

        self.embedding_model = embedding_model

    def find(
        self,
        ai_id: str,
        question: str,
        answer: str,
        sources: list[dict],
        chunks: list[dict]
    ) -> list[dict]:

        used = {source["text"] for source in sources[:MOST_SOURCES]}

        near = self._near(
            ai_id,
            [chunk for chunk in chunks if chunk["text"] in used and chunk.get("page")]
        )

        if not near:
            return []

        vectors = numpy.asarray(
            self.embedding_model.encode(
                [question, answer] + [_description(figure) for figure, _ in near]
            )
        )
        fits = (vectors[2:] @ vectors[0] + vectors[2:] @ vectors[1]) / 2

        best = sorted(
            (
                (float(fit) + bonus, figure)
                for fit, (figure, bonus) in zip(fits, near)
            ),
            key=lambda scored: -scored[0]
        )

        return [
            figure
            for place, (fit, figure) in enumerate(best[:MOST_FIGURES])
            if fit >= (GOOD_FIT if place == 0 else VERY_GOOD_FIT)
        ]

    def _near(self, ai_id: str, chunks: list[dict]) -> list[tuple[dict, float]]:

        store = ChromaVectorStore(ai_id)
        near = {}

        for source in dict.fromkeys(chunk["source"] for chunk in chunks):

            for position, figure in enumerate(store.figures_of(source)):

                for chunk in chunks:

                    if chunk["source"] != source:
                        continue

                    away = max(
                        chunk["page"] - figure["page"],
                        figure["page"] - (chunk.get("last_page") or chunk["page"]),
                        0
                    )

                    if away > MOST_PAGES_AWAY:
                        continue

                    is_named = _numbers(figure["caption"])[0] in _numbers(chunk["text"])
                    bonus = IF_NAMED * is_named - FOR_EACH_PAGE_AWAY * away

                    key = (source, position)

                    if key not in near or near[key][1] < bonus:
                        near[key] = (
                            {
                                "id": source,
                                "file": original_name(source),
                                "page": figure["page"],
                                "caption": figure["caption"],
                                "box": figure["box"]
                            },
                            bonus
                        )

        return list(near.values())


def _numbers(text: str) -> list[str]:

    return NAME.findall(text)


def _description(figure: dict) -> str:

    # "Figure 2.3:" says nothing about what it shows.
    caption = figure["caption"]

    return re.sub(r"^\W+", "", NAME.sub("", caption, count=1)) or caption
