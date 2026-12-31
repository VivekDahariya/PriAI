"""
Lossless word-to-number encoding for document text.

IDs are the positions of words in the dictionary, written with bytes that
never occur in valid UTF-8 (0xC0, 0xC1, 0xF5-0xFF). Encoded IDs therefore
can never be confused with ordinary text:

    first 2816 words   2 bytes
    next 65536 words   3 bytes
"""

import re

WORD = re.compile(r"\w+")

SHORT_LEADS = bytes([0xC0, 0xC1, *range(0xF5, 0xFE)])
LONG_LEAD = 0xFE

SHORT_IDS = len(SHORT_LEADS) * 256
MAX_IDS = SHORT_IDS + 65536


def to_bytes(text: str) -> bytes:
    # PDFs can contain broken characters; surrogatepass keeps them intact.
    return text.encode("utf-8", "surrogatepass")


def id_size(word_id: int) -> int:
    return 2 if word_id < SHORT_IDS else 3


def id_to_bytes(word_id: int) -> bytes:
    if word_id < SHORT_IDS:
        lead, low = divmod(word_id, 256)
        return bytes([SHORT_LEADS[lead], low])

    return bytes([LONG_LEAD]) + (word_id - SHORT_IDS).to_bytes(2, "big")


class DictionaryEncoder:

    def __init__(self, words: list[str] | None = None):
        self.words = list(words or [])

        if len(self.words) > MAX_IDS:
            raise ValueError(f"Dictionary is limited to {MAX_IDS} words")

        if len(set(self.words)) != len(self.words):
            raise ValueError("Dictionary contains duplicate words")

        self._codes = {
            word: id_to_bytes(i)
            for i, word in enumerate(self.words)
        }

    def encode(self, text: str) -> bytes:
        parts = []
        position = 0

        for match in WORD.finditer(text):
            code = self._codes.get(match.group())

            if code is None:
                continue

            parts.append(to_bytes(text[position:match.start()]))
            parts.append(code)
            position = match.end()

        parts.append(to_bytes(text[position:]))
        encoded = b"".join(parts)

        if self.decode(encoded) != text:
            raise ValueError("Encoded text does not match the original")

        return encoded

    def decode(self, data: bytes) -> str:
        output = bytearray()
        i = 0

        while i < len(data):
            byte = data[i]
            lead = SHORT_LEADS.find(byte)

            if lead < 0 and byte != LONG_LEAD:
                output.append(byte)
                i += 1
                continue

            size = 2 if lead >= 0 else 3

            if i + size > len(data):
                raise ValueError("Encoded text is cut off")

            if lead >= 0:
                word_id = lead * 256 + data[i + 1]
            else:
                word_id = SHORT_IDS + int.from_bytes(data[i + 1:i + 3], "big")

            if word_id >= len(self.words):
                raise ValueError(f"Unknown word ID {word_id}")

            output += to_bytes(self.words[word_id])
            i += size

        return output.decode("utf-8", "surrogatepass")
