import { createOutbreakMap } from "./outbreak-map.mjs";
import { caseLinks, createLiveState, loadSnapshot, placeKey, receiveRecord, replayFrame, savedCaseSelection, wordDiff } from "./outbreak-model.mjs";

const $ = (id) => document.getElementById(id);
const map = createOutbreakMap(selectCase);
const base = (new URLSearchParams(location.search).get("server") || "").replace(/\/$/, "");
const selectionKey = `sentinel:live-case:${base}`;
const live = createLiveState();
const dateLabel = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const timeLabel = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" });
const fmt = (value, formatter = dateLabel) => value && Number.isFinite(Date.parse(value)) ? formatter.format(new Date(value)) : "Not recorded";
const pretty = (str) => String(str || "").replaceAll("_", " ");
const activeAlerts = (alert) => alert.clusters.filter((cluster) => cluster.level === "alert");
const gainedAlerts = (previous, next) => {
  const ids = new Set(activeAlerts(previous).map((c) => c.id));
  return activeAlerts(next).filter((c) => !ids.has(c.id));
};
const element = (name, value, className) => {
  const node = document.createElement(name);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
};

let frame, links = [], fixture, loading, mode = "live", day = 0, playing = 0, selected = null;
let followingArrivals = true, latestArrival = null;
let connected = false, feedStatus = "Connecting to live feed", manualMode = false, replayRequest = 0;

async function localJson(path) {
  const response = await fetch(new URL(path, import.meta.url));
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
}

function updateStatus() {
  $("connection-dot").classList.toggle("connected", mode === "live" && connected);
  $("connection").textContent = mode === "replay" ? "Offline-ready · Synthetic data" : feedStatus;
}

function liveFrame() {
  const records = [...live.records.values()];
  const date = records.reduce((last, record) => record.created_at > last ? record.created_at : last, "");
  return { records, nodes: [...live.nodes.values()], edges: [...live.edges.values()].flat(), alert: live.alert, date };
}

function render(arrivals = [], alerts = [], reset = false) {
  frame = mode === "replay" ? replayFrame(fixture, day) : liveFrame();
  const { records, alert } = frame;
  links = caseLinks(records, frame.nodes, frame.edges, alert);
  map.update({ records, links, clusters: alert.clusters }, { arrivals, alerts, reset });
  const top = alert.clusters[0], banner = $("alert");
  banner.dataset.level = alert.level;
  banner.setAttribute("aria-hidden", String(!top));
  const title = top ? alert.level === "alert" ? "Cluster alert" : "Watching linked cases" : "";
  const message = top?.summary || "";
  if ($("alert-title").textContent !== title) $("alert-title").textContent = title;
  if ($("alert-message").textContent !== message) $("alert-message").textContent = message;
  if (alerts.length) {
    for (const animation of banner.getAnimations()) animation.cancel();
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
      banner.animate([{ translate: "0 -12px", opacity: .45 }, { translate: "0 0", opacity: 1 }], { duration: 560, easing: "cubic-bezier(.22,1,.36,1)" });
    }
  }
  $("count").textContent = records.length;
  $("unusual-count").textContent = records.filter((r) => r.unusual).length;
  $("village-count").textContent = new Set(records.map((r) => placeKey(r.village)).filter(Boolean)).size;
  $("timeline-mode").textContent = mode === "live" ? "Live surveillance" : "Synthetic outbreak replay";
  $("timeline-date").textContent = frame.date ? fmt(frame.date) : "Waiting for the first report";
  $("timeline-empty").hidden = mode !== "live" || records.length > 0;
  $("scrubber").value = day;
  $("scrubber").setAttribute("aria-valuetext", frame.date ? fmt(frame.date) : "");
  $("previous").disabled = day === 0;
  $("next").disabled = !fixture || day >= fixture.days.length - 1;
  if (mode === "live" && followingArrivals && arrivals.length) selectCase(arrivals.at(-1), true, true);
  else if (selected && !records.some((r) => r.record_id === selected)) closeCase();
  else if (selected) renderCase();
}

