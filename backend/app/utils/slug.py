import re
from collections.abc import Callable


def generate_ai_id(name: str) -> str:
    """
    Convert a user-facing AI name into a safe internal ID.

    Example:
    Computer Science
        ->
    computer_science
    """

    name = name.lower().strip()

    name = re.sub(r"\s+", "_", name)

    name = re.sub(r"[^a-z0-9_-]", "", name)

    return name


def unique_ai_id(name: str, is_taken: Callable[[str], bool]) -> str:
    """
    Return an ID that no other AI uses, for a name in any language.

    IDs keep only a-z, 0-9, _ and -, so different names can give the same ID,
    like "C" and "C++", and a name in Hindi gives none at all.
    """
    base = generate_ai_id(name)[:50].strip("_-") or "new"

    # ChromaDB needs at least 3 characters.
    if len(base) < 3:
        base += "_ai"

    ai_id = base
    number = 2

    while is_taken(ai_id):
        ai_id = f"{base}_{number}"
        number += 1

    return ai_id
