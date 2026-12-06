"""Inspect an issued two-target tray and organize its return by target."""

from graintrace.archive import SLOTS
from graintrace.color import compare, reference_groups
from graintrace.color.swatches import transform
from graintrace.rounds.paperwork import formatted, opening, table, vector


def inspect_paired_ticket(store, db, code):
    ticket = store.ticket(db, code)
    result_batch = ticket["result_batch"]
    returned = store.batch_history(db, result_batch) if result_batch else ()
    current = {record["slot"]: record for record in returned}
    entries = {entry["slot"]: entry for entry in ticket["entries"]}
    groups = reference_groups(current.values())
    targets = ticket["query"]["targets"]
    slots = []
    target_slots = [set(), set()]
    for slot in SLOTS:
        plan = entries.get(slot)
        record = {"slot": slot, "issued": plan, "returned": current.get(slot), "comparisons": None}
        if plan:
            for index in plan.get("targets", ()):
                target_slots[index].add(slot)
        if plan and current.get(slot) and current[slot]["kind"] == "tile":
            values = []
            for index, target in enumerate(targets):
                value = compare(current[slot], groups, target["target"])
                values.append({
                    "target": index,
                    "distance": value["distance"],
                    "corrected": value["corrected"],
                    "delta": value["delta"],
                    "qualifies": value["distance"] is not None
                    and value["distance"] <= target["tolerance"],
                    "controls": value["controls"],
                })
            record["comparisons"] = values
        slots.append(record)
    closed = result_batch is not None
    return {
        "ticket": ticket,
        "slots": slots,
        "colors": [transform(target["target"]) for target in targets],
        "target_slots": [sorted(group, key=SLOTS.index) for group in target_slots],
        "closed": closed,
        "issued": len(entries),
        "returned": len(current),
        "regions": sorted({cell[0] for cell in entries}),
    }


def paired_index(tickets):
    rows = []
    for card in tickets:
        if card.get("mode") != "paired":
            continue
        shared_slots = [
            entry["slot"] for entry in card["entries"]
            if entry["kind"] == "tile" and entry.get("membership") == "shared"
        ]
        exclusive = [
            entry["slot"] for entry in card["entries"]
            if entry["kind"] == "tile" and entry.get("membership") != "shared"
        ]
        references = [entry["slot"] for entry in card["entries"] if entry["kind"] == "control"]
        rows.append({
            "code": card["code"],
            "candidate": card["candidate"],
            "result_batch": card["result_batch"],
            "shared": shared_slots,
            "exclusive": exclusive,
            "controls": references,
            "layer": card["query"]["layer"],
            "mode": "returned" if card["result_batch"] else "open",
            "targets": card["query"]["targets"],
        })
    return rows


def paired_facts(report):
    record = report["ticket"]
    facts = [
        ("Shared candidate interval", record["candidate"]),
        ("Layer", record["query"]["layer"]),
        ("Reference zone for study", record["query"]["zone"] or "All zones"),
        ("Stage", "Returned" if report["closed"] else "Awaiting return"),
        ("Result batch", record["result_batch"] or "—"),
    ]
    for index, target in enumerate(record["query"]["targets"]):
        facts.append((
            f"Target {index + 1} · {target['name']}",
            f"{vector(target['target'])} · ΔE ≤ {target['tolerance']:.3f}",
        ))
    return facts


def target_slot_section(report):
    sections = ['<h2>Slots that check each target</h2>']
    for index, target in enumerate(report["ticket"]["query"]["targets"]):
        slots = ", ".join(report["target_slots"][index]) or "—"
        shared = [
            item["slot"] for item in report["slots"]
            if item["issued"] and item["issued"].get("membership") == "shared"
        ]
        sections.append(
            f'<p class="box"><strong>{formatted(target["name"])}</strong> — check slots '
            f'{formatted(slots)} (shared tiles: {formatted(", ".join(shared) or "—")})</p>'
        )
    return "".join(sections)


