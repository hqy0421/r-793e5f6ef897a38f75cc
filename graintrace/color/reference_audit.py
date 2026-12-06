"""Summarize actual reference coverage in each archived tray."""

from collections import defaultdict
from math import dist
from statistics import mean

from graintrace.archive import SLOTS, ZONES, identifier
from graintrace.color import REFERENCE, compare, reference_groups
from graintrace.color.swatches import transform


def audit_batch(batches, readings, code):
    identifier(code)
    batch = next((entry for entry in batches if entry["code"] == code), None)
    if batch is None:
        raise LookupError("Batch not found.")
    tray = [item for item in readings if item["batch"] == code]
    groups = reference_groups(tray)
    grouped = defaultdict(list)
    occupied = set()
    for item in tray:
        grouped[item["zone"]].append(item)
        occupied.add(item["slot"])
    result = []
    for zone in ZONES:
        in_zone = grouped[zone]
        tiles = [value for value in in_zone if value["kind"] == "tile"]
        controls = groups.get((code, zone), [])
        average = [mean(component) for component in zip(*(entry["color"] for entry in controls))]
        shifts = [value - reference for value, reference in zip(average, REFERENCE)] if controls else None
        spread = max((dist(first["color"], second["color"]) for first in controls for second in controls), default=0)
        cells = [
            {"slot": cell, "reading": next((value for value in in_zone if value["slot"] == cell), None)}
            for cell in SLOTS if cell[0] == zone
        ]
        tile_reports = []
        for tile in tiles:
            reading = compare(tile, groups, REFERENCE)
            tile_reports.append({
                "id": tile["id"],
                "step": tile["step"],
                "band": tile["band"],
                "layer": tile["layer"],
                "raw": tile["color"],
                "adjusted": reading["corrected"],
                "shift": None if reading["corrected"] is None else [
                    current - previous for current, previous in zip(reading["corrected"], tile["color"])
                ],
                "reference_ids": reading["controls"],
            })
        references = []
        for control in controls:
            references.append({
                "id": control["id"],
                "color": control["color"],
                "distance_to_expected": dist(control["color"], REFERENCE),
                "distance_to_zone_mean": dist(control["color"], average),
                "tile_ids": [tile["id"] for tile in tiles],
            })
        result.append({
            "zone": zone,
            "count": len(in_zone),
            "tiles": len(tiles),
            "controls": len(controls),
            "without_reference": 0 if controls else len(tiles),
            "average": average or None,
            "shift": shifts,
            "spread": spread if controls else None,
            "swatch": transform(average) if average else None,
            "slots": cells,
            "tile_reports": tile_reports,
            "reference_reports": references,
        })
    return {
        "batch": batch, "reference": list(REFERENCE), "occupied": len(occupied), "free": len(SLOTS) - len(occupied),
        "unreferenced": sum(item["without_reference"] for item in result), "zones": result,
    }
