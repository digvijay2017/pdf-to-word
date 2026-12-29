"""A document as a file, in every format that is offered."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from ..blocks import Document
from .pictures import write_pictures
from .sheets import write_sheets
from .text import write_html, write_markdown
from .word import write_word

Format = Literal["docx", "xlsx", "md", "html", "pictures"]
Paper = Literal["a4", "letter"]


@dataclass(frozen=True)
class Choice:
    pictures: bool = True
    paper: Paper = "a4"


@dataclass(frozen=True)
class File:
    body: bytes
    ending: str
    media_type: str


_OFFICE = "application/vnd.openxmlformats-officedocument."
_ZIP = ("zip", "application/zip")


def _markdown(document: Document, choice: Choice) -> File:
    body, zipped = write_markdown(document, choice.pictures)
    return File(body, *_ZIP) if zipped else File(body, "md", "text/markdown; charset=utf-8")


_WRITERS: dict[Format, Callable[[Document, Choice], File]] = {
    "docx": lambda d, c: File(write_word(d, c.pictures, c.paper), "docx", f"{_OFFICE}wordprocessingml.document"),
    "xlsx": lambda d, _: File(write_sheets(d), "xlsx", f"{_OFFICE}spreadsheetml.sheet"),
    "md": _markdown,
    "html": lambda d, c: File(write_html(d, c.pictures).encode(), "html", "text/html; charset=utf-8"),
    "pictures": lambda d, _: File(write_pictures(d), *_ZIP),
}


def write(document: Document, format: Format, choice: Choice) -> File:
    return _WRITERS[format](document, choice)
