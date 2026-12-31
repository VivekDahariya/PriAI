import chromadb
import fitz
import numpy
import pytest

from app.hkr.manager import HKRManager
from app.services import build_service
from app.storage import chroma
from app.storage.chroma import ChromaVectorStore
from app.storage.models import KnowledgeChunk


class FakeModel:
    def __init__(self):
        pass

    def encode(self, texts):
        return numpy.array([[len(text), text.count("e") + 1.0] for text in texts], dtype="float32")


@pytest.fixture(autouse=True)
def separate_database(tmp_path, monkeypatch):
    client = chromadb.PersistentClient(path=str(tmp_path / "database"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(chroma.chromadb, "PersistentClient", lambda path: client)
    monkeypatch.setattr(build_service, "load_embedding_model", FakeModel)


def make_pdf(path, pages):
    with fitz.open() as pdf:
        for text in pages:
            pdf.new_page().insert_textbox((40, 40, 560, 800), text)
        pdf.save(path)
    return str(path)


def lines(word, count):
    return " ".join(f"The {word} number {i} is described here." for i in range(count))


def test_file_and_page_are_stored_once_but_every_chunk_knows_them(tmp_path):
    prefix = "123e4567-e89b-12d3-a456-426614174000_"
    book = make_pdf(tmp_path / f"{prefix}physics.pdf", [lines("magnet", 45), lines("battery", 45)])
    build_service.BuildService().build("Physics", [book])

    store = ChromaVectorStore("physics")
    rows = store.collection.get(include=["metadatas"])["metadatas"]
    assert len(rows) >= 5
    assert all(set(row) == {"knowledge_unit_id", "hkr_node"} for row in rows)

    saved = (tmp_path / "database/hkr/physics.json").read_text()
    assert saved.count(book) == 1
    assert saved.count('"page":1') == saved.count('"page":2') == 1
    assert '"name":"physics.pdf"' in saved

    found = store.get_by_knowledge_units([row["knowledge_unit_id"] for row in rows])
    assert sorted(chunk["chunk"] for chunk in found) == list(range(len(rows)))
    for chunk in found + [{**r, **r["metadata"]} for r in store.search([1.0, 1.0], top_k=50)]:
        assert chunk["source"] == book
        assert chunk["page"] == (1 if "magnet" in chunk["text"] else 2)
        assert chunk["last_page"] == (2 if "battery" in chunk["text"] else 1)


def test_tree_is_the_same_after_saving_and_keeps_counting(tmp_path):
    tree = HKRManager("ai")
    book = tree.create_document("Book", {"author": "ABC", "topic": "Science"})
    page = tree.add_child(book.root_node, "page", {"page": 7, "topic": "Light"})
    chunk = tree.add_child(page.id, "chunk", {"chunk": 0})
    tree.save()

    again = HKRManager("ai")
    # The closest group wins: the page's topic replaces the book's.
    assert again.resolve_metadata(chunk.id) == {
        "name": "Book", "author": "ABC", "topic": "Light", "page": 7, "chunk": 0
    }
    assert again.nodes == tree.nodes
    assert again.create_document("Second").root_node not in tree.nodes


def test_each_ai_has_its_own_tree(tmp_path):
    for name in ("physics", "biology"):
        tree = HKRManager(name)
        tree.create_document(name)
        tree.save()
    assert HKRManager("physics").resolve_metadata("#1") == {"name": "physics"}
    assert HKRManager("biology").resolve_metadata("#1") == {"name": "biology"}


def test_a_tree_without_an_ai_is_never_written(tmp_path):
    tree = HKRManager()
    tree.create_document("Temporary")
    tree.save()
    assert not (tmp_path / "database/hkr").exists()


def test_unknown_parent_and_damaged_file_are_reported(tmp_path):
    with pytest.raises(ValueError, match="Unknown parent"):
        HKRManager().add_child("#9", "page", {})
    path = tmp_path / "database/hkr/ai.json"
    path.parent.mkdir(parents=True)
    for content in ('{"levels":["book"],"nodes":[[0,5,{}]]}', '{"levels":', "[]"):
        path.write_text(content)
        with pytest.raises(ValueError, match="damaged"):
            HKRManager("ai")


def test_chunks_from_older_ais_keep_their_own_metadata():
    store = ChromaVectorStore("old_ai")
    store.collection.add(
        ids=["a"], documents=["Old text"], embeddings=[[1.0, 1.0]],
        metadatas=[{"source": "old.pdf", "chunk": 3, "knowledge_unit_id": "KU4", "hkr_node": "11111111-2222"}]
    )
    chunk = store.get_by_knowledge_units(["KU4"])[0]
    assert (chunk["source"], chunk["chunk"], chunk["page"]) == ("old.pdf", 3, None)


def test_a_chunk_outside_the_tree_loses_nothing():
    store = ChromaVectorStore("loose")
    store.add([KnowledgeChunk(id="a", knowledge_unit_id="KU1", text="Text", source="a.pdf",
                              chunk_index=2, embedding=[1.0, 1.0], page=4, last_page=5)])
    chunk = store.get_by_knowledge_units(["KU1"])[0]
    assert [chunk[key] for key in ("source", "chunk", "page", "last_page")] == ["a.pdf", 2, 4, 5]


def test_delete_removes_the_tree_too(tmp_path):
    book = make_pdf(tmp_path / "a.pdf", ["Magnets attract iron."])
    build_service.BuildService().build("Physics", [book])
    path = tmp_path / "database/hkr/physics.json"
    assert path.exists()
    ChromaVectorStore("physics").delete()
    assert not path.exists()
