"""Removes everything that PriAI saved for one AI."""

import shutil
import sqlite3
from pathlib import Path

from app.hkr.storage import HKRStorage
from app.registry.manager import RegistryManager
from app.storage.chat_history import ChatHistory
from app.storage.chroma import ChromaVectorStore, open_database
from app.storage.text_store import TextStore
from app.utils.file_manager import UPLOAD_DIR

GRAPH_FOLDERS = ("concepts", "relations", "concept_relations")


def delete_ai_data(ai_id: str) -> None:

    name = ChromaVectorStore.sanitize_name(ai_id)

    if ChromaVectorStore.exists(name):

        try:
            sources = ChromaVectorStore(ai_id).sources()

        except Exception as error:
            # A damaged AI must be deletable too. Only PriAI's copies of its
            # files stay, because nothing says which ones they are.
            print(f"Could not read the files of '{ai_id}': {error}")
            sources = []

        folders = _index_folders(name)

        open_database().delete_collection(name)

        # ChromaDB leaves these behind.
        for folder in folders:
            shutil.rmtree(folder, ignore_errors=True)

        for source in sources:
            delete_copy(source, except_ai=ai_id)

    TextStore(name).delete()
    HKRStorage(name).delete()

    for folder in GRAPH_FOLDERS:
        Path(f"database/{folder}/{ai_id}.json").unlink(missing_ok=True)

    ChatHistory(ai_id).delete()


def delete_copy(source: str, except_ai: str) -> None:
    """
    Delete PriAI's copy of a file, unless another AI still uses it. The
    user's own files are never touched.
    """
    path = Path(source)

    if path.resolve().parent != UPLOAD_DIR.resolve():
        return

    for ai in RegistryManager().list_all():

        if ai["id"] == except_ai:
            continue

        try:
            if source in ChromaVectorStore(ai["id"]).sources():
                return

        except Exception:
            # It can't be read, so it might use the file.
            return

    path.unlink(missing_ok=True)


def _index_folders(collection: str) -> list[Path]:

    with sqlite3.connect("file:database/chroma.sqlite3?mode=ro", uri=True) as database:

        rows = database.execute(
            "SELECT segments.id FROM segments "
            "JOIN collections ON segments.collection = collections.id "
            "WHERE collections.name = ?",
            (collection,)
        ).fetchall()

    database.close()

    return [Path("database") / segment for (segment,) in rows]
