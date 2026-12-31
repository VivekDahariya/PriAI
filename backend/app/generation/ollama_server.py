"""
Makes sure Ollama, which runs the answer model, is there when it is needed.
"""

import os
import shutil
import subprocess
import time
from pathlib import Path
from threading import Lock

import ollama

START_SECONDS = 20

# An app opened from the Dock does not know the folders of the terminal.
KNOWN_PLACES = (
    "/Applications/Ollama.app/Contents/Resources/ollama",
    "/opt/homebrew/bin/ollama",
    "/usr/local/bin/ollama"
)

_started = None
_starting = Lock()


class AnswerModelMissing(ValueError):
    """Says in plain words what the user has to do."""


def ensure_model(model: str) -> None:

    if model not in (installed_models(start=True) or {}):
        raise AnswerModelMissing(
            "The answer model is not on this Mac yet. "
            "Download it on the home screen, and ask again."
        )


def is_there() -> bool:
    """Whether Ollama is on this computer, running or not."""

    return bool(_find()) or installed_models() is not None


def installed_models(start: bool = False) -> dict[str, int] | None:
    """
    Return the models and their sizes, or None if Ollama is not running.
    With start, it is started first.
    """

    models = _list()

    if models is None and start:

        with _starting:
            # Someone else may have started it in the meantime.
            if _list() is None:
                _start()

        models = _list()

        if models is None:
            raise AnswerModelMissing(
                "Ollama, which writes the answers, did not start. "
                "Open the Ollama app and try again."
            )

    return models


def _list() -> dict[str, int] | None:

    try:
        return {entry.model: entry.size or 0 for entry in ollama.list().models}

    except ConnectionError:
        return None


def _find() -> str | None:

    # The Mac app brings its own.
    own = os.environ.get("PRIAI_OLLAMA")

    if own and Path(own).exists():
        return own

    return shutil.which("ollama") or next(
        (place for place in KNOWN_PLACES if Path(place).exists()),
        None
    )


def _start() -> None:

    global _started

    program = _find()

    if not program:
        raise AnswerModelMissing(
            "PriAI needs the free Ollama app to write answers. "
            "Install it from ollama.com and try again."
        )

    _started = subprocess.Popen(
        [program, "serve"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True
    )

    deadline = time.monotonic() + START_SECONDS

    while time.monotonic() < deadline and _started.poll() is None:

        if _list() is not None:
            return

        time.sleep(0.25)


def stop() -> None:
    """Stop Ollama, but only if PriAI started it."""

    if _started and _started.poll() is None:
        _started.terminate()
