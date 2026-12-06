import { button, colorCell, descriptor, dialogTitle, field, label, link, node, round, select, statistic, status, table, values } from "./widgets.js";

function worksheet(report) {
  const ticket = report.ticket;
  const section = node("section", null, { class: "studio-note" });
  const title = node("div", null, { class: "studio-heading" });
  const actions = node("div", null, { class: "studio-buttons" });
  const target = node("p");
  target.append(colorCell(report.color), node("span", " " + values(ticket.query.target)));
  const prefix = "/exports/tickets/" + encodeURIComponent(ticket.code);
  actions.append(link("Open printable worksheet", prefix + ".html"), link("Download CSV", prefix + ".csv", true));
  title.append(node("h3", "Tray ticket " + ticket.code), actions);
  const counts = node("div", null, { class: "studio-stats" });
  counts.append(statistic("Issued slots", report.issued), statistic("Returned readings", report.returned),
    statistic("Physical zones", report.regions.join(", ")));
  const tray = node("div", null, { class: "studio-board" });
  for (const zone of ["A", "B", "C"]) {
    const row = node("div");
    row.append(node("h4", "Zone " + zone));
    for (const item of report.slots.filter(cell => cell.slot[0] === zone)) {
      const reading = node("article", null, { class: "studio-cell" });
      reading.dataset.kind = item.issued?.kind ?? "empty";
      reading.append(node("strong", item.slot), node("p", descriptor(item.issued)));
      if (item.issued?.source) reading.append(node("small", item.issued.source));
      if (item.returned) reading.append(node("p", values(item.returned.color)));
      row.append(reading);
    }
    tray.append(row);
  }
  const readings = report.slots.filter(cell => cell.returned);
  section.append(title, target, counts, tray);
  if (readings.length) {
    section.append(node("h4", "Returned in " + ticket.result_batch),
      table(["Slot", "Reading", "Measured", "Corrected", "Corrected ΔE", "Reference IDs"], readings.map(cell => [
        cell.slot, cell.returned.id, values(cell.returned.color), values(cell.comparison?.corrected),
        round(cell.comparison?.distance), cell.comparison?.controls.join(", "),
      ])));
  }
  return section;
}

function summaryPanels(report, selectTicket) {
  const overview = node("section", null, { class: "studio-note" });
  const overviewTitle = node("h3", "All issued tray workloads");
  const counters = node("div", null, { class: "studio-stats" });
  counters.append(statistic("Issued", report.total), statistic("Awaiting readings", report.in_progress),
    statistic("Returned", report.returned), statistic("Slots issued", report.total_slots));
  overview.append(overviewTitle, counters);
  if (report.tickets.length) {
    const format = zone => zone.reference + " refs · " + zone.tiles + " tiles";
    const rows = report.tickets.map(card => [
      button(card.ticket, () => selectTicket({ code: card.ticket })),
      format(card.zones.A), format(card.zones.B), format(card.zones.C), values(card.target),
      card.label ? card.batch + " · " + card.label : "Awaiting readings",
    ]);
    overview.append(table(["Ticket", "Zone A", "Zone B", "Zone C", "Target", "Return batch"], rows));
  } else {
    overview.append(node("p", "Issue a tray to see its zone workload here."));
  }
  return overview;
}

export function ticketDialog(dialog, api) {
  const notice = node("p", null, { role: "status" });
  const list = node("div");
  const display = node("div");
  const workload = node("div");
  const filters = node("div", null, { class: "studio-form" });
  const ticketState = select([["", "All tickets"], ["open", "Awaiting readings"], ["returned", "Returned"]]);
  const search = field("search", "", { maxlength: 64, placeholder: "Ticket or result batch" });
  let rows = [];
  let generation = 0;
  const refresh = button("Refresh tickets", load);
  const summary = button("Show all zone workloads", async () => {
    summary.disabled = true;
    try {
      const report = await api("/api/ticket-overview");
      if (workload.isConnected) {
        workload.replaceChildren(summaryPanels(report, item => {
          workload.replaceChildren();
          choose(item);
        }));
      }
    } catch (error) {
      status(notice, error.message, true);
    } finally {
      summary.disabled = false;
    }
  });
  filters.append(label("Ticket state", ticketState), label("Find tickets", search), refresh, summary);
  dialogTitle(dialog, "Ticket desk", "Open the exact tray sent to the workshop, inspect returns, or print a bench worksheet.");
  dialog.append(notice, filters, list, workload, display);

  async function choose(item) {
    const ticket = ++generation;
    status(notice, "Opening " + item.code + "…");
    try {
      const data = await api("/api/tickets/" + encodeURIComponent(item.code) + "/brief");
      if (ticket !== generation || !display.isConnected) return;
      display.replaceChildren(worksheet(data));
      status(notice, data.closed ? "Showing the issued tray and its archived readings." : "Showing the issued tray.");
    } catch (error) {
      if (ticket === generation) status(notice, error.message, true);
    }
  }

  function draw() {
    const needle = search.value.trim().toLocaleLowerCase();
    const matching = rows.filter(row => (!ticketState.value || row.mode === ticketState.value) &&
      (!needle || row.code.includes(needle) || row.result_batch?.includes(needle)));
    if (!matching.length) {
      list.replaceChildren(node("p", "No tickets match this view."));
      return;
    }
    list.replaceChildren(table(["Ticket", "Setting interval", "Tiles", "Reference slots", "Layer", "Result batch"], matching.map(item =>
      [button(item.code, () => choose(item)), item.candidate, item.tiles, item.controls.join(", "), item.layer, item.result_batch])));
  }

  async function load() {
    refresh.disabled = true;
    try {
      rows = await api("/api/ticket-index");
      if (list.isConnected) draw();
    } catch (error) {
      if (list.isConnected) status(notice, error.message, true);
    } finally {
      refresh.disabled = false;
    }
  }
  ticketState.addEventListener("change", draw);
  search.addEventListener("input", draw);
  load();
}
