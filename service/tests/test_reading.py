"""With the real models. Everything here is read once."""

from pathlib import Path

import pytest

from editable_pdf.blocks import Document, Heading, Paragraph, Point
from editable_pdf.errors import Refused
from editable_pdf.reading import clean
from editable_pdf.worker import Read, Reader
from scripts.make_samples import COSTS, FIELDS, PLOTS

pytestmark = pytest.mark.models
seen: list[tuple[int, int]] = []


@pytest.fixture(scope="module")
def read() -> dict[str, Read]:
    reader = Reader()
    folder = Path(__file__).resolve().parents[2] / "web/public/samples"
    names = ["report.pdf", "graphs.pdf", "form.pdf", "scan.pdf", "scan.jpg"]
    try:
        made = {
            name: reader.read((folder / name).read_bytes(), "", 20, lambda *step: seen.append(step)) for name in names
        }
        with pytest.raises(Refused, match="Choose a PDF"):
            reader.read(b"no document", "", 20, lambda *_: None)
        return made
    finally:
        reader.stop()


def texts(document: Document, kind: type[Heading] | type[Paragraph] | type[Point]) -> list[str]:
    return [block.text for block in document.blocks if isinstance(block, kind)]


def test_headings_and_their_levels(read: dict[str, Read]) -> None:
    levels = {b.text: b.level for b in read["report.pdf"].document.blocks if isinstance(b, Heading)}
    assert levels["Harbour Lane Garden: the year in numbers"] == 1
    assert levels["What we did"] == levels["What it cost"] == levels["Next year"] == 2
    assert levels["New this year"] == 3


def test_a_list_and_no_footers(read: dict[str, Read]) -> None:
    document = read["report.pdf"].document
    assert texts(document, Point) == ["A second water tank", "Twelve new raised beds", "A shed that does not leak"]
    assert not any("page 1" in text for text in texts(document, Paragraph))


def test_merged_cells(read: dict[str, Read]) -> None:
    full = [list(row) for row in COSTS]
    full[0] = ["Area", "Spring", "Spring", "Autumn", "Autumn"]
    full[1][0] = "Area"
    assert read["report.pdf"].document.tables()[0].grid() == full


def test_a_table_over_three_pages(read: dict[str, Read]) -> None:
    tables = read["report.pdf"].document.tables()
    assert len(tables) == 2 and tables[1].grid() == PLOTS


def test_graphs_are_pictures(read: dict[str, Read]) -> None:
    document = read["graphs.pdf"].document
    assert len(document.pictures()) == 2 and not document.tables()


def test_a_form_keeps_its_empty_boxes(read: dict[str, Read]) -> None:
    document = read["form.pdf"].document
    (table,) = document.tables()
    assert table.grid() == [[field, ""] for field in FIELDS]
    assert texts(document, Paragraph)[0].startswith("Fill in every field")


@pytest.mark.parametrize("name", ["scan.pdf", "scan.jpg"])
def test_a_scan(read: dict[str, Read], name: str) -> None:
    document = read[name].document
    assert texts(document, Heading) == ["Opening hours from April"]
    (table,) = document.tables()
    assert table.grid()[1:3] == [["Monday", "Closed", "17 to 20"], ["Wednesday", "9 to 12", "17 to 20"]]


def test_progress_and_previews(read: dict[str, Read]) -> None:
    assert seen[:4] == [(0, 3), (1, 3), (2, 3), (3, 3)]
    assert len(read["report.pdf"].previews) == 3


def test_signs_that_word_refuses() -> None:
    assert clean("a\x00b\x0c\tc\n") == "ab\tc"
