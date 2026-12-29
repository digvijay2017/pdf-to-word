import io
import zipfile
from typing import Any

import docx
import pytest
from docx.shared import Pt
from openpyxl import load_workbook
from PIL import Image

from editable_pdf.blocks import Block, Cell, Document, Heading, Paragraph, Picture, Point, Table
from editable_pdf.errors import Refused
from editable_pdf.writers import Choice, Format, write
from editable_pdf.writers.sheets import number_or_text
from editable_pdf.writers.text import write_html


def png() -> bytes:
    made = io.BytesIO()
    Image.new("RGB", (40, 20), "green").save(made, "PNG")
    return made.getvalue()


def document() -> Document:
    costs = Table(3, 3, [
        Cell(0, 0, "Area", rows=2, header=True), Cell(0, 1, "Spring", columns=2, header=True),
        Cell(1, 1, "Plan", header=True), Cell(1, 2, "Spent", header=True),
        Cell(2, 0, "Tools"), Cell(2, 1, "1,120"), Cell(2, 2, "=1+1"),
    ], 2)  # fmt: skip
    return Document(2, [
        Heading("The year", 1, 1), Paragraph("5 < 6 & *so* on", 1), Point("one", True, 1), Point("two", True, 1),
        Heading("More", 2, 1), Point("again", True, 1), Point("dot", False, 1), Picture(png(), 0.5, 1), costs,
    ])  # fmt: skip


def body(format: Format, choice: Choice = Choice()) -> bytes:  # noqa: B008 - it cannot change
    return write(document(), format, choice).body


def test_word_has_real_headings_lists_tables_and_pictures() -> None:
    word = docx.Document(io.BytesIO(body("docx")))
    styles = [(p.style.name, p.text) for p in word.paragraphs if p.style and p.text]
    assert styles[:3] == [("Heading 1", "The year"), ("Normal", "5 < 6 & *so* on"), ("List Number", "one")]
    assert ("Heading 2", "More") in styles
    assert ("List Bullet", "dot") in styles
    (table,) = word.tables
    assert [[c.text for c in row.cells] for row in table.rows] == [
        ["Area", "Spring", "Spring"], ["Area", "Plan", "Spent"], ["Tools", "1,120", "=1+1"]
    ]  # fmt: skip
    assert len(word.inline_shapes) == 1
    assert word.core_properties.author == ""


def test_word_counts_every_list_from_one() -> None:
    word = docx.Document(io.BytesIO(body("docx")))
    numbers = [p._p.pPr.numPr.numId.val for p in word.paragraphs if p.style and p.style.name == "List Number"]
    assert numbers[0] == numbers[1] != numbers[2]


def numbers(columns: int, text: str = "138.4") -> Table:
    cells = [Cell(row, column, text) for row in range(4) for column in range(columns)]
    return Table(4, columns, cells, 1)


def word_of(*blocks: Block) -> Any:
    return docx.Document(io.BytesIO(write(Document(1, list(blocks)), "docx", Choice()).body))


def test_word_makes_the_text_of_a_wide_table_smaller() -> None:
    word = word_of(numbers(3), numbers(14))
    sizes = [table.cell(0, 0).paragraphs[0].runs[0].font.size for table in word.tables]
    assert sizes[0] is None and sizes[1] and sizes[1].pt < 11
    assert len(word.sections) == 1


def test_word_turns_the_page_for_a_very_wide_table() -> None:
    word = word_of(
        Paragraph("before " * 30, 1), Heading("Prices", 2, 1), numbers(16, "household"), Paragraph("after " * 30, 1)
    )
    assert [s.page_width > s.page_height for s in word.sections] == [False, True, False]
    second = word.tables[0]._tbl.getprevious()
    assert "Prices" in "".join(second.itertext())
    alone = word_of(numbers(16, "household"))
    assert [s.page_width > s.page_height for s in alone.sections] == [True]


