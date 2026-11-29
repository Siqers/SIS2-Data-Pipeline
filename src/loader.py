"""Upsert Paris 2024 medal rows into SQLite and verify idempotency."""
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from src.api_client import INDICATORS, MEDALS

DATABASE = Path("data/output.db")
TABLE = "paris_2024_medals"
COLUMNS = ("team", "economy_code", *MEDALS, *INDICATORS, "medals_per_million")
CREATE_TABLE = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    team TEXT PRIMARY KEY NOT NULL,
    economy_code TEXT,
    gold INTEGER NOT NULL CHECK (gold >= 0),
    silver INTEGER NOT NULL CHECK (silver >= 0),
    bronze INTEGER NOT NULL CHECK (bronze >= 0),
    total INTEGER NOT NULL CHECK (total > 0 AND total = gold + silver + bronze),
    population REAL CHECK (population > 0),
    gdp_per_capita REAL CHECK (gdp_per_capita > 0),
    medals_per_million REAL CHECK (medals_per_million > 0)
)
"""


def load_and_verify(data, path=DATABASE):
    if data.empty:
        raise ValueError("Cannot replace the medal table with an empty dataset")
    path.parent.mkdir(parents=True, exist_ok=True)
    names = ", ".join(COLUMNS)
    assignments = ", ".join(f"{column} = excluded.{column}" for column in COLUMNS[1:])
    placeholders = ", ".join("?" for _ in COLUMNS)
    differences = " OR ".join(f"{TABLE}.{column} IS NOT excluded.{column}" for column in COLUMNS[1:])
    upsert = f"""
        INSERT INTO {TABLE} ({names}) VALUES ({placeholders})
        ON CONFLICT(team) DO UPDATE SET {assignments}
        WHERE {differences}
    """
    values = data.loc[:, list(COLUMNS)].astype(object)
    rows = list(values.where(values.notna(), None).itertuples(index=False, name=None))
    query = f"SELECT {names} FROM {TABLE} ORDER BY team"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(CREATE_TABLE)
        connection.executemany(upsert, rows)
        team_parameters = ", ".join("?" for _ in rows)
        connection.execute(
            f"DELETE FROM {TABLE} WHERE team NOT IN ({team_parameters})",
            [row[0] for row in rows],
        )
        first = connection.execute(query).fetchall()
        changes_before = connection.total_changes
        connection.executemany(upsert, rows)
        second_changes = connection.total_changes - changes_before
        second = connection.execute(query).fetchall()
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        stored = len(set(rows).intersection(second))
        if first != second or second_changes or stored != len(rows) or len(second) != len(rows) or integrity != "ok":
            raise RuntimeError("SQLite verification failed")
    return {
        "stored_records": stored, "database_total": len(second), "integrity_check": integrity,
        "idempotency": {
            "passed": True, "second_write_changes": second_changes,
            "first_count": len(first), "second_count": len(second),
            "first_sha256": table_digest(first), "second_sha256": table_digest(second),
        },
    }


def table_digest(rows):
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
