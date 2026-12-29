"""Reads a PDF with Docling and gives its parts as blocks."""

import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
from docling.datamodel.base_models import ConversionStatus, DocumentStream, InputFormat
from docling.datamodel.pipeline_options import HeadingHierarchyOptions, PdfPipelineOptions, RapidOcrOptions
from docling.datamodel.progress import PageCompletedProgress
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.doc import (
    CoordOrigin,
    ListItem,
    PictureItem,
    SectionHeaderItem,
    TableItem,
    TextItem,
    TitleItem,
)

from .blocks import Block, Cell, Document, Heading, Paragraph, Picture, Point, Table
from .errors import Refused
from .table_model import words_first
from .tables import Box, Grey, PlacedCell, find_grids, join_over_pages, table_from_grid, with_lines

#: 144 dots an inch: enough to see thin lines, and pictures look good in print.
SCALE = 2.0
#: Lines are drawn on the edge of a table, so a little more than the table is looked at.
AROUND = 8


@dataclass
class _Placed:
    block: Block
    box: Box
    page: int


def make_converter(threads: int) -> DocumentConverter:
    options = PdfPipelineOptions()
    options.do_ocr = True  # only where a page has no text of its own
    options.ocr_options = RapidOcrOptions(backend="onnxruntime")
    options.do_table_structure = True
    options.generate_page_images = options.generate_picture_images = True
    options.images_scale = SCALE
    options.heading_hierarchy_options = HeadingHierarchyOptions(enabled=True)
    options.accelerator_options = AcceleratorOptions(num_threads=threads, device=AcceleratorDevice.CPU)
    converter = DocumentConverter(
        allowed_formats=[InputFormat.PDF], format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )
    converter.initialize_pipeline(InputFormat.PDF)
    for pipeline in converter.initialized_pipelines.values():
        words_first(getattr(pipeline, "table_model"))  # noqa: B009
    return converter


def read_pdf(converter: DocumentConverter, pdf: bytes, on_page: Callable[[int], None]) -> Document:
    def progress(event: object) -> None:
        if isinstance(event, PageCompletedProgress):
            on_page(event.completed_pages)

    stream = DocumentStream(name="document.pdf", stream=io.BytesIO(pdf))
    result = converter.convert(stream, raises_on_error=False, progress_callback=progress)
    if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
        raise Refused("This PDF could not be read. It may be damaged.")
    read = result.document
    greys = {
        number: np.asarray(page.image.pil_image.convert("L"), np.uint8)
        for number, page in read.pages.items()
        if page.image and page.image.pil_image
    }
    placed = [made for item, _ in read.iterate_items() if (made := _placed(item, read, greys))]
    placed = _titles_first(_with_grids(placed, greys))
    return Document(len(read.pages), join_over_pages([each.block for each in placed]))


