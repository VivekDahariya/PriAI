"""
Answers messages that are not questions about the files, like "hello".

Without this, a greeting is looked up in the files and not found there.
"""

import re
from collections.abc import Callable

GREETINGS = {
    "hi", "hii", "hey", "hello", "helo", "hlo", "yo", "hola", "namaste",
    "namaskar", "greetings", "good morning", "good afternoon", "good evening",
    "how are you", "how are you doing", "how r u", "whats up", "sup",
}

THANKS = {
    "thanks", "thank you", "thank u", "thankyou", "thx", "ty", "dhanyavad",
    "shukriya", "ok", "okay", "ok thanks", "ok thank you", "okay thanks",
    "great", "nice", "cool", "good", "perfect", "awesome", "bye", "goodbye",
    "good night",
}

HELP = {
    "help", "help me", "who are you", "what are you", "what can you do",
    "what do you do", "how do you work", "what can i ask", "what can i ask you",
    "what should i ask",
}

# Words that change nothing, as in "hello there" and "thanks a lot".
EXTRA = re.compile(r"\b(there|sir|bro|buddy|friend|dear|priai|so much|very much|a lot|again|please|everyone)\b")


def reply_to_small_talk(message: str, get_files: Callable[[], list[str]]) -> str | None:
    """
    Return a reply, or None if the message can be a question for the files.
    get_files is only called for a reply, and returns their names.
    """

    words = re.sub(r"[^\w\s]", "", message.lower())

    # "hellooo" and "hiiii"
    words = re.sub(r"(\w)\1{2,}", r"\1", words)
    words = " ".join(EXTRA.sub(" ", words).split())

    is_greeting = words in GREETINGS or any(
        words == f"{first} {second}"
        for first in ("hi", "hey", "hello")
        for second in GREETINGS
    )

    if not is_greeting and words not in THANKS and words not in HELP:
        return None

    names = get_files()
    files = names[0] if len(names) == 1 else f"your {len(names)} files"

    if is_greeting:
        return f"Hello! I answer questions from {files}. What do you want to know?"

    if words in THANKS:
        return f"You're welcome. Ask me anything else from {files}."

    return (
        f"I answer questions from {files}, and I show you where each answer was found. "
        "If something isn't there, I say so. Add “for 5 marks” to a question to get a longer answer."
    )
