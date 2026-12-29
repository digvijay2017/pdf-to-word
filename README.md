# Editable

Turns a PDF, or a photo of a page, into something you can change: Word, Excel, Markdown or a web page, with real headings
and real tables. A website and an API that run on your own computer or server, without a graphics card, an account or a
paid service.

![The page as it was on the left, and what was found on it on the right](docs/pictures/compare.png)

| Choose a file | Take it with you |
| --- | --- |
| ![The start page: a headline that can be changed, a place to drop a PDF, and four samples](docs/pictures/start-computer.png) | ![The result: five formats to choose from](docs/pictures/result-computer.png) |

- **Five formats from one reading:** Word, Excel with every table on its own sheet, Markdown, one HTML file, or a ZIP file
  with all pictures and graphs.
- **Real structure:** headings with levels, lists, tables with merged cells, and pictures. Not a page full of text boxes.
- **Scans too:** a page without text is read with character recognition, also from a JPG or PNG.
- **Compare before you download:** every page beside what was found on it.
- **Private:** documents stay in memory, are never written to a log, and are deleted when you leave. With Docker, the part
  that reads them has no way to the internet.

## Quick start

You need [Docker](https://docs.docker.com/engine/install/) with Compose, about 4 GB of free memory and 5 GB of disk space.

```bash
git clone https://github.com/digvijay2017/pdf-to-word.git
cd pdf-to-word
docker compose up --build
```

Open <http://localhost:8091>. The first start takes some minutes, because Docker downloads the libraries and the models.
To change the code, see [Set it up for development](#set-it-up-for-development).

| To | Command |
| --- | --- |
| run it in the background | `docker compose up --build -d` |
| see what it does | `docker compose logs -f` |
| stop it | `docker compose down` |

## What it does to a document

[Docling](https://github.com/docling-project/docling) finds the parts of a page: headings, text, lists, tables and
pictures. This project makes files from them, and puts right what a model that looks at words leaves out:

| Problem | What happens here |
| --- | --- |
| A form is read as loose words, and its empty boxes are gone | The lines on the page are found, and the boxes become a table again |
| A column or row without any words is dropped | It comes back where lines were drawn for it |
| A merged cell becomes one filled and one empty cell | Without a line between them they are one cell |
| A table over three pages becomes three tables | It is one table, and its head comes once |
| A large table of small numbers without lines gets joined rows and columns, and takes most of a minute | Where a PDF has text of its own, rows and columns come from where every word stands; the table model is not asked |
| A table with fifteen columns does not fit in Word | It gets smaller text, or a page on its side |
| The second numbered list in Word starts at 4 | Every list counts from 1 |
| `=1+1` in a PDF becomes a formula in Excel | It stays text; `1,120` becomes a number, and `007` does not |

The lines are found in the picture of the page, so this also works for a scan that is not quite straight.

```mermaid
flowchart LR
    Browser --> Caddy[Caddy: website and HTTPS]
    Caddy --> API[API: limits and waiting line]
    subgraph Without internet
        API <--> Reader[Second program: Docling and table repair]
        API --> Writers[Word, Excel, Markdown, HTML, ZIP]
    end
```

The document is read once and kept as a short list of parts ([`blocks.py`](service/src/editable_pdf/blocks.py)). Every
format is written from that list, so another format costs no second reading. Reading happens in a second program, because
a PDF from a stranger can be made to run for ever: that program is stopped after a time limit and started again, while the
API goes on answering.

## How good it is

Measured on a laptop without a graphics card (Intel i7-1260P, 16 GB), with the four samples of the website. The tests
compare every cell with what the samples were made from.

| Sample | What was checked | Result |
| --- | --- | --- |
| Report, 3 pages | Headings and their levels, a list, a table with merged cells, a table of 45 rows over 3 pages | all right |
| Graphs | Two drawn graphs become pictures | all right |
| Form | Five fields with their empty boxes | all right |
| Scan, turned and noisy | Heading and table | all right; one space was missing in the text |
| Real statistics bulletin, 43 pages, 22 tables with up to 16 columns | Whether every row of numbers in the PDF is a row in Word | about 1,060 of 1,108 lines the same; most others are names of columns, or text with numbers in it |

In Docker, a page takes about 2 to 8 seconds: a form 2, a scan 7, and the report with its large table 22 to 25 for three pages.
The program uses 1.2 to 1.5 GB of memory.

These samples are clean and were made for this project. Expect more mistakes with real documents, above all with bad
scans, tables without lines and unusual layouts.

**What it does not do**

- It does not copy the look: fonts, colours and columns side by side are lost. The result is a clean document to work on.
- A graph stays a picture. Its numbers are not in the PDF.
- Formulas and handwriting are not read well.
- Scans were tested in English only.
- It does not open PDFs that need a password.
- Notes at the top and bottom of every page, such as page numbers, are left out on purpose.

## The API

`http://localhost:8091` with Docker. Send a document, ask until it is ready, and take it in as many formats as you like.

| Call | What it does |
| --- | --- |
| `POST /v1/documents` | Puts a `file` in the line. `pages` is optional, for example `1-3, 7` |
| `GET /v1/documents/{id}` | `waiting` (with `before`), `reading` (with `page` and `pages`), `done` (with `summary`) or `failed` (with `message`) |
| `GET /v1/documents/{id}/file` | The file. `format`: `docx`, `xlsx`, `md`, `html` or `pictures`; `pictures`: `true` or `false`; `paper`: `a4` or `letter` |
| `GET /v1/documents/{id}/pages/{n}/original` | A picture of a page as it was sent |
| `GET /v1/documents/{id}/pages/{n}/result` | What was found on it, as HTML |
| `DELETE /v1/documents/{id}` | Deletes it now |
| `GET /health` | Whether the models are loaded, and the limits |

```bash
curl -F file=@report.pdf -F pages=1-3 http://localhost:8091/v1/documents
# {"id":"kq3…","state":"waiting","before":0}
curl http://localhost:8091/v1/documents/kq3…
# {"id":"kq3…","state":"done","summary":{"pages":3,"headings":7,"tables":2,"pictures":1,"words":356}}
curl -o report.xlsx "http://localhost:8091/v1/documents/kq3…/file?format=xlsx"
```

A problem is answered as `{"message": "…"}` in words that can be shown to a person: 422 for a file that cannot be used,
404 when the document was deleted, 409 when it is not ready, 429 and 503 when there are too many.

### For another application

`compose.private.yml` starts only the API, on this computer, with larger limits and a token:

```bash
EDITABLE_TOKEN=choose-a-long-one docker compose -f compose.private.yml up --build -d
curl -H "Authorization: Bearer choose-a-long-one" -F file=@report.pdf http://127.0.0.1:8101/v1/documents
```

## Limits and settings

| | Website | Private |
| --- | --- | --- |
| Largest file | 10 MB | 40 MB |
| Pages | 20 | 100 |
| Documents for each address | 20 an hour, 2 in the line | no limit |

One document is read at a time and ten can wait. A finished one is deleted 15 minutes after it was last used.

| Setting | What it is for | Without it |
| --- | --- | --- |
| `HTTP_PORT`, `HTTPS_PORT` | Other ports for the website | 8091, 8454 |
| `SITE_ADDRESS` | A name such as `editable.example.com`; HTTPS then works by itself (with ports 80 and 443) | no HTTPS |
| `SOURCE_URL` | A link to the source at the top of the website | no link |
| `MEMORY` | The most memory for the service | `4g` |
| `THREADS` | Processors for reading. More than 4 made scans slower | half of them, at most 4 |
| `EDITABLE_TOKEN`, `EDITABLE_PORT` | Private mode | needed; 8101 |

## Set it up for development

With Docker, as above, you need nothing else. To change the code, run the two parts yourself: the service (Python) and the
website (Next.js).

**1. Install the tools**

| Tool | Version | How |
| --- | --- | --- |
| [Git](https://git-scm.com/downloads) | any | |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | a recent one | It installs Python 3.12 by itself |
| [Node.js](https://nodejs.org/en/download) | 24 | |
| [pnpm](https://pnpm.io/installation) | 10 | `npm install -g pnpm@10` |
| [Google Chrome](https://www.google.com/chrome/) | any | Only for the browser tests |

**2. Get the code and the libraries**

```bash
git clone https://github.com/digvijay2017/pdf-to-word.git
cd pdf-to-word/service
uv sync
uv run python -m scripts.get_models
cd ../web
pnpm install
```

`get_models` downloads about 380 MB, once, to the Hugging Face folder of your user (`~/.cache/huggingface`). Set `HF_HOME`
to keep the models somewhere else.

**3. Start the service**, in the folder `service`

Mac and Linux:

```bash
export EDITABLE_MODE=public EDITABLE_WEB_ORIGIN=http://localhost:3200
uv run uvicorn --factory editable_pdf.main:app --port 8200
```

Windows PowerShell:

```powershell
$env:EDITABLE_MODE = "public"
$env:EDITABLE_WEB_ORIGIN = "http://localhost:3200"
uv run uvicorn --factory editable_pdf.main:app --port 8200
```

It is ready when <http://127.0.0.1:8200/health> says `"ready":true`. Loading the models takes up to a minute. After a change
in the Python code, stop it with Ctrl+C and start it again.

**4. Start the website**, in a second window, in the folder `web`

```bash
pnpm dev
```

Open <http://localhost:3200> and choose one of the samples. Changes in the website show at once. It looks for the service at
the address in [`web/.env.development`](web/.env.development).

### If something does not work

| What you see | What to do |
| --- | --- |
| `EDITABLE_TOKEN is needed in private mode` | `EDITABLE_MODE=public` is not set in this window |
| The website opens, but cannot reach the service | Look at `/health` first. Then open the website as `localhost:3200`, not `127.0.0.1:3200`: the service only answers the address in `EDITABLE_WEB_ORIGIN` |
| "You have reached the limit for this hour" | Public mode takes 20 documents an hour. Start the service again to count from 0 |
| A port is in use | Service: another `--port`, and the same in `web/.env.development`. Website: `pnpm exec next dev --port 3300`, and the same in `EDITABLE_WEB_ORIGIN`. Docker: `HTTP_PORT` and `HTTPS_PORT` |
| The service stops while reading, or is very slow | It needs about 1.5 GB of free memory |
| Git shows `web/next-env.d.ts` as changed | `pnpm dev` writes it. Leave it out of your commit |

### Before you send a change

| Check | In `service` | In `web` |
| --- | --- | --- |
| Style | `uv run ruff check` and `uv run ruff format --check` | `pnpm lint` |
| Types | `uv run mypy` | `pnpm typecheck` |
| Tests, quick | `uv run pytest -m "not models"` | `pnpm test` |
| All tests, with the real models (one to three minutes) | `uv run pytest` | |
| Everything together in a browser | | `pnpm build:e2e`, then `pnpm e2e` |
| Licences, after adding a package | `uv run python -m scripts.check_licences` | |

GitHub runs the same checks for every pull request, and starts the Docker version too.

The samples are made by `uv run python -m scripts.make_samples`, and the pictures above by `pnpm e2e` with `PICTURES=1` set.

### Where to find things

| Where | What |
| --- | --- |
| `service/src/editable_pdf/reading.py` | From Docling to a list of parts |
| `service/src/editable_pdf/tables.py` | Lines, forms, merged cells and tables over pages |
| `service/src/editable_pdf/text_tables.py`, `table_model.py` | Tables of numbers from where the words stand |
| `service/src/editable_pdf/writers/` | One file for each format |
| `service/src/editable_pdf/jobs.py`, `worker.py` | The waiting line and the second program |
| `web/src/features/` | The three steps of the website |

## Licence

[Apache-2.0](LICENSE). The licences of everything it uses are in [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES). The models
have their own: layout (Docling Heron, Apache-2.0), tables (TableFormer, CDLA-Permissive-2.0) and character recognition
(PP-OCR, Apache-2.0). The typeface Schibsted Grotesk has the SIL Open Font License.
