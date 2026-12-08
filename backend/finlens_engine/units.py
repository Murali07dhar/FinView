"""Unit normalization. Units are always declared explicitly, never inferred."""
from decimal import Decimal

UNIT_MULTIPLIERS: dict[str, Decimal] = {
    "absolute": Decimal(1),
    "thousands": Decimal(1_000),
    "lakhs": Decimal(100_000),
    "millions": Decimal(1_000_000),
    "crores": Decimal(10_000_000),
    "billions": Decimal(1_000_000_000),
}


def multiplier(unit: str) -> Decimal:
    try:
        return UNIT_MULTIPLIERS[unit]
    except KeyError:
        raise ValueError(f"Unknown reporting unit: {unit!r}") from None


def normalize(amount: Decimal, unit: str) -> Decimal:
    """Convert an amount stated in `unit` into absolute units."""
    return amount * multiplier(unit)