function stop() {
  clearInterval(playing);
  playing = 0;
  $("play").textContent = "Play";
}

function setDay(value) {
  if (mode !== "replay") return;
  const nextDay = Math.max(0, Math.min(fixture.days.length - 1, value));
  if (nextDay === day) return;
  const previous = replayFrame(fixture, day);
  const next = replayFrame(fixture, nextDay);
  const forward = nextDay > day;
  day = nextDay;
  if (day === fixture.days.length - 1) stop();
  const dayStart = fixture.days[day - 1]?.count || 0;
  render(forward ? next.records.slice(dayStart).map((r) => r.record_id) : [], forward ? gainedAlerts(previous.alert, next.alert) : [], !forward);
}

async function setMode(next) {
  const request = ++replayRequest;
  if (next === "replay") {
    try {
      loading ||= localJson("fixtures/outbreak_replay.json");
      fixture = await loading;
    } catch (error) {
      loading = undefined;
      if (request === replayRequest) {
        $("connection").textContent = "Replay data could not be loaded";
        console.error(error);
      }
      return;
    }
    if (request !== replayRequest) return;
  }
  if (next !== mode) { closeCase(false); followingArrivals = true; }
  stop();
  mode = next;
  $("live").setAttribute("aria-pressed", String(mode === "live"));
  $("replay").setAttribute("aria-pressed", String(mode === "replay"));
  $("replay-controls").hidden = mode !== "replay";
  if (fixture) $("scrubber").max = fixture.days.length - 1;
  updateStatus();
  render([], [], true);
}

function caseList(body, title, values) {
  body.append(element("h3", title));
  if (!values.length) { body.append(element("p", "None recorded", "muted")); return; }
  const list = element("ul");
  for (const value of values) {
    const item = element("li", typeof value === "string" ? pretty(value) : null, typeof value === "string" ? "tag" : null);
    if (typeof value !== "string") item.append(value);
    list.append(item);
  }
  body.append(list);
}

function transcriptBlock(parent, title, parts, tag) {
  const block = element("p", null, "transcript");
  block.append(element("span", title, "transcript-label"));
  for (const part of parts) block.append(part.changed ? element(tag, part.text) : document.createTextNode(part.text));
  parent.append(block);
}

