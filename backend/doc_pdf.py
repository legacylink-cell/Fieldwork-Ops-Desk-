import io
from typing import Optional

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, Flowable
from xml.sax.saxutils import escape

INK = colors.HexColor("#141312")
MUTED = colors.HexColor("#5C564E")
RULE = colors.HexColor("#D9D1C2")
S = {
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK),
    "muted": ParagraphStyle("muted", fontName="Helvetica", fontSize=8.5, leading=12, textColor=MUTED),
    "right": ParagraphStyle("right", fontName="Helvetica", fontSize=8.5, leading=12, textColor=MUTED, alignment=TA_RIGHT),
    "biz": ParagraphStyle("biz", fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=INK, alignment=TA_RIGHT),
    "title": ParagraphStyle("title", fontName="Times-Roman", fontSize=26, leading=30, textColor=INK),
    "label": ParagraphStyle("label", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=MUTED),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=12, textColor=INK),
    "cellr": ParagraphStyle("cellr", fontName="Helvetica", fontSize=9, leading=12, textColor=INK, alignment=TA_RIGHT),
    "tot": ParagraphStyle("tot", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=INK, alignment=TA_RIGHT),
}
MAX_W, MAX_H = 1.9 * inch, 0.75 * inch


def P(text: str, style: str = "body") -> Paragraph:
    return Paragraph(escape(text or "").replace("\n", "<br/>"), S[style])


class _Drawing(Flowable):
    def __init__(self, drawing, w, h):
        super().__init__()
        self.d, self.width, self.height = drawing, w, h

    def draw(self):
        from reportlab.graphics import renderPDF
        renderPDF.draw(self.d, self.canv, 0, 0)


def logo_flowable(logo: Optional[tuple]):
    """Scale the logo inside a box, keeping its aspect ratio."""
    if not logo:
        return None
    data, _, ext = logo
    try:
        if ext == "svg":
            from svglib.svglib import svg2rlg
            d = svg2rlg(io.BytesIO(data))
            if not d or not d.width or not d.height:
                return None
            k = min(MAX_W / d.width, MAX_H / d.height)
            d.width, d.height = d.width * k, d.height * k
            d.scale(k, k)
            return _Drawing(d, d.width, d.height)
        w, h = PILImage.open(io.BytesIO(data)).size
        k = min(MAX_W / w, MAX_H / h)
        img = Image(io.BytesIO(data), width=w * k, height=h * k)
        img.hAlign = "LEFT"
        return img
    except Exception:
        return None


def branded_doc(prof, logo, title: str, meta: list, party_label: str, party: list, body: list) -> bytes:
    """Shared branded page: header (logo + business), title, meta, recipient block, then body flowables."""
    buf = io.BytesIO()
    brand = colors.HexColor(prof.brand_color)
    doc = SimpleDocTemplate(buf, pagesize=LETTER, leftMargin=0.8 * inch, rightMargin=0.8 * inch, topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                            title=title, author=prof.business_name)
    contact = [P(prof.business_name, "biz")] + [P(x, "right") for x in (prof.address, prof.phone, prof.email) if x]
    head = Table([[logo_flowable(logo) or P(prof.business_name, "title"), contact]], colWidths=[3.4 * inch, 3.5 * inch])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                              ("LINEBELOW", (0, 0), (-1, 0), 2, brand), ("BOTTOMPADDING", (0, 0), (-1, 0), 12)]))
    metas = Table([[P(k.upper(), "label") for k, _ in meta], [P(v) for _, v in meta]], hAlign="LEFT")
    metas.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 18)]))
    story = [head, Spacer(1, 20), P(title, "title"), Spacer(1, 10), metas, Spacer(1, 16), P(party_label.upper(), "label")]
    story += [P(x) for x in party if x] + [Spacer(1, 18)] + body

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(0.8 * inch, 0.45 * inch, f"{prof.business_name}  ·  Page {canvas.getPageNumber()}")
        canvas.drawRightString(LETTER[0] - 0.8 * inch, 0.45 * inch, "Sent with Fieldwork")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def quote_pdf(q: dict, prof, logo, fmt) -> bytes:
    rows = [[P("ITEM", "label"), P("QTY", "label"), P("UNIT PRICE", "label"), P("AMOUNT", "label")]]
    for ln in q["lines"]:
        name = ln["name"] + (f"\n{ln['description']}" if ln.get("description") else "")
        qty = f"{ln['qty']:g}" + (f" {ln['unit']}" if ln.get("unit") else "")
        rows.append([P(name, "cell"), P(qty, "cellr"), P(fmt(ln["unit_price"]), "cellr"), P(fmt(ln["total"]), "cellr")])
    table = Table(rows, colWidths=[3.6 * inch, 0.9 * inch, 1.2 * inch, 1.2 * inch], repeatRows=1)
    table.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 1, INK), ("LINEBELOW", (0, 1), (-1, -1), 0.5, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 6),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    tots = [[P("Subtotal", "cellr"), P(fmt(q["subtotal"]), "cellr")], [P(f"Tax ({q['tax_rate']:g}%)", "cellr"), P(fmt(q["tax"]), "cellr")],
            [P("Total", "tot"), P(fmt(q["total"]), "tot")]]
    tt = Table(tots, colWidths=[1.5 * inch, 1.2 * inch], hAlign="RIGHT")
    tt.setStyle(TableStyle([("LINEABOVE", (0, 2), (-1, 2), 1, INK), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 5)]))
    body = [table, Spacer(1, 10), tt]
    if q.get("job"):
        body += [Spacer(1, 18), P("THE JOB", "label"), P(q["job"])]
    if q.get("terms"):
        body += [Spacer(1, 14), P("TERMS", "label"), P(q["terms"], "muted")]
    c = q["customer"]
    meta = [("Quote", q["number"]), ("Date", q["created_at"][:10]), ("Valid until", q["valid_until"])]
    return branded_doc(prof, logo, f"Quote {q['number']}", meta, "Prepared for", [c.get("name"), c.get("email"), c.get("phone"), c.get("address")], body)
