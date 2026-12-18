"""Add new nullable columns to tables that already exist (create_all never alters tables).

Keeps demo databases that persist across deploys (SQLite on a volume, or Postgres) in step
with the models without dropping data. Only ever ADDs nullable columns; never drops or changes.
Supabase production uses the versioned SQL in supabase/migrations instead.
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from backend.db.database import Base


def add_missing_columns(engine: Engine) -> list[str]:
    insp = inspect(engine)
    added: list[str] = []
    existing_tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have or not col.nullable:
                    continue
                ddl = col.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl}'))
                added.append(f"{table.name}.{col.name}")
    return added
