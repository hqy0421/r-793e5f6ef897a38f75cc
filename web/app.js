"use strict";

import { initPaired } from "./studio/paired.js";

const get = selector => document.querySelector(selector);
const compareForm = get("#compare-form");
const planForm = get("#plan-form");
const issueForm = get("#issue-form");
const readingForm = get("#reading-form");
const state = { archive: null, evaluated: null, selected: null, preview: null, busy: false };

const esc = value => String(value).replace(/[&<>"']/g, char => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[char]);
const number = value => Number(value).toFixed(2);
const reading = vector => vector.map(number).join(" / ");
const setting = entry => `A ${entry.step} · B ${entry.band} · ${entry.layer.replace(">", " → ")}`;

function message(text, error = false) {
  const notice = get("#notice");
  notice.textContent = text;
  notice.classList.toggle("error", error);
}

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}

function setOptions(select, options, fallback) {
  const previous = select.value;
  select.replaceChildren(...options.map(([value, label]) => new Option(label, value)));
  select.value = options.some(([value]) => value === previous) ? previous : fallback;
}

function table(headings, rows, empty) {
  if (!rows.length) return `<p class="muted">${esc(empty)}</p>`;
  return `<table><thead><tr>${headings.map(name => `<th scope="col">${esc(name)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(row => `<tr>${row.map(cell => `<td>${esc(cell)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

function renderArchive() {
  const batch = get("#batch-filter").value;
  const history = state.archive.history.filter(item => !batch || item.batch === batch);
  get("#archive-count").textContent = `${state.archive.batches.length} batches · ${state.archive.history.length} readings`;
  get("#history").innerHTML = table(["Reading", "Zone", "Kind", "Setting", "Measured L* / a* / b*"],
    history.map(item => [
      item.id, item.zone, item.kind === "tile" ? "Tile" : "Reference",
      item.kind === "tile" ? setting(item) : "—", reading(item.color)
    ]), "No readings in this batch yet.");
}

function tray(entries) {
  const bySlot = new Map(entries.map(entry => [entry.slot, entry]));
  return `<ol class="tray" aria-label="Tray slots">${state.archive.slots.map(slot => {
    const entry = bySlot.get(slot);
    const description = entry?.kind === "tile" ? setting(entry) : entry ? "Reference" : "Empty";
    const source = entry?.source ? `<br><small>From ${esc(entry.source)}</small>` : "";
    return `<li class="${entry?.kind || ""}" data-slot="${slot}"><strong>${slot}</strong>${esc(description)}${source}</li>`;
  }).join("")}</ol>`;
}

function returnForm(ticket) {
  const colors = ticket.entries.map(entry => {
    const inputs = ["L*", "a*", "b*"].map((name, i) =>
      `<label>${name}<input name="${entry.slot}-${i}" type="number" min="${i ? -150 : 0}"
      max="${i ? 150 : 100}" step="any" required></label>`).join("");
    return `<fieldset class="return-slot"><legend>${entry.slot} · ${entry.kind === "control" ? "Reference" : "Tile"}</legend>
      <div class="components">${inputs}</div></fieldset>`;
  }).join("");
  return `<form class="return-form" data-ticket="${esc(ticket.code)}">
    <div class="fields">
      <label>Result batch code<input name="batch" required pattern="[a-z0-9][a-z0-9-]{0,31}"></label>
      <label>Batch label<input name="label" required maxlength="80"></label>
    </div>
    <div class="returns">${colors}</div>
    <button type="submit">Archive returned readings</button>
  </form>`;
}

function renderTickets(openCode) {
  get("#ticket-list").innerHTML = state.archive.tickets.map(ticket =>
    `<details class="ticket" ${ticket.code === openCode ? "open" : ""}>
      <summary><strong>${esc(ticket.code)}</strong> · ${ticket.result_batch ?
        `Returned in ${esc(ticket.result_batch)}` : "Awaiting readings"}</summary>
      <p>Candidate ${esc(ticket.candidate)} · ${ticket.entries.length} slots · ${ticket.evidence.length} historical readings</p>
      ${tray(ticket.entries)}${ticket.result_batch ? "" : returnForm(ticket)}
    </details>`).join("") || '<p class="muted">No issued tickets yet.</p>';
}

async function loadArchive(batchCode, ticketCode) {
  state.archive = await api("/api/workbench");
  const { layers, zones, batches, slots } = state.archive;
  const layerOptions = layers.map(layer => [layer, layer.replace(">", " → ")]);
  setOptions(compareForm.elements.layer, layerOptions, "veil>field");
  setOptions(readingForm.elements.layer, layerOptions, "veil>field");
  setOptions(compareForm.elements.zone, [["", "All zones"], ...zones.map(zone => [zone, zone])], "");
  setOptions(readingForm.elements.slot, slots.map(slot => [slot, slot]), slots[0]);
  const options = batches.map(item => [item.code, `${item.code} · ${item.label}`]);
  setOptions(readingForm.elements.batch, options, options[0]?.[0] || "");
  setOptions(get("#batch-filter"), [["", "All batches"], ...options], "");
  if (batchCode) {
    get("#batch-filter").value = batchCode;
    readingForm.elements.batch.value = batchCode;
  }
  readingForm.querySelector("button").disabled = !batches.length;
  renderArchive();
  renderTickets(ticketCode);
}

function clearPreview() {
  state.preview = null;
  get("#preview").replaceChildren();
  issueForm.hidden = true;
}

function renderComparison() {
  const { evaluated, selected } = state;
  const candidates = evaluated?.candidates || [];
  get("#counts").textContent = evaluated ? `${candidates.length} intervals` : "";
  get("#candidates").innerHTML = candidates.map(candidate => {
    const span = candidate.start === candidate.end ? candidate.start : `${candidate.start}–${candidate.end}`;
    return `<button type="button" class="candidate" data-key="${esc(candidate.key)}"
      aria-pressed="${candidate.key === selected}">
      <strong>Band ${candidate.band} · Step ${span}</strong>
      <span>${candidate.evidence.length} readings · best ΔE ${number(candidate.best_distance)}</span>
    </button>`;
  }).join("") || `<p class="muted">${evaluated ? "No matching interval for this target." : "Compare history to see supported settings."}</p>`;
  get("#selected").textContent = selected ? `Candidate ${selected}` : "Choose an interval to start.";
  planForm.querySelector("button").disabled = !selected;
  get("#comparisons").innerHTML = table(
    ["Tile", "Setting", "Measured", "Corrected", "ΔE raw → corrected", "References", "Evidence"],
    (evaluated?.comparisons || []).map(tile => [
      tile.id, setting(tile), reading(tile.color), tile.corrected ? reading(tile.corrected) : "—",
      `${number(tile.raw_distance)} → ${tile.distance === null ? "—" : number(tile.distance)}`,
      tile.controls.join(", ") || "—",
      tile.distance === null ? "Missing local reference" : tile.qualifies ? "Within tolerance" : "Outside tolerance"
    ]), evaluated ? "No historical tiles match the selected layer and zone." : "Run a comparison to inspect the readings.");
}

function clearComparison() {
  state.evaluated = null;
  state.selected = null;
  clearPreview();
  renderComparison();
}

function values(form) {
  return Object.fromEntries(new FormData(form));
}

function color(data) {
  return [Number(data.light), Number(data.a), Number(data.b)];
}

async function compare() {
  const data = values(compareForm);
  const query = { target: color(data), tolerance: Number(data.tolerance), zone: data.zone, layer: data.layer };
  clearComparison();
  const evaluated = await api("/api/compare", query);
  // Discard results if the target was edited while the request was in flight.
  if (JSON.stringify(values(compareForm)) !== JSON.stringify(data)) return;
  state.evaluated = evaluated;
  renderComparison();
}

async function action(operation) {
  if (state.busy) return;
  state.busy = true;
  message("");
  try {
    await operation();
  } catch (error) {
    message(error.message, true);
  } finally {
    state.busy = false;
  }
}

function submit(form, handler) {
  form.addEventListener("submit", event => {
    event.preventDefault();
    action(() => handler(form));
  });
}

submit(compareForm, compare);
compareForm.addEventListener("input", clearComparison);
planForm.addEventListener("input", clearPreview);
get("#candidates").addEventListener("click", event => {
  const button = event.target.closest("button[data-key]");
  if (!button || state.busy) return;
  state.selected = button.dataset.key;
  clearPreview();
  renderComparison();
  get("#candidates").querySelector('[aria-pressed="true"]').focus();
});
submit(planForm, async form => {
  if (!state.selected) return;
  const request = {
    query: state.evaluated.query,
    candidate: state.selected,
    budget: Number(values(form).budget)
  };
  clearPreview();
  const plan = await api("/api/preview", request);
  if (state.selected !== request.candidate || Number(values(form).budget) !== request.budget) return;
  state.preview = plan;
  get("#preview").innerHTML = tray(plan.entries);
  issueForm.hidden = false;
});
submit(issueForm, async form => {
  if (!state.preview) return;
  const code = values(form).code;
  const { query, candidate, budget, fingerprint } = state.preview;
  await api("/api/tickets", { code, query, candidate, budget, fingerprint });
  clearPreview();
  form.reset();
  await loadArchive(undefined, code);
  message(`Ticket ${code} issued.`);
  get("#tickets").scrollIntoView();
});
submit(get("#batch-form"), async form => {
  const data = values(form);
  await api("/api/batches", data);
  form.reset();
  await loadArchive(data.code);
  message(`Batch ${data.code} opened.`);
});
submit(readingForm, async form => {
  const data = values(form);
  const record = { slot: data.slot, kind: data.kind, color: color(data) };
  if (data.kind === "tile") {
    Object.assign(record, { step: Number(data.step), band: Number(data.band), layer: data.layer });
  }
  await api(`/api/batches/${encodeURIComponent(data.batch)}/readings`, record);
  await loadArchive(data.batch);
  if (state.evaluated) await compare();
  message(`Reading ${data.batch}:${data.slot} saved.`);
});
readingForm.elements.kind.addEventListener("change", () => {
  const reference = readingForm.elements.kind.value === "control";
  get("#settings").hidden = reference;
  get("#settings").disabled = reference;
});
get("#batch-filter").addEventListener("change", renderArchive);
document.addEventListener("graintrace:archive", event => action(async () => {
  await loadArchive(event.detail.batch);
  if (state.evaluated) await compare();
  message("Imported " + event.detail.batch + " into the archive.");
}));
get("#ticket-list").addEventListener("submit", event => {
  event.preventDefault();
  const form = event.target;
  if (!form.matches(".return-form")) return;
  action(async () => {
    const code = form.dataset.ticket;
    const data = values(form);
    const ticket = state.archive.tickets.find(candidate => candidate.code === code);
    const readings = Object.fromEntries(ticket.entries.map(({ slot }) => [
      slot, [0, 1, 2].map(i => Number(data[`${slot}-${i}`]))
    ]));
    await api(`/api/tickets/${encodeURIComponent(code)}/results`, { batch: data.batch, label: data.label, readings });
    await loadArchive(data.batch, code);
    if (state.evaluated) await compare();
    message(`${data.batch} archived against ticket ${code}.`);
  });
});

action(async () => {
  await loadArchive();
  await compare();
  const workbench = state.archive;
  await initPaired(workbench);
});
