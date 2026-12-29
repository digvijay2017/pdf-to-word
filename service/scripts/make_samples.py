"""Makes the PDFs in web/public/samples/, for the website and the tests. Everything in them is invented.

Run in service/: uv run python -m scripts.make_samples
"""

import io
import random
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageFilter
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import ListFlowable, Paragraph, SimpleDocTemplate, Spacer, Table

FOLDER = Path(__file__).resolve().parents[2] / "web/public/samples"
GREEN = colors.HexColor("#2f6b4f")
STYLES = getSampleStyleSheet()
TITLE = ParagraphStyle("T", parent=STYLES["Title"], alignment=0, fontSize=24, leading=30, textColor=GREEN)
H1 = ParagraphStyle("H1", parent=STYLES["Heading1"], fontSize=16, leading=20, textColor=GREEN)
H2 = ParagraphStyle("H2", parent=STYLES["Heading2"], fontSize=12.5, leading=16)
BODY = ParagraphStyle("B", parent=STYLES["BodyText"], fontSize=10.5, leading=15)
LINES = [("GRID", (0, 0), (-1, -1), 0.7, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 10)]
HEAD = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dcebe2")), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]

#: What the tests expect to find again.
COSTS = [
    ["Area", "Spring", "", "Autumn", ""],
    ["", "Plan", "Spent", "Plan", "Spent"],
    ["Seeds", "420", "398", "260", "271"],
    ["Tools", "950", "1,120", "300", "285"],
    ["Water", "610", "640", "480", "455"],
]
PLOTS = [["Plot", "Gardener", "Crop", "Harvest (kg)"]] + [
    [
        str(n),
        random.Random(n).choice(["A. Moreno", "B. Lindqvist", "C. Okafor", "D. Haas", "E. Tanaka"]),
        random.Random(n * 7).choice(["Tomatoes", "Potatoes", "Beans", "Carrots", "Onions"]),
        str(random.Random(n * 13).randint(8, 64)),
    ]
    for n in range(1, 46)
]
FIELDS = ["First name", "Last name", "Telephone", "Plot number", "Start date"]


def _bars() -> Drawing:
    drawing = Drawing(400, 190)
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 40, 25, 340, 130
    chart.data = [[210, 340, 520, 610, 390]]
    chart.categoryAxis.categoryNames = ["May", "June", "July", "August", "September"]
    chart.valueAxis.valueMin = 0
    chart.bars[0].fillColor = GREEN
    drawing.add(chart)
    drawing.add(String(40, 172, "Harvest in kilograms", fontName="Helvetica-Bold", fontSize=11))
    return drawing


def _lines() -> Drawing:
    drawing = Drawing(400, 190)
    chart = LinePlot()
    chart.x, chart.y, chart.width, chart.height = 40, 25, 340, 130
    chart.data = [[(1, 12), (2, 15), (3, 21), (4, 26), (5, 31)], [(1, 18), (2, 17), (3, 19), (4, 24), (5, 22)]]
    chart.lines[0].strokeColor, chart.lines[1].strokeColor = GREEN, colors.HexColor("#c4572e")
    drawing.add(chart)
    drawing.add(String(40, 172, "Volunteers by year, Saturday and Sunday", fontName="Helvetica-Bold", fontSize=11))
    return drawing


def _save(name: str, story: list[object]) -> None:
    def footer(canvas: object, page: object) -> None:
        canvas.setFont("Helvetica", 8)  # type: ignore[attr-defined]
        canvas.drawCentredString(A4[0] / 2, 1.1 * cm, f"Harbour Lane Garden, page {page.page}")  # type: ignore[attr-defined]

    document = SimpleDocTemplate(
        str(FOLDER / f"{name}.pdf"), pagesize=A4, title=name.capitalize(), author="Harbour Lane Garden",
        leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2 * cm, bottomMargin=2 * cm, invariant=1,
    )  # fmt: skip
    document.build(story, onFirstPage=footer, onLaterPages=footer)


