"""What a document is made of. The reader fills it, and every file format is written from it."""

from dataclasses import dataclass, field


@dataclass
class Heading:
    text: str
    level: int  # 1 is the largest
    page: int


@dataclass
class Paragraph:
    text: str
    page: int


@dataclass
class Point:
    """One line of a list."""

    text: str
    numbered: bool
    page: int


@dataclass
class Cell:
    row: int
    column: int
    text: str
    rows: int = 1
    columns: int = 1
    header: bool = False


@dataclass
class Table:
    rows: int
    columns: int
    cells: list[Cell]
    page: int
    #: Where its columns begin and end on the page, from 0 to 1; to recognise its other half on the next page.
    edges: tuple[float, float] = (0, 1)

    def __post_init__(self) -> None:
        """Every place has exactly one cell: the first one wins, and places without a cell get an empty one."""
        taken: set[tuple[int, int]] = set()
        kept: list[Cell] = []
        for cell in sorted(self.cells, key=lambda c: (c.row, c.column)):
            if not (0 <= cell.row < self.rows and 0 <= cell.column < self.columns):
                continue
            cell.rows = max(1, min(cell.rows, self.rows - cell.row))
            cell.columns = max(1, min(cell.columns, self.columns - cell.column))
            if (cell.row, cell.column) in taken:
                continue
            if taken & _places(cell):
                cell.rows = cell.columns = 1
            taken |= _places(cell)
            kept.append(cell)
        for row in range(self.rows):
            kept += [Cell(row, column, "") for column in range(self.columns) if (row, column) not in taken]
        self.cells = sorted(kept, key=lambda c: (c.row, c.column))

    def grid(self) -> list[list[str]]:
        """The text of every place; a merged cell gives its text to all of its places."""
        made = [[""] * self.columns for _ in range(self.rows)]
        for cell in self.cells:
            for row, column in _places(cell):
                made[row][column] = cell.text
        return made


def _places(cell: Cell) -> set[tuple[int, int]]:
    return {(cell.row + r, cell.column + c) for r in range(cell.rows) for c in range(cell.columns)}


@dataclass
class Picture:
    png: bytes
    #: Its width as part of the width of the page.
    width: float
    page: int


Block = Heading | Paragraph | Point | Table | Picture


@dataclass
class Document:
    pages: int
    blocks: list[Block] = field(default_factory=list)

    def tables(self) -> list[Table]:
        return [block for block in self.blocks if isinstance(block, Table)]

    def pictures(self) -> list[Picture]:
        return [block for block in self.blocks if isinstance(block, Picture)]

    def summary(self) -> dict[str, int]:
        words = sum(len(b.text.split()) for b in self.blocks if isinstance(b, Heading | Paragraph | Point))
        words += sum(len(cell.text.split()) for table in self.tables() for cell in table.cells)
        return {
            "pages": self.pages,
            "headings": sum(isinstance(block, Heading) for block in self.blocks),
            "tables": len(self.tables()),
            "pictures": len(self.pictures()),
            "words": words,
        }
