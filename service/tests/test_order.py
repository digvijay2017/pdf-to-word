from editable_pdf.blocks import Cell, Paragraph, Table
from editable_pdf.reading import _Placed, _titles_first


def test_a_title_above_a_table_comes_first() -> None:
    table = _Placed(Table(1, 1, [Cell(0, 0, "1")], 1), (10, 100, 200, 300), 1)
    above = _Placed(Paragraph("Table 1", 1), (10, 80, 200, 95), 1)
    below = _Placed(Paragraph("Source", 1), (10, 310, 200, 325), 1)
    other_page = _Placed(Paragraph("next", 2), (10, 20, 200, 35), 2)
    assert _titles_first([table, above, below, other_page]) == [above, table, below, other_page]


def test_texts_keep_their_order() -> None:
    left = _Placed(Paragraph("left", 1), (10, 300, 90, 320), 1)
    right = _Placed(Paragraph("right", 1), (80, 20, 200, 40), 1)
    assert _titles_first([left, right]) == [left, right]
