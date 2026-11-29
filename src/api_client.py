"""Scrape Paris 2024 medal counts and enrich teams with World Bank data."""
import argparse
import json
from html.parser import HTMLParser
from pathlib import Path

import requests

MEDAL_URL = "https://en.wikipedia.org/wiki/2024_Summer_Olympics_medal_table"
API_URL = "https://api.worldbank.org/v2/country"
YEAR = 2024
INDICATORS = {"population": "SP.POP.TOTL", "gdp_per_capita": "NY.GDP.PCAP.CD"}
MEDALS = ("gold", "silver", "bronze", "total")
SNAPSHOT = Path("data/raw_data.json")
LIVE_SNAPSHOT = Path("data/live_data.json")

# Olympic labels that differ from World Bank economy names.
ALIASES = {
    "Bahamas": "BHS", "Cape Verde": "CPV", "Chinese Taipei": "TWN",
    "Czech Republic": "CZE", "Egypt": "EGY",
    "Great Britain": "GBR", "Hong Kong": "HKG", "Iran": "IRN",
    "Ivory Coast": "CIV", "Kosovo": "XKX", "Kyrgyzstan": "KGZ",
    "North Korea": "PRK", "Puerto Rico": "PRI", "Saint Lucia": "LCA",
    "Slovakia": "SVK", "South Korea": "KOR",
    "Turkey": "TUR", "Türkiye": "TUR",
}


class MedalTableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.table = None
        self.row = None
        self.cell = None
        self.in_reference = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table" and "wikitable" in attrs.get("class", "").split():
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("th", "td") and self.row is not None:
            self.cell = []
        elif tag == "sup":
            self.in_reference = True

    def handle_data(self, data):
        if self.cell is not None and not self.in_reference:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            self.tables.append(self.table)
            self.table = None
        elif tag == "sup":
            self.in_reference = False


def scrape_medals(html):
    parser = MedalTableParser()
    parser.feed(html)
    parser.close()
    for table in parser.tables:
        if table and table[0][-4:] == ["Gold", "Silver", "Bronze", "Total"]:
            break
    else:
        raise ValueError("Paris 2024 medal table not found")
    records = []
    totals = None
    for row in table[1:]:
        if len(row) < 5 or not all(cell.replace(",", "").isdecimal() for cell in row[-4:]):
            raise ValueError(f"Unexpected medal table row: {row}")
        team = row[-5].removesuffix(" (host nation)").rstrip("*†‡ ").strip()
        counts = dict(zip(MEDALS, (int(cell.replace(",", "")) for cell in row[-4:])))
        if team.startswith("Totals"):
            totals = counts
        else:
            records.append({"team": team, **counts})
    if not records or totals != {key: sum(row[key] for row in records) for key in MEDALS}:
        raise ValueError("Scraped medal counts do not match the source totals")
    return records


def fetch_indicator(session, indicator):
    url = f"{API_URL}/all/indicator/{indicator}"
    page = 1
    values = []
    while True:
        response = session.get(url, params={"date": YEAR, "format": "json", "per_page": 300, "page": page}, timeout=30)
        response.raise_for_status()
        metadata, observations = response.json()
        if not isinstance(observations, list) or not observations:
            raise ValueError(f"Empty World Bank response for {indicator}")
        values.extend(observations)
        if page >= int(metadata["pages"]):
            return values
        page += 1


def snapshot_records(document):
    if not isinstance(document, dict) or document.get("year") != YEAR:
        raise ValueError(f"Expected a Paris {YEAR} snapshot")
    medals = document.get("medals")
    indicators = document.get("indicators")
    if not isinstance(medals, list) or not medals or not all(isinstance(row, dict) for row in medals):
        raise ValueError("Snapshot medals must be a nonempty list of objects")
    if not isinstance(indicators, dict) or set(indicators) != set(INDICATORS):
        raise ValueError("Snapshot must contain population and gdp_per_capita indicator blocks")

    by_name = {}
    by_indicator = {}
    for field, expected_indicator in INDICATORS.items():
        observations = indicators[field]
        if not isinstance(observations, list) or not observations:
            raise ValueError(f"Snapshot indicator {field} must be a nonempty list")
        values = {}
        for index, observation in enumerate(observations):
            label = f"{field} observation {index + 1}"
            try:
                code = observation["countryiso3code"]
                name = observation["country"]["value"]
                indicator = observation["indicator"]["id"]
                year = observation["date"]
                value = observation["value"]
            except (KeyError, TypeError) as error:
                raise ValueError(f"Invalid {label} structure") from error
            if year != str(YEAR) or indicator != expected_indicator:
                raise ValueError(f"{label} must use {expected_indicator} for {YEAR}")
            if not isinstance(code, str) or not isinstance(name, str) or not name.strip():
                raise ValueError(f"Invalid economy in {label}")
            if not code:
                # The API includes aggregate series with no economy code.
                continue
            if len(code) != 3 or not code.isascii() or not code.isalnum():
                raise ValueError(f"Invalid economy code in {label}")
            if code in values or (name in by_name and by_name[name] != code):
                raise ValueError(f"Duplicate or conflicting economy in {label}: {name}")
            values[code] = value
            by_name[name] = code
        by_indicator[field] = values

    records = []
    for medal_row in medals:
        team = medal_row.get("team")
        code = ALIASES.get(team, by_name.get(team)) if isinstance(team, str) else None
        records.append({
            **medal_row,
            "economy_code": code,
            **{field: by_indicator[field].get(code) for field in INDICATORS},
        })
    return records


def read_snapshot(path=SNAPSHOT):
    return snapshot_records(json.loads(path.read_bytes()))


def collect_data(path=LIVE_SNAPSHOT):
    try:
        with requests.Session() as session:
            session.headers["User-Agent"] = "KBTU-SIS2-Paris2024/1.0 (educational data collection)"
            response = session.get(MEDAL_URL, timeout=30)
            response.raise_for_status()
            snapshot = {
                "year": YEAR,
                "medal_source": response.url,
                "medals": scrape_medals(response.text),
                "indicators": {field: fetch_indicator(session, code) for field, code in INDICATORS.items()},
            }
        records = snapshot_records(snapshot)
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        raise RuntimeError(f"Source collection failed: {error}") from error
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=LIVE_SNAPSHOT)
    try:
        print(f"Collected records: {len(collect_data(parser.parse_args().output))}")
    except (RuntimeError, OSError) as error:
        parser.exit(1, f"{error}\n")
