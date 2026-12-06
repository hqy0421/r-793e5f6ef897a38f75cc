import { button, colorCell, descriptor, dialogTitle, field, label, node, round, select, statistic, status, table, values } from "./widgets.js";

function groupTable(labelName, rows) {
  return table([labelName, "Readings", "Corrected", "Within tolerance", "Outside", "Uncorrected", "Median ΔE"],
    rows.map(row => [row.value, row.readings, row.adjusted, row.accepted, row.outside,
      row.readings - row.adjusted, round(row.middle)]));
}

function compareRecord(row, swatches) {
  const card = node("section", null, { class: "studio-note" });
  card.append(node("h3", row.id), node("p", descriptor(row)));
  card.append(table(["Reading", "L* / a* / b*", "Swatch", "ΔE to target"], [
    ["Measured", values(row.color), colorCell(swatches.raw), round(row.raw_distance)],
    ["Corrected", values(row.corrected), colorCell(swatches.adjusted), round(row.distance)],
  ]));
  if (row.controls.length) card.append(node("p", "Local references: " + row.controls.join(", ")));
  else card.append(node("p", "There was no local reference for this reading."));
  return card;
}

function stateOf(reading) {
  if (reading.distance === null) return "missing";
  return reading.qualifies ? "pass" : "fail";
}

function chosenSettings(data, source, select) {
  const tableRows = data.settings.filter(item => !source || item.zones.includes(source));
  return table(["Band B", "Step A", "Readings", "Corrected", "Within tolerance", "Zones", "Evidence"],
    tableRows.map(row => [
      row.band, row.step, row.observed, row.adjusted, row.accepted, row.zones.join(", "),
      button("Inspect B" + row.band + " A" + row.step, () => select(row)),
    ]));
}

export function analysisDialog(dialog, api, request) {
  const note = node("p", null, { role: "status" });
  const body = node("div");
  const summary = node("div", null, { class: "studio-stats" });
  const target = node("p");
  const detail = node("div");
  const controls = node("div", null, { class: "studio-form" });
  const resultType = select([["tiles", "Readings"], ["zones", "Reference zones"], ["batches", "Batches"], ["map", "Settings"]]);
  const zone = select([["", "All zones"], ["A", "A"], ["B", "B"], ["C", "C"]]);
  const grade = select([["", "Any evidence"], ["pass", "Within tolerance"], ["fail", "Outside tolerance"],
    ["missing", "No local reference"]]);
  const search = field("search", "", { maxlength: 64, placeholder: "Find a reading" });
  const reset = button("Reset filters", () => {
    search.value = grade.value = zone.value = "";
    limit = 35;
    draw();
  });
  controls.append(label("Break down by", resultType), label("Zone", zone), label("Evidence", grade),
    label("Search IDs", search), reset);
  controls.hidden = true;
  dialogTitle(dialog, "Comparison evidence in detail", "Inspect the current comparison by reference zone, batch or setting.");
  dialog.append(note, target, controls, summary, body, detail);
  let data;
  let limit = 35;
  let investigation;

  function showReading(row) {
    investigation = row.id;
    detail.replaceChildren(compareRecord(row, data.swatches.readings[row.id]));
    for (const action of body.querySelectorAll("button[data-reading]")) {
      action.setAttribute("aria-pressed", String(action.dataset.reading === investigation));
    }
  }

  function showSettings(row) {
    detail.replaceChildren(node("h3", "Band " + row.band + " · Step " + row.step), node("p", row.readings.join(", ")),
      ...row.readings.map(id => {
        const current = data.comparisons.find(tile => tile.id === id);
        return button("Inspect " + id, () => showReading(current));
      }));
  }

  function draw() {
    if (!data) return;
    detail.replaceChildren();
    grade.disabled = search.disabled = resultType.value !== "tiles";
    zone.disabled = resultType.value === "batches";
    if (resultType.value === "zones") {
      const here = data.zones.filter(row => !zone.value || row.value === zone.value);
      if (here.length) {
        body.replaceChildren(groupTable("Zone", here));
      } else {
        body.replaceChildren(node("p", "No compared readings from zone " + zone.value + "."));
      }
    } else if (resultType.value === "batches") {
      body.replaceChildren(groupTable("Batch", data.batches));
    } else if (resultType.value === "map") {
      body.replaceChildren(chosenSettings(data, zone.value, showSettings));
    } else {
      const needle = search.value.trim().toLocaleLowerCase();
      const reads = data.comparisons.filter(row => (!zone.value || row.zone === zone.value) &&
        (!grade.value || stateOf(row) === grade.value) && (!needle || row.id.includes(needle)));
      const rows = reads.slice(0, limit).map(row => {
        const act = button(row.id, () => showReading(row));
        act.dataset.reading = row.id;
        act.setAttribute("aria-pressed", String(investigation === row.id));
        return [act, row.zone, descriptor(row), round(row.raw_distance), round(row.distance),
          colorCell(data.swatches.readings[row.id].adjusted)];
      });
      body.replaceChildren(node("p", reads.length + " readings in this view."),
        table(["Reading", "Zone", "Setting", "Raw ΔE", "Corrected ΔE", "Corrected swatch"], rows));
      if (reads.length > limit) body.append(button("Show 35 more", () => { limit += 35; draw(); }));
    }
  }

  for (const input of [resultType, zone, grade, search]) input.addEventListener("input", () => {
    limit = 35;
    draw();
  });
  status(note, "Calculating the active comparison…");
  api("/api/report", request).then(report => {
    if (!note.isConnected) return;
    data = report;
    controls.hidden = false;
    target.replaceChildren(colorCell(data.swatches.target), node("span", " Target " + values(request.target) +
      " · maximum ΔE " + round(request.tolerance)));
    summary.replaceChildren(statistic("Readings", data.counts.readings), statistic("Within tolerance", data.counts.qualified),
      statistic("No local reference", data.counts.without_reference), statistic("Intervals", data.counts.intervals));
    status(note, "Monitor swatches are illustrative; distances use the archived numerical readings.");
    draw();
  }).catch(error => { if (note.isConnected) status(note, error.message, true); });
}
