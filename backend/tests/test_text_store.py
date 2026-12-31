import pytest

from app.storage.text_store import TextStore

PHYSICS = {
    f"p{i}": f"Electromagnetism formula {i}: force equals charge times field."
    for i in range(60)
}
BIOLOGY = {
    f"b{i}": f"Photosynthesis step {i} converts light energy in the chloroplast."
    for i in range(60)
}


def test_text_comes_back_exactly(tmp_path):
    TextStore("ai", tmp_path).save(PHYSICS)
    assert TextStore("ai", tmp_path).load() == PHYSICS


def test_adding_documents_keeps_the_old_text(tmp_path):
    store = TextStore("ai", tmp_path)
    store.save(PHYSICS)
    store.save(BIOLOGY)
    assert store.load() == {**PHYSICS, **BIOLOGY}


def test_saving_the_same_document_again_adds_nothing(tmp_path):
    store = TextStore("ai", tmp_path)
    store.save(PHYSICS)
    size = store.path.stat().st_size
    store.save(PHYSICS)
    assert store.load() == PHYSICS
    assert store.path.stat().st_size == size


def test_each_ai_is_separate(tmp_path):
    TextStore("physics", tmp_path).save(PHYSICS)
    TextStore("biology", tmp_path).save(BIOLOGY)
    assert TextStore("physics", tmp_path).load() == PHYSICS
    assert TextStore("biology", tmp_path).load() == BIOLOGY


def test_unknown_ai_has_no_text_and_creates_no_file(tmp_path):
    assert TextStore("missing", tmp_path).load() == {}
    assert list(tmp_path.iterdir()) == []


def test_empty_and_unusual_text(tmp_path):
    texts = {"empty": "", "hindi": "\u0935\u093f\u0926\u094d\u092f\u0941\u0924 " * 20, "odd": "\x00 \ud800 \n\n"}
    store = TextStore("ai", tmp_path)
    store.save(texts)
    assert store.load() == texts


def test_file_is_smaller_than_the_text(tmp_path):
    store = TextStore("ai", tmp_path)
    texts = {f"{i:032x}": PHYSICS[f"p{i}"] * 8 for i in range(60)}
    store.save(texts)
    assert store.path.stat().st_size < sum(map(len, texts.values()))


@pytest.mark.parametrize("position", [0, 5, 40, -1])
def test_damaged_file_is_reported(tmp_path, position):
    store = TextStore("ai", tmp_path)
    store.save(PHYSICS)
    data = bytearray(store.path.read_bytes())
    data[position] ^= 1
    store.path.write_bytes(data)
    with pytest.raises(ValueError, match="damaged"):
        store.load()


def test_failed_save_keeps_the_previous_file(tmp_path, monkeypatch):
    store = TextStore("ai", tmp_path)
    store.save(PHYSICS)
    read = TextStore._read

    def damaged(path, chunk_ids=None):
        texts = read(path, chunk_ids)
        if path.suffix == ".tmp":
            texts.popitem()
        return texts

    monkeypatch.setattr(TextStore, "_read", staticmethod(damaged))
    with pytest.raises(ValueError, match="does not match"):
        store.save(BIOLOGY)
    monkeypatch.undo()

    assert store.load() == PHYSICS
    assert [p.name for p in tmp_path.iterdir()] == ["ai.bin"]
