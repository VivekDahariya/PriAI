import re
from pathlib import Path

from app.generation.marks import length_rule


class PromptBuilder:

    def __init__(self, nlp):

        # The loaded spaCy model.
        self.nlp = nlp

    def build(
        self,
        question: str,
        contexts: list[dict],
        marks: int | None = None,
        explain: bool = False
    ) -> str:

        texts = "\n\n".join(
            f"[{self._title(context)}]\n{context.get('text', '')}"
            for context in contexts
        )

        # In a long book, "this idea" is an idea and not the book.
        if contexts and contexts[0].get("is_whole_file"):
            question = self._about_the_document(question, texts)

        # Small models follow best what stands last.
        return f"{texts}\n\nQuestion: {question}\n{length_rule(marks, explain)}"

    def _title(self, context: dict) -> str:

        title = Path(context.get("name") or context.get("source") or "Text").stem

        if context.get("chapter"):
            title += f", {context['chapter']}"

        if context.get("page"):
            title += f", page {context['page']}"

        if context.get("sheet"):
            title += f", sheet {context['sheet']}"

        return title

    def _about_the_document(self, question: str, texts: str) -> str:
        """
        Turn "When was this certificate issued?" into "When was this document
        issued?" if there is no certificate in the texts.

        The user then means the document itself. A small model looks for the
        word, and says that the answer is not there.
        """

        # Without capitals, because the parser reads those as names.
        words = self.nlp(question.lower())

        for word in words:

            thing = word.head

            if (
                word.text in ("this", "that")
                and word.dep_ == "det"
                and thing.pos_ in ("NOUN", "PROPN")
                and thing.text not in ("document", "file")
                and not re.search(
                    rf"(?<!\w){re.escape(thing.text.removesuffix('s'))}",
                    texts,
                    re.IGNORECASE
                )
            ):
                start = word.idx + len(word)
                end = thing.idx + len(thing)

                return f"{question[:start]} document{question[end:]}"

        return question
