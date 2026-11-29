"""Publish a snapshot and record the broker-assigned offsets for this run."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from kafka import KafkaProducer
from kafka.errors import KafkaError

from src.api_client import SNAPSHOT, read_snapshot

BROKER = "localhost:9092"
TOPIC = "sis2-paris-2024"
MANIFEST = Path("data/kafka_run.json")


def publish_data(records, broker=BROKER, topic=TOPIC):
    run_id = uuid4().hex
    producer = KafkaProducer(
        bootstrap_servers=broker,
        acks="all",
        max_block_ms=10000,
    )
    run_key = run_id.encode("utf-8")
    offsets = []
    try:
        for record in records:
            payload = json.dumps(record, allow_nan=False).encode("utf-8")
            metadata = producer.send(topic, key=run_key, value=payload).get(timeout=10)
            offsets.append([metadata.partition, metadata.offset])
    except (KafkaError, ValueError) as error:
        raise RuntimeError(f"Publishing failed after {len(offsets)} acknowledgements: {error}") from error
    finally:
        producer.close(timeout=5)
    print(f"Published messages: {len(offsets)} (run {run_id})")
    return {"run_id": run_id, "topic": topic, "offsets": offsets}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--broker", default=BROKER)
    args = parser.parse_args()
    try:
        manifest = publish_data(read_snapshot(args.snapshot), args.broker)
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    except (KafkaError, RuntimeError, ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
