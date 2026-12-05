import { joinClips, matchRare, parsePredictions, parseScores, tokenize } from "./loaders.mjs";
import { confidenceLevel, pairedComparison, recallChart } from "./recall.mjs";

const results = new URL("../results/", import.meta.url);
const twin = new URL("twin/", results);
const heldOut = new URL("sentinel/transcripts/", results);
const twinColumns = [
  ["whisper-large-v3", "Whisper large-v3"],
  ["medgemma-2-e4b", "MedGemma 2 E4B"],
  ["combo-whisper+medgemma", "Whisper + MedGemma 2"],
];
const heldOutColumns = [
  ["whisper-large-v3", "Whisper large-v3"],
  ["whisper-medium-afrispeech-tuned", "Whisper tuned on AfriSpeech"],
  ["whisper+sentinel-medgemma2", "Sentinel (Whisper + our MedGemma 2)"],
];
const SENTINEL = "whisper+sentinel-medgemma2";
const STOCK_WHISPER = "whisper-large-v3";
let columns = twinColumns;
const labels = new Map([...twinColumns, ...heldOutColumns, ["gemma-4-e4b", "Gemma 4 E4B (MedGemma 2's general sibling)"],
  ["medgemma2-stock-alone", "MedGemma 2 E4B alone"], ["whisper+stock-medgemma2", "Whisper + stock MedGemma 2"]]);
const byId = id => document.getElementById(id);
const number = new Intl.NumberFormat("en");
const percent = new Intl.NumberFormat("en", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const points = new Intl.NumberFormat("en", { minimumFractionDigits: 1, maximumFractionDigits: 1, signDisplay: "always" });
const nText = n => n === null ? "n not reported" : `n = ${number.format(n)} clips`;
const value = v => v === null ? "Not reported" : percent.format(v);
const interval = (lo, hi) => lo === null || hi === null ? "Not reported" : `${value(lo)} to ${value(hi)}`;

function el(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}

async function request(url) {
  const response = await fetch(url);
  if (!response.ok) throw Object.assign(new Error(`Could not load ${url.pathname}`), { status: response.status });
  return response;
}

async function json(url) {
  return (await request(url)).json();
}

const ORDER = ["whisper-large-v3", "medgemma2-stock-alone", "medgemma-2-e4b", "gemma-4-e4b", "whisper+stock-medgemma2",
  "combo-whisper+medgemma", "whisper-medium-afrispeech-tuned", "whisper+sentinel-medgemma2"];

function renderTable(target, rows, checkpoints = false, ci = "CI") {
  if (!rows.length) return;
  const wrap = el("div", undefined, "table-wrap");
  const table = el("table");
  table.setAttribute("aria-describedby", target.previousElementSibling.id);
  const head = table.createTHead().insertRow();
  const showEverydayCI = rows.some(row => row.everyday_ci_lo !== null && row.everyday_ci_hi !== null);
  const showWerCI = rows.some(row => row.wer_ci_lo !== null && row.wer_ci_hi !== null);
  const showStep = checkpoints && rows.some(row => Number.isFinite(row.step));
  const showLexicon = rows.some(row => row.lexicon_recall !== null);
  for (const title of ["Model", ...(checkpoints ? ["Checkpoint"] : []),
    ...(showStep ? ["Optimizer step"] : []), ...(showLexicon ? ["Medical-word recall", `Medical-word ${ci}`] : []),
    "Rare-word recall", `Rare-word ${ci}`, "Everyday-word recall",
    ...(showEverydayCI ? [`Everyday-word ${ci}`] : []), "WER", ...(showWerCI ? [`WER ${ci}`] : []),
    ...(checkpoints || rows.some(row => row.n !== null) ? ["n"] : [])]) {
    const cell = el("th", title);
    cell.scope = "col";
    head.append(cell);
  }
  const body = table.createTBody();
  const rank = label => { const i = ORDER.indexOf(label); return i < 0 ? ORDER.length : i; };
  if (!checkpoints) rows = [...rows].sort((a, b) => rank(a.label) - rank(b.label));
  for (const row of rows) {
    const tr = body.insertRow();
    if (row.label === SENTINEL) tr.className = "ours";
    const name = row.label === SENTINEL ? "Sentinel" : labels.get(row.label) ?? row.label;
    const label = el("th", checkpoints ? row.variant : name);
    label.scope = "row";
    tr.append(label);
    if (checkpoints) tr.insertCell().textContent = row.tag.replaceAll("_", " ");
    if (showStep) {
      tr.insertCell().textContent = !Number.isFinite(row.step) ? "Not reported" : Number.isFinite(row.of)
        ? `${number.format(row.step)} of ${number.format(row.of)}` : number.format(row.step);
    }
    if (showLexicon) {
      tr.insertCell().textContent = value(row.lexicon_recall);
      tr.insertCell().textContent = interval(row.lexicon_ci_lo, row.lexicon_ci_hi);
    }
    tr.insertCell().textContent = value(row.rare_recall);
    tr.insertCell().textContent = interval(row.rare_ci_lo, row.rare_ci_hi);
    tr.insertCell().textContent = value(row.everyday_recall);
    if (showEverydayCI) tr.insertCell().textContent = interval(row.everyday_ci_lo, row.everyday_ci_hi);
    tr.insertCell().textContent = value(row.wer);
    if (showWerCI) tr.insertCell().textContent = interval(row.wer_ci_lo, row.wer_ci_hi);
    if (head.cells.length > tr.cells.length) {
      tr.insertCell().textContent = row.n === null ? "Not reported" : number.format(row.n);
    }
  }
  wrap.append(table);
  target.replaceChildren(wrap);
}

function svgEl(tag, attrs, content) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (content !== undefined) node.textContent = content;
  return node;
}

