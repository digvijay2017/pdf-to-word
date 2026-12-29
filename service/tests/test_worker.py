"""The second program, without the models."""

import os
import time
from multiprocessing.connection import Connection

import pytest

from editable_pdf import worker
from editable_pdf.blocks import Document
from editable_pdf.errors import Refused
from editable_pdf.worker import Broken, Read, Reader


def pretend(line: Connection, _threads: int) -> None:
    line.send(("ready",))
    while True:
        data, _, _ = line.recv()
        if data == b"stop":
            os._exit(1)
        if data == b"for ever":
            time.sleep(60)
        if data == b"refuse":
            line.send(("refused", "No"))
        elif data == b"fail":
            line.send(("failed", "ValueError"))
        else:
            line.send(("pages", 2))
            line.send(("page", 1))
            line.send(("done", Read(Document(2), [])))


def test_goes_on_after_every_kind_of_trouble(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker, "SECONDS", 1)
    reader, steps = Reader(target=pretend), list[tuple[int, int]]()

    def read(data: bytes) -> Read:
        return reader.read(data, "", 5, lambda *step: steps.append(step))

    try:
        assert read(b"good").document.pages == 2 and steps == [(0, 2), (1, 2)]
        with pytest.raises(Refused, match="No"):
            read(b"refuse")
        with pytest.raises(Broken, match="ValueError"):
            read(b"fail")
        with pytest.raises(Broken, match="stopped"):
            read(b"stop")
        assert read(b"good")
        with pytest.raises(Broken, match="too slow"):
            read(b"for ever")
        assert not reader.ready
        assert read(b"good")
    finally:
        reader.stop()
