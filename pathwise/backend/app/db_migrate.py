"""Tiny, idempotent schema upgrader.

`Base.metadata.create_all` creates missing TABLES but never adds columns to
tables that already exist. Anyone who set the project up before the lesson
video / performance-prediction features were added therefore needs these
columns added in place - this does it automatically on startup (works on
MySQL and SQLite), so no manual SQL and no data loss.
"""
from sqlalchemy import inspect, text

ADDED_COLUMNS = {
    "lessons": [
        ("video_url", "VARCHAR(500) NULL"),
        ("video_duration_seconds", "INTEGER NOT NULL DEFAULT 0"),
    ],
    "recommendations": [
        ("predicted_score", "FLOAT NULL"),
    ],
}


def ensure_schema(engine) -> list:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    added = []
    with engine.begin() as conn:
        for table, cols in ADDED_COLUMNS.items():
            if table not in tables:
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in cols:
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                    added.append(f"{table}.{name}")
    return added
