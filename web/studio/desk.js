import { analysisDialog } from "./analysis.js";
import { coverageDialog } from "./coverage.js";
import { archiveAudit, importDialog } from "./archive.js";
import { studyDialog } from "./dossiers.js";
import { notebookDialog } from "./notebook.js";
import { sensitivityDialog } from "./sensitivity.js";
import { ticketDialog } from "./tickets.js";

const form = document.querySelector("#compare-form");
const workspace = document.querySelector("#studio-dialog");
const notices = document.querySelector("#notice");

function target() {
  const data = new FormData(form);
  if (!form.reportValidity()) throw new Error("Complete the target color and tolerance first.");
  return {
    target: ["light", "a", "b"].map(name => Number(data.get(name))),
    tolerance: Number(data.get("tolerance")),
    zone: data.get("zone"), layer: data.get("layer"),
  };
}

function apply(query) {
  const [light, a, b] = query.target;
  const settings = { light, a, b, tolerance: query.tolerance, zone: query.zone, layer: query.layer };
  for (const [name, value] of Object.entries(settings)) form.elements[name].value = value;
  form.elements.light.dispatchEvent(new Event("input", { bubbles: true }));
  form.requestSubmit();
  form.scrollIntoView({ block: "start" });
}

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error ?? "Could not reach the study archive.");
  return payload;
}

function archiveChanged(batch) {
  document.dispatchEvent(new CustomEvent("graintrace:archive", { detail: { batch } }));
}

const tools = {
  "#study-tools": () => studyDialog(workspace, api, target, apply),
  "#analysis-tools": () => analysisDialog(workspace, api, target()),
  "#coverage-tools": () => coverageDialog(workspace, api, target()),
  "#sensitivity-tools": () => sensitivityDialog(workspace, api, target()),
  "#audit-tools": () => archiveAudit(workspace, api, document.querySelector("#batch-filter").value),
  "#import-tools": () => importDialog(workspace, api, archiveChanged),
  "#ticket-tools": () => ticketDialog(workspace, api),
  "#notebook-tools": () => notebookDialog(workspace, api, document.querySelector("#batch-filter").value),
};

for (const [selector, open] of Object.entries(tools)) {
  document.querySelector(selector).addEventListener("click", () => {
    if (workspace.open) return;
    try {
      open();
      workspace.showModal();
    } catch (error) {
      notices.textContent = error.message;
      notices.classList.add("error");
    }
  });
}
