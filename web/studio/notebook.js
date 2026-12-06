import { button, descriptor, dialogTitle, field, fill, label, node, select, status, table, values } from "./widgets.js";

export function notebookDialog(dialog, api, preferredBatch) {
  const note = node("p", null, { role: "status" });
  const form = node("form", null, { class: "studio-form" });
  const batch = select([]);
  const slot = select([]);
  const category = select([]);
  const author = field("text", "", { maxlength: 72, required: true });
  const body = field("text", "", { maxlength: 300, required: true });
  const submit = node("button", "Save observation note", { type: "submit" });
  const remove = button("Remove this note", clear);
  const filters = node("div", null, { class: "studio-form" });
  filters.append(label("Batch", batch), label("Reading", slot), button("Refresh notebook", load));
  const readingInfo = node("div");
  const list = node("div");
  form.append(label("Your name", author), label("Category", category), label("Observation", body), submit, remove);
  dialogTitle(dialog, "Archive notebook", "Record handling and appearance observations alongside the existing numerical measurements.");
  dialog.append(note, filters, readingInfo, form, list);
  form.hidden = true;
  let data;
  let active;
  let busy = false;
  let ticket = 0;

  function readingsForBatch() {
    return data.readings.filter(record => record.batch === batch.value);
  }

  function drawNotes() {
    const collection = data.notes.filter(entry => entry.batch === batch.value);
    list.replaceChildren();
    if (!collection.length) {
      list.append(node("p", "No saved notes in this batch."));
      return;
    }
    list.append(table(["Slot", "Category", "Note", "Author", "Saved"], collection.map(entry => [
      button(entry.slot, () => { slot.value = entry.slot; drawReading(); }), entry.category,
      entry.message, entry.author, entry.updated,
    ])));
  }

  function drawReading() {
    const found = readingsForBatch().find(row => row.slot === slot.value);
    if (!found) {
      form.hidden = true;
      readingInfo.replaceChildren(node("p", "No recorded slot in this batch."));
      return;
    }
    active = data.notes.find(entry => entry.batch === batch.value && entry.slot === slot.value);
    body.value = active?.message ?? "";
    if (active) author.value = active.author;
    fill(category, data.categories.map(id => [id, id]), active?.category ?? "appearance");
    remove.disabled = !active;
    form.hidden = false;
    readingInfo.replaceChildren(node("h3", found.id), node("p", descriptor(found) + " · " + values(found.color)));
  }

  function viewBatch(wantedSlot) {
    fill(slot, readingsForBatch().map(item => [item.slot, item.slot + " " + descriptor(item)]), wantedSlot);
    drawReading();
    drawNotes();
  }

  async function load(wantedSlot) {
    const order = ++ticket;
    const pickedBatch = batch.value || preferredBatch;
    status(note, "Reading archive notes…");
    try {
      const value = await api("/api/notebook");
      if (order !== ticket || !form.isConnected) return;
      data = value;
      fill(batch, data.batches.map(item => [item.code, item.label]), pickedBatch);
      viewBatch(wantedSlot);
      status(note, data.batches.length ? "" : "Save a batch reading first.");
    } catch (error) {
      status(note, error.message, true);
    }
  }

  async function change(operation) {
    if (busy) return;
    busy = true;
    submit.disabled = remove.disabled = true;
    const picked = slot.value;
    try {
      await api(operation, { batch: batch.value, slot: picked, author: author.value,
        category: category.value, message: body.value, revision: active?.revision ?? null });
      await load(picked);
      status(note, operation.endsWith("remove") ? "Removed the observation note." : "Recorded the observation note.");
    } catch (error) {
      status(note, error.message, true);
    } finally {
      busy = submit.disabled = false;
      remove.disabled = !active;
    }
  }

  function clear() {
    if (active && window.confirm("Remove the note for " + active.batch + ":" + active.slot + "?")) change("/api/notebook/remove");
  }
  form.addEventListener("submit", event => { event.preventDefault(); change("/api/notebook"); });
  batch.addEventListener("change", () => viewBatch());
  slot.addEventListener("change", drawReading);
  load();
}