function renderRecall(models, n, confidence, paired) {
  const caption = byId("recall-caption");
  const chart = recallChart(models);
  if (!chart) {
    caption.textContent = "Medical-word recall is not reported for this test.";
    return;
  }
  caption.textContent = `Words recovered · ${nText(n)}`;
  const gain = pairedComparison(paired, SENTINEL, STOCK_WHISPER, "lexicon_recall");
  if (gain && chart.rows.some(row => row.label === SENTINEL)) {
    const summary = byId("recall-gain");
    const delta = el("strong", `${points.format(gain.diff * 100)} pp`);
    delta.setAttribute("aria-label", `${points.format(gain.diff * 100)} percentage points`);
    summary.replaceChildren(delta, el("span", "Sentinel vs. stock Whisper"));
    summary.hidden = false;
  }
  const key = byId("recall-key");
  key.textContent = `Dots: recall · Whiskers: ${confidence ? `${confidence} ` : ""}CI`;
  key.hidden = false;

  const { rows, ticks, position } = chart;
  const list = el("ul", undefined, "recall-rows");
  list.setAttribute("role", "list");
  for (const { label, estimate, bounds } of rows) {
    const ours = label === SENTINEL;
    const row = el("li", undefined, ours ? "recall-row ours" : "recall-row");
    const name = el("span", ours ? "Sentinel" : labels.get(label) ?? label, "recall-label");
    if (ours) name.append(el("span", "Whisper + our MedGemma 2", "recall-system"));
    const plot = svgEl("svg", { class: "recall-plot", "aria-hidden": "true" });
    const line = (x1, y1, x2, y2, className) => svgEl("line", { x1, y1, x2, y2, class: className });
    for (const tick of ticks) {
      const x = position(tick);
      plot.append(line(x, "0%", x, "100%", "recall-grid"));
    }
    if (bounds.length) {
      const [left, right] = bounds.map(position);
      plot.append(line(left, "50%", right, "50%", "recall-whisker"),
        ...[left, right].map(x => line(x, "38%", x, "62%", "recall-whisker")));
    }
    plot.append(svgEl("circle", { class: "recall-dot", cx: position(estimate), cy: "50%", r: ours ? 8 : 6 }));

    const values = el("span", undefined, "recall-values");
    const range = bounds.length ? interval(...bounds) : "CI not reported";
    const ci = el("span", range, "recall-ci");
    if (bounds.length) ci.setAttribute("aria-label", `${confidence ? `${confidence} ` : ""}confidence interval: ${range}`);
    values.append(el("span", value(estimate), "recall-estimate"), ci);
    row.append(name, plot, values);
    list.append(row);
  }
  const axis = el("div", undefined, "recall-axis");
  axis.setAttribute("aria-hidden", "true");
  const tickLabels = el("div", undefined, "recall-ticks");
  const tickFormat = new Intl.NumberFormat("en", { style: "percent" });
  for (const tick of ticks) {
    const label = el("span", tickFormat.format(tick), "recall-tick");
    label.style.left = position(tick);
    tickLabels.append(label);
  }
  axis.append(tickLabels);
  const target = byId("recall-chart");
  target.replaceChildren(list, axis);
  target.hidden = false;
}

