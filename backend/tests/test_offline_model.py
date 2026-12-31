import pytest

from app.embeddings import model


@pytest.fixture
def loads(monkeypatch):
    """Records how the model is loaded, without loading it."""
    calls = []

    def fake(name, **options):
        calls.append(options.get("local_files_only", False))
        if calls[-1] and fake.incomplete:
            raise OSError("not in the cached files")
        return object()

    fake.incomplete = False
    fake.calls = calls
    monkeypatch.setattr(model, "SentenceTransformer", fake)
    model._load.cache_clear()
    yield fake
    model._load.cache_clear()


def test_a_downloaded_model_never_asks_the_internet(loads, monkeypatch):
    monkeypatch.setattr(model, "try_to_load_from_cache", lambda *_: "/some/file")
    assert model.load_embedding_model() is model.load_embedding_model()
    assert loads.calls == [True]


def test_the_first_time_it_is_downloaded(loads, monkeypatch):
    monkeypatch.setattr(model, "try_to_load_from_cache", lambda *_: None)
    model.load_embedding_model()
    assert loads.calls == [False]


def test_a_download_that_was_cut_off_is_completed(loads, monkeypatch):
    monkeypatch.setattr(model, "try_to_load_from_cache", lambda *_: "/some/file")
    loads.incomplete = True
    model.load_embedding_model()
    assert loads.calls == [True, False]
