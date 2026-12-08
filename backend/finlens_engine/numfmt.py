"""One way to round and print numbers, used by tables, risk messages, history and the PDF."""
from decimal import ROUND_HALF_UP, Decimal, localcontext


def rounded(value: Decimal, places: int) -> Decimal:
    """Round half away from zero (2.665 -> 2.67). A result that rounds to zero is plain zero, never -0."""
    with localcontext() as ctx:
        ctx.prec = 80
        q = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return abs(q) if q == 0 else q


def fixed(value: Decimal, places: int, group: bool = True) -> str:
    """'2,665.50' style text from a Decimal, rounded half-up and without negative zero."""
    q = rounded(value, places)
    return f"{q:,}" if group else f"{q}"
