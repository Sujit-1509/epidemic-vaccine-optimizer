/* EpiRoute algorithm visualizer: step through real runs of the algorithms (frames come from /api/trace). */
const VIZ = { data: null, key: "", step: 0, timer: null, algo: "bfs" };
const VIZ_NODE = { start: "#1f4e8c", current: "#d9822b", frontier: "#f2c14e", done: "#5b9a68", unreached: "#c9ced6" };
const VIZ_EDGE = { tree: ["#1f4e8c", 3.2], path: ["#d9822b", 4], candidate: ["#f2c14e", 3], rejected: ["#c9ced6", 1.2],
                   flow: ["#2f7aa8", 3], cut: ["#b3261e", 4] };
const VIZ_HELP = {
  bfs: "Explores the network in waves from the outbreak area using a queue. Each area's number is its hop distance. O(V + E).",
  dijkstra: "Always settles the closest unsettled area (from a min-heap), so its distance is final, then relaxes its roads. O((V + E) log V).",
  kruskal: "Takes roads from shortest to longest and keeps a road only if it joins two different trees (checked with union-find). O(E log E).",
  max_flow: "Finds the shortest path with spare capacity (BFS) and pushes the bottleneck amount along it, until no path is left. Labels show delivered / demand. O(V · E²).",
  knapsack: "Fills the table row by row: each cell is the better of skipping the area (cell above) or taking it (value + cell up-and-left by its weight). O(n · W).",
};

function renderViz() {
  const el = $("#view-viz");
  if (!el.dataset.init) {
    el.dataset.init = 1;
    el.innerHTML = `<p class="lead">Watch the algorithms run on the selected dataset, one decision at a time. Every frame comes from the real implementation in <span class="mono">core/</span>, not a separate animation.</p>
    <div class="panel" style="margin-bottom:16px">
      <div class="vizbar">
        <div class="fld" style="margin:0;min-width:240px"><label>Algorithm</label><select id="vizAlgo">
          <option value="bfs">Breadth-first search (from outbreak origin)</option>
          <option value="dijkstra">Dijkstra shortest paths (from depot)</option>
          <option value="kruskal">Kruskal minimum spanning tree</option>
          <option value="max_flow">Max flow, Edmonds–Karp</option>
          <option value="knapsack">0/1 knapsack DP table</option></select></div>
        <div class="toolbar" style="margin:0">
          <button class="btn sm" id="vizFirst" title="First step">⏮</button>
          <button class="btn sm" id="vizPrev" title="Previous step">◀</button>
          <button class="btn sm primary" id="vizPlay" style="min-width:74px">▶ Play</button>
          <button class="btn sm" id="vizNext" title="Next step">▶|</button>
          <button class="btn sm" id="vizLast" title="Last step">⏭</button></div>
        <div class="fld" style="margin:0;min-width:160px"><label>Speed <b id="vizSpeedV">2 steps/s</b></label><input type="range" id="vizSpeed" min="0.5" max="8" step="0.5" value="2"></div>
      </div>
      <input type="range" id="vizScrub" min="0" max="0" value="0" style="margin-top:12px">
      <div class="vizcap"><span class="badge" id="vizCount">–</span> <span id="vizText">Loading…</span></div>
      <div class="small" id="vizHelp" style="margin-top:6px"></div>
    </div>
    <div class="panel"><div id="vizStage"></div><div class="vizlegend" id="vizLegend"></div></div>`;
    $("#vizAlgo").onchange = e => { VIZ.algo = e.target.value; loadViz(); };
    $("#vizFirst").onclick = () => vizGo(0);
    $("#vizPrev").onclick = () => vizGo(VIZ.step - 1);
    $("#vizNext").onclick = () => vizGo(VIZ.step + 1);
    $("#vizLast").onclick = () => VIZ.data && vizGo(VIZ.data.steps.length - 1);
    $("#vizPlay").onclick = () => VIZ.timer ? vizStop() : vizPlay();
    $("#vizScrub").oninput = e => { vizStop(); vizGo(+e.target.value); };
    $("#vizSpeed").oninput = e => { $("#vizSpeedV").textContent = e.target.value + " steps/s"; if (VIZ.timer) { vizStop(); vizPlay(); } };
  }
  const key = JSON.stringify([payload().dataset || payload().generate || (S.custom && S.custom.name), $("#origin").value]);
  if (!VIZ.data || VIZ.key !== key) loadViz(); else vizDraw();
}

async function loadViz() {
  vizStop();
  $("#vizText").textContent = "Loading…";
  try {
    const p = payload(); delete p.scenario;
    p.algorithm = VIZ.algo;
    if (VIZ.algo === "bfs") p.start = $("#origin").value;
    VIZ.data = await api("/api/trace", p);
    VIZ.key = JSON.stringify([p.dataset || p.generate || (S.custom && S.custom.name), $("#origin").value]);
    VIZ.step = 0;
    $("#vizScrub").max = VIZ.data.steps.length - 1;
    $("#vizHelp").textContent = VIZ_HELP[VIZ.algo];
    vizDraw();
  } catch (e) { toast(e.message); }
}

function vizPlay() {
  if (!VIZ.data) return;
  if (VIZ.step >= VIZ.data.steps.length - 1) VIZ.step = 0;
  $("#vizPlay").textContent = "❚❚ Pause";
  VIZ.timer = setInterval(() => {
    if (VIZ.step >= VIZ.data.steps.length - 1) return vizStop();
    vizGo(VIZ.step + 1);
  }, 1000 / +$("#vizSpeed").value);
}
function vizStop() { clearInterval(VIZ.timer); VIZ.timer = null; const b = $("#vizPlay"); if (b) b.textContent = "▶ Play"; }
function vizGo(i) { if (!VIZ.data) return; VIZ.step = Math.max(0, Math.min(VIZ.data.steps.length - 1, i)); vizDraw(); }