def clean(text: str) -> str:
    """Word and Excel refuse a file with signs that cannot be seen."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f\ufffe\uffff\ud800-\udfff]", "", text).strip()


def is_sentence(text: str) -> bool:
    """The model sometimes takes a line of text for a heading. Headings are short or have no full stop."""
    return text.endswith((".", "!")) and len(text.split()) >= 6


def _placed(item: Any, read: Any, greys: dict[int, Grey]) -> _Placed | None:
    if not item.prov or item.prov[0].page_no not in greys:
        return None
    page = item.prov[0].page_no
    size = read.pages[page].size
    corners = item.prov[0].bbox.to_top_left_origin(size.height)
    box = tuple(value * SCALE for value in (corners.l, corners.t, corners.r, corners.b))
    block: Block | None = None
    if isinstance(item, TableItem):
        block = _table(item, box, page, greys[page], size)
    elif isinstance(item, PictureItem):
        if image := item.get_image(read):
            made = io.BytesIO()
            image.convert("RGB").save(made, "PNG")
            block = Picture(made.getvalue(), min(1, (corners.r - corners.l) / size.width), page)
    elif isinstance(item, TextItem) and (text := clean(item.text)):
        if isinstance(item, TitleItem):
            block = Heading(text, 1, page)
        elif isinstance(item, SectionHeaderItem) and not is_sentence(text):
            block = Heading(text, item.level, page)
        elif isinstance(item, ListItem):
            block = Point(text, bool(item.enumerated), page)
        else:
            block = Paragraph(text, page)
    return _Placed(block, box, page) if block else None


def _table(item: TableItem, box: Box, page: int, grey: Grey, size: Any) -> Table | None:
    data = item.data
    if not data.num_rows or not data.num_cols:
        return None
    left, top = max(0, int(box[0]) - AROUND), max(0, int(box[1]) - AROUND)
    part = grey[top : int(box[3]) + AROUND, left : int(box[2]) + AROUND]
    placed = []
    for each in data.table_cells:
        cell = Cell(
            each.start_row_offset_idx, each.start_col_offset_idx, clean(each.text),
            each.end_row_offset_idx - each.start_row_offset_idx, each.end_col_offset_idx - each.start_col_offset_idx,
            each.column_header,
        )  # fmt: skip
        where = None
        if each.bbox and cell.text:
            b = (
                each.bbox
                if each.bbox.coord_origin == CoordOrigin.TOPLEFT
                else each.bbox.to_top_left_origin(size.height)
            )
            where = (b.l * SCALE - left, b.t * SCALE - top, b.r * SCALE - left, b.b * SCALE - top)
        placed.append(PlacedCell(cell, where))
    rows, columns, cells = with_lines(data.num_rows, data.num_cols, placed, part)
    wide = size.width * SCALE
    return Table(rows, columns, cells, page, (box[0] / wide, box[2] / wide))


def _titles_first(placed: list[_Placed]) -> list[_Placed]:
    """Docling gives the title of a table after the table, also when it stands above it."""
    made: list[_Placed] = []
    for each in placed:
        at = len(made)
        while (
            isinstance(each.block, Paragraph)
            and at > 0
            and isinstance((before := made[at - 1]).block, Table | Paragraph)
            and before.page == each.page
            and each.box[3] <= before.box[1] + AROUND
            and min(each.box[2], before.box[2]) > max(each.box[0], before.box[0])
        ):
            at -= 1
        # Only past a table: the order of texts is for Docling to say.
        made.insert(at if any(isinstance(p.block, Table) for p in made[at:]) else len(made), each)
    return made


def _with_grids(placed: list[_Placed], greys: dict[int, Grey]) -> list[_Placed]:
    """Forms are often not seen as tables. Where boxes are drawn, the words in them become one."""
    made = list(placed)
    for page, grey in greys.items():
        for left, top, right, bottom in find_grids(grey):
            inside = [
                each for each in made
                if each.page == page
                and left < (each.box[0] + each.box[2]) / 2 < right and top < (each.box[1] + each.box[3]) / 2 < bottom
            ]  # fmt: skip
            # A graph has lines too, and a table that was seen is done already.
            if not inside or any(isinstance(each.block, Table | Picture) for each in inside):
                continue
            if any(_overlap((left, top, right, bottom), e.box) for e in made
                   if e.page == page and isinstance(e.block, Table | Picture)):  # fmt: skip
                continue
            texts = [
                (each.block.text, (each.box[0] - left, each.box[1] - top, each.box[2] - left, each.box[3] - top))
                for each in sorted(inside, key=lambda each: each.box[1])
                if isinstance(each.block, Heading | Paragraph | Point)
            ]
            found = table_from_grid(grey[int(top) : int(bottom), int(left) : int(right)], texts)
            if not found:
                continue
            wide = grey.shape[1]
            table = Table(*found, page=page, edges=(left / wide, right / wide))
            place = min(index for index, each in enumerate(made) if each in inside)
            rest = [each for each in made if each not in inside]
            made = [*rest[:place], _Placed(table, (left, top, right, bottom), page), *rest[place:]]
    return made


def _overlap(a: Box, b: Box) -> bool:
    wide, high = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return (
        wide > 0 and high > 0 and wide * high > 0.3 * min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    )
