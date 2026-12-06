import { button, colorCell, descriptor, dialogTitle, exportFile, field, label, link, node, round, select, statistic, status, table, values } from "./widgets.js";

const csvHeader = "slot,kind,step,band,layer,lightness,axis_a,axis_b";
const csvExample = csvHeader + "\r\nA1,control,,,,60,0,0\r\nA2,tile,4,2,veil>field,64,12,8\r\n";

function drawZone(inspection, region) {
  const output = node("section", null, { class: "studio-note" });
  output.append(node("h3", "Zone " + region.zone + " readback"));
  if (region.reference_reports.length) {
    output.append(node("h4", "Local references"), table(
      ["Reference", "Measured L* / a* / b*", "ΔE to expected", "ΔE to zone mean", "Tiles using it"],
      region.reference_reports.map(row => [
        row.id, values(row.color), round(row.distance_to_expected), round(row.distance_to_zone_mean),
        row.tile_ids.length,
      ]),
    ));
  } else {
    output.append(node("p", "There are no references in this zone."));
  }
  if (region.tile_reports.length) {
    output.append(node("h4", "Affected tile readings"), table(
      ["Tile", "Setting", "Measured", "Adjusted", "Applied change", "Reference IDs"],
      region.tile_reports.map(row => [
        row.id, "A " + row.step + " · B " + row.band + " · " + row.layer, values(row.raw), values(row.adjusted),
        values(row.shift), row.reference_ids.join(", ") || "—",
      ]),
    ));
  } else output.append(node("p", "No tile readings use this zone."));
  inspection.replaceChildren(output);
}

function renderAudit(content, report) {
  const head = node("div", null, { class: "studio-heading" });
  const explanation = node("div");
  explanation.append(node("h3", report.batch.label),
    node("p", "The raw tray CSV carries original slot coordinates and measured values."));
  head.append(explanation, link("Download raw tray CSV",
    "/exports/batches/" + encodeURIComponent(report.batch.code) + ".csv", true));
  const counters = node("div", null, { class: "studio-stats" });
  counters.append(statistic("Recorded slots", report.occupied), statistic("Free slots", report.free),
    statistic("Tiles lacking a local reference", report.unreferenced));
  const rows = report.zones.map(zone => [
    zone.zone, zone.tiles, zone.controls, values(zone.average), values(zone.shift), round(zone.spread),
    colorCell(zone.swatch),
  ]);
  const boards = node("div", null, { class: "studio-board" });
  const inspection = node("div");
  for (const region of report.zones) {
    const zone = node("section");
    zone.append(node("h3", "Zone " + region.zone), button("Read zone " + region.zone, () => drawZone(inspection, region)));
    for (const cell of region.slots) {
      const value = cell.reading;
      const row = node("article", null, { class: "studio-cell" });
      row.append(node("strong", cell.slot), node("p", descriptor(value)), node("small", values(value?.color)));
      zone.append(row);
    }
    boards.append(zone);
  }
  content.replaceChildren(head, counters,
    table(["Zone", "Tiles", "References", "Mean reference", "Shift L* / a* / b*", "Max pair ΔE", "Swatch"], rows), boards,
    inspection);
}

export async function archiveAudit(dialog, api, preferred) {
  const note = node("p", null, { role: "status" });
  const result = node("div");
  const filter = node("div", null, { class: "studio-buttons" });
  dialogTitle(dialog, "Batch reference audit", "Check which physical zones have their own reference and how the reference readings differ.");
  dialog.append(note, filter, result);
  let sequence = 0;
  status(note, "Reading available batches…");
  try {
    const response = await api("/api/workbench");
    if (!note.isConnected) return;
    if (!response.batches.length) {
      status(note, "Open or import a batch to see it here.");
      return;
    }
    const input = select(response.batches.map(item => [item.code, item.code + " · " + item.label]), preferred);
    async function view() {
      const ticket = ++sequence;
      status(note, "Reading " + input.value + "…");
      try {
        const report = await api("/api/batches/" + encodeURIComponent(input.value) + "/audit");
        if (ticket !== sequence || !note.isConnected) return;
        renderAudit(result, report);
        status(note, "Reference comparison uses the stable reference " + values(report.reference) + ".");
      } catch (error) {
        if (ticket === sequence) status(note, error.message, true);
      }
    }
    filter.append(label("Batch", input), button("Refresh audit", view));
    input.addEventListener("change", view);
    await view();
  } catch (error) {
    status(note, error.message, true);
  }
}

