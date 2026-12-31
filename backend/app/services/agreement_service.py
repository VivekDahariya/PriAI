import re

from app.generation.generator import Generator
from app.generation.templates import AGREE_TEMPLATE, COMPARE_TEMPLATE, SHORT_ANSWER_TEMPLATE
from app.retrieval.confidence import MARGIN
from app.services.source_service import SourceService, describe

MOST_FILES = 3
CHUNKS_PER_FILE = 2

NUMBER_WORDS = {
    word: number
    for number, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve".split()
    )
}


class AgreementService:
    """
    Checks if files give different answers to the same question.

    A small model misses this when it reads all files together, so each file
    is asked on its own and the short answers are compared. Numbers are
    compared by code, because the model finds 1774 and 1775 the same.
    """

    def __init__(self, generator: Generator, source_service: SourceService):

        self.generator = generator
        self.source_service = source_service

    def check(
        self,
        question: str,
        chunks: list[dict],
        confidence: dict
    ) -> list[dict]:
        """
        Return what each file says, or nothing if they agree.
        """

        files = self._files(chunks, confidence)

        if len(files) < 2:
            return []

        answers = []

        for file_chunks in files:

            answer = self._short_answer(question, file_chunks)

            if answer:
                answers.append((answer, file_chunks))

        if not any(
            self._differ(question, first, second)
            for i, first in enumerate(answers)
            for second in answers[i + 1:]
        ):
            return []

        result = []

        for answer, file_chunks in answers:

            chunk = _chunk_with(answer, file_chunks)
            found = self.source_service.find(f"{question} {answer}", [chunk])

            result.append(
                {
                    **(found[0] if found else describe(chunk, "")),
                    "says": answer
                }
            )

        return result

    def _files(self, chunks: list[dict], confidence: dict) -> list[list[dict]]:

        if confidence["level"] != "high":
            return []

        files = {}

        for chunk in chunks:
            if chunk["retrieval_score"] >= confidence["cutoff"] - MARGIN:
                files.setdefault(chunk.get("source"), []).append(chunk)

        return [
            file_chunks[:CHUNKS_PER_FILE]
            for file_chunks in list(files.values())[:MOST_FILES]
        ]

    def _short_answer(self, question: str, chunks: list[dict]) -> str | None:

        text = _join(chunks)

        answer = self.generator.generate(
            f"{text}\n\nQuestion: {question}",
            system=SHORT_ANSWER_TEMPLATE,
            most_tokens=40
        ).strip(" .\n")

        if not answer or "NONE" in answer:
            return None

        # An answer that is not in the text is the model's own knowledge.
        return answer if _is_from(answer, question, text) else None

    def _differ(
        self,
        question: str,
        first_file: tuple[str, list[dict]],
        second_file: tuple[str, list[dict]]
    ) -> bool:

        first, first_chunks = first_file
        second, second_chunks = second_file

        by_number = compare_numbers(first, second)

        if by_number is not None:
            return by_number == "different"

        if first.lower() in second.lower() or second.lower() in first.lower():
            return False

        verdict = self.generator.generate(
            f"Question: {question}\nAnswer 1: {first}\nAnswer 2: {second}",
            system=COMPARE_TEMPLATE,
            most_tokens=5
        )

        # A short answer can be read wrong from its file. Then the file still
        # agrees with what the other one says.
        return (
            verdict.upper().startswith("DIFFERENT")
            and not self._agrees(question, first_chunks, second)
            and not self._agrees(question, second_chunks, first)
        )

    def _agrees(self, question: str, chunks: list[dict], answer: str) -> bool:

        reply = self.generator.generate(
            f"{_join(chunks)}\n\nQuestion: {question}\nAnswer: {answer}\n\n"
            "Does the text agree with this answer?",
            system=AGREE_TEMPLATE,
            most_tokens=3
        )

        return reply.upper().startswith("YES")


def _join(chunks: list[dict]) -> str:

    return "\n\n".join(chunk["text"] for chunk in chunks)


def compare_numbers(first: str, second: str) -> str | None:
    """
    Return "same" or "different" if both answers are one number of the same
    kind. Return None if they are something else.
    """

    numbers = [_numbers(first), _numbers(second)]

    if not all(numbers):
        return None

    if set(numbers[0]) & set(numbers[1]):
        return "same"

    if any(len(set(found)) != 1 for found in numbers):
        return None

    a, b = numbers[0][0], numbers[1][0]

    if _is_rounded(a, b) or _is_rounded(b, a):
        return "same"

    units = [_words(first), _words(second)]

    # "100 degrees Celsius" and "373 K" need more than comparing numbers.
    if all(units) and not units[0] & units[1]:
        return None

    return "different"


def _numbers(text: str) -> list[str]:

    # The 2 in "m/s2" or "x^2" is part of the unit.
    found = re.findall(r"(?<![\w^.])\d+(?:,\d{3})*(?:\.\d+)?", text)

    if found:
        return [f"{number.replace(',', '')}" for number in found]

    return [
        str(NUMBER_WORDS[word])
        for word in re.findall(r"[a-z]+", text.lower())
        if word in NUMBER_WORDS
    ]


def _is_rounded(short: str, long: str) -> bool:

    decimals = len(short.partition(".")[2])

    if decimals >= len(long.partition(".")[2]):
        return False

    # 3.14159 is 3.14, but g = 9.8 and g = 10 are two different choices.
    return long.startswith(short) or (
        decimals > 0 and f"{float(long):.{decimals}f}" == short
    )


def _words(text: str) -> set[str]:

    return {
        word.rstrip("s") or word
        for word in re.findall(r"[^\W\d_]+", text.lower())
        if word not in NUMBER_WORDS
    }


def _is_from(answer: str, question: str, text: str) -> bool:

    known = _words(text) | _words(question)
    words = _words(answer)
    numbers = set(_numbers(answer))

    return (
        numbers <= set(_numbers(text)) | {str(n) for w, n in NUMBER_WORDS.items() if w in text.lower()}
        and len(words & known) >= 0.8 * len(words)
    )


def _chunk_with(answer: str, chunks: list[dict]) -> dict:

    words = _words(answer) | set(_numbers(answer))

    return max(
        chunks,
        key=lambda chunk: len(words & (_words(chunk["text"]) | set(_numbers(chunk["text"]))))
    )
