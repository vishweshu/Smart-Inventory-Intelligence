import os
import sys

# Ensure backend directory is on PYTHONPATH when running seed_data.py directly
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))

from app.core.database import Base, SessionLocal, engine
from app.services.seed_service import seed_database


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seeded = seed_database(db, force=True)
        print(f"STOCKPILOT AI database seeded successfully (force=True, result={seeded})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
