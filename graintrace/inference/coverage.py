"""Build the observed setting map for a single current comparison."""

from collections import defaultdict


STEPS = tuple(range(13))
BANDS = tuple(range(7))


def status_of(total, comparable, accepted):
    if not total:
        return "unobserved"
    if not comparable:
        return "reference-needed"
    if not accepted:
        return "outside"
    if accepted < comparable:
        return "mixed"
    return "within"


def coverage_grid(readings):
    group = defaultdict(list)
    summary = defaultdict(int)
    for item in readings:
        group[item["band"], item["step"]].append(item)
    rows = []
    for band in BANDS:
        row = []
        for step in STEPS:
            records = group[band, step]
            accepted = sum(entry["qualifies"] for entry in records)
            adjusted = [entry["distance"] for entry in records if entry["distance"] is not None]
            state = status_of(len(records), len(adjusted), accepted)
            row.append({
                "step": step, "band": band, "observed": len(records), "adjusted": len(adjusted),
                "accepted": accepted, "best": min(adjusted, default=None),
                "readings": [entry["id"] for entry in records], "state": state,
                "batches": sorted({entry["batch"] for entry in records}),
                "zones": sorted({entry["zone"] for entry in records}),
            })
            summary[state] += 1
        rows.append(row)
    return {"rows": rows, "steps": STEPS, "bands": BANDS, "counts": dict(summary)}
