"""
Leaves out what the model says from its own knowledge.

If a topic is only mentioned in the files, a small model likes to explain it
anyway. Asking it to check itself does not help: it often says no to what is
written there, and yes to what is not. So the words of each sentence are
compared with the texts it was given.

Measured on 200 sentences of real answers: all 14 invented sentences were
left out. So were a few where the model added its own remarks to a true part.
"""

import re
from collections.abc import Iterable, Iterator
from os.path import commonprefix

import spacy

# A sentence is left out if at most half of its words are known, and enough
# of them are new. Other words for the same thing stay well above that.
SMALLEST_KNOWN_SHARE = 0.5
FEWEST_NEW_WORDS = 3

WORD_KINDS = {"NOUN", "PROPN", "VERB", "ADJ", "ADV"}

# What an answer can call the files themselves.
FILE_WORDS = {"document", "file", "text"}

# Words that build an explanation about any topic. They are no facts, so they do
# not count as something new.
EXPLAINING_WORDS = set("""
    allow approach call case certain common concept different do example first form general
    good help idea important instance involve kind large main make many mean method
    name new number part particular possible refer same second several similar simple
    small specific technique term thing type use useful various way work
""".split())

# An example repeats many words of the topic, so an invented one looks known.
# What counts is what it is about, like the cats in "For example, a model that
# knows cats". One such thing can be another word for something in the texts.
EXAMPLE = re.compile(
    r"\b(?:(?:for|an|another|one) (?:example|instance)|examples?:|imagine|suppose|consider)(?!\w)|\be\.g\.",
    re.IGNORECASE
)
LISTED_EXAMPLE = re.compile(r"\b(?:such as|like)\b", re.IGNORECASE)
FEWEST_NEW_THINGS = 2

# These go on with the example before them.
SAME_EXAMPLE = re.compile(
    r"\W*(?:in (?:this|that|such an?) (?:case|example|scenario|situation)|here,|this example)\b",
    re.IGNORECASE
)

# ", as stated in the letter" says nothing about the topic.
REPORTING = re.compile(
    r",?\s*\bas (?:\w+ )?(?:stated|mentioned|described|shown|given|written|noted|discussed|listed)\b.*$",
    re.IGNORECASE | re.DOTALL
)

# The end of a sentence or a line. The point in "Ms. Rao", "Rs. 500" or "1. "
# is not one.
SENTENCE_END = re.compile(
    r"(?<!\b[A-Z]\.)(?<!\b(?:Mr|Ms|Dr|Rs|No|St|vs)\.)(?<!\b(?:Mrs|Fig|etc|e\.g|i\.e)\.)(?<!\bProf\.)"
    r"(?<!^\d\.)(?<!\n\d\.)(?<=[.!?])[ \t]+(?=\S)|\n+(?=\S)"
)

# "The texts say that ..." is about how PriAI works, not about the topic. So is
# "The main statement is that ...", which repeats the instructions.
MENTION = re.compile(
    r"^(\s*(?:[-*•]\s*)?)(?:(?:The|These) (?:(?:given|provided) )?texts? (?:also )?"
    r"(?:say|state|mention|explain|describe|indicate|suggest)s?|The main statement is) that (\w)"
)

BULLET = re.compile(r"\s*(?:[-*•]|\d+[.)])\s*")


