import subprocess
from pathlib import Path


PAGE = Path(__file__).resolve().parent


def test_twin_and_sentinel_loaders():
    subprocess.run(
        ["node", "--input-type=module", "-e", """
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {joinClips, matchRare, parsePredictions, parseScores} from './loaders.mjs';

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
const twin = parseScores(JSON.parse(read('../results/twin/scores.json')));
assert(twin.models.some(row => row.label === 'whisper-large-v3' && row.rare_ci_lo !== null));
assert.deepEqual(twin.curves, []);
assert.deepEqual(twin.checkpoints, []);
const sentinel = JSON.parse(read('./fixtures/sentinel.json'));
const parsed = parseScores(sentinel);
assert.equal(parsed.n, sentinel.meta.n_clips);
assert.deepEqual(parsed.models.map(({label}) => label), ['synthetic-stock']);
assert.equal(parsed.models[0].rare_recall, 0);
assert.equal(parsed.models[0].rare_ci_lo, null);
assert.equal(parsed.models[0].wer_ci_lo, sentinel['synthetic-stock'].wer_ci_lo);
assert.deepEqual(parsed.checkpoints.map(({label, variant, tag, step, of, n}) => [label, variant, tag, step, of, n]),
    [['synthetic-fixer-third', 'synthetic-fixer', 'third', 25, 75, 1]]);
assert.deepEqual(parsed.curves[0].points.map(({step}) => step), [25, 50, 75]);

const meta = JSON.parse(read('../results/twin/meta.json'));
const clips = joinClips(meta, {whisper: parsePredictions(read('../results/twin/whisper-large-v3.jsonl'))});
assert.equal(clips.length, meta.length);
assert.equal(clips[0].accent, meta[0].accent);
assert.equal(clips[0].reference, meta[0].transcript);
assert.equal(joinClips(meta, {whisper: parsePredictions('{"i":0,"hyp":""}\\n')}).length, 1);
const rare = new Set(JSON.parse(read('./rare_words.json')));
assert(rare.has('temazepam') && !rare.has('treatment'));
const {hits, misses} = matchRare('Temazepam, temazepam. TramAdol.', 'Tramadol, TEMAZEPAM!', rare);
assert.deepEqual(hits.map(({word}) => word), ['tramadol', 'temazepam']);
assert.deepEqual(misses, ['temazepam']);
"""],
        cwd=PAGE,
        check=True,
    )
