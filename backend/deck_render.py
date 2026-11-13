"""Pitch deck slides: one layout spec, rendered to an editable PPTX (python-pptx) and a PDF (reportlab, real brand fonts)."""
import io
from datetime import date

from deck_math import PROBLEMS, CONNECTS, money, hours
from tool_catalog import DFY_ANALOGY, DFY_STEPS

W, H = 13.333, 7.5
PAPER, SHEET, INK, INK2, INK3, RULE, VERM = "F3EDE3", "FBF8F3", "141312", "5C564E", "9A938A", "D9D1C5", "E5462A"
SITE, PHONE, EMAIL = "fieldworkopsdesk.com", "(908) 300-7491", "hello@fieldworkopsdesk.com"
FOOT = "Estimates from your inputs and Fieldwork's published prices. Your results will vary."


def T(x, y, w, h, text, role="body", size=16, color=INK, align="left"):
    return {"k": "text", "x": x, "y": y, "w": w, "h": h, "text": text, "role": role, "size": size, "color": color, "align": align}


def R(x, y, w, h, fill, line=None):
    return {"k": "rect", "x": x, "y": y, "w": w, "h": h, "fill": fill, "line": line}


def L(x1, y1, x2, y2, color=INK, width=1.0):
    return {"k": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "color": color, "width": width}


def TB(x, y, w, cols, rows, size=12, total=False, row_h=0.42, left=False):
    return {"k": "table", "x": x, "y": y, "w": w, "cols": cols, "rows": rows, "size": size, "total": total, "row_h": row_h, "left": left}


def CH(x, y, w, h, kind, cats, series, mark=None):
    return {"k": "chart", "x": x, "y": y, "w": w, "h": h, "kind": kind, "cats": cats, "series": series, "mark": mark}


def fig(x, y, w, label, value, sub="", size=48, color=INK):
    out = [T(x, y, w, 0.3, label.upper(), "mono", 10, INK2), T(x, y + 0.35, w, 1.0, value, "head", size, color)]
    if sub:
        out.append(T(x, y + 0.35 + size / 72 * 1.25, w, 0.6, sub, "body", 12, INK2))
    return out


def chrome(n, total, kicker):
    return [R(0, 0, W, H, PAPER), T(0.7, 0.45, 3, 0.4, "Fieldwork", "head", 20), T(2.05, 0.58, 1.6, 0.25, "OPS DESK", "mono", 8, VERM),
            T(7.6, 0.55, 5.0, 0.3, f"{kicker.upper()}   {n:02d} / {total:02d}", "mono", 9, INK2, "right"),
            L(0.7, 1.0, W - 0.7, 1.0, INK, 1.0), L(0.7, 6.95, W - 0.7, 6.95, RULE, 0.75),
            T(0.7, 7.02, 10, 0.3, FOOT, "mono", 8, INK3)]


def headline(text, size=36, y=1.35, w=11.6):
    return T(0.7, y, w, 1.5, text, "head", size)