export function importDialog(dialog, api, visited) {
  const source = node("textarea", null, { rows: 7, maxlength: 18000, spellcheck: "false" });
  const file = field("file", "", { accept: ".csv,text/csv" });
  const code = field("text", "", { required: true, maxlength: 32, pattern: "[a-z0-9][a-z0-9-]{0,31}" });
  const name = field("text", "", { required: true, maxlength: 80 });
  const form = node("form", null, { class: "studio-form" });
  const extra = node("div", null, { class: "studio-form" });
  const summary = node("div");
  const note = node("p", null, { role: "status" });
  const submit = node("button", "Add the validated tray", { type: "submit" });
  const inspect = button("Check the CSV", validate);
  const sample = button("Insert sample rows", () => {
    source.value = csvExample;
    invalidate();
  });
  const template = button("Download template", () => exportFile("graintrace-example-tray.csv", csvExample, "text/csv"));
  extra.append(label("Load a CSV file", file), sample, template, inspect);
  form.append(label("New batch code", code), label("Batch label", name), submit);
  let lastChecked = null;
  let busy = false;
  let version = 0;
  dialogTitle(dialog, "Import a manually recorded tray", "Check its slot identities and color readings before adding the new batch.");
  dialog.append(extra, label("Tray CSV", source), note, summary, form);

  function invalidate() {
    ++version;
    lastChecked = null;
    submit.disabled = true;
    summary.replaceChildren();
  }

  async function validate() {
    if (busy) return;
    const body = source.value;
    invalidate();
    const ticket = version;
    inspect.disabled = true;
    try {
      const draft = await api("/api/read-tray", { csv: body });
      if (ticket !== version || !note.isConnected) return;
      summary.replaceChildren(node("p", draft.filled.length + " filled slots · " + draft.tiles +
        " tiles · " + draft.controls.length + " references"));
      if (draft.issues.length) summary.append(table(["CSV row", "Problem"],
        draft.issues.map(issue => [issue.row, issue.detail])));
      if (draft.readings.length) summary.append(table(["Slot", "Kind / setting", "Reading"],
        draft.readings.map(item => [item.slot, descriptor(item), values(item.color)])));
      if (!draft.issues.length) {
        lastChecked = body;
        submit.disabled = false;
      }
      status(note, draft.issues.length ? "Repair the marked rows before import." : "The CSV is ready to add to a new batch.", Boolean(draft.issues.length));
    } catch (error) {
      if (ticket === version) status(note, error.message, true);
    } finally {
      inspect.disabled = false;
    }
  }

  file.addEventListener("change", async () => {
    const selected = file.files[0];
    file.value = "";
    if (!selected) return;
    invalidate();
    const ticket = version;
    try {
      if (selected.size > 72000) throw new Error("The input file is too large.");
      const text = await selected.text();
      if (ticket !== version) return;
      source.value = text;
      await validate();
    } catch (error) {
      if (ticket === version) status(note, error.message, true);
    }
  });
  source.addEventListener("input", invalidate);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (busy || lastChecked === null || lastChecked !== source.value) return;
    busy = submit.disabled = source.disabled = true;
    try {
      const saved = await api("/api/import-tray", { code: code.value, label: name.value, csv: lastChecked });
      dialog.close();
      visited(saved.code);
    } catch (error) {
      status(note, error.message, true);
    } finally {
      busy = source.disabled = false;
      submit.disabled = lastChecked !== source.value;
    }
  });
  invalidate();
}
