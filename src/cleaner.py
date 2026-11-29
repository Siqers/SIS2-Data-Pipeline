"""Normalize team labels and calculate population-adjusted medal counts."""
import numpy as np

from src.api_client import MEDALS


def clean_data(valid):
    data = valid.copy()
    data["team"] = data["team"].str.strip()
    data = data.drop_duplicates()
    conflicts = data.loc[data.duplicated("team", keep=False), "team"].unique()
    if len(conflicts):
        raise ValueError(f"Conflicting medal rows for: {', '.join(sorted(conflicts))}")
    data = data.sort_values("team").reset_index(drop=True)
    for column in MEDALS:
        data[column] = data[column].astype(int)
    data["medals_per_million"] = np.divide(data["total"] * 1_000_000, data["population"])
    rates = data["medals_per_million"].dropna()
    if not np.isfinite(rates).all():
        raise ValueError("Medals per million must be finite")
    return data, {
        "missing_values_on_valid_rows": valid.isna().sum().to_dict(),
        "duplicates_removed": len(valid) - len(data),
        "teams_without_population": data.loc[data["population"].isna(), "team"].tolist(),
        "teams_without_gdp_per_capita": data.loc[data["gdp_per_capita"].isna(), "team"].tolist(),
    }
