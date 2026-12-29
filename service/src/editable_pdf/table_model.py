"""Tables that their own words explain do not go to the slow table model of Docling."""

from collections.abc import Sequence
from typing import Any

import numpy as np
from docling.datamodel.base_models import Page, Table, TableStructurePrediction
from docling_core.types.doc import DocItemLabel, TableCell
from docling_core.types.doc.page import TextCellUnit

from .tables import find_rules
from .text_tables import TextTable, Word, table_from_words

#: 144 dots an inch, as the lines are looked for.
SCALE = 2.0
#: Letters may stand a little outside of the box around a table.
AROUND = 2.0


def words_first(model: Any) -> None:
    """Changes a table model of Docling: it only gets the tables that cannot be read from their words."""
    predict = model.predict_tables

    def predict_tables(result: Any, pages: Sequence[Page]) -> list[TableStructurePrediction]:
        pages = list(pages)
        made: list[dict[int, Table]] = []
        kept: list[Any] = []
        for page in pages:
            tables = _tables(page)
            made.append(tables)
            layout = page.predictions.layout
            kept.append(layout.clusters if layout else None)
            if layout and tables:
                layout.clusters = [cluster for cluster in layout.clusters if cluster.id not in tables]
        try:
            predictions = list(predict(result, pages))
        finally:
            for page, clusters in zip(pages, kept, strict=True):
                if page.predictions.layout and clusters is not None:
                    page.predictions.layout.clusters = clusters
        for prediction, tables in zip(predictions, made, strict=True):
            prediction.table_map.update(tables)
        return predictions

    model.predict_tables = predict_tables


def _tables(page: Page) -> dict[int, Table]:
    layout, parsed = page.predictions.layout, page.parsed_page
    if not layout or not parsed or not page.size:
        return {}
    clusters = [cluster for cluster in layout.clusters if cluster.label == DocItemLabel.TABLE]
    if not clusters:
        return {}
    found: dict[int, Table] = {}
    words = []
    for cell in parsed.iterate_cells(TextCellUnit.WORD):
        box = cell.rect.to_bounding_box().to_top_left_origin(page.size.height)
        words.append((Word(cell.text.strip(), box.l, box.t, box.r, box.b), cell.from_ocr))
    for cluster in clusters:
        area = cluster.bbox
        inside = [
            (word, read) for word, read in words
            if area.l - AROUND <= word.centre <= area.r + AROUND and area.t - AROUND <= word.middle <= area.b + AROUND
        ]  # fmt: skip
        # Words that were read from a picture do not stand exactly enough.
        if any(read for _, read in inside) or any(cell.from_ocr for cell in cluster.cells):
            continue
        table = table_from_words(word for word, _ in inside)
        if table and not _has_lines(page, cluster.bbox):
            found[cluster.id] = _as_docling(table, cluster, page)
    return found


def _has_lines(page: Page, area: Any) -> bool:
    """Lines between columns say more than the words: they also show empty columns and merged cells."""
    image = page.get_image(scale=SCALE)
    if image is None:
        return False
    corners = tuple(int(value * SCALE) for value in (area.l, area.t, area.r, area.b))
    return len(find_rules(np.asarray(image.crop(corners).convert("L"), np.uint8)).upright) >= 3


def _as_docling(table: TextTable, cluster: Any, page: Page) -> Table:
    cells = [
        TableCell(
            text=cell.text, column_header=cell.header, row_span=cell.rows, col_span=cell.columns,
            start_row_offset_idx=cell.row, end_row_offset_idx=cell.row + cell.rows,
            start_col_offset_idx=cell.column, end_col_offset_idx=cell.column + cell.columns,
        )
        for cell in table.cells
    ]  # fmt: skip
    return Table(
        otsl_seq=[], table_cells=cells, num_rows=table.rows, num_cols=table.columns,
        id=cluster.id, page_no=page.page_no, cluster=cluster, label=cluster.label,
    )  # fmt: skip
