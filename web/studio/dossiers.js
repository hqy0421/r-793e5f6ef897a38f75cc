import { button, dialogTitle, field, label, link, node, round, select, status, table, values } from "./widgets.js";

function summary(query) {
  return "L* / a* / b* " + values(query.target) + " · ΔE ≤ " + round(query.tolerance) +
    " · " + query.layer.replace(">", " → ") + " · " + (query.zone || "all zones");
}

export function studyDialog(dialog, api, target, apply) {
  const note = node("p", null, { role: "status" });
  const list = node("div");
  const search = field("search", "", { maxlength: 100, placeholder: "Find by code, title or researcher" });
  const layer = select([
    ["", "All layer orders"], ["veil", "Veil"], ["field", "Field"],
    ["veil>field", "Veil → field"], ["field>veil", "Field → veil"],
  ]);
  const count = node("p", null, { class: "muted", "aria-live": "polite" });
  const filters = node("div", null, { class: "studio-form" });
  filters.append(label("Find saved studies", search), label("Layer order", layer),
    button("Clear search", () => {
      search.value = "";
      layer.value = "";
      renderList();
      search.focus();
    }));
  const revisionList = node("div");
  const queryView = node("p", null, { class: "muted" });
  const form = node("form", null, { class: "studio-form" });
  const code = field("text", "", { required: true, maxlength: 32, pattern: "[a-z0-9][a-z0-9-]{0,31}" });
  const title = field("text", "", { required: true, maxlength: 80 });
  const author = field("text", "", { required: true, maxlength: 80 });
  const purpose = field("text", "", { maxlength: 320 });
  const submit = node("button", "Save study", { type: "submit" });
  const open = button("Use this target", () => {
    if (!targetQuery) return;
    dialog.close();
    apply(targetQuery);
  });
  const replace = button("Use current comparison target", () => {
    try {
      targetQuery = target();
      drawQuery();
    } catch (error) {
      status(note, error.message, true);
    }
  });
  const reset = button("Start another study", () => newStudy());
  const command = node("div", null, { class: "studio-buttons" });
  command.append(submit, open, replace, reset);
  form.append(label("Code", code), label("Title", title), label("Researcher", author), label("Purpose", purpose), command);
  dialogTitle(dialog, "Saved color studies", "Keep the target and search settings to revisit a color question as the archive grows.");
  dialog.append(note, filters, count, list, form, queryView, revisionList);
  let active = null;
  let targetQuery = null;
  let busy = false;
  let reading = 0;
  let library = [];

  function drawQuery() {
    queryView.textContent = targetQuery ? summary(targetQuery) : "Set a comparison target first.";
    open.disabled = !targetQuery;
  }

  function newStudy() {
    active = null;
    code.readOnly = false;
    code.value = title.value = purpose.value = "";
    revisionList.replaceChildren();
    try {
      targetQuery = target();
      status(note, "Ready to save the current target.");
    } catch (error) {
      targetQuery = null;
      status(note, error.message, true);
    }
    drawQuery();
  }

  function fill(record) {
    active = record;
    code.value = record.code;
    code.readOnly = true;
    title.value = record.title;
    author.value = record.editor;
    purpose.value = record.purpose;
    targetQuery = record.query;
    drawQuery();
  }

  async function load() {
    library = await api("/api/studies");
    if (!list.isConnected) return;
    renderList();
  }

  function renderList() {
    const phrase = search.value.trim().normalize("NFKC").toLocaleLowerCase();
    const studies = library.filter(item => (!layer.value || item.query.layer === layer.value) && (!phrase ||
      [item.code, item.title, item.editor, item.purpose].some(text => text.normalize("NFKC").toLocaleLowerCase().includes(phrase))));
    count.textContent = studies.length + " of " + library.length + " saved studies";
    if (!studies.length) {
      list.replaceChildren(node("p", library.length ? "No saved studies match." : "No saved studies."));
      return;
    }
    list.replaceChildren(table(["Study", "Researcher", "Version", "Target", "Reading export", "Study sheet"], studies.map(item => [
      button(item.title, () => view(item)), item.editor, item.revision, summary(item.query),
      link("CSV", "/exports/studies/" + encodeURIComponent(item.code) + ".csv", true),
      link("Print view", "/exports/studies/" + encodeURIComponent(item.code) + ".html"),
    ])));
  }
  for (const filter of [search, layer]) filter.addEventListener("input", renderList);

  async function view(record) {
    if (busy) return;
    const ticket = ++reading;
    fill(record);
    revisionList.replaceChildren();
    status(note, "Reading earlier versions of " + record.title + "…");
    try {
      const versions = await api("/api/studies/" + encodeURIComponent(record.code) + "/history");
      if (ticket !== reading || !list.isConnected || active?.code !== record.code) return;
      const records = versions.map(version => [
        version.revision, version.editor, version.title, version.purpose, summary(version.query),
        button("Apply version " + version.revision, () => {
          dialog.close();
          apply(version.query);
        }),
      ]);
      revisionList.replaceChildren(node("h3", "Saved versions"), table(["Version", "By", "Title", "Note", "Target", ""], records),
        button("Remove this study", remove));
      status(note, "Opened " + record.title + ".");
    } catch (error) {
      if (ticket === reading) status(note, error.message, true);
    }
  }

  async function remove() {
    if (busy || !active || !window.confirm("Remove “" + active.title + "” and its saved versions?")) return;
    busy = submit.disabled = true;
    try {
      await api("/api/studies/" + encodeURIComponent(active.code) + "/remove", { revision: active.revision });
      newStudy();
      await load();
      status(note, "Removed the study.");
    } catch (error) {
      status(note, error.message, true);
    } finally {
      busy = submit.disabled = false;
    }
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (busy) return;
    if (!targetQuery) {
      status(note, "Enter a comparison target before saving.", true);
      return;
    }
    busy = submit.disabled = true;
    try {
      const record = await api("/api/studies", { code: code.value, title: title.value, editor: author.value,
        purpose: purpose.value, query: targetQuery, revision: active?.revision ?? null });
      fill(record);
      await load();
      busy = false;
      await view(record);
      status(note, "Saved " + record.title + " · version " + record.revision + ".");
    } catch (error) {
      status(note, error.message, true);
    } finally {
      busy = submit.disabled = false;
    }
  });
  newStudy();
  load().catch(error => status(note, error.message, true));
}
