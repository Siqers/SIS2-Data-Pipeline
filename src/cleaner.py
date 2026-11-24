"""Clean validated events and derive meaningful earthquake measurements."""
import numpy as np


def clean_data(valid):
    missing = valid.isna().sum().to_dict()
    data = valid.copy()
    for column in ["event_type", "status", "network", "magnitude_type"]:
        data[column] = data[column].str.strip().str.lower()
    data["magnitude_type"] = data["magnitude_type"].fillna("unknown")
    data["place"] = data["place"].str.replace(r"\s+", " ", regex=True).str.strip()
    data["place"] = data["place"].replace("", None).fillna("Unknown")
    duplicate_rows = int(data.duplicated("event_id", keep=False).sum())
    data = data.sort_values(["updated_time", "event_id"], kind="stable")
    data = data.drop_duplicates("event_id", keep="last").sort_values("event_id").reset_index(drop=True)
    # A difference of one magnitude unit corresponds to about ten times the amplitude.
    data["relative_amplitude"] = np.power(10.0, data["magnitude"].to_numpy())
    data["depth_class"] = np.select(
        [data["depth_km"] < 70, data["depth_km"] < 300],
        ["shallow", "intermediate"],
        default="deep",
    )
    return data, {
        "missing_values_on_valid_rows": missing,
        "rows_with_duplicate_ids": duplicate_rows,
        "duplicates_removed": len(valid) - len(data),
    }
