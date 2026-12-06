"""Allocate real tray locations and receive measurements against issued tickets."""

from hashlib import sha256
from itertools import cycle
import json

from graintrace.archive import Conflict, ZONES, SLOTS, identifier, integer, object_body, vector


def allocate(candidate, budget, preferred_zone):
    order = sorted(ZONES, key=lambda zone: zone != preferred_zone)
    entries = []
    specimens = cycle(candidate["representatives"])
    used_zones = order[:min(len(ZONES), budget // 2)]
    for zone in used_zones:
        entries.append({"slot": f"{zone}1", "kind": "control"})
    # Use column 2 across all selected zones before adding a second tile to a zone.
    positions = (f"{zone}{column}" for column in (2, 3) for zone in used_zones)
    for _, slot in zip(range(budget - len(used_zones)), positions):
        tile = next(specimens)
        entries.append({
            "slot": slot,
            "kind": "tile",
            "step": tile["step"],
            "band": tile["band"],
            "layer": tile["layer"],
            "source": tile["id"],
        })
    return sorted(entries, key=lambda item: item["slot"])


def preview(evaluation, candidate_key, budget):
    budget = integer(budget, 2, len(SLOTS))
    candidate = next((item for item in evaluation["candidates"] if item["key"] == candidate_key), None)
    if candidate is None:
        raise LookupError("The candidate does not exist for this comparison.")
    query = evaluation["query"]
    result = {
        "query": query,
        "candidate": candidate_key,
        "evidence": [item["id"] for item in candidate["evidence"]],
        "budget": budget,
        "entries": allocate(candidate, budget, query["zone"]),
    }
    digest = sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    return dict(result, fingerprint=digest)


def receive(store, db, code, request):
    object_body(request)
    ticket = store.ticket(db, code)
    if ticket["result_batch"] is not None:
        raise Conflict("This ticket already has a returned batch.")
    batch = identifier(request.get("batch"))
    readings = object_body(request.get("readings"))
    expected = {entry["slot"] for entry in ticket["entries"]}
    if readings.keys() != expected:
        raise ValueError("Provide exactly one reading for every issued slot.")
    measured = {slot: vector(color) for slot, color in readings.items()}
    store.add_batch(db, batch, request.get("label"))
    for entry in ticket["entries"]:
        store.add_observation(db, batch, dict(entry, color=measured[entry["slot"]]))
    store.close_ticket(db, code, batch)
    return store.ticket(db, code)
