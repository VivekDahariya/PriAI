import chromadb
import numpy
import pytest

from app.compiler.concept_models import ConceptNode
from app.compiler.concept_store import ConceptStore
from app.retrieval.confidence import MARGIN, assess, confidence_cutoff, drop_weak_chunks
from app.retrieval.ranker import HybridRanker
from app.services import chat_service, retrieval_service
from app.storage import chroma
from app.storage.chroma import ChromaVectorStore
from app.storage.models import KnowledgeChunk


def scored(*scores):
    return [{"retrieval_score": score} for score in scores]


def test_a_small_ai_accepts_a_match_that_a_large_one_does_not():
    match = scored(0.62)
    assert assess(match, chunk_count=7)["level"] == "high"
    assert assess(match, chunk_count=5000)["level"] == "low"


def test_cutoff_only_rises_as_more_is_uploaded():
    cutoffs = [confidence_cutoff(count) for count in (0, 1, 7, 100, 1000, 100000)]
    assert cutoffs == sorted(cutoffs)
    assert 0.5 < cutoffs[0] and cutoffs[-1] < 0.75


def test_weak_chunks_are_dropped_only_next_to_a_good_match():
    cutoff = confidence_cutoff(50)
    strong, close, weak = cutoff + 0.1, cutoff - MARGIN / 2, cutoff - MARGIN * 2
    assert drop_weak_chunks(scored(strong, close, weak), 50) == scored(strong, close)
    # Vague questions match nothing well, so nothing is removed.
    assert drop_weak_chunks(scored(weak, weak), 50) == scored(weak, weak)
    assert assess([], 50)["level"] == "low"


def test_a_concept_match_cannot_lift_an_unrelated_chunk_above_a_good_one():
    ranked = HybridRanker().rank([
        {"text": "unrelated", "vector_score": 0.45, "concept_score": 1.0},
        {"text": "good", "vector_score": 0.70, "concept_score": 0},
    ])
    assert [item["text"] for item in ranked] == ["good", "unrelated"]


def test_a_concept_match_decides_between_close_chunks():
    ranked = HybridRanker().rank([
        {"text": "plain", "vector_score": 0.70, "concept_score": 0},
        {"text": "linked", "vector_score": 0.68, "concept_score": 1.0},
    ])
    assert ranked[0]["text"] == "linked"


def test_ties_always_come_out_in_document_order():
    items = [{"text": str(i), "source": "a.pdf", "chunk": i, "vector_score": 0.5} for i in range(6)]
    expected = [str(i) for i in range(6)]
    for order in (items, items[::-1], items[3:] + items[:3]):
        assert [item["text"] for item in HybridRanker().rank(list(order))] == expected


VECTORS = {
    "question": [1.0, 0.0],
    "good": [0.8, 0.6],
    "linked": [0.3, 0.954],
}


class FakeModel:
    def __init__(self):
        pass

    def encode(self, text):
        return numpy.array(VECTORS["question"], dtype="float32")


@pytest.fixture
def ask(tmp_path, monkeypatch):
    client = chromadb.PersistentClient(path=str(tmp_path / "database"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(chroma.chromadb, "PersistentClient", lambda path: client)
    monkeypatch.setattr(retrieval_service, "load_embedding_model", FakeModel)

    ChromaVectorStore("physics").add([
        KnowledgeChunk(id=name, knowledge_unit_id=f"KU{i}", text=f"{name} text", source="a.pdf",
                       chunk_index=i, embedding=VECTORS[name], hkr_node_id=f"#{i}")
        for i, name in enumerate(("good", "linked"), start=1)
    ])
    ConceptStore().save("physics", [ConceptNode("C1", "Gradient Descent", chunk_ids=["KU2"])])

    service = chat_service.ChatService()
    monkeypatch.setattr(service.generator, "generate", lambda prompt: prompt)
    return lambda question: service.ask("physics", question)


def test_every_chunk_gets_its_real_score(ask, monkeypatch):
    # Only one vector result, so the linked chunk is found through its concept.
    service = retrieval_service.RetrievalService()
    monkeypatch.setattr(service.extractor, "extract", lambda question: ["Gradient Descent"])
    found = {chunk["text"]: chunk for chunk in service.ranker.rank(
        service.retrieve_with_confidence("physics", "What is Gradient Descent?", top_k=1)[0]
    )}
    assert found["good text"]["vector_score"] == pytest.approx(0.8, abs=0.01)
    store = ChromaVectorStore("physics")
    linked = store.get_by_knowledge_units(["KU2"], VECTORS["question"])[0]
    assert service.calculate_vector_score(linked["distance"]) == pytest.approx(0.3, abs=0.01)
    assert store.search(VECTORS["question"], 2)[1]["distance"] == pytest.approx(linked["distance"], abs=1e-4)


def test_chat_returns_confidence_and_only_the_sources_the_model_saw(ask, monkeypatch):
    # Both texts are from one file, which is a long one here.
    monkeypatch.setattr(retrieval_service, "SHORT_FILE_CHUNKS", 1)
    response = ask("What is the answer?")
    assert response["confidence"]["level"] == "high"
    assert [source["text"] for source in response["sources"]] == ["good text"]
    assert "good text" in response["answer"] and "linked text" not in response["answer"]


def test_a_short_file_is_read_as_a_whole(ask):
    # The date of a letter is in another part than what looks like the question.
    response = ask("What is the answer?")
    assert [source["text"] for source in response["sources"]] == ["good text", "linked text"]
    assert response["confidence"]["level"] == "high"


def test_other_files_come_after_the_whole_short_file(ask):
    ChromaVectorStore("physics").add([
        KnowledgeChunk(id="other", knowledge_unit_id="KU3", text="other text", source="b.pdf",
                       chunk_index=1, embedding=[0.7, 0.714], hkr_node_id="#3")
    ])
    found = [source["text"] for source in ask("What is the answer?")["sources"]]
    assert found == ["good text", "linked text", "other text"]


def test_this_certificate_can_mean_the_document(ask, monkeypatch):
    asked = lambda question: ask(question)["answer"].split("Question: ")[1].split("\n")[0]
    assert asked("When is this certificate issued?") == "When is this document issued?"
    assert asked("Who signed THAT Letter") == "Who signed THAT document"
    assert asked("whose is this training certificate") == "whose is this document"
    # The word is in the texts, or there is no thing.
    for question in ("What is this text about?", "What are these texts?", "What is this?", "When was this written?",
                     "Who signed this?", "What does this file say?", "What is that document?", "Is this a letter?",
                     "Who said that the war ended?"):
        assert asked(question) == question
    # In a long book, it is something in the book.
    monkeypatch.setattr(retrieval_service, "SHORT_FILE_CHUNKS", 1)
    assert asked("Who had this idea?") == "Who had this idea?"
