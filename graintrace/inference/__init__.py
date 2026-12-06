"""Explain historical comparisons and identify supported intervals."""

from collections import defaultdict
from itertools import groupby

from graintrace.archive import LAYERS, ZONES, choice, object_body, vector
from graintrace.color import compare, reference_groups


def query_body(value):
    object_body(value)
    tolerance = value.get("tolerance")
    if type(tolerance) not in (int, float) or not 0 < tolerance <= 50:
        raise ValueError("Tolerance must be greater than zero and no higher than 50.")
    return {
        "target": vector(value.get("target")),
        "tolerance": float(tolerance),
        "layer": choice(value.get("layer"), LAYERS, "layer order"),
        "zone": choice(value.get("zone", ""), ("", *ZONES), "zone"),
    }


def intervals(comparisons):
    by_band = defaultdict(list)
    for tile in comparisons:
        if tile["qualifies"]:
            by_band[tile["band"]].append(tile)

    candidates = []
    for band, tiles in sorted(by_band.items()):
        by_step = defaultdict(list)
        for tile in tiles:
            by_step[tile["step"]].append(tile)
        # Consecutive observed settings have a constant difference from their sequence index.
        for _, group in groupby(enumerate(sorted(by_step)), key=lambda pair: pair[1] - pair[0]):
            steps = [step for _, step in group]
            evidence = [tile for step in steps for tile in by_step[step]]
            representatives = [
                min(by_step[step], key=lambda tile: (tile["distance"], tile["id"]))
                for step in steps
            ]
            start, end = steps[0], steps[-1]
            candidates.append({
                "key": f"b{band}-{start}-{end}",
                "band": band,
                "start": start,
                "end": end,
                "layer": evidence[0]["layer"],
                "evidence": evidence,
                "representatives": representatives,
                "best_distance": min(tile["distance"] for tile in evidence),
            })
    return sorted(candidates, key=lambda item: (-len(item["representatives"]), item["best_distance"], item["key"]))


def evaluate(history, request):
    query = query_body(request)
    groups = reference_groups(history)
    comparisons = []
    for tile in history:
        if tile["kind"] != "tile" or tile["layer"] != query["layer"]:
            continue
        if query["zone"] and tile["zone"] != query["zone"]:
            continue
        result = compare(tile, groups, query["target"])
        result["qualifies"] = result["distance"] is not None and result["distance"] <= query["tolerance"]
        comparisons.append(result)
    return {"query": query, "comparisons": comparisons, "candidates": intervals(comparisons)}
