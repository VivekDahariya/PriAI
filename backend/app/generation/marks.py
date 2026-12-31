import re

MOST_MARKS = 20

# "for 5 marks", "(5 marks)", "in 5 marks", "5-mark answer", "[5 marks]"
PATTERN = re.compile(
    r"[(\[]?\s*\b(?:(?:for|in|of|worth)\s+)?(\d{1,2})[\s-]*marks?\b(?:\s+(?:answer|question))?\s*[)\]]?",
    re.IGNORECASE
)

# Questions for one fact, or for yes or no.
SHORT_QUESTION = re.compile(
    r"\W*(?:who|whom|whose|when|where|how (?:many|much|long|old|often|far|big|high|tall|large)"
    r"|is|are|was|were|do|does|did|has|have|had|can|could|will|would|should|may|must)\b",
    re.IGNORECASE
)

# "What is rebasing?" and "What is a lens?" are about an idea. "What is the
# rent?" can be too, but is often about one fact.
QUESTION_ABOUT_AN_IDEA = re.compile(
    r"\W*(?:explain|describe|define|discuss|compare|summari[sz]e|how|why"
    r"|what(?: is|\'s| are) (?!(?:the|my|your|his|her|its|our|their|this|that|these|those)\b))",
    re.IGNORECASE
)

# Longer ones do more than name the fact.
MOST_WORDS_FOR_A_FACT = 14


def is_the_whole_answer(question: str, sentence: str) -> bool:
    """
    Tell if the first sentence of an answer already gives the one fact that was
    asked for: a number or a name that is not in the question.

    A small model does not stop there by itself. It goes on with things that
    nobody asked, and some of them are wrong.
    """
    if QUESTION_ABOUT_AN_IDEA.match(question) or len(sentence.split()) > MOST_WORDS_FOR_A_FACT:
        return False

    asked = question.lower()

    # The first word always has a capital letter.
    facts = re.findall(r"\d[\d.,/]*|(?<=\s)[A-Z][\w-]*", sentence)

    return any(fact.lower().rstrip(".,") not in asked for fact in facts)


def read_marks(question: str) -> tuple[str, int | None]:
    """
    Split "Explain Gauss's law for 5 marks" into the question and its marks.

    The marks only say how long the answer should be, so they must not
    influence what is searched for.
    """
    found = PATTERN.search(question)

    if not found:
        return question, None

    marks = int(found[1])
    rest = (question[:found.start()] + " " + question[found.end():])
    rest = re.sub(r"\s+([?.!,])", r"\1", " ".join(rest.split())).strip(" ,;:-")

    # "How many get 5 marks?" and "Who got 40 marks?" are about marks.
    if not 1 <= marks <= MOST_MARKS or len(rest.split()) < 2 or _asks_about_marks(question, found):
        return question, None

    return rest, marks


def _asks_about_marks(question: str, found: re.Match) -> bool:

    says_so = re.search(r"\b(for|in|of|worth)\b|[(\[-]", found[0], re.IGNORECASE)
    at_an_end = (
        not question[found.end():].strip(" ?.!")
        or not question[:found.start()].strip()
    )

    return not (says_so and at_an_end)


def is_explained(question: str, marks: int | None) -> bool:

    return marks is None and not SHORT_QUESTION.match(question)


def length_rule(marks: int | None, explain: bool = False) -> str:

    # Asking a small model for an example or for more detail makes it invent
    # some, so it is only asked to explain what is there.
    if marks is None and explain:
        return (
            "If the question asks for one fact, like a name, a number or a date, "
            "answer in one sentence. Otherwise explain it in 3 or 4 sentences: the "
            "main statement first, then what the texts say about how it works and "
            "why. Use simple words of your own. If the texts say less, write fewer "
            "sentences, and add nothing yourself."
        )

    if marks is None:
        return "Answer in one sentence, or in a few if the question needs it."

    if marks == 1:
        return "Answer in one sentence."

    return (
        f"Answer for {marks} marks: up to {marks} different points, the main "
        "statement first. Write each point as a complete sentence on its own "
        "line, starting with \"- \". If the texts have fewer points, give fewer, and add nothing yourself."
    )
