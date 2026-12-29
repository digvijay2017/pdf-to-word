import io
import threading
import time
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from editable_pdf import jobs as jobs_module
from editable_pdf.app import HourlyLimit, create_app, network
from editable_pdf.blocks import Cell, Document, Heading, Paragraph, Picture, Table
from editable_pdf.errors import Refused
from editable_pdf.jobs import Full, Jobs
from editable_pdf.settings import Settings
from editable_pdf.worker import Broken, Read


class Pretend:
    """Reads nothing. A document waits for `go` when it says "wait"."""

    def __init__(self) -> None:
        self.ready = False
        self.go = threading.Event()
        self.begun = threading.Event()
        self.asked: list[tuple[bytes, str, int]] = []

    def start(self) -> None:
        self.ready = True

    def stop(self) -> None:
        self.go.set()

    def read(self, data: bytes, wanted: str, max_pages: int, progress: Callable[[int, int], None]) -> Read:
        self.asked.append((data, wanted, max_pages))
        progress(1, 2)
        self.begun.set()
        if data == b"wait":
            self.go.wait(10)
        if data == b"refuse":
            raise Refused("This PDF is damaged")
        if data in (b"break", b"slow"):
            raise Broken("too slow" if data == b"slow" else "secret words")
        png = io.BytesIO()
        Image.new("RGB", (4, 4)).save(png, "PNG")
        table = Table(1, 2, [Cell(0, 0, "Tools"), Cell(0, 1, "7")], 2)
        return Read(Document(2, [Heading("Costs", 1, 1), Picture(png.getvalue(), 1, 1), table]), [b"one", b"two"])


@pytest.fixture
def reader() -> Pretend:
    return Pretend()


@pytest.fixture
def client(reader: Pretend) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(mode="public"), reader)) as client:
        yield client


def send(client: TestClient, data: bytes = b"good", **fields: str) -> dict[str, str]:
    answer = client.post("/v1/documents", files={"file": ("private name.pdf", data)}, data=fields)
    assert answer.status_code == 202, answer.text
    made: dict[str, str] = answer.json()
    return made


def wait(client: TestClient, id: str) -> dict[str, object]:
    for _ in range(200):
        job: dict[str, object] = client.get(f"/v1/documents/{id}").json()
        if job["state"] in ("done", "failed"):
            return job
        time.sleep(0.01)
    raise AssertionError("not ready")


def test_from_a_file_to_every_format(client: TestClient, reader: Pretend) -> None:
    id = send(client, pages="1-2")["id"]
    assert wait(client, id)["summary"] == {"pages": 2, "headings": 1, "tables": 1, "pictures": 1, "words": 3}
    assert reader.asked == [(b"good", "1-2", 20)]
    starts = {"docx": b"PK", "xlsx": b"PK", "md": b"PK", "html": b"<!doctype html>", "pictures": b"PK"}
    for format, start in starts.items():
        answer = client.get(f"/v1/documents/{id}/file", params={"format": format})
        assert answer.status_code == 200 and answer.content.startswith(start)
        assert answer.headers["cache-control"] == "no-store"
    plain = client.get(f"/v1/documents/{id}/file?format=md&pictures=false")
    assert plain.text.startswith("# Costs") and 'filename="document.md"' in plain.headers["content-disposition"]


def test_the_pages_to_compare(client: TestClient) -> None:
    id = send(client)["id"]
    wait(client, id)
    assert client.get(f"/v1/documents/{id}/pages/2/original").content == b"two"
    result = client.get(f"/v1/documents/{id}/pages/2/result")
    assert "Tools" in result.text and "sandbox" in result.headers["content-security-policy"]
    assert client.get(f"/v1/documents/{id}/pages/3/original").status_code == 404
    assert client.get(f"/v1/documents/{id}/pages/0/result").status_code == 404


def test_the_line(client: TestClient, reader: Pretend) -> None:
    first = send(client, b"wait")["id"]
    reader.begun.wait(5)
    assert client.get(f"/v1/documents/{first}").json() == {"id": first, "state": "reading", "page": 1, "pages": 2}
    assert client.get(f"/v1/documents/{first}/file").status_code == 409
    second = send(client)
    assert second["state"] == "waiting" and second["before"] == 1
    full = client.post("/v1/documents", files={"file": ("x", b"good")})
    assert full.status_code == 503 and "2 documents" in full.json()["message"]
    reader.go.set()
    assert wait(client, second["id"])["state"] == "done"


