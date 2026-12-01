/* Map components. GeoMap = real map (Leaflet + OSM/CARTO tiles). NetMap = schematic SVG fallback. */
const Color = {
  // neutral -> ochre -> brick -> dark red (infection); pale -> deep blue (vaccination)
  heat(t) {
    t = Math.max(0, Math.min(1, t));
    const st = [[0, [222, 228, 233]], [0.25, [240, 205, 140]], [0.5, [224, 144, 62]], [0.75, [190, 72, 44]], [1, [112, 28, 28]]];
    for (let i = 1; i < st.length; i++) if (t <= st[i][0]) {
      const [a, ca] = st[i - 1], [b, cb] = st[i], k = (t - a) / (b - a);
      return `rgb(${ca.map((c, j) => Math.round(c + (cb[j] - c) * k)).join(",")})`;
    }
    return "rgb(112,28,28)";
  },
  vax(t) {
    t = Math.max(0, Math.min(1, t));
    const a = [219, 230, 243], b = [28, 78, 140];
    return `rgb(${a.map((c, j) => Math.round(c + (b[j] - c) * t)).join(",")})`;
  },
  ramp: {
    heat: "linear-gradient(90deg,rgb(222,228,233),rgb(240,205,140),rgb(224,144,62),rgb(190,72,44),rgb(112,28,28))",
    vax: "linear-gradient(90deg,rgb(219,230,243),rgb(28,78,140))",
  },
};

const MapReg = {};
function makeMap(host, opts, key) {
  if (MapReg[key] && MapReg[key].destroy) MapReg[key].destroy();
  host.innerHTML = "";
  const m = (opts.net.geo && window.L) ? new GeoMap(host, opts) : new NetMap(host, opts);
  MapReg[key] = m;
  return m.set(opts.net);
}

class GeoMap {
  constructor(host, opts) { this.host = host; this.opts = opts; host.classList.add("mapwrap"); host.innerHTML = `<div class="leaf" style="height:${opts.height || 460}px"></div>`; }
  destroy() { if (this.ro) this.ro.disconnect(); if (this.map) this.map.remove(); this.map = null; }
  set(net) {
    this.net = net;
    const L = window.L, el = this.host.querySelector(".leaf");
    this.map = L.map(el, { zoomControl: true, scrollWheelZoom: false, zoomSnap: 0.25 });
    const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors", maxZoom: 14 }).addTo(this.map);
    // offline fallback: if tiles keep failing and none has loaded, drop them and keep the
    // districts and roads on a plain background instead of a grey grid of broken images
    let loaded = 0, failed = 0;
    tiles.on("tileload", () => { loaded++; });
    tiles.on("tileerror", () => {
      if (++failed >= 4 && !loaded && this.map && this.map.hasLayer(tiles)) {
        this.map.removeLayer(tiles);
        el.classList.add("offline");
        const note = document.createElement("div"); note.className = "offline-note";
        note.textContent = "Map tiles unavailable (offline?). Showing areas and roads without the background map.";
        this.host.appendChild(note);
      }
    });
    this.maxPop = Math.max(...net.areas.map(a => a.population));
    this.byId = Object.fromEntries(net.areas.map(a => [a.id, a]));
    const ll = a => [a.y, a.x], small = net.areas.length <= 26;
    this.radius = a => 6 + Math.sqrt(a.population / this.maxPop) * (small ? 17 : 11);
    this.lines = net.roads.map(r =>
      L.polyline([ll(this.byId[r.u]), ll(this.byId[r.v])], { color: "#7b8696", weight: 1 + r.capacity / 50, opacity: .7, interactive: false }).addTo(this.map));
    this.rings = {}; this.dots = {};
    net.areas.forEach(a => {
      this.rings[a.id] = L.circleMarker(ll(a), { radius: this.radius(a) + 4, color: "#1f4e8c", weight: 0, fill: false, interactive: false }).addTo(this.map);
      const d = L.circleMarker(ll(a), { radius: this.radius(a), color: "#fff", weight: 1.5, fillColor: "#dee4e9", fillOpacity: .92 }).addTo(this.map);
      d.bindTooltip(() => this.tipHTML(a), { sticky: true, direction: "top", opacity: 1 });
      d.on("click", () => this.opts.onClick && this.opts.onClick(a.id));
      this.dots[a.id] = d;
      if (small || a.population > this.maxPop * 0.25) L.marker(ll(a), { interactive: false, icon: L.divIcon({ className: "lbl", html: `<span>${this.short(a)}</span>`, iconSize: [0, 0] }) }).addTo(this.map);
    });
    const bounds = L.latLngBounds(net.areas.map(ll));
    this.map.fitBounds(bounds, { padding: [36, 36] });
    const refit = () => { if (this.map && !this.touched) { this.map.invalidateSize(); this.map.fitBounds(bounds, { padding: [36, 36], animate: false }); } };
    this.map.on("dragstart zoomstart", () => { if (this.userMoved) this.touched = true; });
    this.map.on("mousedown wheel touchstart", () => { this.userMoved = true; });
    this.ro = new ResizeObserver(refit); this.ro.observe(el);
    setTimeout(refit, 80);
    return this;
  }
  short(a) { const n = a.name.replace(/\s*\(.*\)/, ""); return n.length > 15 ? n.slice(0, 14) + "…" : n; }
  tipHTML(a) { const rows = this.tipRows ? this.tipRows(a) : []; return `<b>${a.name}</b>` + rows.map(([k, v]) => `<div><span>${k}</span><span>${v}</span></div>`).join(""); }
  paint({ fill, ring, tipRows, edge, marks }) {
    this.tipRows = tipRows; const m = marks || {};
    for (const a of this.net.areas) {
      const d = this.dots[a.id], seed = m.seed && m.seed.has(a.id), depot = m.depot && m.depot.has(a.id);
      d.setStyle({ fillColor: fill(a), color: seed ? "#111" : depot ? "#1f4e8c" : "#fff", weight: seed ? 3.5 : depot ? 3 : 1.5 });
      const f = ring ? Math.min(1, ring(a)) : 0;
      this.rings[a.id].setStyle({ weight: f < 0.004 ? 0 : 1 + 5 * f, opacity: .85, color: "#1f4e8c" });
    }
    this.net.roads.forEach((r, i) => {
      const st = edge ? edge(r, i) : {}, l = this.lines[i];
      l.setStyle({ color: st.color || "#7b8696", weight: st.width || 1 + r.capacity / 50, opacity: st.opacity ?? .7, dashArray: st.dash || null });
      const el = l.getElement(); if (el) el.classList.toggle("flow", !!st.flow);
    });
  }
  addLegend(kind, lo, hi, keys) {
    this.host.querySelectorAll(".legend,.keybox").forEach(x => x.remove());
    const d = document.createElement("div"); d.className = "legend";
    d.innerHTML = `<span>${lo}</span><div class="ramp" style="background:${Color.ramp[kind]}"></div><span>${hi}</span>`;
    this.host.appendChild(d);
    if (keys) { const k = document.createElement("div"); k.className = "keybox"; k.innerHTML = keys; this.host.appendChild(k); }
  }
}

