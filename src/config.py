"""Configuration for the patent intelligence pipeline."""

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
REPORTS_DIR = BASE_DIR / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
SQL_DIR = BASE_DIR / "sql"
DB_PATH = BASE_DIR / "patents.db"

# Bounded default slice for predictable local runs.
MIN_YEAR = 2020
MAX_YEAR = 2025

# Report size limits.
TOP_N = 10

REQUIRED_REPORT_FILES = [
    REPORTS_DIR / "top_inventors.csv",
    REPORTS_DIR / "top_companies.csv",
    REPORTS_DIR / "country_trends.csv",
    REPORTS_DIR / "patent_report.json",
]

