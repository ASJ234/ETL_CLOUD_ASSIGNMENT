"""Run analytical SQL queries and return DataFrames."""

from __future__ import annotations

import sqlite3
from typing import Dict

import pandas as pd

from src.config import TOP_N


def run_queries(conn: sqlite3.Connection) -> Dict[str, pd.DataFrame]:
    q1 = pd.read_sql_query(
        """
        SELECT i.inventor_id, i.name, COUNT(DISTINCT pr.patent_id) AS patent_count
        FROM inventors i
        JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
        GROUP BY i.inventor_id, i.name
        ORDER BY patent_count DESC, i.name ASC
        """,
        conn,
    )

    q2 = pd.read_sql_query(
        """
        SELECT c.company_id, c.name, COUNT(DISTINCT pr.patent_id) AS patent_count
        FROM companies c
        JOIN patent_relationships pr ON pr.company_id = c.company_id
        GROUP BY c.company_id, c.name
        ORDER BY patent_count DESC, c.name ASC
        """,
        conn,
    )

    q3 = pd.read_sql_query(
        """
        SELECT i.country, COUNT(DISTINCT pr.patent_id) AS patent_count
        FROM inventors i
        JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
        GROUP BY i.country
        ORDER BY patent_count DESC, i.country ASC
        """,
        conn,
    )

    q4 = pd.read_sql_query(
        """
        SELECT p.year, COUNT(*) AS patents_created
        FROM patents p
        GROUP BY p.year
        ORDER BY p.year ASC
        """,
        conn,
    )

    q5 = pd.read_sql_query(
        """
        SELECT p.patent_id, p.title, p.year, i.name AS inventor_name, i.country, c.name AS company_name
        FROM patent_relationships pr
        JOIN patents p ON p.patent_id = pr.patent_id
        JOIN inventors i ON i.inventor_id = pr.inventor_id
        JOIN companies c ON c.company_id = pr.company_id
        ORDER BY p.year DESC, p.patent_id ASC
        """,
        conn,
    )

    q6 = pd.read_sql_query(
        """
        WITH inventor_totals AS (
            SELECT i.inventor_id, i.name, i.country, COUNT(DISTINCT pr.patent_id) AS patent_count
            FROM inventors i
            JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
            GROUP BY i.inventor_id, i.name, i.country
        ),
        country_avg AS (
            SELECT country, AVG(patent_count) AS avg_count
            FROM inventor_totals
            GROUP BY country
        )
        SELECT it.inventor_id, it.name, it.country, it.patent_count, ROUND(ca.avg_count, 2) AS country_average
        FROM inventor_totals it
        JOIN country_avg ca ON ca.country = it.country
        WHERE it.patent_count >= ca.avg_count
        ORDER BY it.patent_count DESC, it.name ASC
        """,
        conn,
    )

    q7 = pd.read_sql_query(
        """
        SELECT
            i.inventor_id,
            i.name,
            COUNT(DISTINCT pr.patent_id) AS patent_count,
            RANK() OVER (ORDER BY COUNT(DISTINCT pr.patent_id) DESC) AS inventor_rank
        FROM inventors i
        JOIN patent_relationships pr ON pr.inventor_id = i.inventor_id
        GROUP BY i.inventor_id, i.name
        ORDER BY inventor_rank ASC, i.name ASC
        """,
        conn,
    )

    out: Dict[str, pd.DataFrame] = {
        "q1_top_inventors": q1.head(TOP_N),
        "q2_top_companies": q2.head(TOP_N),
        "q3_top_countries": q3.head(TOP_N),
        "q4_yearly_trends": q4,
        "q5_joined_details": q5,
        "q6_cte_result": q6,
        "q7_ranked_inventors": q7.head(TOP_N),
    }
    return out

