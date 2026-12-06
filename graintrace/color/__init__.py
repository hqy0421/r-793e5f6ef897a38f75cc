"""Compare readings on a common color scale using local references."""

from collections import defaultdict
from math import dist
from statistics import mean

REFERENCE = (60.0, 0.0, 0.0)


def reference_groups(history):
    groups = defaultdict(list)
    for item in history:
        if item["kind"] == "control":
            groups[item["batch"], item["zone"]].append(item)
    return groups


def compare(tile, groups, target):
    controls = groups.get((tile["batch"], tile["zone"]), [])
    result = dict(tile, raw_distance=dist(tile["color"], target), controls=[])
    if not controls:
        return dict(result, corrected=None, distance=None, delta=None)
    average = [mean(values) for values in zip(*(item["color"] for item in controls))]
    corrected = [
        measured - (observed - reference)
        for measured, observed, reference in zip(tile["color"], average, REFERENCE)
    ]
    return dict(
        result,
        corrected=corrected,
        distance=dist(corrected, target),
        delta=[value - wanted for value, wanted in zip(corrected, target)],
        controls=[item["id"] for item in controls],
    )
