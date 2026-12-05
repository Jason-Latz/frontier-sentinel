import re
import subprocess
from pathlib import Path


PAGE = Path(__file__).resolve().parent


def test_recall_chart_uses_held_out_scores_and_intervals():
    subprocess.run(
        ["node", "--input-type=module", "-e", """
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {parseScores} from './loaders.mjs';
import {confidenceLevel, recallChart} from './recall.mjs';

const raw = JSON.parse(readFileSync('../results/sentinel/scores.json', 'utf8'));
const chart = recallChart(parseScores(raw).models);
assert.equal(chart.rows.length, 5);
assert.deepEqual(new Set(chart.rows.map(row => row.label)), new Set(raw.meta.models));
assert.equal(confidenceLevel(raw.meta), '95%');
assert.equal(confidenceLevel(), null);
assert.deepEqual(chart.rows.map(row => row.estimate), chart.rows.map(row => row.estimate).sort((a, b) => b - a));
for (const {label, estimate, bounds} of chart.rows) {
  assert.equal(estimate, raw[label].lexicon_recall);
  assert.deepEqual(bounds, [raw[label].lexicon_ci_lo, raw[label].lexicon_ci_hi]);
  assert(chart.ticks[0] <= bounds[0] && chart.ticks.at(-1) >= bounds[1]);
  assert(parseFloat(chart.position(bounds[0])) < parseFloat(chart.position(estimate)));
  assert(parseFloat(chart.position(estimate)) < parseFloat(chart.position(bounds[1])));
}

const fixture = {
  meta: {notes: 'CIs: 92.5% percentile bootstrap over clips.'},
  'fake-without-ci': {wer: 0.4, lexicon_recall: 0.63},
  'fake-with-ci': {wer: 0.5, lexicon_recall: 0.51, lexicon_ci_lo: 0.44, lexicon_ci_hi: 0.56},
  'fake-without-recall': {wer: 0.6},
};
const updated = recallChart(parseScores(fixture).models);
assert.deepEqual(updated.rows, [
  {label: 'fake-without-ci', estimate: 0.63, bounds: []},
  {label: 'fake-with-ci', estimate: 0.51, bounds: [0.44, 0.56]},
]);
assert.notDeepEqual(updated.ticks, chart.ticks);
assert.equal(confidenceLevel(fixture.meta), '92.5%');
assert.equal(recallChart(parseScores({'no-recall': {wer: 0.6}}).models), null);
"""],
        cwd=PAGE,
        check=True,
    )


def test_chart_precedes_tables_and_uses_local_assets():
    html = (PAGE / "index.html").read_text()
    sections = re.findall(r'<section id="([^"]+)"', html)
    assert sections[:3] == ["recall", "paired", "sentinel"]
    assert html.index('id="recall-chart"') < html.index('id="paired-table"')
    assert not re.search(r'\b(?:src|href)\s*=\s*["\'](?:https?:)?//', html)
    assert not re.search(r'\b\d+(?:[.,]\d+)*%?', re.sub(r"<[^>]+>", "", html.split("<body>")[1]).replace("ICD-10", "ICD").replace("MedGemma 2", "MedGemma"))
    for module in PAGE.glob("*.mjs"):
        source = module.read_text().replace("http://www.w3.org/2000/svg", "")
        assert not re.search(r'https?://', source)


def test_headline_difference_uses_the_paired_score_in_either_direction():
    subprocess.run(
        ["node", "--input-type=module", "-e", """
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pairedComparison} from './recall.mjs';

const {paired} = JSON.parse(readFileSync('../results/sentinel/scores.json', 'utf8'));
const a = 'whisper+sentinel-medgemma2';
const b = 'whisper-large-v3';
const metric = 'lexicon_recall';
const match = paired.find(row => row.a === a && row.b === b && row.metric === metric);
const expected = {diff: match.diff, lo: match.ci_lo, hi: match.ci_hi, n: match.n_clips};
assert.deepEqual(pairedComparison(paired, a, b, metric), expected);
const reversed = [{a: b, b: a, metric, diff: -match.diff, ci_lo: -match.ci_hi,
  ci_hi: -match.ci_lo, n_clips: match.n_clips}];
assert.deepEqual(pairedComparison(reversed, a, b, metric), expected);
assert.equal(pairedComparison(paired, a, 'missing', metric), null);
"""],
        cwd=PAGE,
        check=True,
    )
