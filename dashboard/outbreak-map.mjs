import { placeKey, spiralOffset } from "./outbreak-model.mjs";

const COLORS = {
  case: "#30b0c7", unusual: "#117c91", alert: "#ff2d55",
  event: "#088da4", household: "#467486", travel: "#56aabc", nearby: "#87969c",
};
const KEY_PLACES = new Set(["guéckédou", "méliandou", "guélo", "tékoulo"]);
const arc = (ctx, x, y, r) => { ctx.moveTo(x + r, y); ctx.arc(x, y, r, 0, 2 * Math.PI); };
const zoomTransform = (el, offset, scale) => L.DomUtil.setTransform(el, offset, scale);
const DROP_MS = 240, PULSE_MS = 1200, LINK_MS = 820, RING_MS = 2150, RING_DELAY_MS = 350;
const linkKey = ({ a, b, kind }) => JSON.stringify([a < b ? a : b, a < b ? b : a, kind]);
const easeOut = (t) => 1 - (1 - t) ** 3;
const mix = (a, b, t) => a + (b - a) * t;

export function traceLink(path, { from, control, to }, t = 1) {
  const cx = mix(from.x, control.x, t), cy = mix(from.y, control.y, t);
  path.moveTo(from.x, from.y);
  path.quadraticCurveTo(cx, cy, mix(cx, mix(control.x, to.x, t), t), mix(cy, mix(control.y, to.y, t), t));
}

