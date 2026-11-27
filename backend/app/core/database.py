from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import get_settings

settings = get_settings()

connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)

if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def ensure_schema_columns():
    """Safely adds new columns to existing tables when upgrading SQLite/PostgreSQL schemas."""
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    migrations = {
        "customer_orders": [
            ("latest_safe_procurement_date", "DATE"),
        ],
        "alerts": [
            ("status", "VARCHAR(32) NOT NULL DEFAULT 'OPEN'"),
            ("source", "VARCHAR(100) NOT NULL DEFAULT 'system'"),
            ("resolved_at", "TIMESTAMP"),
            ("resolution_note", "TEXT"),
        ],
    }
    with engine.begin() as conn:
        for table, cols in migrations.items():
            if table not in existing_tables:
                continue
            existing_cols = {c["name"] for c in insp.get_columns(table)}
            for col_name, col_type in cols:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
