import json
import os
from datetime import datetime
from pathlib import Path
from threading import Lock

# An answer can be finished while the user saves or clears another one.
_lock = Lock()


class ChatHistory:
    """
    The questions and answers of one AI, in database/chats/<ai_id>.jsonl.

    Each line is one question with its answer, so a new one is added without
    touching the others. Those that the user saved have "saved".
    """

    def __init__(self, ai_id: str, root: str | Path = "database/chats"):

        self.path = Path(root) / f"{ai_id}.jsonl"

    def add(self, turn: dict) -> None:

        self.path.parent.mkdir(parents=True, exist_ok=True)

        with _lock, self.path.open("a", encoding="utf-8") as file:
            file.write(_line(turn))

    def load(self, most: int = 100) -> list[dict]:
        """Return the newest turns and every saved one, oldest first."""

        turns = self._load_all()
        newest = len(turns) - most

        return [
            turn for i, turn in enumerate(turns)
            if i >= newest or turn.get("saved")
        ]

    def save(self, asked_at: str, saved: bool) -> list[dict]:
        """Keep a turn when the chat is cleared, or no longer."""

        with _lock:

            turns = self._load_all()

            if not any(turn["asked_at"] == asked_at for turn in turns):
                raise ValueError("This answer is no longer part of the chat.")

            self._replace([
                {**turn, "saved": saved} if turn["asked_at"] == asked_at else turn
                for turn in turns
            ])

        return self.load()

    def clear(self) -> list[dict]:
        """Delete every turn that is not saved."""

        with _lock:

            turns = [turn for turn in self._load_all() if turn.get("saved")]

            if turns:
                self._replace(turns)
            else:
                self.delete()

        return self.load()

    def _load_all(self) -> list[dict]:

        if not self.path.exists():
            return []

        turns = []

        for line in self.path.read_text(encoding="utf-8").split("\n"):
            try:
                turns.append(json.loads(line))
            except ValueError:
                # Empty, or cut off when the computer lost power.
                continue

        return turns

    def _replace(self, turns: list[dict]) -> None:

        # The time of the file says when the user asked last.
        time = self.path.stat().st_mtime
        temporary = self.path.with_suffix(".tmp")

        try:
            with temporary.open("w", encoding="utf-8") as file:
                file.writelines(map(_line, turns))
                file.flush()
                os.fsync(file.fileno())

            os.utime(temporary, (time, time))
            os.replace(temporary, self.path)

        finally:
            temporary.unlink(missing_ok=True)

    def last_asked(self) -> str | None:

        try:
            changed = self.path.stat().st_mtime
        except OSError:
            return None

        return datetime.fromtimestamp(changed).isoformat()

    def move_to(self, ai_id: str) -> None:
        """Give the chat to the AI that takes the place of this one."""

        if self.path.exists():
            self.path.replace(self.path.with_name(f"{ai_id}.jsonl"))

    def delete(self) -> None:

        self.path.unlink(missing_ok=True)


def _line(turn: dict) -> str:

    return json.dumps(turn, ensure_ascii=False) + "\n"
