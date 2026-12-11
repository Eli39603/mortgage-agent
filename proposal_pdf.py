"""Client-facing PDF of one build_mix analysis (UI only, not an agent tool).

Hebrew is right-to-left: every string goes through the Unicode bidi algorithm (python-bidi)
and is drawn right-aligned (no parentheses in the text: they are not mirrored). The font is DejaVu Sans from matplotlib (has Hebrew glyphs).
"""

import os
from datetime import date

import matplotlib
from bidi import get_display
from fpdf import FPDF

import tools

FONT_DIR = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
ALT_HE = tools.ALT_LABELS_HE
DISCLAIMER = ("סימולציה אקדמית עם נתונים מדומים. המסמך מסייע ליועץ ואינו ייעוץ פיננסי או אישור משכנתא. "
              "הריביות לקוחות מטבלת ריביות לפי שיעור מימון ותקופה, וההחזר מחושב בשיטת שפיצר. "
              f"בחישוב העלות הכוללת, מסלול צמוד מוצמד למדד של {tools.CPI_ASSUMPTION:.0%} בשנה – הנחה, לא תחזית. "
              "לוח הסילוקין מוצג לפי הריבית היום וללא הצמדה למדד.")


def _he(text) -> str:
    return get_display(str(text))


class _PDF(FPDF):
    def __init__(self) -> None:
        super().__init__(format="A4")
        self.add_font("dejavu", "", os.path.join(FONT_DIR, "DejaVuSans.ttf"))
        self.add_font("dejavu", "B", os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf"))
        self.set_auto_page_break(True, margin=15)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("dejavu", "", 8)
        self.cell(0, 6, f"{self.page_no()}", align="C")

    def line_he(self, text: str, size: int = 10, bold: bool = False, h: float = 6) -> None:
        self.set_font("dejavu", "B" if bold else "", size)
        self.set_x(self.l_margin)
        self.multi_cell(0, h, _he(text), align="R")

    def table(self, header: list[str], rows: list[list], widths: list[float]) -> None:
        """Right-to-left table: the first column is drawn at the right edge."""
        def draw(cells, bold=False):
            self.set_font("dejavu", "B" if bold else "", 9)
            self.set_x(self.l_margin)
            for text, w in zip(reversed(cells), reversed(widths)):
                self.cell(w, 7, _he(text), border=1, align="C", fill=bold)
            self.ln()
        self.set_fill_color(235, 235, 235)
        draw(header, bold=True)
        for r in rows:
            if self.get_y() > self.h - 25:
                self.add_page()
                draw(header, bold=True)
            draw(r)
        self.ln(2)


def build_pdf(result: dict, chosen: str | None = None, advisor_note: str = "") -> bytes:
    """PDF bytes for a successful build_mix result. `chosen` defaults to the recommendation."""
    alts = {a["name"]: a for a in result["alternatives"]}
    chosen = chosen if chosen in alts else (result.get("recommended") or next(iter(alts)))
    pdf = _PDF()
    pdf.add_page()

    pdf.line_he(f"סיכום תמהיל משכנתא · {result.get('full_name') or ''} · לקוח {result['client_id']}", 16, True, 9)
    pdf.line_he(f"תאריך: {date.today():%d.%m.%Y}", 9)
    pdf.ln(2)

    pdf.line_he("פרטי העסקה", 12, True, 8)
    details = [
        ("סכום הלוואה", f"₪{result['loan_amount']:,}"), ("תקופה", f"{result['years']} שנים"),
        ("שיעור מימון", f"{result['ltv']:.0%}"), ("הכנסה נטו", f"₪{result['net_income_now']:,}"),
        ("החזרים קיימים", f"₪{result.get('monthly_obligations', 0):,}"),
        ("גיל בסוף ההלוואה", result.get("age_at_end") or "לא ידוע"),
    ]
    pdf.table([k for k, _ in details], [[v for _, v in details]], [30] * len(details))

    rp = result.get("risk_profile") or {}
    if rp:
        pdf.line_he(f"פרופיל סיכון: {rp['score']} נקודות → מועדפת: {ALT_HE[rp['preferred']]}", 10)
        pdf.ln(1)

    pdf.line_he("שלוש החלופות", 12, True, 8)
    rows = [[ALT_HE[a["name"]] + (" · מומלצת" if a["name"] == result.get("recommended") else ""),
             f"₪{a['payment_now']:,}", f"{a['pti_now']:.1%}", f"{a['pti_in_5_years']:.1%}",
             f"{a['pti_after_shock']:.1%}", f"₪{a['total_interest']:,}", "כן" if a["valid"] else "לא"]
            for a in result["alternatives"]]
    pdf.table(["חלופה", "החזר חודשי", "עומס היום", "בעוד 5 שנים",
               f"אחרי עליית ריבית {result.get('rate_shock', 0):.0%}", "ריבית כוללת", "תקינה"],
              rows, [34, 24, 22, 24, 34, 26, 16])
    if result.get("reason"):
        pdf.line_he(f"אין המלצה: {result['reason']}", 9)

    a = alts[chosen]
    pdf.line_he(f"החלופה שנבחרה: {ALT_HE[chosen]}", 12, True, 8)
    pdf.table(["מסלול", "חלק", "סכום", "ריבית שנתית", "החזר חודשי"],
              [[t["label_he"], f"{t['share']:.0%}", f"₪{t['amount']:,}", f"{t['annual_rate']:.2%}",
                f"₪{t['monthly_payment']:,}"] for t in a["tracks"]],
              [50, 20, 35, 30, 35])
    if advisor_note:
        pdf.line_he(f"הערת היועץ: {advisor_note}", 10)
        pdf.ln(1)

    pdf.line_he("לוח סילוקין שנתי", 12, True, 8)
    pdf.table(["שנה", "שולם בשנה", "ריבית", "קרן", "יתרה בסוף השנה"],
              [[r["year"], f"₪{r['paid']:,}", f"₪{r['interest']:,}", f"₪{r['principal']:,}", f"₪{r['balance']:,}"]
               for r in tools.amortization_schedule(a, result["years"])],
              [20, 38, 38, 38, 46])

    pdf.ln(2)
    pdf.line_he(DISCLAIMER, 8, h=5)
    return bytes(pdf.output())
