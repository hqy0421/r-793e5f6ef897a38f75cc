"""Read-only summaries of the active historical comparison."""

from collections import defaultdict
from statistics import median

from graintrace.archive import ZONES
from graintrace.color.swatches import compare_swatches
from graintrace.inference import evaluate
from graintrace.inference.coverage import coverage_grid


def summarize(comparisons, field):
    values = defaultdict(list)
    for entry in comparisons:
        values[entry[field]].append(entry)
    rows = []
    for key, records in sorted(values.items()):
        measured = [record for record in records if record["distance"] is not None]
        good = [record for record in measured if record["qualifies"]]
        rows.append({
            "value": key, "readings": len(records), "adjusted": len(measured), "accepted": len(good),
            "outside": len(measured) - len(good), "missing": len(records) - len(measured),
            "best": min((record["distance"] for record in measured), default=None),
            "middle": median(record["distance"] for record in measured) if measured else None,
            "samples": [record["id"] for record in good],
        })
    return rows


def setting_trace(comparisons):
    grouped = defaultdict(list)
    for entry in comparisons:
        grouped[entry["band"], entry["step"]].append(entry)
    rows = []
    for (band, step), group in sorted(grouped.items()):
        accepted = [row for row in group if row["qualifies"]]
        adjusted = [row for row in group if row["distance"] is not None]
        rows.append({
            "band": band, "step": step, "accepted": len(accepted), "adjusted": len(adjusted), "observed": len(group),
            "zones": [zone for zone in ZONES if any(item["zone"] == zone for item in group)],
            "readings": [value["id"] for value in group],
        })
    return rows


def study_report(history, request):
    data = evaluate(history, request)
    comparisons = data["comparisons"]
    adjusted = [entry["distance"] for entry in comparisons if entry["distance"] is not None]
    return {
        "query": data["query"],
        "comparisons": comparisons,
        "intervals": data["candidates"],
        "zones": summarize(comparisons, "zone"),
        "batches": summarize(comparisons, "batch"),
        "settings": setting_trace(comparisons),
        "coverage": coverage_grid(comparisons),
        "swatches": compare_swatches(comparisons, data["query"]["target"]),
        "counts": {
            "readings": len(comparisons), "adjusted": len(adjusted),
            "without_reference": len(comparisons) - len(adjusted),
            "qualified": sum(entry["qualifies"] for entry in comparisons),
            "intervals": len(data["candidates"]),
        },
    }
