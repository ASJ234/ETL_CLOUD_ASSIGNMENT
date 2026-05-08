"""Entrypoint for the global patent intelligence pipeline."""

from __future__ import annotations

import gc
import sqlite3
from pathlib import Path

import pandas as pd

from src.analyze import run_queries
from src.config import DB_PATH, RAW_DIR, REQUIRED_REPORT_FILES, SQL_DIR
from src.extract import extract_raw_data
from src.load import create_schema, load_tables
from src.report import write_reports
from src.transform import transform_data
from src.viz import write_figures


def _validate_outputs() -> None:
    missing = [str(path) for path in REQUIRED_REPORT_FILES if not path.exists()]
    if missing:
        raise RuntimeError(f"Missing report outputs: {missing}")


def _total_patents(conn: sqlite3.Connection) -> int:
    df = pd.read_sql_query("SELECT COUNT(*) AS c FROM patents", conn)
    return int(df.iloc[0]["c"])


def run_pipeline() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    db_parent = Path(DB_PATH).parent
    db_parent.mkdir(parents=True, exist_ok=True)

    raw = extract_raw_data()
    transformed = transform_data(raw)
    del raw
    gc.collect()

    with sqlite3.connect(DB_PATH) as conn:
        create_schema(conn, SQL_DIR / "schema.sql")
        load_tables(conn, transformed)
        del transformed
        gc.collect()
        results = run_queries(conn)
        total_patents = _total_patents(conn)
        write_reports(results, total_patents)
        write_figures(results)

    _validate_outputs()
    print("Pipeline completed successfully.")


if __name__ == "__main__":
    run_pipeline()