def test_word_turns_the_page_back_without_an_empty_line_between() -> None:
    word = word_of(numbers(16, "household"), Paragraph("after " * 30, 1))
    end = word.tables[0]._tbl.getnext()
    properties = [each.tag.split("}")[1] for each in end.pPr]
    assert properties[-2:] == ["rPr", "sectPr"]


def test_word_gives_every_column_room_for_its_longest_word() -> None:
    cells = [Cell(0, 0, "a long text that takes all the room there is"), *(Cell(0, n, "109.6059") for n in range(1, 9))]
    (table,) = word_of(Table(1, 9, cells, 1)).tables
    size = table.cell(0, 1).paragraphs[0].runs[0].font.size or Pt(11)
    assert all(table.cell(0, n).width > size * 8 * 0.5 for n in range(1, 9))


def test_word_choices() -> None:
    word = docx.Document(io.BytesIO(body("docx", Choice(pictures=False, paper="letter"))))
    assert len(word.inline_shapes) == 0
    width, height = word.sections[0].page_width, word.sections[0].page_height
    assert width and height and (round(width.mm, 1), round(height.mm, 1)) == (215.9, 279.4)


def test_excel_has_numbers_and_no_formulas() -> None:
    book = load_workbook(io.BytesIO(body("xlsx")))
    assert book.sheetnames == ["Table 1 (page 2)"]
    sheet = book.active
    assert sheet["B3"].value == 1120 and sheet["B3"].number_format == "#,##0"
    assert sheet["C3"].value == "=1+1" and sheet["C3"].data_type == "s"
    assert {str(r) for r in sheet.merged_cells.ranges} == {"A1:A2", "B1:C1"}
    assert sheet.freeze_panes == "A3"


@pytest.mark.parametrize(
    ("text", "value"),
    [("42", 42), ("0", 0), ("-3.50", -3.5), ("1,120", 1120), ("12,345.60", 12345.6), ("007", "007"), ("1.234", "1.234"),
     ("0049 30 1", "0049 30 1"), ("12,5", "12,5"), ("", ""), ("5%", "5%")],
)  # fmt: skip
def test_only_clear_numbers_become_numbers(text: str, value: int | float | str) -> None:
    assert number_or_text(text) == value


def test_markdown_with_pictures_is_a_zip_file() -> None:
    made = write(document(), "md", Choice())
    assert made.ending == "zip"
    zipped = zipfile.ZipFile(io.BytesIO(made.body))
    assert zipped.namelist() == ["document.md", "pictures/picture-1.png"]
    text = zipped.read("document.md").decode()
    assert text.startswith("# The year\n\n5 \\< 6 & \\*so\\* on\n\n1. one\n2. two\n\n## More\n\n1. again\n")
    assert "| Area | Spring |  |\n| --- | --- | --- |\n|  | Plan | Spent |\n" in text


def test_markdown_without_pictures_is_one_file() -> None:
    made = write(document(), "md", Choice(pictures=False))
    assert made.ending == "md" and b"picture" not in made.body


def test_html_cannot_carry_a_script() -> None:
    html = write_html(Document(1, [Paragraph("<script>alert(1)</script>", 1), Heading("</title><script>", 1, 1)]))
    assert "<script>" not in html


def test_html_of_one_page() -> None:
    html = write_html(document(), page=2)
    assert "Tools" in html and "The year</h1>" not in html
    assert '<th rowspan="2">Area</th><th colspan="2">Spring</th>' in html


def test_pictures() -> None:
    zipped = zipfile.ZipFile(io.BytesIO(body("pictures")))
    assert zipped.namelist() == ["picture-1-page-1.png"] and zipped.read("picture-1-page-1.png") == png()


@pytest.mark.parametrize(("format", "missing"), [("xlsx", "tables"), ("pictures", "pictures")])
def test_nothing_to_write(format: Format, missing: str) -> None:
    with pytest.raises(Refused, match=f"No {missing}"):
        write(Document(1, [Paragraph("only words", 1)]), format, Choice())
