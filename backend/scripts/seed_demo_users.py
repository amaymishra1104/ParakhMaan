#!/usr/bin/env python
"""Idempotently initialize DB tables and create demo accounts + demo sample records."""

from __future__ import annotations

import os
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.api import defects, demo  # noqa: E402
from app.api.auth import ensure_demo_accounts  # noqa: E402
from app.core.database import Base, SessionLocal, engine, run_lightweight_migrations  # noqa: E402


def main() -> int:
    Base.metadata.create_all(bind=engine)
    run_lightweight_migrations()
    db = SessionLocal()
    try:
        accounts = ensure_demo_accounts(db)
        demo.seed_demo_data(db)
        defects.seed_defect_demo_data(db)
        print("Demo accounts ready:", ", ".join(accounts))
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
