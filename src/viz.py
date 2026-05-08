"""Write matplotlib figures to reports/figures/."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from src.config import FIGURES_DIR, TOP_N


def _barh(df: pd.DataFrame, label_col: str, value_col: str, title: str, out: Path) -> None:
    if df.empty:
        return
    plot_df = df.head(TOP_N).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, max(3, 0.35 * len(plot_df))))
    ax.barh(plot_df[label_col].astype(str), plot_df[value_col].astype(float))
    ax.set_title(title)
    ax.set_xlabel(value_col.replace("_", " ").title())
    fig.tight_layout()
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)


def _line_year(df: pd.DataFrame, out: Path) -> None:
    if df.empty:
        return
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(
        df["year"].astype(int),
        df["patents_created"].astype(float),
        marker="o",
    )
    ax.set_title("Patents granted by year")
    ax.set_xlabel("Year")
    ax.set_ylabel("Patent count")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)


def _bar_vertical(df: pd.DataFrame, x_col: str, y_col: str, title: str, out: Path) -> None:
    if df.empty:
        return
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(df[x_col].astype(str), df[y_col].astype(float))
    ax.set_title(title)
    ax.set_ylabel(y_col.replace("_", " ").title())
    plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha="right")
    fig.tight_layout()
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)


def write_figures(results: Dict[str, pd.DataFrame]) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    _barh(
        results["q1_top_inventors"],
        "name",
        "patent_count",
        f"Top {TOP_N} inventors by patent count",
        FIGURES_DIR / "top_inventors.png",
    )
    _barh(
        results["q2_top_companies"],
        "name",
        "patent_count",
        f"Top {TOP_N} companies by patent count",
        FIGURES_DIR / "top_companies.png",
    )
    _barh(
        results["q3_top_countries"],
        "country",
        "patent_count",
        f"Top {TOP_N} inventor countries by patent count",
        FIGURES_DIR / "top_countries.png",
    )
    _line_year(results["q4_yearly_trends"], FIGURES_DIR / "yearly_trends.png")
