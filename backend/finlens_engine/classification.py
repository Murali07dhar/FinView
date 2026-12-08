"""Structured company classification (V1.1, requirement 1.1.6).

The sub-industry list is deliberately a plain, editable table: it is the controlled vocabulary the
peer-discovery work (V4) will match on. It is a working list, not an official taxonomy. Add or rename
entries here; existing companies keep the text they were saved with and are flagged if it is no
longer on the list.
"""
from decimal import Decimal, InvalidOperation

LISTING_STATUSES = {
    "listed": "Listed",
    "unlisted": "Unlisted (private or unlisted public)",
    "delisted": "Delisted",
}
MANUFACTURER_FLAGS = {
    "manufacturer": "Manufacturer",
    "non_manufacturer": "Non-manufacturer",
}

# industry group -> sub-industries
SUB_INDUSTRY_GROUPS: dict[str, list[str]] = {
    "Consumer discretionary": [
        "Jewellery and watches retail", "Jewellery manufacturing", "Apparel retail", "Apparel manufacturing",
        "Footwear", "Home furnishings and appliances", "Consumer electronics", "Automobiles: passenger",
        "Automobiles: commercial", "Two and three wheelers", "Auto components", "Hotels and resorts",
        "Restaurants and quick service", "Leisure and entertainment", "Education services", "E-commerce retail",
        "Department stores and hypermarkets",
    ],
    "Consumer staples": [
        "Packaged foods", "Beverages: non-alcoholic", "Beverages: alcoholic", "Tobacco", "Agricultural products",
        "Edible oils and sugar", "Household products", "Personal care", "Food and staples retail",
    ],
    "Healthcare": [
        "Pharmaceuticals: formulations", "Pharmaceuticals: active ingredients", "Hospitals and diagnostics",
        "Medical devices", "Contract research and manufacturing",
    ],
    "Industrials": [
        "Capital goods and machinery", "Electrical equipment", "Construction and engineering", "Defence and aerospace",
        "Building materials and cement", "Logistics and transportation", "Airlines", "Shipping and ports",
        "Railways equipment", "Business and professional services", "Packaging",
    ],
    "Materials": [
        "Steel", "Non-ferrous metals and mining", "Specialty chemicals", "Commodity chemicals", "Fertilisers and agrochemicals",
        "Paper and forest products", "Plastics and polymers", "Textiles",
    ],
    "Energy and utilities": [
        "Oil and gas: exploration and production", "Oil and gas: refining and marketing", "Gas distribution",
        "Coal", "Power generation: thermal", "Power generation: renewable", "Power transmission and distribution",
        "Water and waste management",
    ],
    "Information technology and communication": [
        "IT services", "Software products", "Semiconductors and electronics manufacturing", "Telecom services",
        "Telecom equipment", "Media and broadcasting", "Internet platforms",
    ],
    "Real estate and infrastructure": [
        "Real estate development", "Real estate investment trusts", "Roads and infrastructure concessions", "Airports",
    ],
    "Financials (ratios withheld in V1)": [
        "Banks", "Non-banking finance companies", "Insurance", "Asset management and brokerage",
    ],
    "Other": ["Diversified conglomerate", "Other (describe in business description)"],
}
SUB_INDUSTRIES: list[str] = [s for group in SUB_INDUSTRY_GROUPS.values() for s in group]

MAX_SEGMENTS = 20
ONE_HUNDRED = Decimal(100)


def check_segment_mix(raw) -> tuple[list[dict], list[str]]:
    """Validate a segment mix: a list of {name, share_percent}. Returns (clean list, error messages).

    Names are free text. Shares are percentages of revenue between 0 and 100 and may not add to more
    than 100. A total below 100 is allowed (segments not listed), and is never padded or inferred.
    """
    if raw in (None, ""):
        return [], []
    if not isinstance(raw, list):
        return [], ["Segment mix must be a list of segments"]
    if len(raw) > MAX_SEGMENTS:
        return [], [f"At most {MAX_SEGMENTS} segments"]
    clean, errors, seen, total = [], [], set(), Decimal(0)
    for i, row in enumerate(raw, start=1):
        if not isinstance(row, dict):
            errors.append(f"Segment {i}: invalid entry")
            continue
        name = str(row.get("name") or "").strip()
        share_text = str(row.get("share_percent") if row.get("share_percent") is not None else "").strip()
        if not name:
            errors.append(f"Segment {i}: a name is required")
            continue
        if len(name) > 120:
            errors.append(f"Segment {i}: name is longer than 120 characters")
            continue
        if name.lower() in seen:
            errors.append(f"Segment '{name}' is listed twice")
            continue
        seen.add(name.lower())
        try:
            if not share_text.isascii():
                raise InvalidOperation
            share = Decimal(share_text)
            if not share.is_finite():
                raise InvalidOperation
        except InvalidOperation:
            errors.append(f"Segment '{name}': share of revenue must be a number")
            continue
        if not Decimal(0) <= share <= ONE_HUNDRED:
            errors.append(f"Segment '{name}': share of revenue must be between 0 and 100")
            continue
        total += share
        clean.append({"name": name, "share_percent": format(share.normalize(), "f")})
    if not errors and total > ONE_HUNDRED:
        errors.append(f"Segment shares add up to {format(total.normalize(), 'f')}%, which is more than 100%")
    return clean, errors
