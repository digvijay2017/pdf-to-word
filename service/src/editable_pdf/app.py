"""The API: sign-in, limits and routes."""

import ipaddress
import logging
import secrets
import time
from collections import Counter, deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any

import anyio
import anyio.to_thread
from fastapi import FastAPI, Form, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartParser
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import Refused
from .jobs import Full, Jobs, Reads, about
from .settings import MEGABYTE, Settings
from .worker import Read, Reader
from .writers import Choice, Format, Paper, write
from .writers.text import write_html

log = logging.getLogger("editable")

#: Files that may arrive at the same time: each one is in memory.
ARRIVING = 6
UPLOAD_SECONDS = 60
#: Files written at the same time.
WRITING = 2
#: Room in a request for the settings and the form's own marks.
FORM_BYTES = 64 * 1024

GONE = "This document is not here any more. Choose the file again."
_LATE = b"late"


class HourlyLimit:
    """Counts in memory, so it holds for one process."""

    def __init__(self, per_hour: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._per_hour = per_hour
        self._clock = clock
        self._seen: dict[str, deque[float]] = {}

    def allow(self, address: str) -> bool:
        now = self._clock()
        for key, times in list(self._seen.items()):
            while times and times[0] <= now - 3600:
                times.popleft()
            if not times:
                del self._seen[key]
        times = self._seen.setdefault(address, deque())
        if len(times) >= self._per_hour:
            return False
        times.append(now)
        return True


def network(address: str) -> str:
    """One home or office has a whole IPv6 network, so that counts as one address."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else address


def _problem(status: int, message: str) -> JSONResponse:
    return JSONResponse({"message": message}, status, headers={"Cache-Control": "no-store"})


class Gate:
    """In front of every /v1 call: sign-in and limits, before anything is unpacked."""

    def __init__(self, app: ASGIApp, settings: Settings, hourly: HourlyLimit | None) -> None:
        self._app = app
        self._hourly = hourly
        self._max_bytes = settings.limits.max_bytes
        self._most = self._max_bytes + FORM_BYTES
        self._here: Counter[str] = Counter()
        token = settings.token.get_secret_value() if settings.mode == "private" and settings.token else None
        self._sign_in = f"Bearer {token}".encode() if token else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/v1/") or scope["method"] == "OPTIONS":
            return await self._app(scope, receive, send)
        if self._sign_in is not None:
            given = dict(scope["headers"]).get(b"authorization", b"")
            if not secrets.compare_digest(given, self._sign_in):
                return await _problem(401, "A valid token is needed")(scope, receive, send)
        if scope["method"] != "POST":
            return await self._app(scope, receive, send)

        length = dict(scope["headers"]).get(b"content-length", b"0")
        if not length.isdigit() or int(length) > self._most:
            return await self._too_large(scope, receive, send)
        address = network(scope["client"][0]) if scope.get("client") else ""
        refused = None
        if self._here.total() >= ARRIVING or (self._hourly and self._here[address] >= 2):
            refused = _problem(503, "All places are taken. Try again in a moment.")
        elif self._hourly and not self._hourly.allow(address):
            refused = _problem(429, "You have reached the limit for this hour. Try again later.")
        if refused:
            # A browser that is answered while it still sends shows a lost connection instead of the answer.
            await self._body(receive, keep=False)
            return await refused(scope, receive, send)

        self._here[address] += 1
        try:
            body = await self._body(receive)
            if body is None:
                return await self._too_large(scope, receive, send)
            if body is _LATE:
                return await _problem(422, "The file took too long to arrive")(scope, receive, send)
            await self._app(scope, _again(body, receive), send)
        finally:
            self._here[address] -= 1
            if not self._here[address]:
                del self._here[address]

    async def _too_large(self, scope: Scope, receive: Receive, send: Send) -> None:
        await _problem(422, f"Choose a file of up to {self._max_bytes // MEGABYTE} MB")(scope, receive, send)

    async def _body(self, receive: Receive, keep: bool = True) -> bytes | None:
        """The whole body in memory; None as soon as it is too large, _LATE when it does not come."""
        body, size = bytearray(), 0
        with anyio.move_on_after(UPLOAD_SECONDS):
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return b""
                piece = message.get("body", b"")
                size += len(piece)
                if size > self._most:
                    return None
                if keep:
                    body += piece
                if not message.get("more_body"):
                    return bytes(body)
        return _LATE


def _again(body: bytes, receive: Receive) -> Receive:
    """Hands on a body that was already read."""
    given = False

    async def once() -> Message:
        nonlocal given
        if given:
            return await receive()
        given = True
        return {"type": "http.request", "body": body, "more_body": False}

    return once


def create_app(settings: Settings, reader: Reads | None = None) -> FastAPI:
    limits = settings.limits
    jobs = Jobs(reader or Reader(settings.threads), limits.max_pages, limits.at_once)

    @asynccontextmanager
    async def life(_: FastAPI) -> AsyncIterator[None]:
        jobs.start()
        yield
        await anyio.to_thread.run_sync(jobs.stop)

    app = FastAPI(title="Editable", description="Turns a PDF into files that people can edit.", lifespan=life)
    # The web framework writes larger uploads to disk; documents must stay in memory.
    MultiPartParser.spool_max_size = max(MultiPartParser.spool_max_size, limits.max_bytes + FORM_BYTES)
    writing = anyio.CapacityLimiter(WRITING)

    app.add_middleware(Gate, settings=settings, hourly=HourlyLimit(limits.per_hour) if limits.per_hour else None)
    if settings.web_origin:
        app.add_middleware(CORSMiddleware, allow_origins=[settings.web_origin], allow_methods=["GET", "POST", "DELETE"])

    @app.exception_handler(Refused)
    async def refused(_: Request, error: Refused) -> Response:
        return _problem(422, str(error))

    @app.exception_handler(Full)
    async def full(_: Request, error: Full) -> Response:
        return _problem(503, str(error))

    @app.exception_handler(RequestValidationError)
    async def not_understood(_: Request, __: RequestValidationError) -> Response:
        return _problem(422, "The request was not understood. The README describes every call.")

    @app.exception_handler(HTTPException)
    async def other(_: Request, error: HTTPException) -> Response:
        # A form that cannot be read is the caller's mistake like any other.
        return _problem(422 if error.status_code == 400 else error.status_code, str(error.detail))

    @app.exception_handler(Exception)
    async def unexpected(_: Request, __: Exception) -> Response:
        return _problem(500, "Something went wrong here. Try again.")

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "ready": jobs.ready,
            "formats": ["docx", "xlsx", "md", "html", "pictures"],
            "limits": {"max_bytes": limits.max_bytes, "max_pages": limits.max_pages},
        }

    def finished(id: str) -> Read:
        job = jobs.get(id)
        if not job:
            raise HTTPException(404, GONE)
        if not job.read:
            raise HTTPException(409, job.message or "This document is not ready yet")
        return job.read

    def answer(body: bytes | str, kind: str, more: dict[str, str] | None = None) -> Response:
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"} | (more or {})
        return Response(body, media_type=kind, headers=headers)

    @app.post("/v1/documents", status_code=202)
    async def add(request: Request, file: UploadFile, pages: Annotated[str, Form(max_length=200)] = "") -> Any:
        """Put a PDF, or a JPG or PNG of a page, in the line. `pages` is for example "1-3, 7"."""
        data = await file.read()
        if len(data) > limits.max_bytes:
            raise Refused(f"Choose a file of up to {limits.max_bytes // MEGABYTE} MB")
        job = jobs.add(data, pages, network(request.client.host) if request.client else "")
        return about(job, jobs.place(job))

    @app.get("/v1/documents/{id}")
    async def state(id: str, response: Response) -> Any:
        """waiting, reading, done or failed. Ask every one or two seconds."""
        job = jobs.get(id)
        if not job:
            raise HTTPException(404, GONE)
        response.headers["Cache-Control"] = "no-store"
        return about(job, jobs.place(job))

    @app.delete("/v1/documents/{id}", status_code=204)
    async def remove(id: str) -> None:
        jobs.remove(id)

    @app.get("/v1/documents/{id}/file", response_class=Response)
    async def file(id: str, format: Format = "docx", pictures: bool = True, paper: Paper = "a4") -> Response:
        """The document in one of the formats."""
        read = finished(id)
        made = await anyio.to_thread.run_sync(write, read.document, format, Choice(pictures, paper), limiter=writing)
        name = f'attachment; filename="document.{made.ending}"'
        return answer(made.body, made.media_type, {"Content-Disposition": name})

    def page_of(read: Read, number: int) -> int:
        if not 1 <= number <= len(read.previews):
            raise HTTPException(404, "There is no such page")
        return number

    @app.get("/v1/documents/{id}/pages/{number}/original", response_class=Response)
    async def original(id: str, number: int) -> Response:
        """A picture of the page as it was sent."""
        read = finished(id)
        return answer(read.previews[page_of(read, number) - 1], "image/jpeg")

    @app.get("/v1/documents/{id}/pages/{number}/result", response_class=Response)
    async def result(id: str, number: int, pictures: bool = True) -> Response:
        """What was found on the page, to look at."""
        read = finished(id)
        html = await anyio.to_thread.run_sync(write_html, read.document, pictures, page_of(read, number))
        # Shown by itself, it can load and run nothing.
        return answer(html, "text/html; charset=utf-8", {
            "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox"
        })  # fmt: skip

    return app
