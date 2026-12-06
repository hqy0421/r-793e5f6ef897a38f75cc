"""Compare one corrected reading against two nearby target colors at once.

The two target colors are close enough that a single physical tile can serve as
evidence for both. A reading is only marked *shared* when the same corrected
vector passes each target's own tolerance. Readings that pass just one target
stay exclusive to that target, and a reading without a local reference never
qualifies for either side.
"""

from collections import defaultdict
from itertools import groupby
from math import dist

from graintrace.archive import LAYERS, ZONES, choice, object_body, vector
from graintrace.color import compare, reference_groups


def one_target(value, position):
    target = vector(value.get("target"))
    tolerance = value.get("tolerance")
    if type(tolerance) not in (int, float) or not 0 < tolerance <= 50:
        raise ValueError(f"Target {position} tolerance must be greater than zero and no higher than 50.")
    name = value.get("name")
    if name is not None and (not isinstance(name, str) or not 1 <= len(name.strip()) <= 24):
        raise ValueError(f"Target {position} name must be 1–24 characters.")
    return {"target": target, "tolerance": float(tolerance),
            "name": name.strip() if isinstance(name, str) and name.strip() else f"Target {position}"}


def pair_body(value):
    object_body(value)
    targets = value.get("targets")
    if not isinstance(targets, list) or len(targets) != 2:
        raise ValueError("Send exactly two target colors.")
    first = one_target(targets[0], 1)
    second = one_target(targets[1], 2)
    if first["target"] == second["target"] and first["tolerance"] == second["tolerance"]:
        raise ValueError("Use the single-target comparison for two identical targets and tolerances.")
    return {
        "targets": [first, second],
        "layer": choice(value.get("layer"), LAYERS, "layer order"),
        "zone": choice(value.get("zone", ""), ("", *ZONES), "zone"),
    }


def assessed_tile(tile, groups, query):
    first, second = query["targets"]
    base = compare(tile, groups, first["target"])
    distance_a = base["distance"]
    if distance_a is None:
        distance_b = None
        corrected = None
    else:
        # compare() already produced the target-independent corrected vector.
        corrected = base["corrected"]
        distance_b = dist(corrected, second["target"])
    passes_a = distance_a is not None and distance_a <= first["tolerance"]
    passes_b = distance_b is not None and distance_b <= second["tolerance"]
    if passes_a and passes_b:
        membership = "shared"
    elif passes_a:
        membership = "first"
    elif passes_b:
        membership = "second"
    else:
        membership = "outside"
    return {
        **base,
        "corrected": corrected,
        "distance_first": distance_a,
        "distance_second": distance_b,
        "passes_first": passes_a,
        "passes_second": passes_b,
        "membership": membership,
    }


def group_intervals(tiles, key_prefix, membership):
    """Build consecutive step intervals from tiles of one membership class."""
    # Second-target-only tiles are ranked by their second-target distance;
    # every other class is anchored by the first-target distance.
    rank = (lambda tile: tile["distance_second"]) if membership == "second" else \
        (lambda tile: tile["distance_first"])
    by_band = defaultdict(list)
    for tile in tiles:
        by_band[tile["band"]].append(tile)

    candidates = []
    for band, members in sorted(by_band.items()):
        by_step = defaultdict(list)
        for tile in members:
            by_step[tile["step"]].append(tile)
        for _, group in groupby(enumerate(sorted(by_step)), key=lambda pair: pair[1] - pair[0]):
            steps = [step for _, step in group]
            evidence = [tile for step in steps for tile in by_step[step]]
            representatives = [
                min(by_step[step], key=lambda tile: (rank(tile), tile["id"]))
                for step in steps
            ]
            candidates.append({
                "key": f"{key_prefix}-b{band}-{steps[0]}-{steps[-1]}",
                "band": band,
                "start": steps[0],
                "end": steps[-1],
                "layer": evidence[0]["layer"],
                "membership": membership,
                "evidence": evidence,
                "representatives": representatives,
                "best_distance": min(rank(tile) for tile in evidence),
            })
    return sorted(
        candidates,
        key=lambda item: (-len(item["representatives"]), item["best_distance"], item["key"]),
    )


def evaluate_pair(history, request):
    query = pair_body(request)
    groups = reference_groups(history)
    comparisons = []
    for tile in history:
        if tile["kind"] != "tile" or tile["layer"] != query["layer"]:
            continue
        if query["zone"] and tile["zone"] != query["zone"]:
            continue
        comparisons.append(assessed_tile(tile, groups, query))

    shared = [tile for tile in comparisons if tile["membership"] == "shared"]
    first_only = [tile for tile in comparisons if tile["membership"] == "first"]
    second_only = [tile for tile in comparisons if tile["membership"] == "second"]
    # Per-target evidence keeps the shared rows too, so the sheet can show every
    # slot that can check a target; allocation of exclusive tiles uses the
    # membership-specific lists so a shared setting is never re-issued alone.
    first_view = shared + first_only
    second_view = shared + second_only
    return {
        "query": query,
        "comparisons": comparisons,
        "shared_candidates": group_intervals(shared, "shared", "shared"),
        "first_candidates": group_intervals(first_view, "first", "first"),
        "second_candidates": group_intervals(second_view, "second", "second"),
        "first_exclusive_candidates": group_intervals(first_only, "first-only", "first"),
        "second_exclusive_candidates": group_intervals(second_only, "second-only", "second"),
        "counts": {
            "readings": len(comparisons),
            "shared": len(shared),
            "first_only": sum(tile["membership"] == "first" for tile in comparisons),
            "second_only": sum(tile["membership"] == "second" for tile in comparisons),
            "outside": sum(tile["membership"] == "outside" for tile in comparisons),
            "missing_reference": sum(tile["distance_first"] is None for tile in comparisons),
        },
    }