function renderCase() {
  const record = frame.records.find((r) => r.record_id === selected);
  if (!record) return;
  const name = record.village?.name || "Unknown village";
  $("case-title").textContent = name;
  const body = $("case-body");
  const focusedCaseLink = body.contains(document.activeElement) ? document.activeElement.dataset.linkId : null;
  const showMetadata = body.querySelector(".record-meta")?.open;
  body.replaceChildren();
  const cluster = frame.alert.clusters.find((c) => c.record_ids.includes(selected));
  const badge = element("p", cluster ? cluster.level === "alert" ? "Alert cluster" : "Watched cluster" : record.unusual ? "Unusual case" : "Routine case", "badge");
  badge.dataset.level = cluster?.level || "quiet";
  $("case-kind").textContent = record.record_id === latestArrival ? "New case report" : "Case record";
  body.append(badge);

  const detail = element("dl");
  const patient = record.patient || {};
  for (const [key, value] of Object.entries({
    Patient: [patient.ref, patient.age_years != null ? `${patient.age_years} yr` : null, patient.sex].filter(Boolean).join(" · "),
    Household: patient.household_ref, "Malaria RDT": pretty(record.rdt_malaria), Outcome: pretty(record.outcome),
  })) detail.append(element("dt", key), element("dd", value === 0 ? "0" : value || "Not recorded"));
  body.append(detail);
  caseList(body, "Symptoms", record.symptoms || []);
  caseList(body, "Danger signs", record.danger_signs || []);

  body.append(element("h3", "Transcript comparison"));
  const draft = [record.transcript_draft, record.whisper_transcript].find((value) => typeof value === "string" && value.trim());
  const corrected = typeof record.transcript === "string" ? record.transcript : "";
  const diff = draft && corrected ? wordDiff(draft, corrected) : null;
  transcriptBlock(body, "Whisper heard", diff?.draft ?? [{ text: draft || "No draft attached." }], "del");
  transcriptBlock(body, "Sentinel", diff?.corrected ?? [{ text: corrected || "No transcript attached." }], "mark");

  // Real held-out AfriSpeech clips (results/sentinel/transcripts): what stock Whisper misses with African accents.
  body.append(element("h3", "From African-accent test clips"));
  for (const [heard, fixed] of [
    ["proper NALO administration", "propranolol administration"],
    ["Captopreocon 6.25 mg", "Captopril 6.25 mg"],
    ["recent cardiac infection", "recent cardiac infarction"],
    ["beta-meta-son administered", "betamethasone administered"],
  ]) {
    const d = wordDiff(heard, fixed);
    transcriptBlock(body, "Whisper heard", d.draft, "del");
    transcriptBlock(body, "Sentinel", d.corrected, "mark");
  }

  caseList(body, "Reported events", (record.events || []).filter((event) => event && typeof event === "object").map((ev) => [pretty(ev.type), ev.village, ev.date].filter(Boolean).join(" · ")));
  caseList(body, "Signals", record.signals || []);

  const related = new Map();
  for (const link of links) {
    const id = link.a === selected ? link.b : link.b === selected ? link.a : null;
    if (!id) continue;
    if (!related.has(id)) related.set(id, new Set());
    related.get(id).add(link.kind === "event" ? "shared event" : link.kind);
  }
  const buttons = [...related].map(([id, kinds]) => {
    const label = frame.records.find((r) => r.record_id === id)?.village?.name || "Unknown village";
    const button = element("button", `${label} · ${[...kinds].join(", ")}`, "tag");
    button.type = "button";
    button.dataset.linkId = id;
    button.addEventListener("click", () => selectCase(id, true));
    return button;
  });
  caseList(body, "Linked cases", buttons);

  const metadata = element("details", null, "record-meta"), fields = element("dl");
  metadata.open = showMetadata ?? false;
  metadata.append(element("summary", "Record details"), fields);
  for (const [key, value] of Object.entries({
    "Record ID": record.record_id, Village: name, "Reported (UTC)": fmt(record.created_at, timeLabel),
    Reporter: record.reporter_id, Model: record.model_id,
  })) fields.append(element("dt", key), element("dd", value || "Not recorded"));
  body.append(metadata);
  if (focusedCaseLink) buttons.find((button) => button.dataset.linkId === focusedCaseLink)?.focus({ preventScroll: true });
}

function saveLiveSelection(id, automatic = false) {
  if (mode !== "live") return;
  try {
    if (id) sessionStorage.setItem(selectionKey, JSON.stringify({ id, automatic }));
    else sessionStorage.removeItem(selectionKey);
  } catch {}
}

function restoreLiveSelection() {
  let saved;
  try { saved = savedCaseSelection(live.records, sessionStorage.getItem(selectionKey)); } catch {}
  if (saved) selectCase(saved.id, true, saved.automatic, false);
  else saveLiveSelection(null);
}

function selectCase(id, jump = false, automatic = false, focus = !automatic) {
  const inspector = $("inspector");
  const wasOpen = inspector.classList.contains("open");
  if (automatic) latestArrival = id;
  else followingArrivals = false;
  selected = id;
  saveLiveSelection(id, automatic);
  inspector.inert = false;
  inspector.classList.add("open");
  inspector.scrollTop = 0;
  renderCase();
  map.select(id, jump || !wasOpen);
  if (focus) $("close-case").focus({ preventScroll: true });
  if (automatic && wasOpen && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const body = $("case-body");
    for (const animation of body.getAnimations()) animation.cancel();
    body.animate([{ translate: "12px 0", opacity: .36 }, { translate: "0 0", opacity: 1 }], { duration: 290, easing: "cubic-bezier(.16,1,.3,1)" });
  }
}

