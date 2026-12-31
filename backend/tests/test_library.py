import json
import subprocess
import sys
import urllib.request
from pathlib import Path

import chromadb
import pytest

from app.services.library_service import LibraryService
from app.storage import chroma
from app.storage.chroma import ChromaVectorStore
from app.storage.models import KnowledgeChunk
from app.utils.file_manager import original_name

BACKEND = Path(__file__).resolve().parents[1]
UPLOAD = "database/uploads/f441346c-f6b4-4157-b1a8-5187b297cc40_My notes.pdf"


def entry(ai_id, created_at="2026-08-15T06:20:57"):
    return {
        "id": ai_id, "name": ai_id.title(), "documents": 1,
        "chunks": 1, "created_at": created_at
    }


def add_file(ai_id, source, number):
    store = ChromaVectorStore(ai_id)
    book = store.tree.create_document(original_name(source), {"source": source})
    store.add([
        KnowledgeChunk(
            id=f"c{number}", knowledge_unit_id=f"ku{number}", text="Some text",
            source=source, chunk_index=0, embedding=[1.0, 0.0],
            hkr_node_id=book.root_node
        )
    ])


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client = chromadb.PersistentClient(path=str(tmp_path / "database"))
    monkeypatch.setattr(chroma.chromadb, "PersistentClient", lambda path: client)
    Path("database/uploads").mkdir(parents=True)
    Path(UPLOAD).write_bytes(b"x" * 1234)
    Path("registry.json").write_text(json.dumps([entry("physics"), entry("old_ai")]))
    add_file("physics", UPLOAD, 1)
    ChromaVectorStore("old_ai").collection.add(
        ids=["a", "b"], embeddings=[[1.0, 0.0], [0.0, 1.0]], documents=["one", "two"],
        metadatas=[{"source": "gone.pdf"}, {"source": "gone.pdf"}]
    )
    return LibraryService()


def test_lists_files_with_name_and_size(library):
    physics, old = library.list_all()
    assert physics["name"] == "Physics"
    [file] = physics["files"]
    assert (file["id"], file["name"], file["size"]) == (UPLOAD, "My notes.pdf", 1234)
    assert file["added"]
    # Built by an older version, and the original file is gone.
    assert old["files"] == [{"id": "gone.pdf", "name": "gone.pdf", "original": None, "chapters": [], "size": None, "added": None}]


def test_new_build_shows_files_added_later(library):
    library.list_all()
    add_file("physics", "sheet.xlsx", 2)
    Path("registry.json").write_text(json.dumps([entry("physics", "2026-09-01T10:00:00")]))
    assert [f["name"] for f in library.list_all()[0]["files"]] == ["My notes.pdf", "sheet.xlsx"]


def test_damaged_ai_does_not_hide_the_others(library):
    Path("database/hkr/physics.json").write_text("{broken")
    physics, old = library.list_all()
    assert physics["files"] is None
    assert old["files"]


def test_get_one_ai(library):
    assert library.get("physics")["files"][0]["name"] == "My notes.pdf"
    assert library.get("missing") is None


def test_desktop_backend_starts_answers_and_stops_with_the_app(library):
    process = subprocess.Popen(
        [sys.executable, "-c",
         f"import sys; sys.path.insert(0, {str(BACKEND)!r})\n"
         "from app.desktop import main\nmain()\n"
         "print('MODELS LOADED' if 'sentence_transformers' in sys.modules else 'LIGHT')"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    try:
        line = process.stdout.readline().strip()
        assert line.startswith("PRIAI_PORT=")
        address = f"http://127.0.0.1:{line.split('=')[1]}"
        ais = json.load(urllib.request.urlopen(f"{address}/ais", timeout=60))
        assert [ai["name"] for ai in ais] == ["Physics", "Old_Ai"]
        one = json.load(urllib.request.urlopen(f"{address}/ais/physics", timeout=60))
        assert one["files"][0]["size"] == 1234
        # Closing the pipe is what happens when the app quits or crashes.
        output, _ = process.communicate(timeout=30)
        assert process.returncode == 0
        # Listing AIs must not load the AI models.
        assert output.strip() == "LIGHT"
    finally:
        process.kill()
