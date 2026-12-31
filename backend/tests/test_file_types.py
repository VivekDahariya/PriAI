from datetime import datetime

import chromadb
import fitz
import numpy
import pytest
from openpyxl import Workbook

from app.ingestion.loader import load_file
from app.processing.pipeline import LONGEST_ROW, process_file
from app.services import build_service
from app.storage import chroma
from app.storage.chroma import ChromaVectorStore


def make_excel(path, sheets):
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, rows in sheets.items():
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    workbook.save(path)
    return str(path)


def texts(path):
    return "\n".join(chunk.text for chunk in process_file(path))


@pytest.mark.parametrize("data, expected", [
    ("Force = mass \u00d7 acceleration".encode("utf-8"), "Force = mass \u00d7 acceleration"),
    ("\ufeffForce".encode("utf-8"), "Force"),
    ("\u092c\u0932 \u0914\u0930 \u0917\u0924\u093f".encode("utf-16"), "\u092c\u0932 \u0914\u0930 \u0917\u0924\u093f"),
    ("caf\u00e9 \u2013 \u201cquoted\u201d".encode("cp1252"), "caf\u00e9 \u2013 \u201cquoted\u201d"),
    (b"one\r\ntwo\rthree", "one\ntwo\nthree"),
])
def test_text_files_from_different_editors(tmp_path, data, expected):
    path = tmp_path / "notes.TXT"
    path.write_bytes(data)
    assert load_file(str(path)) == expected


def test_every_excel_value_keeps_its_column_name(tmp_path):
    path = make_excel(tmp_path / "marks.xlsx", {"Marks": [
        ["Class 12 results"], [],
        ["Name", "Physics", "Chemistry", "Joined", "Passed", 2026],
        ["Asha", 91, 84.5, datetime(2025, 6, 1), True, "A"],
        ["Ravi", 78, None, datetime(2025, 6, 2, 9, 30), False, "B"],
    ]})
    result = texts(path)
    assert "Class 12 results" in result
    assert "Columns: Name, Physics, Chemistry, Joined, Passed, 2026" in result
    assert "Name: Asha; Physics: 91; Chemistry: 84.5; Joined: 2025-06-01; Passed: Yes; 2026: A" in result
    assert "Name: Ravi; Physics: 78; Joined: 2025-06-02 09:30; Passed: No; 2026: B" in result


def test_percentages_read_as_shown_in_excel(tmp_path):
    workbook = Workbook()
    workbook.active.append(["Name", "Attendance"])
    workbook.active.append(["Asha", 0.855])
    workbook.active["B2"].number_format = "0.0%"
    workbook.save(tmp_path / "a.xlsx")
    assert "Attendance: 85.5%" in texts(str(tmp_path / "a.xlsx"))


def test_tables_without_column_names_are_not_mislabelled(tmp_path):
    path = make_excel(tmp_path / "raw.xlsx", {"Raw": [["Delhi", 28.6], ["Mumbai", 19]]})
    assert "Delhi; 28.6." in texts(path) and "Mumbai; 19." in texts(path)


def test_chunks_know_their_sheet_and_rows_and_never_mix_sheets(tmp_path):
    rows = [["Item", "Quantity"], *([f"Item number {i}", i] for i in range(1, 60))]
    path = make_excel(tmp_path / "stock.xlsx", {"North": rows, "Empty": [], "South": rows})
    chunks = process_file(path)
    assert {chunk.group["sheet"] for chunk in chunks} == {"North", "South"}
    for chunk in chunks:
        assert chunk.text.startswith(f"Sheet: {chunk.group['sheet']}\n")
        first, last = chunk.place["row"], chunk.place.get("last_row", chunk.place["row"])
        for number in range(max(first, 2), last + 1):
            assert f"Item: Item number {number - 1}; Quantity: {number - 1}." in chunk.text
    assert sum(chunk.text.count("Quantity: ") for chunk in chunks) == 118


def test_a_very_long_row_loses_nothing_and_keeps_its_name(tmp_path):
    header = ["Topic", *(f"Part {i}" for i in range(12))]
    row = ["Gravity", *(f"start{i} " + "word " * 40 + f"end{i}" for i in range(11)), "x" * 2000]
    chunks = process_file(make_excel(tmp_path / "a.xlsx", {"S": [header, row]}))
    parts = [chunk for chunk in chunks if "Columns:" not in chunk.text]
    assert len(parts) > 3
    assert all("Topic: Gravity" in part.text and part.place["row"] == 2 for part in parts)
    assert all(len(part.text) < LONGEST_ROW * 1.5 for part in parts)
    joined = "".join(part.text for part in parts)
    assert all(f"start{i}" in joined and f"end{i}" in joined for i in range(11))
    assert joined.count("x") >= 2000


def test_unusable_files_give_clear_messages(tmp_path):
    for name in ("slides.pptx", "old.xls", "noextension"):
        with pytest.raises(ValueError, match="not supported yet. Please use PDF, TXT or XLSX"):
            load_file(str(tmp_path / name))
    for name in ("broken.pdf", "broken.xlsx", "binary.txt"):
        (tmp_path / name).write_bytes(b"\x00\x01not real\x00")
        with pytest.raises(ValueError, match="could not be read"):
            load_file(str(tmp_path / name))


class FakeModel:
    def __init__(self):
        pass

    def encode(self, texts):
        return numpy.array([[len(text), 1.0] for text in texts], dtype="float32")


@pytest.fixture
def builder(tmp_path, monkeypatch):
    client = chromadb.PersistentClient(path=str(tmp_path / "database"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(chroma.chromadb, "PersistentClient", lambda path: client)
    monkeypatch.setattr(build_service, "load_embedding_model", FakeModel)
    return build_service.BuildService()


def test_one_ai_from_all_three_types(builder, tmp_path):
    with fitz.open() as pdf:
        pdf.new_page().insert_text((50, 50), "Magnets attract iron.")
        pdf.save(tmp_path / "physics.pdf")
    (tmp_path / "notes.txt").write_text("Plants make food from sunlight.")
    make_excel(tmp_path / "marks.xlsx", {"Marks": [["Name", "Physics"], ["Asha", 91]]})
    builder.build("Mixed", [str(tmp_path / name) for name in ("physics.pdf", "notes.txt", "marks.xlsx")])

    store = ChromaVectorStore("mixed")
    rows = store.collection.get(include=["metadatas"])["metadatas"]
    assert all(set(row) == {"knowledge_unit_id", "hkr_node"} for row in rows)
    found = {chunk["name"]: chunk for chunk in store.get_by_knowledge_units([row["knowledge_unit_id"] for row in rows])}

    place = lambda name: [found[name][key] for key in ("page", "last_page", "sheet", "row", "last_row")]
    assert place("physics.pdf") == [1, 1, None, None, None]
    assert place("notes.txt") == [None] * 5
    assert place("marks.xlsx") == [None, None, "Marks", 1, 2]


def test_a_bad_file_is_named_and_nothing_is_saved(builder, tmp_path):
    (tmp_path / "good.txt").write_text("Plants make food from sunlight.")
    (tmp_path / "empty.txt").write_text("  \n ")
    for bad, message in (("empty.txt", "No readable text found in empty.txt"), ("a.docx", "a.docx: .docx files are not supported yet")):
        with pytest.raises(ValueError, match=message):
            builder.build("Broken", [str(tmp_path / "good.txt"), str(tmp_path / bad)])
    assert ChromaVectorStore("broken").count() == 0
