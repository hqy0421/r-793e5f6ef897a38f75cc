"""Build a printable companion to a saved synthetic color study."""

from collections import defaultdict

from graintrace.rounds.paperwork import formatted, opening, setting, table, vector


def swatches(report):
    target = report["swatches"]["target"]
    box = f'<span class="sample" style="background:{target["hex"]}"></span>'
    return (
        "<style>.sample{display:inline-block;width:38px;height:22px;border:1px solid #79958b;"
        "vertical-align:middle;margin-right:8px}table+table{margin-top:12px}.trace{font-size:.92em}</style>"
        f'<p class="box">{box} Display approximation {formatted(target["hex"])} · '
        f'{formatted(vector(report["query"]["target"]))} measured components</p>'
    )


def print_summary(report):
    metrics = report["counts"]
    labels = [
        ("Compared readings", metrics["readings"]), ("With local reference", metrics["adjusted"]),
        ("Missing local reference", metrics["without_reference"]), ("Within tolerance", metrics["qualified"]),
        ("Candidate intervals", metrics["intervals"]),
    ]
    rows = []
    for item in report["zones"]:
        rows.append([
            item["value"], item["readings"], item["adjusted"], item["accepted"], item["outside"], item["missing"],
            f"{item['middle']:.3f}" if item["middle"] is not None else "—",
        ])
    title = ["Zone", "Readings", "Corrected", "Within", "Outside", "Missing", "Median ΔE"]
    return "<h2>Archive evidence</h2>" + table(["Measure", "Total"], labels) + table(title, rows)


def list_intervals(report):
    rows = []
    for item in report["intervals"]:
        span = str(item["start"]) if item["start"] == item["end"] else f"{item['start']}–{item['end']}"
        rows.append([
            item["band"], span, len(item["evidence"]), f"{item['best_distance']:.3f}",
            ", ".join(item2["id"] for item2 in item["representatives"]),
        ])
    if not rows:
        return "<h2>Candidate intervals</h2><p>No interval qualifies for this target.</p>"
    return "<h2>Candidate intervals</h2>" + table(
        ["Band B", "Step A", "Evidence", "Closest ΔE", "Representative readings"], rows
    )


def read_evidence(report):
    group = defaultdict(list)
    for row in report["comparisons"]:
        group[row["batch"]].append(row)
    if not group:
        return "<h2>Reading details</h2><p>No archived tile matched this layer and zone.</p>"
    sections = ["<h2>Reading details by batch</h2>"]
    for code, rows in sorted(group.items()):
        section = []
        for row in rows:
            outcome = "Missing row reference"
            if row["distance"] is not None:
                outcome = f"{row['distance']:.3f} · " + ("within tolerance" if row["qualifies"] else "outside")
            section.append([
                row["id"], setting(row), vector(row["color"]), vector(row["corrected"]),
                outcome, ", ".join(row["controls"]) or "—",
            ])
        sections.extend([
            '<h3 class="trace">' + formatted(code) + "</h3>",
            table(["Reading", "Setting", "Measured", "Corrected", "Assessment", "Used references"], section),
        ])
    return "".join(sections)


def study_sheet(study, report):
    query = report["query"]
    keys = [
        ("Study code", study["code"]),
        ("Study version", study["revision"]),
        ("Researcher", study["editor"]),
        ("Description last saved", study["updated"]),
        ("Layer", query["layer"]),
        ("Region", query["zone"] or "All"),
        ("Tolerance", f"ΔE ≤ {query['tolerance']:.3f}"),
    ]
    first = opening(study["title"], study["purpose"] or "Study summary from the current archived readings.", keys)
    footer = '<p class="box">This sheet reflects the archive at generation time. An issued tray has its own worksheet.</p>'
    return first + swatches(report) + print_summary(report) + list_intervals(report) + read_evidence(report) + footer + "</main></html>"
