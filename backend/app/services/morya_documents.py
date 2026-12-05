from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from app.core.config import settings

MAROON = colors.HexColor("#742851")
ORANGE = colors.HexColor("#F58220")
CHARCOAL = colors.HexColor("#33343A")
LOCATION = "Sinhgad Road, Opposite Abhiruchi Mall, Pune - 411041"
PHONE = "7720941777 / 7720945777"
EMAIL = "moryamhcmf@gmail.com"
LOGO = Path(__file__).resolve().parents[3] / "frontend" / "src" / "assets" / "hospital" / "logo.png"


def paragraph(value, style="BodyText"):
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), getSampleStyleSheet()[style])


def _letterhead(canvas, document):
    width, height = document.pagesize
    left, right = 46, width - 46
    canvas.saveState()
    if getattr(document, "synthetic", False):
        canvas.saveState()
        canvas.translate(width / 2, height / 2)
        canvas.rotate(38)
        canvas.setFillColor(colors.HexColor("#f2e9ee"))
        canvas.setFont("Helvetica-Bold", 32)
        canvas.drawCentredString(0, 0, "DEMO / SYNTHETIC DATA")
        canvas.restoreState()
    x = left
    if LOGO.is_file():
        canvas.drawImage(str(LOGO), left, height - 93, width=79, height=63, preserveAspectRatio=True)
        x += 86
    canvas.setFillColor(MAROON)
    canvas.setFont("Helvetica-Bold", 21)
    canvas.drawString(x, height - 49, "MORYA")
    canvas.setFont("Helvetica-Bold", 13)
    canvas.drawString(x, height - 68, "MULTISPECIALITY HOSPITAL")
    canvas.setFillColor(CHARCOAL)
    canvas.setFont("Helvetica", 9)
    canvas.drawString(x, height - 84, LOCATION)
    canvas.setStrokeColor(ORANGE)
    canvas.setLineWidth(2)
    canvas.line(left, height - 105, right, height - 105)
    canvas.setStrokeColor(MAROON)
    canvas.line(left, 57, right, 57)
    canvas.setFillColor(ORANGE)
    canvas.rect(left, 56, 38, 3, fill=1, stroke=0)
    canvas.setFillColor(CHARCOAL)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(left, 43, f"Telephone {PHONE}  |  {EMAIL}")
    footer_address = settings.MORYA_LETTERHEAD_FOOTER_ADDRESS.strip()
    if footer_address:
        footer_style = getSampleStyleSheet()["Normal"]
        footer_style.fontSize = 8
        footer_style.leading = 9
        footer = Paragraph(escape(f"Footer address: {footer_address}"), footer_style)
        _, footer_height = footer.wrap(right - left - 65, 20)
        if footer_height <= 20:
            footer.drawOn(canvas, left, 37 - footer_height)
    canvas.drawRightString(right, 23, f"Page {document.page}")
    canvas.restoreState()


def render_morya(title, story, synthetic=False):
    output = BytesIO()
    document = SimpleDocTemplate(output, title=title, pagesize=A4,
                                 leftMargin=46, rightMargin=46, topMargin=119, bottomMargin=71)
    document.synthetic = synthetic
    document.build([paragraph(title, "Title"), Spacer(1, 8), *story],
                   onFirstPage=_letterhead, onLaterPages=_letterhead)
    return output.getvalue()


def report_response(title, filename, patient_name, patient_code, fields):
    story = [paragraph(f"Patient: {patient_name} ({patient_code})"), Spacer(1, 10)]
    for label, value in fields:
        if value is not None and value != "":
            story.extend([paragraph(label, "Heading3"), paragraph(value)])
    return Response(render_morya(title, story), media_type="application/pdf",
                    headers={"Cache-Control": "private, no-store",
                             "Content-Disposition": f'attachment; filename="{filename}.pdf"'})
