"""The waiting line: one document is read at a time, and everything is forgotten after a while."""

import logging
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from .errors import Refused
from .worker import Broken, Read

log = logging.getLogger("editable")

#: Documents that may wait. More would wait longer than people do.
MOST_WAITING = 10
#: A finished document is kept this long after somebody last asked for it.
KEEP_SECONDS = 15 * 60
#: Somebody who does not ask any more has closed the page. Browsers ask once a minute from a tab in the background.
GONE_SECONDS = 3 * 60
#: Memory for finished documents; the oldest one goes first.
MOST_BYTES = 300 * 1024 * 1024

State = Literal["waiting", "reading", "done", "failed"]


class Full(Exception):
    """No place for another document now; the message says why."""


class Reads(Protocol):
    ready: bool

    def start(self) -> None: ...
    def stop(self) -> None: ...
    def read(self, data: bytes, wanted: str, max_pages: int, progress: Callable[[int, int], None]) -> Read: ...


@dataclass
class Job:
    id: str
    address: str
    asked: float
    data: bytes | None
    wanted: str
    state: State = "waiting"
    page: int = 0
    pages: int = 0
    message: str = ""
    read: Read | None = None

    @property
    def size(self) -> int:
        if not self.read:
            return 0
        pictures = sum(len(picture.png) for picture in self.read.document.pictures())
        return pictures + sum(len(page) for page in self.read.previews)


class Jobs:
    def __init__(
        self, reader: Reads, max_pages: int, at_once: int | None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._reader = reader
        self._max_pages = max_pages
        self._at_once = at_once
        self._clock = clock
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._change = threading.Condition()
        self._stopping = False
        self._thread: threading.Thread | None = None

    @property
    def ready(self) -> bool:
        return self._reader.ready

    def start(self) -> None:
        self._thread = threading.Thread(target=self._work, name="reading", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._change:
            self._stopping = True
            self._change.notify_all()
        self._reader.stop()
        if self._thread:
            self._thread.join(5)

    def add(self, data: bytes, wanted: str, address: str) -> Job:
        with self._change:
            self._forget()
            open_jobs = [job for job in self._jobs.values() if job.state in ("waiting", "reading")]
            if self._at_once is not None and sum(job.address == address for job in open_jobs) >= self._at_once:
                raise Full(f"You can have {self._at_once} documents in the line. Wait until one is ready.")
            if sum(job.state == "waiting" for job in open_jobs) >= MOST_WAITING:
                raise Full("Many people are waiting. Try again in a few minutes.")
            job = Job(secrets.token_urlsafe(24), address, self._clock(), data, wanted)
            self._jobs[job.id] = job
            self._change.notify_all()
            return job

    def get(self, id: str) -> Job | None:
        with self._change:
            self._forget()
            job = self._jobs.get(id)
            if job:
                job.asked = self._clock()
            return job

    def place(self, job: Job) -> int:
        """How many documents come before this one."""
        with self._change:
            if job.state != "waiting":
                return 0
            before = 0
            for other in self._jobs.values():
                if other is job:
                    break
                before += other.state in ("waiting", "reading")
            return before

    def remove(self, id: str) -> None:
        with self._change:
            self._jobs.pop(id, None)

    def _forget(self) -> None:
        now = self._clock()
        for job in list(self._jobs.values()):
            limit = GONE_SECONDS if job.state == "waiting" else KEEP_SECONDS
            if job.state != "reading" and now - job.asked > limit:
                del self._jobs[job.id]
        finished = [job for job in self._jobs.values() if job.read]
        total = sum(job.size for job in finished)
        for job in finished[:-1]:
            if total <= MOST_BYTES:
                break
            total -= job.size
            del self._jobs[job.id]

    def _work(self) -> None:
        self._start_reader()
        while True:
            with self._change:
                while not self._stopping and not (job := self._next_job()):
                    # Wakes up now and then to forget what is old, also when nobody calls.
                    self._change.wait(30)
                    self._forget()
                if self._stopping:
                    return
                assert job  # noqa: S101 - the loop above ends with one
                job.state = "reading"
                data, job.data = job.data or b"", None
            self._read(job, data)

    def _next_job(self) -> Job | None:
        return next((job for job in self._jobs.values() if job.state == "waiting"), None)

    def _start_reader(self) -> None:
        while not self._stopping:
            try:
                return self._reader.start()
            except Exception as error:
                log.error("The reading program does not start: %s", type(error).__name__)
                time.sleep(5)

    def _read(self, job: Job, data: bytes) -> None:
        def progress(page: int, pages: int) -> None:
            job.page, job.pages = page, pages

        begun = time.monotonic()
        try:
            read, message = self._reader.read(data, job.wanted, self._max_pages, progress), ""
        except Refused as refused:
            read, message = None, str(refused)
        except Broken as broken:
            log.warning("A document could not be read: %s", broken)
            slow = str(broken) == "too slow"
            read, message = None, "Reading this document took too long. Choose fewer pages." if slow else (
                "This document could not be read. Try other pages, or another file."
            )  # fmt: skip
        except Exception as error:
            log.error("Reading went wrong: %s", type(error).__name__)
            read, message = None, "Something went wrong here. Try again."
        with self._change:
            job.read, job.message, job.asked = read, message, self._clock()
            job.state = "done" if read else "failed"
        log.info("read %s pages in %ss: %s", job.pages, round(time.monotonic() - begun), job.state)


def about(job: Job, place: int) -> dict[str, Any]:
    """What may be told about a document."""
    made: dict[str, Any] = {"id": job.id, "state": job.state}
    if job.state == "waiting":
        made["before"] = place
    elif job.state == "reading":
        made |= {"page": job.page, "pages": job.pages}
    elif job.state == "failed":
        made["message"] = job.message
    elif job.read:
        made["summary"] = job.read.document.summary()
    return made
