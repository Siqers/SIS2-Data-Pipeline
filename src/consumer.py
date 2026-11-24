"""Read exactly the acknowledged messages of a selected producer run."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from time import monotonic

from kafka import KafkaConsumer, TopicPartition
from kafka.errors import KafkaError

from src.producer import BROKER, MANIFEST


def consume_data(manifest, broker=BROKER, timeout=30):
    run_key = manifest["run_id"].encode()
    ordered_offsets = [tuple(pair) for pair in manifest["offsets"]]
    pending = defaultdict(set)
    for partition, offset in ordered_offsets:
        pending[TopicPartition(manifest["topic"], partition)].add(offset)
    if not pending or sum(map(len, pending.values())) != len(ordered_offsets):
        raise ValueError("Manifest offsets must be nonempty and unique")

    consumer = KafkaConsumer(
        bootstrap_servers=broker,
        enable_auto_commit=False,
        auto_offset_reset="none",
        request_timeout_ms=10000,
    )
    found = {}
    try:
        consumer.assign(list(pending))
        for partition, offsets in pending.items():
            consumer.seek(partition, min(offsets))
        deadline = monotonic() + timeout
        while pending and monotonic() < deadline:
            for partition, messages in consumer.poll(timeout_ms=500).items():
                offsets = pending[partition]
                for message in messages:
                    if message.offset in offsets:
                        if message.key != run_key:
                            raise ValueError(f"Run key mismatch at {partition}:{message.offset}")
                        found[partition.partition, message.offset] = json.loads(message.value)
                        offsets.remove(message.offset)
                if not offsets:
                    consumer.pause(partition)
                    del pending[partition]
        if pending:
            raise RuntimeError(f"Consumer timed out after receiving {len(found)}/{len(ordered_offsets)} messages")
    finally:
        consumer.close()
    print(f"Consumed messages: {len(found)} (run {manifest['run_id']})")
    return [found[pair] for pair in ordered_offsets]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--broker", default=BROKER)
    args = parser.parse_args()
    try:
        consume_data(json.loads(args.manifest.read_text(encoding="utf-8")), args.broker)
    except (KafkaError, RuntimeError, ValueError, KeyError, OSError) as error:
        parser.exit(1, f"{error}\n")
