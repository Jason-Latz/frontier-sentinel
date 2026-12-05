const scoreFields = ["rare_recall", "everyday_recall", "wer", "rare_ci_lo", "rare_ci_hi",
  "everyday_ci_lo", "everyday_ci_hi", "wer_ci_lo", "wer_ci_hi", "lexicon_recall", "lexicon_ci_lo", "lexicon_ci_hi"];
const reserved = new Set(["learning_curves", "checkpoints", "paired", "meta"]);

function count(row) {
  const n = row?.n_clips ?? row?.n;
  return Number.isSafeInteger(n) && n >= 0 ? n : null;
}

function scoreRow(label, score) {
  return { label, n: count(score), ...Object.fromEntries(
    scoreFields.map(field => [field, Number.isFinite(score[field]) ? score[field] : null]),
  ) };
}

export function parseScores(data) {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new Error("Expected a scores object");
  }
  const scores = new Map();
  for (const [label, score] of Object.entries(data)) {
    if (!reserved.has(label) && score && typeof score === "object" && Object.hasOwn(score, "wer")) {
      scores.set(label, scoreRow(label, score));
    }
  }
  if (!scores.size) throw new Error("No model scores found");
  const checkpoints = [];
  const checkpointModels = new Set();
  for (const [variant, entries] of Object.entries(data.checkpoints ?? {})) {
    if (!Array.isArray(entries)) continue;
    for (const { tag, step, of, model } of entries) {
      if (!scores.has(model) || typeof tag !== "string") continue;
      checkpointModels.add(model);
      checkpoints.push({ ...scores.get(model), variant, tag, step, of });
    }
  }
  const models = Array.from(scores.values()).filter(row => !checkpointModels.has(row.label));
  const curves = Object.entries(data.learning_curves ?? {}).flatMap(([label, points]) => {
    if (!Array.isArray(points)) return [];
    const valid = points.filter(point => Number.isFinite(point?.step) && Number.isFinite(point?.loss));
    return valid.length ? [{ label, points: valid.sort((a, b) => a.step - b.step) }] : [];
  });
  return { models, checkpoints, curves, n: count(data.meta) };
}

export function parsePredictions(jsonl) {
  return new Map(jsonl.split(/\r?\n/).filter(line => line.trim()).map(line => {
    const { i, id, hyp } = JSON.parse(line);
    return [String(i ?? id), hyp];
  }));
}

export function joinClips(meta, predictions) {
  const entries = Object.entries(predictions);
  if (!entries.length) return [];
  return meta.flatMap(row => {
    const id = String(row.i ?? row.id ?? row.audio_id);
    if (!entries.every(([, rows]) => typeof rows.get(id) === "string")) return [];
    return [{
      id,
      accent: row.accent || "Unknown",
      reference: row.transcript ?? row.ref,
      hypotheses: Object.fromEntries(entries.map(([model, rows]) => [model, rows.get(id)])),
    }];
  });
}

export function tokenize(text) {
  return Array.from(text.matchAll(/[A-Za-z0-9']+/g), ({ 0: original, index }) => ({
    word: original.toLowerCase().replace(/^'+|'+$/g, ""), start: index, end: index + original.length,
  })).filter(token => token.word);
}

export function matchRare(reference, hypothesis, rareWords) {
  const remaining = new Map();
  for (const { word } of tokenize(reference)) {
    if (rareWords.has(word)) remaining.set(word, (remaining.get(word) ?? 0) + 1);
  }
  const hits = tokenize(hypothesis).filter(({ word }) => {
    const count = remaining.get(word);
    if (!count) return false;
    remaining.set(word, count - 1);
    return true;
  });
  const misses = Array.from(remaining).flatMap(([word, count]) => Array(count).fill(word));
  return { hits, misses };
}
