"""Regenerates sample_data/sample_companies.json. EVERY COMPANY AND FIGURE IS FICTIONAL."""
import csv
import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
YEARS = [2022, 2023, 2024, 2025, 2026]


def D(x):
    return Decimal(str(x))


def r(x):
    return str(D(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def build(year, s, i, *, basis="consolidated", currency="INR", unit="crores", nci=0, shares=10, nature="reported",
          source=None, note=""):
    """Derive a balanced, internally consistent dataset from driver series."""
    g = lambda k: D(s[k][i])
    rev, cogs, sga, da = g("rev"), g("cogs"), g("sga"), g("da")
    other, interest = g("other"), g("interest")
    ebit = rev - cogs - sga - da
    pbt = ebit + other - interest
    tax = (pbt * D("0.25")).quantize(Decimal("0.01")) if pbt > 0 else Decimal(0)
    ni = pbt - tax
    nci_bs = D(nci)
    ni_parent = ni if not nci else (ni * D("0.92")).quantize(Decimal("0.01"))
    ca = g("cash") + g("inv") + g("ar") + g("oca")
    ta = ca + g("ppe") + g("cwip") + g("intang") + g("invest")
    cl = g("st") + g("cpltd") + g("ap") + g("leasec") + g("ocl")
    tl = cl + g("lt") + g("leasen") + g("oncl")
    equity = ta - tl
    parent = equity - nci_bs
    n = D(shares)
    eps = (ni_parent / n).quantize(Decimal("0.01"))
    values = {
        "current_assets": r(ca), "total_assets": r(ta), "cash": r(g("cash")), "inventory": r(g("inv")),
        "trade_receivables": r(g("ar")), "net_ppe": r(g("ppe")), "cwip": r(g("cwip")), "intangibles": r(g("intang")),
        "non_operating_investments": r(g("invest")), "current_liabilities": r(cl), "total_liabilities": r(tl),
        "st_borrowings": r(g("st")), "lt_borrowings": r(g("lt")), "current_lt_debt": r(g("cpltd")),
        "trade_payables": r(g("ap")), "current_lease_liabilities": r(g("leasec")),
        "noncurrent_lease_liabilities": r(g("leasen")), "parent_equity": r(parent),
        "retained_earnings": r(parent - n * 10), "preference_capital": {"status": "not_applicable"},
        "shares_outstanding": r(n), "revenue": r(rev), "cogs": r(cogs), "sga": r(sga), "other_income": r(other),
        "ebit": r(ebit), "interest_expense": r(interest), "interest_income": r(other / 2), "pbt": r(pbt),
        "tax_expense": r(tax), "net_income": r(ni), "da": r(da), "preferred_dividends": {"status": "not_applicable"},
        "wavg_basic_shares": r(n), "wavg_diluted_shares": r(n * D("1.02")),
        # shares in crores and income in crores => EPS in currency units per share
        "eps_basic": str(eps), "eps_diluted": str((eps / D("1.02")).quantize(Decimal("0.01"))),
        "dividends_paid": r(ni * D("0.2") if ni > 0 else 0), "ocf": r(g("ocf")), "capex": r(g("capex")),
        "da_cashflow": r(da),
    }
    if basis == "consolidated":
        values["minority_interest"] = r(nci_bs) if nci else {"status": "not_applicable"}
        values["net_income_parent"] = r(ni_parent) if nci else {"status": "not_applicable"}
    meta = {"fiscal_year": year, "basis": basis, "currency": currency, "unit": unit,
            "share_unit": "crores" if unit == "crores" else "lakhs" if unit == "lakhs" else "millions",
            "data_nature": nature, "ebit_method": "entered", "ebit_other_income": "excluded",
            "debt_presentation": "separate", "purchases_suitable": "no",
            "source_ref": source or f"FICTIONAL Annual Report FY{year} ({basis})",
            "filing_date": f"{year}-05-28", "filing_vintage": year, "change_note": note}
    return {"meta": meta, "values": values}


def series(**kw):
    return kw


def company(name, industry, sector, description, **kw):
    base = {"name": f"{name} (Fictional)", "industry": industry, "sector": sector, "industry_class": "non_financial",
            "country": "India", "currency": "INR", "fye_month": 3, "fye_day": 31, "ticker": "",
            "description": f"FICTIONAL SAMPLE DATA. {description}", "reporting_basis": "consolidated"}
    base.update(kw)
    return base


def market(cap, price, eps, unit="crores", currency="INR"):
    return [{"as_of": "2026-09-30", "currency": currency, "share_price": str(price), "market_cap": str(cap),
             "market_cap_unit": unit, "expected_eps": str(eps),
             "expected_eps_label": "FY2027 illustrative estimate (fictional)",
             "source": "FICTIONAL market data"}]


A = series(rev=[1000, 1130, 1290, 1450, 1640], cogs=[600, 668, 750, 840, 938], sga=[180, 200, 224, 250, 280],
           da=[40, 44, 49, 55, 62], other=[12, 14, 15, 18, 20], interest=[22, 21, 20, 18, 17],
           cash=[110, 135, 165, 200, 245], inv=[120, 132, 145, 160, 176], ar=[100, 110, 122, 135, 150],
           oca=[40, 44, 48, 52, 58], ppe=[420, 455, 500, 545, 600], cwip=[30, 35, 28, 40, 38],
           intang=[25, 24, 23, 22, 21], invest=[60, 70, 80, 95, 110], st=[60, 55, 50, 40, 35], cpltd=[30, 30, 30, 25, 25],
           lt=[170, 160, 145, 130, 110], ap=[90, 100, 112, 124, 140], leasec=[8, 9, 10, 11, 12],
           leasen=[30, 32, 34, 36, 38], ocl=[55, 60, 66, 72, 80], oncl=[20, 22, 24, 26, 28],
           ocf=[150, 175, 205, 235, 270], capex=[70, 80, 95, 100, 115])

B = series(rev=[820, 870, 860, 790, 720], cogs=[540, 590, 620, 600, 575], sga=[180, 195, 210, 205, 195],
           da=[35, 38, 40, 41, 40], other=[8, 7, 6, 5, 4], interest=[20, 24, 30, 36, 42],
           cash=[90, 70, 52, 38, 25], inv=[130, 145, 160, 158, 150], ar=[95, 105, 112, 108, 102],
           oca=[30, 28, 25, 22, 20], ppe=[330, 340, 335, 320, 300], cwip=[20, 15, 12, 8, 5],
           intang=[15, 14, 13, 12, 11], invest=[20, 18, 12, 8, 5], st=[60, 80, 105, 130, 150], cpltd=[20, 25, 30, 35, 40],
           lt=[160, 175, 190, 200, 195], ap=[100, 112, 125, 132, 138], leasec=[5, 5, 6, 6, 6],
           leasen=[20, 19, 18, 17, 16], ocl=[40, 42, 44, 45, 46], oncl=[12, 12, 13, 13, 14],
           ocf=[75, 52, 20, 8, -6], capex=[60, 55, 40, 25, 18])

C = series(rev=[1500, 1680, 1820, 1950, 2050], cogs=[1000, 1130, 1250, 1360, 1450], sga=[160, 175, 188, 200, 214],
           da=[90, 110, 130, 145, 160], other=[20, 22, 18, 16, 15], interest=[130, 155, 185, 215, 245],
           cash=[120, 110, 95, 90, 80], inv=[260, 300, 350, 400, 450], ar=[280, 340, 410, 480, 560],
           oca=[90, 100, 110, 120, 130], ppe=[1800, 2100, 2400, 2650, 2850], cwip=[300, 360, 420, 380, 340],
           intang=[60, 58, 56, 54, 52], invest=[40, 40, 35, 35, 30], st=[300, 380, 470, 560, 650],
           cpltd=[120, 150, 180, 220, 260], lt=[1150, 1380, 1600, 1780, 1900], ap=[240, 290, 340, 390, 440],
           leasec=[15, 17, 19, 21, 23], leasen=[80, 85, 90, 95, 100], ocl=[90, 95, 105, 115, 125],
           oncl=[50, 55, 60, 65, 70], ocf=[210, 205, 190, 180, 165], capex=[320, 400, 430, 350, 320])

DD = series(rev=[300, 450, 640, 880, 1150], cogs=[220, 330, 475, 660, 875], sga=[55, 78, 105, 140, 180],
            da=[10, 14, 20, 27, 35], other=[6, 8, 9, 7, 6], interest=[6, 10, 17, 26, 38],
            cash=[140, 120, 100, 80, 60], inv=[45, 85, 150, 240, 350], ar=[40, 75, 135, 220, 330],
            oca=[15, 20, 28, 38, 50], ppe=[90, 125, 170, 225, 290], cwip=[8, 12, 18, 22, 25],
            intang=[6, 8, 10, 12, 14], invest=[10, 10, 10, 8, 8], st=[30, 60, 130, 230, 350], cpltd=[8, 12, 18, 25, 32],
            lt=[50, 75, 110, 150, 190], ap=[38, 62, 95, 135, 180], leasec=[4, 6, 8, 10, 12],
            leasen=[16, 22, 30, 38, 46], ocl=[18, 24, 32, 42, 54], oncl=[6, 8, 10, 12, 14],
            ocf=[-12, -28, -55, -82, -110], capex=[35, 50, 68, 85, 104])

E = series(rev=[900, 880, 855, 830, 810], cogs=[520, 520, 518, 515, 515], sga=[190, 192, 195, 198, 200],
           da=[110, 108, 105, 102, 100], other=[4, 4, 3, 3, 2], interest=[110, 118, 128, 136, 145],
           cash=[70, 65, 55, 48, 40], inv=[30, 30, 29, 28, 28], ar=[110, 108, 105, 102, 100],
           oca=[25, 24, 23, 22, 20], ppe=[700, 660, 625, 590, 560], cwip=[25, 22, 20, 18, 15],
           intang=[180, 165, 150, 135, 120], invest=[10, 8, 6, 5, 4], st=[90, 120, 150, 185, 220],
           cpltd=[80, 90, 100, 115, 130], lt=[850, 860, 880, 890, 900], ap=[130, 138, 148, 158, 170],
           leasec=[20, 20, 21, 22, 23], leasen=[90, 88, 86, 84, 82], ocl=[70, 72, 75, 78, 80],
           oncl=[60, 62, 64, 66, 68], ocf=[120, 105, 88, 70, 55], capex=[60, 55, 50, 46, 42])

F = series(rev=[420, 470, 520, 585, 640], cogs=[260, 288, 316, 352, 384], sga=[70, 76, 84, 92, 100],
           da=[18, 20, 22, 25, 27], other=[5, 5, 6, 6, 7], interest=[9, 9, 8, 8, 7],
           cash=[40, 46, 55, 62, 70], inv=[70, 76, 84, 92, 100], ar=[65, 72, 80, 90, 98], oca=[18, 20, 22, 24, 26],
           ppe=[200, 215, 232, 250, 270], cwip=[12, 15, 10, 18, 16], intang=[8, 8, 7, 7, 6], invest=[10, 12, 14, 16, 18],
           st=[30, 28, 25, 22, 20], cpltd=[12, 12, 12, 10, 10], lt=[70, 66, 60, 55, 48], ap=[48, 53, 58, 65, 71],
           leasec=[2, 2, 3, 3, 3], leasen=[8, 8, 9, 9, 9], ocl=[22, 24, 26, 29, 32], oncl=[8, 8, 9, 9, 10],
           ocf=[55, 62, 70, 80, 88], capex=[30, 34, 36, 45, 42])

H = series(rev=[640, 690, 735, 770, 800], cogs=[430, 462, 494, 520, 548], sga=[105, 112, 119, 126, 132],
           da=[28, 30, 32, 34, 35], other=[6, 6, 7, 7, 7], interest=[18, 19, 20, 22, 23],
           cash=[48, 52, 50, 46, 44], inv=[110, 118, 128, 140, 152], ar=[90, 98, 108, 122, 136],
           oca=[22, 24, 26, 28, 30], ppe=[280, 292, 305, 315, 322], cwip=[14, 12, 16, 12, 10],
           intang=[6, 6, 5, 5, 4], invest=[12, 12, 12, 12, 12], st=[55, 60, 68, 78, 88], cpltd=[16, 18, 20, 22, 24],
           lt=[110, 112, 115, 118, 120], ap=[72, 76, 82, 88, 92], leasec=[3, 3, 3, 4, 4], leasen=[10, 10, 11, 11, 12],
           ocl=[28, 30, 32, 34, 36], oncl=[10, 10, 11, 11, 12], ocf=[68, 66, 58, 46, 38], capex=[40, 42, 46, 44, 40])


def years(s, **kw):
    return [build(y, s, i, **kw) for i, y in enumerate(YEARS)]


companies = []

a_data = years(A, nci=28)
a_data += [build(y, {k: [round(v * 0.82, 2) for v in vals] for k, vals in A.items()}, i, basis="standalone")
           for i, y in enumerate(YEARS) if y >= 2024]
companies.append({"company": company("Aranya Consumer Products Ltd", "Consumer Products", "Consumer Staples",
                                     "Profile: consistently profitable.", ticker="FIC-ARAN"),
                  "datasets": a_data, "market": market(4200, 420, "31.5")})
companies.append({"company": company("Boreal Appliances Ltd", "Household Appliances", "Consumer Discretionary",
                                     "Profile: loss-making."),
                  "datasets": years(B, unit="lakhs"), "market": market(180, 18, "-1.2", "lakhs")})
companies.append({"company": company("Citadel Infraworks Ltd", "Construction", "Industrials",
                                     "Profile: highly leveraged."),
                  "datasets": years(C, nci=45), "market": market(900, 90, "4.0")})
companies.append({"company": company("Deltaway Logistics Ltd", "Logistics", "Industrials",
                                     "Profile: fast growth with negative operating cash flow."),
                  "datasets": years(DD), "market": market(1500, 150, "7.5")})
e = company("Emberline Telecom Services Inc", "Telecom Services", "Communication Services",
            "Profile: negative shareholders' equity.", country="United States", currency="USD",
            fye_month=12, fye_day=31)
e_data = years(E, currency="USD", unit="millions", shares=100)
for d in e_data:
    d["meta"]["filing_date"] = f"{d['meta']['fiscal_year'] + 1}-02-20"
    d["meta"]["filing_vintage"] = d["meta"]["fiscal_year"] + 1
e_data = e_data[:4]
companies.append({"company": e, "datasets": e_data,
                  "market": market(350, "3.50", "-0.4", "millions", "USD")})

f_data = years(F)
for d in f_data:
    y, v = d["meta"]["fiscal_year"], d["values"]
    for key in ("intangibles", "promoter_shares", "interest_income"):
        v.pop(key, None)
    if y == 2022:
        v.pop("inventory"), v.pop("da"), v.pop("da_cashflow")
    if y == 2023:
        v.pop("da")                       # falls back to the cash flow add-back
        v.pop("trade_payables")
    if y == 2025:
        v["capex"] = {"status": "estimated", "amount": v["capex"], "note": "Estimated from asset schedule (fictional)"}
        v.pop("interest_expense")
    if y == 2026:
        v.pop("ocf")
        v["non_operating_investments"] = {"status": "not_meaningful"}
companies.append({"company": company("Fathom Specialty Chemicals Ltd", "Specialty Chemicals", "Materials",
                                     "Profile: incomplete data."), "datasets": f_data})

g = series(**{k: [v[-1]] for k, v in F.items()})
companies.append({"company": company("Gingko Robotics Ltd", "Industrial Machinery", "Industrials",
                                     "Profile: only one financial year."),
                  "datasets": [build(2026, g, 0)], "market": market(800, 80, "5.0")})

h_data = years(H)
restated = {k: list(v) for k, v in H.items()}
restated["rev"][3] = 748          # FY2025 revenue and receivables restated downwards
restated["ar"][3] = 100
restated["cogs"][3] = 515
h_data.insert(4, build(2025, restated, 3, nature="restated",
                       source="FICTIONAL Annual Report FY2026, restated FY2025 comparatives",
                       note="Revenue recognition restatement disclosed in the FY2026 report (fictional)"))
h_data[4]["meta"].update(filing_date="2026-05-28", filing_vintage=2026)
companies.append({"company": company("Harbor Textiles Ltd", "Textiles", "Consumer Discretionary",
                                     "Profile: restated historical figures (FY2025)."),
                  "datasets": h_data, "market": market(640, 64, "4.1")})

(ROOT / "sample_data" / "sample_companies.json").write_text(json.dumps(
    {"notice": "ALL COMPANIES AND FIGURES ARE FICTIONAL", "companies": companies}, indent=1))

sys.path.insert(0, str(ROOT / "backend"))
from app.services.importer import META_COLUMNS, template_csv  # noqa: E402
from finlens_engine.fields import FIELDS  # noqa: E402

(ROOT / "sample_data" / "finlens_template.csv").write_text(template_csv(), newline="")
with open(ROOT / "sample_data" / "fictional_import_example.csv", "w", newline="") as fh:
    cols = META_COLUMNS + [f.key for f in FIELDS]
    w = csv.DictWriter(fh, cols)
    w.writeheader()
    for d in companies[0]["datasets"][:5]:
        row = dict(d["meta"])
        for k, v in d["values"].items():
            row[k] = v if isinstance(v, str) else ("NA" if v["status"] == "not_applicable" else v.get("amount", ""))
        w.writerow(row)
print("Sample data written:", len(companies), "companies")
