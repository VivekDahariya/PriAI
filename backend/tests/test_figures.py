import base64
from types import SimpleNamespace

import fitz
import pytest
from fastapi.testclient import TestClient

from app.ingestion.figures import draw_figure, find_figures
from app.ingestion.loader import load_figures
from app.main import app
from app.services import build_service
from app.services.figure_service import FigureService
from app.services.library_service import LibraryService
from app.storage.chroma import ChromaVectorStore

# The same home, chat and models as the other tests of answers.
from tests.test_chat_answers import WordModel, chat  # noqa: F401

PARAGRAPH = "Some text about the circuit that explains in many words how the current flows from one part to the other. "


def make_page(document, *parts):
    """parts are ("text", box, words) or ("circles", box)."""
    page = document.new_page()
    for kind, box, *words in parts:
        box = fitz.Rect(box)
        if kind == "text":
            page.insert_textbox(box, words[0], fontsize=11)
        else:
            for i in range(4):
                page.draw_circle(box.tl + (20 + i * 5, 20 + i * 5), 18)
            page.draw_rect(box)
            page.draw_line(box.tl, box.br)
    return page


def figures_on(*parts):
    document = fitz.open()
    make_page(document, *parts)
    return find_figures(document)


def contains(figure, box):
    return fitz.Rect(figure.box).contains(fitz.Rect(box))


CIRCUIT = (100, 100, 300, 200)


@pytest.mark.parametrize("caption_box", [(100, 210, 400, 240), (100, 70, 400, 96), (320, 120, 500, 160)])
def test_a_caption_below_above_or_beside_a_figure(caption_box):
    [figure] = figures_on(
        ("circles", CIRCUIT),
        ("text", caption_box, "Figure 2.3: A simple circuit"),
        ("text", (50, 300, 500, 400), PARAGRAPH * 3),
    )
    assert (figure.page, figure.caption) == (1, "Figure 2.3: A simple circuit")
    assert contains(figure, CIRCUIT)
    # The caption is shown as text, and the text of the page is not part of it.
    assert not fitz.Rect(figure.box).contains(fitz.Point(caption_box[:2]) + (10, 12))
    assert figure.box[3] < 300


@pytest.mark.parametrize("text", [
    "Figure 2 shows that the current is the same in every part.",
    "Figures are useful.", "The figure 2 is new.", "Figure 12.7). We subtract the value.",
])
def test_a_sentence_about_a_figure_is_not_a_caption(text):
    assert figures_on(("circles", CIRCUIT), ("text", (100, 210, 500, 250), text)) == []


def test_text_in_a_frame_is_not_a_figure():
    document = fitz.open()
    page = make_page(document, ("text", (110, 110, 480, 190), PARAGRAPH * 3))
    page.draw_rect(fitz.Rect(100, 100, 500, 200))
    page.insert_text((100, 220), "Figure 1: A rule")
    assert find_figures(document) == []


def test_a_figure_on_a_shaded_box_with_text():
    document = fitz.open()
    page = document.new_page()
    page.draw_rect(fitz.Rect(50, 50, 500, 400), fill=(0.9, 0.9, 0.9), color=None)
    page.insert_textbox(fitz.Rect(60, 60, 490, 130), PARAGRAPH * 3, fontsize=11)
    page.draw_circle((200, 250), 60)
    page.draw_circle((230, 250), 60)
    page.insert_text((100, 340), "Fig. 4. Two sets")
    [figure] = find_figures(document)
    assert figure.box[1] > 130 and contains(figure, (140, 190, 290, 310))


def test_a_figure_of_two_parts_and_the_table_next_to_it():
    figures = figures_on(
        ("circles", (60, 100, 200, 180)),
        ("circles", (250, 100, 400, 180)),
        ("text", (60, 200, 400, 220), "Figure 1: Before and after"),
        ("text", (60, 380, 400, 400), "Table 1: Times"),
        ("circles", (60, 410, 400, 500)),
    )
    assert [figure.caption for figure in figures] == ["Figure 1: Before and after"]
    assert contains(figures[0], (60, 100, 400, 180)) and figures[0].box[3] < 205


def test_a_picture_is_drawn_from_its_page(tmp_path):
    document = fitz.open()
    document.new_page()
    make_page(document, ("circles", CIRCUIT), ("text", (100, 210, 400, 250), "Figure 1: A cir-\ncuit"))
    document.save(tmp_path / "a.pdf")

    [figure] = load_figures(str(tmp_path / "a.pdf"))
    assert (figure.page, figure.caption) == (2, "Figure 1: A circuit")

    picture = fitz.Pixmap(draw_figure(document, figure.page, figure.box))
    assert abs(picture.width / picture.height - 2) < 0.1
    assert not picture.is_unicolor


