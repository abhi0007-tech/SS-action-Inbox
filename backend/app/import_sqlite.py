"""Import legacy SQLite records into an empty PostgreSQL database."""
from pathlib import Path

from sqlalchemy import MetaData, create_engine, func, select, text

from .database import Base
from . import models  # Register all application tables.


def import_sqlite(source_path, target_engine):
    source_path = Path(source_path).resolve()
    if not source_path.is_file():
        raise ValueError("The source SQLite file does not exist.")
    if target_engine.dialect.name != "postgresql":
        raise ValueError("The destination must be PostgreSQL.")
    # Read-only mode guarantees that importing cannot change the original file.
    source_engine = create_engine(f"sqlite:///file:{source_path.as_posix()}?mode=ro&uri=true")
    counts = {}
    try:
        source_metadata = MetaData()
        source_metadata.reflect(source_engine)
        if not {"screenshots", "tasks"}.issubset(source_metadata.tables):
            raise ValueError("Source is not a Screenshot Action Inbox database.")
        with source_engine.connect() as source, target_engine.begin() as target:
            Base.metadata.create_all(target)
            for table in Base.metadata.sorted_tables:
                if target.scalar(select(func.count()).select_from(table)):
                    raise ValueError("Destination contains app data. Import requires an empty database.")
            for table in Base.metadata.sorted_tables:
                old_table = source_metadata.tables.get(table.name)
                if old_table is None:
                    continue  # Pre-authentication databases have no users/sessions.
                rows = [dict(row) for row in source.execute(select(old_table)).mappings()]
                if rows:
                    values = [{column.name: row[column.name] for column in table.columns
                               if column.name in row} for row in rows]
                    target.execute(table.insert(), values)
                counts[table.name] = len(rows)
                # Imported integer IDs must not collide with future inserts.
                if table.name in {"users", "tasks"}:
                    highest = target.scalar(select(func.max(table.c.id)))
                    target.execute(text("SELECT setval(pg_get_serial_sequence(:table, 'id'), :value, :called)"),
                                   {"table": table.name, "value": max(highest or 1, 1), "called": highest is not None})
    finally:
        source_engine.dispose()
    return counts
