"""Rule-based warning indicators. Descriptive only: no scores and no invented thresholds."""
from .numfmt import fixed
from decimal import Decimal

from .formulas import INDUSTRY_BLOCKED, evaluate
from .units import multiplier

GENERAL_LIMIT = "This is an indicator for further review, not a finding of financial distress or fraud."


class _Rules:
    def __init__(self, dataset):
        self.ds = dataset
        self.cache = {}
        self.warnings: list[dict] = []
        self.skipped: list[dict] = []

    def r(self, fid, year):
        key = (fid, year)
        if key not in self.cache:
            self.cache[key] = evaluate(fid, self.ds, year)
        return self.cache[key]

    def num(self, fid, year) -> Decimal | None:
        res = self.r(fid, year)
        return Decimal(res["value"]) if res["status"] == "ok" else None

    def values(self, rule, fids, years) -> list[list[Decimal]] | None:
        out = [[self.num(f, y) for y in years] for f in fids]
        if any(v is None for row in out for v in row):
            reasons = sorted({self.r(f, y)["reason"] for f in fids for y in years if self.r(f, y)["status"] != "ok"})
            self.skipped.append({"rule_id": rule, "years": list(years), "reason": "; ".join(reasons)})
            return None
        return out

    def add(self, rule, title, kind, years, detected, figures, why, limitations, **extra):
        results = [self.r(f, y) for f, y in figures]
        sources = {}
        for res in results:
            for i in res["inputs"]:
                s = i["source"]
                if "version_id" in s:
                    sources[s["version_id"]] = s
        self.warnings.append({
            "rule_id": rule, "title": title, "type": kind, "years": list(years), "detected": detected,
            "figures": results, "why": why, "limitations": f"{limitations} {GENERAL_LIMIT}",
            "sources": list(sources.values()), "estimated": any(x["estimated"] for x in results), **extra,
        })


# R07 (V1.1): profitability is no longer one combined rule. Each measure is evaluated on its own.
# Operating margin is reported by R11, which carries the optional company threshold and the revenue
# context; it is evaluated here too so that it appears in the movements table, but it is not
# reported a second time.
PROFITABILITY_MEASURES = (
    ("F11", "GM", "Gross margin", "Gross margin"),
    ("F12", "OPM", "Operating margin", "Operating margin"),
    ("F13", "EBITDA", "EBITDA margin", "EBITDA margin"),
    ("F14", "NM", "Net margin", "Net margin"),
    ("F15", "ROA", "Return on assets", "ROA"),
    ("F16", "ROE", "Return on equity", "ROE"),
)
REPORTED_ELSEWHERE = {"F12": "R11"}


def _profitability(x, dataset, pair, moved):
    prev, y = pair
    movements = []
    for fid, code, name, short in PROFITABILITY_MEASURES:
        rule = f"R07.{code}"
        v = x.values(rule, [fid], pair)         # records a "could not be evaluated" entry on failure
        if v is None:
            reasons = sorted({x.r(fid, yy)["reason"] for yy in pair if x.r(fid, yy)["status"] != "ok"})
            movements.append({"formula_id": fid, "rule_id": rule, "measure": name, "short": short,
                              "direction": "not_evaluated", "reason": "; ".join(reasons)})
            continue
        before, after = v[0]
        direction = "declined" if after < before else "improved" if after > before else "unchanged"
        movements.append({"formula_id": fid, "rule_id": rule, "measure": name, "short": short, "direction": direction,
                          "from": x.r(fid, prev)["display"], "to": x.r(fid, y)["display"]})
    if not any(m["direction"] == "declined" and m["formula_id"] not in REPORTED_ELSEWHERE for m in movements):
        return
    evaluated = [m["formula_id"] for m in movements if m["direction"] != "not_evaluated"]
    for m in movements:
        if m["direction"] != "declined" or m["formula_id"] in REPORTED_ELSEWHERE:
            continue
        others = []
        for o in movements:
            if o is m:
                continue
            if o["direction"] == "not_evaluated":
                others.append(f"{o['short']} could not be evaluated")
            elif o["direction"] == "unchanged":
                others.append(f"{o['short']} was unchanged at {o['to']}")
            else:
                others.append(f"{o['short']} {o['direction']} (from {o['from']} to {o['to']})")
        detected = (f"{m['measure']} fell {moved(m['formula_id'])}. Over the same period the other profitability "
                    "measures were: " + "; ".join(others) + ".")
        x.add(m["rule_id"], f"{m['measure']} declined", "trend", pair, detected,
              [(f, yy) for f in evaluated for yy in pair],
              "Lower returns or margins can indicate pricing, cost or capital-efficiency pressure.",
              "Each profitability measure is checked separately and any decrease is listed, however small; "
              "operating margin is reported by R11. One-off items are not adjusted.",
              movements=[dict(o) for o in movements])


