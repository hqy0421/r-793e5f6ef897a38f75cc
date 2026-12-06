import { button, dialogTitle, exportFile, field, label, node, round, statistic, status, table } from "./widgets.js";

const states = { new: "New interval", merged: "Joins previous intervals", "same-span": "Same span", extended: "Expanded" };

function readable(bin, last) {
  return round(bin.start, 3) + " – " + round(bin.end, 3) + (last ? " incl." : "");
}

function distanceGraphic(data, display) {
  const chart = node("ol", null, { class: "studio-histogram", "aria-label": "Corrected color distance ranges" });
  if (!data.bands.length) {
    chart.append(node("li", "No measurements had a local reference."));
    return chart;
  }
  const maximum = Math.max(1, ...data.bands.map(bin => bin.samples));
  data.bands.forEach((bin, index) => {
    const range = readable(bin, index + 1 === data.bands.length);
    const entry = node("li");
    const trigger = button(range, () => display(bin, range));
    const bar = node("meter", null, { min: "0", max: maximum, value: bin.samples, "aria-label": bin.samples + " readings" });
    entry.append(trigger, bar, node("strong", bin.samples));
    chart.append(entry);
  });
  return chart;
}

function details(data) {
  const body = node("div");
  for (const [index, row] of data.checks.entries()) {
    const area = node("details", null, { class: "studio-note" });
    area.open = index === 0;
    const caption = "ΔE ≤ " + round(row.tolerance) + " · " + row.qualifying + " readings in " + row.intervals.length + " intervals";
    area.append(node("summary", caption));
    if (row.intervals.length) {
      area.append(table(["Interval", "Change at this threshold", "Previous spans", "Local evidence"], row.intervals.map(value => [
        value.key, index === 0 ? "First selected tolerance" : states[value.reason], value.related.join(", ") || "—",
        value.evidence.join(", "),
      ])));
    } else area.append(node("p", "No interval at this tolerance."));
    body.append(area);
  }
  return body;
}

function responseTable(data) {
  return table(["Tolerance", "Readings within", "By zone", "Missing reference", "Intervals"], data.checks.map(row => [
    round(row.tolerance), row.qualifying,
    Object.entries(row.zones).map(([zone, hits]) => zone + " " + hits).join(" · ") || "—",
    row.missing, row.intervals.length,
  ]));
}

export function sensitivityDialog(dialog, api, query) {
  const form = node("form", null, { class: "studio-form" });
  const base = [query.tolerance * .75, query.tolerance, Math.min(50, query.tolerance * 1.25)];
  const text = field("text", [...new Set(base.map(value => Number(value.toPrecision(5))))].join(", "),
    { maxlength: 80, required: true });
  const measure = node("button", "Compare tolerances", { type: "submit" });
  const output = node("div");
  const picked = node("div");
  const notice = node("p", null, { role: "status" });
  const save = button("Save study response JSON", () => {
    if (report) exportFile("graintrace-tolerance-study.json", JSON.stringify(report, null, 2) + "\n", "application/json");
  });
  save.disabled = true;
  form.append(label("Tolerance options, separated by commas", text), measure, save);
  dialogTitle(dialog, "Tolerance review", "Compare thresholds on the same readings before using a target tolerance in the workbench.");
  dialog.append(form, notice, output, picked);
  let report;

  function paint(data) {
    const cards = node("div", null, { class: "studio-stats" });
    cards.append(statistic("Median corrected ΔE", round(data.distribution.median, 3)),
      statistic("Largest corrected ΔE", round(data.distribution.longest, 3)),
      statistic("Historical readings", data.readings.length));
    const graphic = distanceGraphic(data.distribution, (bin, description) => {
      picked.replaceChildren(node("h3", "Corrected ΔE " + description),
        node("p", bin.ids.length ? bin.ids.join(", ") : "No sample in this range."));
    });
    output.replaceChildren(cards, node("h3", "Corrected ΔE distribution"), graphic, responseTable(data), details(data));
  }

  async function run() {
    const input = text.value.split(",").map(value => value.trim());
    if (input.some(value => value === "")) {
      status(notice, "Enter only numbers separated by commas.", true);
      return;
    }
    const thresholds = input.map(Number);
    if (thresholds.some(value => !Number.isFinite(value))) {
      status(notice, "Enter only numeric tolerances.", true);
      return;
    }
    measure.disabled = save.disabled = true;
    status(notice, "Evaluating a single target at each threshold…");
    try {
      report = await api("/api/sensitivity", { query, thresholds });
      if (!output.isConnected) return;
      picked.replaceChildren();
      paint(report);
      save.disabled = false;
      status(notice, "Read-only review across " + report.bins + " tolerances.");
    } catch (error) {
      output.replaceChildren();
      picked.replaceChildren();
      status(notice, error.message, true);
    } finally {
      measure.disabled = false;
    }
  }
  form.addEventListener("submit", event => { event.preventDefault(); run(); });
}