def build(inp: dict, n: dict) -> list:
    co, who = inp["company"].strip(), inp["contact_name"].strip()
    rate = float(inp["hourly_cost"])
    rows = n["rows"]
    total_hours = sum(r["tasks"] * r["minutes"] / 60 for r in rows)
    cost_month = total_hours * 52 / 12 * rate
    picked = {r["slug"] for r in rows}
    slides = []

    s = [R(0, 0, W, H, PAPER), R(0, 0, 0.35, H, VERM), T(0.9, 0.7, 4, 0.5, "Fieldwork", "head", 28), T(2.85, 0.9, 2, 0.3, "OPS DESK", "mono", 10, VERM),
         T(0.9, 2.1, 11.5, 0.4, "A PROPOSAL WITH YOUR OWN NUMBERS", "mono", 11, INK2),
         T(0.9, 2.6, 11.6, 2.4, f"{co}: getting your week back", "head", 54),
         L(0.9, 5.25, 12.4, 5.25, INK, 1.25),
         T(0.9, 5.45, 7, 0.4, f"Prepared for {who}" if who else f"Prepared for {co}", "body", 16),
         T(0.9, 5.85, 7, 0.4, date.today().strftime("%B %-d, %Y"), "mono", 11, INK2),
         T(7.6, 5.45, 4.8, 0.9, f"About {hours(n['hours_week'])} hours a week back, by our estimate.", "head", 22, VERM, "right"),
         T(0.9, 7.0, 11, 0.3, FOOT, "mono", 8, INK3)]
    slides.append(("Cover", s))

    s = [headline(f"Your team spends about {hours(total_hours)} hours a week retyping, chasing and reminding.", 34)]
    s += fig(0.7, 3.25, 5.2, "Hours a week on these tasks today", hours(total_hours), "Tasks a week times minutes each, from your inputs", 64)
    s += fig(0.7, 5.15, 5.2, "Hours our tools could take over", hours(n["hours_week"]), "", 40, VERM)
    s.append(TB(6.6, 3.3, 6.0, [3.6, 1.2, 1.2], [["Task", "A week", "Minutes"]] + [[r["task"].capitalize(), f"{r['tasks']:,}", f"{r['minutes']:,}"] for r in rows], 11, row_h=0.34))
    slides.append(("The hidden cost", s))

    s = [headline(f"At {money(rate)} an hour, that work costs about {money(cost_month)} a month.", 34)]
    s += fig(0.7, 3.2, 3.9, "Per month", money(cost_month), f"{hours(total_hours * 52 / 12)} hours a month", 56)
    s += fig(4.8, 3.2, 3.9, "Per year", money(cost_month * 12), "Hours times your hourly cost", 56)
    s += fig(8.9, 3.2, 3.8, "The share we can take over", f"{money(n['savings_month'])}/mo", f"{money(n['savings_year'])} a year", 40, VERM)
    s.append(T(0.7, 5.7, 11.8, 0.9, "We only count the part a tool can realistically take over, using the automation share for each task. The rest stays with your team.", "body", 14, INK2))
    slides.append(("What it costs you", s))

    prob = [[p[0], p[2]] for p in PROBLEMS if picked & set(p[1])]
    s = [headline("Sound familiar?", 40), T(0.7, 2.2, 11, 0.5, "The problems these tools were built for, only for the tools in this proposal.", "body", 15, INK2),
         TB(0.7, 2.9, 11.9, [4.0, 7.9], [["What you say", "What fixes it"]] + [[f"\u201c{a}\u201d", b] for a, b in prob], 14 if len(prob) < 6 else 12, row_h=0.5 if len(prob) < 6 else 0.42)]
    slides.append(("Sound familiar", s))

    size = 12 if len(rows) <= 5 else 10
    s = [headline("The fix: tools that are built and running today.", 34),
         TB(0.7, 2.4, 11.9, [2.6, 4.9, 4.4], [["Tool", "What it does", "How it connects"]] + [[r["name"], _summary(r["slug"]), CONNECTS[r["slug"]]] for r in rows], size,
            row_h=0.72 if len(rows) <= 5 else 0.4)]
    slides.append(("The fix", s))

    tr = [["Tool", "Tasks a week", "Minutes each", "Automated", "Hours back a month", "Saved a month"]]
    tr += [[r["name"], f"{r['tasks']:,}", f"{r['minutes']:,}", f"{r['share']}%", hours(r["hours_month"]), money(r["savings_month"])] for r in rows]
    tr.append(["Total", "", "", "", hours(n["hours_week"] * 52 / 12), money(n["savings_month"])])
    s = [headline("The math, tool by tool.", 36), T(0.7, 2.2, 11.8, 0.5, f"Hours back a week = tasks a week x minutes each x automated share / 60. Saved = hours x 52 weeks x {money(rate)} / 12.", "body", 13, INK2),
         TB(0.7, 2.85, 11.9, [3.4, 1.6, 1.6, 1.5, 1.9, 1.9], tr, 12, total=True, row_h=0.4)]
    slides.append(("The math", s))

    disc = (f"{n['percent']}% off the monthly fee because you picked {n['bundle_min']} or more tools: {money(n['full_monthly'], True)} becomes {money(n['monthly'], True)}."
            if n["discounted"] else f"Pick {n['bundle_min']} or more tools and the monthly fee drops {n['percent']}%.")
    mode = n["setup_mode"]
    s = [headline("Your investment.", 36)]
    if mode == "fieldwork":
        s += fig(0.7, 2.4, 4.0, "Done-for-you setup, once", money(n["setup"]), "Fieldwork does the setup. Paid in month 1", 56)
    elif mode == "both":
        s += fig(0.7, 2.4, 4.0, "Setup", "Free", f"If you set it up. Or {money(n['dfy_setup'])} once, done for you", 56)
    else:
        s += fig(0.7, 2.4, 4.0, "Setup", "Free", "The tools are self-serve. You set them up", 56)
    s += fig(4.9, 2.4, 4.0, "Monthly", money(n["monthly"], True), "Cancel any time", 56)
    s.append(T(0.7, 4.6, 7.6, 1.0, disc, "body", 15))
    s.append(TB(8.9, 2.5, 3.7, [2.1, 0.8, 0.8], [["Tool", "Done for you", "Monthly"]] + [[r["name"], money(r["setup"]), money(r["monthly"])] for r in rows], 10, row_h=0.32))
    s.append(T(0.7, 5.6, 7.6, 0.8, "Prices are Fieldwork's published prices on the day this deck was made. Done-for-you setup is optional and never discounted.", "body", 12, INK2))
    slides.append(("Your investment", s))

    cats = [f"M{m}" for m in range(1, 13)]
    if n["ok"]:
        be = n["breakeven_month"]
        call = f"Paid for itself in month {be}" if be and be <= 12 else (f"Pays for itself in month {be}" if be else "Pays for itself after month 36")
        s = [headline(call + ".", 36, w=7.4)]
        s.append(CH(0.7, 2.5, 7.6, 4.3, "line", cats, [("Saved (estimate)", n["saved"][:12], VERM), ("Paid to Fieldwork", n["paid"][:12], INK)],
                    be if be and be <= 12 else None))
        s += fig(8.8, 2.5, 3.9, "Net at month 12", money(n["net_12"]), "Saved minus everything paid, setup included", 44, VERM if n["net_12"] >= 0 else INK)
        first = (f"Month 1 counts the {money(n['setup'])} done-for-you setup plus the first month." if n["setup"]
                 else "Setup is free when you do it yourself, so month 1 is just the first monthly fee.")
        s.append(T(8.8, 4.75, 3.9, 2.0, f"{first} After that you keep about {money(n['net_month'])} a month.", "body", 13, INK2))
        slides.append(("Payback", s))
        if mode == "both":
            a = n["alt"]
            be = lambda m: f"Month {m}" if m else "Not in 36 months"  # noqa: E731
            cr = [["", "You set it up", "Fieldwork sets it up"],
                  ["Setup", "Free", money(a["setup"])],
                  ["Paid at the start", money(n["first_charge"], True), money(a["first_charge"], True)],
                  ["Pays for itself", be(n["breakeven_month"]), be(a["breakeven_month"]) if a["ok"] else "No payback"],
                  ["Net at 12 months", money(n["net_12"]), money(a["net_12"])],
                  ["Net at 36 months", money(n["net_36"]), money(a["net_36"])],
                  ["ROI multiple, 36 months", f"{n['roi_multiple']:.2f}x", f"{a['roi_multiple']:.2f}x"]]
            slides.append(("Who sets it up", [headline("Who sets it up? Both options, side by side.", 32),
                                              T(0.7, 2.15, 11.8, 0.6, f"{DFY_ANALOGY} The tools are self-serve, so doing it yourself is free. Done-for-you setup means Fieldwork does the work with you on a short call.", "body", 13, INK2),
                                              TB(0.7, 2.85, 11.9, [4.3, 3.8, 3.8], cr, 12, row_h=0.36, left=True),
                                              T(0.7, 5.5, 11.8, 0.3, "WHAT WE DO ON THE CALL", "mono", 9, VERM),
                                              T(0.7, 5.8, 11.8, 1.1, "\n".join(f"{r['name']}: {DFY_STEPS[r['slug']]}" for r in rows if r["slug"] in DFY_STEPS), "body", 10, INK)]))

        mult = n["roi_multiple"]
        s = [headline("Three years out.", 36)]
        s += fig(0.7, 2.4, 3.0, "Total saved", money(n["saved_36"]), "", 40)
        s += fig(3.8, 2.4, 3.0, "Total paid", money(n["paid_36"]), "", 40)
        s += fig(6.9, 2.4, 3.0, "Net profit", money(n["net_36"]), "", 40, VERM)
        s += fig(10.0, 2.4, 2.7, "ROI multiple", f"{mult:.2f}x", "", 40)
        s.append(T(0.7, 4.3, 6.0, 1.2, f"Every $1 you put in returns about ${mult:.2f} in time saved.", "head", 24))
        s.append(CH(7.0, 4.15, 5.7, 2.65, "bar", ["Year 1", "Year 2", "Year 3"],
                    [("Saved", [n["saved"][11], n["saved"][23] - n["saved"][11], n["saved"][35] - n["saved"][23]], VERM),
                     ("Paid", [n["paid"][11], n["paid"][23] - n["paid"][11], n["paid"][35] - n["paid"][23]], INK)]))
        s.append(T(0.7, 5.6, 6.0, 1.0, "Assumes the same work volume and prices for 36 months. Both can change.", "body", 12, INK2))
        slides.append(("Three-year view", s))

        s = [headline(f"Each month you wait costs about {money(n['waiting_month'])}.", 38)]
        s += fig(0.7, 3.0, 5.6, "Net gain you skip each month", money(n["waiting_month"]), "Estimated savings minus the monthly fee", 56, VERM)
        s += fig(6.9, 3.0, 5.7, "12 months of doing nothing", money(n["nothing_12"]), "Work you keep paying for by hand", 56)
        s.append(T(0.7, 5.5, 11.8, 0.9, "Nothing changes if nothing changes: the same tasks come back every week.", "body", 15, INK2))
        slides.append(("Cost of waiting", s))
    else:
        weak = ", ".join(n["suggest_remove"]) or "the tool with the smallest saving"
        s = [headline("Where these numbers stand.", 36),
             T(0.7, 2.4, 11.8, 1.4, f"At these inputs the estimated savings, {money(n['savings_month'])} a month, don't cover the monthly fee of {money(n['monthly'], True)}. We won't claim a payback here.", "head", 26),
             T(0.7, 4.2, 11.8, 1.2, f"The weakest return comes from {weak}. Starting without it, or checking the task counts together, is the honest next step.", "body", 16, INK2)]
        slides.append(("Where it stands", s))

    s = [headline(f"Start with a {n['trial_days']}-day free trial of every tool.", 36),
         T(0.7, 2.5, 5.8, 2.4, "No card needed. Set up the tools on your real work and see the numbers for yourself. If you keep a tool, cancel any time; a paid month runs to the end of its billing period, as our Terms say.", "body", 16),
         R(7.0, 2.5, 5.6, 3.3, SHEET, INK), T(7.3, 2.75, 5.0, 0.3, "WHAT WE DON'T DO", "mono", 10, VERM),
         T(7.3, 3.15, 5.0, 2.6, "We don't ask for your email password or log in to your mailbox. We don't connect to QuickBooks or Xero. We don't sell your data or use it for advertising.", "body", 14)]
    slides.append(("No-risk start", s))

    s = [headline("Next step.", 40),
         R(0.7, 2.4, 5.8, 2.6, INK), T(1.0, 2.65, 5.2, 0.3, "ON YOUR OWN TIME", "mono", 10, "F3EDE3"),
         T(1.0, 3.05, 5.2, 0.8, "Start your free trial", "head", 30, "F3EDE3"), T(1.0, 4.1, 5.2, 0.5, f"{SITE}/signup", "mono", 13, "F3EDE3"),
         R(6.8, 2.4, 5.8, 2.6, SHEET, INK), T(7.1, 2.65, 5.2, 0.3, "TALK IT THROUGH", "mono", 10, VERM),
         T(7.1, 3.05, 5.2, 0.8, "Book a 20-minute discovery call", "head", 26), T(7.1, 4.1, 5.2, 0.5, f"{SITE}/contact", "mono", 13),
         T(0.7, 5.4, 6, 0.5, PHONE, "head", 26), T(6.8, 5.4, 6, 0.5, EMAIL, "head", 26)]
    slides.append(("Next step", s))

    ar = [["Tool", "Task", "A week", "Minutes", "Share", "Setup", "Monthly"]]
    ar += [[r["name"], r["task"], f"{r['tasks']:,}", f"{r['minutes']:,}", f"{r['share']}%", money(r["setup"]), money(r["monthly"])] for r in rows]
    s = [headline("Appendix: assumptions and method.", 30), T(0.7, 2.0, 11.8, 0.4, "ESTIMATES. YOUR RESULTS WILL VARY.", "mono", 10, VERM),
         T(0.7, 2.4, 11.8, 0.9, f"Inputs: {inp['industry']}, team of {inp['team_size']}, hourly cost {money(rate)}. Task counts are for the whole team. Minutes and automation shares start from our industry presets and were reviewed for this proposal.", "body", 11, INK2),
         TB(0.7, 3.3, 11.9, [2.8, 3.3, 1.1, 1.1, 1.0, 1.3, 1.3], ar, 10, row_h=0.3),
         T(0.7, 3.4 + 0.3 * (len(ar)) + 0.15, 11.8, 1.4,
           f"Hours a week = tasks x minutes x share / 60 (the same formula as our public ROI calculator). Savings a month = hours x 52 x hourly cost / 12. "
           f"Monthly fee = sum of tool prices, {n['percent']}% off for {n['bundle_min']} or more tools. Self-setup is free; done-for-you setup, when chosen, is added to month 1. "
           f"Break-even is the first month cumulative savings reach cumulative cost. ROI multiple = 36-month savings / 36-month cost.", "body", 10, INK2)]
    slides.append(("Appendix", s))

    total = len(slides)
    out = []
    for i, (kicker, els) in enumerate(slides, 1):
        out.append(els if i == 1 else chrome(i, total, kicker) + els)
    return out


