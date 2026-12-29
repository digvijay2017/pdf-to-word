"""Tables read from where every word stands, for pages that have text of their own.

The table model looks at a small picture of the page. With fifty rows of small print it joins rows and columns, and it
needs most of a minute. In a table of numbers without drawn lines, the empty strips between the columns say it exactly.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from statistics import median

from .blocks import Cell

_NUMBER = re.compile(r"[-−–+(]?[£$€]?\d[\d.,]*[%)]*|\.\.|[-−–]")
_YEAR = re.compile(r"(19|20)\d\d")
#: Numbers in narrow columns can touch: "14.5-13.2" is two of them, and so are
#: "95.3129.6" and "20252025". A number such as "1.2.3" is not.
_TOUCHING = re.compile(r"[-−–]?\d+\.\d(?:[-−–]\d+\.\d)+|(?:\d{2,3}\.\d){2,}|(?:(?:19|20)\d\d){2,}")
_EACH = re.compile(r"[-−–]?\d+\.\d|(?:19|20)\d\d")
#: The same, with a number that touches the text before it.
_AFTER_TEXT = re.compile(r"(.*[^\W\d].*?|.*\))([-−–]?\d+\.\d+)")
#: A space between two words of one text, as part of the height of the letters.
SPACE = 0.33
#: Some programs place the letters of one word in pieces.
NO_SPACE = 0.06
#: Fewer rows say too little about the columns.
LEAST_ROWS = 4


@dataclass(frozen=True)
class Word:
    """A word and where it stands, in points from the top left of the page."""

    text: str
    left: float
    top: float
    right: float
    bottom: float
    #: Cut off from the word before it.
    cut: bool = False

    @property
    def middle(self) -> float:
        return (self.top + self.bottom) / 2

    @property
    def centre(self) -> float:
        return (self.left + self.right) / 2

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def number(self) -> bool:
        return bool(_NUMBER.fullmatch(self.text))


@dataclass
class Row:
    words: list[Word]
    #: Words that belong together because only a space is between them.
    parts: list[list[Word]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.words.sort(key=lambda word: word.left)
        for word in self.words:
            last = self.parts[-1][-1] if self.parts else None
            apart = last is None or word.left - last.right > SPACE * max(last.height, word.height)
            thousands = last and re.fullmatch(r"[-−–]?\d{1,3}", last.text) and re.fullmatch(r"\d{3}(\.\d+)?", word.text)
            if last is None or apart or word.cut or (last.number and word.number and not thousands):
                self.parts.append([word])
            else:
                self.parts[-1].append(word)

    @property
    def middle(self) -> float:
        return median(word.middle for word in self.words)

    @property
    def height(self) -> float:
        return median(word.height for word in self.words)

    @property
    def numbers(self) -> int:
        return sum(word.number for word in self.words)

    @property
    def only_years(self) -> bool:
        numbers = [word.text for word in self.words if word.number]
        return bool(numbers) and all(_YEAR.fullmatch(text) for text in numbers)


@dataclass
class TextTable:
    rows: int
    columns: int
    cells: list[Cell]


def _apart(word: Word) -> list[Word]:
    """The numbers of a word that is more than one. Where each stands follows from how many letters it has."""
    if _TOUCHING.fullmatch(word.text):
        texts = _EACH.findall(word.text)
    elif match := _AFTER_TEXT.fullmatch(word.text):
        texts = [match[1], match[2]]
    else:
        return [word]
    made: list[Word] = []
    left, each = word.left, (word.right - word.left) / len(word.text)
    for text in texts:
        right = left + each * len(text)
        made.append(Word(text, left + 0.1 * each, word.top, right - 0.1 * each, word.bottom, bool(made)))
        left = right
    return made


def rows_of(words: Iterable[Word]) -> list[Row]:
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda word: word.middle):
        if not word.text.strip():
            continue
        if lines:
            line = lines[-1]
            if abs(word.middle - median(w.middle for w in line)) < 0.35 * max(
                word.height, median(w.height for w in line)
            ):
                line.append(word)
                continue
        lines.append([word])
    return [Row(line) for line in lines]


def _body(rows: Sequence[Row]) -> list[int]:
    """The rows of numbers. Years above the first of them are the names of columns."""
    counts = sorted(row.numbers for row in rows if row.numbers >= 2)
    if not counts:
        return []
    usual = counts[len(counts) * 3 // 4]
    body = [n for n, row in enumerate(rows) if row.numbers >= max(2, usual / 2)]
    # A row above them that has nothing in the first column names the columns too.
    first = median(rows[n].parts[0][-1].right for n in body)
    while body and (rows[body[0]].only_years or rows[body[0]].words[0].left > first):
        body.pop(0)
    while body and body[0] > 0 and rows[body[0] - 1].words[0].left <= first and rows[body[0] - 1].numbers >= 2:
        body.insert(0, body[0] - 1)
    return body


def _columns(rows: Sequence[Row], head: Sequence[Row] = ()) -> list[float]:
    """Where one column ends and the next begins: in the strips that are empty in all of these rows.

    In a long table a single text may reach into the next column. The names of the columns are often wider than the
    numbers, so within a strip the line goes where it cuts the fewest of them.
    """
    spans = [(part[0].left, part[-1].right) for row in rows for part in row.parts]
    # The names nearest to the numbers count most.
    names = [
        (piece[0].left, piece[-1].right, 0.5**n)
        for n, row in enumerate(reversed(head)) for piece in [*row.parts, *([word] for word in row.words)]
    ]  # fmt: skip
    strips = _strips(spans, 0)
    if len(rows) >= 20:
        strips += [(a, b) for a, b in _strips(spans, len(rows) // 40 + 1)
                   if not any(a < right and left < b for left, right in strips)]  # fmt: skip
    lines = sorted(_clearest(left, right, names) for left, right in strips)
    if len(rows) >= 20:
        lines = _without_strays(lines, [*rows, *head], len(rows) // 40 + 1)
    return lines


def _without_strays(lines: list[float], rows: Sequence[Row], most: int) -> list[float]:
    """A column with hardly any text and no name is the end of the texts at its left."""
    filled = [0] * (len(lines) + 1)
    for row in rows:
        for column in {_column(lines, word.centre) for word in row.words}:
            filled[column] += 1
    return [line for column, line in enumerate(lines, 1) if filled[column] > most]


def _strips(spans: Sequence[tuple[float, float]], most: int) -> list[tuple[float, float]]:
    """The strips between the first and the last column that at most this many texts reach into."""
    edges = sorted([(left, 1) for left, _ in spans] + [(right, -1) for _, right in spans])
    made: list[tuple[float, float]] = []
    count, since = 0, None
    for x, change in edges:
        count += change
        if change < 0 and count == most:
            since = x
        elif change > 0 and count == most + 1 and since is not None:
            if x - since > 0.1:
                made.append((since, x))
            since = None
    return made


def _clearest(left: float, right: float, names: Sequence[tuple[float, float, float]]) -> float:
    edges = sorted({left, right, *(x for name in names for x in name[:2] if left < x < right)})
    pieces = [(a, b, sum(name[2] for name in names if name[0] < b and name[1] > a)) for a, b in pairwise(edges)]
    a, b, _ = min(pieces, key=lambda piece: (piece[2], piece[0] - piece[1]))
    return (a + b) / 2


def _column(lines: Sequence[float], x: float) -> int:
    return sum(line < x for line in lines)


def _text(words: Iterable[Word]) -> str:
    made = ""
    last: Word | None = None
    for word in words:
        if last:
            below = word.middle - last.middle > 0.5 * last.height
            broken = last.text.endswith("-") and len(last.text) > 1
            close = word.left - last.right < NO_SPACE * last.height
            made += "" if (broken if below else close) else " "
        made += word.text
        last = word
    return made


def _width(lines: Sequence[float], column: int) -> float:
    """How wide a column is; the first and the last one have no line at the outer side."""
    return lines[column] - lines[column - 1] if 0 < column < len(lines) else float("inf")


def _place(part: Sequence[Word], lines: Sequence[float]) -> tuple[int, int]:
    """The first and last column that a text is in. A name may stand out a little over the columns next to it."""
    left, right = part[0].left, part[-1].right
    first, last = _column(lines, left), _column(lines, right)
    little = 0.3 * (right - left)
    if first < last and lines[first] - left < min(little, _width(lines, first) / 2):
        first += 1
    if first < last and right - lines[last - 1] < min(little, _width(lines, last) / 2):
        last -= 1
    return first, last


def _spans(row: Row, lines: Sequence[float]) -> list[tuple[int, int, list[Word]]]:
    """The texts of a row that is not all numbers, with the first and last column that each is in."""
    places = [_place([word], lines) for word in row.words]
    alone = all(a == b for a, b in places) and len(set(places)) == len(places)
    if alone and len(places) >= max(3, 0.6 * len(lines)):
        # One word above every column, with no more than a space between them.
        return [(*place, [word]) for place, word in zip(places, row.words, strict=True)]
    made: list[tuple[int, int, list[Word]]] = []
    for part in (piece for whole in row.parts for piece in _at_lines(whole, lines)):
        first, last = _place(part, lines)
        if made and first <= made[-1][1]:
            before = made.pop()
            made.append((before[0], max(last, before[1]), [*before[2], *part]))
        else:
            made.append((first, last, part))
    return made


def _at_lines(part: list[Word], lines: Sequence[float]) -> list[list[Word]]:
    """Two names that nearly touch look like one; the space between them is still wider than the others."""
    gaps = [b.left - a.right for a, b in pairwise(part)]
    if len(gaps) < 3:
        return [part]
    pieces = [[part[0]]]
    for gap, (a, b) in zip(gaps, pairwise(part), strict=True):
        if gap > 1.3 * median(gaps) and any(a.right < line < b.left for line in lines):
            pieces.append([])
        pieces[-1].append(b)
    return pieces


def _head(rows: Sequence[Row], lines: Sequence[float]) -> list[Cell]:
    """The names of the columns. Lines under each other in the same columns are one name."""
    levels: list[dict[tuple[int, int], list[Word]]] = []
    for row in rows:
        spans = [piece for span in _spans(row, lines) for piece in _under(span, levels[-1] if levels else {}, lines)]
        fits = levels and all(
            (first, last) == there or last < there[0] or first > there[1]
            for first, last, _ in spans for there in levels[-1]
        )  # fmt: skip
        if not fits:
            levels.append({})
        for first, last, words in spans:
            levels[-1].setdefault((first, last), []).extend(words)
    cells: list[Cell] = []
    for n, level in enumerate(levels):
        below = {column for other in levels[n + 1 :] for a, b in other for column in range(a, b + 1)}
        for (first, last), words in level.items():
            if last > first:
                taken = {c for a, b in level if (a, b) != (first, last) for c in range(a, b + 1)}
                first, last = _wider(first, last, words, lines, below - taken)
            cells.append(Cell(n, first, _text(words), columns=last - first + 1, header=True))
    return cells


def _under(
    span: tuple[int, int, list[Word]], above: Iterable[tuple[int, int]], lines: Sequence[float]
) -> list[tuple[int, int, list[Word]]]:
    """Words under names that each have a column of their own go on with those names."""
    first, last, words = span
    if sum(first <= a and b <= last for a, b in above) < 2:
        return [span]
    found: dict[int, list[Word]] = {}
    for word in words:
        found.setdefault(_column(lines, word.centre), []).append(word)
    return [(column, column, inside) for column, inside in found.items()]


def _wider(first: int, last: int, words: list[Word], lines: Sequence[float], free: set[int]) -> tuple[int, int]:
    """A name stands in the middle above its columns, and is often not as wide as they are."""
    centre = (min(w.left for w in words) + max(w.right for w in words)) / 2
    best = first, last
    while first - 1 in free and last + 1 in free and first > 1 and last + 1 < len(lines):
        first, last = first - 1, last + 1
        width = (lines[last] - lines[first - 1]) / (last - first + 1)
        if abs((lines[first - 1] + lines[last]) / 2 - centre) < width / 2:
            best = first, last
    return best


def table_from_words(words: Iterable[Word]) -> TextTable | None:
    """The table that these words make, or None when they do not stand in clear columns of numbers."""
    rows = rows_of(words)
    pieces = [[part for word in row.words for part in _apart(word)] for row in rows]
    touching = sum(len(cut) > len(row.words) for cut, row in zip(pieces, rows, strict=True))
    if touching < 0.25 * len(rows):
        # In every row it is a way of writing, such as "10.5-12.5"; in a few rows the columns are too narrow.
        rows = [Row(cut) for cut in pieces]
    body = _body(rows)
    if len(body) < LEAST_ROWS or len(body) < 0.4 * len(rows):
        return None
    lines = _columns([rows[n] for n in body], rows[: body[0]])
    if not lines:
        return None
    columns = len(lines) + 1
    cells = _head(rows[: body[0]], lines)
    at = 1 + max((cell.row for cell in cells), default=-1)
    pitch = median([b.middle - a.middle for a, b in pairwise([rows[n] for n in body])])
    crowded = 0
    before: Row | None = None
    for n in range(body[0], len(rows)):
        row = rows[n]
        if n in body:
            for column in range(columns):
                inside = [word for word in row.words if _column(lines, word.centre) == column]
                if inside:
                    cells.append(Cell(at, column, _text(inside)))
                    crowded += sum(all(word.number for word in part) for part in Row(inside).parts) > 1
        else:
            spans = _spans(row, lines)
            near = before is not None and row.middle - before.middle < min(1.5 * row.height, 0.85 * pitch)
            first = next((cell for cell in cells if cell.row == at - 1 and cell.column == 0), None)
            if near and first and [span[:2] for span in spans] == [(0, 0)]:
                # The first column goes on in the next line.
                first.text += ("" if first.text.endswith("-") else " ") + _text(row.words)
                before = row
                continue
            cells += [Cell(at, first, _text(part), columns=last - first + 1) for first, last, part in spans]
        before = row
        at += 1
    if crowded > 0.05 * len(body):
        return None
    return TextTable(at, columns, cells)
