"""Printable tray paperwork and delimited round summaries."""

import csv
from html import escape
from io import StringIO


STYLE = """
  *{box-sizing:border-box}
  body{font:14px/1.45 system-ui,sans-serif;color:#192a2e;max-width:870px;margin:28px auto;padding:0 20px}
  h1,h2{font-family:Georgia,serif;line-height:1.2}
  header{border-bottom:2px solid #425d5d;padding-bottom:8px}
  .facts{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:5px 18px}
  dd{margin:0}
  .tray{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;list-style:none;padding:0}
  .tray li{min-height:74px;border:1px solid #b8c6c1;padding:8px;break-inside:avoid}
  .tray .control{border:2px solid #4a7567}
  .tray .empty{color:#637574;border-style:dashed}
  .tray p{margin:4px 0}
  table{border-collapse:collapse;width:100%;font-size:.93em}
  td,th{border:1px solid #b8c6c1;text-align:start;padding:7px;vertical-align:top}
  th{background:#ecf2f0}
  tr{break-inside:avoid}
  .box{background:#f5f8f6;border-top:1px solid #b8c6c1;padding:9px;margin:13px 0}
  .manual td{height:32px}
  .manual th:nth-child(n+3){min-width:55px}
  .manual tbody td:nth-child(n+3){background:#fafcfb}
  .signoff{display:grid;grid-template-columns:1fr 1fr;gap:25px;margin-top:20px}
  .signoff p{border-bottom:1px solid #8fa9a0;min-height:33px}
  @media print{body{margin:0;padding:0}h2{break-after:avoid}}
"""


def vector(values):
    if values is None:
        return "—"
    return " / ".join(f"{value:.2f}" for value in values)


def setting(entry):
    if not entry:
        return "Not assigned"
    if entry["kind"] == "control":
        return "Local reference"
    return f"A {entry['step']} · B {entry['band']} · {entry['layer'].replace('>', ' → ')}"


def formatted(value):
    return escape(str(value), quote=True)


def table(titles, records):
    topics = "".join(f'<th scope="col">{formatted(title)}</th>' for title in titles)
    rows = []
    for record in records:
        cells = "".join(f"<td>{formatted(value)}</td>" for value in record)
        rows.append(f"<tr>{cells}</tr>")
    return f"<table><thead><tr>{topics}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def opening(title, description, facts):
    labels = "".join(f"<dt>{formatted(key)}</dt><dd>{formatted(value)}</dd>" for key, value in facts)
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"><title>'
        f"{formatted(title)}</title><style>{STYLE}</style><main><header>"
        f"<h1>{formatted(title)}</h1><p>{formatted(description)}</p>"
        f'<dl class="facts">{labels}</dl></header>'
    )


def ticket_facts(report):
    record = report["ticket"]
    query = record["query"]
    return [
        ("Target L* / a* / b*", vector(query["target"])), ("Tolerance ΔE", query["tolerance"]),
        ("Candidate interval", record["candidate"]), ("Layer", query["layer"]),
        ("Reference zone for study", query["zone"] or "All zones"),
        ("Stage", "Returned" if report["closed"] else "Awaiting return"),
        ("Result batch", record["result_batch"] or "—"),
    ]


def tray_map(entries):
    cells = []
    for item in entries:
        spec = item["issued"]
        role = spec["kind"] if spec else "empty"
        reason = spec.get("source", "") if spec else ""
        cells.append(
            f'<li class="{role}"><strong>{formatted(item["slot"])}</strong>'
            f"<p>{formatted(setting(spec))}</p><small>{formatted(reason)}</small></li>"
        )
    return '<h2>Issued tray by physical slot</h2><ol class="tray">' + "".join(cells) + "</ol>"


def blank_readings(report):
    body = []
    for item in report["slots"]:
        spec = item["issued"]
        if spec:
            body.append([item["slot"], setting(spec), "", "", "", ""])
    header = table(["Slot", "Expected reading", "L*", "a*", "b*", "Bench note"], body)
    return (
        '<div class="manual"><p class="box">Write the three measured components by issued slot, '
        'then transfer the complete tray into the workbench.</p>'
        f'{header}</div><section class="signoff"><p>Measured by</p><p>Reading date</p></section>'
    )


def ticket_sheet(report):
    record = report["ticket"]
    title = "Tray ticket " + record["code"]
    intro = "Issued placement and sample identity. Record only the readings from these physical slots."
    first = opening(title, intro, ticket_facts(report))
    measured = []
    for item in report["slots"]:
        returned = item["returned"]
        values = item["comparison"]
        if returned:
            measured.append([
                item["slot"], returned["id"], vector(returned["color"]), vector(values["corrected"]) if values else "—",
                f"{values['distance']:.3f}" if values and values["distance"] is not None else "—",
            ])
    if measured:
        readback = "<h2>Archived return</h2>" + table(
            ["Slot", "Archived reading", "Measured", "Corrected", "Corrected ΔE"], measured
        )
    else:
        readback = "<h2>Bench measurements</h2>" + blank_readings(report)
    return first + tray_map(report["slots"]) + readback + "</main></html>"


def cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def records_csv(names, rows):
    stream = StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow(names)
    writer.writerows([cell(value) for value in record] for record in rows)
    return "\ufeff" + stream.getvalue()


def ticket_csv(report):
    rows = []
    for item in report["slots"]:
        issued = item["issued"]
        if not issued:
            continue
        after = item["returned"]
        result = item["comparison"]
        rows.append([
            report["ticket"]["code"], item["slot"], issued["kind"], issued.get("step"), issued.get("band"),
            issued.get("layer"), issued.get("source"), after["id"] if after else "",
            *(after["color"] if after else [None] * 3), result["distance"] if result else None,
        ])
    return records_csv(
        ["Ticket", "Slot", "Kind", "A", "B", "Layer", "Source", "Reading", "L*", "a*", "b*", "Corrected delta"],
        rows,
    )


def report_csv(report):
    rows = []
    for record in report["comparisons"]:
        rows.append([
            record["id"], record["batch"], record["zone"], record["step"], record["band"], record["layer"],
            *record["color"], *(record["corrected"] or [None] * 3), record["raw_distance"], record["distance"],
            " / ".join(record["controls"]), "yes" if record["qualifies"] else "no",
        ])
    return records_csv(
        ["Reading", "Batch", "Zone", "A", "B", "Layer", "L*", "a*", "b*", "Corrected L*", "Corrected a*",
         "Corrected b*", "Raw delta", "Corrected delta", "Local reference IDs", "Within tolerance"],
        rows,
    )
