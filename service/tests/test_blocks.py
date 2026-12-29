from editable_pdf.blocks import Cell, Document, Heading, Paragraph, Table


def test_a_merged_cell_gives_its_text_to_all_its_places() -> None:
    table = Table(2, 3, [Cell(0, 0, "Area", rows=2), Cell(0, 1, "Spring", columns=2), Cell(1, 1, "Plan")], 1)
    assert table.grid() == [["Area", "Spring", "Spring"], ["Area", "Plan", ""]]


def test_cells_that_overlap_or_stick_out_are_made_to_fit() -> None:
    table = Table(2, 2, [Cell(0, 0, "a", rows=9), Cell(1, 0, "b"), Cell(0, 1, "c", rows=2), Cell(5, 5, "gone")], 1)
    assert table.grid() == [["a", "c"], ["a", "c"]]
    assert sum(cell.rows * cell.columns for cell in table.cells) == 4


def test_summary() -> None:
    document = Document(2, [Heading("The year", 1, 1), Paragraph("one two", 1), Table(1, 1, [Cell(0, 0, "three")], 2)])
    assert document.summary() == {"pages": 2, "headings": 1, "tables": 1, "pictures": 0, "words": 5}
