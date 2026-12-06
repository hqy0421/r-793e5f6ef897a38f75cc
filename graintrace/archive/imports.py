"""Validate whole trays of manually recorded synthetic readings before adding them."""

from io import StringIO
import csv

from graintrace.archive import SLOTS, identifier, label, observation


HEADER = ("slot", "kind", "step", "band", "layer", "lightness", "axis_a", "axis_b")
LIMIT = 18000


def entry(fields):
    if len(fields) != len(HEADER):
        raise ValueError(f"Expected {len(HEADER)} columns.")
    record = dict(zip(HEADER, (field.strip() for field in fields)))
    try:
        result = {
            "slot": record["slot"].upper(), "kind": record["kind"].lower(),
            "color": [float(record[field]) for field in HEADER[-3:]],
        }
    except ValueError as error:
        raise ValueError("Enter three numeric color components.") from error
    if result["kind"] == "tile":
        try:
            result["step"], result["band"] = int(record["step"]), int(record["band"])
        except ValueError as error:
            raise ValueError("Use whole-number coordinates for a tile.") from error
        result["layer"] = record["layer"]
    elif any(record[field] for field in ("step", "band", "layer")):
        raise ValueError("A reference uses empty step, band and layer fields.")
    return observation(result)


def read_tray(body):
    if not isinstance(body, str) or len(body) > LIMIT:
        raise ValueError("Use CSV text of at most 18,000 characters.")
    source = StringIO(body.removeprefix("\ufeff"))
    reader = csv.reader(source, strict=True)
    try:
        header = next(reader, [])
        if tuple(field.strip().lower() for field in header) != HEADER:
            raise ValueError("CSV requires columns in this order: " + ", ".join(HEADER))
        found = []
        seen = set()
        problems = []
        for columns in reader:
            if not columns or not any(item.strip() for item in columns):
                continue
            try:
                value = entry(columns)
                slot = value["slot"]
                if slot in seen:
                    raise ValueError(f"Repeated reading for {slot}.")
                seen.add(slot)
                found.append(value)
            except ValueError as error:
                problems.append({"row": reader.line_num, "detail": str(error)})
        if not found and not problems:
            problems.append({"row": 1, "detail": "The tray has no data rows."})
        filled = sorted(seen, key=SLOTS.index)
        return {
            "readings": found, "issues": problems, "filled": filled, "missing": [slot for slot in SLOTS if slot not in seen],
            "controls": [record["slot"] for record in found if record["kind"] == "control"],
            "tiles": len([record for record in found if record["kind"] == "tile"]),
        }
    except csv.Error as error:
        raise ValueError(f"Malformed CSV at line {reader.line_num}: {error}") from error


def import_tray(store, db, code, title, body):
    identifier(code)
    label(title)
    prior = read_tray(body)
    if prior["issues"]:
        raise ValueError("Repair all CSV issues before adding a batch.")
    store.add_batch(db, code, title)
    readings = [store.add_observation(db, code, record) for record in prior["readings"]]
    return {"code": code, "label": title, "readings": readings, "slots": prior["filled"]}


def export_tray(store, db, code):
    identifier(code)
    if not any(item["code"] == code for item in store.batches(db)):
        raise LookupError("Batch not found.")
    stream = StringIO(newline="")
    rows = csv.writer(stream, lineterminator="\r\n")
    rows.writerow(HEADER)
    for item in store.batch_history(db, code):
        rows.writerow([
            item["slot"], item["kind"], item.get("step"), item.get("band"), item.get("layer"), *item["color"],
        ])
    return "\ufeff" + stream.getvalue()
