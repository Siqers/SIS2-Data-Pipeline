"""Summarize the medal table and plot totals and World Bank comparisons."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from src.api_client import MEDALS
from src.loader import COLUMNS, DATABASE, TABLE

FIGURES = Path("figures")
PLOT_FILES = ("medal_totals.png", "medals_per_million.png", "gdp_vs_medals.png")


def analyze(data, directory=FIGURES):
    if data.empty:
        raise ValueError("EDA requires at least one cleaned medal row")
    directory.mkdir(parents=True, exist_ok=True)
    top = data.nlargest(10, "total")
    per_million = data.dropna(subset=["medals_per_million"]).sort_values(
        "medals_per_million", ascending=False, kind="stable"
    ).head(10)
    gdp = data.dropna(subset=["gdp_per_capita"])

    figure, axis = plt.subplots(figsize=(8, 4.4), layout="constrained")
    top.set_index("team").iloc[::-1][list(MEDALS[:3])].plot.barh(
        stacked=True, ax=axis, color=["#c79214", "#a8b0bb", "#a96037"]
    )
    axis.set(xlabel="Medals", ylabel="", title="Paris 2024 teams with the most medals")
    save_plot(figure, directory / PLOT_FILES[0])

    figure, axis = plt.subplots(figsize=(8, 4.4), layout="constrained")
    axis.barh(per_million["team"].iloc[::-1], per_million["medals_per_million"].iloc[::-1], color="#216869")
    if per_million.empty:
        axis.text(.5, .5, "No population data available", ha="center", transform=axis.transAxes)
    axis.set(xlabel="Medals per million residents", title="Top teams by medals relative to population")
    save_plot(figure, directory / PLOT_FILES[1])

    figure, axis = plt.subplots(figsize=(8, 4.4), layout="constrained")
    axis.scatter(gdp["gdp_per_capita"], gdp["total"], color="#216869", alpha=.65)
    if gdp.empty:
        axis.text(.5, .5, "No GDP per capita data available", ha="center", transform=axis.transAxes)
    axis.set(xscale="log", xlabel="GDP per capita (current US dollars, log scale)",
             ylabel="Total medals", title="GDP per capita and medals among medal-winning teams")
    save_plot(figure, directory / PLOT_FILES[2])

    correlation = gdp["gdp_per_capita"].rank().corr(gdp["total"].rank()) if len(gdp) >= 2 else None
    return {
        "medal_totals": data[list(MEDALS)].sum().to_dict(),
        "top_by_total": top[["team", "total"]].to_dict(orient="records"),
        "top_by_medals_per_million": per_million[["team", "medals_per_million"]].to_dict(orient="records"),
        "teams_with_population": int(data["population"].notna().sum()),
        "teams_with_gdp": len(gdp),
        "spearman_gdp_vs_medals": float(correlation) if pd.notna(correlation) else None,
    }


def save_plot(figure, path):
    figure.savefig(path, dpi=160)
    plt.close(figure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--figures", type=Path, default=FIGURES)
    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(f"{args.database.resolve().as_uri()}?mode=ro", uri=True)) as connection:
            data = pd.read_sql_query(f"SELECT {', '.join(COLUMNS)} FROM {TABLE} ORDER BY team", connection)
        print(json.dumps(analyze(data, args.figures), indent=2, ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error, pd.errors.DatabaseError) as error:
        parser.exit(1, f"{error}\n")