function closeCase(restoreFocus = true) {
  if (selected && restoreFocus) $("map").focus({ preventScroll: true });
  followingArrivals = true;
  latestArrival = null;
  selected = null;
  saveLiveSelection(null);
  map.select(null);
  $("inspector").inert = true;
  $("inspector").classList.remove("open");
}

$("live").addEventListener("click", () => { manualMode = true; setMode("live"); });
$("replay").addEventListener("click", () => { manualMode = true; setMode("replay"); });
$("previous").addEventListener("click", () => { stop(); setDay(day - 1); });
$("next").addEventListener("click", () => { stop(); setDay(day + 1); });
$("scrubber").addEventListener("input", (event) => { stop(); setDay(Number(event.target.value)); });
$("play").addEventListener("click", () => {
  if (playing) { stop(); return; }
  if (day === fixture.days.length - 1) setDay(0);
  $("play").textContent = "Pause";
  playing = setInterval(() => setDay(day + 1), 1150);
});
$("close-case").addEventListener("click", () => closeCase());
document.addEventListener("keydown", (event) => { if (event.key === "Escape" && selected) closeCase(); });

render();
localJson("geo/gueckedou.geojson").then(map.geography).catch((error) => console.error("Local geography could not be loaded", error));

// Backup for the live demo: posts the scripted phone report (with Whisper's draft and Sentinel's correction) to this
// server, seeding the four linked cases first if the map is empty. Works on a laptop server with Modal down.
$("backup-case").addEventListener("click", async () => {
  const post = (path, body) => fetch(base + path, { method: "POST", headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined });
  let records = await (await fetch(base + "/records")).json();
  if (records.length < 4) {
    await post("/demo/seed");
    records = await (await fetch(base + "/records")).json();
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
  const template = records.find((r) => /m.liandou/i.test(r.village?.name || "")) || records[0];
  if (!template) return;
  const { record_id, created_at, ...rest } = template;
  await post("/records", {
    ...rest,
    reporter_id: "chw-014",
    patient: { ...(rest.patient || {}), age_years: 4, sex: "M" },
    symptoms: ["convulsions", "bleeding gums", "blood in stool"],
    rdt_malaria: "negative",
    model_id: "medgemma-2-e4b-tuned",
    transcript_draft: "I'm at the health post in Dwekudu, near Miliandau. A four-year-old boy has convulsions, bleeding gums, and blood in his stool. Malaria rapid test negative. We gave artem otherlu mephentrine. His uncle died after a funeral in Kisadugu.",
    transcript: "I am at the health post in Gueckedou near Meliandou. A 4 year old boy has convulsions, bleeding gums and blood in his stool. Malaria rapid test negative. We gave artemether-lumefantrine. His uncle died after a funeral in Kissidougou.",
  });
});

const feed = new EventSource(base + "/feed");
let receivedSnapshot = false;
feed.addEventListener("open", () => {
  connected = true;
  feedStatus = "Live feed connected";
  updateStatus();
});
feed.addEventListener("error", () => {
  connected = false;
  feedStatus = "Live feed unavailable";
  updateStatus();
  if (!receivedSnapshot && !manualMode) setMode("replay");
});
feed.addEventListener("snapshot", (event) => {
  const first = !receivedSnapshot;
  receivedSnapshot = true;
  loadSnapshot(live, JSON.parse(event.data));
  if (mode === "live") render([], [], true);
  if (first && !manualMode) {
    setMode("live");
    restoreLiveSelection();
  }
});
feed.addEventListener("record", (event) => {
  const payload = JSON.parse(event.data), previous = live.alert;
  const arrived = receiveRecord(live, payload);
  if (mode === "live") render(arrived ? [payload.record.record_id] : [], gainedAlerts(previous, live.alert));
});
feed.addEventListener("alert", (event) => {
  const cluster = JSON.parse(event.data);
  if (activeAlerts(live.alert).some((c) => c.id === cluster.id)) return;
  live.alert = { ...live.alert, level: "alert", clusters: [cluster, ...live.alert.clusters.filter((c) => c.id !== cluster.id)] };
  if (mode === "live") render([], [cluster]);
});
