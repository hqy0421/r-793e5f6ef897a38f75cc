"""Describe how one target's evidence responds to changes in tolerance."""

from collections import Counter
from math import isfinite
from statistics import median

from graintrace.archive import object_body
from graintrace.inference import evaluate, intervals


def thresholds(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 8:
        raise ValueError("Choose one to eight tolerance values.")
    if any(type(value) not in (float, int) or not isfinite(value) or not 0 < value <= 50 for value in values):
        raise ValueError("Tolerance options must be finite, greater than zero and no higher than 50.")
    return sorted({float(value) for value in values})


def hist(records, count=8):
    measured = [row["distance"] for row in records if row["distance"] is not None]
    if not measured:
        return {"bands": [], "median": None, "longest": None}
    upper = max(max(measured), 0.01)
    width = upper / count
    buckets = [[] for _ in range(count)]
    for row in records:
        value = row["distance"]
        if value is not None:
            buckets[min(count - 1, int(value / width))].append(row["id"])
    slots = [{"start": index * width, "end": (index + 1) * width, "samples": len(ids), "ids": ids}
             for index, ids in enumerate(buckets)]
    return {"bands": slots, "median": median(measured), "longest": max(measured)}


def changes(earlier, newer):
    statements = []
    for value in newer:
        intersecting = [row["key"] for row in earlier if row["band"] == value["band"] and
                        row["start"] <= value["end"] and value["start"] <= row["end"]]
        if not intersecting:
            reason = "new"
        elif len(intersecting) > 1:
            reason = "merged"
        elif value["key"] in intersecting:
            reason = "same-span"
        else:
            reason = "extended"
        statements.append({
            "key": value["key"], "band": value["band"], "start": value["start"], "end": value["end"],
            "reason": reason, "related": intersecting, "evidence": [entry["id"] for entry in value["evidence"]],
        })
    return statements


def sensitivity(history, request):
    object_body(request)
    allowed = thresholds(request.get("thresholds"))
    base = evaluate(history, request.get("query"))
    comparisons = base["comparisons"]
    rows = []
    earlier = []
    for tolerance in allowed:
        qualified = [dict(item, qualifies=item["distance"] is not None and item["distance"] <= tolerance)
                     for item in comparisons]
        candidates = intervals(qualified)
        count = Counter(item["zone"] for item in qualified if item["qualifies"])
        rows.append({
            "tolerance": tolerance, "qualifying": sum(count.values()), "zones": dict(sorted(count.items())),
            "missing": sum(entry["distance"] is None for entry in comparisons),
            "intervals": changes(earlier, candidates),
        })
        earlier = candidates
    active_zone = base["query"]["zone"]
    return {
        "query": base["query"], "checks": rows, "distribution": hist(comparisons),
        "readings": [entry["id"] for entry in comparisons], "bins": len(allowed),
        "zones": [active_zone] if active_zone else sorted({entry["zone"] for entry in comparisons}),
    }