def _merge_skipped(skipped):
    """One row per rule and distinct reason, with the years merged."""
    groups: dict[tuple, dict] = {}
    for s in skipped:
        years, reason = sorted(set(s["years"])), s["reason"]
        if len(years) == 1:        # a single-year reason mentions that year and the one before it: say so generically
            y = years[0]
            reason = reason.replace(f"FY{y - 1}", "the prior year").replace(f"FY{y}", "that year")
        key = (s["rule_id"], reason)
        g = groups.setdefault(key, {"rule_id": s["rule_id"], "years": set(), "reasons": set(), "reason": reason})
        g["years"].update(years)
        g["reasons"].add(s["reason"])
    out = []
    for g in groups.values():
        original = next(iter(g["reasons"])) if len(g["reasons"]) == 1 and len(g["years"]) == 1 else g["reason"]
        out.append({"rule_id": g["rule_id"], "years": sorted(g["years"]), "reason": original})
    return sorted(out, key=lambda r: (r["rule_id"], r["years"]))


def evaluate_risks(dataset, years: list[int]) -> tuple[list[dict], list[dict]]:
    x = _Rules(dataset)
    blocked = dataset.settings.industry_class in INDUSTRY_BLOCKED
    def show(fid, y):
        """Money is quoted in that year's own reporting unit, as in the source filing."""
        res, p = x.r(fid, y), dataset.periods[y]
        if res["unit"] != "currency" or res["value"] is None:
            return res["display"]
        amount = Decimal(res["value"]) / multiplier(p.unit)
        return f"{p.currency} {fixed(amount, 2)}" + ("" if p.unit == "absolute" else f" {p.unit}")

    for y in years:
        # ---- single-year conditions
        if not blocked:
            if (v := x.values("R01", ["D09"], [y])) and v[0][0] < 0:
                x.add("R01", "Negative operating cash flow", "condition", [y],
                      f"Operating cash flow was {show('D09', y)} in FY{y}.", [("D09", y), ("D05", y)],
                      "Operations consumed cash, which then has to be funded from reserves, borrowing or equity.",
                      "Can reflect growth-related working capital build-up, seasonality or one-off items.")
            if (v := x.values("R02", ["FCF"], [y])) and v[0][0] < 0:
                x.add("R02", "Negative free cash flow", "condition", [y],
                      f"Free cash flow was {show('FCF', y)} in FY{y}.", [("FCF", y), ("D09", y), ("D10", y)],
                      "Operating cash flow did not cover capital expenditure.",
                      "Heavy investment phases commonly produce negative free cash flow.")
        if (v := x.values("R03", ["D08"], [y])) and v[0][0] < 0:
            x.add("R03", "Negative shareholders' equity", "condition", [y],
                  f"Shareholders' equity was {show('D08', y)} in FY{y}.", [("D08", y), ("D06", y), ("D07", y)],
                  "Recorded liabilities exceed recorded assets attributable to shareholders.",
                  "Buybacks, accumulated losses and accounting write-downs have different implications.")

        prev = y - 1
        if blocked or prev not in years:
            if not blocked:
                if prev in dataset.periods:
                    reason = (f"FY{prev} is recorded but outside the selected period, so year-on-year rules were not "
                              f"evaluated for FY{y}")
                elif y != years[0]:
                    reason = f"No FY{prev} data is recorded for a year-on-year comparison"
                else:
                    reason = None
                if reason:
                    x.skipped.append({"rule_id": "R04-R11", "years": [y], "reason": reason})
            continue
        pair = [prev, y]
        same_currency = dataset.periods[prev].currency == dataset.periods[y].currency
        if not same_currency:
            x.skipped.append({"rule_id": "R08, R10", "years": pair,
                              "reason": "Reporting currency differs between the years; amounts are not compared"})

        def moved(fid):
            return f"from {show(fid, prev)} in FY{prev} to {show(fid, y)} in FY{y}"

        def both(*fids):
            return [(f, yy) for f in fids for yy in pair]

        if (v := x.values("R04", ["F3"], pair)) and v[0][1] < v[0][0]:
            x.add("R04", "Current ratio declined", "trend", pair, f"Current ratio fell {moved('F3')}.",
                  both("F3"), "Less current-asset cover for obligations due within a year.",
                  "No threshold is applied; a decline may reflect efficient working capital management.")
        if (v := x.values("R05", ["F22"], pair)) and v[0][1] > v[0][0]:
            x.add("R05", "Debt-to-equity increased", "trend", pair, f"Debt-to-equity rose {moved('F22')}.",
                  both("F22", "D07", "D08"), "Reliance on borrowing increased relative to shareholders' funds.",
                  "Excludes lease liabilities. No threshold is applied.")
        if (v := x.values("R06", ["F25"], pair)) and v[0][1] < v[0][0]:
            x.add("R06", "Interest coverage fell", "trend", pair, f"Interest coverage fell {moved('F25')}.",
                  both("F25"), "Operating earnings cover interest cost by a smaller multiple.",
                  "No threshold is applied; capitalised interest is not captured.")
        _profitability(x, dataset, pair, moved)
        if same_currency and (v := x.values("R08", ["D01", "D05"], pair)) and v[0][1] > v[0][0] and v[1][1] < v[1][0]:
            x.add("R08", "Revenue increased while net income declined", "trend", pair,
                  f"Revenue rose {moved('D01')} while net income fell {moved('D05')}.", both("D01", "D05"),
                  "Growth did not translate into profit.", "Exceptional items, tax and financing changes can drive this.")
        if same_currency and (v := x.values("R10", ["D07", "D09"], pair)) and v[0][1] > v[0][0] and v[1][1] < v[1][0]:
            x.add("R10", "Debt increased while operating cash flow declined", "trend", pair,
                  f"Total debt rose {moved('D07')} while operating cash flow fell {moved('D09')}.",
                  both("D07", "D09"), "Borrowing grew as the cash available to service it shrank.",
                  "Excludes lease liabilities; borrowing may fund investment not yet producing cash.")
        if (v := x.values("R11", ["F12"], pair)) and v[0][1] < v[0][0]:
            drop = v[0][0] - v[0][1]
            threshold = dataset.settings.operating_margin_threshold_pp
            note = ""
            if threshold is not None:
                note = (f" This {'meets' if drop >= threshold else 'is below'} the company-configured threshold of "
                        f"{threshold} percentage points.")
            revenue = x.values("R11", ["D01"], pair)
            if same_currency and revenue and revenue[0][1] > revenue[0][0]:
                note += " Revenue increased over the same period."
            x.add("R11", "Operating margin declined", "trend", pair,
                  f"Operating margin fell {fixed(drop, 2)} percentage points, {moved('F12')}.{note}",
                  both("F12", "D01", "D03"), "Operating profit per unit of revenue decreased.",
                  "No approved definition of 'significant' exists"
                  + ("." if threshold is None else "; the threshold shown is a user setting."))

    # ---- R09: net income exceeding operating cash flow in consecutive years
    if not blocked:
        needed = max(1, dataset.settings.ni_ocf_years)
        streak: list[int] = []
        runs = []
        for y in years:
            v = x.values("R09", ["D05", "D09"], [y])
            hit = bool(v) and v[0][0] > v[1][0]
            if hit and (not streak or streak[-1] == y - 1):
                streak.append(y)
            else:
                runs.append(streak)
                streak = [y] if hit else []
        runs.append(streak)
        for run in runs:
            if len(run) >= needed:
                detail = "; ".join(f"FY{y}: net income {show('D05', y)} vs OCF {show('D09', y)}" for y in run)
                x.add("R09", "Net income consistently exceeded operating cash flow", "trend", run,
                      f"For {len(run)} consecutive year(s). {detail}.",
                      [(f, y) for y in run for f in ("D05", "D09")],
                      "Reported profit is not being matched by operating cash, which merits an earnings-quality review.",
                      f"'Consistently' means at least {needed} consecutive years (company setting). "
                      "Working capital cycles can explain the gap.")
    x.warnings.sort(key=lambda w: (-max(w["years"]), w["rule_id"]))
    return x.warnings, _merge_skipped(x.skipped)
