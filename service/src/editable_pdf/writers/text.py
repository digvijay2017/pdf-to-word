import base64
import io
import re
import zipfile
from html import escape

from ..blocks import Document, Heading, Paragraph, Picture, Point, Table

_STYLE = """
body{font:16px/1.55 system-ui,sans-serif;color:#1c1c1c;background:#fff;max-width:46rem;margin:2rem auto;padding:0 1rem}
h1,h2,h3,h4,h5,h6{line-height:1.25;margin:1.6em 0 .5em}
table{border-collapse:collapse;margin:1rem 0;width:100%}
th,td{border:1px solid #9a9a9a;padding:.35rem .6rem;text-align:left;vertical-align:top;height:1.5em}
th{background:#f0f0f0}
img{max-width:100%;height:auto;display:block;margin:1rem 0}
"""


def write_html(document: Document, pictures: bool = True, page: int | None = None) -> str:
    """The whole document, or only what begins on one page."""
    made: list[str] = []
    in_list = ""
    count = 0
    for block in document.blocks:
        count += isinstance(block, Picture)
        if page is not None and block.page != page:
            continue
        wanted = ("ol" if block.numbered else "ul") if isinstance(block, Point) else ""
        if wanted != in_list:
            made += [f"</{in_list}>"] if in_list else []
            made += [f"<{wanted}>"] if wanted else []
            in_list = wanted
        match block:
            case Heading():
                made.append(f"<h{min(6, block.level)}>{escape(block.text)}</h{min(6, block.level)}>")
            case Paragraph():
                made.append(f"<p>{escape(block.text)}</p>")
            case Point():
                made.append(f"<li>{escape(block.text)}</li>")
            case Table():
                made.append(_html_table(block))
            case Picture() if pictures:
                source = base64.b64encode(block.png).decode()
                width = round(block.width * 100)
                made.append(f'<img alt="Picture {count}" style="width:{width}%" src="data:image/png;base64,{source}">')
    if in_list:
        made.append(f"</{in_list}>")
    title = next((escape(b.text) for b in document.blocks if isinstance(b, Heading)), "Document")
    return (
        f'<!doctype html>\n<html>\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n'
        f'<meta name="viewport" content="width=device-width">\n<style>{_STYLE}</style>\n</head>\n<body>\n'
        + "\n".join(made)
        + "\n</body>\n</html>\n"
    )


def _html_table(table: Table) -> str:
    rows: list[list[str]] = [[] for _ in range(table.rows)]
    for cell in table.cells:
        kind = "th" if cell.header else "td"
        over = f' rowspan="{cell.rows}"' if cell.rows > 1 else ""
        over += f' colspan="{cell.columns}"' if cell.columns > 1 else ""
        rows[cell.row].append(f"<{kind}{over}>{escape(cell.text)}</{kind}>")
    return "<table>\n" + "\n".join(f"<tr>{''.join(row)}</tr>" for row in rows) + "\n</table>"


def write_markdown(document: Document, pictures: bool = True) -> tuple[bytes, bool]:
    """The text; with its pictures beside it in a ZIP file when there are any."""
    made: list[str] = []
    files: list[tuple[str, bytes]] = []
    in_list = 0  # the number of the last point
    for block in document.blocks:
        if isinstance(block, Point):
            in_list += 1
            line = f"{in_list}. " if block.numbered else "- "
            made.append(("" if in_list > 1 else "\n") + line + _plain(block.text) + "\n")
            continue
        in_list = 0
        match block:
            case Heading():
                made.append(f"\n{'#' * min(6, block.level)} {_plain(block.text)}\n")
            case Paragraph():
                made.append(f"\n{_plain(block.text)}\n")
            case Table():
                made.append("\n" + _markdown_table(block))
            case Picture() if pictures:
                name = f"pictures/picture-{len(files) + 1}.png"
                files.append((name, block.png))
                made.append(f"\n![Picture {len(files)}]({name})\n")
    text = "".join(made).lstrip("\n").encode()
    if not files:
        return text, False
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w", zipfile.ZIP_DEFLATED) as made_zip:
        made_zip.writestr("document.md", text)
        for name, body in files:
            made_zip.writestr(name, body)
    return zipped.getvalue(), True


def _plain(text: str) -> str:
    """Signs that Markdown would read as its own."""
    text = re.sub(r"([\\`*\[\]<>|])", r"\\\1", " ".join(text.split()))
    text = re.sub(r"(?<!\w)_|_(?!\w)", r"\\_", text)
    text = re.sub(r"^([#+-])(?=\s|#|-|$)", r"\\\1", text)
    return re.sub(r"^(\d+)([.)])(?=\s)", r"\1\\\2", text)


def _markdown_table(table: Table) -> str:
    grid = [[""] * table.columns for _ in range(table.rows)]
    for cell in table.cells:  # Markdown has no merged cells: the text stands in the first place
        grid[cell.row][cell.column] = _plain(cell.text)
    lines = [f"| {' | '.join(row)} |" for row in grid]
    return "\n".join([lines[0], "|" + " --- |" * table.columns, *lines[1:]]) + "\n"
