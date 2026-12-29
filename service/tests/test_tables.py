import cv2
import numpy as np
import pytest

from editable_pdf.blocks import Block, Cell, Paragraph, Table
from editable_pdf.tables import Grey, PlacedCell, find_grids, find_rules, join_over_pages, table_from_grid, with_lines


def drawn(xs: list[int], ys: list[int], turned: float = 0) -> Grey:
    page = np.full((ys[-1] + 6, xs[-1] + 6), 255, np.uint8)
    for x in xs:
        cv2.line(page, (x, ys[0]), (x, ys[-1]), 0, 2)
    for y in ys:
        cv2.line(page, (xs[0], y), (xs[-1], y), 0, 2)
    if turned:
        middle = (page.shape[1] / 2, page.shape[0] / 2)
        page = cv2.warpAffine(page, cv2.getRotationMatrix2D(middle, turned, 1), page.shape[::-1], borderValue=255)
    return np.asarray(page, np.uint8)


def words(row: int, column: int, text: str, x: float, y: float) -> PlacedCell:
    return PlacedCell(Cell(row, column, text), (x - 20, y - 6, x + 20, y + 6))


@pytest.mark.parametrize("turned", [0, 0.6])
def test_lines_are_found_also_when_the_page_is_a_little_turned(turned: float) -> None:
    rules = find_rules(drawn([5, 200, 500], [5, 45, 85, 125], turned))
    assert rules.upright == pytest.approx([5, 200, 500], abs=5)
    assert rules.flat == pytest.approx([5, 45, 85, 125], abs=5)


def test_an_empty_column_comes_back() -> None:
    page = drawn([5, 200, 500], [5, 45, 85])
    rows, columns, cells = with_lines(2, 1, [words(0, 0, "Name", 60, 25), words(1, 0, "Date", 60, 65)], page)
    assert Table(rows, columns, cells, 1).grid() == [["Name", ""], ["Date", ""]]


def test_an_empty_row_comes_back() -> None:
    page = drawn([5, 200, 400], [5, 45, 85, 125])
    placed = [words(0, 0, "Day", 60, 25), words(0, 1, "Name", 260, 25), words(1, 0, "Mon", 60, 105)]
    rows, columns, cells = with_lines(2, 2, placed, page)
    assert Table(rows, columns, cells, 1).grid() == [["Day", "Name"], ["", ""], ["Mon", ""]]


def test_without_lines_nothing_changes() -> None:
    page = np.full((100, 400), 255, np.uint8)
    placed = [words(0, 0, "a", 60, 25), words(0, 1, "b", 260, 25)]
    assert with_lines(1, 2, placed, page) == (1, 2, [Cell(0, 0, "a"), Cell(0, 1, "b")])


def test_lines_that_do_not_match_the_words_are_not_used() -> None:
    page = drawn([5, 200, 500], [5, 45])
    # Two columns between the same two lines.
    rows, columns, _ = with_lines(1, 2, [words(0, 0, "a", 40, 25), words(0, 1, "b", 120, 25)], page)
    assert (rows, columns) == (1, 2)


def test_a_cell_without_a_line_under_it_goes_on() -> None:
    page = drawn([5, 200, 400], [5, 45, 85, 125])
    page[42:49, 9:196] = 255  # the line under the first cell
    placed = [words(0, 0, "Area", 60, 25), words(0, 1, "Plan", 260, 25), words(1, 1, "Paid", 260, 65),
              words(2, 0, "Seeds", 60, 105), words(2, 1, "42", 260, 105), PlacedCell(Cell(1, 0, ""), None)]  # fmt: skip
    rows, columns, cells = with_lines(3, 2, placed, page)
    assert Table(rows, columns, cells, 1).grid() == [["Area", "Plan"], ["Area", "Paid"], ["Seeds", "42"]]


def table(page: int, rows: list[list[str]], edges: tuple[float, float] = (0.1, 0.9)) -> Table:
    cells = [Cell(r, c, text, header=r == 0) for r, row in enumerate(rows) for c, text in enumerate(row)]
    return Table(len(rows), len(rows[0]), cells, page, edges)


def test_a_table_over_three_pages_is_one_and_its_head_comes_once() -> None:
    head = ["No.", "Name"]
    parts: list[Block] = [table(n, [head, [str(n), "x"]]) for n in (1, 2, 3)]
    (one,) = join_over_pages(parts)
    assert isinstance(one, Table)
    assert one.grid() == [head, ["1", "x"], ["2", "x"], ["3", "x"]]


