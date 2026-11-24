"""Compute exploratory summaries and generate three figures."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.loader import COLUMNS, DATABASE

FIGURES = Path("figures")
PLOT_FILES = ("magnitude_distribution.png", "depth_vs_magnitude.png", "events_by_day.png")


def analyze(data, directory=FIGURES):
    if data.empty:
        raise ValueError("EDA requires at least one cleaned event")
    directory.mkdir(parents=True, exist_ok=True)
    reviewed = data.loc[
        (data["event_type"] == "earthquake") & (data["status"] == "reviewed")
        & (data["magnitude"] >= 2.5) & (data["depth_km"] < 70)
    ]
    grouped = data.groupby("event_type").agg(
        events=("event_id", "size"),
        mean_magnitude=("magnitude", "mean"),
        median_depth_km=("depth_km", "median"),
    )
    daily = data.assign(day=data["event_time"].dt.strftime("%Y-%m-%d")).pivot_table(
        index="day", columns="event_type", values="event_id", aggfunc="count", fill_value=0
    )

    figure, axis = plt.subplots(figsize=(8, 4.4), layout="constrained")
    axis.hist(data["magnitude"], bins="auto", color="#216869", edgecolor="white")
    axis.axvline(data["magnitude"].median(), color="#963b21", linestyle="--", label="Median")
    axis.set(xlabel="Reported magnitude", ylabel="Events", title="Distribution of reported magnitudes")
    axis.legend()
    save_plot(figure, directory / PLOT_FILES[0])

    figure, axis = plt.subplots(figsize=(8, 4.4), layout="constrained")
    markers = ("o", "^", "s", "D")
    for index, (event_type, subset) in enumerate(data.groupby("event_type")):
        axis.scatter(subset["magnitude"], subset["depth_km"], label=event_type,
                     alpha=0.7, marker=markers[index % len(markers)])
    axis.set(xlabel="Reported magnitude", ylabel="Depth (km)", title="Reported depth and magnitude by event type")
    axis.legend()
    save_plot(figure, directory / PLOT_FILES[1])

    figure, axis = plt.subplots(figsize=(8, 4.4), layout="constrained")
    daily.plot.bar(stacked=True, ax=axis, color=plt.cm.tab20(np.linspace(0, 1, len(daily.columns))))
    axis.set(xlabel="Event date (UTC)", ylabel="Events", title="Recorded events by UTC day and type")
    axis.legend(title="Event type")
    axis.tick_params(axis="x", labelrotation=30)
    save_plot(figure, directory / PLOT_FILES[2])

    summary = {
        "numeric_statistics": data[["magnitude", "depth_km", "relative_amplitude"]].describe().to_dict(),
        "categories": {
            column: data[column].value_counts().to_dict()
            for column in ["event_type", "status", "network", "magnitude_type", "depth_class"]
        },
        "by_event_type": grouped.round(3).to_dict(orient="index"),
        "daily_counts": daily.to_dict(orient="index"),
        "reviewed_shallow_earthquakes_magnitude_at_least_2_5": len(reviewed),
        "event_time_min": data["event_time"].min().isoformat(),
        "event_time_max": data["event_time"].max().isoformat(),
    }
    return summary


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
            events = pd.read_sql_query(f"SELECT {', '.join(COLUMNS)} FROM events ORDER BY event_id", connection)
        events["event_time"] = pd.to_datetime(events["event_time"], utc=True)
        print(json.dumps(analyze(events, args.figures), indent=2, ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error, pd.errors.DatabaseError) as error:
        parser.exit(1, f"{error}\n")
