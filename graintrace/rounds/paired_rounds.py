"""Allocate one tray that answers two nearby target colors.

A shared tile is a single physical tile whose corrected reading already passed
both targets, so it hangs on both targets at once. When the tray still has room
after the shared run, each target receives its own exclusive tile, taking turns
so neither target is starved by the other.
"""

from hashlib import sha256
from itertools import cycle
import json

from graintrace.archive import ZONES, integer


def tile_entry(slot, tile, targets):
    entry = {
        "slot": slot,
        "kind": "tile",
        "step": tile["step"],
        "band": tile["band"],
        "layer": tile["layer"],
        "source": tile["id"],
        "membership": tile["membership"],
        "targets": list(targets),
    }
    return entry


def pick_candidate(evaluation, pool, key, label):
    candidate = next((item for item in evaluation[pool] if item["key"] == key), None)
    if candidate is None:
        raise LookupError(f"The {label} interval does not exist for this paired comparison.")
    return candidate


def allocate_pair(evaluation, shared_key, exclusive, budget, preferred_zone):
    shared = pick_candidate(evaluation, "shared_candidates", shared_key, "shared")
    selections = {}
    for membership, pool, supplied in (
        ("first", "first_exclusive_candidates", exclusive.get("first")),
        ("second", "second_exclusive_candidates", exclusive.get("second")),
    ):
        if supplied:
            selections[membership] = pick_candidate(evaluation, pool, supplied, f"{membership} exclusive")

    preferred = preferred_zone or ZONES[0]
    order = sorted(ZONES, key=lambda zone: zone != preferred)
    used_zones = order[:min(len(ZONES), budget // 2)]
    entries = [{"slot": f"{zone}1", "kind": "control"} for zone in used_zones]

    shared_tiles = cycle(shared["representatives"])
    first_tiles = cycle(selections["first"]["representatives"]) if "first" in selections else None
    second_tiles = cycle(selections["second"]["representatives"]) if "second" in selections else None
    positions = (f"{zone}{column}" for column in (2, 3) for zone in used_zones)

    remaining = budget - len(entries)
    # Lay down the shared run first, then alternate exclusive tiles per target.
    for slot, index in zip(positions, range(remaining)):
        if index < len(shared["representatives"]):
            entries.append(tile_entry(slot, next(shared_tiles), (0, 1)))
            continue
        # Past the shared run, interleave exclusive tiles: first, second, first...
        turn = index - len(shared["representatives"])
        if turn % 2 == 0 and first_tiles is not None:
            entries.append(tile_entry(slot, next(first_tiles), (0,)))
        elif second_tiles is not None:
            entries.append(tile_entry(slot, next(second_tiles), (1,)))
        elif first_tiles is not None:
            entries.append(tile_entry(slot, next(first_tiles), (0,)))
    # Keep the preferred zone first; within a zone columns already ascend.
    zone_rank = {zone: index for index, zone in enumerate(order)}
    return sorted(entries, key=lambda item: (zone_rank[item["slot"][0]], item["slot"])), shared, selections


def paired_preview(evaluation, request):
    budget = integer(request.get("budget"), 2, 9)
    shared_key = request.get("candidate")
    if not isinstance(shared_key, str):
        raise ValueError("Choose a shared interval before previewing a tray.")
    exclusive = request.get("exclusive") or {}
    if not isinstance(exclusive, dict):
        raise ValueError("Exclusive interval choices must be sent as an object.")
    entries, shared, selections = allocate_pair(
        evaluation, shared_key, exclusive, budget, evaluation["query"]["zone"]
    )
    result = {
        "mode": "paired",
        "query": evaluation["query"],
        "candidate": shared_key,
        "exclusive": {key: value["key"] for key, value in selections.items()},
        "shared_evidence": [item["id"] for item in shared["evidence"]],
        "budget": budget,
        "entries": entries,
    }
    digest = sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    return dict(result, fingerprint=digest)
