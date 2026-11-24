"""Collect and preserve the original USGS GeoJSON response."""
import argparse
import json
from pathlib import Path

import requests

URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
SNAPSHOT = Path("data/raw_data.json")
LIVE_SNAPSHOT = Path("data/live_data.json")
LIMIT = 200


def get_features(document):
    if not isinstance(document, dict) or document.get("type") != "FeatureCollection":
        raise ValueError("Expected a GeoJSON FeatureCollection")
    features = document.get("features")
    if not isinstance(features, list) or len(features) < LIMIT:
        raise ValueError(f"Expected at least {LIMIT} USGS features")
    return features


def read_snapshot(path=SNAPSHOT):
    return get_features(json.loads(path.read_text(encoding="utf-8")))


def collect_data(path=LIVE_SNAPSHOT):
    try:
        response = requests.get(URL, params={"format": "geojson", "limit": LIMIT}, timeout=30)
        response.raise_for_status()
        records = get_features(response.json())
    except (requests.RequestException, ValueError) as error:
        raise RuntimeError(f"USGS collection failed: {error}") from error
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=LIVE_SNAPSHOT)
    try:
        print(f"Collected records: {len(collect_data(parser.parse_args().output))}")
    except (RuntimeError, OSError) as error:
        parser.exit(1, f"{error}\n")
