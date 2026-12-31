import json

import chromadb
import fitz
import numpy
import pytest

from app.compiler.concept_models import ConceptNode
from app.compiler.graph_merger import merge_concepts
from app.processing.pipeline import process_pages
from app.services import build_service
from app.storage import chroma
from app.storage.chroma import ChromaVectorStore


def sentences(word, count):
    return " ".join(f"The {word} number {i} is described here." for i in range(count))


def test_every_chunk_knows_its_page():
    chunks = process_pages([sentences("apple", 40), sentences("banana", 40), sentences("cherry", 40)])
    names = {1: "apple", 2: "banana", 3: "cherry"}
    for chunk in chunks:
        found = [page for page, name in names.items() if name in chunk.text]
        assert (chunk.first_page, chunk.last_page) == (found[0], found[-1])
    assert {chunk.first_page for chunk in chunks} == {1, 2, 3}


def test_a_sentence_across_two_pages_stays_whole():
    chunks = process_pages(["Force equals mass", "times acceleration."])
    assert [(c.text, c.first_page, c.last_page) for c in chunks] == [
        ("Force equals mass\ntimes acceleration.", 1, 2)
    ]


def test_blank_pages_still_count():
    chunks = process_pages(["", "  \n ", "Text on page three."])
    assert [(c.first_page, c.last_page) for c in chunks] == [(3, 3)]
    assert process_pages(["", " "]) == []


def test_a_very_long_sentence_gets_the_right_pages():
    chunks = process_pages(["a" * 700, "b" * 700])
    assert chunks[0].text.startswith("a") and chunks[0].first_page == 1
    assert chunks[-1].text.endswith("b") and chunks[-1].last_page == 2


def test_concepts_from_two_files_never_share_an_id():
    first, _ = merge_concepts([], [ConceptNode("C1", "Force", chunk_ids=["KU1"]), ConceptNode("C2", "Mass", chunk_ids=["KU1"])])
    merged, ids = merge_concepts(first, [ConceptNode("C1", "Cell", chunk_ids=["KU2"]), ConceptNode("C2", "force", chunk_ids=["KU2"])])
    assert [(c.id, c.name, c.chunk_ids) for c in merged] == [
        ("C1", "Force", ["KU1", "KU2"]), ("C2", "Mass", ["KU1"]), ("C3", "Cell", ["KU2"])
    ]
    assert ids == {"C1": "C3", "C2": "C1"}


class FakeModel:
    def __init__(self):
        pass

    def encode(self, texts):
        return numpy.array([[len(text), text.count("e") + 1.0] for text in texts], dtype="float32")


@pytest.fixture
def builder(tmp_path, monkeypatch):
    client = chromadb.PersistentClient(path=str(tmp_path / "database"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(chroma.chromadb, "PersistentClient", lambda path: client)
    monkeypatch.setattr(build_service, "load_embedding_model", FakeModel)
    return build_service.BuildService()


def make_pdf(path, pages):
    with fitz.open() as pdf:
        for text in pages:
            pdf.new_page().insert_textbox((40, 40, 560, 800), text)
        pdf.save(path)
    return str(path)


def check_links(tmp_path, ai_id):
    """Every concept must appear in the chunks it points to, and IDs must be unique."""
    data = ChromaVectorStore(ai_id)
    rows = data.collection.get(include=["metadatas"])["metadatas"]
    units = [row["knowledge_unit_id"] for row in rows]
    assert len(set(units)) == len(units)

    concepts = json.loads((tmp_path / f"database/concepts/{ai_id}.json").read_text())
    relations = json.loads((tmp_path / f"database/concept_relations/{ai_id}.json").read_text())
    ids = {concept["id"] for concept in concepts}
    assert concepts and len(ids) == len(concepts)
    assert all({r["source"], r["target"]} <= ids for r in relations)

    for concept in concepts:
        for unit in concept["chunk_ids"]:
            text = data.get_by_knowledge_units([unit])[0]["text"].lower()
            assert any(word in text for word in concept["name"].lower().split())
    return data, rows


def test_two_files_stay_separate_and_keep_their_pages(builder, tmp_path):
    cats = make_pdf(tmp_path / "cats.pdf", ["Kitten growth requires protein. " * 5, "Whisker length controls balance. " * 5])
    lava = make_pdf(tmp_path / "lava.pdf", ["Molten magma produces basalt rock. " * 5])
    builder.build("Mixed", [cats, lava])
    data, _ = check_links(tmp_path, "mixed")

    # Adding a file later must not reuse numbers either.
    sea = make_pdf(tmp_path / "sea.pdf", ["Coral reefs protect coastal water. " * 5])
    builder.build("Mixed", [sea])
    data, rows = check_links(tmp_path, "mixed")
    units = [row["knowledge_unit_id"] for row in rows]
    assert {found["source"] for found in data.get_by_knowledge_units(units)} == {cats, lava, sea}

    results = data.search([1.0, 1.0], top_k=20)
    for result in results:
        page = result["metadata"]["page"]
        if "Whisker" in result["text"] and "Kitten" not in result["text"]:
            assert page == 2
        else:
            assert page == 1


def test_an_unreadable_file_stops_the_build_before_saving(builder, tmp_path):
    good = make_pdf(tmp_path / "good.pdf", ["Kitten growth requires protein."])
    scan = make_pdf(tmp_path / "scan.pdf", [""])
    with pytest.raises(ValueError, match="No readable text found in .*scan.pdf"):
        builder.build("Broken", [good, scan])
    assert ChromaVectorStore("broken").count() == 0
    assert not (tmp_path / "database/concepts/broken.json").exists()