class NetMap {
  constructor(host, opts) { this.host = host; this.opts = opts; host.classList.add("mapwrap"); host.innerHTML = `<svg class="schem"></svg><div class="tip"></div>`;
    this.svg = host.querySelector("svg"); this.tip = host.querySelector(".tip"); this.H = opts.height || 460; }
  destroy() {}
  set(net) {
    this.net = net;
    const xs = net.areas.map(a => a.x), ys = net.areas.map(a => a.y);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const W = Math.max(520, this.host.clientWidth || 800), H = this.H, pad = 50;
    const sc = Math.min((W - 2 * pad) / Math.max(x1 - x0, 1e-9), (H - 2 * pad) / Math.max(y1 - y0, 1e-9));
    const ox = (W - (x1 - x0) * sc) / 2, oy = (H - (y1 - y0) * sc) / 2;
    this.pos = {}; net.areas.forEach(a => this.pos[a.id] = [ox + (a.x - x0) * sc, H - (oy + (a.y - y0) * sc)]);
    this.maxPop = Math.max(...net.areas.map(a => a.population));
    this.byId = Object.fromEntries(net.areas.map(a => [a.id, a]));
    const small = net.areas.length <= 26;
    this.radius = a => 5 + Math.sqrt(a.population / this.maxPop) * (small ? 19 : 12);
    this.relax(W, H);
    this.svg.setAttribute("viewBox", `0 0 ${W} ${H}`); this.svg.setAttribute("height", H);
    let s = `<rect width="${W}" height="${H}" fill="#e9edf1"/><g>`;
    net.roads.forEach((r, i) => { const [a, b] = this.pos[r.u], [c, d] = this.pos[r.v];
      s += `<line data-e="${i}" x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="#7b8696" stroke-opacity=".7" stroke-width="${1 + r.capacity / 50}" stroke-linecap="round"/>`; });
    s += `</g><g>`;
    net.areas.forEach(a => { const [x, y] = this.pos[a.id], r = this.radius(a);
      s += `<g class="nd" data-id="${a.id}" transform="translate(${x},${y})" style="cursor:pointer">
        <circle class="ring" r="${r + 4}" fill="none" stroke="#1f4e8c" stroke-width="4" stroke-dasharray="0 999" transform="rotate(-90)"/>
        <circle class="body" r="${r}" fill="#dee4e9" stroke="#fff" stroke-width="1.5"/>
        <text y="${r + 13}" text-anchor="middle" fill="#18212d" font-size="${small ? 11 : 9.5}" font-weight="600" style="paint-order:stroke;stroke:#fff;stroke-width:3px;pointer-events:none">${this.short(a)}</text></g>`; });
    this.svg.innerHTML = s + `</g>`;
    this.nodeEls = {};
    this.svg.querySelectorAll(".nd").forEach(g => { const id = g.dataset.id; this.nodeEls[id] = g;
      g.addEventListener("mousemove", e => this.showTip(e, id)); g.addEventListener("mouseleave", () => this.tip.style.opacity = 0);
      g.addEventListener("click", () => this.opts.onClick && this.opts.onClick(id)); });
    this.edgeEls = [...this.svg.querySelectorAll("line[data-e]")];
    return this;
  }
  relax(W, H) {
    const A = this.net.areas;
    for (let it = 0; it < 80; it++) {
      for (let i = 0; i < A.length; i++) for (let j = i + 1; j < A.length; j++) {
        const pa = this.pos[A[i].id], pb = this.pos[A[j].id];
        const dx = pb[0] - pa[0], dy = pb[1] - pa[1], d = Math.hypot(dx, dy) || 0.01, min = this.radius(A[i]) + this.radius(A[j]) + 14;
        if (d < min) { const k = (min - d) / 2 / d; pa[0] -= dx * k; pa[1] -= dy * k; pb[0] += dx * k; pb[1] += dy * k; }
      }
      A.forEach(a => { const p = this.pos[a.id]; p[0] = Math.max(24, Math.min(W - 24, p[0])); p[1] = Math.max(24, Math.min(H - 30, p[1])); });
    }
  }
  short(a) { const n = a.name.replace(/\s*\(.*\)/, ""); return n.length > 14 ? n.slice(0, 13) + "…" : n; }
  paint({ fill, ring, tipRows, edge, marks }) {
    this.tipRows = tipRows; const m = marks || {};
    for (const a of this.net.areas) {
      const g = this.nodeEls[a.id], r = this.radius(a), body = g.querySelector(".body"), rg = g.querySelector(".ring");
      body.setAttribute("fill", fill(a));
      const circ = 2 * Math.PI * (r + 4), f = ring ? Math.min(1, ring(a)) : 0;
      rg.setAttribute("stroke-dasharray", `${circ * f} ${circ}`); rg.setAttribute("stroke-opacity", f < 0.004 ? 0 : .85);
      const seed = m.seed && m.seed.has(a.id), depot = m.depot && m.depot.has(a.id);
      body.setAttribute("stroke", seed ? "#111" : depot ? "#1f4e8c" : "#fff"); body.setAttribute("stroke-width", seed ? 3.5 : depot ? 3 : 1.5);
    }
    this.net.roads.forEach((r, i) => { const st = edge ? edge(r, i) : {}, el = this.edgeEls[i];
      el.setAttribute("stroke", st.color || "#7b8696"); el.setAttribute("stroke-width", st.width || 1 + r.capacity / 50);
      el.setAttribute("stroke-dasharray", st.dash || ""); el.setAttribute("stroke-opacity", st.opacity ?? .7); el.classList.toggle("flow", !!st.flow); });
  }
  showTip(e, id) {
    const a = this.byId[id], rows = this.tipRows ? this.tipRows(a) : [], r = this.host.getBoundingClientRect();
    this.tip.innerHTML = `<b>${a.name}</b>` + rows.map(([k, v]) => `<div><span>${k}</span><span>${v}</span></div>`).join("");
    this.tip.style.opacity = 1; let x = e.clientX - r.left + 14, y = e.clientY - r.top + 14;
    if (x > r.width - 200) x -= 220; if (y > r.height - 130) y -= 140; this.tip.style.left = x + "px"; this.tip.style.top = y + "px";
  }
  addLegend(kind, lo, hi, keys) {
    this.host.querySelectorAll(".legend,.keybox").forEach(x => x.remove());
    const d = document.createElement("div"); d.className = "legend";
    d.innerHTML = `<span>${lo}</span><div class="ramp" style="background:${Color.ramp[kind]}"></div><span>${hi}</span>`; this.host.appendChild(d);
    if (keys) { const k = document.createElement("div"); k.className = "keybox"; k.innerHTML = keys; this.host.appendChild(k); }
  }
}
