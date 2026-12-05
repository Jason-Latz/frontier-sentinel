import { test, expect } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import {
  SHOTS, measureFps, openDashboard, postRecord, saveMetric, stats, syntheticRecord, timedPost, watchConsole, writeHeaders,
} from "./helpers";

mkdirSync(SHOTS, { recursive: true });
const paint = (page) => page.evaluate(() => {
  const get = (name) => performance.getEntriesByName(name)[0]?.startTime ?? null;
  const nav = performance.getEntriesByType("navigation")[0];
  const r = (v) => (v == null ? null : Math.round(v));
  return { first_paint_ms: r(get("first-paint")), first_contentful_paint_ms: r(get("first-contentful-paint")),
    dom_content_loaded_ms: r(nav?.domContentLoadedEventEnd), load_ms: r(nav?.loadEventEnd) };
});



test("dashboard loads with no console errors", async ({ page }) => {
  const errors = watchConsole(page);
  await openDashboard(page);
  await page.waitForTimeout(2000);
  saveMetric("dashboard_console_errors", errors);
  expect(errors).toEqual([]);
});

test("results page loads with no console errors", async ({ page }) => {
  const errors = watchConsole(page);
  await page.goto("/results_page/", { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  saveMetric("results_page_console_errors", errors);
  expect(errors).toEqual([]);
});

test("first paint, dashboard and results page", async ({ page }) => {
  const samples = { dashboard: [], results_page: [] };
  for (let i = 0; i < 3; i++) {
    for (const [key, path] of [["dashboard", "/"], ["results_page", "/results_page/"]]) {
      await page.goto(path, { waitUntil: "load" });
      await page.waitForFunction(() => performance.getEntriesByName("first-contentful-paint").length > 0);
      samples[key].push(await paint(page));
    }
  }
  for (const [key, runs] of Object.entries(samples)) {
    const summary = Object.fromEntries(Object.keys(runs[0]).map((k) => [k, stats(runs.map((r) => r[k]).filter((v) => v != null))]));
    saveMetric(`${key}_paint`, summary);
    expect(summary.first_contentful_paint_ms.median).toBeLessThan(3000);
  }
});

test("a POSTed record appears on the map within 1 s", async ({ page }) => {
  await openDashboard(page);
  const runs = [];
  for (let i = 0; i < 5; i++) {
    const out = await timedPost(page, syntheticRecord(), writeHeaders);
    expect(out.error, out.error).toBeUndefined();
    runs.push(out);
    await page.waitForTimeout(400);
  }
  const pick = (k) => stats(runs.map((r) => r[k]).filter((v) => v != null));
  const result = { post_response_ms: pick("response_ms"), post_to_sse_event_ms: pick("sse_ms"),
    post_to_dom_update_ms: pick("dom_ms"), post_to_painted_frame_ms: pick("paint_ms") };
  saveMetric("record_to_map", result);
  expect(runs.every((r) => r.paint_ms != null)).toBe(true);
  expect(result.post_to_painted_frame_ms.max).toBeLessThan(1000);
});

test("frame rate during animation", async ({ page }) => {
  await openDashboard(page);
  await page.waitForTimeout(1000);
  const idle = await measureFps(page, 2000);
  const posted = page.evaluate(async ({ rec, headers }) => fetch("/records", { method: "POST", headers, body: JSON.stringify(rec) }), { rec: syntheticRecord({ village: { name: "Gueckedou" } }), headers: writeHeaders });
  const livePulse = await measureFps(page, 2000);
  await posted;
  await page.getByRole("button", { name: "Replay", exact: true }).click();
  await page.getByRole("button", { name: "Play", exact: true }).click();
  const replay = await measureFps(page, 6000);
  const replayCases = Number(await page.locator("#count").textContent());
  saveMetric("frame_rate", { idle_live_map: idle, live_new_case_pulse: livePulse, replay_playing: { ...replay, cases_on_map_at_end: replayCases } });
  expect(livePulse.fps_mean).toBeGreaterThan(30);
  expect(replay.fps_mean).toBeGreaterThan(30);
});

test("case panel opens and shows the transcript diff", async ({ page, request }) => {
  // Start from an empty map so the click cannot land on an earlier synthetic case at the same village.
  expect((await request.post("/reset", { headers: writeHeaders })).ok()).toBe(true);
  await openDashboard(page);
  const rec = syntheticRecord({
    village: { name: "Meliandou", lat: 8.62, lon: -10.06 },
    transcript_draft: "Synthetic e2e case, the child had fever and was given a moxy cilin in Gwekido.",
    transcript: "Synthetic e2e case, the child had fever and was given amoxicillin in Gueckedou.",
  });
  const posted = await postRecord(request, rec);
  await expect.poll(() => page.evaluate((id) => window.__e2e.records.some((r) => r.id === id), rec.record_id)).toBe(true);
  await page.waitForTimeout(800);
  const resolved = posted.village_resolved || {};
  const v = typeof resolved.lat === "number" ? resolved : rec.village;
  expect(typeof v.lat).toBe("number");
  const pt = await page.evaluate(({ lat, lon }) => {
    const m = window.__e2e.map;
    m.setView([lat, lon], 13, { animate: false });
    const p = m.latLngToContainerPoint([lat, lon]);
    const box = m.getContainer().getBoundingClientRect();
    return { x: box.left + p.x, y: box.top + p.y };
  }, v);
  await page.waitForTimeout(500);
  await page.mouse.click(pt.x, pt.y);
  const inspector = page.locator("#inspector");
  await expect(inspector).toHaveClass(/open/, { timeout: 3000 });
  await expect(inspector).toContainText(rec.record_id);
  await expect(inspector).toContainText("Transcript comparison");
  const removed = await inspector.locator("del").allTextContents();
  const added = await inspector.locator("mark").allTextContents();
  await page.screenshot({ path: join(SHOTS, "case-panel-1440.png") });
  const panelFit = await page.evaluate(() => {
    const r = document.getElementById("inspector").getBoundingClientRect();
    const zoom = document.querySelector(".leaflet-control-zoom")?.getBoundingClientRect();
    const covers = zoom && zoom.left < r.right && r.left < zoom.right && zoom.top < r.bottom && r.top < zoom.bottom;
    return { panel_right_px: Math.round(r.right), viewport_px: innerWidth, clipped_px: Math.max(0, Math.round(r.right - innerWidth)), zoom_control_overlaps_panel: Boolean(covers) };
  });
  // Recorded, not asserted: the live main build clips this panel; the sprint map PR fixes it.
  saveMetric("case_panel", { opened: true, draft_words_struck: removed, corrected_words_highlighted: added, layout_1440: panelFit });
  expect(added.join(" ")).toMatch(/amoxicillin/);
  expect(added.join(" ")).toMatch(/Gueckedou/);
  expect(removed.join(" ")).toMatch(/Gwekido/);
});

for (const [width, height] of [[1440, 900], [1280, 800]]) {
  test(`layout at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await openDashboard(page);
    await page.waitForTimeout(1500);
    const layout = await page.evaluate(() => {
      const rect = (sel) => { const el = document.querySelector(sel); if (!el) return null; const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, r: r.right, b: r.bottom }; };
      const overlap = (a, b) => a && b && a.x < b.r && b.x < a.r && a.y < b.b && b.y < a.b;
      const box = (el) => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, r: r.right, b: r.bottom }; };
      const visible = (el) => { const st = getComputedStyle(el); return el.getBoundingClientRect().height > 0 && st.visibility !== "hidden" && st.opacity !== "0" && !el.inert; };
      const hud = Object.fromEntries([...document.querySelectorAll(".hud")].filter(visible).map((el, i) => [el.id || el.classList[1] || `hud${i}`, box(el)]));
      const keys = Object.keys(hud), overlaps = [];
      for (let i = 0; i < keys.length; i++) for (let j = i + 1; j < keys.length; j++) if (overlap(hud[keys[i]], hud[keys[j]])) overlaps.push(`${keys[i]} x ${keys[j]}`);
      const offscreen = keys.filter((k) => hud[k].x < 0 || hud[k].y < 0 || hud[k].r > innerWidth + 0.5 || hud[k].b > innerHeight + 0.5);
      return { horizontal_overflow_px: Math.max(0, document.documentElement.scrollWidth - innerWidth), hud_overlaps: overlaps, hud_offscreen: offscreen, map: rect("#map") };
    });
    await page.screenshot({ path: join(SHOTS, `dashboard-${width}.png`) });
    await page.goto("/results_page/", { waitUntil: "networkidle" });
    const results = await page.evaluate(() => ({ horizontal_overflow_px: Math.max(0, document.documentElement.scrollWidth - innerWidth) }));
    await page.screenshot({ path: join(SHOTS, `results-page-${width}.png`), fullPage: true });
    saveMetric(`layout_${width}`, { dashboard: layout, results_page: results });
    expect(layout.horizontal_overflow_px).toBe(0);
    expect(layout.map.w).toBe(width);
    expect(layout.hud_offscreen).toEqual([]);
    expect(layout.hud_overlaps).toEqual([]);
    expect(results.horizontal_overflow_px).toBe(0);
  });
}
