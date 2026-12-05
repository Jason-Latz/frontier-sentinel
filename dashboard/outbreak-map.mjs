import { spiralOffset } from "./outbreak-model.mjs";

const COLORS = {
  case: "#73edca", unusual: "#ffac63", alert: "#ff5767",
  event: "#ffd88a", household: "#c7a4ff", travel: "#65d5ff", nearby: "#a2b5a9",
};
const KEY_PLACES = new Set(["guéckédou", "méliandou", "guélo", "tékoulo"]);
const arc = (ctx, x, y, r) => { ctx.moveTo(x + r, y); ctx.arc(x, y, r, 0, 2 * Math.PI); };
const zoomTransform = (el, offset, scale) => L.DomUtil.setTransform(el, offset, scale);

export function createOutbreakMap(onSelect) {
  const map = L.map("map", { zoomControl: false, attributionControl: true, minZoom: 7, maxZoom: 16 });
  map.attributionControl.setPrefix(false);
  map.attributionControl.addAttribution('Data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL)');
  L.control.zoom({ position: "topright" }).addTo(map);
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
  let projected = new Map(), lines = new Map(), centers = [];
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
      ctx.fillStyle = district ? "#102829" : "#132e2e";
      ctx.fill("evenodd");
      ctx.strokeStyle = district ? "#47726a" : "#335b55";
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
    ctx.strokeStyle = "#a1cdc314"; ctx.lineWidth = 1; ctx.stroke();
    const labels = [];
    ctx.beginPath();
    for (const { properties, geometry } of places) {
      const [lon, lat] = geometry.coordinates, { x, y } = point(lat, lon);
      if (x < -10 || x > width + 10 || y < -10 || y > height + 10) continue;
      const key = KEY_PLACES.has(properties.name.toLowerCase());
      const major = properties.place === "city" || properties.place === "town";
      arc(ctx, x, y, key ? 2.8 : major ? 2.2 : 1.25);
      if (key || (major && zoom >= 10) || (properties.place === "village" && zoom >= 12) || zoom >= 14) {
        labels.push({ x, y, label: properties.name, rank: key ? 2 : major ? 1 : 0 });
      }
    }
    ctx.fillStyle = "#65968b"; ctx.fill();
    const occupied = [];
    for (const { x, y, label, rank } of labels.sort((a, b) => b.rank - a.rank)) {
      ctx.font = rank === 2 ? "600 13px system-ui" : "11px system-ui";
      const w = ctx.measureText(label).width;
      const rect = [x + 5, y - 10, x + 11 + w, y + 4];
      if (occupied.some(([l, t, r, b]) => rect[0] < r && rect[2] > l && rect[1] < b && rect[3] > t)) continue;
      occupied.push(rect);
      ctx.strokeStyle = "#092022"; ctx.lineWidth = 3; ctx.strokeText(label, x + 7, y + 2);
      ctx.fillStyle = rank === 2 ? "#c4e7d9" : "#a3c3b9"; ctx.fillText(label, x + 7, y + 2);
    }
  }

  function projectCases() {
    projected = new Map();
    const villageCounts = new Map();
    for (const record of model.records) {
      const v = record.village;
      if (!Number.isFinite(v?.lat) || !Number.isFinite(v?.lon)) continue;
      const key = v.osm_id || `${v.lat},${v.lon}`;
      const index = villageCounts.get(key) || 0;
      villageCounts.set(key, index + 1);
      const [dx, dy] = spiralOffset(index), base = point(v.lat, v.lon);
      const kind = alertIds.has(record.record_id) ? "alert" : record.unusual ? "unusual" : "case";
      projected.set(record.record_id, { x: base.x + dx, y: base.y + dy, kind, record });
    }
    lines = new Map();
    const curve = { event: .22, household: -.24, travel: .39, nearby: -.13 };
    for (const { a, b, kind } of model.links) {
      const first = projected.get(a), last = projected.get(b);
      if (!first || !last) continue;
      const from = a < b ? first : last, to = a < b ? last : first;
      const dx = to.x - from.x, dy = to.y - from.y, length = Math.hypot(dx, dy);
      if (!length) continue;
      const bend = Math.sign(curve[kind]) * Math.min(100, Math.max(7, length * Math.abs(curve[kind])));
      if (!lines.has(kind)) lines.set(kind, new Path2D());
      const path = lines.get(kind);
      path.moveTo(from.x, from.y);
      path.quadraticCurveTo((from.x + to.x) / 2 - dy * bend / length, (from.y + to.y) / 2 + dx * bend / length, to.x, to.y);
    }
    centers = model.clusters.filter((cluster) => cluster.level === "alert").flatMap((cluster) => {
      const pts = cluster.record_ids.map((id) => projected.get(id)).filter(Boolean);
      if (!pts.length) return [];
      const x = pts.reduce((sum, p) => sum + p.x, 0) / pts.length;
      const y = pts.reduce((sum, p) => sum + p.y, 0) / pts.length;
      return [{ id: cluster.id, x, y, r: Math.min(110, Math.max(30, ...pts.map((p) => Math.hypot(p.x - x, p.y - y) + 14))) }];
    });
  }

  function drawCases(now, motion) {
    const { ctx } = cases;
    ctx.clearRect(0, 0, width, height);
    for (const { id, x, y, r } of centers) {
      if (x + r + 60 < 0 || x - r - 60 > width || y + r + 60 < 0 || y - r - 60 > height) continue;
      const glow = ctx.createRadialGradient(x, y, 0, x, y, r);
      glow.addColorStop(0, "#ff42553b"); glow.addColorStop(1, "#ff425500");
      circular(ctx, x, y, r, glow);
      ctx.beginPath(); arc(ctx, x, y, r * .56); ctx.strokeStyle = "#ff576751"; ctx.lineWidth = 1; ctx.stroke();
      const started = rings.get(id);
      if (motion && started === undefined) continue;
      for (let i = 0; motion && i < 3; i++) {
        const progress = (now - started - i * 320) / 1600;
        if (progress < 0 || progress >= 1) continue;
        ctx.beginPath(); arc(ctx, x, y, 13 + progress * (r + 50));
        ctx.strokeStyle = COLORS.alert; ctx.globalAlpha = (1 - progress) * .85; ctx.lineWidth = 2; ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
    for (const [kind, path] of lines) {
      ctx.strokeStyle = COLORS[kind]; ctx.globalAlpha = kind === "nearby" ? .22 : .44;
      ctx.lineWidth = kind === "nearby" ? 1 : 1.35; ctx.stroke(path);
      if (motion) {
        ctx.setLineDash([4, 17]); ctx.lineDashOffset = -now / 26; ctx.globalAlpha *= 1.8; ctx.stroke(path); ctx.setLineDash([]);
      }
    }
    for (const kind of ["case", "unusual", "alert"]) {
      ctx.beginPath();
      ctx.globalAlpha = kind === "case" ? .72 : 1;
      for (const { x, y, kind: type } of projected.values()) {
        if (kind === type && x > -5 && y > -5 && x < width + 5 && y < height + 5) arc(ctx, x, y, kind === "case" ? 2.65 : 4.45);
      }
      ctx.fillStyle = COLORS[kind]; ctx.fill();
    }
    ctx.globalAlpha = 1;
    for (const [id, started] of pulses) {
      const progress = (now - started) / 1550, p = projected.get(id);
      if (!motion || progress >= 1 || !p) { pulses.delete(id); continue; }
      ctx.beginPath(); arc(ctx, p.x, p.y, 4 + progress * 24);
      ctx.strokeStyle = COLORS[p.kind]; ctx.globalAlpha = 1 - Math.max(0, progress); ctx.lineWidth = 1.5; ctx.stroke();
    }
    ctx.globalAlpha = 1;
    for (const id of new Set([hover, selection])) {
      const p = projected.get(id);
      if (!p) continue;
      ctx.beginPath(); arc(ctx, p.x, p.y, id === selection ? 9 : 7.5);
      ctx.strokeStyle = "#e4fff4"; ctx.lineWidth = 1.2; ctx.stroke();
    }
  }

  function draw(now) {
    pending = 0;
    if (!ready || zooming) return;
    if (redraw) { resizeLayers(); drawGeography(); redraw = false; }
    if (dirty) { projectCases(); dirty = false; }
    drawCases(now, !reduceMotion.matches);
    for (const [id, started] of rings) if (now - started > 2300 || reduceMotion.matches) rings.delete(id);
    if (!reduceMotion.matches && (pulses.size || rings.size || lines.size)) requestDraw();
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
    update(next) {
      model = next;
      alertIds = new Set(next.clusters.filter((cluster) => cluster.level === "alert").flatMap((cluster) => cluster.record_ids));
      requestDraw({ project: true });
    },
    animate(ids, clusters, reset = false) {
      if (reset) { pulses = new Map(); rings = new Map(); }
      const now = performance.now();
      if (!reduceMotion.matches) {
        for (const id of ids) pulses.set(id, now);
        for (const cluster of clusters) rings.set(cluster.id, now);
      }
      requestDraw();
    },
    select(id, jump = false) {
      selection = id;
      if (jump) {
        const record = model.records.find((r) => r.record_id === id);
        const v = record?.village;
        if (Number.isFinite(v?.lat) && Number.isFinite(v?.lon)) {
          const target = map.project([v.lat, v.lon]).add([Math.min(width * .18, 185), 0]);
          map.panTo(map.unproject(target), { animate: !reduceMotion.matches });
        }
      }
      requestDraw();
    },
  };
}