def test_the_first_row_of_the_next_page_is_kept_when_it_is_not_the_head() -> None:
    (one,) = join_over_pages([table(1, [["No.", "Name"], ["1", "x"]]), table(2, [["2", "y"], ["3", "z"]])])
    assert isinstance(one, Table)
    assert one.grid()[1:] == [["1", "x"], ["2", "y"], ["3", "z"]]


@pytest.mark.parametrize(
    "blocks",
    [
        [table(1, [["a", "b"]]), table(1, [["c", "d"]])],
        [table(1, [["a", "b"]]), table(3, [["c", "d"]])],
        [table(1, [["a", "b"]]), Paragraph("Between", 2), table(2, [["c", "d"]])],
        [table(1, [["a", "b"]]), table(2, [["c", "d", "e"]])],
        [table(1, [["a", "b"]]), table(2, [["c", "d"]], (0.1, 0.5))],
    ],
)
def test_tables_that_do_not_belong_together_stay_apart(blocks: list[Block]) -> None:
    assert join_over_pages(blocks) == blocks


def test_a_cell_without_a_line_above_it_begins_higher() -> None:
    page = drawn([5, 200, 400], [5, 45, 85, 125])
    page[42:49, 9:196] = 255
    placed = [words(0, 1, "Plan", 260, 25), words(1, 0, "Area", 60, 65), words(1, 1, "Paid", 260, 65),
              words(2, 0, "Seeds", 60, 105), words(2, 1, "42", 260, 105)]  # fmt: skip
    rows, columns, cells = with_lines(3, 2, placed, page)
    assert Table(rows, columns, cells, 1).grid() == [["Area", "Plan"], ["Area", "Paid"], ["Seeds", "42"]]


def test_the_edge_of_a_coloured_row_is_not_a_line() -> None:
    page = np.full((130, 410), 255, np.uint8)
    page[5:45, 5:400] = 226
    assert find_rules(page).flat == []


def on_page(grid: Grey, x: int, y: int) -> Grey:
    page = np.full((900, 900), 255, np.uint8)
    page[y : y + grid.shape[0], x : x + grid.shape[1]] = grid
    return page


def at(text: str, x: float, y: float, wide: float = 60) -> tuple[str, tuple[float, float, float, float]]:
    return text, (x, y - 8, x + wide, y + 8)


def test_a_drawn_form_is_found_on_the_page() -> None:
    (box,) = find_grids(on_page(drawn([5, 200, 600], [5, 45, 85, 125]), 100, 300))
    assert box == pytest.approx((105, 305, 700, 425), abs=8)


def test_underlining_a_frame_and_an_empty_page_are_no_grids() -> None:
    page = on_page(drawn([5, 600], [5, 200]), 100, 100)
    cv2.line(page, (100, 600), (600, 600), 0, 2)
    assert find_grids(page) == []


def test_the_words_of_a_form_become_a_table_with_its_empty_boxes() -> None:
    page = drawn([5, 200, 600], [5, 45, 85, 125])
    made = table_from_grid(page, [at("First name", 10, 25), at("Last name", 10, 65), at("Date", 10, 105)])
    assert made
    assert Table(*made, page=1).grid() == [["First name", ""], ["Last name", ""], ["Date", ""]]


def test_two_lines_in_one_box_stay_together() -> None:
    page = drawn([5, 200, 600], [5, 45, 85])
    made = table_from_grid(page, [at("First", 10, 17), at("name", 10, 33), at("Date", 10, 65)])
    assert made and Table(*made, page=1).grid()[0] == ["First\nname", ""]


def test_words_over_a_line_mean_that_it_is_no_table() -> None:
    page = drawn([5, 200, 600], [5, 45, 85])
    assert table_from_grid(page, [at("Words that go on over the line", 10, 25, 300), at("Date", 10, 65)]) is None


def test_words_over_two_boxes_without_a_line_between_them() -> None:
    page = drawn([5, 200, 600], [5, 45, 85, 125])
    page[9:42, 196:205] = 255
    made = table_from_grid(page, [at("The title of the form", 10, 25, 300), at("Name", 10, 65), at("Date", 10, 105)])
    assert made and Table(*made, page=1).grid()[0] == ["The title of the form"] * 2
