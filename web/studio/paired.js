"use strict";

// Two-target compare, shared-tray preview and paired ticket handling.
// Kept separate from app.js so the single-target workflow is untouched.

const pairedForm = document.querySelector("#paired-form");
const pairedPlanForm = document.querySelector("#paired-plan-form");
const pairedIssueForm = document.querySelector("#paired-issue-form");

const pState = { evaluated: null, selected: null, exclusive: {}, preview: null };

function pEsc(value) {
  return String(value).replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}
const pNumber = value => Number(value).toFixed(2);
const pVector = vector => vector.map(pNumber).join(" / ");
const pSetting = entry => `A ${entry.step} · B ${entry.band} · ${entry.layer.replace(">", " → ")}`;

function pNotice(text, bad = false) {
  const notice = document.querySelector("#notice");
  notice.textContent = text;
  notice.classList.toggle("error", bad);
}

async function pApi(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}

async function pGet(path) {
  const response = await fetch(path);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}

function pTable(headings, rows, empty) {
  if (!rows.length) return `<p class="muted">${pEsc(empty)}</p>`;
  return `<table><thead><tr>${headings.map(name => `<th scope="col">${pEsc(name)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(row => `<tr>${row.map(cell => `<td>${cell}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

function pairedQuery() {
  const data = Object.fromEntries(new FormData(pairedForm));
  return {
    targets: [
      {
        target: [Number(data["p1-light"]), Number(data["p1-a"]), Number(data["p1-b"])],
        tolerance: Number(data["p1-tolerance"]), name: data["p1-name"],
      },
      {
        target: [Number(data["p2-light"]), Number(data["p2-a"]), Number(data["p2-b"])],
        tolerance: Number(data["p2-tolerance"]), name: data["p2-name"],
      },
    ],
    layer: data["paired-layer"],
    zone: data["paired-zone"],
  };
}

function membershipLabel(tile) {
  if (tile.membership === "shared") return "Checks both";
  if (tile.membership === "first") return pState.evaluated.query.targets[0].name + " only";
  if (tile.membership === "second") return pState.evaluated.query.targets[1].name + " only";
  return "Outside both";
}

function renderPairedEvidence() {
  const evaluated = pState.evaluated;
  if (!evaluated) {
    document.querySelector("#paired-evidence").replaceChildren();
    return;
  }
  const rows = evaluated.comparisons.map(tile => [
    pEsc(tile.id), pEsc(pSetting(tile)),
    tile.distance_first === null ? "—" : pNumber(tile.distance_first),
    tile.distance_second === null ? "—" : pNumber(tile.distance_second),
    pEsc(membershipLabel(tile)),
    pEsc(tile.controls.join(", ") || "Missing local reference"),
  ]);
  document.querySelector("#paired-evidence").innerHTML = pTable(
    ["Tile", "Setting", "ΔE target 1", "ΔE target 2", "Membership", "References"],
    rows, "No historical tiles match the selected layer and zone."
  );
}

function candidateCard(candidate, kind) {
  const span = candidate.start === candidate.end ? candidate.start : `${candidate.start}–${candidate.end}`;
  return `<button type="button" class="candidate paired-candidate" data-key="${pEsc(candidate.key)}"
    data-kind="${kind}" aria-pressed="false">
    <strong>Band ${candidate.band} · Step ${span}</strong>
    <span>${candidate.evidence.length} readings · best ΔE ${pNumber(candidate.best_distance)}</span>
  </button>`;
}

function renderPairedCandidates() {
  const evaluated = pState.evaluated;
  const host = document.querySelector("#paired-candidates");
  if (!evaluated) {
    host.replaceChildren();
    return;
  }
  const names = evaluated.query.targets.map(target => target.name);
  const shared = evaluated.shared_candidates.map(c => candidateCard(c, "shared")).join("");
  const first = evaluated.first_exclusive_candidates.map(c => candidateCard(c, "first")).join("");
  const second = evaluated.second_exclusive_candidates.map(c => candidateCard(c, "second")).join("");
  host.innerHTML = `
    <h4>Shared intervals — one tile checks both targets</h4>
    ${shared || '<p class="muted">No setting passes both tolerances.</p>'}
    <h4>${pEsc(names[0])} exclusive</h4>
    ${first || '<p class="muted">No exclusive setting for this target.</p>'}
    <h4>${pEsc(names[1])} exclusive</h4>
    ${second || '<p class="muted">No exclusive setting for this target.</p>'}`;
  const counts = evaluated.counts;
  document.querySelector("#paired-counts").textContent =
    `${counts.shared} shared · ${counts.first_only} ${names[0]} only · ` +
    `${counts.second_only} ${names[1]} only · ${counts.missing_reference} missing reference`;
}

function renderExclusiveChoices() {
  const evaluated = pState.evaluated;
  const host = document.querySelector("#paired-exclusive");
  if (!evaluated) {
    host.replaceChildren();
    return;
  }
  const options = (candidates, chosen) =>
    `<option value="">None — shared run only</option>` +
    candidates.map(c => `<option value="${pEsc(c.key)}" ${c.key === chosen ? "selected" : ""}>
      Band ${c.band} · Step ${c.start}${c.end === c.start ? "" : "–" + c.end}</option>`).join("");
  host.innerHTML = `
    <label>Extra tile for ${pEsc(evaluated.query.targets[0].name)}
      <select name="exclusive-first">${options(evaluated.first_exclusive_candidates, pState.exclusive.first || "")}</select></label>
    <label>Extra tile for ${pEsc(evaluated.query.targets[1].name)}
      <select name="exclusive-second">${options(evaluated.second_exclusive_candidates, pState.exclusive.second || "")}</select></label>`;
}

function pairedTray(entries) {
  const slots = window.__workbenchSlots || ["A1", "A2", "A3", "B1", "B2", "B3", "C1", "C2", "C3"];
  const bySlot = new Map(entries.map(entry => [entry.slot, entry]));
  const names = pState.evaluated.query.targets.map(target => target.name);
  return `<ol class="tray paired-tray" aria-label="Paired tray slots">${slots.map(slot => {
    const entry = bySlot.get(slot);
    if (!entry) return `<li class="empty" data-slot="${slot}"><strong>${slot}</strong>Empty</li>`;
    if (entry.kind === "control") {
      return `<li class="control" data-slot="${slot}"><strong>${slot}</strong>Reference</li>`;
    }
    const forTargets = entry.targets.map(index => names[index]).join(", ");
    return `<li class="tile ${pEsc(entry.membership)}" data-slot="${slot}">
      <strong>${slot}</strong>${pEsc(pSetting(entry))}
      <br><small>${pEsc(entry.membership === "shared" ? "Shared" : "Exclusive")} · ${pEsc(forTargets)}</small>
      <br><small>From ${pEsc(entry.source)}</small></li>`;
  }).join("")}</ol>`;
}

function clearPairedPreview() {
  pState.preview = null;
  document.querySelector("#paired-preview").replaceChildren();
  pairedIssueForm.hidden = true;
}

function resetPairedPlan() {
  pState.selected = null;
  pState.exclusive = {};
  clearPairedPreview();
  document.querySelector("#paired-selected").textContent = "Choose a shared interval to reserve a tray.";
  pairedPlanForm.querySelector("button").disabled = true;
  renderExclusiveChoices();
}

async function runPairedCompare() {
  resetPairedPlan();
  pState.evaluated = await pApi("/api/paired-compare", pairedQuery());
  renderPairedCandidates();
  renderExclusiveChoices();
  renderPairedEvidence();
}

document.querySelector("#paired-candidates").addEventListener("click", event => {
  const button = event.target.closest("button[data-key]");
  if (!button) return;
  if (button.dataset.kind !== "shared") {
    pNotice("Pick a shared interval to lead the tray; exclusive tiles are added from the selectors below.", true);
    return;
  }
  pState.selected = button.dataset.key;
  document.querySelectorAll(".paired-candidate").forEach(item =>
    item.setAttribute("aria-pressed", String(item === button)));
  document.querySelector("#paired-selected").textContent = `Shared interval ${pState.selected}`;
  pairedPlanForm.querySelector("button").disabled = false;
  clearPairedPreview();
});

pairedPlanForm.addEventListener("input", clearPairedPreview);

pairedForm.addEventListener("submit", event => {
  event.preventDefault();
  pNotice("");
  runPairedCompare().catch(error => pNotice(error.message, true));
});

pairedPlanForm.addEventListener("submit", async event => {
  event.preventDefault();
  if (!pState.selected) return;
  pNotice("");
  try {
    const form = Object.fromEntries(new FormData(pairedPlanForm));
    const request = {
      query: pairedQuery(),
      candidate: pState.selected,
      exclusive: {
        first: form["exclusive-first"] || undefined,
        second: form["exclusive-second"] || undefined,
      },
      budget: Number(form["paired-budget"]),
    };
    clearPairedPreview();
    const plan = await pApi("/api/paired-preview", request);
    pState.exclusive = plan.exclusive;
    pState.preview = plan;
    document.querySelector("#paired-preview").innerHTML = pairedTray(plan.entries);
    pairedIssueForm.hidden = false;
  } catch (error) {
    pNotice(error.message, true);
  }
});

pairedIssueForm.addEventListener("submit", async event => {
  event.preventDefault();
  if (!pState.preview) return;
  pNotice("");
  try {
    const code = new FormData(pairedIssueForm).get("code");
    const { query, candidate, exclusive, budget, fingerprint } = pState.preview;
    await pApi("/api/tickets", {
      mode: "paired", code, query, candidate, exclusive, budget, fingerprint,
    });
    clearPairedPreview();
    pairedIssueForm.reset();
    await loadPairedTickets(code);
    pNotice(`Two-target ticket ${code} issued.`);
    document.querySelector("#paired-tickets").scrollIntoView();
  } catch (error) {
    pNotice(error.message, true);
  }
});

function returnPairedForm(ticket) {
  const colors = ticket.entries.map(entry => {
    const inputs = ["L*", "a*", "b*"].map((name, i) =>
      `<label>${name}<input name="${entry.slot}-${i}" type="number" min="${i ? -150 : 0}"
      max="${i ? 150 : 100}" step="any" required></label>`).join("");
    return `<fieldset class="return-slot"><legend>${entry.slot} · ${entry.kind === "control" ? "Reference" : "Tile"}</legend>
      <div class="components">${inputs}</div></fieldset>`;
  }).join("");
  return `<form class="return-form" data-paired-ticket="${pEsc(ticket.code)}">
    <div class="fields">
      <label>Result batch code<input name="batch" required pattern="[a-z0-9][a-z0-9-]{0,31}"></label>
      <label>Batch label<input name="label" required maxlength="80"></label>
    </div>
    <div class="returns">${colors}</div>
    <button type="submit">Archive returned readings</button>
  </form>`;
}

async function loadPairedTickets(openCode) {
  const cards = await pGet("/api/paired-ticket-index");
  const host = document.querySelector("#paired-ticket-list");
  if (!cards.length) {
    host.innerHTML = '<p class="muted">No two-target tickets yet.</p>';
    return;
  }
  const briefs = await Promise.all(cards.map(card =>
    pGet(`/api/paired-tickets/${encodeURIComponent(card.code)}/brief`)));
  host.innerHTML = briefs.map(brief => {
    const ticket = brief.ticket;
    const names = ticket.query.targets.map(target => target.name);
    const slotLines = ticket.query.targets.map((target, index) =>
      `<li><strong>${pEsc(target.name)}</strong> · ΔE ≤ ${pNumber(target.tolerance)} — ` +
      `check slots ${pEsc(brief.target_slots[index].join(", ") || "—")}</li>`).join("");
    const prefix = `/exports/paired-tickets/${encodeURIComponent(ticket.code)}`;
    return `<details class="ticket" ${ticket.code === openCode ? "open" : ""}>
      <summary><strong>${pEsc(ticket.code)}</strong> · ${ticket.result_batch ?
        `Returned in ${pEsc(ticket.result_batch)}` : "Awaiting readings"}</summary>
      <p>Shared interval ${pEsc(ticket.candidate)} · ${ticket.entries.length} slots</p>
      <ul class="paired-slot-list">${slotLines}</ul>
      <p><a href="${prefix}.html" target="_blank" rel="noopener">Printable worksheet</a> ·
        <a href="${prefix}.csv" download>Download CSV</a></p>
      ${pairedTray(ticket.entries)}
      ${ticket.result_batch ? "" : returnPairedForm(ticket)}
    </details>`;
  }).join("");
}

document.querySelector("#paired-ticket-list").addEventListener("submit", event => {
  event.preventDefault();
  const form = event.target;
  if (!form.matches(".return-form")) return;
  pNotice("");
  (async () => {
    const code = form.dataset.pairedTicket;
    const brief = await pGet(`/api/paired-tickets/${encodeURIComponent(code)}/brief`);
    const data = Object.fromEntries(new FormData(form));
    const readings = Object.fromEntries(brief.ticket.entries.map(({ slot }) => [
      slot, [0, 1, 2].map(i => Number(data[`${slot}-${i}`]))
    ]));
    await pApi(`/api/tickets/${encodeURIComponent(code)}/results`, {
      batch: data.batch, label: data.label, readings,
    });
    await loadPairedTickets(code);
    pNotice(`${data.batch} archived against two-target ticket ${code}.`);
  })().catch(error => pNotice(error.message, true));
});

export async function initPaired(workbench) {
  // Reuse the layer/zone option lists and slot order known to the main workbench.
  const layerSelect = pairedForm.elements["paired-layer"];
  layerSelect.replaceChildren(...workbench.layers.map(layer => new Option(layer.replace(">", " → "), layer)));
  layerSelect.value = "veil>field";
  const zoneSelect = pairedForm.elements["paired-zone"];
  zoneSelect.replaceChildren(new Option("All zones", ""),
    ...workbench.zones.map(zone => new Option(zone, zone)));
  window.__workbenchSlots = workbench.slots;
  await Promise.all([runPairedCompare().catch(() => {}), loadPairedTickets().catch(() => {})]);
}