def _summary(slug):
    from tool_catalog import BY_SLUG
    return BY_SLUG[slug]["summary"]


# ---------- PPTX ----------
PPT_FONT = {"head": "Georgia", "body": "Arial", "mono": "Arial"}


def to_pptx(slides: list) -> bytes:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
    from pptx.util import Inches, Pt

    rgb = RGBColor.from_string
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    al = {"left": PP_ALIGN.LEFT, "right": PP_ALIGN.RIGHT, "center": PP_ALIGN.CENTER}

    def style(run, role, size, color, bold=False):
        run.font.name, run.font.size, run.font.color.rgb, run.font.bold = PPT_FONT[role], Pt(size), rgb(color), bold

    for els in slides:
        sl = prs.slides.add_slide(prs.slide_layouts[6])
        for e in els:
            k = e["k"]
            if k == "rect":
                sh = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(e["x"]), Inches(e["y"]), Inches(e["w"]), Inches(e["h"]))
                sh.fill.solid()
                sh.fill.fore_color.rgb = rgb(e["fill"])
                if e["line"]:
                    sh.line.color.rgb, sh.line.width = rgb(e["line"]), Pt(1)
                else:
                    sh.line.fill.background()
                sh.shadow.inherit = False
            elif k == "line":
                ln = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(e["x1"]), Inches(e["y1"]), Inches(e["x2"]), Inches(e["y2"]))
                ln.line.color.rgb, ln.line.width = rgb(e["color"]), Pt(e["width"])
            elif k == "text":
                tb = sl.shapes.add_textbox(Inches(e["x"]), Inches(e["y"]), Inches(e["w"]), Inches(e["h"]))
                tf = tb.text_frame
                tf.word_wrap, tf.vertical_anchor = True, MSO_ANCHOR.TOP
                tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
                for j, line in enumerate(e["text"].split("\n")):
                    p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
                    p.alignment = al[e["align"]]
                    p.line_spacing = 1.05 if e["role"] == "head" else 1.15
                    style(p.add_run(), e["role"], e["size"], e["color"])
                    p.runs[0].text = line
            elif k == "table":
                rows, cols = e["rows"], e["cols"]
                gt = sl.shapes.add_table(len(rows), len(cols), Inches(e["x"]), Inches(e["y"]), Inches(e["w"]), Inches(e["row_h"] * len(rows))).table
                for ci, cw in enumerate(cols):
                    gt.columns[ci].width = Inches(cw)
                for ri, row in enumerate(rows):
                    gt.rows[ri].height = Inches(e["row_h"])
                    head, tot = ri == 0, e["total"] and ri == len(rows) - 1
                    for ci, val in enumerate(row):
                        cell = gt.cell(ri, ci)
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = rgb(INK if head else (PAPER if tot else SHEET))
                        cell.margin_left = cell.margin_right = Inches(0.08)
                        cell.margin_top = cell.margin_bottom = Inches(0.03)
                        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                        tf = cell.text_frame
                        tf.word_wrap = True
                        p = tf.paragraphs[0]
                        p.alignment = PP_ALIGN.LEFT if ci == 0 or e.get("left") or not _numeric(val) else PP_ALIGN.RIGHT
                        r = p.add_run()
                        r.text = str(val)
                        style(r, "mono" if head else "body", e["size"] - (1 if head else 0), PAPER if head else INK, bold=tot)
            elif k == "chart":
                cd = CategoryChartData()
                cd.categories = e["cats"]
                for name, vals, _ in e["series"]:
                    cd.add_series(name, [round(v) for v in vals])
                kind = XL_CHART_TYPE.LINE_MARKERS if e["kind"] == "line" else XL_CHART_TYPE.COLUMN_CLUSTERED
                ch = sl.shapes.add_chart(kind, Inches(e["x"]), Inches(e["y"]), Inches(e["w"]), Inches(e["h"]), cd).chart
                ch.has_legend, ch.legend.position, ch.legend.include_in_layout = True, XL_LEGEND_POSITION.TOP, False
                ch.font.name, ch.font.size, ch.font.color.rgb = "Arial", Pt(10), rgb(INK2)
                ch.value_axis.tick_labels.number_format, ch.value_axis.tick_labels.number_format_is_linked = '"$"#,##0', False
                ch.value_axis.major_gridlines.format.line.color.rgb = rgb(RULE)
                ch.value_axis.format.line.fill.background()
                for (name, vals, color), ser in zip(e["series"], ch.plots[0].series):
                    if e["kind"] == "line":
                        ser.format.line.color.rgb, ser.format.line.width, ser.smooth = rgb(color), Pt(2.5), False
                        ser.marker.format.fill.solid()
                        ser.marker.format.fill.fore_color.rgb = rgb(color)
                        ser.marker.format.line.color.rgb = rgb(color)
                    else:
                        ser.format.fill.solid()
                        ser.format.fill.fore_color.rgb = rgb(color)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _numeric(v) -> bool:
    s = str(v).replace("$", "").replace(",", "").replace("%", "").replace(".", "").replace("minus ", "")
    return s.isdigit()


