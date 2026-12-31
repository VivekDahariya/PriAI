import os
import shutil
import threading
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

import ollama

from app.generation import ollama_server
from app.storage.settings import Settings

GB = 1_000_000_000


@dataclass(frozen=True)
class Model:
    name: str
    title: str
    about: str
    # Of the download.
    bytes: int
    # Of the whole computer.
    memory_gb: int


# The first one is used until the user chooses another. Smaller ones are left
# out on purpose: qwen2.5:1.5b answers from its own knowledge when the files do
# not have the answer.
CATALOG = (
    Model("qwen2.5:3b", "Qwen 2.5 3B", "Recommended. PriAI is tested with this one.", 1_929_912_432, 8),
    Model("qwen2.5:7b", "Qwen 2.5 7B", "Larger, so about half as fast.", 4_683_087_332, 16)
)


def chosen_model() -> str:

    return Settings().get("model", CATALOG[0].name)


class DownloadStopped(Exception):
    pass


class AnswerModels:
    """Which model writes the answers, and getting it onto this computer."""

    def __init__(self):

        self.settings = Settings()
        self.lock = threading.Lock()
        self.thread = None
        self.stopping = False

        # The download that is running, and why the last one did not work.
        self.download = None
        self.problem = None

    def status(self) -> dict:
        """
        Whether answers can be written. Quick, so the home screen can ask.
        """

        name = chosen_model()

        return {
            "name": name,
            "title": _title(name),
            "bytes": next((m.bytes for m in CATALOG if m.name == name), None),
            "has_ollama": ollama_server.is_there(),
            "installed": self._is_installed(name),
            "download": self.download,
            "problem": self.problem
        }

    def choices(self) -> list[dict]:
        """The models PriAI offers, and others that are already here."""

        installed = ollama_server.installed_models(start=True) or {}
        chosen = chosen_model()
        memory = _memory_gb()

        choices = [
            {
                "name": model.name,
                "title": model.title,
                "about": model.about,
                "bytes": model.bytes,
                "installed": model.name in installed,
                "chosen": model.name == chosen,
                "warning": (
                    f"Made for {model.memory_gb} GB of memory. This Mac has {memory} GB."
                    if memory < model.memory_gb else None
                )
            }
            for model in CATALOG
        ]

        known = {model.name for model in CATALOG}

        return choices + [
            {
                "name": name,
                "title": name,
                "about": "Already on this Mac. Not tested with PriAI.",
                "bytes": size,
                "installed": True,
                "chosen": name == chosen,
                "warning": None
            }
            for name, size in installed.items()
            if name not in known and _can_write(name)
        ]

    def choose(self, name: str) -> dict:

        if name not in (ollama_server.installed_models(start=True) or {}):
            raise ValueError("Download this model first.")

        if not _can_write(name):
            raise ValueError("This model can't write answers for PriAI.")

        self.settings.set("model", name)
        self.problem = None

        return self.status()

    def start_download(self, name: str) -> dict:
        """
        Download a model in the background, and use it when it is complete.
        """

        model = next((m for m in CATALOG if m.name == name), None)

        if model is None:
            raise ValueError("PriAI does not offer this model.")

        with self.lock:

            if self.thread and self.thread.is_alive():
                raise ValueError("Another model is still being downloaded.")

            free = shutil.disk_usage(_models_folder(existing=True)).free

            if free < model.bytes * 1.1:
                raise ValueError(
                    f"This needs {model.bytes / GB:.1f} GB, and only "
                    f"{free / GB:.1f} GB are free on this Mac."
                )

            self.stopping = False
            self.problem = None
            self.download = {
                "name": model.name,
                "title": model.title,
                "done": 0,
                "bytes": model.bytes,
                "seconds_left": None
            }

            self.thread = threading.Thread(
                target=self._run,
                args=(model,),
                daemon=True
            )
            self.thread.start()

        return self.status()

    def stop_download(self, wait: bool = False) -> dict:
        """What was downloaded is kept, so it can continue later."""

        self.stopping = True

        if wait and self.thread:
            self.thread.join(timeout=5)

        return self.status()

    def _run(self, model: Model) -> None:

        try:
            ollama_server.installed_models(start=True)

            self._pull(model)

            self.settings.set("model", model.name)

        except DownloadStopped:
            pass

        except ollama_server.AnswerModelMissing as error:
            self.problem = str(error)

        except Exception as error:
            traceback.print_exc()
            self.problem = _explain(error)

        finally:
            self.download = None

    def _pull(self, model: Model) -> None:

        parts = {}
        started = time.monotonic()
        already_here = None

        for progress in ollama.pull(model.name, stream=True):

            if self.stopping:
                raise DownloadStopped

            if not progress.digest:
                continue

            parts[progress.digest] = progress.completed or 0

            done = sum(parts.values())

            # A download that was stopped before continues where it was.
            if already_here is None:
                already_here = done

            self.download["done"] = min(done, model.bytes)

            elapsed = time.monotonic() - started

            if elapsed > 5 and done > already_here:
                speed = (done - already_here) / elapsed
                self.download["seconds_left"] = round((model.bytes - done) / speed)

    def _is_installed(self, name: str) -> bool:

        # Without starting Ollama, which takes a few seconds.
        family, _, tag = name.partition(":")
        manifest = _models_folder() / "manifests/registry.ollama.ai/library" / family / (tag or "latest")

        if manifest.exists():
            return True

        # Ollama can keep its models in another folder.
        try:
            return name in (ollama_server.installed_models(start=True) or {})

        except ollama_server.AnswerModelMissing:
            return False


def _title(name: str) -> str:

    return next((m.title for m in CATALOG if m.name == name), name)


def _can_write(name: str) -> bool:

    abilities = ollama.show(name).capabilities or []

    # Some only turn text into numbers. Others think aloud before every
    # answer, which takes minutes and ends up in the answer.
    return "completion" in abilities and "thinking" not in abilities


def _models_folder(existing: bool = False) -> Path:

    folder = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama/models")

    while existing and not folder.exists():
        folder = folder.parent

    return folder


def _memory_gb() -> int:

    try:
        size = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")

    except (AttributeError, ValueError, OSError):
        # Not available on Windows. Then nothing is warned about.
        return 1024

    return round(size / 1024 ** 3)


def _explain(error: Exception) -> str:

    text = str(error)

    if "no space left" in text.lower():
        return "There is not enough free space on this Mac for the download."

    if isinstance(error, ConnectionError) or any(
        word in text.lower()
        for word in ("lookup", "dial tcp", "timeout", "connection", "network", "no such host", "eof")
    ):
        return "The download was interrupted. Check your internet connection and try again. It continues where it stopped."

    return f"The download did not work: {text}"
