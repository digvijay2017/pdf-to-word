import pytest

from editable_pdf.blocks import Table
from editable_pdf.text_tables import TextTable, Word, table_from_words

HEIGHT = 7.0
LETTER = 3.0


def line(y: float, *texts: tuple[float, str]) -> list[Word]:
    """Words of a page: every text begins at its x, with a space of two points between its words."""
    made = []
    for x, text in texts:
        for part in text.split(" "):
            made.append(Word(part, x, y, x + LETTER * len(part), y + HEIGHT))
            x += LETTER * len(part) + 2
    return made


def grid(table: TextTable | None) -> list[list[str]]:
    assert table
    return Table(table.rows, table.columns, table.cells, 1).grid()


def months(first: int = 30, step: int = 10) -> list[Word]:
    rows = ["Jan 138.4 4.1", "Feb 138.5 -0.2", "Mar 139.0 0.0", "Apr 9.1 -", "May 139.4 3.5"]
    return [
        w for n, (a, b, c) in enumerate(map(str.split, rows)) for w in line(first + n * step, (10, a), (60, b), (90, c))
    ]


def test_columns_without_lines() -> None:
    table = table_from_words(line(20, (60, "Index"), (90, "Rate")) + months())
    assert grid(table)[:3] == [["", "Index", "Rate"], ["Jan", "138.4", "4.1"], ["Feb", "138.5", "-0.2"]]
    assert table and [cell.text for cell in table.cells if cell.header] == ["Index", "Rate"]


def test_a_name_on_more_lines_is_one_name() -> None:
    head = line(4, (60, "Index"), (90, "12-")) + line(12, (60, "(UK)"), (90, "month")) + line(20, (90, "rate"))
    assert grid(table_from_words(head + months()))[0] == ["", "Index (UK)", "12-month rate"]


def test_a_name_over_two_columns() -> None:
    head = line(8, (66, "All prices")) + line(20, (60, "Index"), (90, "Rate"))
    assert grid(table_from_words(head + months()))[:2] == [["", "All prices", "All prices"], ["", "Index", "Rate"]]


def test_years_above_the_numbers_are_names() -> None:
    assert grid(table_from_words(line(20, (60, "2025"), (90, "2026")) + months()))[0] == ["", "2025", "2026"]


def test_the_first_column_goes_on_in_the_next_line() -> None:
    more = line(80, (10, "Food and"), (60, "1.0"), (90, "2.0")) + line(88, (10, "drinks"))
    more += line(100, (10, "Rent"), (60, "3.0"), (90, "4.0"))
    assert grid(table_from_words(months() + more))[-2:] == [["Food and drinks", "1.0", "2.0"], ["Rent", "3.0", "4.0"]]


def test_a_line_of_text_between_the_numbers_stays() -> None:
    more = line(90, (10, "Weights")) + line(100, (10, "Jun"), (60, "3.0"), (90, "4.0"))
    assert grid(table_from_words(months() + more))[-2:] == [["Weights", "", ""], ["Jun", "3.0", "4.0"]]


@pytest.mark.parametrize(("text", "numbers"), [("14.5-13.2", ["14.5", "-13.2"]), ("-2.8-13.5", ["-2.8", "-13.5"])])
def test_numbers_that_touch(text: str, numbers: list[str]) -> None:
    rows = [w for n in range(6) for w in line(10 * n, (10, "Gas"), (60, "14.5"), (73, "-13.2"))]
    glued = [Word("Gas", 10, 60, 19, 67), Word(text, 60, 60, 88, 67)]
    assert grid(table_from_words(rows + glued))[-1] == ["Gas", *numbers]


def test_a_number_that_touches_its_name() -> None:
    glued = [Word("(OOH)144.7", 10, 80, 75, 87), *line(80, (90, "0.2"))]
    assert grid(table_from_words(months() + glued))[-1] == ["(OOH)", "144.7", "0.2"]


def test_a_range_is_not_taken_apart() -> None:
    rows = [w for n in range(5) for w in line(10 * n, (10, "Age"), (60, "10.5-12.5"), (120, "4.1"), (150, "0.2"))]
    assert grid(table_from_words(rows))[0] == ["Age", "10.5-12.5", "4.1", "0.2"]


def test_thousands_with_a_space_are_one_number() -> None:
    rows = [w for n in range(5) for w in line(10 * n, (10, "Rent"), (60, "1 242.9"), (100, "1 262.8"))]
    assert grid(table_from_words(rows))[0] == ["Rent", "1 242.9", "1 262.8"]


def test_words_in_pieces_become_whole() -> None:
    piece = [Word("electr", 10, 80, 28, 87), Word("icity", 28.2, 80, 43, 87), *line(80, (60, "1.0"), (90, "2.0"))]
    assert grid(table_from_words(months() + piece))[-1][0] == "electricity"


def test_text_is_not_a_table() -> None:
    prose = [w for n in range(8) for w in line(10 * n, (10, "Prices rose by 2.8 in the 12 months to June, from 3.0"))]
    assert table_from_words(prose) is None
    assert table_from_words([]) is None
    assert table_from_words(line(0, (10, "Name"), (60, "Town")) + line(10, (10, "Ann"), (60, "York"))) is None


def test_a_long_text_does_not_make_a_column() -> None:
    rows = [w for n in range(24) for w in line(10 * n, (10, "Rent"), (90, "1.0"), (120, "2.0"))]
    long = line(250, (10, "Food"), (40, "drinks"), (90, "1.0"), (120, "2.0"))
    assert grid(table_from_words(rows + long))[-1] == ["Food drinks", "1.0", "2.0"]


def test_large_numbers_that_touch() -> None:
    rows = [w for n in range(8) for w in line(10 * n, (10, "Oil"), (60, "95.3"), (74, "129.6"))]
    glued = [Word("Oil", 10, 80, 19, 87), Word("95.3129.6", 60, 80, 89, 87)]
    assert grid(table_from_words(rows + glued))[-1] == ["Oil", "95.3", "129.6"]