def report() -> None:
    costs = Table(COSTS, colWidths=[3.4 * cm] + [3.1 * cm] * 4)
    costs.setStyle([*LINES, *HEAD, ("SPAN", (1, 0), (2, 0)), ("SPAN", (3, 0), (4, 0)), ("SPAN", (0, 0), (0, 1))])
    plots = Table(PLOTS, colWidths=[2 * cm, 5 * cm, 4.5 * cm, 4 * cm], repeatRows=1)
    plots.setStyle([*LINES, *HEAD])
    points = ["A second water tank", "Twelve new raised beds", "A shed that does not leak"]
    _save("report", [
        Paragraph("Harbour Lane Garden: the year in numbers", TITLE),
        Paragraph("What we did", H1),
        Paragraph("Forty-five families shared the garden this year, eleven more than last year. The wet spring slowed the "
                  "first sowing, but August brought the largest harvest since the garden opened.", BODY),
        Paragraph("New this year", H2),
        ListFlowable([Paragraph(p, BODY) for p in points], bulletType="bullet", leftIndent=14),
        Spacer(1, 8), _bars(),
        Paragraph("What it cost", H1),
        Paragraph("All amounts are in euros. Tools cost more than planned because two wheelbarrows were replaced.", BODY),
        Spacer(1, 6), costs, Spacer(1, 10),
        Paragraph("Harvest of every plot", H1), plots, Spacer(1, 10),
        Paragraph("Next year", H1),
        Paragraph("We hope to open the north corner in April. If you would like to help, come to the meeting in March.", BODY),
    ])  # fmt: skip


def graphs() -> None:
    _save("graphs", [
        Paragraph("Two graphs", TITLE),
        Paragraph("The harvest grew every month until August and fell when the nights became cold.", BODY), _bars(),
        Paragraph("Volunteers", H1),
        Paragraph("Saturday has become the busiest day. Sunday has hardly changed in five years.", BODY), _lines(),
    ])  # fmt: skip


def form() -> None:
    fields = Table([[f, ""] for f in FIELDS], colWidths=[5 * cm, 11 * cm], rowHeights=[0.9 * cm] * len(FIELDS))
    fields.setStyle([*LINES, ("VALIGN", (0, 0), (-1, -1), "MIDDLE")])
    _save("form", [
        Paragraph("Apply for a garden plot", TITLE),
        Paragraph("Fill in every field and give the form to the garden office.", BODY),
        Spacer(1, 10), fields, Spacer(1, 16),
        Paragraph("Signature: ______________________________ Date: ________________", BODY),
    ])  # fmt: skip


def scan() -> None:
    """The first page of the letter as a scanner gives it: a little turned, grey and noisy, without any text inside."""
    table = Table([["Day", "Morning", "Evening"], ["Monday", "Closed", "17 to 20"], ["Wednesday", "9 to 12", "17 to 20"],
                   ["Saturday", "8 to 14", "Closed"]], colWidths=[4 * cm] * 3)  # fmt: skip
    table.setStyle(LINES)
    _save("scan", [
        Paragraph("Opening hours from April", H1),
        Paragraph("Dear gardeners, the days are getting longer, so the gate will stay open longer too. Please close the "
                  "water tap when you leave.", BODY),
        Spacer(1, 8), table, Spacer(1, 10),
        Paragraph("The office is closed during the first week of May.", BODY),
    ])  # fmt: skip
    path = FOLDER / "scan.pdf"
    document = pdfium.PdfDocument(path.read_bytes())
    page = document[0].render(scale=200 / 72).to_pil().convert("L")
    page = page.rotate(0.6, resample=Image.Resampling.BICUBIC, fillcolor=255).filter(ImageFilter.GaussianBlur(0.6))
    noise = np.random.default_rng(1).normal(0, 6, (page.height, page.width))
    grey = np.clip(np.asarray(page, float) * 0.93 + noise, 0, 255).astype("uint8")
    made = io.BytesIO()
    Image.fromarray(grey).save(made, "PDF", resolution=200, quality=70)
    path.write_bytes(made.getvalue())
    Image.fromarray(grey).save(FOLDER / "scan.jpg", quality=70)


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    for make in (report, graphs, form, scan):
        make()
        path = FOLDER / f"{make.__name__}.pdf"
        small = pdfium.PdfDocument(path.read_bytes())[0].render(scale=0.6).to_pil().convert("RGB")
        small.save(path.with_suffix(".webp"), quality=82)


if __name__ == "__main__":
    main()
