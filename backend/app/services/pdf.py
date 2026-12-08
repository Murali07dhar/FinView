"""PDF export of the company analysis report."""
import io
from datetime import datetime, timezone
from decimal import Decimal

from finlens_engine.classification import LISTING_STATUSES, MANUFACTURER_FLAGS
from finlens_engine.disclosures import STATE_LABELS
from finlens_engine.numfmt import fixed
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

YEARS_PER_TABLE = 6
INK, RULE, SHADE = colors.HexColor("#14213d"), colors.HexColor("#c9ced8"), colors.HexColor("#eef1f6")


def _fonts():
    """Use DejaVu (wider character coverage) when installed, else Helvetica."""
    base = Path("/usr/share/fonts/truetype/dejavu")
    try:
        pdfmetrics.registerFont(TTFont("Body", str(base / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("Bold", str(base / "DejaVuSans-Bold.ttf")))
        return "Body", "Bold"
    except Exception:
        return "Helvetica", "Helvetica-Bold"


def render_pdf(company: dict, a: dict, prepared_by: str = "", email: str = "") -> bytes:
    """`prepared_by` is an optional display name; `email` is printed only when the caller passes it
    (the API passes it only when the person ticks the option). By default neither appears."""
    body, bold = _fonts()
    P = ParagraphStyle("p", fontName=body, fontSize=8, leading=10.5, textColor=INK)
    SMALL = ParagraphStyle("s", parent=P, fontSize=6.5, leading=8)
    RIGHT = ParagraphStyle("r", parent=SMALL, alignment=2)
    H1 = ParagraphStyle("h1", parent=P, fontName=bold, fontSize=17, leading=22, spaceAfter=4)
    H2 = ParagraphStyle("h2", parent=P, fontName=bold, fontSize=11, leading=14, spaceBefore=9, spaceAfter=4,
                        keepWithNext=True)
    H3 = ParagraphStyle("h3", parent=P, fontName=bold, spaceBefore=4, spaceAfter=2, keepWithNext=True)
    unit_mult = Decimal(a["display_unit_multiplier"])
    cur = a["currencies"][-1] if a["currencies"] else company["currency"]
    unit_label = f"{cur}, {a['display_unit']}"
    years = [str(y) for y in a["years"]]
    currency_of = {str(s["fiscal_year"]): s["currency"] for s in a["periods"]}
    mixed = len(a["currencies"]) > 1
    money_label = f"{a['display_unit']}, currency per year" if mixed else unit_label
    story: list = []

    def p(text, style=P):
        return Paragraph(escape(str(text)), style)

    def money(raw):
        return fixed(Decimal(raw) / unit_mult, 2)

    def plain(raw):
        text = f"{Decimal(raw):,f}"
        return text.rstrip("0").rstrip(".") if "." in text else text

    def table(rows, widths, numeric_from=1):
        data = [[p(c, RIGHT if (numeric_from and j >= numeric_from) else SMALL) for j, c in enumerate(r)]
                for r in rows]
        t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.25, RULE), ("BACKGROUND", (0, 0), (-1, 0), SHADE),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
        story.extend([t, Spacer(1, 3)])

    def year_table(first, rows_for):
        for i in range(0, len(years), YEARS_PER_TABLE):
            chunk = years[i:i + YEARS_PER_TABLE]
            table([[first] + [f"FY{y}" + (f" ({currency_of[y]})" if mixed else "") for y in chunk]] + rows_for(chunk),
                  [75 * mm] + [(190 / YEARS_PER_TABLE) * mm] * len(chunk))

    def cell(result):
        text = money(result["value"]) if result["unit"] == "currency" and result["value"] is not None else result["display"]
        return text + (" (e)" if result["estimated"] and result["value"] is not None else "") + (
            " *" if result["warnings"] else "")

    def metric_section(ids_or_category):
        ms = [m for m in a["metrics"] if (m["id"] in ids_or_category if isinstance(ids_or_category, tuple)
                                          else m["category"] == ids_or_category)]
        year_table("Metric", lambda ch: [[f"{m['id']}  {m['name']}" + (f" ({money_label})" if m["unit"] == "currency" else "")]
                                         + [cell(m["results"][y]) for y in ch] for m in ms])

    def disclosure_tables():
        d = a.get("disclosures") or {}
        if not d.get("debt_like"):
            return
        story.append(p("Debt-like and customer-funded items (not part of Total Debt)", H3))
        story.append(p(d["debt_scope_note"]))

        def disc(v):
            if v["value"] is None:
                return {"missing": "Not recorded", "not_applicable": "Not applicable",
                        "not_meaningful": "Not meaningful"}[v["status"]]
            return money(v["value"]) + (" (e)" if v["status"] == "estimated" else "")
        year_table("Line item", lambda ch: [[r["label"]] + [disc(r["values"][y]) for y in ch] for r in d["debt_like"]])
        story.append(p("Current liabilities reconciliation", H3))
        story.append(p("Reported Current Liabilities against the lines captured for it. A line that was not recorded is not "
                       "counted as zero; whatever the captured lines do not explain is shown as the unclassified remainder."))
        rows = d["current_liabilities"]

        def cell_of(ch, f):
            by_year = {str(r["fiscal_year"]): r for r in rows}
            return [f(by_year[y]) for y in ch]

        def amount(raw):
            return "-" if raw is None else money(raw)
        recon = [["Current Liabilities (reported)", lambda r: amount(r["current_liabilities"])]]
        for key_label in [ln["label"] for ln in rows[0]["lines"]]:
            def line_cell(r, lab=key_label):
                ln = next(x for x in r["lines"] if x["label"] == lab)
                if ln["status"] == "included_elsewhere":
                    return "in borrowings"
                if ln["value"] is None:
                    return "Not recorded"
                return amount(ln["value"]) + (" (nil)" if ln["status"] == "not_applicable" else "")
            recon.append(["  " + key_label, line_cell])
        recon += [["Captured lines, total", lambda r: amount(r["captured"])],
                  ["Unclassified remainder", lambda r: amount(r["remainder"])],
                  ["Result", lambda r: STATE_LABELS[r["state"]]]]
        year_table("Item", lambda ch: [[label] + cell_of(ch, f) for label, f in recon])
        for r in rows:
            for n in r["notes"]:
                story.append(p(f"FY{r['fiscal_year']}: {n}", SMALL))


    def score_cell(r):
        if r["status"] != "ok":
            return r["display"]
        zone = f" - {r['zone']['name']}" if r.get("zone") else ""
        return r["display"] + zone + (" *" if r["warnings"] else "")

    def score_table(sc):
        year_table(sc["name"], lambda ch: [[sc["variant"]] + [score_cell(sc["results"][y]) for y in ch]])

    def score_detail(sc, y):
        r = sc["results"][y]
        if r["status"] != "ok":
            story.append(p(f"{sc['name']} FY{y}: {r['display']}. {r['reason']}", SMALL))
            return
        story.append(p(f"{sc['name']}, FY{y}: {r['display']}" + (f" ({r['zone']['name']}; published boundaries "
                       f"{r['zone']['lower']} and {r['zone']['upper']})" if r.get("zone") else ""), H3))
        if r["components"]:
            def comp(c):
                if c["value"] is None:
                    return "N/A: " + (c["reason"] or "")
                unit = "%" if c["unit"] == "percent" else ""
                return fixed(Decimal(c["value"]), 4) + unit
            table([["Component", "Definition", "Value", "Weight", "Contribution"]] +
                  [[f"{c['id']}  {c['label']}", c["formula"], comp(c), c["weight"] or "-",
                    fixed(Decimal(c["contribution"]), 4) if c["contribution"] else "-"]
                   for c in r["components"]], [55 * mm, 100 * mm, 45 * mm, 25 * mm, 40 * mm], 0)
        if r["signals"]:
            table([["Signal", "Rule", "Result", "Inputs / reason"]] +
                  [[f"{x['id']}  {x['name']}", x["rule"], x["status"].replace("_", " "), x["detail"] or x["reason"]]
                   for x in r["signals"]], [50 * mm, 80 * mm, 22 * mm, 113 * mm], 0)
        if r.get("reconciliation"):
            rc = r["reconciliation"]
            story.append(p(f"Reconciliation: the factors multiply to net income {plain(rc['net_income'])} / average equity "
                           f"{plain(rc['average_equity'])} = ROE {fixed(Decimal(rc['roe_percent']), 4)}%. Residual: {rc['residual']}."))
        for note in (r.get("extreme_note"),):
            if note:
                story.append(p(note))
        if r.get("cutoff"):
            story.append(p(f"Cutoff set by the owner: {r['cutoff']['value']}; the score is {r['cutoff']['relation']} it. "
                           + r["cutoff"]["note"]))
        if r.get("driver"):
            story.append(p("What moved: " + r["driver"]))
        story.append(p("Source and limits: " + r["citation"], SMALL))

    story += [p(f"{company['name']}: company analysis report", H1)]
    if company["is_sample"]:
        story.append(p("FICTIONAL SAMPLE COMPANY. All figures are synthetic.", H3))
    who = [x for x in (prepared_by, email) if x]
    story.append(p(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC" + (f". Prepared by {' / '.join(who)}" if who else "")
                   + f". Engine {a['engine_version']}. "
                   f"Monetary amounts in {money_label} unless stated. (e) = uses estimates; * = see warnings."))
    for n in a["notices"]:
        story.append(p(n, H3))
    if len(a["currencies"]) > 1:
        story.append(p(f"WARNING: years are reported in different currencies ({', '.join(a['currencies'])}). Each amount is "
                       "in that year's own currency (section 2); do not compare them directly.", H3))
    if a["industry_warning"]:
        story.append(p(a["industry_warning"], H3))

    story.append(p("1. Company profile", H2))
    segments = "; ".join(f"{s['name']} {s['share_percent']}%" for s in company.get("segment_mix") or []) or "-"
    table([["Item", "Detail"], ["Industry / sector", f"{company['industry']} / {company['sector']}"],
           ["Sub-industry", company.get("sub_industry") or "-"],
           ["Country", company["country"]],
           ["Listing", " / ".join(x for x in (LISTING_STATUSES.get(company.get("listing_status", ""), ""),
                                              company.get("exchange", ""), company["ticker"]) if x) or "-"],
           ["Manufacturer", MANUFACTURER_FLAGS.get(company.get("manufacturer_flag", ""), "Not stated")],
           ["Segment mix (share of revenue)", segments],
           ["Financial year-end", f"{company['fye_day']:02d}/{company['fye_month']:02d} (day/month)"],
           ["Business description", company["description"] or "-"]], [50 * mm, 215 * mm], 0)

    story.append(p("2. Reporting basis and financial period", H2))
    story.append(p(f"Basis: {a['basis']}. View: "
                   f"{'latest saved versions' if a['view'] == 'latest' else 'as originally reported'}."))
    if not years:
        story.append(p("No financial data is available for this basis."))
    else:
        if a["gaps"]:
            story.append(p("Years with no data inside the period: " + ", ".join(map(str, a["gaps"]))))
        table([["Year", "Period end", "Currency / unit", "Version", "Nature", "Source", "Filing date"]] +
              [[f"FY{s['fiscal_year']}", s["period_end"], f"{s['currency']} / {s['unit']}",
                f"{s['version_no']} of {s['version_count']}", s["data_nature"], s["source_ref"], s["filing_date"] or "-"]
               for s in a["periods"]],
              [16 * mm, 22 * mm, 28 * mm, 18 * mm, 20 * mm, 140 * mm, 22 * mm], 0)

        story.append(p("3. Financial statement summary", H2))
        for key, title in (("balance_sheet", "Balance sheet"), ("profit_loss", "Profit and loss"),
                           ("cash_flow", "Cash flow"), ("opening", "Explicit opening balances")):
            rows = [r for r in a["statements"] if r["statement"] == key]
            if not rows:
                continue
            story.append(p(title, H3))

            def line(r, y):
                v = r["values"][y]
                if v["value"] is None:
                    return {"missing": "Missing", "not_applicable": "Not applicable",
                            "not_meaningful": "Not meaningful"}[v["status"]]
                text = money(v["value"]) if r["kind"] == "money" else plain(v["value"])
                return text + (" (e)" if v["status"] == "estimated" else "")
            year_table("Line item", lambda ch: [[r["label"]] + [line(r, y) for y in ch] for r in rows])

        sections = [("4. Historical revenue and profit trends", ("D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08")),
                    ("5. Liquidity analysis", "liquidity"), ("6. Profitability analysis", "profitability"),
                    ("7. Debt and solvency analysis", "leverage"), ("8. Operational efficiency", "efficiency")]
        for title, which in sections:
            story.append(p(title, H2))
            metric_section(which)
            if which == "leverage":
                disclosure_tables()
            if which == "profitability":
                story.append(p("Earnings quality and cash conversion", H3))
                metric_section(("F8", "F9"))
                story.append(p("Shares and payout", H3))
                metric_section("shareholder")
                story.append(p("DuPont decomposition of return on equity (parent-attributable, average balances)", H3))
                for sc in a["scores"]:
                    if sc["kind"] == "decomposition":
                        score_table(sc)
                        score_detail(sc, years[-1])

        story.append(p("9. Growth analysis", H2))
        table([["Metric", "Period", "CAGR", "Explanation"]] +
              [[f"{r['formula_id']}  {r['name']}", f"FY{r['start_year']}-FY{r['fiscal_year']}", r["display"],
                r["reason"] or "; ".join(r["warnings"])] for r in a["growth"]],
              [60 * mm, 35 * mm, 25 * mm, 145 * mm], 0)
        story.append(p("10. Cash flow analysis", H2))
        metric_section(("D09", "D10", "FCF", "F63", "F64", "F65", "F66", "F67", "F68", "F69"))

        story.append(p("11. Basic valuation", H2))
        m = a["market"]
        story.append(p(f"Market data dated {m['as_of']} ({m['source']}); financials FY{a['valuation_year']}."
                       if m else "No market data entered."))
        if m and m["expected_eps"]:
            story.append(p(f"ASSUMPTION: expected EPS {m['expected_eps']} ({m['expected_eps_label']}) is an estimate, "
                           "not reported data."))
        def valued(r):
            suffix = f" ({r['currency']} {a['display_unit']})" if r["unit"] == "currency" and r["value"] is not None else ""
            return cell(r) + suffix

        table([["Metric", "Result", "Explanation"]] +
              [[f"{r['formula_id']}  {r['name']}", valued(r), r["reason"] or "; ".join(r["warnings"])]
               for r in a["valuation"]], [60 * mm, 55 * mm, 150 * mm], 0)

    story.append(p("12. Risk indicators", H2))
    if not a["risks"]:
        story.append(p("No rule was triggered on the available data. This does not mean there is no risk."))
    for w in a["risks"]:
        story.append(p(f"[{w['rule_id']}] {w['title']} ({', '.join('FY' + str(y) for y in w['years'])})", H3))
        figures = "; ".join(f"{f['name']} FY{f['fiscal_year']}: " + (
            money(f["value"]) if f["unit"] == "currency" and f["value"] is not None else f["display"]) for f in w["figures"])
        sources = "; ".join(f"FY{s['fiscal_year']} v{s['version_no']}: {s['source_ref']}" for s in w["sources"])
        if w.get("movements"):
            table([["Profitability measure", "Movement", "From", "To"]] + [
                [m["measure"] + (" (reported under R11)" if m["formula_id"] == "F12" else ""),
                 m["direction"].replace("_", " "), m.get("from", m.get("reason", "-")), m.get("to", "-")]
                for m in w["movements"]], [60 * mm, 30 * mm, 90 * mm, 85 * mm], 0)
        for label, text in (("Detected", w["detected"]), ("Figures", figures), ("Why it may matter", w["why"]),
                            ("Limitations", w["limitations"]), ("Sources", sources)):
            story.append(p(f"{label}: {text}"))
    if a["risks_not_evaluated"]:
        story.append(p("Rules that could not be evaluated", H3))
        table([["Rule", "Years", "Reason"]] + [[s["rule_id"], ", ".join(map(str, s["years"])), s["reason"]]
                                               for s in a["risks_not_evaluated"]], [18 * mm, 30 * mm, 217 * mm], 0)

    story.append(p("Distress and earnings-quality scores", H3))
    story.append(p("Published models shown with the inputs behind them. There is no composite or blended number, no band or "
                   "verdict beyond Altman's own published zone names, and none of them is a finding of distress or fraud."))
    if years:
        for sc in a["scores"]:
            if sc["kind"] == "score":
                score_table(sc)
                score_detail(sc, years[-1])

    story.append(p("13. Missing data", H2))
    table([["Year", "Fields not recorded"]] +
          [[f"FY{x['fiscal_year']}", ", ".join(f["label"] for f in x["fields"]) or "None"] for x in a["missing_data"]],
          [18 * mm, 247 * mm], 0)
    unavailable = [r for m in a["metrics"] for r in m["results"].values() if r["status"] != "ok"] + [
        r for sc in a["scores"] for r in sc["results"].values() if r["status"] != "ok" and not r.get("gated")] + [
        r for r in a["growth"] + a["valuation"] if r["status"] != "ok"]
    if unavailable:
        story.append(p("Results shown as N/A or N/M", H3))
        table([["Formula", "Year", "Result", "Reason"]] + [[r["formula_id"], str(r["fiscal_year"]), r["display"],
                                                           r["reason"]] for r in unavailable],
              [18 * mm, 16 * mm, 16 * mm, 215 * mm], 0)

    story.append(p("14. Calculation assumptions", H2))
    table([["Assumption", "Applies to"]] + [[x["text"], ", ".join(x["formulas"])] for x in a["assumptions"]],
          [185 * mm, 80 * mm], 0)
    story.append(p("15. Methodology limitations", H2))
    for item in a["methodology_limitations"]:
        story.append(p("- " + item))
    if (company.get("sector_notes") or "").strip():
        story.append(p("Sector caveat notes (entered by the analyst)", H3))
        for para in company["sector_notes"].strip().splitlines():
            if para.strip():
                story.append(p(para.strip()))

    story.append(p("Appendix: calculation trace", H2))
    story.append(p("Inputs and result of every figure above. Input amounts are in " + money_label +
                   "; source documents are listed in section 2."))
    results = ([m["results"][y] for m in a["metrics"] for y in years] + a["growth"] + a["valuation"]
               + [r for sc in a["scores"] for r in sc["results"].values()])
    story.append(p("Formula definitions", H3))
    seen = {}
    for r in results:
        seen.setdefault(r["formula_id"], r)
    table([["ID", "Name", "Expression", "Version"]] + [[k, r["name"], r["expression"], r["formula_version"]]
                                                       for k, r in seen.items()],
          [14 * mm, 55 * mm, 181 * mm, 15 * mm], 0)

    def inputs(r):
        parts = []
        for i in r["inputs"]:
            if i["value"] is None:
                v = i["status"].replace("_", " ")
            else:
                v = money(i["value"]) if i["unit"] == "currency" else plain(i["value"])
            src = i["source"]
            ref = f"FY{i['fiscal_year']} v{src.get('version_no')}" if "version_no" in src else f"market {src.get('as_of')}"
            parts.append(f"{i['label']} [{ref}] = {v}")
        return "; ".join(parts) + (f". Method: {r['method']}" if r["method"] else "") + (
            ". Warnings: " + "; ".join(r["warnings"]) if r["warnings"] else "")

    table([["ID", "Year", "Inputs", "Result"]] + [[r["formula_id"], str(r["fiscal_year"]), inputs(r), cell(r)]
                                                  for r in results if r["inputs"]],
          [14 * mm, 14 * mm, 207 * mm, 30 * mm], 0)

    def footer(canvas, doc):
        canvas.setFont(body, 6.5)
        canvas.drawString(14 * mm, 8 * mm, f"{company['name']} | decision support only, not investment advice")
        canvas.drawRightString(283 * mm, 8 * mm, f"Page {doc.page}")

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm,
                      bottomMargin=14 * mm, title=f"{company['name']} analysis report").build(
        story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
