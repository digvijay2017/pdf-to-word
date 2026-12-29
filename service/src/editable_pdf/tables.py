"""Puts right what the table model leaves out, with the lines that are drawn on the page.

The model looks at words, so it drops a column or row without any, such as the boxes of a form. It also
gives a table that goes on over the page as two tables.
"""

from dataclasses import dataclass

import cv2
import numpy as np
import numpy.typing as npt

from .blocks import Block, Cell, Table

Grey = npt.NDArray[np.uint8]
#: left, top, right, bottom, in the pixels of the picture of the table.
Box = tuple[float, float, float, float]

#: A stroke this long is a line and not a letter; the page is drawn at 144 dots an inch.
STROKE = 28
#: The part of the table's height or width that a line between two columns or rows has to cover.
ENOUGH = 0.5
#: A scan is never quite straight, so a line may wander this many pixels.
WANDER = 7


@dataclass
class PlacedCell:
    cell: Cell
    box: Box | None


@dataclass
class Rules:
    """The lines of a table: where they are, and a picture of each kind."""

    upright: list[float]
    flat: list[float]
    upright_picture: Grey
    flat_picture: Grey


def _strokes(grey: Grey) -> tuple[Grey, Grey]:
    """The upright and the flat lines, each a little wider than it was drawn."""
    # Darker than its surroundings by this much: the edge of a coloured row is not a line.
    dark = cv2.adaptiveThreshold(grey, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 20)
    upright = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((STROKE, 1), np.uint8))
    flat = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((1, STROKE), np.uint8))
    wide_upright = cv2.dilate(upright, np.ones((3, WANDER), np.uint8))
    wide_flat = cv2.dilate(flat, np.ones((WANDER, 3), np.uint8))
    return np.asarray(wide_upright, np.uint8), np.asarray(wide_flat, np.uint8)


def find_rules(grey: Grey) -> Rules:
    upright, flat = _strokes(grey)
    return Rules(
        _middles((upright > 0).mean(axis=0) >= ENOUGH), _middles((flat > 0).mean(axis=1) >= ENOUGH), upright, flat
    )


def _middles(there: npt.NDArray[np.bool_]) -> list[float]:
    edges = np.flatnonzero(np.diff(np.concatenate(([0], there.astype(np.int8), [0]))))
    return [float(start + end - 1) / 2 for start, end in zip(edges[::2], edges[1::2], strict=True)]


def with_lines(rows: int, columns: int, placed: list[PlacedCell], grey: Grey) -> tuple[int, int, list[Cell]]:
    """The table with the empty columns and rows, and the merged cells, that its lines show."""
    rules = find_rules(grey)
    new_columns = _bands(columns, [(p.cell.column, p.cell.columns, p.box, 0) for p in placed], rules.upright)
    new_rows = _bands(rows, [(p.cell.row, p.cell.rows, p.box, 1) for p in placed], rules.flat)
    cells = [p.cell for p in placed]
    for cell in cells:
        if new_columns:
            last = new_columns[cell.column + cell.columns - 1]
            cell.column = new_columns[cell.column]
            cell.columns = last - cell.column + 1
        if new_rows:
            last = new_rows[cell.row + cell.rows - 1]
            cell.row = new_rows[cell.row]
            cell.rows = last - cell.row + 1
    if new_columns:
        columns = len(rules.upright) - 1
    if new_rows:
        rows = len(rules.flat) - 1
    if new_rows and new_columns:
        _join_open_cells(rows, columns, cells, rules)
    return rows, columns, cells


def _bands(count: int, spans: list[tuple[int, int, Box | None, int]], lines: list[float]) -> dict[int, int] | None:
    """For every column (or row) the space between two lines that it is in; None when the lines do not explain them."""
    if len(lines) - 1 < count:
        return None
    found: dict[int, int] = {}
    for index in range(count):
        middles = [
            (box[axis] + box[axis + 2]) / 2 for at, size, box, axis in spans if box and at == index and size == 1
        ]
        if not middles:
            return None
        band = int(np.searchsorted(lines, float(np.median(middles)))) - 1
        if not 0 <= band < len(lines) - 1 or band in found.values():
            return None
        found[index] = band
    return found if list(found.values()) == sorted(found.values()) else None


def _join_open_cells(rows: int, columns: int, cells: list[Cell], rules: Rules) -> None:
    """A cell with an empty place under or above it and no line between them is one cell."""
    filled = {(c.row + r, c.column + k) for c in cells if c.text for r in range(c.rows) for k in range(c.columns)}
    for cell in [c for c in cells if c.text]:
        while cell.row + cell.rows < rows and _open(cell, cell.row + cell.rows, cell.row + cell.rows, filled, rules):
            filled |= {(cell.row + cell.rows, cell.column + k) for k in range(cell.columns)}
            cell.rows += 1
        while cell.row > 0 and _open(cell, cell.row - 1, cell.row, filled, rules):
            filled |= {(cell.row - 1, cell.column + k) for k in range(cell.columns)}
            cell.row -= 1
            cell.rows += 1
    cells[:] = [c for c in cells if c.text or (c.row, c.column) not in filled]


