import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api import settings as settings_api
from app.generation import answer_models, ollama_server
from app.generation.answer_models import AnswerModels, chosen_model
from app.generation.generator import Generator
from app.main import app
from app.storage.settings import Settings

SMALL, LARGE = "qwen2.5:3b", "qwen2.5:7b"
SIZE = 1_929_912_432


class FakeOllama:
    """Ollama with some models, and a download that a test can hold."""

    def __init__(self, monkeypatch, folder):
        self.installed = {}
        self.running = True
        self.starts = 0
        self.abilities = {}
        self.go_on = threading.Event()
        self.go_on.set()
        self.halfway = threading.Event()
        self.error = None

        monkeypatch.setenv("OLLAMA_MODELS", str(folder / "models"))
        monkeypatch.setattr(ollama_server.ollama, "list", self.list)
        monkeypatch.setattr(answer_models.ollama, "pull", self.pull)
        monkeypatch.setattr(answer_models.ollama, "show", lambda name: SimpleNamespace(
            capabilities=self.abilities.get(name, ["completion"])))
        monkeypatch.setattr(ollama_server, "_find", lambda: "/bin/ollama")
        monkeypatch.setattr(ollama_server, "_start", self.start)

    def start(self):
        self.running = True
        self.starts += 1

    def list(self):
        if not self.running:
            raise ConnectionError
        return SimpleNamespace(models=[SimpleNamespace(model=n, size=s) for n, s in self.installed.items()])

    def pull(self, name, stream):
        yield SimpleNamespace(digest=None, completed=None, total=None)
        yield SimpleNamespace(digest="a", completed=None, total=SIZE)
        yield SimpleNamespace(digest="a", completed=SIZE // 2, total=SIZE)
        self.halfway.set()
        assert self.go_on.wait(20)
        if self.error:
            raise self.error
        yield SimpleNamespace(digest="a", completed=SIZE, total=SIZE)
        yield SimpleNamespace(digest="b", completed=400, total=400)
        self.installed[name] = SIZE


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake = FakeOllama(monkeypatch, tmp_path)
    monkeypatch.setattr(settings_api, "models", AnswerModels())
    monkeypatch.setattr(answer_models.shutil, "disk_usage", lambda _: SimpleNamespace(free=10**12))
    monkeypatch.setattr(answer_models, "_memory_gb", lambda: 8)
    yield fake
    fake.go_on.set()
    settings_api.models.stop_download(wait=True)


api = TestClient(app)


def test_first_start_downloads_the_model_with_progress(fake):
    status = api.get("/model").json()
    assert (status["name"], status["has_ollama"], status["installed"], status["download"]) == (SMALL, True, False, None)
    fake.go_on.clear()
    api.post("/model/download", json={"name": SMALL})
    assert fake.halfway.wait(20)
    download = api.get("/model").json()["download"]
    assert (download["name"], download["done"], download["bytes"]) == (SMALL, SIZE // 2, SIZE)
    assert "still being downloaded" in api.post("/model/download", json={"name": LARGE}).json()["detail"]
    fake.go_on.set()
    settings_api.models.thread.join(20)
    status = api.get("/model").json()
    assert (status["installed"], status["download"], status["problem"]) == (True, None, None)


def test_a_finished_download_is_used_from_then_on(fake):
    fake.installed[SMALL] = SIZE
    assert Generator().model == SMALL
    api.post("/model/download", json={"name": LARGE})
    settings_api.models.thread.join(20)
    assert Generator().model == LARGE == chosen_model()
    assert api.post("/model/choose", json={"name": SMALL}).json()["name"] == SMALL == Generator().model


def test_stopping_keeps_the_old_model(fake):
    fake.installed[SMALL] = SIZE
    fake.go_on.clear()
    api.post("/model/download", json={"name": LARGE})
    fake.halfway.wait(20)
    api.post("/model/download/stop")
    fake.go_on.set()
    settings_api.models.thread.join(20)
    status = api.get("/model").json()
    assert (status["name"], status["download"], status["problem"]) == (SMALL, None, None)


@pytest.mark.parametrize("error, message", [
    (Exception('pull model manifest: Get "https://registry.ollama.ai": dial tcp: lookup registry.ollama.ai: no such host'), "Check your internet connection"),
    (ConnectionError("Failed to connect"), "Check your internet connection"),
    (Exception("write /models/blobs: no space left on device"), "not enough free space"),
    (Exception("something odd"), "did not work: something odd"),
])
def test_a_failed_download_says_why(fake, error, message):
    fake.error = error
    api.post("/model/download", json={"name": SMALL})
    settings_api.models.thread.join(20)
    status = api.get("/model").json()
    assert message in status["problem"] and status["download"] is None and not status["installed"]
    # Trying again starts clean.
    fake.error = None
    api.post("/model/download", json={"name": SMALL})
    settings_api.models.thread.join(20)
    assert api.get("/model").json()["problem"] is None


def test_too_little_space_is_said_before_downloading(fake, monkeypatch):
    monkeypatch.setattr(answer_models.shutil, "disk_usage", lambda _: SimpleNamespace(free=10**9))
    answer = api.post("/model/download", json={"name": SMALL})
    assert answer.status_code == 400 and "needs 1.9 GB, and only 1.0 GB" in answer.json()["detail"]
    assert api.post("/model/download", json={"name": "other/model"}).status_code == 400


def test_choices_leave_out_models_that_do_not_work(fake):
    fake.installed = {SMALL: SIZE, "qwen3:4b": 5, "nomic-embed": 5, "llama3.2:3b": 7}
    fake.abilities = {"qwen3:4b": ["completion", "thinking"], "nomic-embed": ["embedding"]}
    choices = {c["name"]: c for c in api.get("/model/choices").json()}
    assert list(choices) == [SMALL, LARGE, "llama3.2:3b"]
    assert (choices[SMALL]["chosen"], choices[SMALL]["installed"], choices[SMALL]["warning"]) == (True, True, None)
    assert "This Mac has 8 GB" in choices[LARGE]["warning"] and not choices[LARGE]["installed"]
    for name in ("qwen3:4b", LARGE):
        assert api.post("/model/choose", json={"name": name}).status_code == 400
    assert api.post("/model/choose", json={"name": "llama3.2:3b"}).json()["title"] == "llama3.2:3b"


def test_the_home_screen_does_not_start_ollama_when_the_model_is_here(fake, tmp_path):
    fake.running = False
    manifest = tmp_path / "models/manifests/registry.ollama.ai/library/qwen2.5/3b"
    manifest.parent.mkdir(parents=True)
    manifest.touch()
    assert api.get("/model").json()["installed"] and fake.starts == 0
    # Without it, only Ollama knows if the models are in another folder.
    manifest.unlink()
    fake.installed[SMALL] = SIZE
    assert api.get("/model").json()["installed"] and fake.starts == 1


def test_without_ollama(fake, monkeypatch):
    fake.running = False

    def missing():
        raise ollama_server.AnswerModelMissing("Install it.")

    monkeypatch.setattr(ollama_server, "_find", lambda: None)
    monkeypatch.setattr(ollama_server, "_start", missing)
    status = api.get("/model").json()
    assert (status["has_ollama"], status["installed"]) == (False, False)
    assert api.get("/model/choices").json()["detail"] == "Install it."


def test_damaged_settings_fall_back_to_the_defaults(tmp_path):
    settings = Settings(tmp_path / "settings.json")
    settings.path.write_text("{broken")
    assert settings.get("model", "x") == "x"
    settings.set("model", "y")
    assert settings.get("model") == "y"


def test_storage(fake, tmp_path):
    (tmp_path / "database/uploads").mkdir(parents=True)
    (tmp_path / "database/uploads/a.pdf").write_bytes(b"x" * 500)
    (tmp_path / "registry.json").write_text('[{"id": "a"}]')
    assert api.get("/storage").json() == {"folder": str(tmp_path / "database"), "bytes": 500, "ais": 1}
