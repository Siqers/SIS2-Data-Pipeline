"""Build the English example report from the recorded verification run."""
import hashlib
import json
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

METRICS = Path("data/verification.json")
OUTPUT = Path("report/project_report.pdf")
NAVY = "#142c40"
TEAL = "#216869"
YERDAULET_NAME = "Toktagul Yerdaulet Yermekuly"
NURALY_NAME = "Amankulov Nuraly"


def page(pdf, number, title):
    fig = plt.figure(figsize=(8.27, 11.69), facecolor="white")
    fig.text(.09, .957, "KBTU  /  DATA COLLECTION & PREPARATION  /  SIS 2",
             size=9, color=TEAL, weight="bold")
    fig.text(.09, .90, title, size=23, color=NAVY, weight="bold")
    fig.text(.09, .043, "USGS EARTHQUAKE DATA PIPELINE", size=8, color=TEAL)
    fig.text(.91, .043, str(number), size=8, color=TEAL, ha="right")
    return fig


def paragraph(fig, y, value, width=85):
    content = textwrap.fill(value, width=width, break_long_words=False, break_on_hyphens=False)
    fig.text(.09, y, content, size=11, linespacing=1.5, color=NAVY, va="top")


def heading(fig, y, title):
    fig.text(.09, y, title, size=14, weight="bold", color=TEAL)


def code(fig, y, content):
    fig.text(.095, y, content, family="monospace", size=9, va="top", color=NAVY,
             bbox={"facecolor": "#edf4f4", "edgecolor": "none", "pad": 7})


def table(fig, box, labels, rows):
    ax = fig.add_axes(box)
    ax.axis("off")
    grid = ax.table(cellText=rows, colLabels=labels, cellLoc="left", colLoc="left",
                    colWidths=[.55] + [.45 / (len(labels) - 1)] * (len(labels) - 1),
                    bbox=[0, 0, 1, 1])
    grid.auto_set_font_size(False)
    grid.set_fontsize(10)
    for (row, _), cell in grid.get_celld().items():
        cell.set_edgecolor("white")
        cell.set_facecolor(TEAL if row == 0 else ("#edf4f4" if row % 2 else "#f6f8f8"))
        cell.get_text().set_color("white" if row == 0 else NAVY)


def diagram(fig):
    ax = fig.add_axes([.09, .15, .82, .285])
    ax.axis("off")
    nodes = {
        "USGS API": (.13, .84), "GeoJSON snapshot": (.50, .84), "Kafka Producer": (.87, .84),
        "Kafka topic": (.87, .53), "Kafka Consumer": (.50, .53), "Pandera": (.13, .53),
        "Pandas / NumPy": (.13, .20), "SQLite": (.50, .30), "EDA figures": (.50, .08),
        "Validation errors CSV": (.52, .71),
    }
    artists = {}
    for label, point in nodes.items():
        artists[label] = ax.text(*point, label, ha="center", va="center", size=10, color=NAVY,
                                 bbox={"boxstyle": "round,pad=.45", "fc": "#edf4f4", "ec": TEAL})
    links = [
        ("USGS API", "GeoJSON snapshot"), ("GeoJSON snapshot", "Kafka Producer"),
        ("Kafka Producer", "Kafka topic"), ("Kafka topic", "Kafka Consumer"),
        ("Kafka Consumer", "Pandera"), ("Pandera", "Pandas / NumPy"),
        ("Pandera", "Validation errors CSV"),
        ("Pandas / NumPy", "SQLite"), ("Pandas / NumPy", "EDA figures"),
    ]
    for origin, target in links:
        ax.annotate("", xy=nodes[target], xytext=nodes[origin],
                    arrowprops={"arrowstyle": "->", "color": TEAL, "shrinkA": 5, "shrinkB": 5,
                                "patchA": artists[origin].get_bbox_patch(),
                                "patchB": artists[target].get_bbox_patch()})


def plot(fig, filename, y):
    ax = fig.add_axes([.09, y, .82, .33])
    ax.imshow(mpimg.imread(Path("figures") / filename))
    ax.axis("off")


def save(pdf, fig):
    pdf.savefig(fig)
    plt.close(fig)