def test_a_label_next_to_the_drawing_is_part_of_the_figure():
    document = fitz.open()
    page = make_page(document, ("circles", CIRCUIT), ("text", (100, 212, 400, 240), "Figure 1: A circuit"))
    page.insert_text((304, 150), "battery", fontsize=9)
    # Not the text that is next to the label.
    page.insert_textbox((336, 156, 500, 180), "Chapter 2", fontsize=14)
    assert len([block for block in page.get_text("blocks") if "battery" in block[4] or "Chapter" in block[4]]) == 2
    [figure] = find_figures(document)
    [battery] = page.search_for("battery")
    assert contains(figure, battery) and not contains(figure, page.search_for("Chapter 2")[0])


def test_files_without_figures(tmp_path):
    (tmp_path / "a.txt").write_text("Figure 1: Nothing")
    (tmp_path / "b.pdf").write_text("Not a PDF")
    assert load_figures(str(tmp_path / "a.txt")) == load_figures(str(tmp_path / "b.pdf")) == []


PUMP = "The pump pushes water through the pipe. "
LENS = "A lens bends light to one point. "


@pytest.fixture
def physics(chat):  # noqa: F811
    document = fitz.open()
    make_page(document, ("text", (50, 50, 500, 90), PUMP), ("circles", CIRCUIT), ("text", (100, 210, 400, 240), "Figure 1: The pump and the pipe"))
    make_page(document, ("text", (50, 50, 500, 90), LENS), ("circles", CIRCUIT), ("text", (100, 210, 400, 240), "Figure 2: Growth of a town"))
    for _ in range(3):
        make_page(document, ("text", (50, 50, 500, 90), "Nothing new is on this page."))
    make_page(document, ("text", (50, 50, 500, 90), "At the end the pump stops."), ("circles", CIRCUIT), ("text", (100, 210, 400, 240), "Figure 3: The pump and the pipe"))
    document.save("Physics.pdf")
    build_service.BuildService().build("Physics", ["Physics.pdf", "Cats.txt"])
    return chat


def find(question, answer, text, page):
    chunk = {"text": text, "source": "Physics.pdf", "page": page, "last_page": page}
    return [
        figure["caption"] for figure in
        FigureService(WordModel()).find("physics", question, answer, [{"text": text}], [chunk, {**chunk, "text": "Not used", "page": 6}])
    ]


def test_a_figure_has_to_be_near_the_answer_and_about_the_question(physics):
    question, answer = "How do the pump and the pipe work?", "The pump and the pipe move water."
    # Figure 3 has the same caption, but the answer is not from there.
    assert find(question, answer, PUMP, 1) == ["Figure 1: The pump and the pipe"]
    assert find("What bends light to a point?", "A lens bends light.", LENS, 2) == []
    assert find(question, answer, PUMP, 4) == ["Figure 3: The pump and the pipe"]


def test_figures_go_with_their_file(physics):
    library = LibraryService()
    [first, *_] = ChromaVectorStore("physics").figures_of("Physics.pdf")
    picture = library.draw_figure("physics", "Physics.pdf", first["page"], first["box"])
    assert base64.b64decode(picture.split(",")[1]).startswith(b"\x89PNG")

    with pytest.raises(ValueError, match="no longer part"):
        library.draw_figure("physics", "Physics.pdf", 1, [0, 0, 10, 10])

    library.remove_file("physics", "Physics.pdf")
    with pytest.raises(ValueError, match="no longer part"):
        library.draw_figure("physics", "Physics.pdf", first["page"], first["box"])


def test_the_figure_is_saved_with_the_answer(physics):
    physics.generator.answer = "The pump and the pipe move the water: the pump pushes water through the pipe."
    *_, end = physics.stream("physics", "How do the pump and the pipe work?")
    # The whole text is one part here, so both figures of the pump are near.
    figure, *_ = end["turn"]["figures"]
    assert (figure["file"], figure["page"]) == ("Physics.pdf", 1)

    client = TestClient(app)
    [saved] = client.get("/ais/physics/chat").json()
    asked = {key: saved["figures"][0][key] for key in ("id", "page", "box")}
    assert client.post("/ais/physics/figure", json=asked).json().startswith("data:image/png;base64,")
    assert client.post("/ais/physics/figure", json={**asked, "id": "/etc/passwd"}).status_code == 400


def test_an_answer_does_not_need_its_figures(physics, monkeypatch):
    monkeypatch.setattr(physics, "figure_service", SimpleNamespace(find=lambda *_: 1 / 0))
    *_, end = physics.stream("physics", "How do the pump and the pipe work?")
    assert end["turn"]["figures"] == []
