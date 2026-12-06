export function node(tag, text, attrs = {}) {
  const result = document.createElement(tag);
  if (text !== undefined && text !== null) result.textContent = text;
  for (const [key, value] of Object.entries(attrs)) result.setAttribute(key, value);
  return result;
}

export function field(type, value, details = {}) {
  const input = node("input", null, { type, ...details });
  input.value = value ?? "";
  return input;
}

export function label(title, control) {
  const text = node("label", title, { class: "studio-field" });
  text.append(control);
  return text;
}

export function button(text, handler, className = "") {
  const trigger = node("button", text, { type: "button", class: className });
  trigger.addEventListener("click", handler);
  return trigger;
}

export function link(text, href, download = false) {
  const result = node("a", text, { href, class: "studio-link", rel: "noopener" });
  if (download) result.download = "";
  else result.target = "_blank";
  return result;
}

export function fill(select, collection, value) {
  select.replaceChildren(...collection.map(([id, title]) => new Option(title, id, false, id === value)));
  select.disabled = !collection.length;
}

export function select(collection, value) {
  const result = node("select");
  fill(result, collection, value);
  return result;
}

export function table(columns, rows) {
  const body = node("div", null, { class: "studio-table" });
  const grid = node("table");
  body.append(grid);
  const main = grid.createTHead().insertRow();
  const values = grid.createTBody();
  for (const name of columns) main.append(node("th", name, { scope: "col" }));
  for (const row of rows) {
    const line = values.insertRow();
    for (const value of row) {
      const cell = line.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value ?? "—";
    }
  }
  return body;
}

export function dialogTitle(dialog, title, detail) {
  const top = node("header", null, { class: "studio-heading" });
  const text = node("div");
  text.append(node("h2", title), node("p", detail));
  top.append(text, button("Close", () => dialog.close()));
  dialog.setAttribute("aria-label", title);
  dialog.replaceChildren(top);
}

export function status(element, text, bad = false) {
  element.textContent = text;
  element.dataset.bad = String(bad);
}

export function statistic(name, value) {
  const tile = node("div", null, { class: "studio-stat" });
  tile.append(node("span", name), node("strong", value));
  return tile;
}

export function round(value, digits = 2) {
  return typeof value === "number" ? value.toFixed(digits) : "—";
}

export function values(parts) {
  return parts ? parts.map(entry => round(entry)).join(" / ") : "—";
}

export function colorCell(info, labelText) {
  if (!info) return node("span", "No swatch");
  const sample = node("span", null, { class: "studio-chip" });
  const region = node("i", null, { "aria-hidden": "true" });
  region.style.backgroundColor = info.hex;
  sample.append(region, node("span", labelText ?? info.hex + (info.clipped ? " · clipped" : "")));
  return sample;
}

export function descriptor(record) {
  if (!record) return "Empty";
  if (record.kind === "control") return "Reference";
  return "A " + record.step + " · B " + record.band + " · " + record.layer.replace(">", " → ");
}

export function exportFile(name, text, media) {
  const url = URL.createObjectURL(new Blob([text], { type: media }));
  const anchor = node("a", undefined, { download: name, href: url });
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
