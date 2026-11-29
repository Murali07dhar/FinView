"""Administration commands:  python -m app.cli <init-db|create-user|seed-sample>"""
import argparse
import getpass
import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from .config import BACKEND_DIR
from .db import SessionLocal
from .models import User
from .security import ROLES, hash_password
from .seed import seed


def init_db():
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="create or upgrade the database schema")
    user = sub.add_parser("create-user", help="create a user (password prompted, or FINLENS_PASSWORD)")
    user.add_argument("--email", required=True)
    user.add_argument("--name", required=True)
    user.add_argument("--role", choices=ROLES, default="analyst")
    sub.add_parser("seed-sample", help="load the fictional sample companies")
    args = parser.parse_args(argv)

    if args.cmd == "init-db":
        init_db()
        print("Database is up to date.")
        return
    with SessionLocal() as db:
        if args.cmd == "create-user":
            email = args.email.strip().lower()
            if db.scalar(select(User).where(User.email == email)):
                sys.exit("A user with this email already exists")
            password = os.environ.get("FINLENS_PASSWORD")
            if not password:
                password = getpass.getpass("Password (min 10 characters): ")
                if getpass.getpass("Repeat password: ") != password:
                    sys.exit("Passwords do not match")
            try:
                db.add(User(email=email, name=args.name, role=args.role, password_hash=hash_password(password)))
            except ValueError as e:
                sys.exit(str(e))
            db.commit()
            print(f"Created {args.role} {email}")
        else:
            added = seed(db)
            print("Loaded: " + ", ".join(added) if added else "Sample companies already present.")


if __name__ == "__main__":
    main()
