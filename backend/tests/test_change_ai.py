import json
import os
import subprocess
import sys
import threading
from datetime import date
from pathlib import Path

import chromadb
import numpy
import pytest
from fastapi.testclient import TestClient

from app.api import build as build_api
from app.api import registry as registry_api
from app.compiler.concept_store import ConceptStore
from app.main import app
from app.registry.manager import RegistryManager
from app.services import build_service
from app.services.build_jobs import BuildJobs
from app.services.library_service import LibraryService
from app.storage import chroma
from app.storage.chat_history import ChatHistory
from app.storage.chroma import ChromaVectorStore

BACKEND = Path(__file__).resolve().parents[1]

SEA = "Coral reefs protect the coast of Goa. Fish live in coral reefs. "
WAR = "Robert Clive won the Battle of Plassey in Bengal. Mir Jafar betrayed the Nawab. "
SKY = "Clouds are made of water drops. Rain falls from clouds over Goa. "


class FakeModel:
    go_on = threading.Event()
    waiting = threading.Event()

    def encode(self, texts):
        FakeModel.waiting.set()
        assert FakeModel.go_on.wait(20)
        return numpy.array([[len(t), t.count("e") + 1.0] for t in texts], dtype="float32")


@pytest.fixture
def home(tmp_path, monkeypatch):
    client = chromadb.PersistentClient(path=str(tmp_path / "database"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(chroma.chromadb, "PersistentClient", lambda path: client)
    monkeypatch.setattr(build_service, "load_embedding_model", FakeModel)
    Path("database/uploads").mkdir()
    FakeModel.go_on.set()
    FakeModel.waiting.clear()
    for name, text in (("sea.txt", SEA), ("war.txt", WAR), ("sky.txt", SKY)):
        Path(name).write_text(text * 12)
    builder = build_service.BuildService()
    jobs = BuildJobs(lambda: builder)
    monkeypatch.setattr(build_api, "jobs", jobs)
    monkeypatch.setattr(registry_api, "library", LibraryService())
    yield tmp_path
    FakeModel.go_on.set()
    jobs.stop(wait=True)


def done():
    build_api.jobs.thread.join(30)
    return build_api.jobs.status()


def make(name="World", files=("sea.txt", "war.txt")):
    build_api.jobs.start(name, "Any", "Text", [str(Path(f).resolve()) for f in files])
    status = done()
    assert status["state"] == "done", status
    return status["ai_id"]


def names(ai_id):
    return [f["name"] for f in LibraryService().get(ai_id)["files"]]


def file_id(ai_id, name):
    return next(f["id"] for f in LibraryService().get(ai_id)["files"] if f["name"] == name)


def everything():
    # PriAI never gives a text to ChromaDB. But ChromaDB writes its .bin files
    # without clearing the memory first, so scraps of any text can be in them.
    return " ".join(
        p.read_bytes().decode("latin-1")
        for p in Path("database").rglob("*") if p.is_file() and "sqlite" not in p.name and p.suffix != ".bin"
    )


def content(ai_id):
    """What an AI knows, without the numbers it uses inside."""
    store = ChromaVectorStore(ai_id)
    texts = store.texts.load()
    units = {m["knowledge_unit_id"]: texts[i] for i, m in zip(*[store.collection.get()[k] for k in ("ids", "metadatas")])}
    return (
        sorted(texts.values()),
        sorted((c["name"], sorted(units[u] for u in c["chunk_ids"])) for c in ConceptStore().load(ai_id)),
    )


def test_removing_a_file_leaves_the_ai_as_if_it_was_never_added(home):
    ai_id = make()
    fresh = make("Only sea", ["sea.txt"])
    copy = file_id(ai_id, "war.txt")
    registry_api.library.list_all()
    ai = registry_api.library.remove_file(ai_id, copy)
    assert [f["name"] for f in ai["files"]] == ["sea.txt"] and ai["documents"] == 1
    assert ai["chunks"] == ChromaVectorStore(ai_id).count()
    assert content(ai_id) == content(fresh)
    assert not Path(copy).exists() and Path("war.txt").exists()
    assert "Clive" not in everything() and "Clive" not in str(ChromaVectorStore(ai_id).tree.nodes)


def test_files_added_after_a_removal_never_share_numbers(home):
    ai_id = make(files=["sea.txt", "war.txt", "sky.txt"])
    registry_api.library.remove_file(ai_id, file_id(ai_id, "sea.txt"))
    build_api.jobs.add_files(ai_id, [str(home / "sea.txt")])
    status = done()
    assert (status["state"], status["kind"], status["ai_id"]) == ("done", "add", ai_id)
    assert names(ai_id) == ["war.txt", "sky.txt", "sea.txt"]
    stored = ChromaVectorStore(ai_id).collection.get()["metadatas"]
    units = [m["knowledge_unit_id"] for m in stored]
    assert len(units) == len(set(units))
    assert content(ai_id) == content(make("Fresh", ["war.txt", "sky.txt", "sea.txt"]))
    ai = LibraryService().get(ai_id)
    assert (ai["subject"], ai["description"], ai["documents"]) == ("Any", "Text", 3)


def test_the_same_file_is_not_added_twice(home):
    ai_id = make()
    Path("copy of sea.txt").write_bytes(Path("sea.txt").read_bytes())
    for path in ("sea.txt", "copy of sea.txt"):
        with pytest.raises(ValueError, match="is already in World"):
            build_api.jobs.add_files(ai_id, [path])


def test_build_again_reads_the_newest_version_and_keeps_the_chat(home):
    ai_id = make()
    ChatHistory(ai_id).add({"question": "Hi?"})
    old_copy = file_id(ai_id, "sea.txt")
    os.utime(old_copy, (1_600_000_000, 1_600_000_000))
    Path("sea.txt").write_text("Whales sing under water. " * 20)
    Path("war.txt").unlink()  # Then PriAI's own copy is used.
    status = build_api.jobs.build_again(ai_id)
    assert (status["kind"], status["replaces"]) == ("again", ai_id)
    new_id = done()["ai_id"]
    assert build_api.jobs.status()["state"] == "done"
    [ai] = LibraryService().list_all()
    assert (ai["id"], ai["name"], ai["subject"], names(new_id)) == (new_id, "World", "Any", ["sea.txt", "war.txt"])
    texts = " ".join(ChromaVectorStore(new_id).texts.load().values())
    assert "Whales" in texts and "Clive" in texts and "Coral" not in texts
    assert ChatHistory(new_id).load() == [{"question": "Hi?"}]
    assert not ChromaVectorStore.exists(ai_id) and not Path(old_copy).exists()
    # Building again is not adding.
    assert [f["added"][:4] for f in LibraryService().get(new_id)["files"]] == ["2020", str(date.today().year)]
    # The place of the user's own file is still known the next time.
    Path("sea.txt").write_text("Dolphins jump over waves. " * 20)
    build_api.jobs.build_again(new_id)
    assert "Dolphins" in " ".join(ChromaVectorStore(done()["ai_id"]).texts.load().values())


@pytest.mark.parametrize("how", ["stop", "fail"])
def test_the_old_ai_stays_when_building_again_does_not_work(home, monkeypatch, how):
    ai_id = make()
    ChatHistory(ai_id).add({"question": "Hi?"})
    before = (content(ai_id), RegistryManager().list_all(), sorted(Path("database/uploads").iterdir()))
    if how == "stop":
        FakeModel.go_on.clear()
        FakeModel.waiting.clear()
        build_api.jobs.build_again(ai_id)
        assert FakeModel.waiting.wait(20)
        # It can still be used, but not changed.
        assert LibraryService().get(ai_id)["files"]
        api = TestClient(app)
        assert "is being built" in api.delete(f"/ais/{ai_id}").json()["detail"]
        assert api.post(f"/ais/{ai_id}/files/remove", json={"id": "x"}).status_code == 400
        # Renaming during the build is kept.
        build_api.jobs.stop()
        FakeModel.go_on.set()
    else:
        Path("sea.txt").write_text(" ")
        build_api.jobs.build_again(ai_id)
    assert done()["state"] == {"stop": "stopped", "fail": "failed"}[how]
    assert (content(ai_id), RegistryManager().list_all(), sorted(Path("database/uploads").iterdir())) == before
    assert ChatHistory(ai_id).load() and not ChromaVectorStore.exists("world_2")


def test_a_new_name_given_during_the_build_is_kept(home):
    ai_id = make()
    FakeModel.go_on.clear()
    FakeModel.waiting.clear()
    build_api.jobs.build_again(ai_id)
    FakeModel.waiting.wait(20)
    registry_api.library.change_details(ai_id, "Earth", "Geography", "")
    FakeModel.go_on.set()
    ai = LibraryService().get(done()["ai_id"])
    assert (ai["name"], ai["subject"]) == ("Earth", "Geography")


def test_deleting_an_ai_removes_everything_but_the_users_files(home):
    keep = make("Keep", ["sky.txt"])
    before = content(keep)
    folders = {p for p in Path("database").iterdir() if p.is_dir()}
    ai_id = make()
    ChatHistory(ai_id).add({"question": "Hi?"})
    registry_api.library.delete(ai_id)
    assert [ai["id"] for ai in LibraryService().list_all()] == [keep]
    assert content(keep) == before
    assert "Clive" not in everything() and "Coral" not in everything()
    assert {p for p in Path("database").iterdir() if p.is_dir()} - folders <= {Path("database/chats")}
    assert list(Path("database/chats").iterdir()) == []
    assert [p.name[37:] for p in Path("database/uploads").iterdir()] == ["sky.txt"]
    assert all(Path(f).exists() for f in ("sea.txt", "war.txt", "sky.txt"))
    assert make() == "world"


@pytest.mark.parametrize("damaged", ["hkr/world.json", "text/world.bin", "concepts/world.json"])
def test_a_damaged_ai_can_be_deleted(home, damaged):
    ai_id = make()
    keep = make("Keep", ["sky.txt"])
    Path("database", damaged).write_bytes(b"{")
    registry_api.library.delete(ai_id)
    assert [ai["id"] for ai in LibraryService().list_all()] == [keep] and names(keep) == ["sky.txt"]
    assert not ChromaVectorStore.exists(ai_id)
    assert not list(Path("database").rglob("world.*"))
    assert make() == "world"


def test_files_outside_priai_or_used_by_two_ais_are_never_deleted(home):
    ai_id = make()
    shared = file_id(ai_id, "sea.txt")
    build_api.jobs.get_builder().build("Two", [shared, "war.txt"])
    registry_api.library.delete("two")
    assert Path(shared).exists() and Path("war.txt").exists()


def test_api(home):
    api = TestClient(app)
    ai_id, other = make(), make("Sky", ["sky.txt"])
    url = f"/ais/{ai_id}"
    changed = api.patch(url, json={"name": " My  World ", "subject": "S ", "description": "D"}).json()
    assert (changed["id"], changed["name"], changed["subject"], changed["description"]) == (ai_id, "My World", "S", "D")
    assert api.patch(url, json={"name": "MY WORLD"}).status_code == 200
    assert "already have an AI called SKY" in api.patch(url, json={"name": "SKY"}).json()["detail"]
    assert api.patch(url, json={"name": " "}).json()["detail"] == "Give your AI a name."
    files = api.get(url).json()["files"]
    assert len(api.post(f"{url}/files/remove", json={"id": files[0]["id"]}).json()["files"]) == 1
    assert "no longer part" in api.post(f"{url}/files/remove", json={"id": files[0]["id"]}).json()["detail"]
    assert "at least one file" in api.post(f"{url}/files/remove", json={"id": files[1]["id"]}).json()["detail"]
    assert api.post(f"{url}/files", json={"paths": []}).status_code == 400
    assert api.post(f"{url}/files", json={"paths": [str(home / 'sky.txt')]}).json()["kind"] == "add"
    done()
    assert api.post(f"{url}/build").json()["replaces"] == ai_id
    done()
    assert api.delete(f"/ais/{other}").json()["success"]
    for call in (api.get, api.delete):
        assert call(f"/ais/{other}").status_code == 404
    assert api.post(f"/ais/{other}/build").status_code == 404


def test_the_list_of_ais_survives_a_crash_while_saving(home, monkeypatch):
    make()
    before = RegistryManager().list_all()

    def crash(*_, **__):
        raise OSError("disk full")

    monkeypatch.setattr(json, "dump", crash)
    with pytest.raises(OSError):
        RegistryManager().update("world", name="X")
    monkeypatch.undo()
    assert json.loads((home / "registry.json").read_text()) == before


def test_reading_ais_at_the_same_moment(tmp_path):
    # In a new process, because the error is in opening the database first.
    script = f"""
import sys; sys.path.insert(0, {str(BACKEND)!r})
from concurrent.futures import ThreadPoolExecutor
from app.services.library_service import LibraryService
library = LibraryService()
with ThreadPoolExecutor(8) as pool:
    lists = list(pool.map(lambda _: library.list_all(), range(8)))
print(all(ai["files"] for ais in lists for ai in ais), len(lists[0]))
"""
    prepare = f"""
import sys, json; sys.path.insert(0, {str(BACKEND)!r})
from app.storage.chroma import ChromaVectorStore
for i in range(5):
    ChromaVectorStore(f"ai_{{i}}").collection.add(ids=["a"], embeddings=[[1.0, 0.0]], documents=["x"], metadatas=[{{"source": "a.txt"}}])
json.dump([{{"id": f"ai_{{i}}", "name": "x", "created_at": "2026"}} for i in range(5)], open("registry.json", "w"))
"""
    subprocess.run([sys.executable, "-c", prepare], cwd=tmp_path, check=True)
    for _ in range(3):
        result = subprocess.run([sys.executable, "-c", script], cwd=tmp_path, capture_output=True, text=True)
        assert result.stdout.strip() == "True 5", result.stdout + result.stderr
