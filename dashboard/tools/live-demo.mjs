import { readFile } from "node:fs/promises";

const base = "http://127.0.0.1:8000";
const stage = process.argv[2];
if (stage !== "seed" && stage !== "arrive") {
  console.error("Usage: node dashboard/tools/live-demo.mjs seed|arrive (local demo server only)");
  process.exit(1);
}

async function post(path, payload) {
  const res = await fetch(base + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: payload && JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`${path} returned ${res.status}: ${await res.text()}`);
  return res.json();
}

const daysAgo = (days) => new Date(Date.now() - days * 86400000).toISOString();
const funeral = { type: "funeral", village: "Meliandou", date: daysAgo(5).slice(0, 10) };
const report = (n, village = "Meliandou") => ({
  record_id: `demo-case-${n}`,
  created_at: daysAgo(5 - n),
  reporter_id: "chw-demo",
  village: { name: village },
  patient: { ref: `demo-${n}`, age_years: 2, sex: "F", household_ref: `hh-demo-${n % 3}` },
  symptoms: ["fever", "vomiting", "bleeding gums"],
  danger_signs: ["unable to drink"],
  rdt_malaria: "negative",
  events: [funeral],
  outcome: "referred",
  signals: ["out_of_protocol", "fever_rdt_negative_with_danger_sign"],
  model_id: "synthetic-map-demo",
  transcript_draft: "A two-year-old in Miliandao. Fever for three days, vomiting and bleeding gums. The rapid my area test was negative. She cannot drink.",
  transcript: "A two-year-old in Méliandou. Fever for three days, vomiting and bleeding gums. The rapid malaria test was negative. She cannot drink.",
});

if (stage === "seed") {
  await post("/reset");
  const replay = JSON.parse(await readFile(new URL("../fixtures/outbreak_replay.json", import.meta.url), "utf8"));
  const routine = replay.records.filter((r) => !r.unusual && r.village?.osm_id);
  for (let i = 0; i < 36; i++) {
    const record = routine[Math.floor(i * routine.length / 36)];
    await post("/records", { ...record, created_at: daysAgo(10 - i / 4) });
  }
  for (const [i, place] of ["Meliandou", "Meliandou", "Guéckédou", "Meliandou"].entries()) {
    await post("/records", report(i + 1, place));
  }
  const { level } = await fetch(base + "/alert").then((res) => res.json());
  if (level !== "watch") throw new Error(`Expected watch after seeding; got ${level}`);
  console.log("Watching 4 linked cases. Open the dashboard before running arrive.");
} else {
  const result = await post("/records", report(5));
  if (result.alert_level !== "alert") throw new Error(`Expected alert after arrival; got ${result.alert_level}`);
  console.log(`${result.record_id} posted. Cluster alert fired.`);
}
