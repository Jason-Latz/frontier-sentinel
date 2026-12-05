// Frontier Sentinel live dashboard: map + linked-records graph + cluster alert, fed by server-sent events.
(() => {
  const params = new URLSearchParams(location.search);
  const BASE = (params.get("server") || "").replace(/\/$/, "");
  const C = { normal: "#3fa7a0", unusual: "#ff9f1c", cluster: "#ff3b3b", live: "#5ad8ff", hh: "#b48cff", vil: "#3fa7a0", ev: "#ffd23f" };
  const $ = (id) => document.getElementById(id);

  // ---------------- state ----------------
  let records = new Map(), order = [], entities = new Map(), edges = [], alert = { level: "quiet", clusters: [] };
  let alertIds = new Set(), watchIds = new Set();
  const villageStats = new Map(); // osm_id -> {lat, lon, name, n, u, ids:[]}

  // ---------------- map ----------------
  const map = L.map("map", { preferCanvas: true, zoomControl: false, attributionControl: true });
  L.control.zoom({ position: "topright" }).addTo(map);
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 16, opacity: 0.8,
    attribution: 'Villages &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors (ODbL) | Basemap &copy; Esri, HERE, Garmin, OpenStreetMap contributors',
  }).addTo(map);
  map.setView([8.57, -10.13], 10);
  const activity = L.layerGroup().addTo(map);
  const villageMarkers = new Map();

  fetch(BASE + "/geo/gueckedou.geojson").then((r) => r.json()).then((geo) => {
    const boundary = geo.features.filter((f) => f.properties.kind === "prefecture");
    const layer = L.geoJSON(boundary, { style: { color: "#5ad8ff", weight: 1.5, opacity: 0.6, fill: true, fillOpacity: 0.03, dashArray: "4 4" }, interactive: false }).addTo(map);
    map.fitBounds(layer.getBounds(), { padding: [10, 10] });
    for (const f of geo.features) {
      if (f.properties.kind !== "village") continue;
      const [lon, lat] = f.geometry.coordinates;
      const big = ["town", "city"].includes(f.properties.place);
      L.circleMarker([lat, lon], { radius: big ? 3 : 1.4, stroke: false, fillColor: "#8aa0b4", fillOpacity: big ? 0.8 : 0.45, interactive: false }).addTo(map);
      if (big && f.properties.place === "city") L.tooltip({ permanent: true, direction: "right", className: "vlabel", offset: [6, 0] }).setLatLng([lat, lon]).setContent(f.properties.name).addTo(map);
    }
    activity.bringToFront?.();
  });

  function villageColor(s) {
    if (s.ids.some((id) => alertIds.has(id))) return C.cluster;
    if (s.ids.some((id) => records.get(id)?.live)) return C.live;
    return s.u > 0 ? C.unusual : C.normal;
  }
  function updateVillage(osm) {
    const s = villageStats.get(osm);
    const radius = 3 + Math.sqrt(s.n) * 1.7, color = villageColor(s);
    let m = villageMarkers.get(osm);
    if (!m) {
      m = L.circleMarker([s.lat, s.lon], { radius, weight: 1, color, fillColor: color, fillOpacity: 0.45 }).addTo(activity);
      villageMarkers.set(osm, m);
    }
    m.setRadius(radius);
    m.setStyle({ color, fillColor: color, opacity: color === C.normal ? 0.35 : 1, fillOpacity: color === C.normal ? 0.18 : 0.75 });
    if (color !== C.normal) m.bringToFront();
    m.bindTooltip(`<b>${esc(s.name)}</b><br>${s.n} records, ${s.u} unusual`);
  }
  function refreshVillages() { for (const osm of villageStats.keys()) updateVillage(osm); }

  function pulse(lat, lon, color, big) {
    const size = big ? 140 : 34;
    const icon = L.divIcon({ className: "", iconSize: [size, size],
      html: `<div class="pulse${big ? " big" : ""}" style="--c:${color};width:${size}px;height:${size}px"></div>` });
    const m = L.marker([lat, lon], { icon, interactive: false, keyboard: false }).addTo(map);
    setTimeout(() => map.removeLayer(m), big ? 7500 : 1500);
  }

  // ---------------- graph ----------------
  const canvas = $("graph"), ctx = canvas.getContext("2d");
  let W = 0, H = 0;
  function resize() {
    const r = canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    W = r.width; H = r.height; canvas.width = W * dpr; canvas.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    sim.force("center", d3.forceCenter(W / 2, H / 2 + 10)).force("x", d3.forceX(W / 2).strength(0.04)).force("y", d3.forceY(H / 2).strength(0.06));
    sim.alpha(0.3).restart();
  }
  const simNodes = new Map();
  let simLinks = [];
  const linkForce = d3.forceLink().id((d) => d.id).distance((l) => ({ household: 14, event: 26, village: 34 })[l.kind] || 30).strength(0.6);
  const sim = d3.forceSimulation().force("charge", d3.forceManyBody().strength(-22).distanceMax(220)).force("link", linkForce)
    .force("collide", d3.forceCollide(5)).alphaDecay(0.03).on("tick", () => {});
  window.addEventListener("resize", resize);
  const showAll = $("show-all");
  showAll.addEventListener("change", () => rebuildGraph(false));
  const visible = (r) => showAll.checked || r.unusual || r.live;

  function ensureNode(id, kind, near, animate) {
    let n = simNodes.get(id);
    if (n) return n;
    const x = near ? near.x + (Math.random() - 0.5) * 30 : W / 2 + (Math.random() - 0.5) * W * 0.6;
    const y = near ? near.y + (Math.random() - 0.5) * 30 : H / 2 + (Math.random() - 0.5) * H * 0.6;
    n = { id, kind, x, y, born: animate ? performance.now() : 0 };
    simNodes.set(id, n);
    return n;
  }
  function addToGraph(rec, recEdges, animate) {
    if (!visible(rec)) return false;
    const targets = recEdges.map((e) => simNodes.get(e.target)).filter(Boolean);
    const rn = ensureNode(rec.record_id, "record", targets[0], animate);
    for (const e of recEdges) {
      if (simLinks.some((l) => (l.source.id ?? l.source) === rec.record_id && (l.target.id ?? l.target) === e.target)) continue;
      const ent = entities.get(e.target);
      ensureNode(e.target, ent ? ent.kind : e.kind, rn, animate);
      simLinks.push({ source: rec.record_id, target: e.target, kind: e.kind });
    }
    return true;
  }
  function syncSim(alpha) {
    sim.nodes([...simNodes.values()]);
    linkForce.links(simLinks);
    sim.alpha(Math.max(sim.alpha(), alpha)).restart();
  }
  function rebuildGraph(animate) {
    simNodes.clear(); simLinks = [];
    const byRec = d3.group(edges, (e) => e.source);
    for (const id of order) addToGraph(records.get(id), byRec.get(id) || [], animate);
    syncSim(1);
  }

  const ease = (t) => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
  function nodeColor(n) {
    if (n.kind === "record") {
      const r = records.get(n.id);
      if (alertIds.has(n.id)) return C.cluster;
      if (r?.live) return C.live;
      if (r?.unusual) return C.unusual;
      return "#4d6577";
    }
    return { household: C.hh, village: C.vil, event: C.ev }[n.kind] || "#888";
  }
  function draw(now) {
    requestAnimationFrame(draw);
    try { drawFrame(now); } catch (err) { console.error("graph draw", err); }
  }
  function drawFrame(now) {
    ctx.clearRect(0, 0, W, H);
    ctx.lineWidth = 1;
    for (const l of simLinks) {
      if (typeof l.source !== "object") continue;
      const hot = alertIds.has(l.source.id);
      ctx.strokeStyle = hot ? "rgba(255,59,59,0.75)" : ({ household: "rgba(180,140,255,0.35)", event: "rgba(255,210,63,0.35)", village: "rgba(63,167,160,0.22)" })[l.kind];
      ctx.lineWidth = hot ? 1.6 : 1;
      ctx.beginPath(); ctx.moveTo(l.source.x, l.source.y); ctx.lineTo(l.target.x, l.target.y); ctx.stroke();
    }
    for (const n of simNodes.values()) {
      const age = n.born ? (now - n.born) : 1e9;
      const s = age < 700 ? Math.max(0, ease(age / 700)) : 1;
      const rec = n.kind === "record" ? records.get(n.id) : null;
      let r = n.kind === "record" ? (rec?.live ? 7 : rec?.unusual ? 4.5 : 2.5) : n.kind === "village" ? 4.5 : n.kind === "event" ? 6 : 3;
      r = Math.max(0.1, r * s);
      const color = nodeColor(n);
      ctx.fillStyle = color;
      if (rec?.live || alertIds.has(n.id)) { ctx.shadowColor = color; ctx.shadowBlur = 12; }
      ctx.beginPath();
      if (n.kind === "village") ctx.rect(n.x - r, n.y - r, 2 * r, 2 * r);
      else if (n.kind === "event") { ctx.moveTo(n.x, n.y - r); ctx.lineTo(n.x + r, n.y); ctx.lineTo(n.x, n.y + r); ctx.lineTo(n.x - r, n.y); ctx.closePath(); }
      else ctx.arc(n.x, n.y, r, 0, 2 * Math.PI);
      ctx.fill();
      ctx.shadowBlur = 0;
      if (watchIds.has(n.id)) { ctx.strokeStyle = C.ev; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(n.x, n.y, r + 3, 0, 2 * Math.PI); ctx.stroke(); ctx.lineWidth = 1; }
      const ringDur = rec?.live ? 3000 : 1200;
      if (age < ringDur) {
        const t = age / ringDur;
        ctx.strokeStyle = color; ctx.globalAlpha = 1 - t; ctx.lineWidth = rec?.live ? 3 : 1.5;
        ctx.beginPath(); ctx.arc(n.x, n.y, r + t * (rec?.live ? 60 : 22), 0, 2 * Math.PI); ctx.stroke();
        ctx.globalAlpha = 1; ctx.lineWidth = 1;
      }
      const ent = entities.get(n.id);
      const label = (n.kind === "event" && ent) ? ent.label : (rec?.live ? "LIVE " + (rec.village?.name || "") : null);
      if (label && (n.kind !== "event" || hotEntity(n.id) || simDegree(n.id) >= 2)) {
        ctx.font = rec?.live ? "bold 12px sans-serif" : "11px sans-serif";
        ctx.fillStyle = rec?.live ? C.live : "#e8d68a";
        ctx.fillText(label, n.x + r + 4, n.y + 4);
      }
    }
  }
  const hotEntity = (id) => simLinks.some((l) => (l.target.id || l.target) === id && alertIds.has(l.source.id || l.source));
  let degCache = new Map(), degAt = 0;
  function simDegree(id) {
    if (performance.now() - degAt > 500) { degCache = d3.rollup(simLinks, (v) => v.length, (l) => l.target.id || l.target); degAt = performance.now(); }
    return degCache.get(id) || 0;
  }

  // ---------------- banner, stats, card, curve ----------------
  function setAlert(a, freshlyFired) {
    alert = a;
    alertIds = new Set(a.clusters.filter((c) => c.level === "alert").flatMap((c) => c.record_ids));
    watchIds = new Set(a.clusters.filter((c) => c.level === "watch").flatMap((c) => c.record_ids));
    const b = $("banner"), top = a.clusters[0];
    b.className = "banner " + a.level;
    if (freshlyFired) { void b.offsetWidth; }
    const unusual = order.filter((id) => records.get(id).unusual).length;
    if (a.level === "alert") {
      $("banner-level").textContent = "CLUSTER ALERT";
      $("banner-text").textContent = `${top.summary}. First linked case ${fmtDate(top.first_case)}, latest ${fmtDate(top.last_case)}. Recommend district investigation.`;
    } else if (a.level === "watch") {
      $("banner-level").textContent = "WATCHING";
      $("banner-text").textContent = `${top.summary}. Alert at ${a.settings.alert_size} linked unusual cases.`;
    } else {
      $("banner-level").textContent = "MONITORING";
      $("banner-text").textContent = order.length ? `No linked cluster of unusual cases. ${order.length} records, ${unusual} unusual, none linked.` : "Waiting for records.";
    }
  }
  function setStats() {
    $("s-records").textContent = order.length;
    $("s-unusual").textContent = order.filter((id) => records.get(id).unusual).length;
    $("s-villages").textContent = villageStats.size;
    const last = order.length ? records.get(order[order.length - 1]) : null;
    $("s-date").textContent = last ? fmtDate(last.created_at) : "-";
  }
  let cardPinnedUntil = 0, cardTimer = null, pendingCard = null;
  function showCard(rec, payload) {
    if (rec.live) { cardPinnedUntil = performance.now() + 20000; renderCard(rec, payload); return; }
    if (performance.now() < cardPinnedUntil) return;
    pendingCard = [rec, payload];
    if (!cardTimer) cardTimer = setTimeout(() => { cardTimer = null; if (pendingCard && performance.now() >= cardPinnedUntil) renderCard(...pendingCard); }, 250);
  }
  function renderCard(rec, payload) {
    const p = rec.patient || {}, card = $("card");
    const pills = (xs, cls = "") => (xs || []).map((x) => `<span class="pill ${cls}">${esc(x)}</span>`).join("") || '<span class="muted">none</span>';
    const ev = (rec.events || []).map((e) => `${esc(e.type)} in ${esc(e.village || "?")} ${esc(e.date || "")}`).join("; ") || '<span class="muted">none</span>';
    card.classList.remove("empty");
    $("card-body").innerHTML = `
      <div class="row">${rec.live ? '<span class="pill live">LIVE FROM PHONE</span>' : ""}<b>${esc(rec.village?.name || "unknown village")}</b>
        <span class="muted"> · ${esc(rec.reporter_id || "")} · ${fmtDate(rec.created_at)}</span></div>
      <div class="row"><span class="k">patient</span>${esc(p.ref || "?")} · ${p.age_years ?? "?"} y · ${esc(p.sex || "?")} · ${esc(p.household_ref || "")}</div>
      <div class="row"><span class="k">symptoms</span>${pills(rec.symptoms)}</div>
      <div class="row"><span class="k">signals</span>${pills(rec.signals, "sig")}</div>
      <div class="row"><span class="k">events</span>${ev}</div>
      ${rec.live && rec.transcript ? `<div class="row muted">"${esc(rec.transcript.slice(0, 160))}"</div>` : ""}`;
    if (rec.live) {
      const ms = payload?.received_ms ? Date.now() - payload.received_ms : null;
      $("latency").textContent = ms != null && ms >= 0 && ms < 60000 ? `on screen ${(ms / 1000).toFixed(2)} s after POST` : "";
      card.classList.add("flash"); setTimeout(() => card.classList.remove("flash"), 1500);
    } else $("latency").textContent = "";
  }
  const curveSvg = d3.select("#curve");
  let curveTimer = null;
  function drawCurve() {
    curveTimer = null;
    const days = d3.rollup(order.map((id) => records.get(id)), (v) => ({ n: v.length, u: v.filter((r) => r.unusual).length, a: v.filter((r) => alertIds.has(r.record_id)).length }), (r) => (r.created_at || "").slice(0, 10));
    const keys = [...days.keys()].sort().slice(-70);
    const w = curveSvg.node().clientWidth, h = 88, bw = keys.length ? (w - 20) / keys.length : 0;
    const max = d3.max(keys, (k) => days.get(k).n) || 1;
    const y = (v) => (v / max) * (h - 16);
    const rows = curveSvg.selectAll("g.day").data(keys, (k) => k);
    rows.exit().remove();
    const g = rows.enter().append("g").attr("class", "day");
    g.append("rect").attr("class", "n").attr("fill", "#2b3d4c");
    g.append("rect").attr("class", "u").attr("fill", C.unusual);
    g.append("rect").attr("class", "a").attr("fill", C.cluster);
    const all = g.merge(rows).attr("transform", (k, i) => `translate(${10 + i * bw},0)`);
    all.select("rect.n").attr("width", Math.max(1, bw - 1)).attr("y", (k) => h - 12 - y(days.get(k).n)).attr("height", (k) => y(days.get(k).n));
    all.select("rect.u").attr("width", Math.max(1, bw - 1)).attr("y", (k) => h - 12 - y(days.get(k).u)).attr("height", (k) => y(days.get(k).u));
    all.select("rect.a").attr("width", Math.max(1, bw - 1)).attr("y", (k) => h - 12 - y(days.get(k).a)).attr("height", (k) => y(days.get(k).a));
    curveSvg.selectAll("text.ax").remove();
    if (keys.length) {
      curveSvg.append("text").attr("class", "ax").attr("x", 10).attr("y", h).attr("fill", "#7d8b99").attr("font-size", 10).text(keys[0]);
      curveSvg.append("text").attr("class", "ax").attr("x", w - 10).attr("y", h).attr("text-anchor", "end").attr("fill", "#7d8b99").attr("font-size", 10).text(keys[keys.length - 1]);
    }
  }
  const scheduleCurve = () => { if (!curveTimer) curveTimer = setTimeout(drawCurve, 300); };

  // ---------------- feed ----------------
  function ingest(rec) {
    const prev = records.get(rec.record_id);
    records.set(rec.record_id, rec);
    if (prev) {  // follow-up answer updated an existing record
      const s = rec.village && villageStats.get(rec.village.osm_id);
      if (s && rec.unusual && !prev.unusual) s.u++;
      return;
    }
    order.push(rec.record_id);
    const v = rec.village;
    if (v && typeof v.lat === "number") {
      const s = villageStats.get(v.osm_id) || { lat: v.lat, lon: v.lon, name: v.name, n: 0, u: 0, ids: [] };
      s.n++; if (rec.unusual) s.u++; s.ids.push(rec.record_id);
      villageStats.set(v.osm_id, s);
    }
  }
  function onSnapshot(snap) {
    records = new Map(); order = []; villageStats.clear(); activity.clearLayers(); villageMarkers.clear();
    entities = new Map(snap.nodes.map((n) => [n.id, n])); edges = snap.edges;
    for (const r of snap.records) ingest(r);
    setAlert(snap.alert, false); refreshVillages(); rebuildGraph(false); setStats(); drawCurve();
    if (order.length) renderCard(records.get(order[order.length - 1]));
    else { $("card-body").textContent = "No records yet."; $("latency").textContent = ""; }
  }
  function onRecord(p) {
    const rec = p.record;
    for (const n of p.nodes) entities.set(n.id, n);
    edges.push(...p.edges);
    ingest(rec);
    const prevAlert = alertIds;
    setAlert(p.alert, false);
    if (addToGraph(rec, p.edges, true)) syncSim(rec.live ? 0.6 : 0.25);
    const v = rec.village;
    if (v && typeof v.lat === "number") {
      updateVillage(v.osm_id);
      pulse(v.lat, v.lon, rec.live ? C.live : alertIds.has(rec.record_id) ? C.cluster : rec.unusual ? C.unusual : C.normal, rec.live);
      if (rec.live) {
        if (!map.getBounds().pad(-0.1).contains([v.lat, v.lon])) map.panTo([v.lat, v.lon]);
        const t = L.tooltip({ permanent: true, direction: "top", className: "vlabel", offset: [0, -10] }).setLatLng([v.lat, v.lon]).setContent("LIVE: " + esc(v.name)).addTo(map);
        setTimeout(() => map.removeLayer(t), 12000);
      }
    }
    if ([...alertIds].some((id) => !prevAlert.has(id)) || rec.live) refreshVillages();
    setStats(); showCard(rec, p); scheduleCurve();
  }
  function onAlert(cluster) {
    const b = $("banner"); b.classList.remove("alert"); void b.offsetWidth; b.classList.add("alert");
    for (const id of cluster.record_ids) { const r = records.get(id); const s = r && villageStats.get(r.village?.osm_id); if (s) pulse(s.lat, s.lon, C.cluster, true); }
    refreshVillages();
  }
  function connect() {
    const es = new EventSource(BASE + "/feed");
    es.onopen = () => $("conn").classList.add("on");
    es.onerror = () => $("conn").classList.remove("on");
    es.addEventListener("snapshot", (e) => onSnapshot(JSON.parse(e.data)));
    es.addEventListener("record", (e) => onRecord(JSON.parse(e.data)));
    es.addEventListener("alert", (e) => onAlert(JSON.parse(e.data)));
  }

  function fmtDate(s) { if (!s) return "-"; const d = new Date(s); return isNaN(d) ? s : d.toLocaleDateString("en-GB", { day: "numeric", month: "short" }); }
  function esc(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]); }

  resize();
  requestAnimationFrame(draw);
  connect();
})();
