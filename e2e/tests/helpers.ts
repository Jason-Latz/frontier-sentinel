import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
export const E2E_DIR = join(__dirname, "..");

export const METRICS = process.env.E2E_METRICS || join(E2E_DIR, "results", "metrics.json");
export const SHOTS = process.env.E2E_SHOTS || join(E2E_DIR, "screenshots");
export const REPORTER = "e2e-test";
const API_KEY = process.env.SENTINEL_API_KEY;
export const writeHeaders = { "content-type": "application/json", ...(API_KEY ? { "X-API-Key": API_KEY } : {}) };

export function saveMetric(key, value) {
  mkdirSync(dirname(METRICS), { recursive: true });
  let data = {};
  try { data = JSON.parse(readFileSync(METRICS, "utf8")); } catch {}
  data.measured_at = new Date().toISOString();
  data.base_url = (process.env.E2E_BASE_URL || "https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run").replace(/\/$/, "");
  data.browser = "chromium headless shell (Playwright 1.49.1), software rendering, no GPU";
  data.metrics = { ...(data.metrics || {}), [key]: value };
  writeFileSync(METRICS, JSON.stringify(data, null, 1) + "\n");
}

export const stats = (xs) => {
  const s = [...xs].sort((a, b) => a - b);
  const q = (p) => s[Math.min(s.length - 1, Math.floor(p * s.length))];
  const r = (v) => Math.round(v * 10) / 10;
  return { n: s.length, min: r(s[0]), median: r(q(0.5)), p95: r(q(0.95)), max: r(s[s.length - 1]) };
};

let seq = 0;
export function syntheticRecord(extra = {}) {
  seq += 1;
  const id = `e2e-${Date.now().toString(36)}-${seq}`;
  return {
    record_id: id,
    created_at: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
    reporter_id: REPORTER,
    village: { name: "Meliandou" },
    patient: { ref: `e2e-synthetic-${seq}`, age_years: 4, sex: "F", household_ref: `e2e-hh-${seq}` },
    symptoms: ["fever", "cough"],
    onset_days_ago: 2,
    danger_signs: [],
    rdt_malaria: "positive",
    events: [],
    animal_deaths_nearby: false,
    outcome: "treated",
    signals: [],
    transcript: "Synthetic e2e test case, fever and cough for two days, malaria test positive.",
    model_id: "e2e-synthetic",
    ...extra,
  };
}

// Runs before any page script: captures the Leaflet map instance and timestamps SSE "record" events.
export function instrument() {
  window.__e2e = { records: [], map: null };
  let leaflet;
  Object.defineProperty(window, "L", {
    configurable: true,
    get: () => leaflet,
    set(value) {
      leaflet = value;
      try { value.Map.addInitHook(function () { window.__e2e.map = this; }); } catch {}
    },
  });
  const add = EventSource.prototype.addEventListener;
  EventSource.prototype.addEventListener = function (type, fn, opts) {
    if (type === "record") {
      const wrapped = function (event) {
        let id = null;
        try { id = JSON.parse(event.data).record.record_id; } catch {}
        window.__e2e.records.push({ id, t: performance.now() });
        return fn.call(this, event);
      };
      return add.call(this, type, wrapped, opts);
    }
    return add.call(this, type, fn, opts);
  };
}

export async function openDashboard(page) {
  await page.addInitScript(instrument);
  await page.goto("/", { waitUntil: "load" });
  await page.getByText("Live feed connected").waitFor({ timeout: 20_000 });
}

export async function postRecord(request, record) {
  const res = await request.post("/records", { data: record, headers: writeHeaders });
  if (!res.ok()) throw new Error(`POST /records ${res.status()}: ${await res.text()}`);
  return res.json();
}

// POSTs from inside the page so every timestamp shares one clock (performance.now()).
export async function timedPost(page, record, headers) {
  return page.evaluate(async ({ record, headers }) => {
    const countEl = document.getElementById("count");
    const before = Number(countEl.textContent);
    const t0 = performance.now();
    const res = await fetch("/records", { method: "POST", headers, body: JSON.stringify(record) });
    const tResp = performance.now();
    if (!res.ok) return { error: `${res.status} ${await res.text()}` };
    const body = await res.json();
    const deadline = t0 + 5000;
    let tDom = null;
    while (performance.now() < deadline) {
      if (Number(countEl.textContent) > before) { tDom = performance.now(); break; }
      await new Promise((r) => requestAnimationFrame(r));
    }
    // One more frame so the canvas draw for this record has been committed.
    const tPaint = tDom == null ? null : await new Promise((r) => requestAnimationFrame(() => r(performance.now())));
    const sse = window.__e2e.records.find((e) => e.id === record.record_id);
    return {
      body,
      response_ms: tResp - t0,
      sse_ms: sse ? sse.t - t0 : null,
      dom_ms: tDom == null ? null : tDom - t0,
      paint_ms: tPaint == null ? null : tPaint - t0,
    };
  }, { record, headers });
}

export async function measureFps(page, ms) {
  return page.evaluate((ms) => new Promise((resolve) => {
    const deltas = [];
    let last = performance.now();
    const start = last;
    const tick = (t) => {
      deltas.push(t - last);
      last = t;
      if (t - start < ms) requestAnimationFrame(tick);
      else {
        const sorted = [...deltas].sort((a, b) => a - b);
        const avg = deltas.reduce((a, b) => a + b, 0) / deltas.length;
        resolve({
          frames: deltas.length,
          duration_ms: Math.round(t - start),
          fps_mean: Math.round((1000 / avg) * 10) / 10,
          frame_ms_p95: Math.round(sorted[Math.floor(sorted.length * 0.95)] * 10) / 10,
          frame_ms_max: Math.round(sorted[sorted.length - 1] * 10) / 10,
          long_frames_over_50ms: deltas.filter((d) => d > 50).length,
        });
      }
    };
    requestAnimationFrame(tick);
  }), ms);
}

export function watchConsole(page) {
  const errors = [];
  page.on("console", (msg) => { if (msg.type() === "error") errors.push(`console: ${msg.text()} @ ${msg.location().url}`); });
  page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
  page.on("requestfailed", (req) => {
    const failure = req.failure()?.errorText || "";
    // EventSource teardown on navigation reports ERR_ABORTED; that is not an app error.
    if (!(req.url().endsWith("/feed") && failure.includes("ERR_ABORTED"))) errors.push(`requestfailed: ${req.url()} ${failure}`);
  });
  page.on("response", (res) => { if (res.status() >= 400) errors.push(`http ${res.status()}: ${res.url()}`); });
  return errors;
}