def _open(cell: Cell, row: int, line: int, filled: set[tuple[int, int]], rules: Rules) -> bool:
    if any((row, cell.column + k) in filled for k in range(cell.columns)):
        return False
    left, right = (int(rules.upright[k]) for k in (cell.column, cell.column + cell.columns))
    y = int(rules.flat[line])
    strip = rules.flat_picture[max(0, y - WANDER) : y + WANDER, left + WANDER : right - WANDER]
    return bool(strip.size) and float((strip > 0).any(axis=0).mean()) < 0.2


def find_grids(grey: Grey) -> list[Box]:
    """Where lines form boxes on a page: at least two rows and two columns."""
    upright, flat = _strokes(grey)
    count, _, stats, _ = cv2.connectedComponentsWithStats(cv2.bitwise_or(upright, flat))
    made: list[Box] = []
    for left, top, width, height, _ in stats[1:count]:
        if width < 4 * STROKE or height < 2 * STROKE:
            continue
        rules = find_rules(grey[top : top + height, left : left + width])
        if len(rules.upright) >= 3 and len(rules.flat) >= 3:
            made.append((float(left), float(top), float(left + width), float(top + height)))
    return sorted(made, key=lambda box: (box[1], box[0]))


def table_from_grid(grey: Grey, texts: list[tuple[str, Box]]) -> tuple[int, int, list[Cell]] | None:
    """The table that a drawn grid and the words in it make; None when the words do not keep to the boxes."""
    rules = find_rules(grey)
    rows, columns = len(rules.flat) - 1, len(rules.upright) - 1
    if rows < 2 or columns < 2 or len(texts) < 2:
        return None
    found: dict[tuple[int, int], Cell] = {}
    for text, (left, top, right, bottom) in texts:
        row = int(np.searchsorted(rules.flat, (top + bottom) / 2)) - 1
        first = int(np.searchsorted(rules.upright, left + WANDER)) - 1
        last = int(np.searchsorted(rules.upright, right - WANDER)) - 1
        if not (0 <= row < rows and 0 <= first <= last < columns) or _crossed(rules, row, first, last):
            return None
        if bottom - top > rules.flat[row + 1] - rules.flat[row] + 2 * WANDER:
            return None  # words from more than one row
        if cell := found.get((row, first)):
            cell.text += f"\n{text}"
            cell.columns = max(cell.columns, last - first + 1)
        else:
            found[row, first] = Cell(row, first, text, columns=last - first + 1)
    cells = list(found.values())
    _join_open_cells(rows, columns, cells, rules)
    return rows, columns, cells


def _crossed(rules: Rules, row: int, first: int, last: int) -> bool:
    """Whether a line is drawn between these columns in this row."""
    top, bottom = int(rules.flat[row]) + WANDER, int(rules.flat[row + 1]) - WANDER
    for x in (int(rules.upright[column]) for column in range(first + 1, last + 1)):
        strip = rules.upright_picture[top:bottom, max(0, x - WANDER) : x + WANDER]
        if strip.size and (strip > 0).any(axis=1).mean() > 0.5:
            return True
    return False


def join_over_pages(blocks: list[Block]) -> list[Block]:
    """A table at the end of one page and one at the start of the next with the same columns are one table."""
    made: list[Block] = []
    last_page = 0  # of the part that was added last
    for block in blocks:
        before = made[-1] if made else None
        if (
            isinstance(block, Table)
            and isinstance(before, Table)
            and block.page == last_page + 1
            and _fit(before, block)
        ):
            _append(before, block)
        else:
            made.append(block)
        last_page = block.page
    return made


def _fit(first: Table, second: Table) -> bool:
    same_place = all(abs(a - b) < 0.02 for a, b in zip(first.edges, second.edges, strict=True))
    return first.columns == second.columns and same_place


def _append(first: Table, second: Table) -> None:
    top, again = first.grid(), second.grid()
    # The head of the table is often printed again on the next page.
    heads = 1 + max((c.row + c.rows - 1 for c in first.cells if c.header), default=0)
    skip = next((n for n in range(min(heads, second.rows), 0, -1) if top[:n] == again[:n]), 0)
    for cell in second.cells:
        if cell.row >= skip:
            cell.row += first.rows - skip
            cell.header = False
            first.cells.append(cell)
    first.rows += second.rows - skip