def build():
    m = json.loads(METRICS.read_text(encoding="utf-8"))
    snapshot = Path(m["snapshot"])
    if m["input_mode"] != "snapshot" or hashlib.sha256(snapshot.read_bytes()).hexdigest() != m["snapshot_sha256"]:
        raise ValueError("Run python main.py on the report snapshot before building the PDF")
    m_source = json.loads(snapshot.read_text(encoding="utf-8"))["metadata"]
    eda = m["eda"]
    db = m["database"]
    idem = db["idempotency"]
    counts = eda["categories"]
    mag = eda["numeric_statistics"]["magnitude"]
    depth = eda["numeric_statistics"]["depth_km"]
    largest_network, network_count = max(counts["network"].items(), key=lambda item: item[1])

    with PdfPages(OUTPUT, metadata={"Title": "SIS 2: USGS Earthquake Data Pipeline"}) as pdf:
        f = page(pdf, 1, "USGS Earthquake Data Pipeline")
        paragraph(f, .79, "SIS 2  |  Data Collection & Preparation")
        paragraph(f, .73, "Kazakh-British Technical University (KBTU)")
        paragraph(f, .60, f"Team members: {YERDAULET_NAME}, {NURALY_NAME}")
        paragraph(f, .56, "Instructor: Dina Koishiyeva")
        paragraph(f, .52, "Submission date: November 24, 2026")
        paragraph(f, .32, "Example report based on the preserved USGS GeoJSON snapshot and an executed Kafka and SQLite verification run.")
        save(pdf, f)

        f = page(pdf, 2, "Source and architecture")
        heading(f, .84, "2. Introduction")
        paragraph(f, .81, "The project collects recent seismic events from the USGS Earthquake Catalog, publishes the events to Kafka, validates and transforms them, and persists usable observations in SQLite. The final stage describes the snapshot with summary statistics and plots.")
        heading(f, .70, "3. Data Source and Collection")
        paragraph(f, .67, f"The FDSN Event Web Service query uses format=geojson and limit=200. The preserved response contains {m['collected_records']} features and identifies API version {m_source['api']}. It includes numerical measurements, event and review categories, and Unix timestamps in milliseconds. The live client checks HTTP status, JSON structure and minimum feature count.")
        code(f, .55, 'response = requests.get(URL,\n    params={"format": "geojson", "limit": LIMIT}, timeout=30)\nresponse.raise_for_status()')
        heading(f, .44, "4. Pipeline Architecture")
        diagram(f)
        paragraph(f, .12, "Figure 1. The main script passes cleaned data to both SQLite and the exploratory analysis.")
        save(pdf, f)

        f = page(pdf, 3, "Streaming and data quality")
        heading(f, .84, "5. Apache Kafka Implementation")
        paragraph(f, .81, f"Apache Kafka 4.1.2 ran in Docker at localhost:9092. The producer published {m['published_messages']} JSON messages to sis2-data with acks=all. The consumer received {m['consumed_messages']} messages at the acknowledged offsets, checked the run UUID and stopped after reading every expected message. Decoded events matched the snapshot in source order.")
        code(f, .69, 'payload = json.dumps(record, allow_nan=False).encode("utf-8")\nmetadata = producer.send(topic, key=run_key, value=payload).get(timeout=10)')
        heading(f, .59, "6. Pandera Validation")
        paragraph(f, .56, "A strict DataFrame schema tests data types, event ID format, magnitude and depth ranges, latitude and longitude bounds, event categories, review status and UTC date consistency. Lazy validation reports the row index, column, check and failing value.")
        table(f, [.09, .29, .82, .16], ["Control record", "Observed failed check"], [
            ("Invalid event ID", ", ".join(m["control_failure_checks"]["0"])),
            ("Latitude set to 120 degrees", ", ".join(m["control_failure_checks"]["1"])),
            ("Unparseable event timestamp", "event_time: " + ", ".join(m["control_failure_checks"]["2"])),
        ])
        paragraph(f, .24, f"Pandera accepted {m['valid_records']} source records and rejected {m['invalid_records']}. All {m['invalid_controls_rejected']} separate negative controls failed validation and were excluded from SQLite. The source and control error rows are saved to separate CSV files.")
        save(pdf, f)

        f = page(pdf, 4, "Cleaning and persistence")
        heading(f, .84, "7. Data Cleaning and Transformation")
        missing = sum(m["missing_values_before_validation"].values())
        paragraph(f, .81, f"The selected and parsed fields contained {missing} missing values before validation. Optional magnitude type and place fields have explicit fallback values. Numeric strings are converted to floats, Unix milliseconds to UTC, categorical labels to lowercase and runs of whitespace in places to single spaces.")
        paragraph(f, .69, f"The cleaner found {m['cleaning']['rows_with_duplicate_ids']} rows with repeated IDs and removed {m['cleaning']['duplicates_removed']} duplicates. When IDs repeat, the latest update is retained. NumPy computes 10 raised to the reported magnitude as a relative amplitude proxy and assigns a depth class.")
        heading(f, .57, "8. SQLite3 Database Implementation")
        paragraph(f, .54, f"data/output.db stores events in the events table, keyed by event_id. SQL CHECK constraints protect important ranges and date ordering. A parameterized UPSERT retains newer versions and skips identical rows. SQLite reported {db['database_total']} rows, {db['distinct_ids']} distinct IDs and integrity_check = {db['integrity_check']}.")
        code(f, .43, "SELECT COUNT(*), COUNT(DISTINCT event_id) FROM events;\nSELECT event_type, COUNT(*) FROM events\nGROUP BY event_type ORDER BY event_type;\nPRAGMA integrity_check;")
        table(f, [.09, .15, .82, .14], ["SQL event type", "Rows"], list(db["database_event_types"].items()))
        save(pdf, f)

        f = page(pdf, 5, "9. Exploratory Data Analysis")
        paragraph(f, .84, f"Reported magnitude ranged from {mag['min']:.2f} to {mag['max']:.2f}, with a median of {mag['50%']:.2f} and a mean of {mag['mean']:.2f}. The median depth was {depth['50%']:.2f} km and the maximum was {depth['max']:.2f} km.")
        plot(f, "magnitude_distribution.png", .45)
        f.text(.09, .45, "Figure 2. Histogram of magnitude with a marked median.", size=9, color=NAVY)
        plot(f, "depth_vs_magnitude.png", .11)
        f.text(.09, .11, "Figure 3. Magnitude and depth, colored by event type.", size=9, color=NAVY)
        save(pdf, f)

        f = page(pdf, 6, "Grouped and temporal analysis")
        paragraph(f, .84, f"The largest reporting network in this snapshot was {largest_network} ({network_count} events). The combined filter for reviewed earthquakes, depth below 70 km and magnitude at least 2.5 selected {eda['reviewed_shallow_earthquakes_magnitude_at_least_2_5']} events.")
        table(f, [.09, .62, .82, .13], ["Event type", "Events", "Mean mag.", "Median km"], [
            (category, row["events"], f"{row['mean_magnitude']:.3f}", f"{row['median_depth_km']:.3f}")
            for category, row in eda["by_event_type"].items()
        ])
        plot(f, "events_by_day.png", .24)
        f.text(.09, .24, "Figure 4. Counts by UTC date and type from a Pandas pivot table.", size=9, color=NAVY)
        daily_totals = ", ".join(f"{day}: {sum(row.values())}" for day, row in eda["daily_counts"].items())
        paragraph(f, .18, f"Counts by UTC date were {daily_totals}. Both endpoint dates represent partial days within the query window, which limits comparisons of daily activity.")
        save(pdf, f)

        f = page(pdf, 7, "Verification and conclusions")
        heading(f, .84, "10. Pipeline Testing and Verification")
        stages = [
            ("Collected", m["collected_records"]), ("Published", m["published_messages"]),
            ("Consumed", m["consumed_messages"]), ("Valid USGS records", m["valid_records"]),
            ("Invalid USGS records", m["invalid_records"]), ("Separate rejected controls", m["invalid_controls_rejected"]),
            ("Cleaned", m["cleaned_records"]), ("Stored event IDs", db["stored_records"]),
        ]
        table(f, [.09, .53, .82, .26], ["Stage", "Observed count"], stages)
        paragraph(f, .50, f"Source counts reconcile as consumed = valid + invalid and cleaned = valid minus removed duplicates. The three rejected controls ran separately. The same cleaned dataset was loaded twice into the same database. Row counts were {idem['first_count']} and {idem['second_count']}. The second load changed {idem['second_write_changes']} rows and all ordered table values were identical.")
        code(f, .39, f"First  SHA-256: {idem['first_sha256']}\nSecond SHA-256: {idem['second_sha256']}")
        paragraph(f, .32, f"Kafka run UUID: {m['run_id']}")
        heading(f, .25, "11. Conclusions")
        paragraph(f, .22, f"The executed snapshot run preserved {db['stored_records']} events through Kafka, validation, cleaning and SQLite. The sample contained {counts['event_type'].get('earthquake', 0)} earthquake records and {counts['depth_class'].get('shallow', 0)} events with depth below 70 km. These observations describe the preserved snapshot. Broader claims about seismic activity require a longer observation period and a defined sampling frame.")
        save(pdf, f)

        f = page(pdf, 8, "Contributions and references")
        heading(f, .84, "12. Individual Contributions")
        paragraph(f, .81, f"{YERDAULET_NAME} — Data ingestion and validation. Responsibilities include USGS API collection, Kafka publishing and consumption, and Pandera validation with error diagnostics.")
        paragraph(f, .735, f"{NURALY_NAME} — Data preparation, storage, and analysis. Responsibilities include cleaning and deduplication, SQLite loading and repeat-load verification, and summary statistics and visualizations.")
        heading(f, .64, "13. References")
        references = [
            ("U.S. Geological Survey · Earthquake Catalog API", "https://earthquake.usgs.gov/fdsnws/event/1/"),
            ("U.S. Geological Survey · GeoJSON Summary Format", "https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php"),
            ("Apache Kafka · Docker documentation", "https://kafka.apache.org/41/getting-started/docker/"),
            ("Pandera · Lazy Validation", "https://pandera.readthedocs.io/en/stable/lazy_validation.html"),
            ("SQLite · UPSERT", "https://www.sqlite.org/lang_upsert.html"),
        ]
        for i, (label, url) in enumerate(references):
            y = .60 - i * .07
            f.text(.09, y, label, size=11, color=NAVY)
            f.text(.09, y - .025, url, size=9, color=TEAL, url=url)
        heading(f, .23, "Run evidence")
        paragraph(f, .20, f"Snapshot: {snapshot}. Verification: data/verification.json. Pandera diagnostics: data/validation_errors.csv and data/validation_test_errors.csv.")
        code(f, .125, f"Snapshot SHA-256\n{m['snapshot_sha256']}")
        save(pdf, f)
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    build()
