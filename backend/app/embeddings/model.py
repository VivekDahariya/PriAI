from functools import lru_cache
from threading import Lock

from huggingface_hub import try_to_load_from_cache
from sentence_transformers import SentenceTransformer

MODEL = "BAAI/bge-small-en-v1.5"

# Without these two, the model still loads but gives wrong results, for
# example after a download that was cut off.
NEEDED = ("modules.json", "1_Pooling/config.json")

_lock = Lock()


def load_embedding_model() -> SentenceTransformer:
    """
    Return the model that turns text into numbers. Building and chat share it.

    It is downloaded once. After that it is loaded from this computer without
    asking the internet for updates, so PriAI works offline and never waits.
    """
    with _lock:
        return _load()


@lru_cache
def _load() -> SentenceTransformer:

    if all(isinstance(try_to_load_from_cache(MODEL, name), str) for name in NEEDED):

        try:
            return SentenceTransformer(MODEL, local_files_only=True)

        except OSError:
            # Another part is missing, so download it.
            pass

    return SentenceTransformer(MODEL)