# ---------- PDF ----------
FONTS = "/app/backend/assets/fonts/"
PDF_FONT = {"head": "Gambarino", "body": "Schibsted", "bodyb": "SchibstedBold", "mono": "PlexMono"}
_registered = False


def _register():
    global _registered
    if _registered:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for name, f in (("Gambarino", "Gambarino-Regular"), ("Schibsted", "SchibstedGrotesk-Regular"), ("SchibstedBold", "SchibstedGrotesk-Bold"),
                    ("PlexMono", "IBMPlexMono-Regular"), ("PlexMonoMed", "IBMPlexMono-Medium")):
        pdfmetrics.registerFont(TTFont(name, FONTS + f + ".ttf"))
    _registered = True


def to_pdf(slides: list, title: str) -> bytes:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph
    from xml.sax.saxutils import escape

    _register()
    PT = 72
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W * PT, H * PT))
    c.setTitle(title)
    c.setAuthor("Fieldwork")
    hx = lambda s: HexColor("#" + s)  # noqa: E731
    al = {"left": TA_LEFT, "right": TA_RIGHT, "center": TA_CENTER}

    def para(text, role, size, color, align="left", bold=False):
        font = PDF_FONT["bodyb" if bold and role == "body" else role]
        lead = size * (1.08 if role == "head" else 1.3)
        st = ParagraphStyle("p", fontName=font, fontSize=size, leading=lead, textColor=hx(color), alignment=al[align],
                            charSpace=(0.6 if role == "mono" and size <= 11 else 0))
        return Paragraph(escape(text).replace("\n", "<br/>"), st)

    def draw_text(text, x, y, w, h, role, size, color, align="left", bold=False):
        p = para(text, role, size, color, align, bold)
        _, ph = p.wrap(w * PT, 1000)
        p.drawOn(c, x * PT, (H - y) * PT - ph)

    for els in slides:
        for e in els:
            k = e["k"]
            if k == "rect":
                c.setFillColor(hx(e["fill"]))
                if e["line"]:
                    c.setStrokeColor(hx(e["line"]))
                    c.setLineWidth(1)
                c.rect(e["x"] * PT, (H - e["y"] - e["h"]) * PT, e["w"] * PT, e["h"] * PT, fill=1, stroke=1 if e["line"] else 0)
            elif k == "line":
                c.setStrokeColor(hx(e["color"]))
                c.setLineWidth(e["width"])
                c.line(e["x1"] * PT, (H - e["y1"]) * PT, e["x2"] * PT, (H - e["y2"]) * PT)
            elif k == "text":
                draw_text(e["text"], e["x"], e["y"], e["w"], e["h"], e["role"], e["size"], e["color"], e["align"])
            elif k == "table":
                y = e["y"]
                for ri, row in enumerate(e["rows"]):
                    head, tot = ri == 0, e["total"] and ri == len(e["rows"]) - 1
                    cells = [para(str(v), "mono" if head else "body", e["size"] - (1 if head else 0), PAPER if head else INK,
                                  "right" if ci and not e.get("left") and _numeric(v) else "left", bold=tot) for ci, v in enumerate(row)]
                    hs = [p.wrap((cw - 0.16) * PT, 1000)[1] / PT for p, cw in zip(cells, e["cols"])]
                    rh = max(e["row_h"], max(hs) + 0.1)
                    c.setFillColor(hx(INK if head else (PAPER if tot else SHEET)))
                    c.setStrokeColor(hx(RULE))
                    c.setLineWidth(0.5)
                    c.rect(e["x"] * PT, (H - y - rh) * PT, e["w"] * PT, rh * PT, fill=1, stroke=1)
                    x = e["x"]
                    for p, cw, ph in zip(cells, e["cols"], hs):
                        p.drawOn(c, (x + 0.08) * PT, (H - y - (rh + ph) / 2) * PT)
                        x += cw
                    y += rh
            elif k == "chart":
                _pdf_chart(c, e, hx, draw_text)
        c.showPage()
    c.save()
    return buf.getvalue()