class SupportService:

    def __init__(self):

        # The parser of the build does not give the basic form of a word, and
        # this one does not have to know how sentences are built.
        self.nlp = spacy.load("en_core_web_sm", exclude=["parser", "ner"])

    def keep_supported(
        self,
        pieces: Iterator[str],
        question: str,
        chunks: list[dict],
        left_out: list[str]
    ) -> Iterator[str]:
        """
        Pass an answer on sentence by sentence, without those that the texts
        do not support. They are added to left_out.
        """

        known = self._known_words(question, chunks)

        # Repeating the question supports nothing.
        asked = {word.lemma_.lower() for word in self.nlp(question)}

        # The start of a point whose first sentence was left out.
        bullet = ""

        # There is something before this sentence on the same line.
        is_in_line = False

        is_in_invented_example = False

        for sentence in by_sentence(pieces):

            line_break = sentence[len(sentence.rstrip("\n")):]

            is_invented_example = (
                self._is_invented_example(sentence, known)
                or (is_in_invented_example and bool(SAME_EXAMPLE.match(sentence)))
            )
            is_in_invented_example = is_invented_example

            if not is_invented_example and self._is_supported(sentence, known, asked):

                yield bullet + MENTION.sub(
                    lambda start: start[1] + start[2].upper(), sentence
                )

                is_in_line = True

            else:

                left_out.append(sentence.strip())

                if is_in_line and line_break:
                    yield line_break

                elif start := BULLET.match(sentence):
                    bullet = start[0]

            if is_in_line or line_break:
                bullet = ""

            if line_break:
                is_in_line = False

    def _known_words(self, question: str, chunks: list[dict]) -> set[str] | None:

        text = "\n\n".join([
            question,
            *(chunk["text"] for chunk in chunks),
            *(
                str(chunk.get(key) or "").replace("_", " ")
                for chunk in chunks
                for key in ("name", "source", "chapter", "sheet")
            )
        ])

        # The parser only knows English.
        if not _is_latin(text):
            return None

        # Capital letters can hide what a word is, as in "RATES".
        parsed = self.nlp(f"{text}\n{text.lower()}")

        return (
            FILE_WORDS
            | {word.lemma_.lower() for word in parsed}
            | {word.lower_ for word in parsed}
            | set(re.findall(r"[^\W\d_]+", text.lower()))
        )

    def _is_invented_example(self, sentence: str, known: set[str] | None) -> bool:

        if known is None or not _is_latin(sentence):
            return False

        if EXAMPLE.search(sentence):
            example = sentence

        elif listed := LISTED_EXAMPLE.search(sentence):
            example = sentence[listed.end():]

        else:
            return False

        new = _families(
            word.lemma_.lower() for word in self.nlp(example)
            if word.is_alpha
            and word.pos_ in ("NOUN", "PROPN")
            and word.lower_ not in known
            and word.lemma_.lower() not in known | EXPLAINING_WORDS
            and not _has_relative(word.lemma_.lower(), known)
        )

        return len(new) >= FEWEST_NEW_THINGS

    def _is_supported(
        self,
        sentence: str,
        known: set[str] | None,
        asked: set[str]
    ) -> bool:

        if known is None or not _is_latin(sentence):
            return True

        words = {
            word.lower_: word.lemma_.lower()
            for word in self.nlp(REPORTING.sub("", BULLET.sub("", sentence, count=1)))
            if word.is_alpha
            and not word.is_stop
            and word.pos_ in WORD_KINDS
            and word.lemma_.lower() not in asked
        }

        supported = _families(
            lemma for word, lemma in words.items()
            if lemma in known or word in known or _has_relative(lemma, known)
        )

        new = _families(
            lemma for lemma in words.values()
            if lemma not in EXPLAINING_WORDS and not _has_relative(lemma, supported)
        )

        return (
            len(new) < FEWEST_NEW_WORDS
            or len(supported) > SMALLEST_KNOWN_SHARE * (len(supported) + len(new))
        )


def _families(words: Iterable[str]) -> list[str]:
    """One word for each family, like "reliable" and "reliability"."""

    families = []

    for word in words:
        if not _has_relative(word, families):
            families.append(word)

    return families


def _has_relative(word: str, others: Iterable[str]) -> bool:

    return any(
        word == other
        or (
            word[:5] == other[:5]
            and len(commonprefix((word, other))) >= max(5, min(len(word), len(other)) - 2)
        )
        for other in others
    )


def by_sentence(pieces: Iterator[str]) -> Iterator[str]:

    waiting = ""

    for piece in pieces:

        waiting += piece

        while found := SENTENCE_END.search(waiting):

            yield waiting[:found.end()]

            waiting = waiting[found.end():]

    if waiting:
        yield waiting


def _is_latin(text: str) -> bool:

    letters = [letter for letter in text if letter.isalpha()]

    return sum(letter < "\u0250" for letter in letters) >= len(letters) / 2