export function createOutbreakMap(onSelect) {
  const map = L.map("map", { zoomControl: false, attributionControl: true, minZoom: 7, maxZoom: 16, zoomSnap: 0, zoomDelta: .5, wheelPxPerZoomLevel: 25, wheelDebounceTime: 10 });
  map.attributionControl.setPrefix(false);
  map.attributionControl.addAttribution('Data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL)');
  L.control.zoom({ position: "bottomright" }).addTo(map);
  map.setView([8.57, -10.13], 10);
  const pane = map.createPane("cartography");
  pane.style.zIndex = 250;
  const layers = ["geography", "cases"].map((name) => {
    const canvas = L.DomUtil.create("canvas", "map-canvas leaflet-zoom-animated", pane);
    canvas.dataset.layer = name;
    canvas.setAttribute("aria-hidden", "true");
    return { canvas, ctx: canvas.getContext("2d") };
  });
  const [basemap, cases] = layers;
  const tooltip = document.createElement("div");
  tooltip.className = "case-tooltip";
  tooltip.hidden = true;
  document.body.append(tooltip);
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
  let features = [], places = [], model = { records: [], links: [], clusters: [] };
  let rings = new Map(), pulses = new Map(), alertIds = new Set();
  let projected = new Map(), lines = new Map(), drawingLinks = [], centers = [];
  let linkKeys = new Set(), linkStarts = new Map();
  let ready = false, dirty = true, redraw = true, pending = 0, zooming = false, anchor;
  let hover = null, selection = null, width = 0, height = 0, resolution = 0;

  const requestDraw = ({ project = false, base = false } = {}) => {
    dirty ||= project;
    redraw ||= base;
    if (!pending) pending = requestAnimationFrame(draw);
  };
  const point = (lat, lon) => map.latLngToContainerPoint([lat, lon]);
  const circular = (ctx, x, y, radius, color) => {
    ctx.beginPath(); arc(ctx, x, y, radius); ctx.fillStyle = color; ctx.fill();
  };

  function resizeLayers() {
    const size = map.getSize(), dpr = Math.min(devicePixelRatio || 1, 2);
    const position = map.containerPointToLayerPoint([0, 0]);
    anchor = map.containerPointToLatLng([0, 0]);
    for (const { canvas, ctx } of layers) {
      if (width !== size.x || height !== size.y || resolution !== dpr) {
        canvas.width = Math.round(size.x * dpr);
        canvas.height = Math.round(size.y * dpr);
        canvas.style.width = size.x + "px";
        canvas.style.height = size.y + "px";
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      }
      L.DomUtil.setPosition(canvas, position);
    }
    width = size.x;
    height = size.y;
    resolution = dpr;
  }

  function drawGeography() {
    const { ctx } = basemap;
    ctx.clearRect(0, 0, width, height);
    for (const { properties, geometry } of features) {
      ctx.beginPath();
      const polygons = geometry.type === "MultiPolygon" ? geometry.coordinates : [geometry.coordinates];
      for (const polygon of polygons) {
        for (const ring of polygon) {
          ring.forEach(([lon, lat], i) => {
            const p = point(lat, lon);
            if (i) ctx.lineTo(p.x, p.y);
            else ctx.moveTo(p.x, p.y);
          });
          ctx.closePath();
        }
      }
      const district = properties.kind === "prefecture";
      ctx.fillStyle = district ? "#e2ebe6" : "#d9e7df";
      ctx.fill("evenodd");
      ctx.strokeStyle = district ? "#9fb8ae" : "#b2c7bd";
      ctx.lineWidth = district ? 1.3 : .8;
      ctx.stroke();
    }
    const bounds = map.getBounds(), zoom = map.getZoom();
    const grid = zoom < 11 ? .1 : zoom < 13 ? .05 : .025;
    ctx.beginPath();
    for (let lon = Math.ceil(bounds.getWest() / grid) * grid; lon < bounds.getEast(); lon += grid) {
      const x = point(0, lon).x;
      ctx.moveTo(x + .5, 0); ctx.lineTo(x + .5, height);
    }
    for (let lat = Math.ceil(bounds.getSouth() / grid) * grid; lat < bounds.getNorth(); lat += grid) {
      const y = point(lat, 0).y;
      ctx.moveTo(0, y + .5); ctx.lineTo(width, y + .5);
    }
    ctx.strokeStyle = "#617e8611"; ctx.lineWidth = 1; ctx.stroke();
    const labels = [];
    ctx.beginPath();
    for (const { properties, geometry } of places) {
      const [lon, lat] = geometry.coordinates, { x, y } = point(lat, lon);
      if (x < -10 || x > width + 10 || y < -10 || y > height + 10) continue;
      const key = KEY_PLACES.has(properties.name.toLowerCase());
      const major = properties.place === "city" || properties.place === "town";
      arc(ctx, x, y, key ? 2.5 : major ? 2 : 1);
      if (key || (major && zoom >= 10) || (properties.place === "village" && zoom >= 12) || zoom >= 14) {
        labels.push({ x, y, label: properties.name, rank: key ? 2 : major ? 1 : 0 });
      }
    }
    ctx.fillStyle = "#82988f96"; ctx.fill();
    const occupied = [];
    for (const { x, y, label, rank } of labels.sort((a, b) => b.rank - a.rank)) {
      ctx.font = rank === 2 ? "600 13px system-ui" : "11px system-ui";
      const w = ctx.measureText(label).width;
      const rect = [x + 5, y - 10, x + 11 + w, y + 4];
      if (occupied.some(([l, t, r, b]) => rect[0] < r && rect[2] > l && rect[1] < b && rect[3] > t)) continue;
      occupied.push(rect);
      ctx.strokeStyle = "#f6f9f7"; ctx.lineWidth = 3; ctx.lineJoin = "round"; ctx.strokeText(label, x + 7, y + 2);
      ctx.fillStyle = rank === 2 ? "#334f4a" : "#586e66"; ctx.fillText(label, x + 7, y + 2);
    }
  }

  function projectCases() {
    projected = new Map();
    const villageCounts = new Map();
    for (const record of model.records) {
      const v = record.village;
      if (!Number.isFinite(v?.lat) || !Number.isFinite(v?.lon)) continue;
      const key = placeKey(v);
      const index = villageCounts.get(key) || 0;
      villageCounts.set(key, index + 1);
      const [dx, dy] = spiralOffset(index), base = point(v.lat, v.lon);
      const kind = alertIds.has(record.record_id) ? "alert" : record.unusual ? "unusual" : "case";
      projected.set(record.record_id, { x: base.x + dx, y: base.y + dy, kind, record });
    }
    lines = new Map();
    drawingLinks = [];
    const curve = { event: .22, household: -.24, travel: .39, nearby: -.13 };
    for (const link of model.links) {
      const { a, b, kind } = link;
      const first = projected.get(a), last = projected.get(b);
      if (!first || !last) continue;
      const from = a < b ? first : last, to = a < b ? last : first;
      const dx = to.x - from.x, dy = to.y - from.y, length = Math.hypot(dx, dy);
      if (!length) continue;
      const ratio = curve[kind] ?? curve.nearby;
      const bend = Math.sign(ratio) * Math.min(100, Math.max(7, length * Math.abs(ratio)));
      const control = { x: (from.x + to.x) / 2 - dy * bend / length, y: (from.y + to.y) / 2 + dx * bend / length };
      const animation = linkStarts.get(linkKey(link));
      if (animation) {
        const reverse = animation.arrivals.has(from.record.record_id) && !animation.arrivals.has(to.record.record_id);
        drawingLinks.push({ from: reverse ? to : from, to: reverse ? from : to, control, kind, start: animation.start });
      } else {
        if (!lines.has(kind)) lines.set(kind, new Path2D());
        traceLink(lines.get(kind), { from, control, to });
      }
    }
    centers = model.clusters.filter((cluster) => cluster.level === "alert").flatMap((cluster) => {
      const pts = cluster.record_ids.map((id) => projected.get(id)).filter(Boolean);
      if (!pts.length) return [];
      const x = pts.reduce((sum, p) => sum + p.x, 0) / pts.length;
      const y = pts.reduce((sum, p) => sum + p.y, 0) / pts.length;
      return [{ id: cluster.id, x, y, r: Math.min(110, Math.max(30, ...pts.map((p) => Math.hypot(p.x - x, p.y - y) + 14))) }];
    });
  }

  function drawCases(now) {
    const { ctx } = cases;
    ctx.clearRect(0, 0, width, height);
    for (const { id, x, y, r } of centers) {
      if (x + r + 60 < 0 || x - r - 60 > width || y + r + 60 < 0 || y - r - 60 > height) continue;
      const glow = ctx.createRadialGradient(x, y, 0, x, y, r);
      glow.addColorStop(0, "#ff2d5554"); glow.addColorStop(.55, "#ff2d552e"); glow.addColorStop(1, "#ff2d5500");
      circular(ctx, x, y, r, glow);
      ctx.beginPath(); arc(ctx, x, y, r * .68); ctx.strokeStyle = "#ff2d5552"; ctx.lineWidth = 1; ctx.stroke();
      const started = rings.get(id);
      if (started === undefined) continue;
      for (let i = 0; i < 2; i++) {
        const progress = (now - started - i * RING_DELAY_MS) / (RING_MS - RING_DELAY_MS);
        if (progress < 0 || progress >= 1) continue;
        ctx.beginPath(); arc(ctx, x, y, 14 + (1 - (1 - progress) ** 2) * (r + 50));
        ctx.strokeStyle = COLORS.alert; ctx.globalAlpha = (1 - progress) ** 1.25 * .56; ctx.lineWidth = 1.75; ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
    for (const [kind, path] of lines) {
      ctx.strokeStyle = COLORS[kind] || COLORS.nearby; ctx.globalAlpha = kind === "nearby" ? .30 : .52;
      ctx.lineWidth = kind === "nearby" ? 1 : 1.4; ctx.stroke(path);
    }
    ctx.lineCap = "round";
    for (const link of drawingLinks) {
      const progress = (now - link.start) / LINK_MS;
      if (progress <= 0) continue;
      ctx.beginPath();
      traceLink(ctx, link, easeOut(Math.min(1, progress)));
      ctx.strokeStyle = COLORS[link.kind] || COLORS.nearby;
      ctx.globalAlpha = mix(.9, link.kind === "nearby" ? .30 : .52, progress);
      ctx.lineWidth = mix(2, link.kind === "nearby" ? 1 : 1.4, progress);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    for (const [kind, size] of [["case", 3], ["unusual", 4.4], ["alert", 4.8]]) {
      ctx.beginPath();
      for (const [id, { x, y, kind: type }] of projected) {
        if (kind !== type || x < -8 || y < -8 || x > width + 8 || y > height + 28) continue;
        const start = pulses.get(id);
        const drop = start === undefined ? 1 : easeOut(Math.max(0, Math.min(1, (now - start) / DROP_MS)));
        arc(ctx, x, y - (1 - drop) * 22, size * mix(.6, 1, drop));
      }
      ctx.fillStyle = COLORS[kind]; ctx.fill();
      ctx.strokeStyle = "#fff"; ctx.lineWidth = kind === "case" ? .8 : 1.25; ctx.stroke();
    }
    for (const [id, started] of pulses) {
      const progress = (now - started - DROP_MS / 2) / PULSE_MS, p = projected.get(id);
      if (!p || progress < 0 || progress >= 1) continue;
      const r = 5 + (1 - (1 - progress) ** 2) * 27;
      ctx.globalAlpha = (1 - progress) * .15;
      circular(ctx, p.x, p.y, r, COLORS[p.kind]);
      ctx.beginPath(); arc(ctx, p.x, p.y, r);
      ctx.strokeStyle = COLORS[p.kind]; ctx.globalAlpha = (1 - progress) * .72; ctx.lineWidth = 1.5; ctx.stroke();
    }
    ctx.globalAlpha = 1;
    for (const id of new Set([hover, selection])) {
      const p = projected.get(id), start = pulses.get(id);
      if (!p) continue;
      if (start !== undefined && now - start < DROP_MS) continue;
      ctx.beginPath(); arc(ctx, p.x, p.y, id === selection ? 9 : 7.5);
      ctx.strokeStyle = COLORS[p.kind]; ctx.lineWidth = 1.35; ctx.stroke();
    }
  }

  function draw(now) {
    pending = 0;
    if (!ready || zooming) return;
    if (redraw) { resizeLayers(); drawGeography(); redraw = false; }
    for (const [id, start] of pulses) if (now - start >= DROP_MS / 2 + PULSE_MS) pulses.delete(id);
    for (const [id, start] of rings) if (now - start >= RING_MS) rings.delete(id);
    for (const [key, { start }] of linkStarts) {
      if (now - start < LINK_MS) continue;
      linkStarts.delete(key);
      dirty = true;
    }
    if (dirty) { projectCases(); dirty = false; }
    drawCases(now);
    if (pulses.size || rings.size || linkStarts.size) requestDraw();
  }

  function nearest(position) {
    let best = null, min = 9 * 9;
    for (const [id, p] of projected) {
      const d = (p.x - position.x) ** 2 + (p.y - position.y) ** 2;
      if (d < min) { min = d; best = id; }
    }
    return best;
  }

  function clearHover() {
    hover = null; tooltip.hidden = true; map.getContainer().style.cursor = ""; requestDraw();
  }

  map.on("mousemove", ({ containerPoint, originalEvent }) => {
    if (zooming) return;
    const id = nearest(containerPoint);
    if (id !== hover) { hover = id; requestDraw(); }
    if (!id) { clearHover(); return; }
    tooltip.textContent = projected.get(id).record.village?.name || "Case report";
    tooltip.style.left = Math.min(innerWidth - tooltip.offsetWidth - 8, originalEvent.clientX + 12) + "px";
    tooltip.style.top = (originalEvent.clientY + 12) + "px";
    tooltip.hidden = false;
    map.getContainer().style.cursor = "pointer";
  });
  map.on("mouseout movestart", clearHover);
  map.on("click", ({ containerPoint }) => {
    const id = nearest(containerPoint);
    if (id) onSelect(id);
  });
  map.on("move resize", () => requestDraw({ project: true, base: true }));
  map.on("zoomanim", ({ zoom, center }) => {
    if (!anchor) return;
    zooming = true;
    const offset = map._latLngToNewLayerPoint(anchor, zoom, center);
    for (const { canvas } of layers) zoomTransform(canvas, offset, map.getZoomScale(zoom));
  });
  map.on("zoomend", () => {
    zooming = false; requestDraw({ project: true, base: true });
  });
  reduceMotion.addEventListener("change", () => {
    if (reduceMotion.matches) {
      pulses.clear();
      rings.clear();
      linkStarts.clear();
      requestDraw({ project: true });
    }
  });
  ready = true;
  requestDraw();

  return {
    geography(geo) {
      features = geo.features.filter((f) => f.properties.kind !== "village");
      places = geo.features.filter((f) => f.properties.kind === "village");
      const boundary = features.find((f) => f.properties.kind === "prefecture");
      if (boundary) map.fitBounds(L.geoJSON(boundary).getBounds(), { paddingTopLeft: [74, 50], paddingBottomRight: [74, 100], animate: false });
      requestDraw({ project: true, base: true });
    },
    update(next, { arrivals, alerts, reset }) {
      const now = performance.now();
      const arrived = new Set(arrivals);
      const nextKeys = new Set(next.links.map(linkKey));
      if (reset) {
        pulses.clear();
        rings.clear();
        linkStarts.clear();
      } else if (!reduceMotion.matches) {
        for (const [key] of linkStarts) if (!nextKeys.has(key)) linkStarts.delete(key);
        for (const key of nextKeys) if (!linkKeys.has(key)) linkStarts.set(key, { arrivals: arrived, start: now + DROP_MS / 2 });
        for (const id of arrivals) {
          const record = next.records.find((r) => r.record_id === id);
          if (Number.isFinite(record?.village?.lat) && Number.isFinite(record?.village?.lon)) pulses.set(id, now);
        }
        for (const cluster of alerts) rings.set(cluster.id, now);
      }
      linkKeys = nextKeys;
      model = next;
      alertIds = new Set(next.clusters.filter((cluster) => cluster.level === "alert").flatMap((cluster) => cluster.record_ids));
      requestDraw({ project: true });
    },
    select(id, jump = false) {
      selection = id;
      if (jump) {
        const record = model.records.find((r) => r.record_id === id);
        const v = record?.village;
        if (Number.isFinite(v?.lat) && Number.isFinite(v?.lon)) {
          const drawer = document.getElementById("inspector");
          const narrow = matchMedia("(max-width: 899px)").matches;
          map.panInside([v.lat, v.lon], {
            paddingTopLeft: L.point(narrow ? 34 : 64, narrow ? 90 : 100),
            paddingBottomRight: L.point(narrow ? 34 : drawer.offsetWidth + 120, narrow ? drawer.offsetHeight + 50 : 145),
            animate: !reduceMotion.matches,
          });
        }
      }
      requestDraw();
    },
  };
}
