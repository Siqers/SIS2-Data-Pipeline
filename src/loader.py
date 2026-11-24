"""Upsert events into SQLite and compare complete, ordered table snapshots."""
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

DATABASE = Path("data/output.db")
COLUMNS = (
    "event_id", "magnitude", "magnitude_type", "event_type", "status", "network",
    "place", "event_time", "updated_time", "longitude", "latitude", "depth_km",
    "relative_amplitude", "depth_class",
)
CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY NOT NULL,
    magnitude REAL NOT NULL CHECK (magnitude BETWEEN -5 AND 10),
    magnitude_type TEXT NOT NULL,
    event_type TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('automatic', 'reviewed')),
    network TEXT NOT NULL,
    place TEXT NOT NULL,
    event_time TEXT NOT NULL,
    updated_time TEXT NOT NULL,
    longitude REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    latitude REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    depth_km REAL NOT NULL CHECK (depth_km BETWEEN -15 AND 800),
    relative_amplitude REAL NOT NULL CHECK (relative_amplitude > 0),
    depth_class TEXT NOT NULL CHECK (depth_class IN ('shallow', 'intermediate', 'deep')),
    CHECK (updated_time >= event_time)
)
"""


def load_and_verify(data, path=DATABASE):
    path.parent.mkdir(parents=True, exist_ok=True)
    names = ", ".join(COLUMNS)
    assignments = ", ".join(f"{column} = excluded.{column}" for column in COLUMNS[1:])
    placeholders = ", ".join("?" for _ in COLUMNS)
    differences = " OR ".join(f"events.{column} IS NOT excluded.{column}" for column in COLUMNS[1:])
    upsert = f"""
        INSERT INTO events ({names}) VALUES ({placeholders})
        ON CONFLICT(event_id) DO UPDATE SET {assignments}
        WHERE excluded.updated_time >= events.updated_time AND ({differences})
    """
    values = data.loc[:, list(COLUMNS)].copy()
    for column in ["event_time", "updated_time"]:
        values[column] = values[column].dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    rows = list(values.itertuples(index=False, name=None))
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(CREATE_TABLE)
        with connection:
            connection.executemany(upsert, rows)
            first = connection.execute(f"SELECT {names} FROM events ORDER BY event_id").fetchall()
        with connection:
            changes_before = connection.total_changes
            connection.executemany(upsert, rows)
            second_changes = connection.total_changes - changes_before
            second = connection.execute(f"SELECT {names} FROM events ORDER BY event_id").fetchall()
            count, distinct, earliest, latest = connection.execute(
                "SELECT COUNT(*), COUNT(DISTINCT event_id), MIN(event_time), MAX(event_time) FROM events"
            ).fetchone()
            grouped = connection.execute(
                "SELECT event_type, COUNT(*) FROM events GROUP BY event_type ORDER BY event_type"
            ).fetchall()
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    stored = len(set(values["event_id"]).intersection(row[0] for row in second))
    if first != second or second_changes or stored != len(rows) or count != distinct or integrity != "ok":
        raise RuntimeError("SQLite verification failed")
    return {
        "stored_records": stored, "database_total": count, "distinct_ids": distinct,
        "earliest_event_utc": earliest, "latest_event_utc": latest,
        "database_event_types": dict(grouped), "integrity_check": integrity,
        "idempotency": {
            "passed": True, "second_write_changes": second_changes, "first_count": len(first), "second_count": len(second),
            "first_sha256": table_digest(first), "second_sha256": table_digest(second),
        },
    }


def table_digest(rows):
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
