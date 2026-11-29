"""Regenerates docs/FORMULAS.md from the engine registry."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from finlens_engine.formulas import REGISTRY  # noqa: E402

CATEGORIES = {"statement": "Statement figures", "liquidity": "Liquidity", "profitability": "Profitability",
              "leverage": "Debt and solvency", "efficiency": "Operational efficiency", "growth": "Growth",
              "cashflow": "Cash flow", "valuation": "Valuation"}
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
(ROOT / "docs" / "FORMULAS.md").write_text("\n".join(lines))
print(len(REGISTRY), "formulas documented")
