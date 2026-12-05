import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { traceLink } from "./outbreak-map.mjs";
import { caseLinks, createLiveState, loadSnapshot, placeKey, QUIET, receiveRecord, replayFrame, savedCaseSelection, spiralOffset, wordDiff } from "./outbreak-model.mjs";

const replay = JSON.parse(readFileSync(new URL("./fixtures/outbreak_replay.json", import.meta.url), "utf8"));

test("replay exposes the engine's alert only on the day it first fires", () => {
  const frames = replay.days.map((_, index) => replayFrame(replay, index));
  assert.equal(frames[0].alert.level, "quiet");
  const climax = frames.findIndex((frame) => frame.alert.level === "alert");
  assert.ok(climax > 0);
  assert.equal(frames[climax - 1].alert.level, "watch");
  assert.equal(frames[climax].alert.clusters[0].fired.fired_at.slice(0, 10), frames[climax].date);
  for (const { date, records, alert } of frames) {
    assert.ok(records.every((record) => record.created_at.slice(0, 10) <= date));
    assert.ok(alert.clusters.every((cluster) => cluster.record_ids.every((id) => records.some((r) => r.record_id === id))));
  }
  assert.equal(frames.at(-1).records.length, replay.records.length);
  assert.ok(replay.records.length > 300);
});

test("replay links cover shared events, household, travel and nearby without future cases", () => {
  const index = replay.days.findIndex(({ alert }) => alert.level === "alert");
  const { records, nodes, edges, alert } = replayFrame(replay, index);
  const links = caseLinks(records, nodes, edges, alert);
  const ids = new Set(records.map((r) => r.record_id));
  assert.ok(links.every(({ a, b }) => ids.has(a) && ids.has(b)));
  assert.deepEqual(new Set(links.map(({ kind }) => kind)), new Set(["event", "household", "travel", "nearby"]));
  const travelNodeIds = new Set(nodes.filter((n) => n.type === "travel").map((n) => n.id));
  for (const { a, b } of links.filter((link) => link.kind === "travel")) {
    const travelA = edges.filter((e) => e.source === a && travelNodeIds.has(e.target)).map((e) => e.target);
    assert.ok(edges.some((edge) => edge.source === b && travelA.includes(edge.target)));
  }
});

test("SSE updates replace a record and its links; a snapshot clears stale state", () => {
  const live = createLiveState();
  const base = { record_id: "a", transcript: "First report" };
  const edge = { source: "a", target: "old-event", kind: "event" };
  loadSnapshot(live, { records: [base], nodes: [{ id: edge.target }], edges: [edge], alert: QUIET });
  const record = { ...base, transcript_draft: "my area", transcript: "malaria" };
  receiveRecord(live, { record, nodes: [], edges: [], alert: QUIET, updated: true });
  assert.deepEqual([...live.records.values()], [record]);
  assert.deepEqual(live.edges.get("a"), []);
  loadSnapshot(live, { records: [], nodes: [], edges: [], alert: QUIET });
  assert.equal(live.records.size + live.nodes.size + live.edges.size, 0);
});

test("only unseen SSE inserts are treated as live arrivals", () => {
  const live = createLiveState();
  const record = { record_id: "a", transcript_draft: "my area", transcript: "malaria" };
  const payload = { record, nodes: [], edges: [], alert: QUIET };
  assert.equal(receiveRecord(live, payload), true);
  assert.equal(receiveRecord(live, payload), false);
  loadSnapshot(live, { records: [], nodes: [], edges: [], alert: QUIET });
  assert.equal(receiveRecord(live, { ...payload, updated: true }), false);
  assert.equal(live.records.get("a"), record);
});

test("a saved inspector selection is restored only when its record is in the live snapshot", () => {
  const record = { record_id: "a" };
  const live = createLiveState();
  const selection = { id: "a", automatic: false };
  const stored = JSON.stringify(selection);
  loadSnapshot(live, { records: [record], nodes: [], edges: [], alert: QUIET });
  assert.deepEqual(savedCaseSelection(live.records, stored), selection);
  assert.equal(savedCaseSelection(live.records, "invalid"), null);
  loadSnapshot(live, { records: [], nodes: [], edges: [], alert: QUIET });
  assert.equal(savedCaseSelection(live.records, stored), null);
});

test("animated links trace a continuous portion of the same quadratic arc", () => {
  const from = { x: 0, y: 0 }, control = { x: 10, y: 20 }, to = { x: 20, y: 0 };
  const calls = [];
  const path = {
    moveTo: (...args) => calls.push(args),
    quadraticCurveTo: (...args) => calls.push(args),
  };
  traceLink(path, { from, control, to }, .5);
  traceLink(path, { from, control, to });
  traceLink(path, { from: to, control, to: from }, .5);
  assert.deepEqual(calls, [[0, 0], [5, 10, 10, 10], [0, 0], [10, 20, 20, 0], [20, 0], [15, 10, 10, 10]]);
});

test("word diff preserves punctuation and highlights medical terms and accented village names", () => {
  const draft = "Melian do: the rapid my area test was negative.";
  const corrected = "Méliandou: the rapid malaria test was negative.";
  const diff = wordDiff(draft, corrected);
  const changed = (parts) => parts.filter((part) => part.changed).map((part) => part.text);
  assert.deepEqual(changed(diff.draft), ["Melian", "do", "my", "area"]);
  assert.deepEqual(changed(diff.corrected), ["Méliandou", "malaria"]);
  assert.equal(diff.draft.map((part) => part.text).join(""), draft);
  assert.equal(diff.corrected.map((part) => part.text).join(""), corrected);
  assert.ok(replay.records.every((r) => r.transcript_draft && changed(wordDiff(r.transcript_draft, r.transcript).corrected).length));
  assert.deepEqual(changed(wordDiff("Méliandou", "Me\u0301liandou").corrected), []);
});

test("duplicate map entries share a place key without merging distant namesakes", () => {
  const bandalo = { name: "Bandalo", lat: 8.63164, lon: -10.05856, osm_id: "node/2800228550" };
  assert.equal(placeKey(bandalo), placeKey({ ...bandalo, osm_id: "node/2800232433" }));
  assert.notEqual(placeKey(bandalo), placeKey({ ...bandalo, lat: 8.75647, lon: -10.20001, osm_id: "node/2756587716" }));
  assert.equal(placeKey({ name: "Unmapped village" }), "Unmapped village");
});

test("shared village offsets are deterministic and distinct for individual case markers", () => {
  const offsets = Array.from({ length: 30 }, (_, index) => spiralOffset(index));
  assert.deepEqual(offsets[0], [0, 0]);
  assert.deepEqual(offsets[8], spiralOffset(8));
  for (let i = 0; i < offsets.length; i++) {
    for (let j = 0; j < i; j++) {
      assert.ok(Math.hypot(offsets[i][0] - offsets[j][0], offsets[i][1] - offsets[j][1]) >= 13);
    }
  }
});
