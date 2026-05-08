"""Transform and clean raw patent DataFrames."""

from __future__ import annotations

from typing import Dict

import pandas as pd

from src.config import MAX_YEAR, MIN_YEAR, PROCESSED_DIR


def _first_available(df: pd.DataFrame, candidates: list[str], default: str = "") -> pd.Series:
    for col in candidates:
        if col in df.columns:
            return df[col]
    return pd.Series(default, index=df.index, dtype="string")


def _clean_text(series: pd.Series, fallback: str | None = None) -> pd.Series:
    out = series.fillna("").astype("string")
    out = out.str.strip()
    out = out.str.replace(r"\s+", " ", regex=True)
    out = out.replace({"nan": "", "None": ""})
    if fallback is not None:
        out = out.mask(out == "", fallback)
    return out


def _clean_id(series: pd.Series, fallback: str | None = None) -> pd.Series:
    out = series.fillna("").astype("string")
    out = out.str.strip()
    out = out.replace({"nan": "", "None": ""})
    if fallback is not None:
        out = out.mask(out == "", fallback)
    return out


def transform_data(raw: Dict[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
    patents = raw["patents"]
    inventors = raw["inventors"]
    companies = raw["companies"]
    relationships = raw["relationships"]

    patents.columns = patents.columns.str.lower()
    inventors.columns = inventors.columns.str.lower()
    companies.columns = companies.columns.str.lower()
    relationships.columns = relationships.columns.str.lower()

    patents_clean = pd.DataFrame(
        {
            "patent_id": _clean_id(_first_available(patents, ["patent_id"]), fallback=""),
            "title": _clean_text(_first_available(patents, ["patent_title", "title"]), fallback="Untitled Patent"),
            "abstract": _clean_text(_first_available(patents, ["patent_abstract", "abstract"]), fallback=None),
            "filing_date": _first_available(patents, ["patent_date", "filing_date", "date"], default=""),
        }
    )
    patents_clean["filing_date"] = pd.to_datetime(patents_clean["filing_date"], errors="coerce")
    patents_clean["year"] = patents_clean["filing_date"].dt.year
    patents_clean = patents_clean.dropna(subset=["patent_id", "year"])
    patents_clean = patents_clean[patents_clean["patent_id"] != ""]
    patents_clean = patents_clean[(patents_clean["year"] >= MIN_YEAR) & (patents_clean["year"] <= MAX_YEAR)]
    patents_clean["filing_date"] = patents_clean["filing_date"].dt.strftime("%Y-%m-%d")
    patents_clean = patents_clean.drop_duplicates(subset=["patent_id"])

    inventors_clean = pd.DataFrame(
        {
            "inventor_id": _clean_id(_first_available(inventors, ["inventor_id"]), fallback=""),
            "name": _clean_text(_first_available(inventors, ["inventor_name", "name"]), fallback="Unknown"),
            "country": _clean_text(
                _first_available(inventors, ["inventor_country", "country"]),
                fallback="Unknown",
            ),
        }
    )
    inventors_clean = inventors_clean[inventors_clean["inventor_id"] != ""]
    inventors_clean = inventors_clean.drop_duplicates(subset=["inventor_id"])

    companies_clean = pd.DataFrame(
        {
            "company_id": _clean_id(
                _first_available(companies, ["assignee_id", "company_id"]),
                fallback="",
            ),
            "name": _clean_text(
                _first_available(companies, ["assignee_name", "company_name", "name"]),
                fallback="Unknown",
            ),
        }
    )
    companies_clean = companies_clean[companies_clean["company_id"] != ""]
    companies_clean = companies_clean.drop_duplicates(subset=["company_id"])

    rel_company = _first_available(relationships, ["assignee_id", "company_id"])
    relationships_clean = pd.DataFrame(
        {
            "patent_id": _clean_id(_first_available(relationships, ["patent_id"]), fallback=""),
            "inventor_id": _clean_id(_first_available(relationships, ["inventor_id"]), fallback=""),
            "company_id": _clean_id(rel_company, fallback=""),
        }
    )
    relationships_clean = relationships_clean[
        (relationships_clean["patent_id"] != "")
        & (relationships_clean["inventor_id"] != "")
        & (relationships_clean["company_id"] != "")
    ]
    relationships_clean = relationships_clean.drop_duplicates()

    relationships_clean = relationships_clean.merge(
        patents_clean[["patent_id"]].drop_duplicates(),
        on="patent_id",
        how="inner",
    )
    relationships_clean = relationships_clean.merge(
        inventors_clean[["inventor_id"]].drop_duplicates(),
        on="inventor_id",
        how="inner",
    )
    relationships_clean = relationships_clean.merge(
        companies_clean[["company_id"]].drop_duplicates(),
        on="company_id",
        how="inner",
    )

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    patents_clean.to_csv(PROCESSED_DIR / "clean_patents.csv", index=False)
    inventors_clean.to_csv(PROCESSED_DIR / "clean_inventors.csv", index=False)
    companies_clean.to_csv(PROCESSED_DIR / "clean_companies.csv", index=False)

    return {
        "patents": patents_clean,
        "inventors": inventors_clean,
        "companies": companies_clean,
        "relationships": relationships_clean,
    }

