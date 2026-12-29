import io
from typing import Any

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.shared import Emu, Mm, Pt

from ..blocks import Document, Heading, Paragraph, Picture, Point, Table

PAPER = {"a4": (Mm(210), Mm(297)), "letter": (Mm(215.9), Mm(279.4))}
MARGIN = Mm(22)
#: Larger than in the usual template, where a title is hardly larger than the text.
HEADINGS = {1: 20, 2: 15, 3: 12.5}


def write_word(document: Document, pictures: bool = True, paper: str = "a4") -> bytes:
    word = docx.Document()
    word.core_properties.author = ""
    word.core_properties.comments = ""
    word.styles["Normal"].font.name = "Calibri"
    word.styles["Normal"].font.size = Pt(11)
    for level, size in HEADINGS.items():
        word.styles[f"Heading {level}"].font.size = Pt(size)
    section = word.sections[0]
    section.page_width, section.page_height = PAPER[paper]
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = MARGIN
    room = Emu(section.page_width - 2 * MARGIN)
    numbering = None
    for block in document.blocks:
        if not (isinstance(block, Point) and block.numbered):
            numbering = None
        match block:
            case Heading():
                word.add_heading(block.text, min(9, block.level))
            case Paragraph():
                word.add_paragraph(block.text)
            case Point(numbered=False):
                word.add_paragraph(block.text, style="List Bullet")
            case Point():
                line = word.add_paragraph(block.text, style="List Number")
                numbering = _count_from_one(word) if numbering is None else numbering
                line._p.get_or_add_pPr().get_or_add_numPr().get_or_add_numId().val = numbering
            case Table():
                _add_table(word, block, room)
            case Picture() if pictures:
                width = Emu(min(room, int(section.page_width * block.width)))
                word.add_picture(io.BytesIO(block.png), width=width)
    made = io.BytesIO()
    word.save(made)
    return made.getvalue()


def _count_from_one(word: Any) -> int:
    """Without this, the second list goes on counting where the first one stopped."""
    numbers = word.part.numbering_part.element
    style = word.styles["List Number"].element.pPr.numPr.numId.val
    same = next(n.abstractNumId.val for n in numbers.num_lst if n.numId == style)
    number = numbers.add_num(same)
    number.add_lvlOverride(ilvl=0).add_startOverride(1)
    return int(number.numId)


def _add_table(word: Any, table: Table, room: Emu) -> None:
    made = word.add_table(table.rows, table.columns)
    made.style = "Table Grid"
    made.alignment = WD_TABLE_ALIGNMENT.CENTER
    made.autofit = False
    widths = _widths(table, room)
    for column, width in zip(made.columns, widths, strict=True):
        column.width = width
    # Looking a cell up is slow in python-docx, so every row is read once.
    grid = [list(row.cells) for row in made.rows]
    for row in grid:
        for place, width in zip(row, widths, strict=True):
            place.width = width
    for cell in table.cells:
        place = grid[cell.row][cell.column]
        if cell.rows > 1 or cell.columns > 1:
            place = place.merge(grid[cell.row + cell.rows - 1][cell.column + cell.columns - 1])
        line = place.paragraphs[0]
        line.paragraph_format.space_after = Pt(0)
        line.add_run(cell.text).bold = cell.header or None
    # Printed again on every page.
    heads = {cell.row for cell in table.cells if cell.header}
    for index in range(len(heads)):
        if index not in heads or len(heads) == table.rows:
            break
        made.rows[index]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for row in made.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    word.add_paragraph().paragraph_format.space_after = Pt(2)


def _widths(table: Table, room: Emu) -> list[Emu]:
    """Wide columns for long texts, but no column so narrow that words break."""
    longest = [6.0] * table.columns
    for cell in table.cells:
        if cell.columns == 1:
            longest[cell.column] = max(longest[cell.column], min(40, len(cell.text)))
    if any(not any(c.text for c in table.cells if c.column == n) for n in range(table.columns)):
        # An empty column is there to be filled in.
        longest = [max(24.0, size) if not any(c.text for c in table.cells if c.column == n) else size
                   for n, size in enumerate(longest)]  # fmt: skip
    return [Emu(int(room * size / sum(longest))) for size in longest]
