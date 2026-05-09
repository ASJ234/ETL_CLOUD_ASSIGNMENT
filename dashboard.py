"""Streamlit dashboard for patent pipeline outputs (reads patents.db)."""

from __future__ import annotations

import base64
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import DB_PATH, FIGURES_DIR, REPORTS_DIR, TOP_N
from src.extract import get_candidate_files
from src.main import run_pipeline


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


def _is_db_empty() -> bool:
    """Check if the database exists and contains patent records."""
    if not DB_PATH.exists():
        return True
    try:
        with sqlite3.connect(DB_PATH) as conn:
            # Check if patents table exists and has rows
            cursor = conn.execute("SELECT count(name) FROM sqlite_master WHERE type='table' AND name='patents'")
            if cursor.fetchone()[0] == 0:
                return True
            cursor = conn.execute("SELECT COUNT(*) FROM patents")
            count = cursor.fetchone()[0]
            return count == 0
    except sqlite3.Error:
        return True


def main() -> None:
    st.set_page_config(page_title="Patent Intelligence Dashboard", layout="wide")
    st.title("Global Patent Intelligence Dashboard")

    if _is_db_empty():
        if not get_candidate_files():
            st.warning("⚠️ Database and Raw Data Missing")
            st.info(
                f"The database `{DB_PATH.name}` needs to be generated, but no raw data files were found in `{REPORTS_DIR.parent}/data/raw/`.\n\n"
                "**How to fix:**\n"
                "1. **Local:** Place PatentsView TSV files in `data/raw/` and run `python -m src.main`.\n"
                "2. **Cloud:** Upload the `patents.db` file directly to the repository (if small enough) or ensure raw data is available in the environment."
            )
            st.stop()

        with st.status("🚀 Database not found. Running ETL pipeline to generate data...", expanded=True) as status:
            try:
                st.write("Extracting and transforming patent data...")
                run_pipeline()
                status.update(label="✅ Database ready!", state="complete", expanded=False)
                st.rerun()
            except Exception as e:
                status.update(label="❌ Pipeline failed", state="error", expanded=True)
                st.error(f"An error occurred during the ETL process: {e}")
                st.stop()

    # Sidebar filters
    st.sidebar.header("Filters")

    # Year range filter
    conn = sqlite3.connect(DB_PATH)
    year_range = pd.read_sql_query("SELECT MIN(year) as min_year, MAX(year) as max_year FROM patents", conn)
    conn.close()

    min_val = year_range['min_year'].iloc[0] if not year_range.empty else None
    max_val = year_range['max_year'].iloc[0] if not year_range.empty else None

    min_year = int(min_val) if pd.notnull(min_val) else 2020
    max_year = int(max_val) if pd.notnull(max_val) else 2025

    year_range_slider = st.sidebar.slider(
        "Year Range",
        min_value=min_year,
        max_value=max_year,
        value=(min_year, max_year)
    )

    # Country filter
    conn = sqlite3.connect(DB_PATH)
    countries = ["All"] + sorted([row[0] for row in conn.execute("SELECT DISTINCT country FROM inventors WHERE country != 'Unknown' ORDER BY country")])
    conn.close()
    selected_countries = st.sidebar.multiselect("Inventor Countries", options=countries, default=["All"])

    # Search box
    search_term = st.sidebar.text_input("Search Patents (title/abstract)", placeholder="Enter search term...")

    @st.cache_data
    def load_filtered_top_inventors(min_year, max_year, countries):
        with sqlite3.connect(DB_PATH) as conn:
            query = f"""
            SELECT i.inventor_id, i.name, sub.patent_count
            FROM (
                SELECT inventor_id, COUNT(DISTINCT patent_id) AS patent_count
                FROM patent_relationships
                WHERE inventor_id IS NOT NULL
                AND patent_id IN (
                    SELECT patent_id FROM patents WHERE year BETWEEN {min_year} AND {max_year}
                )
                GROUP BY inventor_id
                ORDER BY patent_count DESC
                LIMIT {TOP_N}
            ) sub
            JOIN inventors i ON i.inventor_id = sub.inventor_id
            """
            if "All" not in countries and countries:
                placeholders = ','.join(['?' for _ in countries])
                query = f"""
                SELECT i.inventor_id, i.name, sub.patent_count
                FROM (
                    SELECT inventor_id, COUNT(DISTINCT patent_id) AS patent_count
                    FROM patent_relationships pr
                    JOIN inventors i ON pr.inventor_id = i.inventor_id
                    WHERE i.country IN ({placeholders})
                    AND pr.patent_id IN (
                        SELECT patent_id FROM patents WHERE year BETWEEN {min_year} AND {max_year}
                    )
                    GROUP BY inventor_id
                    ORDER BY patent_count DESC
                    LIMIT {TOP_N}
                ) sub
                JOIN inventors i ON i.inventor_id = sub.inventor_id
                """
                df = pd.read_sql_query(query, conn, params=countries)
            else:
                df = pd.read_sql_query(query, conn)
            return df

    @st.cache_data
    def load_filtered_top_companies(min_year, max_year):
        with sqlite3.connect(DB_PATH) as conn:
            query = f"""
            SELECT c.company_id, c.name, sub.patent_count
            FROM (
                SELECT company_id, COUNT(DISTINCT patent_id) AS patent_count
                FROM patent_relationships
                WHERE company_id IS NOT NULL
                AND patent_id IN (
                    SELECT patent_id FROM patents WHERE year BETWEEN {min_year} AND {max_year}
                )
                GROUP BY company_id
                ORDER BY patent_count DESC
                LIMIT {TOP_N}
            ) sub
            JOIN companies c ON c.company_id = sub.company_id
            ORDER BY sub.patent_count DESC, c.name ASC
            """
            return pd.read_sql_query(query, conn)

    @st.cache_data
    def load_filtered_top_countries(min_year, max_year, countries):
        with sqlite3.connect(DB_PATH) as conn:
            if "All" not in countries and countries:
                placeholders = ','.join(['?' for _ in countries])
                query = f"""
                SELECT i.country, COUNT(DISTINCT pr.patent_id) AS patent_count
                FROM inventors i
                JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
                WHERE i.country IN ({placeholders})
                AND pr.patent_id IN (
                    SELECT patent_id FROM patents WHERE year BETWEEN {min_year} AND {max_year}
                )
                GROUP BY i.country
                ORDER BY patent_count DESC, i.country ASC
                LIMIT {TOP_N}
                """
                return pd.read_sql_query(query, conn, params=countries)
            else:
                query = f"""
                SELECT i.country, COUNT(DISTINCT pr.patent_id) AS patent_count
                FROM inventors i
                JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
                WHERE pr.patent_id IN (
                    SELECT patent_id FROM patents WHERE year BETWEEN {min_year} AND {max_year}
                )
                GROUP BY i.country
                ORDER BY patent_count DESC, i.country ASC
                LIMIT {TOP_N}
                """
                return pd.read_sql_query(query, conn)

    @st.cache_data
    def load_filtered_yearly_trends(min_year, max_year):
        with sqlite3.connect(DB_PATH) as conn:
            query = f"""
            SELECT p.year, COUNT(*) AS patents_created
            FROM patents p
            WHERE p.year BETWEEN {min_year} AND {max_year}
            GROUP BY p.year
            ORDER BY p.year ASC
            """
            return pd.read_sql_query(query, conn)

    @st.cache_data
    def load_search_results(search_term, min_year, max_year):
        search_term = search_term.strip().strip('"').strip("'")
        if not search_term:
            return pd.DataFrame()
        
        with sqlite3.connect(DB_PATH) as conn:
            query = """
            SELECT p.patent_id, p.title, p.year,
                   GROUP_CONCAT(DISTINCT i.name) as inventor_names,
                   GROUP_CONCAT(DISTINCT i.country) as countries,
                   GROUP_CONCAT(DISTINCT c.name) as company_names
            FROM patents p
            JOIN patent_relationships pr ON p.patent_id = pr.patent_id
            JOIN inventors i ON pr.inventor_id = i.inventor_id
            JOIN companies c ON pr.company_id = c.company_id
            WHERE p.year BETWEEN ? AND ?
            AND (p.title LIKE ? OR p.abstract LIKE ?)
            GROUP BY p.patent_id, p.title, p.year
            ORDER BY p.year DESC
            LIMIT 50
            """
            search_pattern = f"%{search_term}%"
            try:
                return pd.read_sql_query(
                    query, 
                    conn, 
                    params=(min_year, max_year, search_pattern, search_pattern)
                )
            except Exception as e:
                st.error(f"Search failed: {e}")
                return pd.DataFrame()

    tab_overview, tab_search, tab_trends, tab_exports = st.tabs(
        ("Overview", "Search", "Trends", "Raw exports")
    )

    with tab_overview:
        st.metric("Patents in database", f"{_total_patents():,}")
        st.caption(f"Showing data from years {year_range_slider[0]} to {year_range_slider[1]}")

        st.subheader("Top Inventors")
        inventors_df = load_filtered_top_inventors(year_range_slider[0], year_range_slider[1], selected_countries)
        st.dataframe(inventors_df, use_container_width=True, hide_index=True)

        st.subheader("Top Companies")
        companies_df = load_filtered_top_companies(year_range_slider[0], year_range_slider[1])
        st.dataframe(companies_df, use_container_width=True, hide_index=True)

        st.subheader("Top Countries")
        countries_df = load_filtered_top_countries(year_range_slider[0], year_range_slider[1], selected_countries)
        st.dataframe(countries_df, use_container_width=True, hide_index=True)

    with tab_search:
        st.subheader("Patent Search")
        if search_term:
            search_results = load_search_results(search_term, year_range_slider[0], year_range_slider[1])
            if not search_results.empty:
                st.write(f"Found {len(search_results)} patents matching '{search_term}'")
                st.dataframe(search_results, use_container_width=True, hide_index=True)

                # Download search results
                csv = search_results.to_csv(index=False)
                b64 = base64.b64encode(csv.encode()).decode()
                href = f'<a href="data:file/csv;base64,{b64}" download="search_results.csv">Download Search Results</a>'
                st.markdown(href, unsafe_allow_html=True)
            else:
                st.info(f"No patents found matching '{search_term}'")
        else:
            st.info("Enter a search term in the sidebar to find patents")

    with tab_trends:
        st.subheader("Patents by Year")
        trends_df = load_filtered_yearly_trends(year_range_slider[0], year_range_slider[1])
        st.dataframe(trends_df, use_container_width=True, hide_index=True)
        if not trends_df.empty:
            chart_df = trends_df.set_index("year")["patents_created"]
            st.line_chart(chart_df)

            # Calculate and show growth rate
            if len(trends_df) > 1:
                first_year = trends_df.iloc[0]['patents_created']
                last_year = trends_df.iloc[-1]['patents_created']
                if first_year > 0:
                    growth_rate = ((last_year - first_year) / first_year) * 100
                    st.metric("Growth Rate", f"{growth_rate:+.1f}%",
                             f"From {first_year:,} to {last_year:,} patents")

    with tab_exports:
        st.subheader("Report Files and Visualizations")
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
