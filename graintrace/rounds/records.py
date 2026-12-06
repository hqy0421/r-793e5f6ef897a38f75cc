"""Read an issued tray and its archived return without recomputing positions."""

from graintrace.archive import SLOTS
from graintrace.color import compare, reference_groups
from graintrace.color.swatches import transform


def inspect_ticket(store, db, code):
    ticket = store.ticket(db, code)
    result_batch = ticket["result_batch"]
    returned = store.batch_history(db, result_batch) if result_batch else ()
    current = {record["slot"]: record for record in returned}
    entries = {entry["slot"]: entry for entry in ticket["entries"]}
    groups = reference_groups(current.values())
    target = ticket["query"]["target"]
    slots = []
    for slot in SLOTS:
        plan = entries.get(slot)
        returned = current.get(slot)
        record = {"slot": slot, "issued": plan, "returned": returned, "comparison": None}
        if plan and returned and returned["kind"] == "tile":
            value = compare(returned, groups, target)
            record["comparison"] = {
                **value,
                "sample": transform(value["color"]),
                "corrected_sample": transform(value["corrected"]) if value["corrected"] else None,
            }
        slots.append(record)
    closed = result_batch is not None
    return {
        "ticket": ticket, "slots": slots, "color": transform(target), "closed": closed,
        "issued": len(entries), "returned": len(current), "regions": sorted({cell[0] for cell in entries}),
    }


def lineup_index(tickets):
    rows = []
    for card in tickets:
        if card.get("mode") == "paired":
            # Paired tickets are listed by the dedicated two-target index.
            continue
        references = [entry["slot"] for entry in card["entries"] if entry["kind"] == "control"]
        readings = [entry for entry in card["entries"] if entry["kind"] == "tile"]
        rows.append({
            "code": card["code"], "candidate": card["candidate"], "result_batch": card["result_batch"],
            "tiles": len(readings), "controls": references,
            "mode": "returned" if card["result_batch"] else "open",
            "layer": card["query"]["layer"], "tolerance": card["query"]["tolerance"], "target": card["query"]["target"],
        })
    return rows


def elapsed_overview(tickets, batches):
    names = {batch["code"]: batch["label"] for batch in batches}
    cards = []
    for one in tickets:
        if one.get("mode") == "paired":
            continue
        count = {zone: {"reference": 0, "tiles": 0} for zone in ("A", "B", "C")}
        for slot in one["entries"]:
            region = count[slot["slot"][0]]
            region["reference" if slot["kind"] == "control" else "tiles"] += 1
        returned = one["result_batch"]
        cards.append({
            "ticket": one["code"], "candidate": one["candidate"], "layer": one["query"]["layer"],
            "zones": count, "issued": len(one["entries"]), "returned": bool(returned),
            "batch": returned, "label": names.get(returned), "target": one["query"]["target"],
        })
    return {
        "tickets": cards, "total": len(cards), "returned": sum(card["returned"] for card in cards),
        "in_progress": sum(not card["returned"] for card in cards),
        "total_slots": sum(card["issued"] for card in cards),
    }
