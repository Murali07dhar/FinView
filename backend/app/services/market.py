from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from finlens_engine.model import MarketData

from ..models import MarketEntry


def latest_market(db: Session, company_id: int) -> MarketEntry | None:
    return db.scalar(select(MarketEntry).where(MarketEntry.company_id == company_id, MarketEntry.deleted_at.is_(None))
                     .order_by(MarketEntry.as_of.desc(), MarketEntry.id.desc()).limit(1))


def to_engine(e: MarketEntry | None) -> MarketData | None:
    if e is None:
        return None
    d = lambda x: None if x is None else Decimal(x)
    return MarketData(e.as_of, e.currency, e.source, d(e.share_price), d(e.market_cap), e.market_cap_unit,
                      d(e.expected_eps), e.expected_eps_label, e.id)
