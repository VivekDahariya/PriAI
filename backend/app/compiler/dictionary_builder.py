"""
Chooses which words are worth replacing with numbers.

1. Count every word across all the text.
2. Rank words from most to least frequent.
3. Keep a word unchanged when replacing it would not save space.
4. Number only the replaced words, so skipped words never use up short IDs.
"""

from collections import Counter
from typing import Iterable

from .dictionary_encoder import MAX_IDS, WORD, id_size, to_bytes

# Each stored word needs one separator byte. Its ID is its position.
ENTRY_OVERHEAD = 1


def build_dictionary(texts: Iterable[str]) -> list[str]:
    counts = Counter()

    for text in texts:
        counts.update(match.group() for match in WORD.finditer(text))

    # Ties are broken alphabetically so rebuilds give the same IDs.
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))

    words = []

    for word, count in ranked:
        if len(words) >= MAX_IDS:
            break

        word_size = len(to_bytes(word))
        saved = count * (word_size - id_size(len(words)))

        if saved > word_size + ENTRY_OVERHEAD:
            words.append(word)

    return words


def dictionary_size(words: list[str]) -> int:
    return sum(len(to_bytes(word)) + ENTRY_OVERHEAD for word in words)
