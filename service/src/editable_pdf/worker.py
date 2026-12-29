"""A second program that does the reading.

A PDF from a stranger can be made to run for ever or to use up the memory. Here that program is stopped and
started again, while the API goes on answering.
"""

import logging
import multiprocessing
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from multiprocessing.connection import Connection
from typing import Any, cast

from .blocks import Document
from .errors import Refused

log = logging.getLogger("editable")

START_SECONDS = 300
#: The first pages take longer than the others.
SECONDS = 90
SECONDS_A_PAGE = 45


@dataclass
class Read:
    document: Document
    previews: list[bytes]


class Broken(Exception):
    """The reading program stopped, or took too long."""


def _run(line: Connection, threads: int) -> None:
    """The second program."""
    from .reading import make_converter, read_pdf
    from .source import draw_pages, open_source

    logging.disable(logging.WARNING)
    converter = make_converter(threads)
    line.send(("ready",))
    while True:
        try:
            data, wanted, max_pages = line.recv()
        except EOFError:
            return
        try:
            source = open_source(data, wanted, max_pages)
            line.send(("pages", source.pages))
            previews = draw_pages(source.pdf)
            document = read_pdf(converter, source.pdf, lambda page: line.send(("page", page)))
            line.send(("done", Read(document, previews)))
        except Refused as refused:
            line.send(("refused", str(refused)))
        except Exception as error:  # the kind only: a message can hold words of the document
            line.send(("failed", type(error).__name__))


class Reader:
    def __init__(self, threads: int = 0, target: Callable[..., None] = _run) -> None:
        # More made reading a scan slower: 7 to 10 seconds with 4 and 20 with 8, in Docker on a laptop with 16.
        self._threads = threads or max(1, min(4, (os.cpu_count() or 2) // 2))
        self._target = target
        self._line: Connection | None = None
        self._process: Any = None
        self.ready = False

    def start(self) -> None:
        self.stop()
        # A fresh program on every system; a copy of this one would share its threads and locks.
        context = multiprocessing.get_context("spawn")
        ours, theirs = context.Pipe()
        self._line = cast(Connection, ours)  # Windows has its own class for it
        self._process = context.Process(target=self._target, args=(theirs, self._threads), daemon=True)
        self._process.start()
        theirs.close()
        if self._next(time.monotonic() + START_SECONDS)[0] != "ready":
            raise Broken("no start")
        self.ready = True

    def stop(self) -> None:
        self.ready = False
        if self._process is not None:
            self._process.kill()
            self._process.join()
            self._process = None
        if self._line is not None:
            self._line.close()
            self._line = None

    def read(self, data: bytes, wanted: str, max_pages: int, progress: Callable[[int, int], None]) -> Read:
        if not self.ready or not self._process.is_alive():
            self.start()
        assert self._line  # noqa: S101 - start() made it
        until, pages = time.monotonic() + SECONDS, 0
        try:
            self._line.send((data, wanted, max_pages))
            while True:
                kind, value = self._next(until)
                if kind == "pages":
                    pages = value
                    until = time.monotonic() + SECONDS + SECONDS_A_PAGE * pages
                    progress(0, pages)
                elif kind == "page":
                    progress(value, pages)
                elif kind == "refused":
                    raise Refused(value)
                elif kind == "failed":
                    raise Broken(value)
                else:
                    made: Read = value
                    return made
        except OSError:
            self.stop()
            raise Broken("the reading program stopped") from None

    def _next(self, until: float) -> tuple[Any, ...]:
        assert self._line  # noqa: S101
        try:
            if self._line.poll(max(0, until - time.monotonic())):
                answer: tuple[Any, ...] = self._line.recv()
                return answer
        except (EOFError, OSError):
            self.stop()
            raise Broken("the reading program stopped") from None
        self.stop()
        raise Broken("too slow")
