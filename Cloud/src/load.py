"""Load transformed patent data into SQLite."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Dict

import pandas as pd


def create_schema(conn: sqlite3.Connection, schema_path: Path) -> None:
    script = schema_path.read_text(encoding="utf-8")
    conn.executescript(script)


def load_tables(conn: sqlite3.Connection, transformed: Dict[str, pd.DataFrame]) -> None:
    conn.execute("DELETE FROM patent_relationships")
    conn.execute("DELETE FROM patents")
    conn.execute("DELETE FROM inventors")
    conn.execute("DELETE FROM companies")

    transformed["patents"].to_sql(
        "patents", conn, if_exists="append", index=False, chunksize=10_000
    )
    transformed["inventors"].to_sql(
        "inventors", conn, if_exists="append", index=False, chunksize=10_000
    )
    transformed["companies"].to_sql(
        "companies", conn, if_exists="append", index=False, chunksize=10_000
    )
    transformed["relationships"].to_sql(
        "patent_relationships", conn, if_exists="append", index=False, chunksize=10_000
    )

