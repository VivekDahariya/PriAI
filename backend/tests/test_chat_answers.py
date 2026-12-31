import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import chromadb
import numpy
import pytest
from fastapi.testclient import TestClient

from app.api import chat as chat_api
from app.generation import ollama_server
from app.generation.marks import is_explained, is_the_whole_answer, length_rule, read_marks
from app.generation.templates import AGREE_TEMPLATE, COMPARE_TEMPLATE, SHORT_ANSWER_TEMPLATE, SYSTEM_TEMPLATE
from app.main import app
from app.services import build_service, retrieval_service
from app.services.agreement_service import compare_numbers
from app.services.chat_service import ChatService, _hold_back_not_found
from app.services.context_service import ContextService
from app.services.library_service import LibraryService
from app.services.source_service import SourceService
from app.storage import chroma
from app.storage.chat_history import ChatHistory


class WordModel:
    """Texts with the same words are close, like in the real model."""

    def encode(self, texts):
        one = isinstance(texts, str)
        rows = []
        for text in [texts] if one else texts:
            row = numpy.zeros(512, dtype="float32")
            for word in re.findall(r"\w+", text.lower()):
                row[sum(ord(c) * 31 ** i for i, c in enumerate(word)) % 512] += 1
            rows.append(row / (numpy.linalg.norm(row) or 1))
        return rows[0] if one else numpy.array(rows)


BOOK_A = "The town of Rampur was founded in 1774 by Nawab Faizullah Khan."
BOOK_B = "The town of Rampur was founded in 1775 after the war ended."


class FakeGenerator:
    def __init__(self):
        self.answer = "Rampur was founded in 1774."
        self.asked = []
        self.prepared = False

    def prepare(self):
        self.prepared = True

    def stream(self, prompt, system=SYSTEM_TEMPLATE, most_tokens=0):
        self.asked.append((system, prompt))
        yield from re.findall(r"\S+\s*", self.answer)

    def generate(self, prompt, system=SYSTEM_TEMPLATE, most_tokens=0):
        self.asked.append((system, prompt))
        if system == SHORT_ANSWER_TEMPLATE:
            return re.search(r"\d{4}|NONE", prompt + " NONE")[0]
        return {COMPARE_TEMPLATE: "DIFFERENT", AGREE_TEMPLATE: "NO"}.get(system, self.answer)


