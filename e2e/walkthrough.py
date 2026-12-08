"""Browser walkthrough of every V1 workflow. Needs a running app with sample data and an admin account:
   python e2e/walkthrough.py <base_url> <email> <password> <screenshot_dir>
Uses a Python environment that has Playwright and a Chromium build."""
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE, EMAIL, PASSWORD, SHOTS = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
NAME = "Walkthrough Widgets (Fictional)"
console: list[str] = []
passed: list[str] = []


def ok(msg):
    passed.append(msg)
    print("PASS", msg)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(10000)
    page.on("console", lambda m: m.type in ("error", "warning") and console.append(f"{page.url} {m.text}"))
    page.on("pageerror", lambda e: console.append(f"{page.url} PAGEERROR {e}"))
    page.on("dialog", lambda d: d.accept())

    def shot(name, full=True):
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=full)

    page.goto(BASE)
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_label("Password").fill("wrong-password")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("alert")).to_contain_text("Incorrect")
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
    expect(page.get_by_text("Companies tracked")).to_be_visible()
    shot("01_dashboard"); ok("sign in and dashboard")

    # ---- company management
    page.get_by_role("navigation").get_by_role("link", name="Add Company").click()
    for label, value in [("Company name", NAME), ("Industry", "Widgets"), ("Sector", "Industrials"), ("Country", "India"), ("Currency", "INR")]:
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_label("Company type").select_option("non_financial")
    page.get_by_label("Reporting preference").select_option("consolidated")
    page.get_by_label("Financial year-end month").select_option("3")
    page.get_by_label("Financial year-end day").fill("31")
    page.get_by_role("button", name="Create company").click()
    expect(page.get_by_role("heading", name="Financial Statements")).to_be_visible()
    cid = page.url.rstrip("/").split("/")[-1]
    ok("create company")

    # ---- manual entry: validation, save, edit as restatement
    page.get_by_role("tab", name="Enter or edit").click()
    page.get_by_label("Financial year", exact=False).first.fill("2024")
    page.get_by_label("Reporting unit (money)").select_option("crores")
    page.get_by_label("Unit for share counts").select_option("crores")
    page.get_by_label("Figures are").select_option("reported")
    page.get_by_label("Source document or filing reference").fill("Fictional AR FY2024")
    page.locator("#current_assets").fill("500")
    page.locator("#total_assets").fill("1000")
    page.get_by_role("tab", name="Profit & Loss").click()
    page.locator("#revenue").fill("1000")
    page.locator("#cogs").fill("-600")
    page.get_by_role("button", name="Validate only").click()
    expect(page.get_by_role("alert").first).to_be_visible()
    expect(page.get_by_text("cannot be negative").first).to_be_visible()
    shot("02_validation"); ok("server-side validation errors shown per field")
    page.locator("#cogs").fill("600")
    page.get_by_role("tab", name="Balance Sheet").click()
    expect(page.locator("#current_assets")).to_have_value("500")
    page.locator("#current_liabilities").fill("250")
    page.get_by_label("Inventory status").select_option("not_applicable")
    shot("03_entry", full=False)
    page.get_by_role("button", name="Save financial year").click()
    expect(page.get_by_text("Saved version 1")).to_be_visible(); ok("manual entry saved")

    page.get_by_role("tab", name="Financial years").click()
    page.get_by_role("button", name="Edit").click()
    expect(page.get_by_text("Saving creates version 2")).to_be_visible()
    page.get_by_label("Figures are").select_option("restated")
    page.get_by_label("Reason for this change").fill("Restated comparative")
    page.get_by_role("tab", name="Profit & Loss").click()
    page.locator("#revenue").fill("900")
    page.get_by_role("button", name="Save financial year").click()
    expect(page.get_by_text("Saved version 2")).to_be_visible()
    page.get_by_role("tab", name="Financial years").click()
    page.get_by_role("button", name="View").click()
    expect(page.get_by_text("version history")).to_be_visible()
    shot("04_versions"); ok("restatement keeps both versions")

    # ---- import
    csv = ("fiscal_year,basis,currency,unit,share_unit,data_nature,source_ref,revenue,cogs,current_assets,current_liabilities,Mystery\n"
           "2022,consolidated,INR,crores,crores,reported,Fictional AR FY2022,700,430,350,200,1\n"
           "2023,consolidated,INR,crores,crores,reported,Fictional AR FY2023,\"abc\",500,400,220,2\n")
    page.get_by_role("tab", name="Import file").click()
    page.get_by_label("Statement file").set_input_files({"name": "w.csv", "mimeType": "text/csv", "buffer": csv.encode()})
    expect(page.get_by_text("2. Map columns")).to_be_visible()
    page.get_by_role("button", name="Preview and validate").click()
    expect(page.get_by_text("is not mapped")).to_be_visible()
    page.get_by_label("Map Mystery").select_option("__ignore__")
    page.get_by_role("button", name="Preview and validate").click()
    expect(page.get_by_text("is not a valid number")).to_be_visible()
    expect(page.get_by_role("button", name="Confirm import")).to_be_disabled()
    shot("05_import_errors"); ok("import mapping and row errors block commit")
    page.get_by_label("Statement file").set_input_files({"name": "w2.csv", "mimeType": "text/csv", "buffer": csv.replace('"abc"', "800").encode()})
    expect(page.get_by_text("w2.csv")).to_be_visible()
    page.get_by_label("Map Mystery").select_option("__ignore__")
    page.get_by_role("button", name="Preview and validate").click()
    page.get_by_role("button", name="Confirm import").click()
    expect(page.get_by_text("Imported 2 financial year(s).")).to_be_visible(); ok("import preview then confirm")

    # ---- market data
    page.get_by_role("tab", name="Market data").click()
    page.get_by_label("Market data date").fill("2024-06-30")
    page.get_by_label("Share price").fill("100")
    page.get_by_label("Market capitalization").fill("2000")
    page.get_by_label("Market cap unit").select_option("crores")
    page.get_by_label("Source of market data").fill("Fictional close")
    page.get_by_role("button", name="Add market data").click()
    expect(page.get_by_role("cell", name="2024-06-30")).to_be_visible(); ok("market data")

    # ---- analysis, on the new company then a rich sample
    page.goto(f"{BASE}/analysis/{cid}")
    page.get_by_role("button", name="2.00x").first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Current Assets / Current Liabilities")
    expect(dialog).to_contain_text("Fictional AR FY2024")
    expect(dialog).to_contain_text("version 2 of 2")
    shot("06_trace", full=False); page.keyboard.press("Escape"); ok("calculation trace with sources")
    page.get_by_role("tab", name="Change history").click()
    page.get_by_text("Saved FY2024 consolidated v2").click()
    entry = page.locator("details.snapshot", has_text="Saved FY2024 consolidated v2")
    expect(entry.get_by_text("Source values updated")).to_be_visible()
    expect(entry).to_contain_text("40.00%")
    shot("07_history"); ok("restatement change report")
    page.get_by_label("Figures", exact=True).select_option("original")
    page.get_by_role("tab", name="Ratios").click()
    page.get_by_role("tab", name="Profitability").click()
    expect(page.get_by_role("button", name="40.00%").first).to_be_visible(); ok("as-originally-reported view")

    page.goto(f"{BASE}/companies")
    page.get_by_label("Search companies").fill("Citadel")
    expect(page.locator("tbody tr")).to_have_count(1)
    page.get_by_role("link", name="Citadel Infraworks Ltd (Fictional)").click()
    expect(page.get_by_text("Risk warnings involving FY2026")).to_be_visible()
    expect(page.locator(".recharts-bar-rectangle").first).to_be_visible()
    shot("08_company"); ok("search and company dashboard")
    page.get_by_role("navigation").get_by_role("link", name="Analysis", exact=True).click()
    for cat in ["Statement figures", "Liquidity", "Profitability", "Leverage", "Operational efficiency", "Growth", "Cash flow"]:
        page.get_by_role("tab", name=cat, exact=True).click()
        expect(page.locator("table").first).to_be_visible()
    page.get_by_role("tab", name="Leverage").click()
    page.get_by_role("button", name="Debt-to-Equity").click()
    expect(page.locator(".recharts-line").first).to_be_visible()
    shot("09_ratios")
    page.locator("tr", has_text="Debt-to-Equity F22").locator("button.value").last.click()
    for text in ["Short-Term Borrowings", "Long-Term Borrowings", "Current Portion of Long-Term Debt", "Total Debt", "lease liabilities are excluded"]:
        expect(page.get_by_role("dialog")).to_contain_text(text)
    shot("10_trace_de", full=False); page.keyboard.press("Escape"); ok("ratio groups, trend expansion, D/E trace")
    page.get_by_role("tab", name="Trends").click(); expect(page.locator(".recharts-surface").nth(5)).to_be_visible(); shot("11_trends"); ok("trend charts")
    page.get_by_role("tab", name="Compare years").click()
    page.get_by_label("Base year").select_option("2022")
    expect(page.get_by_text("Conventionally deteriorating").first).to_be_visible(); shot("12_compare"); ok("compare years")
    page.get_by_label("From", exact=True).select_option("2023")
    page.get_by_role("tab", name="Ratios").click(); page.get_by_role("tab", name="Growth").click()
    expect(page.get_by_text("FY2023–FY2026").first).to_be_visible(); ok("multi-year selection and CAGR")
    page.get_by_role("tab", name="Valuation").click(); expect(page.get_by_text("Enterprise Value").first).to_be_visible(); shot("13_valuation"); ok("valuation")
    page.get_by_role("tab", name="Risk indicators").click(); expect(page.get_by_text("Why it may matter").first).to_be_visible(); shot("14_risks"); ok("risk indicators")
    page.get_by_role("tab", name="Missing data").click(); shot("15_missing")

    page.get_by_role("navigation").get_by_role("link", name="Report", exact=True).click()
    expect(page.get_by_text("15. Methodology limitations")).to_be_visible()
    with page.expect_download() as dl:
        page.get_by_role("link", name="Download PDF").click()
    pdf = SHOTS / "citadel.pdf"; dl.value.save_as(pdf)
    assert pdf.read_bytes().startswith(b"%PDF"); ok("report and PDF download")
    shot("16_report")
    page.get_by_role("button", name="Expand all").click(); expect(page.locator(".appendix").first).to_be_visible()
    page.emulate_media(media="print"); page.pdf(path=str(SHOTS / "print.pdf"), prefer_css_page_size=True); page.emulate_media(media="screen"); ok("print layout")

    # ---- incomplete / unusual companies render
    page.goto(f"{BASE}/analysis")
    names = ["Boreal", "Deltaway", "Emberline", "Fathom", "Gingko", "Harbor", "Aranya"]
    for n in names:
        page.goto(f"{BASE}/analysis")
        page.locator("tbody a", has_text=n).click()
        for tab in ["Ratios", "Trends", "Compare years", "Valuation", "Risk indicators", "Missing data"]:
            page.get_by_role("tab", name=tab).click(); page.wait_for_load_state("networkidle")
        page.get_by_role("navigation").get_by_role("link", name="Report", exact=True).click()
        expect(page.get_by_text("15. Methodology limitations")).to_be_visible()
    page.get_by_label("Basis", exact=True).select_option("standalone")
    expect(page.get_by_text("FICTIONAL Annual Report FY2024 (standalone)").first).to_be_visible(); ok("all sample companies render, standalone basis switch")

    # ---- users, viewer role, deletion
    page.goto(f"{BASE}/settings")
    page.get_by_label("Name", exact=True).fill("Viewer"); page.get_by_label("Email", exact=True).fill("viewer@example.test")
    page.get_by_label("Role", exact=True).select_option("viewer"); page.get_by_label("Initial password").fill("viewer-password-1")
    page.get_by_role("button", name="Create user").click(); expect(page.get_by_role("cell", name="viewer@example.test")).to_be_visible()
    shot("17_settings"); ok("user administration")
    page.goto(f"{BASE}/companies")
    page.locator("tr", has_text=NAME).get_by_role("button", name="Archive").click()
    expect(page.get_by_role("dialog").get_by_role("button", name="Archive company")).to_be_disabled()
    page.get_by_role("dialog").locator("input").fill(NAME)
    page.get_by_role("dialog").get_by_role("button", name="Archive company").click()
    expect(page.get_by_text(NAME)).to_have_count(0); ok("archive with typed confirmation (admin only)")
    page.get_by_label("Show archived companies").check()
    expect(page.locator("tr", has_text=NAME)).to_have_count(1); ok("archived company still exists and is visible to admin")
    page.locator("tr", has_text=NAME).get_by_role("button", name="Restore").click()
    page.get_by_label("Show archived companies").uncheck()
    expect(page.locator("tr", has_text=NAME)).to_have_count(1); ok("restore")

    page.set_viewport_size({"width": 390, "height": 800})
    for path in ["/", "/companies", "/analysis/1", "/companies/1", "/statements/1?tab=entry", "/reports/1"]:
        page.goto(BASE + path); page.wait_for_load_state("networkidle")
        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= 391, f"horizontal overflow on {path}: {width}"
    shot("18_mobile", full=False); ok("narrow screen has no page-level horizontal scroll")
    page.set_viewport_size({"width": 1440, "height": 900})

    page.goto(BASE)
    page.get_by_role("button", name="Sign out").click()
    page.get_by_label("Email").fill("viewer@example.test"); page.get_by_label("Password").fill("viewer-password-1")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
    expect(page.get_by_role("link", name="Add Company")).to_have_count(0)
    page.goto(f"{BASE}/statements/1"); expect(page.get_by_role("tab", name="Financial years")).to_be_visible()
    expect(page.get_by_role("tab", name="Import file")).to_have_count(0); ok("viewer is read-only")
    browser.close()

unexpected = [c for c in console if "401" not in c and "422" not in c]
print(f"\n{len(passed)} workflow checks passed")
print("Console problems:", len(unexpected))
for c in unexpected[:20]:
    print("  ", c[:300])
sys.exit(1 if unexpected else 0)