def paired_tray_map(report):
    cells = []
    for item in report["slots"]:
        spec = item["issued"]
        role = spec["kind"] if spec else "empty"
        if spec and spec["kind"] == "tile":
            names = [report["ticket"]["query"]["targets"][i]["name"] for i in spec["targets"]]
            reason = f'{spec.get("source", "")} · {spec["membership"]} · for {", ".join(names)}'
        else:
            reason = spec.get("source", "") if spec else ""
        cells.append(
            f'<li class="{role}"><strong>{formatted(item["slot"])}</strong>'
            f"<p>{formatted(_setting(spec))}</p><small>{formatted(reason)}</small></li>"
        )
    return '<h2>Issued tray by physical slot</h2><ol class="tray">' + "".join(cells) + "</ol>"


def _setting(entry):
    if not entry:
        return "Not assigned"
    if entry["kind"] == "control":
        return "Local reference"
    return f"A {entry['step']} · B {entry['band']} · {entry['layer'].replace('>', ' → ')}"


def paired_blank_readings(report):
    body = []
    for item in report["slots"]:
        spec = item["issued"]
        if spec:
            body.append([item["slot"], _setting(spec), "", "", "", ""])
    header = table(["Slot", "Expected reading", "L*", "a*", "b*", "Bench note"], body)
    return (
        '<div class="manual"><p class="box">Write the three measured components by issued slot. '
        "Every shared slot is checked against both targets on return.</p>"
        f"{header}</div>"
    )


def paired_return_table(report):
    rows = []
    for item in report["slots"]:
        if not item["returned"]:
            continue
        issued_targets = item["issued"].get("targets", ())
        for value in item["comparisons"] or []:
            if value["target"] not in issued_targets:
                continue
            target = report["ticket"]["query"]["targets"][value["target"]]
            rows.append([
                item["slot"], target["name"],
                vector(value["corrected"]),
                "—" if value["distance"] is None else f"{value['distance']:.3f}",
                "within tolerance" if value["qualifies"] else "outside",
                ", ".join(value["controls"]) or "—",
            ])
    if not rows:
        return ""
    return "<h2>Archived return by target</h2>" + table(
        ["Slot", "Target", "Corrected", "Corrected ΔE", "Assessment", "References"], rows
    )


def paired_ticket_sheet(report):
    record = report["ticket"]
    title = "Two-target tray ticket " + record["code"]
    intro = "One shared run plus target-exclusive tiles. Each target lists the slots used to check it."
    first = opening(title, intro, paired_facts(report))
    readback = paired_return_table(report) or ("<h2>Bench measurements</h2>" + paired_blank_readings(report))
    return (
        first + target_slot_section(report) + paired_tray_map(report) + readback +
        "</main></html>"
    )


def paired_ticket_csv(report):
    from graintrace.rounds.paperwork import records_csv

    rows = []
    for item in report["slots"]:
        issued = item["issued"]
        if not issued:
            continue
        names = [report["ticket"]["query"]["targets"][i]["name"] for i in issued.get("targets", ())]
        values = item["comparisons"]
        if values:
            # Only the targets the tile was issued against can assess it.
            values = [value for value in values if value["target"] in issued.get("targets", ())]
        if values:
            for value in values:
                target = report["ticket"]["query"]["targets"][value["target"]]
                rows.append([
                    report["ticket"]["code"], item["slot"], issued["kind"],
                    issued.get("membership", ""), target["name"],
                    issued.get("step"), issued.get("band"), issued.get("layer"), issued.get("source"),
                    item["returned"]["id"], *item["returned"]["color"],
                    value["distance"], "yes" if value["qualifies"] else "no",
                ])
        else:
            # One row per target the slot can check, so the sheet lists every
            # target-slot pairing even before measurements come back.
            for name in names:
                rows.append([
                    report["ticket"]["code"], item["slot"], issued["kind"],
                    issued.get("membership", ""), name,
                    issued.get("step"), issued.get("band"), issued.get("layer"), issued.get("source"),
                    "", *([None] * 3), "", "",
                ])
    return records_csv(
        ["Ticket", "Slot", "Kind", "Membership", "Checks target", "A", "B", "Layer", "Source",
         "Reading", "L*", "a*", "b*", "Corrected delta", "Within tolerance"],
        rows,
    )
