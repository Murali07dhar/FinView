"""Loads the FICTIONAL sample companies through the same validation as user input."""
import json
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select

from .models import Company, MarketEntry
from .services.datasets import check_dataset, write_version
from .services.snapshots import take_snapshot
from .config import BACKEND_DIR

SAMPLE_FILE = BACKEND_DIR.parent / "sample_data" / "sample_companies.json"
SEED_USER = "sample-data@finlens.local"


def seed(db) -> list[str]:
    data = json.loads(SAMPLE_FILE.read_text())
    added = []
    for item in data["companies"]:
        if db.scalar(select(Company).where(Company.name == item["company"]["name"])):
            continue
        company = Company(**item["company"], is_sample=True)
        db.add(company)
        db.flush()
        for ds in item["datasets"]:
            values = {k: (v if isinstance(v, dict) else {"status": "value", "amount": v})
                      for k, v in ds["values"].items()}
            checked = check_dataset(db, company, ds["meta"], values)
            if checked["errors"]:
                raise ValueError(f"{company.name} FY{ds['meta']['fiscal_year']}: {checked['errors']}")
            write_version(db, company, checked, SEED_USER, "sample")
            take_snapshot(db, company, SEED_USER,
                          f"Loaded FY{ds['meta']['fiscal_year']} {ds['meta']['basis']} v{checked['next_version_no']}")
        for m in item.get("market", []):
            db.add(MarketEntry(company_id=company.id, entered_by=SEED_USER,
                               **{**m, "as_of": date.fromisoformat(m["as_of"])}))
            take_snapshot(db, company, SEED_USER, "Loaded sample market data")
        added.append(company.name)
        db.commit()
    return added
