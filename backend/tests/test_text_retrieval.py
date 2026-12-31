import chromadb
import pytest

from app.storage import chroma
from app.storage.chroma import ChromaVectorStore
from app.storage.models import KnowledgeChunk
from app.storage.text_store import TextStore


@pytest.fixture(autouse=True)
def separate_database(tmp_path, monkeypatch):
    client = chromadb.PersistentClient(path=str(tmp_path / "database"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(chroma.chromadb, "PersistentClient", lambda path: client)


def make_chunk(number, text):
    return KnowledgeChunk(
        id=f"chunk{number}", knowledge_unit_id=f"KU{number}", text=text,
        source="book.pdf", chunk_index=number,
        embedding=[1.0, float(number)], hkr_node_id=f"node{number}"
    )


def add_old_style(store, number, text):
    # How AIs were stored before: text inside ChromaDB, no text file.
    store.collection.add(
        ids=[f"chunk{number}"], documents=[text], embeddings=[[1.0, float(number)]],
        metadatas=[{"source": "book.pdf", "chunk": number,
                    "knowledge_unit_id": f"KU{number}", "hkr_node": f"node{number}"}]
    )


def test_text_is_not_kept_in_chromadb_but_every_lookup_returns_it():
    store = ChromaVectorStore("physics")
    store.add([make_chunk(1, "Force equals mass times acceleration."), make_chunk(9, "Ohm's law")])

    assert store.collection.get(include=["documents"])["documents"] == [None, None]
    assert [r["text"] for r in store.search([1.0, 1.0], top_k=2)] == [
        "Force equals mass times acceleration.", "Ohm's law"
    ]
    assert store.get_by_hkr_nodes(["node9"])[0]["text"] == "Ohm's law"
    assert store.get_by_knowledge_units(["KU1"])[0]["text"].startswith("Force")


def test_ais_built_before_this_change_still_work():
    store = ChromaVectorStore("old_ai")
    add_old_style(store, 1, "Old text")
    assert store.search([1.0, 1.0])[0]["text"] == "Old text"

    store.add([make_chunk(5, "New text")])
    assert {r["text"] for r in store.search([1.0, 1.0])} == {"Old text", "New text"}


def test_missing_text_is_reported():
    store = ChromaVectorStore("physics")
    store.add([make_chunk(1, "Force")])
    store.texts.path.unlink()
    with pytest.raises(ValueError, match="Rebuild this AI"):
        store.search([1.0, 1.0])


def test_more_chunks_than_one_chromadb_batch():
    store = ChromaVectorStore("big_book")
    count = store.client.get_max_batch_size() + 10
    store.add([make_chunk(i, f"text {i}") for i in range(count)])
    assert store.collection.count() == count
    assert store.get_by_knowledge_units([f"KU{count - 1}"])[0]["text"] == f"text {count - 1}"


def test_delete_removes_the_text_file_too():
    store = ChromaVectorStore("physics")
    store.add([make_chunk(1, "Force")])
    path = store.texts.path
    assert path.exists()
    store.delete()
    assert not path.exists()


def test_loading_only_some_chunks(tmp_path):
    store = TextStore("ai", tmp_path)
    store.save({"a": "one", "b": "two", "c": "three"})
    assert store.load(["b", "missing"]) == {"b": "two"}
