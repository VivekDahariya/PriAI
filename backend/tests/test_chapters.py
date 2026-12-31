import fitz
import pytest

from app.ingestion.chapters import _number, find_chapters, find_text_chapters
from app.ingestion.loader import load_chapters
from app.processing.pipeline import process_content
from app.services.small_talk import reply_to_small_talk
from app.services.source_service import describe
from app.storage.chroma import ChromaVectorStore

# The same home, builder and texts as the page tests.
from tests.test_pages import builder, sentences  # noqa: F401


def make_book(path, pages, outline=None):
    """pages are lists of (font size, text)."""
    document = fitz.open()
    for lines in pages:
        page, y = document.new_page(), 60
        for size, text in lines:
            for part in [text[i:i + 90] for i in range(0, len(text), 90)]:
                page.insert_text((50, y), part, fontsize=size)
                y += size * 1.5
    if outline:
        document.set_toc(outline)
    document.save(path)
    return str(path)


def found(path):
    with fitz.open(path) as document:
        return [(chapter.title, chapter.page) for chapter in find_chapters(document)]


BODY = (11, sentences("text", 12))


def test_the_outline_gives_the_chapters(tmp_path):
    outline = [
        [1, "Preface", 1], [1, "Part I  Basics", 2], [2, "1 Force", 3], [3, "1.1 Units", 3], [2, "Exercises", 5],
        [2, "2 Work", 6], [2, "Exercises", 8], [1, "Part II  More", 9], [2, "3 Heat", 10], [1, "Index", 12],
    ]
    book = make_book(tmp_path / "a.pdf", [[BODY]] * 12, outline)
    assert found(book) == [("Preface", 1), ("1 Force", 3), ("2 Work", 6), ("3 Heat", 10), ("Index", 12)]


def test_a_title_above_all_chapters_is_not_one(tmp_path):
    book = make_book(tmp_path / "a.pdf", [[BODY]] * 8, [[1, "My Book", 1], [2, "Cells", 2], [2, "Genes", 5]])
    assert found(book) == [("Cells", 2), ("Genes", 5)]


def test_slides_with_an_entry_for_each_page_have_no_chapters(tmp_path):
    slides = make_book(tmp_path / "a.pdf", [[BODY]] * 12, [[1, f"Slide {i}", i] for i in range(1, 13)])
    assert found(slides) == []


def test_headings_with_numbers_are_found_without_an_outline(tmp_path):
    names = ["Optics", "Waves", "Heat"]
    contents = [(14, "Contents"), *[(18, f"Chapter {i}: {name}") for i, name in enumerate(names, 1)]]
    pages = [contents]
    for i, name in enumerate(names, 1):
        # The title stands under the number, and the number is on top of every page.
        pages += [[(18, f"CHAPTER {i}"), (18, name), BODY]] + [[(9, f"Chapter {i}"), BODY]] * 3
    assert found(make_book(tmp_path / "a.pdf", pages)) == [
        ("Chapter 1: Optics", 2), ("Chapter 2: Waves", 6), ("Chapter 3: Heat", 10)
    ]


def test_large_headings_are_found_but_not_the_cover(tmp_path):
    pages = [[(40, "Biology"), (24, "Asha Verma")]]
    for name in ("The Cell", "Plants", "Animals"):
        pages += [[(24, name), BODY], [(15, "A section"), BODY], [BODY], [BODY]]
    assert found(make_book(tmp_path / "a.pdf", pages)) == [("The Cell", 2), ("Plants", 6), ("Animals", 10)]


@pytest.mark.parametrize("pages", [
    # A letter, a paper with sections, and a text that only mentions chapters.
    [[(24, "Offer"), BODY]] * 2,
    [[(16, f"Section {i}a"), BODY, (16, f"Section {i}b"), BODY] for i in range(12)],
    [[(11, "Chapter 3"), BODY], [(11, "Chapter 1"), BODY]] * 6,
])
def test_other_documents_have_no_chapters(tmp_path, pages):
    assert found(make_book(tmp_path / "a.pdf", pages)) == []


def test_chapters_in_a_text_file():
    body = "Alice went on. " * 100
    text = f"CHAPTER I.\nCHAPTER II.\nCHAPTER IV.\n\nCHAPTER I. Down the Hole\n{body}\nCHAPTER II.\n{body}\nCHAPTER IV: Tea\n{body}"
    assert [title for _, title in find_text_chapters(text)] == ["Chapter 1: Down the Hole", "Chapter 2", "Chapter 4: Tea"]
    chunks = process_content(text)
    assert chunks[0].group == {} and chunks[-1].group == {"chapter": "Chapter 4: Tea"}
    assert find_text_chapters(f"Chapter 2 is better than\nChapter 1\n{body}") == []
    assert [_number(n) for n in ("IV", "ix", "14", "XIX")] == [4, 9, 14, 19]


def test_no_text_belongs_to_two_chapters(builder, tmp_path):
    cats, dogs = sentences("cat", 24), sentences("dog", 24)
    pages = [[BODY], [(11, cats)], [(11, cats), (18, "2 Dogs"), (11, dogs)], [(11, dogs)]]
    book = make_book(tmp_path / "book.pdf", pages, [[1, "1 Cats", 2], [1, "2 Dogs", 3]])
    builder.build("Pets", [book])

    store = ChromaVectorStore("pets")
    chunks = store.get_by_knowledge_units([f"KU{i}" for i in range(1, 60)])
    for chunk in chunks:
        assert not ("cat" in chunk["text"] and "dog" in chunk["text"])
        expected = "1 Cats" if "cat" in chunk["text"] else "2 Dogs" if "dog" in chunk["text"] else None
        assert chunk["chapter"] == expected
    assert {chunk["page"] for chunk in chunks if chunk["chapter"] == "2 Dogs"} == {3, 4}
    assert store.chapters_of(book) == [{"title": "1 Cats", "page": 2}, {"title": "2 Dogs", "page": 3}]

    # The title is stored once, and not on every chunk or page.
    assert sum("chapter" in node.metadata for node in store.tree.nodes.values()) == 2
    dog = next(chunk for chunk in chunks if chunk["chapter"] == "2 Dogs" and chunk["page"] == 4)
    assert describe(dog, "")["chapter"] == "2 Dogs" and describe(dog, "")["place"] == "page 4"

    store.remove_source(book)
    assert ChromaVectorStore("pets").chapters_of(book) == []


def test_a_broken_outline_does_not_stop_the_build(tmp_path, monkeypatch, capsys):
    book = make_book(tmp_path / "a.pdf", [[BODY]] * 3)
    monkeypatch.setattr("app.ingestion.loader.find_chapters", lambda document: 1 / 0)
    assert load_chapters(book) == []
    assert "Could not look for chapters" in capsys.readouterr().out


@pytest.mark.parametrize("message, start", [
    ("hello", "Hello!"), ("Hiiii!", "Hello!"), ("hey there", "Hello!"), ("Hello, good morning", "Hello!"),
    ("thanks a lot", "You're welcome"), ("What can you do?", "I answer"),
    ("What is hello in Hindi?", None), ("Who said hello", None), ("How are cells made?", None), ("thanks to whom", None),
])
def test_small_talk(message, start):
    reply = reply_to_small_talk(message, lambda: ["sample.pdf"])
    assert reply is None if start is None else reply.startswith(start) and "sample.pdf" in reply
