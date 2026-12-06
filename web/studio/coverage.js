import { button, colorCell, descriptor, dialogTitle, label, node, round, select, statistic, status, table, values } from "./widgets.js";

const descriptions = {
  unobserved: "No recorded reading", "reference-needed": "All readings lack a local reference",
  outside: "Corrected readings outside tolerance", mixed: "Both inside and outside tolerance",
  within: "Corrected readings inside tolerance",
};

function chart(report, filter, selected, open) {
  const headings = ["Band B / Step A", ...report.steps];
  const rows = report.rows.map((line, index) => ["Band " + report.bands[index], ...line.map(cell => {
    const label = cell.observed ? cell.accepted + "/" + cell.adjusted : "·";
    const trigger = button(label, () => open(cell), "coverage-cell");
    trigger.disabled = Boolean(filter && cell.state !== filter);
    trigger.dataset.state = cell.state;
    trigger.setAttribute("aria-label", "Band " + cell.band + ", step " + cell.step + " · " +
      descriptions[cell.state] + " · " + cell.observed + " recorded");
    trigger.setAttribute("aria-pressed", String(selected?.step === cell.step && selected?.band === cell.band));
    return trigger;
  })]);
  return table(headings, rows);
}

function noteOf(report, item) {
  const pane = node("section", null, { class: "studio-note" });
  pane.append(node("h3", "Band " + item.band + " · Step " + item.step), node("p", descriptions[item.state]));
  if (!item.readings.length) return pane;
  const slides = new Map(report.comparisons.map(record => [record.id, record]));
  pane.append(node("p", "Observed zones " + item.zones.join(", ") + " · Batches " + item.batches.join(", ")),
    table(["Reading", "Setting", "Measured", "Corrected", "Corrected ΔE", "Swatch"], item.readings.map(id => {
      const value = slides.get(id);
      return [value.id, descriptor(value), values(value.color), values(value.corrected), round(value.distance),
        colorCell(report.swatches.readings[id].adjusted)];
    })));
  return pane;
}

export function coverageDialog(dialog, api, context) {
  const notice = node("p", null, { role: "status" });
  const metrics = node("div", null, { class: "studio-stats" });
  const container = node("div", null, { class: "coverage" });
  const detail = node("div");
  const filter = select([["", "All settings"], ...Object.entries(descriptions)]);
  const toolbar = node("div", null, { class: "studio-form" });
  const clear = button("Clear selected setting", () => {
    chosen = null;
    detail.replaceChildren();
    render();
  });
  clear.disabled = true;
  toolbar.hidden = true;
  toolbar.append(label("Highlight evidence state", filter), clear);
  dialogTitle(dialog, "Setting coverage map", "Read observed settings on the complete A–B grid. Open any cell to see its source readings.");
  dialog.append(notice, metrics, toolbar, container, detail);
  let report;
  let chosen;

  function open(cell) {
    chosen = cell;
    detail.replaceChildren(noteOf(report, chosen));
    render();
  }

  function render() {
    if (!report) return;
    clear.disabled = !chosen;
    container.replaceChildren(chart(report.coverage, filter.value, chosen, open));
  }

  filter.addEventListener("change", render);
  status(notice, "Reading observations from the current comparison…");
  api("/api/report", context).then(data => {
    if (!container.isConnected) return;
    report = data;
    toolbar.hidden = false;
    for (const [state, value] of Object.entries(descriptions)) {
      metrics.append(statistic(value, data.coverage.counts[state] ?? 0));
    }
    status(notice, "Each observed cell shows how many corrected readings are within tolerance, divided by the number corrected.");
    render();
  }).catch(error => status(notice, error.message, true));
}
