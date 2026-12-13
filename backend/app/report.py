"""Downloadable PDF Kundli report generator (built with fpdf2)."""

from __future__ import annotations

from fpdf import FPDF

from rules import clean_reference, condition_holds


def _safe(text: str) -> str:
    """Normalize punctuation so core Helvetica PDF fonts never fail on encoding."""
    replacements = {
        "·": "-", "•": "-", "—": "-", "–": "-", "°": " deg",
        "₹": "INR ", "’": "'", "‘": "'", "“": '"', "”": '"', "…": "...",
    }
    out = str(text)
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out.encode("latin-1", errors="replace").decode("latin-1")


class _KundliPDF(FPDF):
    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(110, 118, 132)
        self.cell(
            0, 8,
            _safe(f"JyotishGPT is an AI astrologer. For reflection and education only, not medical, legal or financial advice. | Page {self.page_no()}"),
            align="C",
        )


def build_kundli_pdf(chart: dict, all_rules: list[dict], doshas: list[dict] | None = None) -> bytes:
    """Generate a PDF report with birth summary, planets, dashas, doshas and matched rules with IDs."""
    pdf = _KundliPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    pdf.set_fill_color(15, 20, 32)
    pdf.rect(10, 10, 190, 22, style="F")
    pdf.set_xy(14, 13)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(217, 178, 109)
    pdf.cell(0, 8, _safe("JyotishGPT - Sidereal Kundli Report"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(14)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(243, 239, 230)
    pdf.cell(0, 6, _safe(f"Name: {chart['name']}   |   Birth: {chart['birth_local']}   |   City: {chart['city']}"),
             new_x="LMARGIN", new_y="NEXT")

    pdf.ln(8)
    pdf.set_text_color(25, 32, 46)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "1. Chart Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    moon = next(p for p in chart["planets"] if p["planet"] == "Moon")
    pdf.multi_cell(
        0, 6,
        _safe(
            f"Lagna: {chart['lagna']} ({chart['lagna_degree']} deg)   |   "
            f"Moon Sign: {chart['moon_sign']} ({moon['nakshatra']} pada {moon['pada']})   |   "
            f"Sun Sign: {chart['sun_sign']}\n"
            f"Ayanamsha (Lahiri): {chart['ayanamsha']} deg   |   "
            f"Active Dasha: {chart.get('mahadasha') or '-'} / {chart.get('antardasha') or '-'}   |   "
            f"Birth Time Known: {'Yes' if chart['time_known'] else 'No (noon 12:00 used)'}"
        ),
    )

    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "2. Sidereal Planets", new_x="LMARGIN", new_y="NEXT")
    headers = [("Planet", 28), ("Longitude", 28), ("Sign", 34), ("House", 20), ("Nakshatra", 48), ("Pada", 18)]
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(238, 240, 245)
    for title, width in headers:
        pdf.cell(width, 7, title, border=1, fill=True)
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for p in chart["planets"]:
        pdf.cell(28, 6, _safe(p["planet"]), border=1)
        pdf.cell(28, 6, _safe(f"{p['longitude']} deg"), border=1)
        pdf.cell(34, 6, _safe(p["sign"]), border=1)
        pdf.cell(20, 6, _safe(str(p["house"])), border=1)
        pdf.cell(48, 6, _safe(p["nakshatra"]), border=1)
        pdf.cell(18, 6, _safe(str(p["pada"])), border=1)
        pdf.ln()

    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "3. Vimshottari Mahadasha Schedule (120 Years)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 9)
    for title, width in [("Mahadasha", 40), ("Years", 26), ("Start", 55), ("End", 55)]:
        pdf.cell(width, 7, title, border=1, fill=True)
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for d in chart["dasha_timeline"]:
        pdf.cell(40, 6, _safe(d["lord"]), border=1)
        pdf.cell(26, 6, _safe(f"{d['years']:.2f}"), border=1)
        pdf.cell(55, 6, _safe(d["start"].strftime("%d %b %Y")), border=1)
        pdf.cell(55, 6, _safe(d["end"].strftime("%d %b %Y")), border=1)
        pdf.ln()

    if doshas:
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 7, "4. Planetary Pattern Checks", new_x="LMARGIN", new_y="NEXT")
        for item in doshas:
            status = "Present" if item["present"] else "Not present"
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(0, 6, _safe(f"{item['name']}: {status}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 9)
            pdf.multi_cell(0, 5, _safe(f"Condition: {item['condition']}\n{item['summary']}"))
            pdf.ln(1)

    matched = [r for r in all_rules if condition_holds(r["condition"], chart)]
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, f"5. Matched Interpretation Rules ({len(matched)} rules)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    if not matched:
        pdf.cell(0, 6, "No rules from the rule table matched this chart.", new_x="LMARGIN", new_y="NEXT")
    else:
        for r in matched:
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(0, 6, _safe(f"[{r['rule_id']}] {r['topic'].capitalize()} ({r['condition']})"),
                     new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 9)
            ref = clean_reference(r.get("reference"))
            body = r["interpretation"] + (f"\nSource: {ref}" if ref else "")
            pdf.multi_cell(0, 5, _safe(body))
            pdf.ln(1)

    return bytes(pdf.output())
