"""One-shot import of an offline SQLite owner database to an empty PostgreSQL database."""
from pathlib import Path
import sys

from sqlalchemy import create_engine, inspect, select, func, text
from backend.app import models
from backend.app.api.workspaces import Shelf
from backend.app.core.database import engine, Base


def migrate(source_path):
    source_path = Path(source_path).resolve(strict=True)
    if engine.dialect.name != "postgresql":
        raise ValueError("DATABASE_URL must point at PostgreSQL")
    src = create_engine("sqlite:///" + str(source_path))
    counts = {}
    try:
        with src.connect() as old, engine.begin() as dest:
            old.exec_driver_sql("PRAGMA query_only=ON")
            old.exec_driver_sql("BEGIN")
            names = set(inspect(old).get_table_names())
            if "collected_records" not in names or names - set(Base.metadata.tables):
                raise ValueError("Unexpected SQLite schema. Review before importing.")
            if inspect(dest).get_table_names():
                raise ValueError("Expected empty target database")
            Base.metadata.create_all(dest)
            for table in Base.metadata.sorted_tables:
                if table.name not in names:
                    continue
                if {c["name"] for c in inspect(old).get_columns(table.name)} != set(table.columns.keys()):
                    raise ValueError("Column mismatch in " + table.name)
                stream = old.execute(select(table)).mappings()
                count = 0
                for batch in stream.partitions(250):
                    dest.execute(table.insert(), [dict(row) for row in batch])
                    count += len(batch)
                if dest.scalar(select(func.count()).select_from(table)) != count:
                    raise RuntimeError("Row count mismatch")
                counts[table.name] = count
                if count:
                    top = dest.scalar(select(func.max(table.c.id)))
                    dest.execute(text("SELECT setval(pg_get_serial_sequence(:name, 'id'), :top, true)"),
                                 {"name": table.name, "top": top})
        return counts
    finally:
        src.dispose()


if __name__ == "__main__":
    print(migrate(sys.argv[1]))