function renderCurves(curves) {
  byId("curve-caption").textContent = "Training loss by optimizer step; n is the number of logged points per variant.";
  for (const { label, points } of curves) {
    const article = el("article");
    const minStep = points[0].step;
    const maxStep = points.at(-1).step;
    const losses = points.map(({ loss }) => loss);
    const low = Math.min(...losses);
    const high = Math.max(...losses);
    const stepX = step => minStep === maxStep ? 154 : 42 + (step - minStep) * 224 / (maxStep - minStep);
    const lossY = loss => low === high ? 58 : 102 - (loss - low) * 88 / (high - low);
    const chart = svgEl("svg", {
      viewBox: "0 0 280 140", role: "img",
      "aria-label": `Loss ranges from ${low} to ${high} across steps ${minStep} to ${maxStep}`,
    });
    chart.append(svgEl("path", { d: "M42 14V102H266", class: "axis", fill: "none" }));
    for (const loss of new Set([high, low])) {
      chart.append(svgEl("text", { x: 37, y: lossY(loss) + 3, "text-anchor": "end" },
        Number(loss.toPrecision(3)).toString()));
    }
    for (const step of new Set([minStep, maxStep])) {
      chart.append(svgEl("text", { x: stepX(step), y: 117, "text-anchor": "middle" }, step));
    }
    chart.append(svgEl("text", { x: 154, y: 133, "text-anchor": "middle" }, "Optimizer step"));
    chart.append(svgEl("polyline", {
      class: "series", points: points.map(({ step, loss }) => `${stepX(step)},${lossY(loss)}`).join(" "),
    }));
    if (points.length === 1) chart.append(svgEl("circle", { cx: stepX(minStep), cy: lossY(low), r: 3, class: "point" }));
    article.append(el("h3", label), el("p", `n = ${number.format(points.length)} logged points`, "curve-label"), chart);
    byId("curve-charts").append(article);
  }
  byId("curves").hidden = false;
}

const RIVALS = [STOCK_WHISPER, "whisper-medium-afrispeech-tuned"];
const METRIC_NAMES = [["lexicon_recall", "Medical-word recall"], ["rare_recall", "Rare-word recall"], ["wer", "Word error rate"]];

function renderPaired(paired, confidence) {
  const rows = [];
  for (const [metric, name] of METRIC_NAMES) {
    for (const rival of RIVALS) {
      const comparison = pairedComparison(paired, SENTINEL, rival, metric);
      if (comparison) rows.push({ rival, name, metric, ...comparison });
    }
  }
  if (!rows.length) return;
  const table = el("table");
  table.setAttribute("aria-describedby", "paired-caption");
  const head = table.createTHead().insertRow();
  for (const title of ["Compared with", "Metric", "Sentinel difference (pp)", confidence ? `${confidence} interval (pp)` : "Confidence interval (pp)", "Result"]) {
    const cell = el("th", title);
    cell.scope = "col";
    head.append(cell);
  }
  const body = table.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    if (row.metric === "lexicon_recall") tr.className = "medical";
    const label = el("th", labels.get(row.rival) ?? row.rival);
    label.scope = "row";
    tr.append(label);
    tr.insertCell().textContent = row.name;
    tr.insertCell().textContent = points.format(row.diff * 100);
    tr.insertCell().textContent = `${points.format(row.lo * 100)} to ${points.format(row.hi * 100)}`;
    const better = row.metric === "wer" ? row.hi < 0 : row.lo > 0;
    const worse = row.metric === "wer" ? row.lo > 0 : row.hi < 0;
    tr.insertCell().textContent = better ? "Sentinel leads" : worse ? "Whisper leads" : "No clear difference";
  }
  const wrap = el("div", undefined, "table-wrap");
  wrap.append(table);
  byId("paired-table").replaceChildren(wrap);
  byId("paired-caption").textContent = `Paired differences in percentage points (pp) · ${nText(rows[0].n)}.`;
  byId("paired").hidden = false;
}

