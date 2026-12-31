import json
import os
from pathlib import Path
from threading import Lock

_lock = Lock()


class Settings:
    """What the user chose, in database/settings.json."""

    def __init__(self, path: str | Path = "database/settings.json"):

        self.path = Path(path)

    def get(self, name: str, default=None):

        return self._load().get(name, default)

    def set(self, name: str, value) -> None:

        with _lock:

            self.path.parent.mkdir(parents=True, exist_ok=True)

            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps({**self._load(), name: value}, indent=4),
                encoding="utf-8"
            )

            os.replace(temporary, self.path)

    def _load(self) -> dict:

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))

        except (OSError, ValueError):
            # Nothing chosen yet, or damaged. The defaults still work.
            return {}

        return data if isinstance(data, dict) else {}
