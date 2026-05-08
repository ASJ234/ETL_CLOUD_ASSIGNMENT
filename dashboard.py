"""Streamlit dashboard for patent pipeline outputs (reads patents.db)."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import DB_PATH, FIGURES_DIR, REPORTS_DIR, TOP_N


@st.cache_data
def _load_top_inventors() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(
            f"""
            SELECT i.inventor_id, i.name, sub.patent_count
            FROM (
                SELECT inventor_id, COUNT(DISTINCT patent_id) AS patent_count
                FROM patent_relationships
                WHERE inventor_id IS NOT NULL
                GROUP BY inventor_id
                ORDER BY patent_count DESC
                LIMIT {TOP_N}
            ) sub
            JOIN inventors i ON i.inventor_id = sub.inventor_id
            ORDER BY sub.patent_count DESC, i.name ASC
            """,
            conn,
        )


@st.cache_data
def _load_top_companies() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(
            f"""
            SELECT c.company_id, c.name, sub.patent_count
            FROM (
                SELECT company_id, COUNT(DISTINCT patent_id) AS patent_count
                FROM patent_relationships
                WHERE company_id IS NOT NULL
                GROUP BY company_id
                ORDER BY patent_count DESC
                LIMIT {TOP_N}
            ) sub
            JOIN companies c ON c.company_id = sub.company_id
            ORDER BY sub.patent_count DESC, c.name ASC
            """,
            conn,
        )


@st.cache_data
def _load_top_countries() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(
            f"""
            SELECT i.country, COUNT(DISTINCT pr.patent_id) AS patent_count
            FROM inventors i
            JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
            GROUP BY i.country
            ORDER BY patent_count DESC, i.country ASC
            LIMIT {TOP_N}
            """,
            conn,
        )


@st.cache_data
def _load_yearly_trends() -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(
            """
            SELECT p.year, COUNT(*) AS patents_created
            FROM patents p
            GROUP BY p.year
            ORDER BY p.year ASC
            """,
            conn,
        )


@st.cache_data
def _total_patents() -> int:
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute("SELECT COUNT(*) FROM patents")
        return cursor.fetchone()[0]


@st.cache_data
def _load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def main() -> None:
    st.set_page_config(page_title="Patent intelligence", layout="wide")
    st.title("Global patent intelligence")

    if not DB_PATH.exists():
        st.error(f"Database not found at `{DB_PATH}`. Run `python -m src.main` first.")
        return

    st.sidebar.caption(f"Configured TOP_N (reports): {TOP_N}")

    tab_overview, tab_trends, tab_exports = st.tabs(
        ("Overview", "Trends", "Raw exports")
    )

    with tab_overview:
        st.metric("Patents in database", f"{_total_patents():,}")
        c1, c2, c3 = st.columns(3)
        with c1:
            st.subheader("Top inventors")
            st.dataframe(_load_top_inventors(), use_container_width=True)
        with c2:
            st.subheader("Top companies")
            st.dataframe(_load_top_companies(), use_container_width=True)
        with c3:
            st.subheader("Top countries")
            st.dataframe(_load_top_countries(), use_container_width=True)

    with tab_trends:
        st.subheader("Patents by year")
        q4 = _load_yearly_trends()
        st.dataframe(q4, use_container_width=True)
        if not q4.empty:
            chart_df = q4.set_index("year")["patents_created"]
            st.line_chart(chart_df)

    with tab_exports:
        st.subheader("Report files and visualizations")
        st.write(f"Reports directory: `{REPORTS_DIR}`")
        st.write(f"Figures directory: `{FIGURES_DIR}`")

        # Use a checkbox or selectbox to avoid loading all files immediately
        show_exports = st.checkbox("Load report files and images")

        if show_exports:
            # Show CSV reports as tables with download buttons
            if REPORTS_DIR.exists():
                csv_files = sorted(REPORTS_DIR.glob("*.csv"))
                for csv_path in csv_files:
                    with st.expander(f"Report: {csv_path.name}"):
                        try:
                            df = _load_csv(csv_path)
                            st.dataframe(df, use_container_width=True)
                        except Exception as e:
                            st.error(f"Failed to load `{csv_path.name}`: {e}")
                        # Provide download button
                        csv_bytes = csv_path.read_bytes()
                        st.download_button(
                            label=f"Download {csv_path.name}",
                            data=csv_bytes,
                            file_name=csv_path.name,
                            mime="text/csv",
                            key=f"dl_{csv_path.name}",
                        )
            # Show figure images (png, jpg)
            if FIGURES_DIR.exists():
                img_files = sorted(FIGURES_DIR.glob("*.png")) + sorted(FIGURES_DIR.glob("*.jpg"))
                for img_path in img_files:
                    st.image(str(img_path), caption=img_path.name, use_container_width=True)


if __name__ == "__main__":
    main()
