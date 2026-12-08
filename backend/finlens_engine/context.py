"""Evaluation context: resolves inputs, applies the shared missing-value policy,
and records the calculation trace."""
from decimal import Decimal

from .fields import FIELD_MAP
from .crosschecks import market_checks
from .model import Dataset, MarketData, Period
from .units import multiplier

ZERO = Decimal(0)

DEBT_KEYS = ("st_borrowings", "lt_borrowings", "current_lt_debt")
EQUITY_KEYS = ("total_equity", "parent_equity", "minority_interest")


class Unavailable(Exception):
    """A result cannot be produced. status is 'na' (N/A) or 'nm' (N/M)."""

    def __init__(self, status: str, code: str, reason: str):
        super().__init__(reason)
        self.status, self.code, self.reason = status, code, reason


class Context:
    def __init__(self, dataset: Dataset, fiscal_year: int | None, start_year: int | None = None,
                 market: MarketData | None = None):
        self.dataset = dataset
        self.fy = fiscal_year
        self.start_year = start_year
        self.market = market
        self.inputs: list[dict] = []
        self.steps: list[dict] = []
        self.assumptions: list[str] = []
        self.warnings: list[str] = []
        self.problems: list[Unavailable] = []
        self.method: str | None = None
        self.estimated = False
        self.low_confidence: list[str] = []

    def absorb(self, other: "Context", problems: bool = True):
        """Merge another context's trace into this one (used by results built from several years or parts)."""
        for entry in other.inputs:
            if entry not in self.inputs:
                self.inputs.append(entry)
        for entry in other.steps:
            if entry not in self.steps:
                self.steps.append(entry)
        for a in other.assumptions:
            self.assume(a)
        for w in other.warnings:
            self.warn(w)
        if problems:
            for pr in other.problems:
                self.problem(pr.status, pr.code, pr.reason)
        self.estimated = self.estimated or other.estimated

    # ---- bookkeeping -------------------------------------------------------
    def warn(self, msg: str):
        if msg not in self.warnings:
            self.warnings.append(msg)

    def assume(self, msg: str):
        if msg not in self.assumptions:
            self.assumptions.append(msg)

    def problem(self, status: str, code: str, reason: str):
        if all(p.reason != reason for p in self.problems):
            self.problems.append(Unavailable(status, code, reason))

    def require(self):
        """Raise if any input could not be resolved, naming every one of them."""
        if not self.problems:
            return
        status = "nm" if all(p.status == "nm" for p in self.problems) else "na"
        first = next(p for p in self.problems if p.status == status)
        raise Unavailable(status, first.code, "; ".join(p.reason for p in self.problems))

    def fail(self, status: str, code: str, reason: str):
        raise Unavailable(status, code, reason)

    def step(self, label: str, expression: str, value: Decimal, unit: str = "currency"):
        entry = {"label": label, "expression": expression, "value": str(value), "unit": unit}
        if entry not in self.steps:
            self.steps.append(entry)

    def divide(self, num: Decimal, den: Decimal, den_label: str) -> Decimal:
        if den == 0:
            self.fail("na", "ZERO_DENOMINATOR", f"Denominator is zero: {den_label}")
        return num / den

    # ---- input resolution --------------------------------------------------
    def period(self, year: int) -> Period | None:
        p = self.dataset.periods.get(year)
        if p is None:
            self.problem("na", "MISSING_PERIOD",
                         f"No {self.dataset.basis} financial data for FY{year}")
        elif p.source.get("data_nature") == "estimated":
            self.estimated = True
            self.warn(f"FY{year} dataset is marked as estimated")
        return p

    def peek(self, key: str, year: int) -> str:
        p = self.dataset.periods.get(year)
        return p.get(key).status if p else "missing"

    def value(self, key: str, year: int | None = None, role: str = "current",
              nil_if_na: bool = False) -> Decimal | None:
        """Normalised value of one field, or None after recording why not."""
        year = self.fy if year is None else year
        field = FIELD_MAP[key]
        p = self.period(year)
        if p is None:
            return None
        v = p.get(key)
        status = v.status
        base_key = key.removeprefix("opening_")
        standalone_nci = (base_key == "minority_interest" and p.basis == "standalone"
                          and status in ("missing", "not_applicable"))
        if standalone_nci:
            status, nil_if_na = "not_applicable", True

        normalised = None
        if status in ("value", "estimated"):
            scale = (multiplier(p.unit) if field.kind == "money"
                     else multiplier(p.share_unit) if field.kind == "shares" else Decimal(1))
            normalised = v.amount * scale
        elif status == "not_applicable" and nil_if_na and field.nil_if_not_applicable:
            normalised = ZERO
            self.assume(f"{field.label} (FY{year}) "
                        + ("does not exist on a standalone basis" if standalone_nci else "is marked Not Applicable")
                        + " and is included as nil")

        entry = {
            "key": key, "label": field.label, "fiscal_year": year, "role": role, "status": status,
            "raw_value": None if v.amount is None else str(v.amount),
            "reporting_unit": (p.unit if field.kind == "money" else p.share_unit if field.kind == "shares" else "per share"),
            "value": None if normalised is None else str(normalised),
            "unit": "currency" if field.kind == "money" else field.kind,
            "currency": p.currency, "source": dict(p.source),
        }
        confirmation = p.confirmations.get(key)
        if confirmation:
            entry["confirmation"] = dict(confirmation)
            self.assume(f"{field.label} (FY{year}) is a reported zero confirmed by {confirmation['confirmed_by']} "
                        f"on {confirmation['confirmed_at'][:10]} ({confirmation['kind'].replace('_', ' ')})")
        if entry not in self.inputs:
            self.inputs.append(entry)

        if status == "estimated":
            self.estimated = True
            self.warn(f"{field.label} (FY{year}) is an estimate")
        if normalised is not None:
            return normalised
        if status == "not_applicable":
            self.problem("na", "NOT_APPLICABLE", f"Marked Not Applicable: {field.label} (FY{year})")
        elif status == "not_meaningful":
            self.problem("nm", "INPUT_NOT_MEANINGFUL", f"Marked Not Meaningful: {field.label} (FY{year})")
        else:
            self.problem("na", "MISSING_INPUT", f"Missing input: {field.label} (FY{year})")
        return None

    def balance_source(self, role: str, keys: tuple[str, ...], label: str) -> tuple[int, str] | None:
        """Where a closing or opening balance comes from: (year, key prefix).

        Explicit opening balances on the current year take precedence over the
        prior year's closing balances. Closing balances are never substituted.
        """
        if self.period(self.fy) is None:
            return None
        if role == "closing":
            return self.fy, ""
        current = self.dataset.periods[self.fy]
        prior = self.dataset.periods.get(self.fy - 1)
        if any(current.get(f"opening_{k}").status != "missing" for k in keys):
            self.assume(f"Opening {label} taken from the explicitly entered FY{self.fy} opening balance")
            if prior is not None:
                for k in keys:
                    a, b = current.get(f"opening_{k}"), prior.get(k)
                    if a.amount is not None and b.amount is not None and (
                            a.amount * multiplier(current.unit) != b.amount * multiplier(prior.unit)):
                        self.warn(f"Explicit opening {FIELD_MAP[k].label} differs from FY{self.fy - 1} closing balance")
            return self.fy, "opening_"
        if prior is None:
            self.problem("na", "NO_OPENING_BALANCE",
                         f"Opening balance unavailable for {label}: no FY{self.fy - 1} {self.dataset.basis} data and "
                         f"no explicit opening balance entered (closing balance is not substituted)")
            return None
        if prior.currency != current.currency:
            self.problem("na", "CURRENCY_MISMATCH",
                         f"FY{self.fy - 1} is reported in {prior.currency} but FY{self.fy} in {current.currency}")
            return None
        self.assume(f"Opening {label} taken from FY{self.fy - 1} closing balance")
        return self.fy - 1, ""

    def balance(self, key: str, role: str = "closing", nil_if_na: bool = False) -> Decimal | None:
        src = self.balance_source(role, (key,), FIELD_MAP[key].label)
        if src is None:
            return None
        year, prefix = src
        return self.value(prefix + key, year, role, nil_if_na)

    def average(self, label: str, opening: Decimal | None, closing: Decimal | None) -> Decimal | None:
        if opening is None or closing is None:
            return None
        avg = (opening + closing) / 2
        self.step(f"Average {label}", f"({opening} + {closing}) / 2", avg)
        return avg

    def average_of(self, key: str) -> Decimal | None:
        closing = self.balance(key, "closing")
        opening = self.balance(key, "opening")
        return self.average(FIELD_MAP[key].label, opening, closing)

    # ---- derived figures ---------------------------------------------------
    def total_debt(self, role: str = "closing") -> Decimal | None:
        src = self.balance_source(role, DEBT_KEYS, "borrowings")
        if src is None:
            return None
        year, prefix = src
        presentation = self.dataset.periods[year].declaration("debt_presentation")
        keys = list(DEBT_KEYS)
        if presentation != "separate":
            keys.remove("current_lt_debt")
            where = "Short-Term" if presentation == "current_in_short_term" else "Long-Term"
            self.assume(f"FY{year}: current portion of long-term debt is already included in {where} Borrowings "
                        "and is not added again")
        parts = [self.value(prefix + k, year, role, nil_if_na=True) for k in keys]
        self.assume("Debt scope: borrowings only; lease liabilities and debt-like items (customer advances, deposit schemes, "
                    "gold on lease, other financial liabilities) are excluded and disclosed separately")
        if any(x is None for x in parts):
            return None
        total = sum(parts, ZERO)
        self.step(f"Total Debt ({role}, FY{self.fy})", " + ".join(str(x) for x in parts), total)
        return total

    def total_equity(self, role: str = "closing") -> Decimal | None:
        src = self.balance_source(role, EQUITY_KEYS, "total equity")
        if src is None:
            return None
        year, prefix = src
        reported_key = prefix + "total_equity"
        if self.peek(reported_key, year) not in ("missing", "not_applicable"):
            total = self.value(reported_key, year, role)
            self.assume("Total Equity is the reported total equity figure")
            return total
        parent = self.value(prefix + "parent_equity", year, role)
        nci = self.value(prefix + "minority_interest", year, role, nil_if_na=True)
        if parent is None or nci is None:
            return None
        total = parent + nci
        self.step(f"Total Equity ({role}, FY{self.fy})", f"{parent} + {nci}", total)
        self.assume("Total Equity derived as parent equity plus minority interest")
        return total

    def capital_employed(self, role: str) -> Decimal | None:
        assets = self.balance("total_assets", role)
        liabilities = self.balance("current_liabilities", role)
        if assets is None or liabilities is None:
            return None
        ce = assets - liabilities
        self.step(f"Capital Employed ({role})", f"{assets} - {liabilities}", ce)
        return ce

    def invested_capital(self, role: str) -> Decimal | None:
        debt = self.total_debt(role)
        equity = self.total_equity(role)
        cash = self.balance("cash", role)
        if debt is None or equity is None or cash is None:
            return None
        ic = debt + equity - cash
        self.step(f"Invested Capital ({role})", f"{debt} + {equity} - {cash}", ic)
        return ic

    def ebit(self, year: int | None = None) -> Decimal | None:
        year = self.fy if year is None else year
        p = self.period(year)
        if p is None:
            return None
        method = p.declaration("ebit_method")
        if method == "entered":
            v = self.value("ebit", year)
            treatment = p.declaration("ebit_other_income")
            if treatment == "included":
                self.warn(f"FY{year}: entered EBIT is declared to INCLUDE Other Income")
            elif treatment == "not_stated":
                self.warn(f"FY{year}: Other Income treatment in entered EBIT is not stated")
            else:
                self.assume(f"FY{year}: entered EBIT excludes Other Income")
            return v
        pbt = self.value("pbt", year)
        interest = self.value("interest_expense", year)
        other = self.value("other_income", year) if method == "pbt_plus_interest_less_other_income" else ZERO
        if pbt is None or interest is None or other is None:
            return None
        v = pbt + interest - other
        if method == "pbt_plus_interest":
            self.step(f"EBIT derived (FY{year})", f"{pbt} + {interest}", v)
            self.warn(f"FY{year}: EBIT is derived as PBT + Interest Expense and INCLUDES Other Income")
        else:
            self.step(f"EBIT derived (FY{year})", f"{pbt} + {interest} - {other}", v)
            self.assume(f"FY{year}: EBIT derived as PBT + Interest Expense - Other Income")
        return v

    def da(self, year: int | None = None) -> Decimal | None:
        year = self.fy if year is None else year
        p = self.period(year)
        if p is None:
            return None
        pl, cf = p.get("da"), p.get("da_cashflow")
        if pl.status != "missing":
            if pl.amount is not None and cf.amount is not None and pl.amount != cf.amount:
                self.warn(f"FY{year}: P&L D&A differs from the cash flow add-back; the P&L figure is used")
            return self.value("da", year)
        if cf.status != "missing":
            self.assume(f"FY{year}: D&A taken from the cash flow statement add-back (not disclosed in P&L)")
            return self.value("da_cashflow", year)
        self.problem("na", "MISSING_INPUT",
                     f"Missing input: Depreciation and Amortization (P&L) or cash flow D&A add-back (FY{year})")
        return None

    def ebitda(self, year: int | None = None) -> Decimal | None:
        year = self.fy if year is None else year
        ebit, da = self.ebit(year), self.da(year)
        if ebit is None or da is None:
            return None
        v = ebit + da
        self.step(f"EBITDA (FY{year})", f"{ebit} + {da}", v)
        return v

    def net_income_parent(self, year: int | None = None) -> Decimal | None:
        """Net income on the same basis as parent-attributable equity."""
        year = self.fy if year is None else year
        p = self.period(year)
        if p is None:
            return None
        if p.basis == "standalone":
            self.assume("Standalone basis: net income and shareholders' equity are the entity's own")
            return self.value("net_income", year)
        if (p.get("net_income_parent").status == "not_applicable"
                and p.get("minority_interest").status == "not_applicable"):
            self.assume(f"FY{year}: no non-controlling interest, so total net income is parent-attributable")
            return self.value("net_income", year)
        self.assume("Consolidated basis: parent-attributable net income and equity are used")
        return self.value("net_income_parent", year)

    def fcf(self, year: int | None = None) -> Decimal | None:
        year = self.fy if year is None else year
        ocf, capex = self.value("ocf", year), self.value("capex", year)
        if ocf is None or capex is None:
            return None
        v = ocf - capex
        self.step(f"Free Cash Flow (FY{year})", f"{ocf} - {capex}", v)
        return v

    def credit_purchases(self) -> Decimal | None:
        """F33/F37 hierarchy: disclosed purchases, estimate, then COGS proxy."""
        p = self.period(self.fy)
        if p is None:
            return None
        disclosed = p.get("purchases_stock_in_trade")
        if disclosed.amount is not None:
            if p.declaration("purchases_suitable") == "yes":
                self.method = "Purchases of Stock-in-Trade (reported)"
                return self.value("purchases_stock_in_trade")
            self.assume("Purchases of Stock-in-Trade is disclosed but not marked suitable as total credit "
                        "purchases, so it is not used")
        cogs = self.value("cogs")
        # Probe inventory movement without recording failures: absence triggers the proxy.
        snapshot = (len(self.problems), len(self.inputs), len(self.steps), len(self.assumptions), len(self.warnings))
        closing = self.balance("inventory", "closing")
        opening = self.balance("inventory", "opening")
        self.estimated = True
        if closing is None or opening is None:
            for lst, n in zip((self.problems, self.inputs, self.steps, self.assumptions, self.warnings), snapshot):
                del lst[n:]
            if cogs is None:
                return None
            self.method = "COGS-only proxy (estimated)"
            self.warn("Credit purchases ESTIMATED using COGS only because inventory movement data is unavailable")
            return cogs
        if cogs is None:
            return None
        estimate = cogs + closing - opening
        self.method = "Estimated: COGS + closing inventory - opening inventory"
        self.warn("Credit purchases are ESTIMATED from COGS and inventory movement")
        self.step("Estimated purchases", f"{cogs} + {closing} - {opening}", estimate)
        return estimate

    # ---- market data -------------------------------------------------------
    def market_value(self, key: str, label: str) -> Decimal | None:
        m = self.market
        if m is None:
            self.problem("na", "NO_MARKET_DATA", f"Missing market data: {label}")
            return None
        raw = getattr(m, key)
        unit = m.market_cap_unit if key == "market_cap" else "absolute"
        value = None if raw is None else raw * multiplier(unit)
        self.inputs.append({
            "key": key, "label": label, "fiscal_year": None, "role": "market",
            "status": "missing" if raw is None else ("estimated" if key == "expected_eps" else "value"),
            "raw_value": None if raw is None else str(raw),
            "reporting_unit": unit if key == "market_cap" else "per share",
            "value": None if value is None else str(value),
            "unit": "currency" if key == "market_cap" else "per_share", "currency": m.currency,
            "source": {"market_data_id": m.id, "as_of": m.as_of.isoformat(), "source_ref": m.source,
                       **({"estimate_label": m.expected_eps_label} if key == "expected_eps" else {})},
        })
        if value is None:
            self.problem("na", "MISSING_INPUT", f"Missing market data: {label}")
        return value

    def check_market_vs_financials(self):
        """Valuation formulas combine market data with one annual period."""
        p = self.dataset.periods.get(self.fy)
        m = self.market
        if p is None or m is None:
            return
        if p.currency != m.currency:
            self.problem("na", "CURRENCY_MISMATCH",
                         f"Market data is in {m.currency} but FY{self.fy} statements are in {p.currency}")
        self.assume(f"Market data dated {m.as_of.isoformat()} is combined with annual FY{self.fy} figures "
                    "(not trailing twelve months)")
        for check in market_checks(m, p, self.dataset.settings.tolerances):
            if check["level"] == "warning":
                self.warn(check["message"])
        if p.period_end and m.as_of < p.period_end:
            self.warn(f"Market data date precedes the FY{self.fy} period end ({p.period_end.isoformat()})")