@pytest.mark.parametrize(
    ("data", "message"),
    [(b"refuse", "This PDF is damaged"), (b"break", "could not be read"), (b"slow", "Choose fewer pages")],
)
def test_a_document_that_cannot_be_read(client: TestClient, data: bytes, message: str) -> None:
    job = wait(client, send(client, data)["id"])
    assert job["state"] == "failed" and message in str(job["message"])


def test_deleting(client: TestClient) -> None:
    id = send(client)["id"]
    wait(client, id)
    assert client.delete(f"/v1/documents/{id}").status_code == 204
    assert client.get(f"/v1/documents/{id}").status_code == 404
    assert client.get(f"/v1/documents/{id}/file").status_code == 404


def test_what_cannot_be_sent(client: TestClient) -> None:
    large = client.post("/v1/documents", files={"file": ("x", b"a" * (11 * 1024 * 1024))})
    assert large.status_code == 422 and "10 MB" in large.json()["message"]
    assert client.post("/v1/documents").status_code == 422
    assert client.get("/v1/documents/x/file?format=exe").status_code == 422


def test_an_hour_has_a_limit(client: TestClient) -> None:
    for _ in range(20):
        wait(client, send(client, b"refuse")["id"])
    assert client.post("/v1/documents", files={"file": ("x", b"good")}).status_code == 429


def test_the_limit_ends_after_an_hour() -> None:
    now = [0.0]
    limit = HourlyLimit(1, lambda: now[0])
    assert limit.allow("a") and not limit.allow("a") and limit.allow("b")
    now[0] = 3601
    assert limit.allow("a")


def test_one_home_is_one_address() -> None:
    assert network("2001:db8::1") == network("2001:db8::2") != network("2001:db8:0:1::1")


def test_private_mode(reader: Pretend) -> None:
    with pytest.raises(ValueError, match="EDITABLE_TOKEN"):
        Settings(mode="private")
    with TestClient(create_app(Settings(token=" long token\n"), reader)) as client:  # type: ignore[arg-type]
        assert client.get("/health").json()["limits"]["max_pages"] == 100
        assert client.get("/v1/documents/x").status_code == 401
        assert client.get("/v1/documents/x", headers={"authorization": "Bearer long token"}).status_code == 404


def test_logs_hold_nothing_private(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO", "editable")
    id = send(client)["id"]
    wait(client, id)
    written = "\n".join(r.getMessage() for r in caplog.records if r.name == "editable")
    assert "read 2 pages" in written and "private name" not in written and id not in written


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_old_documents_are_forgotten(reader: Pretend) -> None:
    clock = Clock()
    jobs = Jobs(reader, 20, None, clock)  # not started, so that everything waits
    left, stayed = jobs.add(b"a", "", "x"), jobs.add(b"b", "", "x")
    clock.now = 170
    assert jobs.get(stayed.id)
    clock.now = 200
    assert jobs.get(left.id) is None and jobs.get(stayed.id)
    stayed.state = "done"
    clock.now += 14 * 60
    assert jobs.get(stayed.id)
    clock.now += 16 * 60
    assert jobs.get(stayed.id) is None


def test_the_line_has_an_end(reader: Pretend) -> None:
    jobs = Jobs(reader, 20, None)
    for _ in range(jobs_module.MOST_WAITING):
        jobs.add(b"a", "", "x")
    with pytest.raises(Full, match="Many people"):
        jobs.add(b"a", "", "y")


def test_memory_has_an_end(reader: Pretend, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs_module, "MOST_BYTES", 10)
    jobs = Jobs(reader, 20, None)
    made = [jobs.add(b"a", "", "x") for _ in range(3)]
    for job in made:
        job.state, job.read = "done", Read(Document(1, [Paragraph("a", 1)]), [b"123456"])
    assert [bool(jobs.get(job.id)) for job in made] == [False, False, True]
