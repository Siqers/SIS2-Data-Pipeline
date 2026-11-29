"""Build the English example report from the recorded verification run."""
import hashlib
import json
import textwrap
from io import BytesIO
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
    fig.text(.09, .043, "PARIS 2024 OLYMPIC MEDAL DATA PIPELINE", size=8, color=TEAL)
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


def save(pdf, fig):
    pdf.savefig(fig)
    plt.close(fig)


def build():
    m = json.loads(METRICS.read_text(encoding="utf-8"))
    snapshot = Path(m["snapshot"])
    if m["input_mode"] != "snapshot" or hashlib.sha256(snapshot.read_bytes()).hexdigest() != m["snapshot_sha256"]:
        raise ValueError("Run python main.py on the report snapshot before building the PDF")
    eda = m["eda"]
    db = m["database"]
    idem = db["idempotency"]
    counts = eda["medal_totals"]
    first = eda["top_by_total"][0]
    leaders = eda["top_by_medals_per_million"]
    if leaders:
        first_adjusted = leaders[0]
        population_summary = (
            f"Among teams with population data, {first_adjusted['team']} led by medals "
            f"per million residents ({first_adjusted['medals_per_million']:.1f})."
        )
    else:
        population_summary = "Population data is unavailable for the teams in this run."

    images = {}
    for name in ("medal_totals.png", "medals_per_million.png", "gdp_vs_medals.png"):
        try:
            content = (Path(m["figures"]) / name).read_bytes()
        except OSError as error:
            raise ValueError(f"Missing figure {name}. Run python main.py to regenerate the report inputs.") from error
        if hashlib.sha256(content).hexdigest() != m.get("figure_sha256", {}).get(name):
            raise ValueError(f"Figure {name} does not match the run. Run python main.py before building the PDF.")
        images[name] = mpimg.imread(BytesIO(content), format="png")
    correlation = eda["spearman_gdp_vs_medals"]
    correlation_text = f"{correlation:.3f}" if correlation is not None else "unavailable"

    with PdfPages(OUTPUT, metadata={"Title": "SIS 2: Paris 2024 Olympic Medal Data Pipeline"}) as pdf:
        f = page(pdf, 1, "Paris 2024 Olympic Medal Pipeline")
        paragraph(f, .82, f"Team members — {YERDAULET_NAME}, {NURALY_NAME}")
        paragraph(f, .78, "Instructor — Dina Koishiyeva")
        heading(f, .70, "Research question")
        paragraph(f, .67, "How do medal totals compare after adjusting for population, and how do they vary with GDP per capita among medal-winning teams?")
        heading(f, .56, "Sources and collection")
        paragraph(f, .53, "The scraper reads the Paris 2024 medal table from Wikipedia and verifies that the team-level figures add up to the published totals. The World Bank API supplies 2024 total population (SP.POP.TOTL) and GDP per capita in current US dollars (NY.GDP.PCAP.CD).")
        code(f, .41, "en.wikipedia.org/wiki/2024_Summer_Olympics_medal_table\napi.worldbank.org/v2/country/all/indicator/{indicator}")
        paragraph(f, .31, "The saved snapshot contains the extracted medal rows and API observations. The pipeline joins them by economy codes using World Bank names and explicit mappings for labels such as Great Britain and South Korea.")
        heading(f, .19, "Processing order")
        paragraph(f, .16, "HTML and API → JSON snapshot → Kafka → Pandera → Pandas and NumPy → SQLite and exploratory analysis")
        save(pdf, f)

        f = page(pdf, 2, "Validation and storage")
        heading(f, .83, "Kafka, schema checks and transformation")
        paragraph(f, .80, "The producer records acknowledged message offsets. The consumer reads those offsets and validates the run key. Pandera checks team labels, medal arithmetic and positive economic values. Pandas removes duplicate teams and NumPy calculates medals per million residents.")
        table(f, [.09, .42, .82, .24], ["Check", "Result"], [
            ("Collected and replayed through Kafka", f"{m['consumed_messages']} teams"),
            ("Valid / invalid source records", f"{m['valid_records']} / {m['invalid_records']}"),
            ("Deliberately invalid controls rejected", str(m["invalid_controls_rejected"])),
            ("SQLite rows stored", str(db["stored_records"])),
            ("SQLite integrity check", db["integrity_check"]),
            ("Rows changed on second UPSERT", str(idem["second_write_changes"])),
        ])
        paragraph(f, .37, "The two writes produced the same ordered table content and SHA-256. Missing economic indicators are stored as NULL. The analytical subsets use only teams with the required indicator.")
        paragraph(f, .24, f"Population coverage: {eda['teams_with_population']} teams. GDP per capita coverage: {eda['teams_with_gdp']} teams.")
        save(pdf, f)

        f = page(pdf, 3, "Medals and population")
        paragraph(f, .84, f"The table contains {counts['total']:,} medals. {first['team']} led by total medals ({first['total']}). {population_summary}")
        for filename, y in [("medal_totals.png", .43), ("medals_per_million.png", .07)]:
            ax = f.add_axes([.09, y, .82, .34])
            ax.imshow(images[filename])
            ax.axis("off")
        save(pdf, f)

        f = page(pdf, 4, "GDP and medal totals")
        paragraph(f, .84, f"Among {eda['teams_with_gdp']} medal-winning teams with GDP data, the Spearman rank correlation between GDP per capita and total medals is {correlation_text}.")
        ax = f.add_axes([.09, .40, .82, .37])
        ax.imshow(images["gdp_vs_medals.png"])
        ax.axis("off")
        heading(f, .34, "Interpretation")
        paragraph(f, .30, "The sample includes medal winners only. The comparison cannot establish a causal effect of GDP or describe economies whose teams won no medals. The per-million ranking is sensitive to small populations, and Olympic team coverage may differ from World Bank economy coverage.")
        heading(f, .18, "Team contributions")
        paragraph(f, .15, f"{YERDAULET_NAME} — source collection, Kafka and Pandera validation.")
        paragraph(f, .10, f"{NURALY_NAME} — data cleaning, SQLite and exploratory analysis.")
        save(pdf, f)


if __name__ == "__main__":
    try:
        build()
    except (OSError, ValueError) as error:
        raise SystemExit(f"Report failed: {error}") from None
