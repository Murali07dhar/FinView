"""Settings from environment variables (optionally loaded from backend/.env)."""
import os
from pathlib import Path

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
        self.frontend_dist = Path(os.environ.get("FRONTEND_DIST") or BACKEND_DIR.parent / "frontend" / "dist")


settings = Settings()