function vizDraw() {
  const D = VIZ.data; if (!D) return;
  const st = D.steps[VIZ.step];
  $("#vizScrub").value = VIZ.step;
  $("#vizCount").textContent = `Step ${VIZ.step + 1} / ${D.steps.length}`;
  $("#vizText").textContent = st.text;
  if (D.kind === "table") vizTable(D); else vizGraph(D, st);
}

function vizGraph(D, st) {
  const host = $("#vizStage"), W = Math.max(480, host.clientWidth || 800), H = Math.round(Math.min(560, W * 0.62)), pad = 46;
  const xs = D.nodes.map(n => n.x), ys = D.nodes.map(n => n.y);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const sx = x => pad + (x1 > x0 ? (x - x0) / (x1 - x0) : 0.5) * (W - 2 * pad);
  const sy = y => H - pad - (y1 > y0 ? (y - y0) / (y1 - y0) : 0.5) * (H - 2 * pad);   // north is up
  const pos = Object.fromEntries(D.nodes.map(n => [n.id, [sx(n.x), sy(n.y)]]));
  const big = D.nodes.length > 30;
  const edges = D.edges.map((e, k) => {
    const s = st.edges[k], [c, w] = s ? VIZ_EDGE[s] : ["#d5dae1", 1.4];
    const [a, b] = [pos[e.u], pos[e.v]];
    return `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${c}" stroke-width="${w}" stroke-linecap="round"><title>${e.u}–${e.v}: ${e.km} km, capacity ${e.capacity}</title></line>`;
  }).join("");
  const nodes = D.nodes.map(n => {
    const s = st.nodes[n.id], [x, y] = pos[n.id], r = big ? 6 : 9, fill = s ? VIZ_NODE[s] : "#fff";
    const shape = n.depot ? `<rect x="${x - r}" y="${y - r}" width="${2 * r}" height="${2 * r}" rx="2"` : `<circle cx="${x}" cy="${y}" r="${r}"`;
    const name = big ? "" : `<text x="${x}" y="${y + r + 12}" class="vizname">${n.name.replace(/\s*\(.*\)/, "").slice(0, 14)}</text>`;
    const lab = st.labels[n.id] !== undefined ? `<text x="${x}" y="${y - r - 5}" class="vizlab">${st.labels[n.id]}</text>` : "";
    return `<g>${shape} fill="${fill}" stroke="#2b3542" stroke-width="1.2"><title>${n.name}</title></${n.depot ? "rect" : "circle"}>${name}${lab}</g>`;
  }).join("");
  host.innerHTML = `<svg class="vizsvg" width="100%" viewBox="0 0 ${W} ${H}">${edges}${nodes}</svg>`;
  const used = new Set(Object.values(st.nodes)), usedE = new Set(Object.values(st.edges));
  const NL = { start: "start / depot", current: "current", frontier: "in queue / tentative", done: "finished", unreached: "unreachable" };
  const EL = { tree: "tree road", path: "current step", candidate: "candidate", rejected: "rejected (cycle)", flow: "carries flow", cut: "minimum cut" };
  $("#vizLegend").innerHTML = Object.entries(NL).filter(([k]) => used.has(k)).map(([k, l]) => `<span><span class="dot" style="--c:${VIZ_NODE[k]}"></span>${l}</span>`).join("")
    + Object.entries(EL).filter(([k]) => usedE.has(k)).map(([k, l]) => `<span><span class="swatch" style="background:${VIZ_EDGE[k][0]}"></span>${l}</span>`).join("")
    + `<span class="small">Square = depot</span>`;
}

function vizTable(D) {
  // cells filled up to the current step; the current cell and the cells it read from are highlighted
  const filled = new Set(["0"]), st = D.steps[VIZ.step];
  for (let i = 0; i <= VIZ.step; i++) { const c = D.steps[i].cell; if (c) filled.add(c[0] + "," + c[1]); }
  const from = new Set((st.from || []).map(c => c[0] + "," + c[1])), cur = st.cell ? st.cell[0] + "," + st.cell[1] : "";
  const chosen = new Set(st.chosen || []);
  const head = `<tr><th>Area (weight, value)</th>${Array.from({ length: D.cols }, (_, w) => `<th class="n">${w}</th>`).join("")}</tr>`;
  const rows = D.table.map((row, i) => {
    const r = i ? D.rows[i - 1] : null;
    const label = r ? `<b>${r.name.replace(/\s*\(.*\)/, "").slice(0, 16)}</b> <span class="small">(${r.weight}, ${Fmt.num(r.value)})</span>` : '<span class="small">no areas</span>';
    return `<tr class="${r && chosen.has(r.id) ? "vizchosen" : ""}"><td>${label}</td>${row.map((v, w) => {
      const k = i + "," + w, show = i === 0 || filled.has(k);
      const cls = k === cur ? "vizcur" : from.has(k) ? "vizfrom" : "";
      return `<td class="n ${cls}">${show ? Fmt.num(v) : ""}</td>`;
    }).join("")}</tr>`;
  }).join("");
  $("#vizStage").innerHTML = `<div class="hint">Capacity W = ${D.capacity} units of ${D.unit}k doses. Top ${D.rows.length} areas by priority; value = population × risk.</div>
    <div class="tablewrap"><table class="t viztable">${head}${rows}</table></div>`;
  $("#vizLegend").innerHTML = `<span><span class="swatch" style="background:#f6c58f"></span>cell being computed</span><span><span class="swatch" style="background:#d9e6f5"></span>cells it reads</span><span><span class="swatch" style="background:#dcefe0"></span>areas chosen</span>`;
}
