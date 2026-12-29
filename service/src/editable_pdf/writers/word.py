import io
import re
from typing import Any

import docx
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Emu, Mm, Pt
from docx.text.paragraph import Paragraph as Paragraph_

from ..blocks import Block, Document, Heading, Paragraph, Picture, Point, Table

PAPER = {"a4": (Mm(210), Mm(297)), "letter": (Mm(215.9), Mm(279.4))}
MARGIN = Mm(22)
#: Larger than in the usual template, where a title is hardly larger than the text.
HEADINGS = {1: 20, 2: 15, 3: 12.5}
#: The sizes of the text in a table, in points: the largest that fits is used.
SIZES = (11, 10, 9, 8, 7)
#: A table with this many columns is mostly numbers.
MANY = 8
#: A letter in bold is about this wide, as part of its size.
LETTER = 0.56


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
    turned = _turned(document.blocks, room)
    lying = False
    numbering = None
    for block, lies in zip(document.blocks, turned, strict=True):
        if lies != lying:
            lying = lies
            _turn(word, first=block is document.blocks[0])
            room = Emu(PAPER[paper][lying] - 2 * MARGIN)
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
                width = Emu(min(room, int(PAPER[paper][0] * block.width)))
                word.add_picture(io.BytesIO(block.png), width=width)
    made = io.BytesIO()
    word.save(made)
    return made.getvalue()


def _turned(blocks: list[Block], room: Emu) -> list[bool]:
    """Which blocks go on a page that lies on its side: tables that are too wide, with what belongs to them."""
    wide = [isinstance(block, Table) and _size(block, room) is None for block in blocks]
    made = list(wide)
    for index in [n for n, is_wide in enumerate(wide) if is_wide]:
        # The heading and the line of text above it.
        for before in range(index - 1, max(-1, index - 4), -1):
            block = blocks[before]
            if not isinstance(block, Heading | Paragraph) or len(block.text.split()) > 20:
                break
            made[before] = True
        # A few lines up to the next wide table are not worth turning the page twice.
        after = next((n for n in range(index + 1, len(blocks)) if wide[n]), None)
        if after and after - index <= 8 and not any(isinstance(b, Table | Picture) for b in blocks[index + 1 : after]):
            made[index:after] = [True] * (after - index)
    return made


def _turn(word: Any, first: bool) -> None:
    section = word.sections[-1] if first else word.add_section(WD_SECTION.NEW_PAGE)
    if not first:
        # The page ends in an empty line. After a table that fills the page it must not need a page of its own.
        end = word.element.body.findall(qn("w:p"))[-1]
        before = end.getprevious()
        if before is not None and before.tag == qn("w:p") and not len(before.findall(qn("w:r"))):
            word.element.body.remove(before)
        _small_mark(end, 1)
        Paragraph_(end, word).paragraph_format.space_after = Pt(0)
    section.page_width, section.page_height = section.page_height, section.page_width
    lies = section.page_width > section.page_height
    section.orientation = WD_ORIENT.LANDSCAPE if lies else WD_ORIENT.PORTRAIT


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
    size = _size(table, room) or SIZES[-1]
    widths = _widths(table, room, size)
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
        text = line.add_run(cell.text)
        text.bold = cell.header or None
        if size != SIZES[0]:
            text.font.size = Pt(size)
            line.paragraph_format.line_spacing = 1
    if size != SIZES[0]:
        # Word also gives an empty cell the height of its text.
        for mark in made._tbl.iter(qn("w:p")):
            _small_mark(mark, size)
        _less_space(made, _beside(size))
    # Printed again on every page.
    heads = {cell.row for cell in table.cells if cell.header}
    for index in range(len(heads)):
        if index not in heads or len(heads) == table.rows:
            break
        made.rows[index]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for row in made.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    after = word.add_paragraph()
    after.paragraph_format.space_after = Pt(2)
    if size != SIZES[0]:
        _small_mark(after._p, 4)


def _small_mark(paragraph: Any, size: float) -> None:
    properties = paragraph.get_or_add_pPr()
    mark = OxmlElement("w:rPr")
    height = OxmlElement("w:sz")
    height.set(qn("w:val"), str(int(size * 2)))
    mark.append(height)
    # Word wants this order.
    section = properties.find(qn("w:sectPr"))
    if section is None:
        properties.append(mark)
    else:
        section.addprevious(mark)


def _less_space(table: Any, beside: Emu) -> None:
    """Less space at the left and right of every cell than Word gives by itself."""
    margins = OxmlElement("w:tblCellMar")
    for side in ("left", "right"):
        edge = OxmlElement(f"w:{side}")
        edge.set(qn("w:w"), str(int(beside.twips)))
        edge.set(qn("w:type"), "dxa")
        margins.append(edge)
    look = table._tbl.tblPr.find(qn("w:tblLook"))
    if look is None:
        table._tbl.tblPr.append(margins)
    else:
        look.addprevious(margins)


def _beside(size: float) -> Emu:
    return Emu(Pt(5.4 if size == SIZES[0] else size / 4))


def _size(table: Table, room: Emu) -> float | None:
    """The largest text at which no word or number breaks; None when even the smallest is too wide."""
    fits = [size for size in SIZES if sum(_needs(table, size)) <= room]
    if table.columns >= MANY:
        # Between many numbers, texts with one word on a line would make the rows very high.
        return next((size for size in fits if sum(_needs(table, size, texts=20)) <= room), fits[-1] if fits else None)
    return fits[0] if fits else None


def _needs(table: Table, size: float, texts: int = 0) -> list[int]:
    """What every column needs for its longest word, and for so many letters of its texts.

    A number with spaces is one word.
    """
    letters = [1] * table.columns
    for cell in table.cells:
        if cell.columns == 1 and cell.text:
            whole = not re.search(r"[^\W\d_]", cell.text)
            words = [cell.text] if whole and len(cell.text) <= 12 else re.split(r"\s+|(?<=-)", cell.text)
            least = 0 if cell.header else min(texts, len(cell.text))
            letters[cell.column] = max(letters[cell.column], least, min(24, max(len(word) for word in words)))
    return [int(Pt(size * LETTER * count) + 2 * _beside(size)) for count in letters]


def _widths(table: Table, room: Emu, size: float) -> list[Emu]:
    """Wide columns for long texts, but no column so narrow that words break."""
    needs = _needs(table, size)
    if sum(needs) >= room:
        return [Emu(int(room * need / sum(needs))) for need in needs]
    longest = [6.0] * table.columns
    for cell in table.cells:
        if cell.columns == 1:
            longest[cell.column] = max(longest[cell.column], min(40, len(cell.text)))
    empty = [not any(c.text for c in table.cells if c.column == n) for n in range(table.columns)]
    # An empty column is there to be filled in.
    longest = [max(24.0, each) if none else each for each, none in zip(longest, empty, strict=True)]
    if size != SIZES[0]:
        # In a full table the columns of numbers get what they need, and the texts get the rest.
        wants = [max(0, Pt(size * LETTER * each) - need) for each, need in zip(longest, needs, strict=True)]
        rest = room - sum(needs)
        if sum(wants) >= rest:
            return [Emu(int(need + rest * want / sum(wants))) for need, want in zip(needs, wants, strict=True)]
    fair = [room * each / sum(longest) for each in longest]
    # What the narrow columns need more than their part comes from the others.
    short = sum(max(0, need - each) for need, each in zip(needs, fair, strict=True))
    over = sum(max(0, each - need) for need, each in zip(needs, fair, strict=True))
    return [
        Emu(int(need if each <= need else each - (each - need) * short / over))
        for need, each in zip(needs, fair, strict=True)
    ]
