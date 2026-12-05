export function confidenceLevel(meta) {
  return typeof meta?.notes === "string" ? meta.notes.match(/CIs:\s*(\d+(?:\.\d+)?%)/)?.[1] ?? null : null;
}

export function recallChart(models) {
  const valid = value => Number.isFinite(value) && value >= 0 && value <= 1;
  const rows = models.filter(row => valid(row.lexicon_recall))
    .map(({ label, lexicon_recall: estimate, lexicon_ci_lo: low, lexicon_ci_hi: high }) => {
      const bounds = valid(low) && valid(high) && low <= high ? [low, high] : [];
      return { label, estimate, bounds };
    })
    .sort((a, b) => b.estimate - a.estimate);
  if (!rows.length) return null;

  const values = rows.flatMap(({ estimate, bounds }) => [estimate, ...bounds]);
  const tickStep = 0.05;
  let start = Math.floor(Math.min(...values) / tickStep);
  const end = Math.ceil(Math.max(...values) / tickStep);
  if (start === end) start = Math.max(0, start - 1);
  const steps = Math.max(1, end - start);
  const stride = Math.ceil(steps / 4);
  const ticks = [];
  for (let offset = 0; offset < steps; offset += stride) ticks.push((start + offset) * tickStep);
  ticks.push((start + steps) * tickStep);
  const position = value => `${(value / tickStep - start) / steps * 100}%`;
  return { rows, ticks, position };
}
