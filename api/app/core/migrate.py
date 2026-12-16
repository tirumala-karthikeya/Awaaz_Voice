"""Add columns and indexes that the models have but an existing database lacks.

create_all() makes new tables but never changes old ones, so a database from an earlier
version would miss a new column. This covers the simple, safe case: a new column that is
nullable or has a server default, and the indexes on it. Anything else (renames, type
changes, dropping) needs a real migration tool (Alembic) when it first comes up.
"""
from __future__ import annotations

from sqlalchemy import Engine, inspect, text
from sqlalchemy.schema import CreateIndex

from app.core.db import Base


def add_missing_columns(engine: Engine) -> list[str]:
    added: list[str] = []
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in tables:
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            new = [c for c in table.columns if c.name not in have]
            for col in new:
                if not col.nullable and col.server_default is None:
                    raise RuntimeError(f"{table.name}.{col.name} is NOT NULL without a server default: "
                                       "give it one, or write a migration")
                ddl = f'ALTER TABLE {table.name} ADD COLUMN "{col.name}" {col.type.compile(engine.dialect)}'
                if col.server_default is not None:
                    arg = col.server_default.arg
                    ddl += " DEFAULT " + (arg.text if hasattr(arg, "text") else "'" + str(arg).replace("'", "''") + "'")
                if not col.nullable:
                    ddl += " NOT NULL"
                conn.execute(text(ddl))
                added.append(f"{table.name}.{col.name}")
            names = {c.name for c in new}
            existing = {i["name"] for i in insp.get_indexes(table.name)}
            for index in table.indexes:
                if index.name not in existing and names & {c.name for c in index.columns}:
                    conn.execute(CreateIndex(index))
    return added
