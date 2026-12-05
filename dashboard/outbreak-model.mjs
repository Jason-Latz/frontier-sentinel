export const QUIET = { level: "quiet", clusters: [] };

export function createLiveState() {
  return { records: new Map(), nodes: new Map(), edges: new Map(), alert: QUIET };
}

export function loadSnapshot(live, snapshot) {
  live.records.clear();
  live.nodes.clear();
  live.edges.clear();
  for (const record of snapshot.records) live.records.set(record.record_id, record);
  for (const node of snapshot.nodes) live.nodes.set(node.id, node);
  for (const edge of snapshot.edges) {
    if (!live.edges.has(edge.source)) live.edges.set(edge.source, []);
    live.edges.get(edge.source).push(edge);
  }
  live.alert = snapshot.alert;
}

export function receiveRecord(live, payload) {
  const id = payload.record.record_id;
  const arrived = !payload.updated && !live.records.has(id);
  live.records.set(id, payload.record);
  for (const node of payload.nodes) live.nodes.set(node.id, node);
  live.edges.set(id, payload.edges);
  live.alert = payload.alert;
  return arrived;
}

export function savedCaseSelection(records, value) {
  try {
    const selection = JSON.parse(value);
    if (records.has(selection?.id) && typeof selection.automatic === "boolean") return selection;
  } catch {}
  return null;
}

export function replayFrame(replay, day) {
  const frame = replay.days[day];
  return {
    records: replay.records.slice(0, frame.count),
    nodes: replay.nodes,
    edges: replay.edges,
    alert: frame.alert,
    date: frame.date,
  };
}

export function caseLinks(records, nodes, edges, alert) {
  const ids = new Set(records.map((record) => record.record_id));
  const groups = new Map();
  const events = new Map();
  const nodeById = new Map(nodes.map((node) => [node.id, node]));
  const eventKind = (target) => nodeById.get(target)?.type === "travel" ? "travel" : "event";
  for (const { source, target, kind } of edges) {
    if (!ids.has(source) || (kind !== "household" && kind !== "event")) continue;
    if (!groups.has(target)) groups.set(target, { kind: kind === "event" ? eventKind(target) : kind, members: new Set() });
    groups.get(target).members.add(source);
    if (kind === "event") {
      if (!events.has(source)) events.set(source, new Set());
      events.get(source).add(target);
    }
  }
  const links = new Map();
  const add = (a, b, kind) => {
    if (a === b || !ids.has(a) || !ids.has(b)) return;
    const key = JSON.stringify([...(a < b ? [a, b] : [b, a]), kind]);
    links.set(key, { a, b, kind });
  };
  for (const { members, kind } of groups.values()) {
    const group = [...members];
    for (let i = 1; i < group.length; i++) add(group[i - 1], group[i], kind);
  }
  for (const cluster of alert.clusters) {
    for (const { a, b, kind } of cluster.links || []) {
      const shared = kind === "event" && [...(events.get(a) || [])].filter((key) => events.get(b)?.has(key));
      if (shared?.length) for (const key of shared) add(a, b, eventKind(key));
      else add(a, b, kind);
    }
  }
  return [...links.values()];
}

export function placeKey(village) {
  if (Number.isFinite(village?.lat) && Number.isFinite(village?.lon)) {
    return JSON.stringify([village.name, village.lat, village.lon]);
  }
  return village?.osm_id || village?.name;
}

export function spiralOffset(index) {
  const radius = 13 * Math.sqrt(index);
  const angle = index * Math.PI * (3 - Math.sqrt(5));
  return [radius * Math.cos(angle), radius * Math.sin(angle)];
}

const wordTokens = (value) => {
  const matches = [...value.matchAll(/[\p{L}\p{N}\p{M}]+(?:['’][\p{L}\p{N}\p{M}]+)*/gu)];
  return matches.map((match) => ({ start: match.index, end: match.index + match[0].length, key: match[0].normalize("NFC").toLowerCase() }));
};

export function wordDiff(draft, corrected) {
  const a = wordTokens(draft), b = wordTokens(corrected);
  const matching = Array.from({ length: a.length + 1 }, () => new Uint32Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      matching[i][j] = a[i].key === b[j].key ? matching[i + 1][j + 1] + 1 : Math.max(matching[i + 1][j], matching[i][j + 1]);
    }
  }
  const unchangedA = new Set(), unchangedB = new Set();
  for (let i = 0, j = 0; i < a.length && j < b.length;) {
    if (a[i].key === b[j].key) {
      unchangedA.add(i++);
      unchangedB.add(j++);
    } else if (matching[i + 1][j] >= matching[i][j + 1]) i++;
    else j++;
  }
  const parts = (text, tokens, unchanged) => {
    const result = [];
    let cursor = 0;
    tokens.forEach(({ start, end }, index) => {
      if (unchanged.has(index)) return;
      if (start > cursor) result.push({ text: text.slice(cursor, start), changed: false });
      result.push({ text: text.slice(start, end), changed: true });
      cursor = end;
    });
    if (cursor < text.length) result.push({ text: text.slice(cursor), changed: false });
    return result;
  };
  return { draft: parts(draft, a, unchangedA), corrected: parts(corrected, b, unchangedB) };
}