def _pdf_chart(c, e, hx, draw_text):
    PT = 72
    x0, y0, w, h = e["x"] + 0.85, e["y"] + 0.45, e["w"] - 1.0, e["h"] - 0.85
    vals = [v for _, vs, _ in e["series"] for v in vs]
    top = max(vals) or 1
    step = _nice(top / 4)
    top = step * (int(top / step) + 1)
    py = lambda v: (H - (y0 + h - v / top * h)) * PT  # noqa: E731
    c.setLineWidth(0.5)
    for i in range(int(top / step) + 1):
        v = i * step
        c.setStrokeColor(hx(RULE))
        c.line(x0 * PT, py(v), (x0 + w) * PT, py(v))
        draw_text(f"${v:,.0f}", e["x"], y0 + h - v / top * h - 0.09, 0.78, 0.2, "mono", 8, INK2, "right")
    n = len(e["cats"])
    for i, cat in enumerate(e["cats"]):
        cx = x0 + (i + 0.5) * w / n
        draw_text(cat, cx - 0.4, y0 + h + 0.08, 0.8, 0.2, "mono", 8, INK2, "center")
    lx = e["x"] + 0.85
    for name, _, color in e["series"]:
        c.setFillColor(hx(color))
        c.rect(lx * PT, (H - e["y"] - 0.2) * PT, 0.14 * PT, 0.14 * PT, fill=1, stroke=0)
        draw_text(name, lx + 0.2, e["y"] + 0.04, 2.4, 0.2, "body", 10, INK2)
        lx += 0.4 + len(name) * 0.075
    if e.get("mark"):
        mx = (x0 + (e["mark"] - 0.5) * w / n) * PT
        c.setStrokeColor(hx(INK2))
        c.setLineWidth(0.75)
        c.setDash(3, 3)
        c.line(mx, py(0), mx, py(top))
        c.setDash()
        draw_text(f"Break-even, month {e['mark']}", x0 + (e["mark"] - 0.5) * w / n + 0.08, y0 + 0.05, 2.0, 0.2, "mono", 8, INK)
    if e["kind"] == "line":
        for _, vs, color in e["series"]:
            c.setStrokeColor(hx(color))
            c.setFillColor(hx(color))
            c.setLineWidth(2.5)
            pts = [((x0 + (i + 0.5) * w / n) * PT, py(v)) for i, v in enumerate(vs)]
            for a, b in zip(pts, pts[1:]):
                c.line(*a, *b)
            for p in pts:
                c.circle(p[0], p[1], 3, fill=1, stroke=0)
    else:
        k = len(e["series"])
        bw = w / n * 0.7 / k
        for si, (_, vs, color) in enumerate(e["series"]):
            c.setFillColor(hx(color))
            for i, v in enumerate(vs):
                bx = x0 + i * w / n + w / n * 0.15 + si * bw
                c.rect(bx * PT, py(0), bw * PT * 0.92, py(v) - py(0), fill=1, stroke=0)


def _nice(v):
    import math
    p = 10 ** math.floor(math.log10(max(v, 1)))
    for m in (1, 2, 2.5, 5, 10):
        if m * p >= v:
            return m * p
    return 10 * p


def text_of(slides: list) -> str:
    out = []
    for els in slides:
        for e in els:
            if e["k"] == "text":
                out.append(e["text"])
            elif e["k"] == "table":
                out += [str(v) for row in e["rows"] for v in row]
            elif e["k"] == "chart":
                out += [s[0] for s in e["series"]] + list(e["cats"])
    return "\n".join(out)
