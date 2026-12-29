import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

from ..blocks import Document
from ..errors import Refused

#: Only what cannot mean anything else: a number with a zero in front, such as a telephone number, stays as it is.
_WHOLE = re.compile(r"-?(0|[1-9]\d{0,14})")
_PARTS = re.compile(r"-?(0|[1-9]\d{0,11})\.\d{1,2}")
_THOUSANDS = re.compile(r"-?[1-9]\d{0,2}(,\d{3}){1,4}(\.\d{1,2})?")


def number_or_text(text: str) -> int | float | str:
    if _WHOLE.fullmatch(text):
        return int(text)
    if _PARTS.fullmatch(text):
        return float(text)
    if _THOUSANDS.fullmatch(text):
        plain = text.replace(",", "")
        return float(plain) if "." in plain else int(plain)
    return text


def write_sheets(document: Document) -> bytes:
    """Every table on its own sheet."""
    tables = document.tables()
    if not tables:
        raise Refused("No tables were found in this document")
    book = Workbook()
    book.remove(book.active)
    thin = Side(style="thin", color="BFBFBF")
    for number, table in enumerate(tables, 1):
        sheet = book.create_sheet(f"Table {number} (page {table.page})")
        widths = [8] * table.columns
        for cell in table.cells:
            row, column = cell.row + 1, cell.column + 1
            place = sheet.cell(row, column)
            value = number_or_text(cell.text)
            place.value = value or (None if value == "" else value)
            if isinstance(value, str) and value:
                place.data_type = "s"  # a text that begins with "=" must never become a formula
            if isinstance(value, int | float) and "," in cell.text:
                place.number_format = "#,##0.00" if "." in cell.text else "#,##0"
            place.font = Font(bold=cell.header)
            place.alignment = Alignment(wrap_text=True, vertical="top")
            if cell.rows > 1 or cell.columns > 1:
                sheet.merge_cells(
                    start_row=row,
                    start_column=column,
                    end_row=row + cell.rows - 1,
                    end_column=column + cell.columns - 1,
                )
            else:
                longest = max((len(line) for line in cell.text.split("\n")), default=0)
                widths[cell.column] = min(60, max(widths[cell.column], longest + 2))
        for line in sheet.iter_rows(min_row=1, max_row=table.rows, max_col=table.columns):
            for place in line:
                place.border = Border(left=thin, right=thin, top=thin, bottom=thin)
        for index, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(index)].width = width
        heads = {cell.row for cell in table.cells if cell.header}
        if heads == set(range(len(heads))) and 0 < len(heads) < table.rows:
            sheet.freeze_panes = f"A{len(heads) + 1}"
    made = io.BytesIO()
    book.save(made)
    return made.getvalue()