@pytest.fixture
def chat(tmp_path, monkeypatch):
    client = chromadb.PersistentClient(path=str(tmp_path / "database"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(chroma.chromadb, "PersistentClient", lambda path: client)
    monkeypatch.setattr(build_service, "load_embedding_model", WordModel)
    monkeypatch.setattr(retrieval_service, "load_embedding_model", WordModel)
    Path("Book A.txt").write_text(BOOK_A)
    Path("Book B.txt").write_text(BOOK_B)
    Path("Cats.txt").write_text("Cats sleep most of the day.")
    build_service.BuildService().build("History", ["Book A.txt", "Book B.txt", "Cats.txt"])
    service = ChatService()
    service.generator = service.agreement_service.generator = FakeGenerator()
    monkeypatch.setattr(chat_api, "_chat", service)
    return service


QUESTION = "When was the town of Rampur founded?"


@pytest.mark.parametrize("asked, search, marks", [
    ("Explain Gauss's law for 5 marks", "Explain Gauss's law", 5),
    ("What is friction? (2 marks)", "What is friction?", 2),
    ("What is friction for 3 marks?", "What is friction?", 3),
    ("For 5 marks, explain photosynthesis", "explain photosynthesis", 5),
    ("Explain photosynthesis in 10 marks.", "Explain photosynthesis.", 10),
    ("Define work [1 mark]", "Define work", 1),
    ("What is the SI unit of work?", "What is the SI unit of work?", None),
    ("Who got 15 marks in Physics?", "Who got 15 marks in Physics?", None),
    ("How many students got more than 5 marks?", "How many students got more than 5 marks?", None),
    ("What marks did Meera get?", "What marks did Meera get?", None),
    ("Explain gravity for 90 marks", "Explain gravity for 90 marks", None),
])
def test_marks_are_read_only_when_they_mean_length(asked, search, marks):
    assert read_marks(asked) == (search, marks)


def test_marks_decide_the_length():
    assert "one sentence" in length_rule(1) and "up to 5" in length_rule(5)


@pytest.mark.parametrize("question, explained", [
    ("What is zero-shot learning?", True), ("Formal definition of ZSL", True), ("How does a lens work?", True), ("Why is the sky blue?", True),
    ("Who signed it?", False), ("when was this issued", False), ("How many days is it?", False), ("Is a deposit needed?", False), ("Whole numbers", True),
])
def test_only_questions_about_ideas_are_explained(question, explained):
    assert is_explained(question, None) == explained and not is_explained(question, 5)


@pytest.mark.parametrize("first, second, verdict", [
    ("1774", "1775", "different"), ("30 days", "60 days", "different"),
    ("7 days", "14 working days", "different"), ("Eight", "Nine planets", "different"),
    ("9.8 m/s2", "g = 10 m/s2", "different"), ("499 rupees", "599 rupees", "different"),
    ("3.14", "3.14159", "same"), ("9.81", "9.8 m/s2", "same"), ("1757", "23 June 1757", "same"),
    ("206", "206 bones", "same"), ("1,500", "1500", "same"),
    ("100 degrees Celsius", "373 K", None), ("Marconi", "Tesla", None), ("3 x 10^8 m/s", "299,792 km", None),
])
def test_numbers_are_compared_exactly(first, second, verdict):
    assert compare_numbers(first, second) == verdict
    assert compare_numbers(second, first) == verdict


@pytest.mark.parametrize("pieces, shown", [
    (["NOT", " IN", " FILES"], ""), (["Not in files."], ""), (["NOT IN FILES", "\nThe texts are about"], ""),
    (["NO", "T", " all", " cats sleep."], "NOT all cats sleep."), (["No"], "No"), (["Cats", " sleep."], "Cats sleep."), ([], ""),
])
def test_the_not_found_reply_is_never_shown(pieces, shown):
    assert "".join(_hold_back_not_found(iter(pieces))) == shown


def test_answer_names_its_source_and_the_files_that_disagree(chat):
    events = list(chat.stream("history", QUESTION))
    # A sentence is checked first, so it comes as a whole.
    assert [e["type"] for e in events] == ["text", "answer", "end"]
    assert events[0]["text"] == "Rampur was founded in 1774."
    turn = events[-1]["turn"]
    assert turn["match"] == "strong"
    assert [(s["file"], s["place"], s["key"]) for s in turn["sources"]] == [("Book A.txt", "part 1", BOOK_A)]
    assert sorted((s["file"], s["says"]) for s in turn["disagreement"]) == [("Book A.txt", "1774"), ("Book B.txt", "1775")]
    assert ChatHistory("history").load() == [turn]
    assert LibraryService().get("history")["last_asked"][:10] == turn["asked_at"][:10]


def test_marks_reach_the_model_but_not_the_search(chat):
    list(chat.stream("history", QUESTION + " (5 marks)"))
    prompt = chat.generator.asked[0][1]
    assert f"Question: {QUESTION}\nAnswer for 5 marks" in prompt and "[Book A]" in prompt
    # Long answers are not compared between files.
    assert len(chat.generator.asked) == 1


def test_an_answer_that_is_not_in_the_files(chat):
    chat.generator.answer = "NOT IN FILES"
    events = list(chat.stream("history", QUESTION))
    assert [e["type"] for e in events] == ["answer", "end"]
    turn = events[-1]["turn"]
    assert (turn["answer"], turn["match"], turn["sources"], turn["disagreement"]) == ("", "none", [], [])


def test_a_vague_question_gets_a_weak_match(chat):
    chat.generator.answer = "It is about cats."
    assert list(chat.stream("history", "What is it about?"))[-1]["turn"]["match"] == "weak"


def test_closing_the_app(chat):
    # In the middle of an answer nothing is saved.
    stream = chat.stream("history", QUESTION)
    next(stream)
    stream.close()
    assert ChatHistory("history").load() == []
    # A complete answer is saved, also if the files were not compared yet.
    stream = chat.stream("history", QUESTION)
    while next(stream)["type"] != "answer":
        pass
    stream.close()
    assert [t["answer"] for t in ChatHistory("history").load()] == ["Rampur was founded in 1774."]


def test_a_failed_comparison_keeps_the_answer(chat, monkeypatch):
    def fail(*_):
        raise ConnectionError("gone")
    monkeypatch.setattr(chat.agreement_service, "check", fail)
    assert list(chat.stream("history", QUESTION))[-1]["type"] == "end"
    assert len(ChatHistory("history").load()) == 1


def test_a_source_in_a_pdf_with_broken_lines():
    text = "Work is done by a force. The SI unit of work\nis the joule. Power is the rate\nof work."
    found = SourceService(WordModel()).find("- The SI unit of work is the joule.", [
        {"text": "Marks of work.", "name": "x.txt"}, {"text": text, "name": "a.pdf", "page": 4, "last_page": 5}])
    assert [(s["file"], s["place"], s["key"]) for s in found] == [("a.pdf", "pages 4–5", "The SI unit of work\nis the joule.")]
    assert found[0]["key"] in text


def test_sources_of_excel_and_of_ais_from_older_versions():
    service = SourceService(WordModel())
    row = {"text": "Sheet: Marks\nName: Meera; Chemistry: 87.", "name": "m.xlsx", "sheet": "Marks", "row": 4, "last_row": 5}
    old = {"text": "Meera likes tea.", "source": "database/uploads/f441346c-f6b4-4157-b1a8-5187b297cc40_old.pdf", "chunk": 6}
    assert service.find("Meera got 87 in Chemistry.", [old, row])[0]["place"] == "Marks, rows 4–5"
    found = service.find("Meera likes tea.", [old, row])[0]
    assert (found["file"], found["place"]) == ("old.pdf", "part 7")


def test_texts_always_fit_the_model():
    service = ContextService()
    english = [{"text": f"{i} " + "word " * 100} for i in range(20)]
    hindi = [{"text": f"{i} " + "विज्ञान " * 100} for i in range(20)]
    assert len(service.select_chunks(english)) == 8
    assert 1 <= len(service.select_chunks(hindi)) < 8
    assert len(service.select_chunks([{"text": "क" * 9000}])) == 1
    assert len(service.select_chunks([{"text": "Same"}, {"text": "same "}, {"text": " "}])) == 1


def test_api(chat):
    api = TestClient(app)
    body = {"ai_id": "history", "question": f"  {QUESTION} "}
    events = [json.loads(line) for line in api.post("/chat/stream", json=body).text.splitlines()]
    assert events[-1]["type"] == "end" and events[-1]["turn"]["question"] == QUESTION
    assert api.get("/ais/history/chat").json() == [events[-1]["turn"]]
    asked_at = events[-1]["turn"]["asked_at"]
    assert api.post("/ais/history/chat/save", json={"asked_at": asked_at, "saved": True}).json()[0]["saved"]
    assert len(api.post("/ais/history/chat/clear").json()) == 1
    api.post("/ais/history/chat/save", json={"asked_at": asked_at, "saved": False})
    assert api.post("/ais/history/chat/save", json={"asked_at": "never", "saved": True}).status_code == 400
    assert api.post("/ais/history/chat/clear").json() == []
    assert api.get("/ais/history/chat").json() == []
    assert api.post("/chat/stream", json={"ai_id": "history", "question": " "}).status_code == 400
    for missing in ("nope", "../registry"):
        assert api.post("/chat/stream", json={"ai_id": missing, "question": "Hi?"}).status_code == 404
    assert api.get("/ais/nope/chat").status_code == 404
    assert api.post("/chat/prepare").json() == {"problem": None} and chat.generator.prepared


def test_api_says_what_to_do_when_the_model_is_missing(chat, monkeypatch):
    def fail(*_, **__):
        raise ollama_server.AnswerModelMissing("Install it.")
    monkeypatch.setattr(chat.generator, "stream", fail)
    monkeypatch.setattr(chat.generator, "prepare", fail)
    api = TestClient(app)
    line = api.post("/chat/stream", json={"ai_id": "history", "question": QUESTION}).text
    assert json.loads(line) == {"type": "error", "problem": "Install it."}
    assert api.post("/chat/prepare").json() == {"problem": "Install it."}
    assert ChatHistory("history").load() == []


def test_saved_answers_stay_when_the_chat_is_cleared(tmp_path):
    history = ChatHistory("a", tmp_path)
    for i in range(5):
        history.add({"question": f"क {i}?", "asked_at": str(i)})
    os.utime(history.path, (1000, 1000))

    assert [turn.get("saved") for turn in history.save("1", True)] == [None, True, None, None, None]
    history.save("3", True)
    history.save("3", False)
    # A saved answer is also there when it is older than the newest ones.
    assert [turn["asked_at"] for turn in history.load(most=2)] == ["1", "3", "4"]
    # Saving is not asking.
    assert history.path.stat().st_mtime == 1000

    assert history.clear() == [{"question": "क 1?", "asked_at": "1", "saved": True}]
    with pytest.raises(ValueError, match="no longer part"):
        history.save("4", True)

    history.save("1", False)
    assert history.clear() == [] and list(tmp_path.iterdir()) == []


def test_a_history_line_that_was_cut_off_is_skipped(tmp_path):
    history = ChatHistory("a", tmp_path)
    history.add({"question": "1"})
    with history.path.open("a") as file:
        file.write('{"question": "2')
    assert history.load() == [{"question": "1"}]


class FakeOllama:
    """Runs after someone starts it."""

    def __init__(self, monkeypatch, running=False, models=("qwen2.5:3b",), program="/bin/ollama"):
        self.running, self.starts, self.stopped = running, 0, False

        def models_now():
            if not self.running:
                raise ConnectionError
            return SimpleNamespace(models=[SimpleNamespace(model=name, size=5) for name in models])

        def start(*_, **__):
            self.starts += 1
            self.running = True
            return SimpleNamespace(poll=lambda: None, terminate=lambda: setattr(self, "stopped", True))

        monkeypatch.setattr(ollama_server.ollama, "list", models_now)
        monkeypatch.setattr(ollama_server, "_find", lambda: program)
        monkeypatch.setattr(ollama_server.subprocess, "Popen", start)
        monkeypatch.setattr(ollama_server, "_started", None)


def test_ollama_is_started_only_when_needed_and_stopped_only_by_us(monkeypatch):
    fake = FakeOllama(monkeypatch, running=True)
    ollama_server.ensure_model("qwen2.5:3b")
    ollama_server.stop()
    assert (fake.starts, fake.stopped) == (0, False)

    fake = FakeOllama(monkeypatch)
    ollama_server.ensure_model("qwen2.5:3b")
    ollama_server.ensure_model("qwen2.5:3b")
    ollama_server.stop()
    assert (fake.starts, fake.stopped) == (1, True)


def test_the_mac_app_uses_the_ollama_it_brings(monkeypatch, tmp_path):
    own = tmp_path / "ollama"
    monkeypatch.setenv("PRIAI_OLLAMA", str(own))
    assert ollama_server._find() != str(own)
    own.touch()
    assert ollama_server._find() == str(own)


def test_missing_ollama_or_model_is_explained(monkeypatch):
    FakeOllama(monkeypatch, program=None)
    with pytest.raises(ValueError, match="Install it from ollama.com"):
        ollama_server.ensure_model("qwen2.5:3b")
    FakeOllama(monkeypatch, running=True, models=("other:1b",))
    with pytest.raises(ValueError, match="Download it on the home screen"):
        ollama_server.ensure_model("qwen2.5:3b")


def test_hello_gets_a_reply_and_not_a_search(chat):
    events = list(chat.stream("history", "hello"))
    assert [event["type"] for event in events] == ["text", "answer", "end"]
    turn = events[-1]["turn"]
    assert turn["match"] == "talk" and "3 files" in turn["answer"] and turn["sources"] == []
    assert chat.generator.asked == []
    assert ChatHistory("history").load() == [turn]


def test_an_answer_from_the_models_own_knowledge_is_not_shown(chat):
    own = "Rampur is famous for its delicious regional cuisine and beautiful architecture."
    chat.generator.answer = own
    events = list(chat.stream("history", "What is Rampur?"))
    assert [event["type"] for event in events] == ["answer", "end"]
    turn = events[-1]["turn"]
    assert (turn["answer"], turn["match"], turn["sources"]) == ("", "none", [])

    chat.generator.answer = f"The town of Rampur was founded in 1774. {own}"
    turn = list(chat.stream("history", "Tell me about Rampur for 5 marks"))[-1]["turn"]
    assert turn["answer"] == "The town of Rampur was founded in 1774."
    assert turn["left_out"] == 1 and turn["sources"]


@pytest.mark.parametrize("question, sentence, is_enough", [
    ("What is the notice period?", "The notice period is 15 days.", True),
    ("which database is used", "The database used is PostgreSQL.", True),
    ("security deposit", "The security deposit is Rs. 45,000.", True),
    # Nothing new was said yet.
    ("What is the Repo Rate?", "The Repo Rate is a tool.", False),
    # Ideas are explained, also when a name or a year comes first.
    ("What is quicksort?", "Quicksort was discovered by Tony Hoare in 1959.", False),
    ("Explain the notice period", "The notice period is 15 days.", False),
    ("What is the app about?", "The app is called BusTrack and shows where all of the buses of a city are now.", False),
])
def test_an_answer_ends_when_the_fact_is_given(question, sentence, is_enough):
    assert is_the_whole_answer(question, sentence) == is_enough


def ask(chat, question, *answers):
    """answers are what the model says to each prompt."""
    chat.generator.asked = []
    replies = iter(answers)
    chat.generator.stream = lambda prompt, **_: (chat.generator.asked.append(prompt), iter([next(replies)]))[1]
    *_, end = chat.stream("history", question)
    return end["turn"]


def test_a_fact_stays_short_and_an_idea_is_explained(chat):
    answer = "Rampur was founded in 1774. The town was founded by Nawab Faizullah Khan."
    assert ask(chat, "What is the year of the town Rampur?", answer)["answer"] == "Rampur was founded in 1774."
    assert ask(chat, "Explain how the town of Rampur was founded", answer)["answer"] == answer
    assert "3 or 4 sentences" in chat.generator.asked[0]


def test_without_a_supported_main_statement_the_answer_is_short(chat):
    invented = "Rampur is a lovely green metropolis with excellent restaurants everywhere. The town has a founder."
    short = "Rampur was founded in 1774 by Nawab Faizullah Khan."
    turn = ask(chat, "Explain how the town of Rampur was founded", invented, short)
    assert (turn["answer"], turn["left_out"]) == (short, 0)
    assert "3 or 4 sentences" not in chat.generator.asked[1]

    turn = ask(chat, "Explain how the town of Rampur was founded", invented, invented.split(" The")[0])
    assert (turn["match"], turn["answer"], turn["left_out"]) == ("none", "", 1)


@pytest.mark.parametrize("answer", [
    "The texts do not provide the year of Rampur.", "The given texts don't explicitly mention Rampur. It is a town.", "NOT IN FILES",
])
def test_every_way_of_saying_no_is_the_same(chat, answer):
    turn = ask(chat, "Explain how the town of Rampur was founded", answer)
    assert (turn["match"], turn["answer"], len(chat.generator.asked)) == ("none", "", 1)


def test_every_source_is_named_and_the_main_one_comes_first():
    texts = ["Iron rusts in water.", "Gold never rusts.", "Copper turns green.", "Silver turns black.", "Lead is soft."]
    chunks = [{"text": text, "name": "Metals.pdf", "page": i + 1} for i, text in enumerate(texts)]
    answer = "Gold never rusts. " + " ".join(text for text in texts if "Gold" not in text)
    assert [s["place"] for s in SourceService(WordModel()).find(answer, chunks)] == ["page 2", "page 1", "page 3", "page 4", "page 5"]
