import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';


async function until(predicate, description) {
  for (let attempt = 0; attempt < 100; attempt++) {
    if (await predicate()) return;
    await delay(70);
  }
  throw new Error('Timed out: ' + description);
}

async function connect(child) {
  let info = '';
  let failure;
  child.stderr.on('data', chunk => { info += chunk; });
  child.once('error', error => { failure = error; });
  await until(() => {
    if (failure) throw failure;
    return info.includes('DevTools listening on ws://127.0.0.1:');
  }, 'local browser started');
  const port = /DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)/.exec(info)[1];
  const tabs = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json();
  const socket = new WebSocket(tabs.find(item => item.type === 'page').webSocketDebuggerUrl);
  await once(socket, 'open');
  let sequence = 0;
  const pending = new Map();
  socket.addEventListener('message', event => {
    const result = JSON.parse(event.data);
    if (pending.has(result.id)) pending.get(result.id)(result);
  });
  async function send(method, params = {}) {
    const id = ++sequence;
    let timer;
    const reply = await new Promise((resolve, reject) => {
      timer = setTimeout(() => reject(new Error('Browser request timed out: ' + method)), 8_000);
      pending.set(id, resolve);
      socket.send(JSON.stringify({ id, method, params }));
    }).finally(() => {
      clearTimeout(timer);
      pending.delete(id);
    });
    if (reply.error) throw new Error(reply.error.message);
    return reply.result;
  }
  return {
    close: () => socket.close(), send,
    async evaluate(action) {
      const outcome = await send('Runtime.evaluate', {
        expression: '(' + action.toString() + ')()', returnByValue: true, awaitPromise: true,
      });
      if (outcome.exceptionDetails) throw new Error(outcome.exceptionDetails.exception?.description ?? outcome.exceptionDetails.text);
      return outcome.result.value;
    },
  };
}

const directory = await mkdtemp(join(tmpdir(), "graintrace-browser-"));
const app = spawn(process.env.GRAINTRACE_PYTHON ?? "python3",
  ["-B", "-m", "graintrace", "--db", join(directory, "archive.sqlite3"), "--demo", "--port", "0"],
  { stdio: ["ignore", "pipe", "ignore"] });
let listening = "";
app.stdout.on("data", data => { listening += data; });
const stoppedApp = new Promise(resolve => app.once("close", resolve));
const browser = spawn(process.env.CHROMIUM_BIN ?? "chromium", [
  "--headless", "--disable-gpu", "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
  "--user-data-dir=" + join(directory, "profile"), "about:blank",
], { stdio: ["ignore", "ignore", "pipe"] });
const stoppedBrowser = new Promise(resolve => browser.once("close", resolve));
let page;
try {
  await until(() => listening.includes("127.0.0.1:"), "Python server ready");
  const origin = "http://" + /127\.0\.0\.1:\d+/.exec(listening)[0];
  page = await connect(browser);
  const evaluate = page.evaluate;
  await page.send("Emulation.setDeviceMetricsOverride", { width: 1240, height: 940, deviceScaleFactor: 1, mobile: false });
  await page.send("Page.navigate", { url: origin });
  await until(() => evaluate(() => document.querySelector("#candidates button[data-key]")), "loaded candidate comparison");
  await evaluate(() => document.querySelector("#coverage-tools").click());
  await until(() => evaluate(() => document.querySelectorAll(".coverage-cell").length === 91), "real setting grid");
  await evaluate(() => document.querySelector(".coverage-cell[data-state=within]").click());
  assert.match(await evaluate(() => document.querySelector("dialog .studio-note").textContent), /Corrected ΔE/);
  await evaluate(() => {
    document.querySelector("dialog").close();
    document.querySelector("#sensitivity-tools").click();
    document.querySelector("dialog form").requestSubmit();
  });
  await until(() => evaluate(() => document.querySelectorAll(".studio-histogram meter").length === 8), "corrected distance distribution");
  await evaluate(() => {
    document.querySelector("dialog").close();
    document.querySelector("#study-tools").click();
    const form = document.querySelector("dialog form");
    const [code, title, author] = form.querySelectorAll("input");
    code.value = "browser-study";
    title.value = "Desk proof";
    author.value = "Studio reviewer";
    form.requestSubmit();
  });
  await until(() => evaluate(() => document.querySelector("dialog a[href$='browser-study.html']")), "saved study and printable summary");
  await evaluate(() => {
    document.querySelector("dialog").close();
    document.querySelector("#import-tools").click();
    const buttons = [...document.querySelectorAll("dialog button")];
    buttons.find(button => button.textContent === "Insert sample rows").click();
    buttons.find(button => button.textContent === "Check the CSV").click();
  });
  await until(() => evaluate(() => !document.querySelector("dialog button[type=submit]").disabled), "CSV rows accepted");
  await evaluate(() => {
    const form = document.querySelector("dialog form");
    const [code, name] = form.querySelectorAll("input");
    code.value = "new-browser-tray";
    name.value = "Imported synthetic tray";
    form.requestSubmit();
  });
  await until(() => evaluate(() => document.querySelector("#batch-filter").value === "new-browser-tray"), "archive and comparison reload");
  await evaluate(() => document.querySelector("#audit-tools").click());
  await until(() => evaluate(() => document.querySelector("dialog").textContent.includes("Imported synthetic tray")), "reference audit");
  await evaluate(() => {
    document.querySelector("dialog").close();
    document.querySelector('#candidates [data-key="b2-3-5"]').click();
    document.querySelector("#plan-form").requestSubmit();
  });
  await until(() => evaluate(() => !document.querySelector("#issue-form").hidden), "next tray preview");
  await evaluate(() => {
    const form = document.querySelector("#issue-form");
    form.elements.code.value = "trial-from-browser";
    form.requestSubmit();
  });
  await until(() => evaluate(() => document.querySelector("#ticket-list").textContent.includes("trial-from-browser")), "issued tray persisted");
  await evaluate(() => document.querySelector("#ticket-tools").click());
  await until(() => evaluate(() => document.querySelector("dialog").textContent.includes("trial-from-browser")), "ticket desk reads real issue");
  await evaluate(() => [...document.querySelectorAll("dialog button")].find(button => button.textContent === "trial-from-browser").click());
  await until(() => evaluate(() => document.querySelector("dialog a[href$='trial-from-browser.html']")), "ticket worksheet available");
  const worksheet = await (await fetch(origin + "/exports/tickets/trial-from-browser.html")).text();
  assert.match(worksheet, /Issued tray by physical slot/);
  assert.match(worksheet, /Bench measurements/);
  console.log("GrainTrace · coverage, tolerance, saved study, CSV import, reference audit, issue and worksheet passed.");
} finally {
  page?.close();
  browser.kill();
  app.kill();
  await Promise.all([stoppedApp, stoppedBrowser]);
  await rm(directory, { recursive: true, force: true, maxRetries: 8 });
}

