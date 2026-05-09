"""Extract raw patent data files into DataFrames."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Dict, Iterable, List

import pandas as pd

from src.config import MAX_YEAR, MIN_YEAR, RAW_DIR


def _read_file(path: Path, usecols: list[str] | None = None) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path, low_memory=True, dtype=str, usecols=usecols)
    if suffix == ".tsv":
        return pd.read_csv(path, sep="\t", low_memory=True, dtype=str, usecols=usecols)
    if suffix == ".parquet":
        return pd.read_parquet(path, columns=usecols)
    raise ValueError(f"Unsupported file type: {path.name}")


def _iter_file_chunks(
    path: Path, usecols: list[str], chunksize: int = 50_000
) -> Iterable[pd.DataFrame]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(
            path,
            usecols=usecols,
            dtype=str,
            chunksize=chunksize,
            low_memory=True,
        )
    if suffix == ".tsv":
        return pd.read_csv(
            path,
            sep="\t",
            usecols=usecols,
            dtype=str,
            chunksize=chunksize,
            low_memory=True,
        )
    raise ValueError(f"Chunk loading is supported only for CSV/TSV: {path.name}")


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [str(col).strip().lower() for col in out.columns]
    return out


_PATENTSVIEW_INVENTOR_COLS = [
    "patent_id",
    "inventor_id",
    "disambig_inventor_name_first",
    "disambig_inventor_name_last",
    "location_id",
]

_PATENTSVIEW_ASSIGNEE_COLS = [
    "patent_id",
    "assignee_id",
    "disambig_assignee_organization",
    "disambig_assignee_individual_name_first",
    "disambig_assignee_individual_name_last",
]


def _ensure_patentsview_columns(df: pd.DataFrame, required: List[str]) -> pd.DataFrame:
    """Normalize headers and add missing columns (empty string) so downstream logic is stable."""
    out = _normalize_columns(df) if not df.columns.empty else pd.DataFrame(columns=required)
    for col in required:
        if col not in out.columns:
            out[col] = ""
    return out


def get_candidate_files() -> List[Path]:
    patterns = ("*.csv", "*.tsv", "*.parquet")
    files: List[Path] = []
    for pattern in patterns:
        files.extend(RAW_DIR.glob(pattern))
    return sorted(files)


def _contains_all(df: pd.DataFrame, required: Iterable[str]) -> bool:
    cols = set(df.columns)
    return all(col in cols for col in required)


def _first_present(df: pd.DataFrame, columns: list[str], default: str = "") -> pd.Series:
    for col in columns:
        if col in df.columns:
            return df[col]
    return pd.Series([default] * len(df), index=df.index)


def _clean_text(series: pd.Series, default: str = "") -> pd.Series:
    out = series.fillna("").astype(str).str.strip()
    if default:
        out = out.replace("", default)
    return out


def _append_csv(df: pd.DataFrame, path: Path, first_write: bool) -> bool:
    if df.empty:
        return first_write
    df.to_csv(path, mode="w" if first_write else "a", header=first_write, index=False)
    return False


def _get_chunk_matching_ids(conn: sqlite3.Connection, patent_ids: pd.Series) -> set[str]:
    ids = patent_ids.dropna().astype(str).str.strip()
    ids = ids[ids != ""].drop_duplicates()
    if ids.empty:
        return set()
    batch_size = 900  # Keep below SQLite variable limit.
    matched: set[str] = set()
    id_list = ids.tolist()
    for start in range(0, len(id_list), batch_size):
        batch = id_list[start : start + batch_size]
        placeholders = ",".join(["?"] * len(batch))
        query = f"SELECT patent_id FROM selected_patents WHERE patent_id IN ({placeholders})"
        rows = conn.execute(query, batch).fetchall()
        matched.update(row[0] for row in rows)
    return matched


def _load_patentsview_sources(files: List[Path]) -> Dict[str, pd.DataFrame] | None:
    by_name = {path.name.lower(): path for path in files}
    required = {
        "g_patent.tsv",
        "g_patent_abstract.tsv",
        "g_inventor_disambiguated.tsv",
        "g_assignee_disambiguated.tsv",
    }
    if not required.issubset(by_name.keys()):
        return None

    tmp_dir = RAW_DIR / ".tmp_extract"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    patents_file = tmp_dir / "patents_filtered.csv"
    abstracts_file = tmp_dir / "abstracts_filtered.csv"
    inventors_file = tmp_dir / "inventors_filtered.csv"
    assignees_file = tmp_dir / "assignees_filtered.csv"
    sqlite_file = tmp_dir / "patent_ids.sqlite"

    for tmp_path in [
        patents_file,
        abstracts_file,
        inventors_file,
        assignees_file,
        sqlite_file,
    ]:
        if tmp_path.exists():
            tmp_path.unlink()

    first_patent_write = True
    for chunk in _iter_file_chunks(
        by_name["g_patent.tsv"],
        usecols=["patent_id", "patent_title", "patent_date"],
    ):
        chunk = _normalize_columns(chunk)
        years = pd.to_numeric(
            chunk["patent_date"].fillna("").astype(str).str[:4],
            errors="coerce",
        )
        chunk = chunk[(years >= MIN_YEAR) & (years <= MAX_YEAR)]
        first_patent_write = _append_csv(
            chunk[["patent_id", "patent_title", "patent_date"]],
            patents_file,
            first_patent_write,
        )

    if first_patent_write:
        raise ValueError(
            f"No patents found in configured year range {MIN_YEAR}-{MAX_YEAR}."
        )

    patent = pd.read_csv(patents_file, dtype=str)
    patent = patent.drop_duplicates(subset=["patent_id"])
    patent.to_csv(patents_file, index=False)

    conn = sqlite3.connect(sqlite_file)
    try:
        conn.execute(
            "CREATE TABLE selected_patents (patent_id TEXT PRIMARY KEY)"
        )
        conn.execute("CREATE INDEX idx_selected_patents_id ON selected_patents (patent_id)")

        id_rows = [
            (pid,)
            for pid in patent["patent_id"].dropna().astype(str).str.strip().tolist()
            if pid
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO selected_patents (patent_id) VALUES (?)",
            id_rows,
        )
        conn.commit()

        first_abstract_write = True
        for chunk in _iter_file_chunks(
            by_name["g_patent_abstract.tsv"],
            usecols=["patent_id", "patent_abstract"],
        ):
            chunk = _normalize_columns(chunk)
            matching_ids = _get_chunk_matching_ids(conn, chunk["patent_id"])
            if matching_ids:
                chunk = chunk[chunk["patent_id"].astype(str).isin(matching_ids)]
            else:
                chunk = chunk.iloc[0:0]
            first_abstract_write = _append_csv(
                chunk[["patent_id", "patent_abstract"]],
                abstracts_file,
                first_abstract_write,
            )

        if abstracts_file.exists():
            patent_abstract = pd.read_csv(abstracts_file, dtype=str)
            patent_abstract = patent_abstract.drop_duplicates(subset=["patent_id"])
            patent = patent.merge(
                patent_abstract[["patent_id", "patent_abstract"]],
                on="patent_id",
                how="left",
            )
        else:
            patent["patent_abstract"] = ""

        first_inventor_write = True
        for chunk in _iter_file_chunks(
            by_name["g_inventor_disambiguated.tsv"],
            usecols=[
                "patent_id",
                "inventor_id",
                "disambig_inventor_name_first",
                "disambig_inventor_name_last",
                "location_id",
            ],
        ):
            chunk = _normalize_columns(chunk)
            matching_ids = _get_chunk_matching_ids(conn, chunk["patent_id"])
            if matching_ids:
                chunk = chunk[chunk["patent_id"].astype(str).isin(matching_ids)]
            else:
                chunk = chunk.iloc[0:0]
            first_inventor_write = _append_csv(chunk, inventors_file, first_inventor_write)

        first_assignee_write = True
        for chunk in _iter_file_chunks(
            by_name["g_assignee_disambiguated.tsv"],
            usecols=[
                "patent_id",
                "assignee_id",
                "disambig_assignee_organization",
                "disambig_assignee_individual_name_first",
                "disambig_assignee_individual_name_last",
            ],
        ):
            chunk = _normalize_columns(chunk)
            matching_ids = _get_chunk_matching_ids(conn, chunk["patent_id"])
            if matching_ids:
                chunk = chunk[chunk["patent_id"].astype(str).isin(matching_ids)]
            else:
                chunk = chunk.iloc[0:0]
            first_assignee_write = _append_csv(chunk, assignees_file, first_assignee_write)

    finally:
        conn.close()

    patents_df = patent[
        ["patent_id", "patent_title", "patent_abstract", "patent_date"]
    ].copy()

    if inventors_file.exists():
        inventor_raw = pd.read_csv(inventors_file, dtype=str)
        inventor_raw = _ensure_patentsview_columns(inventor_raw, _PATENTSVIEW_INVENTOR_COLS)
    else:
        inventor_raw = pd.DataFrame(columns=_PATENTSVIEW_INVENTOR_COLS)

    location_country = pd.DataFrame(columns=["location_id", "inventor_country"])
    if "g_location_disambiguated.tsv" in by_name:
        location_country = _normalize_columns(
            _read_file(
                by_name["g_location_disambiguated.tsv"],
                usecols=["location_id", "disambig_country"],
            )
        ).rename(columns={"disambig_country": "inventor_country"})

    inventor_names = (
        _clean_text(_first_present(inventor_raw, ["disambig_inventor_name_first"]))
        + " "
        + _clean_text(_first_present(inventor_raw, ["disambig_inventor_name_last"]))
    ).str.strip()
    inventor_raw["inventor_name"] = inventor_names.replace("", "Unknown")

    inventors_df = inventor_raw[["inventor_id", "inventor_name", "location_id"]].copy()
    if not location_country.empty:
        inventors_df = inventors_df.merge(location_country, on="location_id", how="left")
    if "inventor_country" not in inventors_df.columns:
        inventors_df["inventor_country"] = "Unknown"
    inventors_df["inventor_country"] = _clean_text(
        inventors_df["inventor_country"],
        default="Unknown",
    )
    inventors_df = inventors_df[["inventor_id", "inventor_name", "inventor_country"]]
    inventors_df = inventors_df.drop_duplicates(subset=["inventor_id"])

    if assignees_file.exists():
        assignee_raw = pd.read_csv(assignees_file, dtype=str)
        assignee_raw = _ensure_patentsview_columns(assignee_raw, _PATENTSVIEW_ASSIGNEE_COLS)
    else:
        assignee_raw = pd.DataFrame(columns=_PATENTSVIEW_ASSIGNEE_COLS)

    org_name = _clean_text(_first_present(assignee_raw, ["disambig_assignee_organization"]))
    individual_name = (
        _clean_text(
            _first_present(assignee_raw, ["disambig_assignee_individual_name_first"])
        )
        + " "
        + _clean_text(
            _first_present(assignee_raw, ["disambig_assignee_individual_name_last"])
        )
    ).str.strip()
    assignee_raw["assignee_name"] = org_name.mask(org_name == "", individual_name)
    assignee_raw["assignee_name"] = _clean_text(
        assignee_raw["assignee_name"], default="Unknown"
    )

    companies_df = assignee_raw[["assignee_id", "assignee_name"]].copy()
    companies_df = companies_df.drop_duplicates(subset=["assignee_id"])

    inventor_links = inventor_raw[["patent_id", "inventor_id"]].dropna().drop_duplicates()
    assignee_links = assignee_raw[["patent_id", "assignee_id"]].dropna().drop_duplicates()
    relationships_df = inventor_links.merge(assignee_links, on="patent_id", how="inner")
    relationships_df = relationships_df[["patent_id", "inventor_id", "assignee_id"]]
    relationships_df = relationships_df.drop_duplicates()

    for tmp_path in [
        patents_file,
        abstracts_file,
        inventors_file,
        assignees_file,
        sqlite_file,
    ]:
        if tmp_path.exists():
            tmp_path.unlink()

    return {
        "patents": patents_df,
        "inventors": inventors_df,
        "companies": companies_df,
        "relationships": relationships_df,
    }


def extract_raw_data() -> Dict[str, pd.DataFrame]:
    """Return source DataFrames for patents/inventors/companies/relationships."""
    files = get_candidate_files()
    if not files:
        raise FileNotFoundError(
            f"No raw data files found in {RAW_DIR}. "
            "Since these files are usually too large for GitHub, you must manually "
            "place the PatentsView TSV files in the data/raw/ directory."
        )

    patentsview_data = _load_patentsview_sources(files)
    if patentsview_data is not None:
        return patentsview_data

    loaded = [_normalize_columns(_read_file(path)) for path in files]

    patents_df = pd.DataFrame()
    inventors_df = pd.DataFrame()
    companies_df = pd.DataFrame()
    relationships_df = pd.DataFrame()

    for df in loaded:
        if patents_df.empty and _contains_all(
            df, {"patent_id", "patent_title", "patent_abstract", "patent_date"}
        ):
            patents_df = df[
                ["patent_id", "patent_title", "patent_abstract", "patent_date"]
            ].copy()

        if inventors_df.empty and _contains_all(
            df, {"inventor_id", "inventor_name", "inventor_country"}
        ):
            inventors_df = df[
                ["inventor_id", "inventor_name", "inventor_country"]
            ].copy()

        if companies_df.empty and _contains_all(df, {"assignee_id", "assignee_name"}):
            companies_df = df[["assignee_id", "assignee_name"]].copy()

        if relationships_df.empty and _contains_all(
            df, {"patent_id", "inventor_id", "assignee_id"}
        ):
            relationships_df = df[["patent_id", "inventor_id", "assignee_id"]].copy()

        # Generic fallback naming.
        if patents_df.empty and _contains_all(df, {"patent_id", "title"}):
            patents_df = df.copy()
        if inventors_df.empty and _contains_all(df, {"inventor_id", "name"}):
            inventors_df = df.copy()
        if companies_df.empty and _contains_all(df, {"company_id", "name"}):
            companies_df = df.copy()
        if relationships_df.empty and _contains_all(
            df, {"patent_id", "inventor_id", "company_id"}
        ):
            relationships_df = df.copy()

    if patents_df.empty:
        raise ValueError("Could not detect a patents source file from raw inputs.")
    if inventors_df.empty:
        raise ValueError("Could not detect an inventors source file from raw inputs.")
    if companies_df.empty:
        raise ValueError(
            "Could not detect a companies/assignees source file from raw inputs."
        )
    if relationships_df.empty:
        raise ValueError("Could not detect a relationships source file from raw inputs.")

    return {
        "patents": patents_df,
        "inventors": inventors_df,
        "companies": companies_df,
        "relationships": relationships_df,
    }

