"""Flatten GeoJSON events and produce row-level Pandera diagnostics."""
from copy import deepcopy

import pandas as pd
import pandera.pandas as pa

EVENT_TYPES = {
    "earthquake", "explosion", "quarry blast", "chemical explosion",
    "mining explosion", "rock burst", "induced or triggered event",
    "nuclear explosion", "ice quake", "landslide", "other event",
    "acoustic noise", "sonic boom", "experimental explosion",
    "building collapse", "mine collapse", "volcanic eruption", "unknown",
}
UTC_DTYPE = pd.DatetimeTZDtype(unit="us", tz="UTC")
EARLIEST_EVENT = pd.Timestamp("1900-01-01", tz="UTC")


def flatten(record):
    record = record if isinstance(record, dict) else {}
    properties = record.get("properties")
    properties = properties if isinstance(properties, dict) else {}
    geometry = record.get("geometry")
    geometry = geometry if isinstance(geometry, dict) else {}
    coords = geometry.get("coordinates")
    point = [None] * 3
    if geometry.get("type") == "Point" and isinstance(coords, list) and len(coords) == 3:
        point = coords
    return {
        "event_id": record.get("id"),
        "magnitude": properties.get("mag"),
        "magnitude_type": properties.get("magType"),
        "event_type": properties.get("type"),
        "status": properties.get("status"),
        "network": properties.get("net"),
        "place": properties.get("place"),
        "event_time": properties.get("time"),
        "updated_time": properties.get("updated"),
        "longitude": point[0],
        "latitude": point[1],
        "depth_km": point[2],
    }


def prepare(records):
    data = pd.DataFrame([flatten(record) for record in records])
    for column in ["event_id", "magnitude_type", "event_type", "status", "network", "place"]:
        data[column] = data[column].map(lambda value: value if isinstance(value, str) else None).astype("string")
    for column in ["magnitude", "longitude", "latitude", "depth_km"]:
        data[column] = pd.to_numeric(
            data[column].map(lambda value: value if isinstance(value, (int, float, str)) and not isinstance(value, bool) else None), errors="coerce"
        ).astype(float)
    for column in ["event_time", "updated_time"]:
        milliseconds = data[column].map(
            lambda value: value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
        )
        data[column] = pd.to_datetime(milliseconds, unit="ms", utc=True, errors="coerce").astype(UTC_DTYPE)
    return data


def validate(data):
    latest = pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)
    schema = pa.DataFrameSchema(
        {
            "event_id": pa.Column("string", pa.Check.str_matches(r"^[A-Za-z0-9_-]+$")),
            "magnitude": pa.Column(float, pa.Check.in_range(-5, 10)),
            "magnitude_type": pa.Column("string", pa.Check.str_matches(r"^[A-Za-z0-9]+$"), nullable=True),
            "event_type": pa.Column("string", pa.Check(lambda s: s.str.strip().str.lower().isin(EVENT_TYPES))),
            "status": pa.Column("string", pa.Check(lambda s: s.str.strip().str.lower().isin(["automatic", "reviewed"]))),
            "network": pa.Column("string", pa.Check.str_matches(r"^[A-Za-z0-9]+$")),
            "place": pa.Column("string", nullable=True),
            "event_time": pa.Column(UTC_DTYPE, pa.Check.in_range(EARLIEST_EVENT, latest)),
            "updated_time": pa.Column(UTC_DTYPE, pa.Check.in_range(EARLIEST_EVENT, latest)),
            "longitude": pa.Column(float, pa.Check.in_range(-180, 180)),
            "latitude": pa.Column(float, pa.Check.in_range(-90, 90)),
            "depth_km": pa.Column(float, pa.Check.in_range(-15, 800)),
        },
        checks=pa.Check(
            lambda frame: (frame["updated_time"] >= frame["event_time"])
            | frame["updated_time"].isna() | frame["event_time"].isna(),
            error="update must be at or after event",
        ),
        strict=True,
    )
    try:
        return schema.validate(data, lazy=True), pd.DataFrame(
            columns=["schema_context", "column", "check", "check_number", "failure_case", "index"]
        )
    except pa.errors.SchemaErrors as error:
        failures = error.failure_cases.copy()
        if failures["index"].isna().any():
            raise RuntimeError(f"Validation failed at schema level: {error}") from error
        return data.drop(index=failures["index"].unique()), failures


def make_test_records(example):
    records = [deepcopy(example) for _ in range(3)]
    records[0]["id"] = "invalid id #"
    records[1]["geometry"]["coordinates"][1] = 120
    records[2]["properties"]["time"] = "invalid timestamp"
    return records
