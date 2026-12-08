"""Settings from environment variables (optionally loaded from backend/.env)."""
import os
from decimal import Decimal
from pathlib import Path

from finlens_engine.crosschecks import Tolerances

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_env_file():
    path = BACKEND_DIR / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()


class Settings:
    def __init__(self):
        self.database_url = os.environ.get("DATABASE_URL") or f"sqlite:///{BACKEND_DIR / 'finlens.db'}"
        self.session_ttl_hours = int(os.environ.get("SESSION_TTL_HOURS", "12"))
        self.cookie_secure = os.environ.get("COOKIE_SECURE", "false").lower() == "true"
        self.allowed_hosts = [h.strip() for h in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
        self.max_upload_bytes = int(os.environ.get("MAX_UPLOAD_BYTES", str(2 * 1024 * 1024)))
        self.max_import_rows = int(os.environ.get("MAX_IMPORT_ROWS", "200"))
        d = lambda name, default: Decimal(os.environ.get(name, default))
        # Data-quality cross-check tolerances (warnings only). See docs/DECISIONS.md.
        self.tolerances = Tolerances(
            abs_units=d("TOLERANCE_ABS_UNITS", "1"), identity_rel=d("TOLERANCE_IDENTITY_REL", "0.005"),
            ebit_rel=d("TOLERANCE_EBIT_REL", "0.02"), market_cap_rel=d("TOLERANCE_MARKET_CAP_REL", "0.10"),
            eps_rel=d("TOLERANCE_EPS_REL", "0.05"))
        # Decision D4: no default. The Beneish M-Score is shown raw until the owner sets a cutoff here.
        cutoff = os.environ.get("BENEISH_CUTOFF", "").strip()
        self.beneish_cutoff = Decimal(cutoff) if cutoff else None
        self.frontend_dist = Path(os.environ.get("FRONTEND_DIST") or BACKEND_DIR.parent / "frontend" / "dist")


settings = Settings()