async function loadScores(run) {
  const caption = byId(`${run}-caption`);
  try {
    const raw = await json(new URL(`${run}/scores.json`, results));
    const { models, checkpoints, curves, n } = parseScores(raw);
    const confidence = confidenceLevel(raw.meta);
    const ci = confidence ? `${confidence} CI` : "CI";
    if (run === "sentinel") {
      renderRecall(models, n, confidence, raw.paired);
      renderPaired(raw.paired, confidence);
      const { lexicon_size, bootstrap, rare_zipf_below } = raw.meta ?? {};
      if (Number.isSafeInteger(lexicon_size)) byId("lexicon-size").textContent = ` of ${number.format(lexicon_size)} words`;
      if (Number.isSafeInteger(bootstrap)) byId("bootstrap-count").textContent = ` with ${number.format(bootstrap)} resamples`;
      if (Number.isFinite(rare_zipf_below)) byId("rare-threshold").textContent = ` (below ${number.format(rare_zipf_below)})`;
    }
    const title = run === "twin" ? "Development clips used to choose the model" : "Clinical speech from speakers not seen in training";
    caption.textContent = models.length ? `${title} · ${nText(n)}.`
      : "See the checkpoint table for available scores.";
    renderTable(byId(`${run}-table`), models, false, ci);
    if (run === "sentinel") {
      if (checkpoints.length) {
        renderTable(byId("checkpoint-table"), checkpoints, true, ci);
        byId("checkpoints").hidden = false;
      }
      if (curves.length) renderCurves(curves);
    }
  } catch (error) {
    caption.textContent = run === "sentinel" && error.status === 404
      ? "Held-out test results are not available yet." : "Model scores could not be loaded.";
    if (run === "sentinel") byId("recall-caption").textContent = caption.textContent;
  }
}

function marked(text, tokens, className) {
  const p = el("p");
  let end = 0;
  for (const token of tokens) {
    p.append(text.slice(end, token.start), el("mark", text.slice(token.start, token.end), className));
    end = token.end;
  }
  p.append(text.slice(end) || (text ? "" : "Empty transcript"));
  return p;
}

function renderClip(clip, rare) {
  const reference = el("article", undefined, "reference");
  reference.append(el("h3", "Reference"), marked(clip.reference,
    tokenize(clip.reference).filter(({ word }) => rare.has(word)), "rare"));
  const cards = columns.map(([model, title]) => {
    const card = el("article");
    const hypothesis = clip.hypotheses[model];
    const { hits, misses } = matchRare(clip.reference, hypothesis, rare);
    card.append(el("h3", title), marked(hypothesis, hits, "hit"));
    const line = el("p", undefined, "misses");
    line.append(misses.length ? "Rare words missed: " : "No rare words missed.");
    for (const [index, word] of misses.entries()) {
      if (index) line.append(", ");
      line.append(el("mark", word, "miss"));
    }
    card.append(line);
    return card;
  });
  byId("clip-cards").replaceChildren(reference, ...cards);
}

async function predictions(model, base = twin) {
  return parsePredictions(await (await request(new URL(`${model}.jsonl`, base))).text());
}

const twinData = Promise.all([
  json(new URL("meta.json", twin)),
  Promise.all(twinColumns.map(async ([model]) => [model, await predictions(model)])),
]);
const heldOutData = Promise.all([
  json(new URL("meta.json", heldOut)),
  Promise.all(heldOutColumns.map(async ([model]) => [model, await predictions(model, heldOut)])),
]);
let setName = "Twin";

async function transcriptData() {
  try {
    const data = await heldOutData;
    columns = heldOutColumns;
    setName = "held-out";
    return data;
  } catch {
    return twinData;
  }
}

async function loadTranscripts() {
  const caption = byId("clip-caption");
  try {
    const [[meta, entries], words] = await Promise.all([transcriptData(), json(new URL("rare_words.json", import.meta.url))]);
    const clips = joinClips(meta, Object.fromEntries(entries));
    if (!clips.length) {
      caption.textContent = "No clips have transcripts from all comparison models.";
      return;
    }
    const rare = new Set(words);
    const accent = byId("accent");
    const picker = byId("clip");
    const accents = [...new Set(clips.map(clip => clip.accent))].sort();
    accent.add(new Option("All accents", ""));
    accents.forEach(name => accent.add(new Option(name, name)));
    let filtered;
    function updateClips() {
      filtered = clips.filter(clip => !accent.value || clip.accent === accent.value);
      picker.replaceChildren(...filtered.map(clip => new Option(`${clip.accent} · ${clip.reference}`, clip.id)));
      caption.textContent = `Reference and model transcripts · ${setName} set · ${nText(filtered.length)}.`;
      renderClip(filtered[0], rare);
    }
    accent.addEventListener("change", updateClips);
    picker.addEventListener("change", () => renderClip(filtered[picker.selectedIndex], rare));
    updateClips();
    const example = clips.find(clip => {
      const counts = columns.map(([model]) => matchRare(clip.reference, clip.hypotheses[model], rare).hits.length);
      return Math.min(...counts) < Math.max(...counts);
    });
    if (example) {
      picker.value = example.id;
      renderClip(example, rare);
    }
    byId("filters").hidden = false;
    byId("legend").hidden = false;
  } catch {
    caption.textContent = "Transcripts or their rare-word lookup could not be loaded.";
  }
}

loadScores("sentinel");
loadScores("twin");
loadTranscripts();
