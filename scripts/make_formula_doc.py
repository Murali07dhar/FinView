"""Regenerates docs/FORMULAS.md from the engine registry."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from finlens_engine.formulas import ALIASES, REGISTRY  # noqa: E402
from finlens_engine.scores import SCORES  # noqa: E402

CATEGORIES = {"statement": "Statement figures", "liquidity": "Liquidity", "profitability": "Profitability",
              "leverage": "Debt and solvency", "efficiency": "Operational efficiency", "growth": "Growth",
              "cashflow": "Cash flow", "earnings_quality": "Earnings quality (V2)", "shareholder": "Shares and payout (V2)",
              "valuation": "Valuation"}
lines = ["# Implemented formulas", "", "Generated from `backend/finlens_engine/formulas.py` (`make formulas`).", "",
         "`D01`-`D10` and `FCF` are IDs added for statement and derived figures so that they are traceable too.",
         "Every function receives a `Context` that resolves inputs, applies the missing-value policy, normalises",
         "units and records the trace. Results are N/A or N/M with a reason, never zero or infinity.", "",
         "Output formats: percent 2 dp, multiple 2 dp with `x`, days 1 dp, currency in absolute units",
         "(the interface rescales to the chosen unit). Stored values keep 10 decimal places.", ""]
for key, title in CATEGORIES.items():
    lines += [f"## {title}", ""]
    for f in (x for x in REGISTRY.values() if x.category == key):
        lines += [f"### {f.id}: {f.name} (version {f.version})", "", f"- Definition: `{f.expression}`",
                  f"- Unit: {f.unit}", f"- Required inputs: {'; '.join(f.inputs)}", f"- Validation and edge cases: {f.edge_cases}"]
        if f.assumptions:
            lines.append(f"- Assumptions: {'; '.join(f.assumptions)}")
        lines.append(f"- Function: `{f.fn.__name__}`")
        lines.append("")
lines += ["## Aliases", ""] + [f"- `{a}` is an alias of `{b}`: asking for {a} returns the {b} result. It is not a second metric." for a, b in ALIASES.items()] + [""]
lines += ["## Scores and decompositions (V2.0)", "",
          "Each result carries the same trace as a formula (inputs, steps, assumptions, warnings, version), plus its components, "
          "signals, zone (Altman only) and a plain-language account of what moved since the previous year. There is no composite "
          "or blended score and no verdict colour.", ""]
for d in SCORES.values():
    lines += [f"### {d.id}: {d.name} (version {d.version})", "", f"- Variant: {d.variant}", f"- Definition: `{d.expression}`",
              f"- Required inputs: {'; '.join(d.inputs)}", f"- Validation and edge cases: {d.edge_cases}", f"- Source: {d.citation}"]
    if d.assumptions:
        lines.append(f"- Assumptions: {'; '.join(d.assumptions)}")
    lines += [f"- Function: `{d.fn.__name__}`", ""]
(ROOT / "docs" / "FORMULAS.md").write_text("\n".join(lines))
print(len(REGISTRY), "formulas and", len(SCORES), "scores documented")
