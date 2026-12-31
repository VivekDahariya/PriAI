import json
import threading

import chromadb
import fitz
import numpy
import pytest
from fastapi.testclient import TestClient

from app.api import build as build_api
from app.main import app
from app.services import build_service
from app.services.build_jobs import BuildJobs
from app.services.library_service import LibraryService
from app.storage import chroma
from app.storage.chroma import ChromaVectorStore


class FakeModel:
    # Lets a test hold a build in the middle of learning.
    waiting = threading.Event()
    go_on = threading.Event()

    def __init__(self):
        pass

    def encode(self, texts):
        FakeModel.waiting.set()
        assert FakeModel.go_on.wait(20)
        return numpy.array([[len(text), text.count("e") + 1.0] for text in texts], dtype="float32")


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    client = chromadb.PersistentClient(path=str(tmp_path / "database"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(chroma.chromadb, "PersistentClient", lambda path: client)
    monkeypatch.setattr(build_service, "load_embedding_model", FakeModel)
    (tmp_path / "database/uploads").mkdir()
    FakeModel.waiting.clear()
    FakeModel.go_on.set()
    builder = build_service.BuildService()
    jobs = BuildJobs(lambda: builder)
    monkeypatch.setattr(build_api, "jobs", jobs)
    yield jobs
    FakeModel.go_on.set()
    jobs.stop(wait=True)


def text_file(folder, name="notes.txt", text="Coral reefs protect coastal water from strong waves. " * 60):
    (folder / name).write_text(text)
    return str(folder / name)


def finish(jobs):
    jobs.thread.join(30)
    return jobs.status()


def saved_files(folder):
    return sorted(str(p.relative_to(folder)) for p in (folder / "database").rglob("*") if p.is_file() and p.suffix not in (".sqlite3", ".bin"))


def test_build_reports_and_saves_everything(jobs, tmp_path, monkeypatch):
    seen = []
    report = build_service.BuildService.build

    def spy(self, *args, **options):
        inner = options["report"]

        def record(**changes):
            inner(**changes)
            seen.append(json.loads(json.dumps(jobs.status())))

        return report(self, *args, **{**options, "report": record})

    monkeypatch.setattr(build_service.BuildService, "build", spy)
    jobs.start("  Sea   Life ", "Biology ", " My notes ", [text_file(tmp_path), text_file(tmp_path, "more.txt")])
    status = finish(jobs)
    assert (status["state"], status["percent"], status["problem"]) == ("done", 100, None)
    assert [file["done"] for file in status["files"]] == [1, 1]

    percents = [s["percent"] for s in seen]
    assert percents == sorted(percents) and percents[-1] == 97 and len(set(percents)) > 5
    assert list(dict.fromkeys(s["stage"] for s in seen)) == ["reading", "learning", "saving"]
    # Files are learned one after the other.
    assert all(s["files"][1]["done"] == 0 or s["files"][0]["done"] == 1 for s in seen)

    ai = LibraryService().get("sea_life")
    assert (ai["name"], ai["subject"], ai["description"]) == ("Sea Life", "Biology", "My notes")
    assert [file["name"] for file in ai["files"]] == ["notes.txt", "more.txt"]
    assert ChromaVectorStore("sea_life").count() == ai["chunks"] > 0


def test_stop_leaves_nothing_behind(jobs, tmp_path):
    before = saved_files(tmp_path)
    FakeModel.go_on.clear()
    jobs.start("Sea", "Biology", "", [text_file(tmp_path)])
    assert FakeModel.waiting.wait(20)
    assert ChromaVectorStore.exists("sea")
    assert jobs.stop()["stopping"]
    FakeModel.go_on.set()
    assert finish(jobs)["state"] == "stopped"
    assert not ChromaVectorStore.exists("sea")
    assert saved_files(tmp_path) == before
    assert LibraryService().list_all() == []
    # The same name can be used again right away.
    jobs.start("Sea", "Biology", "", [text_file(tmp_path)])
    assert finish(jobs)["state"] == "done"


def test_failed_build_says_why_and_leaves_nothing_behind(jobs, tmp_path):
    before = saved_files(tmp_path)
    for files, message in (
        ([text_file(tmp_path), text_file(tmp_path, "empty.txt", "")], "No readable text found in empty.txt"),
        ([str(tmp_path / "gone.pdf")], "gone.pdf could not be opened"),
        ([text_file(tmp_path), str(tmp_path)], "could not be opened"),
        ([text_file(tmp_path, "a.docx")], "a.docx: .docx files are not supported yet"),
    ):
        jobs.start("Sea", "Biology", "", files)
        status = finish(jobs)
        assert status["state"] == "failed" and message in status["problem"]
        assert saved_files(tmp_path) == before
    assert LibraryService().list_all() == []


def test_failure_while_saving_removes_the_half_saved_ai(jobs, tmp_path, monkeypatch):
    before = saved_files(tmp_path)

    def full_disk(self, ai_id, relations):
        raise OSError("No space left on device")

    monkeypatch.setattr(build_service.RelationStore, "save", full_disk)
    jobs.start("Sea", "Biology", "", [text_file(tmp_path)])
    status = finish(jobs)
    assert status["state"] == "failed" and "No space left on device" in status["problem"]
    assert saved_files(tmp_path) == before and not ChromaVectorStore.exists("sea")


def test_names_in_any_language_and_names_that_look_alike(jobs, tmp_path):
    path = text_file(tmp_path)
    names = ["भौतिकी", "रसायन", "C", "C++", "Physics", "Physics!", "x" * 200, "../../Sea"]
    for name in names:
        jobs.start(name, "Any", "", [path])
        assert finish(jobs)["state"] == "done", jobs.status()
    ais = LibraryService().list_all()
    assert [ai["name"] for ai in ais] == names
    assert len({ai["id"] for ai in ais}) == len(names)
    assert all(len(ai["files"]) == 1 for ai in ais)


def test_data_of_a_removed_ai_is_not_mixed_in(jobs, tmp_path):
    jobs.start("Sea", "Biology", "", [text_file(tmp_path)])
    finish(jobs)
    jobs.registry.delete("sea")
    jobs.start("Sea", "Biology", "", [text_file(tmp_path, "other.txt")])
    assert finish(jobs)["ai_id"] == "sea_2"
    assert [f["name"] for f in LibraryService().get("sea_2")["files"]] == ["other.txt"]


def test_api_answers_in_plain_words(jobs, tmp_path):
    api = TestClient(app)
    path = text_file(tmp_path)
    assert api.get("/builds/current").json() is None
    assert api.post("/builds", json={"name": " ", "paths": [path]}).json()["detail"] == "Give your AI a name."
    assert "at least one" in api.post("/builds", json={"name": "Sea", "paths": []}).json()["detail"]

    FakeModel.go_on.clear()
    started = api.post("/builds", json={"name": "Sea", "subject": "Biology", "paths": [path]})
    assert started.status_code == 200 and started.json()["state"] == "building"
    FakeModel.waiting.wait(20)
    second = api.post("/builds", json={"name": "Sky", "paths": [path]})
    assert second.status_code == 400 and "Sea is not finished yet" in second.json()["detail"]
    FakeModel.go_on.set()
    finish(jobs)
    assert api.get("/builds/current").json()["state"] == "done"
    same = api.post("/builds", json={"name": "SEA", "paths": [path]})
    assert "already have an AI called SEA" in same.json()["detail"]


def test_picture_pages_are_reported_but_blank_pages_are_not(jobs, tmp_path):
    with fitz.open() as pdf:
        for text in ("Coral reefs protect the coast.", None, "", "Waves carry energy."):
            page = pdf.new_page()
            if text is None:
                image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 40))
                image.clear_with(120)
                page.insert_image((50, 50, 400, 400), pixmap=image)
            elif text:
                page.insert_text((50, 50), text)
        pdf.save(tmp_path / "sea.pdf")
    jobs.start("Sea", "Biology", "", [str(tmp_path / "sea.pdf")])
    status = finish(jobs)
    assert status["state"] == "done"
    assert status["files"][0]["picture_pages"] == [2]


def test_adding_files_the_old_way_keeps_subject(jobs, tmp_path):
    jobs.start("Sea", "Biology", "Notes", [text_file(tmp_path)])
    finish(jobs)
    jobs.get_builder().build("Sea", [text_file(tmp_path, "b.txt")])
    ai = LibraryService().get("sea")
    assert (ai["subject"], ai["description"], len(ai["files"])) == ("Biology", "Notes", 2)


def test_failing_to_add_a_file_keeps_the_existing_ai(jobs, tmp_path):
    jobs.start("Sea", "Biology", "", [text_file(tmp_path)])
    finish(jobs)
    count = ChromaVectorStore("sea").count()
    with pytest.raises(ValueError):
        jobs.get_builder().build("Sea", [text_file(tmp_path, "empty.txt", "")])
    assert ChromaVectorStore("sea").count() == count
    assert LibraryService().get("sea")
