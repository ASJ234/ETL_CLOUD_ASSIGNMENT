"""Generate console, CSV, and JSON reports from analytics results."""

from __future__ import annotations

import json
from typing import Dict

import pandas as pd

from src.config import REPORTS_DIR


def _print_ranked(df: pd.DataFrame, label_col: str, value_col: str) -> None:
    if df.empty:
        print("  No data")
        return
    for idx, row in enumerate(df.itertuples(index=False), start=1):
        print(f"  {idx}. {getattr(row, label_col)} - {getattr(row, value_col)}")


def write_reports(results: Dict[str, pd.DataFrame], total_patents: int) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    top_inventors = results["q1_top_inventors"]
    top_companies = results["q2_top_companies"]
    top_countries = results["q3_top_countries"]
    yearly_trends = results["q4_yearly_trends"]

    top_inventors.to_csv(REPORTS_DIR / "top_inventors.csv", index=False)
    top_companies.to_csv(REPORTS_DIR / "top_companies.csv", index=False)
    top_countries.to_csv(REPORTS_DIR / "country_trends.csv", index=False)

    total_country_patents = int(top_countries["patent_count"].sum()) if not top_countries.empty else 0
    country_payload = []
    for row in top_countries.itertuples(index=False):
        share = (row.patent_count / total_country_patents) if total_country_patents else 0
        country_payload.append({"country": row.country, "share": round(share, 4)})

    payload = {
        "total_patents": int(total_patents),
        "top_inventors": top_inventors[["name", "patent_count"]]
        .rename(columns={"patent_count": "patents"})
        .to_dict(orient="records"),
        "top_companies": top_companies[["name", "patent_count"]]
        .rename(columns={"patent_count": "patents"})
        .to_dict(orient="records"),
        "top_countries": country_payload,
    }

    with (REPORTS_DIR / "patent_report.json").open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    print("================== PATENT REPORT ==================")
    print(f"Total Patents: {total_patents:,}")
    print("Top Inventors:")
    _print_ranked(top_inventors[["name", "patent_count"]], "name", "patent_count")
    print("Top Companies:")
    _print_ranked(top_companies[["name", "patent_count"]], "name", "patent_count")
    print("Top Countries:")
    _print_ranked(top_countries[["country", "patent_count"]], "country", "patent_count")

