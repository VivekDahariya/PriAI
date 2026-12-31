import random

import pytest

from app.compiler.dictionary_builder import build_dictionary, dictionary_size
from app.compiler.dictionary_encoder import (
    MAX_IDS, SHORT_IDS, DictionaryEncoder, id_to_bytes, to_bytes
)


def test_only_words_that_save_space_are_replaced():
    text = "a an am " * 500 + "engineering " * 50 + "photosynthesis"
    assert build_dictionary([text]) == ["engineering"]


def test_skipped_words_do_not_use_up_numbers():
    text = "a " * 900 + "of " * 800 + "formula " * 95 + "charge " * 60
    words = build_dictionary([text])
    assert words == ["formula", "charge"]
    assert id_to_bytes(words.index("formula")) == id_to_bytes(0)


def test_result_is_smaller_including_the_dictionary():
    texts = ["Electromagnetism explains the electric field. " * 40]
    words = build_dictionary(texts)
    encoded = DictionaryEncoder(words).encode(texts[0])
    assert len(encoded) + dictionary_size(words) < len(to_bytes(texts[0]))


@pytest.mark.parametrize("text", [
    "",
    "Formula formula FORMULA, formula's formula_1!\n\tformula",
    "\u0935\u093f\u0926\u094d\u092f\u0941\u0924 \u03b1=\u03b2\u00b2 \u2211x \U0001f389 caf\u00e9 \u4f60\u597d",
    "fake id #id185 D1 \x00\x01\xc0\xfe\xff",
    "broken pdf character \ud800 kept",
])
def test_round_trip_is_exact(text):
    words = build_dictionary([text] * 50)
    encoder = DictionaryEncoder(words)
    assert encoder.decode(encoder.encode(text)) == text


def test_random_text_round_trips():
    rng = random.Random(7)
    pool = [chr(rng.randrange(1, 0xD7FF)) for _ in range(60)] + list("  abc.\n")
    for _ in range(200):
        text = "".join(rng.choices(pool, k=300))
        encoder = DictionaryEncoder(build_dictionary([text]))
        assert encoder.decode(encoder.encode(text)) == text


def test_short_and_long_ids_both_work():
    words = [f"word{i}" for i in range(SHORT_IDS + 300)]
    encoder = DictionaryEncoder(words)
    text = " ".join(words)
    assert encoder.decode(encoder.encode(text)) == text
    assert len(id_to_bytes(SHORT_IDS - 1)) == 2
    assert len(id_to_bytes(SHORT_IDS)) == 3
    assert len(id_to_bytes(MAX_IDS - 1)) == 3


def test_text_not_seen_during_build_still_works():
    encoder = DictionaryEncoder(build_dictionary(["gravity " * 30]))
    text = "gravity and completely new words"
    assert encoder.decode(encoder.encode(text)) == text


def test_damaged_data_is_reported():
    encoder = DictionaryEncoder(["gravity"])
    with pytest.raises(ValueError, match="Unknown word ID"):
        encoder.decode(id_to_bytes(5))
    with pytest.raises(ValueError, match="cut off"):
        encoder.decode(id_to_bytes(0)[:1])


def test_rebuild_gives_the_same_dictionary():
    text = "beta alpha gamma " * 40
    assert build_dictionary([text]) == build_dictionary([text])
