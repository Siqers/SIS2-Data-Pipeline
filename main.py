"""Execute Paris 2024 snapshot → Kafka → Pandera → Pandas/NumPy → SQLite and EDA."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from kafka.errors import KafkaError

from src.analysis import FIGURES, PLOT_FILES, analyze
from src.api_client import LIVE_SNAPSHOT, SNAPSHOT, collect_data, snapshot_records
from src.cleaner import clean_data
from src.consumer import consume_data
from src.loader import DATABASE, load_and_verify
from src.producer import BROKER, MANIFEST, publish_data
from src.validator import make_test_records, prepare, validate


def run(snapshot, live, database, figures, broker):
    if live:
        records = collect_data(snapshot)
        snapshot_bytes = snapshot.read_bytes()
        if records != snapshot_records(json.loads(snapshot_bytes)):
            raise RuntimeError("The live snapshot changed during collection")
    else:
        snapshot_bytes = snapshot.read_bytes()
        records = snapshot_records(json.loads(snapshot_bytes))
    print(f"Collected records: {len(records)} ({snapshot})")
    manifest = publish_data(records, broker)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    consumed = consume_data(manifest, broker)
    if consumed != records:
        raise RuntimeError("Kafka records differ from the source snapshot")

    normalized = prepare(consumed)
    valid, failures = validate(normalized)
    invalid_count = len(normalized) - len(valid)
    failures.assign(source="Paris 2024 / World Bank").to_csv("data/validation_errors.csv", index=False)
    print(f"Valid records: {len(valid)}")
    print(f"Invalid records: {invalid_count}")
    if valid.empty:
        raise RuntimeError("No valid medal records remain after validation")
    control_records = make_test_records(consumed[valid.index[0]])
    control_valid, control_failures = validate(prepare(control_records))
    control_failures.assign(source="synthetic_control").to_csv("data/validation_test_errors.csv", index=False)
    if not control_valid.empty:
        raise RuntimeError("Pandera accepted a deliberately invalid control record")
    print(f"Deliberately invalid controls rejected: {len(control_records)}")

    cleaned, cleaning = clean_data(valid)
    print(f"Cleaned records: {len(cleaned)}")
    database_results = load_and_verify(cleaned, database)
    print(f"Stored records from this run: {database_results['stored_records']}")
    print(json.dumps(database_results, indent=2))
    figures.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=figures) as temporary_directory:
        staged = Path(temporary_directory)
        eda = analyze(cleaned, staged)
        figure_hashes = {
            name: hashlib.sha256((staged / name).read_bytes()).hexdigest() for name in PLOT_FILES
        }
        for name in PLOT_FILES:
            (staged / name).replace(figures / name)
    metrics = {
        "input_mode": "live" if live else "snapshot",
        "snapshot": str(snapshot),
        "snapshot_sha256": hashlib.sha256(snapshot_bytes).hexdigest(),
        "run_id": manifest["run_id"],
        "collected_records": len(records),
        "published_messages": len(manifest["offsets"]),
        "consumed_messages": len(consumed),
        "kafka_payloads_match_snapshot": True,
        "valid_records": len(valid),
        "invalid_records": invalid_count,
        "invalid_controls_rejected": len(control_records),
        "control_failure_checks": {
            str(index): group["check"].tolist()
            for index, group in control_failures.groupby("index")
        },
        "missing_values_before_validation": normalized.isna().sum().to_dict(),
        "cleaned_records": len(cleaned),
        "cleaning": cleaning,
        "database": database_results,
        "eda": eda,
        "figures": str(figures),
        "figure_sha256": figure_hashes,
    }
    Path("data/verification.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--snapshot", type=Path, help="Replay a saved Paris 2024 snapshot (default: data/raw_data.json)")
    source.add_argument("--live", action="store_true", help="Fetch and save a fresh medal and World Bank data")
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--figures", type=Path, default=FIGURES)
    parser.add_argument("--broker", default=BROKER)
    args = parser.parse_args()
    try:
        run(args.snapshot or (LIVE_SNAPSHOT if args.live else SNAPSHOT), args.live, args.database, args.figures, args.broker)
    except (KafkaError, RuntimeError, ValueError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"Pipeline failed: {error}\n")
