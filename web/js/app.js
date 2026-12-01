/* EpiRoute planner */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const POL = { none: "#7b8696", proportional: "#b9791d", risk_first: "#7a6aa6", burden_first: "#3f8a8a", optimized: "#1f4e8c" };
const SLIDERS = {
  r0: v => v.toFixed(1), mobility: v => Fmt.pct(v), horizon: v => v + " days", budget_pct: v => Fmt.pct(v),
  efficacy: v => Fmt.pct(v), max_coverage: v => Fmt.pct(v), admin_rate: v => (v * 100).toFixed(1) + "%",
  speed_kmpd: v => v + " km/day", closure_day: v => "day " + v, protect_value: v => "×" + v.toFixed(1),
};
const S = { datasets: [], net: null, data: null, policy: "optimized", layer: "infected", frame: 0, timer: null,
            labData: null, benchData: null, view: "overview", phase: 0, chart: null, custom: null };

async function api(path, body, method) {
  const opts = body ? { method: method || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : { method: method || "GET" };
  const r = await fetch(path, opts);
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); }
  return r.json();
}
function toast(msg) { const t = document.createElement("div"); t.className = "toast"; t.textContent = msg; document.body.appendChild(t); setTimeout(() => t.remove(), 6000); }
function setStatus(txt, busy) { const s = $("#status"); s.className = "status" + (busy ? " busy" : ""); s.textContent = txt; }
const area = id => S.data.areas.find(a => a.id === id);
const nm = id => (area(id) || { name: id }).name;
const nmShort = id => nm(id).replace(/\s*\(.*\)/, "");
const pol = id => S.data.policies.find(p => p.id === id);
const stat = (label, value, sub) => `<div class="stat"><small>${label}</small><b>${value}</b><span>${sub || "&nbsp;"}</span></div>`;
const dayName = d => d == null ? "–" : "Day " + d;

/* ---------------------------------------------------------------- scenario */
function scenario() { const sc = { seeds: [$("#origin").value] }; for (const k of Object.keys(SLIDERS)) sc[k] = parseFloat($("#" + k).value); return sc; }
function payload() {
  const p = { scenario: scenario() }, ds = $("#dataset").value;
  if (ds === "__gen") p.generate = { n: +$("#genN").value, seed: +$("#genSeed").value, warehouses: 2 };
  else if (ds === "__custom") p.network = S.custom;
  else p.dataset = ds;
  return p;
}
function netTotalPop() { return S.net ? S.net.areas.reduce((s, a) => s + (a.population || 0), 0) : 0; }
function syncExactDosesFromSlider() {
  const pop = netTotalPop(); if (!pop) return;
  const pct = parseFloat($("#budget_pct").value);
  const doses = Math.round((pop * pct) / 1000) * 1000;
  $("#exact_doses").value = doses;
  $("#v_exact_doses").textContent = Fmt.num(doses);
}
function bindSliders() {
  for (const [k, f] of Object.entries(SLIDERS)) {
    const el = $("#" + k), out = $("#v_" + k);
    const upd = () => { out.textContent = f(parseFloat(el.value)); if (k === "budget_pct") syncExactDosesFromSlider(); };
    el.addEventListener("input", upd); upd();
  }
  $("#exact_doses").addEventListener("input", () => {
    const pop = netTotalPop(), val = parseFloat($("#exact_doses").value);
    if (!pop || !Number.isFinite(val) || val <= 0) return;
    const pct = Math.min(0.6, Math.max(0.02, val / pop));
    $("#budget_pct").value = pct.toFixed(3);
    $("#v_budget_pct").textContent = Fmt.pct(pct);
    $("#v_exact_doses").textContent = Fmt.num(Math.round(val));
  });
  for (const k of ["genN", "genSeed"]) $("#" + k).addEventListener("input", () => $("#v_" + k).textContent = $("#" + k).value);
}
async function loadNetwork(keepOrigin) {
  const p = payload(); delete p.scenario;
  const r = await api("/api/network", p);
  S.net = r.network;
  const sel = $("#origin"), prev = sel.value;
  sel.innerHTML = r.network.areas.map(a => `<option value="${a.id}">${a.name}</option>`).join("");
  sel.value = keepOrigin && r.network.areas.some(a => a.id === prev) ? prev : r.default_seed;
  const beds = r.network.areas.reduce((s, a) => s + (a.beds || 0), 0);
  $("#datasetMeta").textContent = `${r.network.areas.length} nodes · ${Fmt.num(netTotalPop())} pop` + (beds ? ` · ${Fmt.num(beds)} beds` : "");
  syncExactDosesFromSlider();
}

/* ---------------------------------------------------------------- run */
async function run() {
  const btn = $("#run"); btn.disabled = true; btn.textContent = "Running…";
  $("#loading").style.display = "grid"; setStatus("Running analysis…", true); stop();
  try {
    const t0 = performance.now();
    S.data = await api("/api/run", payload());
    S.labData = null; S.benchData = null; S.phase = 0;
    const nn = S.data.policies[0]; S.frame = Math.round(nn.metrics.peak_day * 0.9 / nn.frames.stride);
    $("#view-lab").dataset.init = "";
    renderAll();
    setStatus(`Completed in ${((performance.now() - t0) / 1000).toFixed(1)} s · ${S.data.optimizer.stats.simulations} plans evaluated`, false);
  } catch (e) { toast(e.message); setStatus("Error", false); }
  $("#loading").style.display = "none"; btn.disabled = false; btn.textContent = (I18N[document.documentElement.lang] || I18N.en).run;
}
function renderAll() { if (S.data) renderView(S.view); }
function renderView(v) {
  ({ overview: renderOverview, plan: renderPlan, spread: renderSpread, alloc: renderAlloc, logi: renderLogi, contain: renderContain, lab: renderLab, risk: renderRisk, scen: renderScenarios, viz: renderViz })[v]();
}
function showView(v) {
  S.view = v; stop(); vizStop();
  $$(".tab").forEach(t => t.classList.toggle("on", t.dataset.v === v));
  $$(".view").forEach(s => s.classList.toggle("on", s.id === "view-" + v));
  if (S.data) setTimeout(() => renderView(v), 0);
}

/* ================================================================ OVERVIEW */
function renderOverview() {
  const D = S.data, P = pol(S.policy), N = pol("none"), m = P.metrics, n = N.metrics, el = $("#view-overview");
  const rivals = D.policies.filter(p => ["proportional", "risk_first", "burden_first"].includes(p.id));
  const best = rivals.slice().sort((a, b) => a.metrics.infections - b.metrics.infections)[0];
  const sc = D.scenario;
  el.innerHTML = `
  <p class="lead">Outbreak starting in <b>${nmShort(sc.seeds[0])}</b> across ${D.network.areas.length} areas (${Fmt.num(D.total_population)} people), with ${Fmt.num(D.budget_units * 1000)} doses available. Every policy is evaluated on the same outbreak, supply and road network.</p>
  <div class="stats">
    ${stat("Infections prevented", Fmt.num(m.infections_averted), Fmt.pct(m.infections_averted / n.infections) + " of unchecked outbreak")}
    ${stat("Deaths averted", Fmt.num(m.deaths_averted), "at " + Fmt.pct(sc.ifr, 1) + " fatality ratio")}
    ${stat("Peak burden", Fmt.num(m.peak_infectious), "vs " + Fmt.num(n.peak_infectious) + " unchecked")}
    ${stat("Peak occurs", "Day " + m.peak_day, (m.peak_day - n.peak_day >= 0 ? "+" : "") + (m.peak_day - n.peak_day) + " days vs unchecked")}
    ${stat("Campaign duration", m.campaign_days ? m.campaign_days + " days" : "–", Fmt.num(m.doses_planned * 1000) + " doses planned")}
    ${stat("Doses wasted", Fmt.pct(m.doses_given ? m.doses_wasted / m.doses_given : 0), "given to infected or immune")}
  </div>
  <div class="row r21">
    <div class="panel">
      <h3><span>Outbreak map</span>
        <span class="seg" id="layerSeg">${[["infected", "Currently infected"], ["cumulative", "Ever infected"], ["vaccinated", "Immune"]].map(([k, l]) => `<button data-l="${k}" class="${S.layer === k ? "on" : ""}">${l}</button>`).join("")}</span></h3>
      <div class="chips" id="polChips" style="margin:8px 0 10px">${D.policies.map(p => `<button class="chip ${S.policy === p.id ? "on" : ""}" data-p="${p.id}" style="--c:${POL[p.id]}"><span class="dot" style="--c:${POL[p.id]}"></span>${p.name}</button>`).join("")}</div>
      <div id="map1"></div>
      <div class="player"><button class="btn sm" id="play">Play</button><input type="range" id="scrub" min="0" max="${P.frames.infected.length - 1}" value="${S.frame}"><span class="day" id="dayLbl"></span></div>
      <div class="footnote">Circle size = population. Blue ring = vaccination coverage. Black outline = outbreak origin, blue outline = vaccine depot. Click an area to move the outbreak origin and re-run.</div>
    </div>
    <div style="display:grid;gap:16px;align-content:start">
      <div class="panel"><h3>Infectious people over time</h3><div class="hint">All policies, same outbreak. Click to move the map to that day.</div><div class="chart" id="curve1"></div></div>
      <div>${D.insights.map(i => `<div class="note ${i.kind}"><b>${i.title}</b><p>${i.text}</p></div>`).join("")}</div>
    </div>
  </div>
  <div class="panel" style="margin-bottom:16px">
    <h3><span>First-dose priority &amp; spread-reduction summary</span>
      <span class="toolbar" style="margin:0">
        <button class="btn sm primary" id="ovReportBtn">Download Full Report (HTML / PDF)</button>
        <button class="btn sm" id="ovPlanBtn">Full dispatch schedule</button>
      </span>
    </h3>
    <div class="hint">Fixed stock: <b>${Fmt.full(D.budget_units * 1000)} doses</b> (${Fmt.pct(sc.budget_pct)} of pop.) · R₀ = ${sc.r0.toFixed(1)} · Mobility = ${Fmt.pct(sc.mobility)} · Cordon Day ${sc.closure_day}${(() => { const b = D.areas.reduce((s, a) => s + (a.beds || 0), 0), icu = D.areas.reduce((s, a) => s + (a.icu_beds || 0), 0); return b ? ` · Hospital registry: <b>${Fmt.full(b)} beds</b> (${Fmt.full(icu)} ICU)` : ""; })()}</div>
    <div class="tablewrap"><table class="t"><thead><tr><th>Priority</th><th>City / Hospital</th><th class="n">Doses allocated</th><th class="n">% of stock</th><th class="n">First dose</th><th class="n">Infection arrives</th><th>Route</th><th>Status</th></tr></thead><tbody>
    ${D.plan.slice(0, 5).map(r => { const tot = Math.max(1, D.plan.reduce((s, x) => s + x.doses, 0));
      return `<tr><td><b>#${r.rank}</b></td><td><b>${r.name}</b></td><td class="n"><b>${Fmt.full(r.doses)}</b></td><td class="n">${((r.doses / tot) * 100).toFixed(1)}%</td><td class="n">${dayName(r.first_dose_day)}</td><td class="n">${r.infection_day == null ? "Not forecast" : dayName(r.infection_day)}</td><td>${r.route.length > 1 ? r.route.map(nmShort).join(" → ") : nmShort(r.depot) + " (on site)"}</td><td><span class="badge ${r.status === "ahead of infection" ? "ok" : r.status === "no delivery" ? "w" : "no"}">${r.status}</span></td></tr>`; }).join("")}
    </tbody></table></div>
  </div>
  <div class="panel"><h3>Policy comparison</h3><div class="hint">Only the allocation rule and delivery priority differ between rows.</div>
    <div class="tablewrap"><table class="t"><thead><tr><th>Policy</th><th class="n">Total infected</th><th class="n">Deaths</th><th class="n">Peak infectious</th><th class="n">Peak day</th><th class="n">Prevented</th><th class="n">Campaign</th><th class="n">vs best simple rule</th></tr></thead><tbody>
    ${D.policies.map(p => { const mm = p.metrics, d = best.metrics.infections - mm.infections, isRule = ["none", "proportional", "risk_first", "burden_first"].includes(p.id);
      return `<tr class="${p.id === "optimized" ? "hl" : ""}"><td><span class="dot" style="--c:${POL[p.id]}"></span><b>${p.name}</b><div class="small" style="margin-left:16px">${p.tagline}</div></td>
      <td class="n">${Fmt.num(mm.infections)}</td><td class="n">${Fmt.num(mm.deaths)}</td><td class="n">${Fmt.num(mm.peak_infectious)}</td><td class="n">${mm.peak_day}</td>
      <td class="n">${p.id === "none" ? "–" : Fmt.pct(mm.infections_averted / n.infections)}</td><td class="n">${mm.campaign_days ? mm.campaign_days + " d" : "–"}</td>
      <td class="n">${isRule ? "–" : (d >= 0 ? "−" : "+") + Fmt.num(Math.abs(d))}</td></tr>`; }).join("")}</tbody></table></div></div>`;
  $$("#polChips .chip").forEach(c => c.onclick = () => { S.policy = c.dataset.p; renderOverview(); });
  $$("#layerSeg button").forEach(b => b.onclick = () => { S.layer = b.dataset.l; renderOverview(); });
  $("#ovReportBtn").onclick = () => downloadFullReport(true);
  $("#ovPlanBtn").onclick = () => showView("plan");
  $("#scrub").oninput = e => { S.frame = +e.target.value; paintOverview(); };
  $("#play").onclick = togglePlay;
  S.map1 = makeMap($("#map1"), { net: D.network, height: 470, onClick: id => { $("#origin").value = id; run(); } }, "ov");
  S.chart = Charts.line($("#curve1"), { height: 240, marker: S.frame * P.frames.stride,
    series: D.policies.map(p => ({ name: p.name, color: POL[p.id], values: p.curve.infectious, width: p.id === "optimized" ? 2.8 : 1.6, dim: p.id !== S.policy && p.id !== "optimized", area: p.id === S.policy })),
    onClick: d => { S.frame = Math.min(P.frames.infected.length - 1, Math.round(d / P.frames.stride)); $("#scrub").value = S.frame; paintOverview(); } });
  paintOverview();
}
function paintOverview() {
  const D = S.data, M = S.map1; if (!D || S.view !== "overview" || !M) return;
  const P = pol(S.policy), f = Math.min(S.frame, P.frames.infected.length - 1), idx = Object.fromEntries(D.network.areas.map((a, i) => [a.id, i]));
  const L = P.frames[S.layer], V = P.frames.vaccinated[f], vmax = Math.max(0.05, D.scenario.max_coverage * D.scenario.efficacy);
  M.paint({
    fill: a => S.layer === "vaccinated" ? Color.vax(L[f][idx[a.id]] / vmax) : Color.heat(S.layer === "infected" ? L[f][idx[a.id]] / 0.10 : L[f][idx[a.id]]),
    ring: a => V[idx[a.id]] / vmax, marks: { seed: new Set(D.scenario.seeds), depot: new Set(D.depots) },
    tipRows: a => { const i = idx[a.id]; return [["Population", Fmt.num(a.population)], ["Currently infected", Fmt.pct(P.frames.infected[f][i], 1)], ["Ever infected", Fmt.pct(P.frames.cumulative[f][i], 1)],
      ["Immune (vaccinated)", Fmt.pct(V[i], 1)], ["Doses planned", Fmt.num((P.allocation[a.id] || 0) * 1000)]]; },
  });
  M.addLegend(S.layer === "vaccinated" ? "vax" : "heat", "0%", S.layer === "infected" ? "10%+" : S.layer === "vaccinated" ? "max" : "100%");
  const day = f * P.frames.stride;
  $("#dayLbl").textContent = `Day ${day} of ${D.days}`;
  if (S.chart) S.chart.setMarker(day);
}
function togglePlay() {
  if (S.timer) return stop();
  const F = pol(S.policy).frames.infected.length; if (S.frame >= F - 1) S.frame = 0;
  $("#play").textContent = "Pause";
  S.timer = setInterval(() => { if (S.frame >= F - 1) return stop(); S.frame++; $("#scrub").value = S.frame; paintOverview(); }, 110);
}
function stop() { if (S.timer) clearInterval(S.timer); S.timer = null; const b = $("#play"); if (b) b.textContent = "Play"; }

/* ================================================================ ACTION PLAN */
function renderPlan() {
  const D = S.data, el = $("#view-plan"), plan = D.plan, O = pol("optimized"), m = O.metrics;
  const ahead = plan.filter(r => r.status === "ahead of infection").length, late = plan.filter(r => r.status === "infection first");
  const sat = O.campaign.saturated;
  el.innerHTML = `
  <p class="lead">The recommended dispatch schedule from the network optimizer, ordered by delivery priority. Days are counted from the start of the outbreak; “infection reaches” is the day an area is forecast to exceed 0.01% infected.</p>
  <div class="stats">
    ${stat("Areas to vaccinate", plan.length, "of " + D.network.areas.length + " in the region")}
    ${stat("Doses to dispatch", Fmt.num(plan.reduce((s, r) => s + r.doses, 0)), Fmt.pct(plan.reduce((s, r) => s + r.doses, 0) / D.total_population, 1) + " of population")}
    ${stat("Campaign completes", m.campaign_days ? "Day " + m.campaign_days : "–", "last delivery to a clinic")}
    ${stat("Vaccine arrives first", ahead + " of " + plan.length, "areas, before infection arrives")}
    ${stat("Infection arrives first", late.length, late.length ? late.slice(0, 2).map(r => nmShort(r.id)).join(", ") + (late.length > 2 ? "…" : "") : "none")}
  </div>
  <div class="row r21">
    <div class="panel"><h3><span>Dispatch schedule</span><span class="toolbar" style="margin:0"><button class="btn sm primary" id="planReportBtn">Download Full Report</button><button class="btn sm" id="csv">Download CSV</button><button class="btn sm" id="prt">Print</button></span></h3>
      <div class="tablewrap"><table class="t"><thead><tr><th>#</th><th>Area</th><th class="n">Population</th><th class="n">Doses</th><th class="n">Coverage</th><th>From depot, via</th><th class="n">Dispatch</th><th class="n">First dose</th><th class="n">Last dose</th><th class="n">Infection reaches</th><th>Status</th></tr></thead><tbody>
      ${plan.map(r => `<tr><td>${r.rank}</td><td><b>${r.name}</b></td><td class="n">${Fmt.num(r.population)}</td><td class="n">${Fmt.full(r.doses)}</td><td class="n">${Fmt.pct(r.coverage, 0)}</td>
        <td>${r.route.length > 1 ? r.route.map(nmShort).join(" → ") : nmShort(r.depot) + " (on site)"}</td><td class="n">${dayName(r.dispatch_day)}</td><td class="n">${dayName(r.first_dose_day)}</td><td class="n">${dayName(r.last_dose_day)}</td>
        <td class="n">${r.infection_day == null ? "not forecast" : dayName(r.infection_day)}</td>
        <td><span class="badge ${r.status === "ahead of infection" ? "ok" : r.status === "no delivery" ? "w" : "no"}">${r.status}</span></td></tr>`).join("")}</tbody></table></div></div>
    <div style="display:grid;gap:16px;align-content:start">
      <div class="panel"><h3>Operational notes</h3><div style="margin-top:10px">
        ${late.length ? `<div class="note warn"><b>Infection arrives before vaccine</b><p>${late.map(r => `${nmShort(r.id)} (infection day ${r.infection_day}, first dose day ${r.first_dose_day})`).join("; ")}. Consider pre-positioning stock or pairing these areas with a lockdown.</p></div>` : `<div class="note win"><b>Delivery ahead of spread</b><p>Every served area receives its first dose before the infection is forecast to arrive.</p></div>`}
        ${sat.length ? `<div class="note warn"><b>Road bottlenecks</b><p>${sat.slice(0, 4).map(([u, v]) => nmShort(u) + " – " + nmShort(v)).join("; ")} run at full capacity from day 0. Adding capacity or a second route here shortens the campaign.</p></div>` : ""}
        ${D.spread.cut_off.length ? `<div class="note bad"><b>Not reachable by road</b><p>${D.spread.cut_off.map(nmShort).join(", ")} cannot be supplied from any depot; plan air or alternate delivery.</p></div>` : ""}
        ${Object.keys(O.campaign.undelivered).length ? `<div class="note warn"><b>Undelivered within horizon</b><p>${Object.keys(O.campaign.undelivered).map(nmShort).join(", ")} do not receive their full allocation in ${D.days} days.</p></div>` : ""}
      </div></div>
      <div class="panel"><h3>Assumptions</h3><ul class="small" style="padding-left:16px;margin-top:6px;display:grid;gap:4px">
        <li>R₀ ${D.scenario.r0}, efficacy ${Fmt.pct(D.scenario.efficacy)}, clinics vaccinate up to ${(D.scenario.admin_rate * 100).toFixed(1)}% of local population per day.</li>
        <li>Trucks travel ${D.scenario.speed_kmpd} km/day; road capacities limit daily volume.</li>
        <li>Risk scores and road capacities come from the loaded dataset; replace them with surveillance and logistics data before operational use.</li></ul></div>
    </div>
  </div>`;
  $("#planReportBtn").onclick = () => downloadFullReport(true);
  $("#csv").onclick = () => downloadCSV(plan);
  $("#prt").onclick = () => window.print();
}
function downloadCSV(plan) {
  const tot = Math.max(1, plan.reduce((s, r) => s + r.doses, 0));
  const head = ["rank", "area", "population", "doses", "share_of_stock_pct", "coverage_pct", "urgency", "depot", "route", "dispatch_day", "first_dose_day", "last_dose_day", "infection_arrives_day", "status"];
  const rows = plan.map(r => [r.rank, r.name, r.population, r.doses, ((r.doses / tot) * 100).toFixed(1), (r.coverage * 100).toFixed(1), r.urgency, nmShort(r.depot), r.route.map(nmShort).join(" > "), r.dispatch_day ?? "", r.first_dose_day ?? "", r.last_dose_day ?? "", r.infection_day ?? "", r.status]);
  const csv = [head, ...rows].map(r => r.map(c => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n");
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "dispatch_plan.csv"; a.click();
}

/* ================================================================ SPREAD */
function renderSpread() {
  const D = S.data, el = $("#view-spread"), opt = pol("optimized").campaign, maxWave = Math.max(...D.areas.map(a => a.wave ?? 0));
  const rows = D.areas.filter(a => !a.seed).slice().sort((a, b) => (a.sim_arrival ?? 999) - (b.sim_arrival ?? 999));
  el.innerHTML = `
  <p class="lead">BFS counts road hops from the outbreak. Dijkstra finds the most probable chain of infection using delays derived from the mobility matrix, giving a forecast before any simulation runs. The simulation then reports when each area actually crosses 0.01% infected. What matters operationally is whether the first vaccine dose arrives before the infection does.</p>
  <div class="row r21">
    <div class="panel"><h3>Road hops from ${nmShort(D.scenario.seeds[0])} (BFS waves)</h3><div id="map2" style="margin-top:8px"></div>
      <div class="chips" style="margin-top:10px">${D.spread.waves.map((w, i) => `<span class="chip"><span class="dot" style="--c:${Color.heat(i / Math.max(1, maxWave))}"></span>Wave ${i}: ${w.length} area${w.length > 1 ? "s" : ""}</span>`).join("")}</div></div>
    <div class="panel"><h3>Infection arrival vs first dose</h3><div class="hint">Days. <span class="dot" style="--c:#9b2f22"></span>infection arrives <span class="dot" style="--c:#1f4e8c;margin-left:8px"></span>first dose delivered</div><div class="chart" id="race"></div></div>
  </div>
  <div class="panel"><h3>Arrival forecast by area</h3><div class="tablewrap"><table class="t"><thead><tr><th>Area</th><th class="n">Hops</th><th class="n">Forecast (Dijkstra)</th><th class="n">Simulated</th><th class="n">Truck lag</th><th class="n">First dose</th><th>Outcome</th></tr></thead><tbody>
  ${rows.map(a => { const fd = opt.first_day[a.id], ok = fd === undefined ? null : (a.sim_arrival === null || fd <= a.sim_arrival);
    return `<tr><td><b>${a.name}</b></td><td class="n">${a.wave ?? "–"}</td><td class="n">${a.eta != null ? "day " + a.eta : "–"}</td><td class="n">${a.sim_arrival != null ? "day " + a.sim_arrival : "not reached"}</td><td class="n">${a.lag_days != null ? a.lag_days + " d" : "–"}</td><td class="n">${fd != null ? "day " + fd : "–"}</td>
    <td>${ok === null ? '<span class="badge w">no doses planned</span>' : ok ? '<span class="badge ok">vaccine first</span>' : '<span class="badge no">infection first</span>'}</td></tr>`; }).join("")}</tbody></table></div></div>`;
  const M = makeMap($("#map2"), { net: D.network, height: 420 }, "sp");
  M.paint({ fill: a => { const w = area(a.id).wave; return w == null ? "#aeb6c1" : Color.heat(w / Math.max(1, maxWave)); }, marks: { seed: new Set(D.scenario.seeds), depot: new Set(D.depots) },
    tipRows: a => { const x = area(a.id); return [["Hops from origin", x.wave ?? "unreachable"], ["Forecast arrival", x.eta != null ? "day " + x.eta : "–"], ["Simulated arrival", x.sim_arrival != null ? "day " + x.sim_arrival : "–"]]; } });
  M.addLegend("heat", "origin", "far");
  const top = rows.slice(0, 18);
  Charts.grouped($("#race"), top.map(a => nmShort(a.id).slice(0, 14)), [
    { values: top.map(a => a.sim_arrival ?? 0), color: "#9b2f22" }, { values: top.map(a => opt.first_day[a.id] ?? 0), color: "#1f4e8c" }], { labelW: 100, fmt: v => v + "d" });
}

/* ================================================================ ALLOCATION */
function renderAlloc() {
  const D = S.data, el = $("#view-alloc"), O = pol("optimized"), st = D.optimizer.stats;
  const order = D.network.areas.map(a => a.id).sort((a, b) => (O.allocation[b] || 0) - (O.allocation[a] || 0));
  const show = order.slice(0, 20), cov = (p, id) => ((p.allocation[id] || 0) * 1000) / area(id).population;
  const policies = ["optimized", "proportional", "risk_first", "burden_first"];
  el.innerHTML = `
  <p class="lead">Fixed rules rank areas by population or risk and ignore where the virus is heading. The optimizer adds, one chunk at a time, the dose allocation whose <b>simulated</b> reduction in infections is largest (greedy), re-scoring only candidates whose value may have changed (CELF lazy evaluation on a max-heap). It then tests moving chunks between areas (exchange local search). All candidates in a round are scored in a single batched simulation.</p>
  <div class="stats">
    ${stat("Plans simulated", Fmt.full(st.simulations), "batched epidemic runs")}
    ${stat("Greedy rounds", st.rounds, "chunk of " + Fmt.num(st.chunk_units * 1000) + " doses")}
    ${stat("Exchange moves", st.exchange_moves, "local-search improvements")}
    ${stat("Infections avoided", Fmt.num(st.no_vaccine_infections - st.final_infections), "greedy stage alone: " + Fmt.num(st.no_vaccine_infections - st.greedy_infections))}
  </div>
  <div class="row r21">
    <div class="panel"><h3>Vaccination coverage by area</h3><div class="hint">Share of each area's population receiving a dose. Top 20 areas by optimized allocation.</div>
      <div class="chips" style="margin-bottom:10px">${policies.map(p => `<span class="chip"><span class="dot" style="--c:${POL[p]}"></span>${pol(p).name}</span>`).join("")}</div>
      <div class="chart" id="allocChart"></div></div>
    <div class="panel"><h3>Greedy selection log</h3><div class="hint">Infections avoided per 1,000 doses for each chunk. Values fall as coverage rises: diminishing returns.</div>
      <div class="log"><table class="t"><thead><tr><th>#</th><th>Area</th><th class="n">Doses</th><th class="n">Avoided / 1,000</th></tr></thead><tbody>
      ${D.optimizer.log.map((r, i) => `<tr><td>${i + 1}</td><td>${nm(r.area)}</td><td class="n">${Fmt.num(r.doses * 1000)}</td><td class="n">${Fmt.num(r.gain_per_dose)}</td></tr>`).join("")}</tbody></table></div></div>
  </div>
  <div class="panel"><h3>Coverage by area and policy</h3><div class="tablewrap"><table class="t"><thead><tr><th>Area</th><th class="n">Population</th><th class="n">Risk</th>${policies.map(p => `<th class="n"><span class="dot" style="--c:${POL[p]}"></span>${pol(p).name}</th>`).join("")}<th class="n">Final infected (optimized)</th></tr></thead><tbody>
  ${order.map(id => `<tr><td><b>${nm(id)}</b></td><td class="n">${Fmt.num(area(id).population)}</td><td class="n">${area(id).risk.toFixed(2)}</td>${policies.map(p => `<td class="n">${Fmt.pct(cov(pol(p), id), 0)}</td>`).join("")}<td class="n">${Fmt.pct(O.area_attack[id], 0)}</td></tr>`).join("")}</tbody></table></div></div>`;
  Charts.grouped($("#allocChart"), show.map(i => nmShort(i).slice(0, 14)), policies.slice().reverse().map(p => ({ values: show.map(i => cov(pol(p), i) * 100), color: POL[p], dim: p !== "optimized" })), { labelW: 100, fmt: v => v.toFixed(0) + "%" });
}

/* ================================================================ LOGISTICS */
function renderLogi() {
  const D = S.data, el = $("#view-logi"), C = pol("optimized").campaign, ph = C.phases[Math.min(S.phase, C.phases.length - 1)];
  const rows = Object.keys(C.first_day).sort((a, b) => C.first_day[a] - C.first_day[b]);
  el.innerHTML = `
  <p class="lead">Each campaign phase is solved as a minimum-cost flow: depots push doses through roads with finite daily capacity toward clinics, and an urgency reward makes high-value areas win contested roads. Travel lag comes from Dijkstra; the single-route ceiling for an area comes from a widest-path search.</p>
  <div class="row r21">
    <div class="panel"><h3><span>Dose flow, phase ${C.phases.length ? Math.min(S.phase, C.phases.length - 1) + 1 : 0} of ${C.phases.length}</span><span class="small">${ph ? `days ${ph.start}–${ph.start + ph.days - 1}` : ""}</span></h3>
      <div id="map3" style="margin-top:8px"></div>
      <div class="player"><span class="small">Phase</span><input type="range" id="phase" min="0" max="${Math.max(0, C.phases.length - 1)}" value="${Math.min(S.phase, Math.max(0, C.phases.length - 1))}"><span class="day">${ph ? `days ${ph.start}–${ph.start + ph.days - 1}` : ""}</span></div>
      <div class="footnote">Moving dashed lines carry doses; thickness = volume. Colour = road utilisation: blue under 60%, amber 60–98%, red saturated. Grey roads are idle in this phase. Node shade = clinic rate.</div></div>
    <div class="panel"><h3>Delivery windows</h3><div class="hint">Days between first and last dose arriving at each area. Red tick = day infection reaches the area.</div><div class="chart" id="gantt"></div></div>
  </div>
  <div class="row r11">
    <div class="panel"><h3>Bottleneck roads</h3><div class="hint">Saturated from day 0. Widening these shortens the campaign more than adding doses.</div>
      ${C.saturated.length ? `<table class="t"><thead><tr><th>Road</th><th class="n">Capacity per day</th></tr></thead><tbody>${C.saturated.map(([u, v]) => { const r = D.network.roads.find(r => (r.u === u && r.v === v) || (r.u === v && r.v === u)); return `<tr><td>${nm(u)} → ${nm(v)}</td><td class="n">${r ? Fmt.num(r.capacity * 1000) + " doses" : ""}</td></tr>`; }).join("")}</tbody></table>` : '<div class="small">No road reaches full capacity.</div>'}</div>
    <div class="panel"><h3>Campaign speed by policy</h3><div class="hint">Finishing the useful part of the campaign sooner means less wasted vaccine.</div>
      <table class="t"><thead><tr><th>Policy</th><th class="n">Days</th><th class="n">Phases</th><th class="n">Wasted</th></tr></thead><tbody>
      ${D.policies.filter(p => p.id !== "none").map(p => `<tr class="${p.id === "optimized" ? "hl" : ""}"><td><span class="dot" style="--c:${POL[p.id]}"></span>${p.name}</td><td class="n">${p.metrics.campaign_days}</td><td class="n">${p.campaign.phases.length}</td><td class="n">${Fmt.pct(p.metrics.doses_given ? p.metrics.doses_wasted / p.metrics.doses_given : 0)}</td></tr>`).join("")}</tbody></table></div>
  </div>`;
  const flows = {}; (ph ? ph.flows : []).forEach(f => flows[[f.from, f.to].sort().join("|")] = f);
  const M = makeMap($("#map3"), { net: D.network, height: 440 }, "lg");
  M.paint({
    fill: a => Color.vax(Math.min(1, (ph && ph.rates[a.id] ? ph.rates[a.id] : 0) / Math.max(1, area(a.id).admin_per_day))), marks: { depot: new Set(D.depots) },
    edge: r => { const f = flows[[r.u, r.v].sort().join("|")]; if (!f) return { color: "#9aa4b2", opacity: .55, width: 1.5 };
      const u = f.flow / f.capacity; return { color: u > .98 ? "#9b2f22" : u > .6 ? "#b9791d" : "#1f4e8c", width: 2.5 + 6 * Math.min(1, f.flow / 60), opacity: .95, flow: true }; },
    tipRows: a => { const x = area(a.id); return [["Role", x.depot ? "Depot" : "Demand area"], ["Truck lag", x.lag_days != null ? x.lag_days + " days" : "no route"], ["Clinic capacity", Fmt.num(x.admin_per_day * 1000) + "/day"],
      ["Best single route", x.route_capacity != null ? Fmt.num(x.route_capacity * 1000) + "/day" : "n/a"], ["Delivery rate now", ph && ph.rates[a.id] ? Fmt.num(ph.rates[a.id] * 1000) + "/day" : "0"]]; } });
  M.addLegend("vax", "idle", "clinic rate");
  $("#phase").oninput = e => { S.phase = +e.target.value; renderLogi(); };
  Charts.gantt($("#gantt"), rows.slice(0, 22).map(id => ({ label: nmShort(id).slice(0, 15), start: C.first_day[id], end: C.last_day[id], color: "#1f4e8c", mark: area(id).sim_arrival, title: `${nm(id)}: day ${C.first_day[id]}–${C.last_day[id]}` })),
    { max: Math.max(D.days * 0.6, ...rows.map(i => C.last_day[i])) });
}

/* ================================================================ CONTAINMENT */
function renderContain() {
  const D = S.data, el = $("#view-contain"), K = D.containment, inf = K.infections, cp = K.checkpoints;
  const prot = K.protected_population / D.total_population;
  el.innerHTML = `
  <p class="lead">Outbreak areas are the source of a flow network; every other area is connected to a sink with a capacity equal to the value of protecting it, and each road has a cost to close. By the max-flow/min-cut theorem, the cheapest set of roads separating them is the optimal lockdown boundary. It can sacrifice a low-value area rather than shut many busy roads. Raise the weight on protecting areas in the sidebar to widen the cordon.</p>
  <div class="stats">
    ${stat("Roads to close", K.closed_roads.length, "closure cost " + K.closure_cost)}
    ${stat("Areas inside cordon", K.contained.length, K.sacrificed.length ? K.sacrificed.length + " beyond the origin" : "origin only")}
    ${stat("Population protected", Fmt.pct(prot), Fmt.num(K.protected_population) + " people")}
    ${stat("Lockdown alone", "−" + Fmt.pct(Math.max(0, 1 - inf.cordon / inf.unchecked)), "infections, from day " + K.closure_day)}
    ${stat("Lockdown + vaccination", "−" + Fmt.pct(Math.max(0, 1 - inf.both / inf.unchecked)), "combined strategy")}
  </div>
  <div class="row r21">
    <div class="panel"><h3>Optimal lockdown boundary</h3><div id="map4" style="margin-top:8px"></div><div class="footnote">Red dashed = roads to close. Dark red = inside the cordon. Grey-blue = protected side.</div></div>
    <div class="panel"><h3>Strategies compared</h3><div class="hint">Infectious people over time. Lockdown from day ${K.closure_day}.</div><div class="chart" id="cCurve"></div>
      <table class="t" style="margin-top:10px"><tbody>${[["unchecked", "No action", "#7b8696"], ["cordon", "Lockdown only", "#b9791d"], ["vaccine", "Vaccination only", "#7a6aa6"], ["both", "Lockdown + vaccination", "#1f4e8c"]]
        .map(([k, l, c]) => `<tr><td><span class="dot" style="--c:${c}"></span>${l}</td><td class="n">${Fmt.num(inf[k])} infected</td><td class="n">${k === "unchecked" ? "–" : "−" + Fmt.pct(1 - inf[k] / inf.unchecked)}</td></tr>`).join("")}</tbody></table></div>
  </div>
  <div class="panel" style="margin-bottom:16px"><h3>Cost of waiting</h3><div class="hint">Share of the unchecked outbreak that still happens with a lockdown-only response, by the day the cordon takes effect.</div><div class="chart" id="timing"></div></div>
  <div class="panel"><h3>Surveillance checkpoints (vertex cover)</h3><div class="hint">Fewest areas that must host a screening checkpoint so every road is monitored at one end. This is NP-complete: exact search is exponential, the 2-approximation is linear and never worse than twice optimal.</div>
    <div class="stats" style="margin:8px 0 10px">${stat("2-approximation", cp.approx.size + " areas", "O(V+E), at most 2× optimal")}${stat("Exact optimum", cp.exact ? cp.exact.size + " areas" : "skipped", cp.exact ? Fmt.full(cp.exact.subsets_checked) + " subsets checked" : "too many areas for brute force")}</div>
    <div>${(cp.exact || cp.approx).cover.map(id => `<span class="tag">${nm(id)}</span>`).join("")}</div></div>`;
  const inside = new Set(K.contained), closed = new Set(K.closed_roads.map(r => [r.u, r.v].sort().join("|")));
  const M = makeMap($("#map4"), { net: D.network, height: 430 }, "ct");
  M.paint({ fill: a => inside.has(a.id) ? "#a8372a" : "#aeb9c6", marks: { seed: new Set(D.scenario.seeds), depot: new Set() },
    edge: r => closed.has([r.u, r.v].sort().join("|")) ? { color: "#9b2f22", width: 4, dash: "7 5", opacity: 1 } : { color: "#7b8696", opacity: .6 },
    tipRows: a => [["Zone", inside.has(a.id) ? (D.scenario.seeds.includes(a.id) ? "Outbreak origin" : "Inside cordon") : "Protected"], ["Population", Fmt.num(a.population)]] });
  Charts.line($("#timing"), { height: 190, xLabel: "Lockdown day", xFmt: i => (K.timing[i] || {}).day, ymax: 1, yFmt: v => Fmt.pct(v),
    series: [{ name: "Infections remaining", color: "#b9791d", width: 2.5, area: true, values: K.timing.map(t => t.infections / inf.unchecked) }] });
  Charts.line($("#cCurve"), { height: 220, marker: K.closure_day, series: [["unchecked", "No action", "#7b8696"], ["cordon", "Lockdown only", "#b9791d"], ["vaccine", "Vaccination only", "#7a6aa6"], ["both", "Lockdown + vaccination", "#1f4e8c"]]
    .map(([k, l, c]) => ({ name: l, color: c, values: K.curves[k], width: k === "both" ? 2.8 : 1.8 })) });
}

/* ================================================================ ALGORITHMS LAB */
async function renderLab() {
  const el = $("#view-lab");
  if (!el.dataset.init) {
    el.dataset.init = 1;
    el.innerHTML = `<p class="lead">Each classical algorithm is implemented from scratch and used as an engine in the planner. This page runs them side by side on the selected dataset using its own “doses required” per area (whole-area decisions), so correctness, solution quality and running time can be compared directly.</p>
    <div class="panel" style="margin-bottom:16px"><div class="row r11" style="margin:0 0 12px">
      <div class="fld" style="margin:0"><label>Dose supply, share of total demand <b id="v_lab_ratio">40%</b></label><input type="range" id="lab_ratio" min="0.05" max="0.95" step="0.05" value="0.4"></div>
      <div class="fld" style="margin:0"><label>Must serve areas with risk at least <b id="v_lab_risk">0.80</b></label><input type="range" id="lab_risk" min="0.3" max="1" step="0.05" value="0.8"></div></div>
      <div class="toolbar" style="margin:0"><button class="btn sm" id="labRun">Re-run algorithms</button><button class="btn sm" id="benchRun">Run timing benchmark</button></div></div>
    <div id="labOut"></div><div id="benchOut"></div>`;
    $("#lab_ratio").oninput = e => $("#v_lab_ratio").textContent = Fmt.pct(+e.target.value);
    $("#lab_risk").oninput = e => $("#v_lab_risk").textContent = (+e.target.value).toFixed(2);
    $("#labRun").onclick = () => { S.labData = null; runLab(); };
    $("#benchRun").onclick = runBench;
  }
  if (!S.labData) await runLab(); else drawLab();
  if (S.benchData) drawBench();
}
async function runLab() {
  $("#labOut").innerHTML = '<div class="small" style="padding:20px">Running…</div>';
  try { const p = payload(); delete p.scenario; p.lab = { supply_ratio: +$("#lab_ratio").value, must_risk: +$("#lab_risk").value, seed: $("#origin").value }; S.labData = await api("/api/lab", p); drawLab(); }
  catch (e) { toast(e.message); }
}
const nm2 = id => nmShort(id);
function drawLab() {
  const L = S.labData, out = $("#labOut"), opt = Math.max(...L.allocation.map(a => a.value)), cols = ["#b9791d", "#7a6aa6", "#1f4e8c", "#5b7f3a", "#3f8a8a"];
  out.innerHTML = `
  <div class="row r21">
    <div class="panel"><h3>Allocation algorithms</h3><div class="hint">Supply ${L.supply} of ${L.total_need} (units of 1,000 doses). Value = population × risk covered.</div>
      <div class="tablewrap"><table class="t"><thead><tr><th>Algorithm</th><th class="n">Value</th><th class="n">% of best</th><th class="n">Doses</th><th class="n">Time</th><th>Complexity</th></tr></thead><tbody>
      ${L.allocation.map((a, i) => `<tr><td><span class="dot" style="--c:${cols[i]}"></span><b>${a.method}</b><div class="small" style="margin-left:16px">${a.note}</div>${a.feasible === false ? '<span class="badge no" style="margin-left:16px">infeasible</span>' : ""}</td>
        <td class="n">${Fmt.full(a.value)}</td><td class="n">${Fmt.pct(a.value / opt, 1)}</td><td class="n">${(+a.doses_used).toFixed(1)}</td><td class="n">${a.time_ms.toFixed(3)} ms</td><td class="mono small">${a.complexity}</td></tr>`).join("")}</tbody></table></div>
      <div class="footnote">Fractional greedy is an upper bound (it may split an area). DP is the exact optimum for whole areas. Backtracking enforces that ${L.must.length} high-risk area(s) are served${L.allocation.find(a => a.stats && a.stats.nodes_explored) ? `; it explored ${Fmt.full(L.allocation.find(a => a.stats.nodes_explored).stats.nodes_explored)} nodes after pruning` : ""}.</div></div>
    <div class="panel"><h3>Areas chosen</h3><div style="margin-top:10px">${L.allocation.map((a, i) => `<div style="margin-bottom:10px"><div class="small"><span class="dot" style="--c:${cols[i]}"></span>${a.method}</div><div style="margin-top:4px">${a.names.length ? a.names.map(n => `<span class="tag">${n.replace(/\s*\(.*\)/, "")}</span>`).join("") : '<span class="small">none</span>'}</div></div>`).join("")}</div></div>
  </div>
  <div class="row r11">
    <div class="panel"><h3>Divide and conquer: merge-sort ranking</h3><div class="hint">${L.ranking.comparisons} comparisons, about n log n. Priority = population × risk.</div><div class="chart" id="rankChart"></div></div>
    <div class="panel"><h3>Divide and conquer: regional split</h3><div class="hint">Recursive west/east halving gives vaccination zones; each node combines its children in O(1).</div>
      <div class="log"><table class="t"><thead><tr><th>Zone</th><th class="n">Areas</th><th class="n">Population</th><th>Riskiest</th></tr></thead><tbody>
      ${L.zones.filter(z => z.depth <= 2).map(z => `<tr><td style="padding-left:${10 + z.depth * 18}px">${z.label.replace("Region", "All").replace(/-/g, " ")}</td><td class="n">${z.areas.length}</td><td class="n">${Fmt.num(z.total_population)}</td><td>${nm2(z.riskiest)}</td></tr>`).join("")}</tbody></table></div></div>
  </div>
  <div class="row r11">
    <div class="panel"><h3>Traversal: BFS waves and DFS clusters</h3><div class="hint">BFS from ${nm2(L.traversal.seed)}: ${L.traversal.waves.length} waves. DFS finds ${L.traversal.components.length} connected cluster(s).</div>
      ${L.traversal.waves.map((w, i) => `<div style="margin:5px 0"><span class="badge">wave ${i}</span> ${w.map(a => `<span class="tag">${nm2(a)}</span>`).join("")}</div>`).join("")}
      ${L.traversal.components.length > 1 ? `<div class="note warn" style="margin-top:10px"><b>Cut-off clusters</b><p>${L.traversal.components.slice(1).map(c => c.map(nm2).join(", ")).join(" | ")} are disconnected from the main network.</p></div>` : ""}</div>
    <div class="panel"><h3>Maximum flow (Edmonds–Karp)</h3><div class="hint">Largest daily dose volume the roads can carry from all depots.</div>
      <div class="stats" style="margin:0 0 10px">${stat("Max flow", Fmt.num(L.max_flow.value * 1000) + "/day", "of " + Fmt.num(L.max_flow.demand * 1000) + " demand")}${stat("Augmenting paths", L.max_flow.paths, "found by BFS")}</div>
      <div class="small">Min-cut bottleneck roads: ${L.max_flow.cut_roads.length ? L.max_flow.cut_roads.map(c => `${nm2(c[0])}–${nm2(c[1])}`).join(", ") : "none; all demand is deliverable"}</div></div>
  </div>
  <div class="row r11">
    <div class="panel"><h3>NP-complete: vertex cover</h3><div class="stats" style="margin:10px 0 0">${stat("2-approximation", L.vertex_cover.approx.size, "linear time")}${stat("Exact (brute force)", L.vertex_cover.exact ? L.vertex_cover.exact.size : "n/a", L.vertex_cover.exact ? Fmt.full(L.vertex_cover.exact.subsets_checked) + " subsets" : "too large")}</div></div>
    <div class="panel" id="vcPanel"><h3>Exact vs approximate scaling</h3><div class="hint">Run the timing benchmark to see the exponential blow-up.</div></div>
  </div>`;
  Charts.hbars($("#rankChart"), L.ranking.order.slice(0, 10).map(r => ({ label: r.name.replace(/\s*\(.*\)/, "").slice(0, 16), value: r.priority, color: "#1f4e8c" })), { labelW: 120 });
  out.insertAdjacentHTML("beforeend", planningPanels(L));
}

/* new planning algorithms: structure, routing, hubs, teams, expiry */
const km = v => v >= 1e9 ? "unreachable" : Fmt.full(v) + " km";
const tags = ids => ids.length ? ids.map(a => `<span class="tag">${nm2(a)}</span>`).join("") : '<span class="small">none</span>';
const route = ids => ids.map(nm2).join(" → ");
const better = (a, b) => b > 0 ? `${Fmt.pct((b - a) / b, 0)} shorter` : "";
function cmpTable(rows) {
  return `<div class="tablewrap"><table class="t"><thead><tr><th>Method</th><th class="n">Result</th><th class="n">Time</th><th>Guarantee</th></tr></thead><tbody>
    ${rows.filter(Boolean).map(r => `<tr><td><b>${r[0]}</b></td><td class="n">${r[1]}</td><td class="n" style="white-space:nowrap">${r[2] == null ? "–" : (+r[2]).toFixed(3) + " ms"}</td><td class="small">${r[3]}</td></tr>`).join("")}</tbody></table></div>`;
}
function planningPanels(L) {
  const st = L.structure, ro = L.routing, f = L.facility, a = L.assignment, sc = L.scheduling, tsp = ro.tsp, vrp = ro.vrp;
  const col = st.coloring;
  const above = (x, opt) => Fmt.pct(x / Math.max(opt, 1e-9) - 1, 0) + " above optimal";
  return `
  <div class="row r11">
    <div class="panel"><h3>Weak points: bridges and articulation points (Tarjan)</h3><div class="hint">One DFS with low-link values, O(V + E). Losing any of these cuts part of the network off from the rest.</div>
      <div class="stats" style="margin:0 0 10px">${stat("Bridge roads", st.bridges.length, "single road links")}${stat("Articulation areas", st.articulation_points.length, "single-point failures")}</div>
      <div class="small" style="margin-bottom:6px">Bridges: ${st.bridges.length ? st.bridges.map(b => `${nm2(b[0])}–${nm2(b[1])}`).join(", ") : "none: every road has a backup route"}</div>
      <div class="small">Articulation areas: ${st.articulation_points.length ? st.articulation_points.map(nm2).join(", ") : "none"}</div></div>
    <div class="panel"><h3>Cold-chain backbone: minimum spanning tree</h3><div class="hint">The shortest set of roads that still connects every area: the roads to keep open during a lockdown.</div>
      <div class="stats" style="margin:0 0 10px">${stat("Backbone", Fmt.full(st.mst.total_km) + " km", Fmt.pct(st.mst.total_km / Math.max(st.mst.all_roads_km, 1)) + " of all road km")}${stat("Roads kept", st.mst.roads.length, st.mst.components > 1 ? st.mst.components + " separate trees" : "one connected tree")}</div>
      ${cmpTable([["Kruskal (union-find)", Fmt.full(st.mst.total_km) + " km", st.mst.kruskal_ms, "Exact, O(E log E)"], ["Prim (heap)", Fmt.full(st.mst.prim_total_km) + " km", st.mst.prim_ms, "Exact, O(E log V); must match Kruskal"]])}</div>
  </div>
  <div class="row r11">
    <div class="panel"><h3>Staggered lockdowns: graph colouring</h3><div class="hint">Neighbouring areas get different rounds, so two adjacent districts are never closed at the same time.</div>
      ${cmpTable([["DSatur greedy", col.dsatur + " rounds", col.dsatur_ms, "Heuristic, O(V²)"], ["Largest-degree-first", col.largest_first + " rounds", col.largest_first_ms, "Heuristic"],
        col.exact ? ["Exact (backtracking)", col.exact.rounds + " rounds", col.exact.time_ms, Fmt.full(col.exact.nodes_explored) + " search nodes; NP-hard"] : ["Exact (backtracking)", "too large", null, "NP-hard; run only up to 12 areas"]])}
      <div style="margin-top:10px">${col.rounds.map((r, i) => `<div style="margin:4px 0"><span class="badge">round ${i + 1}</span> ${tags(r)}</div>`).join("")}</div></div>
    <div class="panel"><h3>Delivery tour: Travelling Salesman</h3><div class="hint">One truck from ${nm2(tsp.depot)} visits the ${tsp.stops.length - 1} highest-priority clinics and returns. Distances follow the roads.</div>
      ${tsp.exact ? cmpTable([["Held–Karp DP", km(tsp.exact.length), tsp.exact.time_ms, "Exact, O(n² 2ⁿ); " + Fmt.full(tsp.exact.states) + " DP states"],
        ["Nearest neighbour", km(tsp.nearest.length), tsp.nearest.time_ms, "No guarantee; " + above(tsp.nearest.length, tsp.exact.length)],
        ["Nearest neighbour + 2-opt", km(tsp.two_opt.length), tsp.two_opt.time_ms, tsp.two_opt.swaps + " segment reversals; " + above(tsp.two_opt.length, tsp.exact.length)]])
        + `<div class="small" style="margin-top:8px"><b>Optimal tour:</b> ${route(tsp.exact.tour)}</div>` : '<div class="small">Not enough reachable clinics for a tour.</div>'}</div>
  </div>
  <div class="row r11">
    <div class="panel"><h3>Truck fleet: vehicle routing (Clarke–Wright savings)</h3><div class="hint">Every reachable clinic gets its doses; each truck carries up to ${Fmt.full(vrp.capacity)} units (1,000 doses). Routes are merged while the load fits.</div>
      <div class="stats" style="margin:0 0 10px">${stat("Routes", vrp.routes.length, vrp.merges + " merges")}${stat("Total distance", km(vrp.total), better(vrp.total, vrp.round_trips) + " than one trip per clinic")}</div>
      <div class="log"><table class="t"><thead><tr><th>Route</th><th class="n">Load</th><th class="n">Length</th></tr></thead><tbody>
      ${vrp.routes.map((r, i) => `<tr><td class="small">${route(r)}</td><td class="n">${Fmt.full(vrp.loads[i])}</td><td class="n">${km(vrp.lengths[i])}</td></tr>`).join("")}</tbody></table></div>
      ${vrp.unrouted.length ? `<div class="note warn" style="margin-top:10px"><b>Too big for one truck</b><p>${vrp.unrouted.map(nm2).join(", ")} need more than one truckload.</p></div>` : ""}</div>
    <div class="panel"><h3>Medical team assignment: Hungarian method</h3><div class="hint">${a.teams.length} teams (two per depot) go to the ${a.targets.length} highest-priority districts, minimising total travel.</div>
      ${a.hungarian ? cmpTable([["Hungarian", km(a.hungarian.cost), a.hungarian.time_ms, "Exact, O(n² m)"], ["Greedy (nearest free district)", km(a.greedy.cost), a.greedy.time_ms, a.greedy.cost > a.hungarian.cost + 1e-6 ? Fmt.pct(a.greedy.cost / a.hungarian.cost - 1, 0) + " more travel" : "Optimal here, but not in general"]])
        + `<div class="log" style="margin-top:8px"><table class="t"><thead><tr><th>Team from</th><th>District</th><th class="n">Distance</th></tr></thead><tbody>${a.hungarian.pairs.map(p => `<tr><td>${nm2(p[0])}</td><td>${nm2(p[1])}</td><td class="n">${km(p[2])}</td></tr>`).join("")}</tbody></table></div>` : '<div class="small">No districts to assign.</div>'}</div>
  </div>
  <div class="row r11">
    <div class="panel"><h3>Vaccination hubs: k-center</h3><div class="hint">Open ${f.k_center.k} hubs so the worst-served area is as close as possible to one. NP-hard; farthest-first is within 2× of optimal.</div>
      ${cmpTable([["Farthest-first greedy", km(f.k_center.greedy.radius), f.k_center.greedy.time_ms, "2-approximation, O(k n)"],
        f.k_center.exact ? ["Exact (all combinations)", km(f.k_center.exact.radius), f.k_center.exact.time_ms, Fmt.full(f.k_center.exact.combinations) + " combinations tried"] : ["Exact (all combinations)", "too large", null, "Skipped: too many combinations"]])}
      <div class="small" style="margin-top:8px"><b>Greedy hubs:</b> ${tags(f.k_center.greedy.centres)}</div>
      ${f.k_center.exact ? `<div class="small" style="margin-top:4px"><b>Optimal hubs:</b> ${tags(f.k_center.exact.centres)}</div>` : ""}</div>
    <div class="panel"><h3>Screening checkpoints: set cover</h3><div class="hint">A checkpoint screens every area within ${km(f.set_cover.radius)} by road. Choose the fewest checkpoints that screen every area.</div>
      ${cmpTable([["Greedy (most new areas)", f.set_cover.greedy.size + " checkpoints", f.set_cover.greedy.time_ms, "Within ×" + f.set_cover.greedy.ratio_bound + " (harmonic bound)"],
        f.set_cover.exact ? ["Exact (brute force)", f.set_cover.exact.size + " checkpoints", f.set_cover.exact.time_ms, Fmt.full(f.set_cover.exact.subsets_checked) + " subsets; NP-hard"] : ["Exact (brute force)", "too large", null, "NP-hard; run only up to 20 sites"]])}
      <div class="small" style="margin-top:8px"><b>Greedy checkpoints:</b> ${tags(f.set_cover.greedy.sites)}</div></div>
  </div>
  <div class="row r11">
    <div class="panel"><h3>Shipping before expiry: deadline scheduling</h3><div class="hint">${sc.batches} batches, one dispatch per day, shelf life ${sc.shelf_days} days minus travel time. Value = population × risk.</div>
      ${cmpTable([["Greedy by value (union-find slots)", Fmt.pct(sc.greedy.value / Math.max(sc.total_value, 1)) + " of value", sc.greedy.time_ms, "Optimal (matroid greedy), O(n log n)"],
        ["Earliest deadline first", Fmt.pct(sc.edf.value / Math.max(sc.total_value, 1)) + " of value", sc.edf.time_ms, "Ships many batches, ignores value"],
        sc.exact ? ["Exact (brute force)", Fmt.pct(sc.exact.value / Math.max(sc.total_value, 1)) + " of value", sc.exact.time_ms, "Confirms the greedy is optimal"] : null])}
      <div class="small" style="margin-top:8px"><b>Expire under greedy:</b> ${tags(sc.greedy.expired)}</div></div>
    <div class="panel"><h3>Which method when</h3><div class="hint">Exact methods give the best answer but explode on big inputs; approximations trade a little quality for speed.</div>
      <div class="note"><b>Polynomial and exact</b><p>Tarjan, Kruskal, Prim, Hungarian, deadline scheduling: always use them.</p></div>
      <div class="note warn"><b>NP-hard: exact only when small</b><p>TSP (Held–Karp), k-center, set cover, colouring: brute force or DP for a dozen items, heuristics beyond that.</p></div>
      <div class="note win"><b>Approximation with a guarantee</b><p>k-center greedy (≤ 2×), set cover greedy (≤ ln n + 1), knapsack FPTAS (≥ 1 − ε of optimal).</p></div></div>
  </div>`;
}
async function runBench() {
  const b = $("#benchRun"); b.disabled = true; b.textContent = "Benchmarking…";
  try { S.benchData = await api("/api/benchmark", { sizes: [10, 20, 40, 80, 120] }); drawBench(); } catch (e) { toast(e.message); }
  b.disabled = false; b.textContent = "Run timing benchmark";
}
function drawBench() {
  const B = S.benchData, algos = Object.keys(B.complexity), sizes = [...new Set(B.rows.map(r => r.n))].sort((a, b) => a - b);
  const pal = ["#1f4e8c", "#b9791d", "#7a6aa6", "#3f8a8a", "#9b2f22", "#5b7f3a", "#c0678b", "#6b7a8f", "#8a6a3a", "#2f7aa8", "#a85c2f", "#4d4d4d"];
  const series = algos.map((a, i) => ({ name: a, color: pal[i % pal.length], width: 1.8,
    values: sizes.map(n => { const r = B.rows.find(x => x.algorithm === a && x.n === n); return r ? Math.log10(Math.max(r.time_ms, 0.001)) + 3 : null; }) }));
  $("#benchOut").innerHTML = `<div class="panel"><h3>Measured running time vs input size (log scale)</h3><div class="hint">Areas: ${sizes.join(", ")}. Exponential algorithms stop where they become impractical.</div>
    <div class="chart" id="benchChart"></div>
    <div class="tablewrap"><table class="t" style="margin-top:12px"><thead><tr><th>Algorithm</th><th>Complexity</th>${sizes.map(n => `<th class="n">n = ${n}</th>`).join("")}</tr></thead><tbody>
    ${algos.map((a, i) => `<tr><td><span class="dot" style="--c:${pal[i % pal.length]}"></span>${a}</td><td class="mono small">${B.complexity[a]}</td>${sizes.map(n => { const r = B.rows.find(x => x.algorithm === a && x.n === n); return `<td class="n">${r ? r.time_ms.toFixed(2) + " ms" : "–"}</td>`; }).join("")}</tr>`).join("")}</tbody></table></div></div>`;
  Charts.line($("#benchChart"), { height: 290, xLabel: "n =", xFmt: i => sizes[i] ?? i, series, yFmt: v => { const ms = Math.pow(10, v - 3); return ms >= 1000 ? (ms / 1000).toFixed(0) + " s" : ms >= 1 ? ms.toFixed(0) + " ms" : ms.toFixed(2) + " ms"; } });
  const vc = B.vertex_cover;
  $("#vcPanel").innerHTML = `<h3>Exact vs approximate scaling</h3><div class="hint">Time (ms) as the graph grows; brute force doubles with each extra vertex.</div><div class="chart" id="vcChart"></div>`;
  Charts.line($("#vcChart"), { height: 200, xLabel: "n =", xFmt: i => vc[i] ? vc[i].n : i, series: [
    { name: "Exact (2ⁿ)", color: "#9b2f22", values: vc.map(r => r.exact_ms), width: 2.4 }, { name: "2-approximation", color: "#1f4e8c", values: vc.map(r => r.approx_ms), width: 2.4 }] });
}

/* ---------------------------------------------------------------- import / export / boot */
function exportNetwork() {
  if (!S.net) return;
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(S.net, null, 2)], { type: "application/json" })); a.download = "network.json"; a.click();
}
async function importNetwork(files) {
  try {
    files = [...files];
    const csvs = files.filter(f => /\.csv$/i.test(f.name) || f.type === "text/csv");
    let j, label;
    if (csvs.length) {
      // two spreadsheets: tell them apart by their header row
      const texts = await Promise.all(csvs.map(f => f.text()));
      const cols = t => (t.replace(/^\uFEFF/, "").split(/\r?\n/)[0] || "").toLowerCase().split(/[,;\t]/).map(c => c.trim().replace(/^"|"$/g, ""));
      const isRoads = t => { const c = cols(t); return c.some(x => ["from", "u", "source"].includes(x)) && c.some(x => ["to", "v", "target"].includes(x)); };
      const ri = texts.findIndex(isRoads), ai = texts.findIndex((t, i) => i !== ri && !isRoads(t));
      if (csvs.length !== 2 || ai < 0 || ri < 0 || ai === ri)
        throw new Error("Choose both CSV files together: areas.csv (id, population, risk, ...) and roads.csv (from, to, distance_km, capacity). Use Export ▸ CSV for a template.");
      const r = await fetch("/api/import/csv", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ areas_csv: texts[ai], roads_csv: texts[ri], name: csvs[ai].name.replace(/\.csv$/i, "") }) });
      const body = await r.json();
      if (!r.ok) throw new Error(body.errors ? "Fix these in the CSV files: " + body.errors.slice(0, 4).join(" · ") + (body.errors.length > 4 ? ` (+${body.errors.length - 4} more)` : "") : body.detail);
      j = body.network; label = j.name;
    } else {
      j = JSON.parse(await files[0].text()); label = j.name || files[0].name;
      if (!Array.isArray(j.areas) || !Array.isArray(j.roads)) throw new Error("File needs “areas” and “roads” arrays (use Export ▸ Network for the format).");
    }
    S.custom = j;
    let opt = $("#dataset option[value=__custom]"); if (!opt) { opt = document.createElement("option"); opt.value = "__custom"; $("#dataset").appendChild(opt); }
    opt.textContent = "Imported: " + label; $("#dataset").value = "__custom";
    await loadNetwork(false); run();
  } catch (e) { toast(e.message); }
}
function download(name, text, type) {
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
async function exportCsv() {
  try {
    const p = payload(); delete p.scenario;
    const c = await api("/api/export/csv", p);
    download("areas.csv", c.areas_csv, "text/csv"); setTimeout(() => download("roads.csv", c.roads_csv, "text/csv"), 400);
  } catch (e) { toast(e.message); }
}
function openReport() {
  // hand the current setup to the report page (localStorage avoids huge URLs for imported networks)
  try { localStorage.setItem("epiroute_report", JSON.stringify(payload())); } catch (e) { return toast("Could not prepare the report: " + e.message); }
  window.open("/report", "_blank");
}
async function importHospitalCsv(file) {
  try {
    const net = parseHospitalCsv(await file.text(), file.name);
    S.custom = net;
    let opt = $("#dataset option[value=__custom]"); if (!opt) { opt = document.createElement("option"); opt.value = "__custom"; $("#dataset").appendChild(opt); }
    opt.textContent = "Hospital CSV: " + file.name; $("#dataset").value = "__custom";
    $("#genBox").style.display = "none";
    await loadNetwork(false); run();
    toast(`Loaded ${net.areas.length} hospitals & ${net.roads.length} road links from ${file.name}`);
  } catch (e) { toast(e.message); }
}
async function boot() {
  bindSliders();
  $$(".tab").forEach(t => t.onclick = () => showView(t.dataset.v));
  $("#run").onclick = run; $("#exportNet").onclick = exportNetwork; $("#exportCsv").onclick = exportCsv; $("#reportBtn").onclick = openReport;
  $("#downloadReportBtn").onclick = () => downloadFullReport(true);
  $("#sampleCsvBtn").onclick = downloadSampleHospitalCsv;
  $$("#exportMenu .menu-list button").forEach(b => b.addEventListener("click", () => $("#exportMenu").open = false));
  document.addEventListener("click", e => { if (!e.target.closest("#exportMenu")) $("#exportMenu").open = false; });
  $("#importBtn").onclick = () => $("#importFile").click();
  $("#importFile").onchange = e => { if (e.target.files.length) importNetwork(e.target.files); e.target.value = ""; };
  $("#importCsvBtn").onclick = () => $("#importCsvFile").click(); $("#importCsvFile").onchange = e => e.target.files[0] && importHospitalCsv(e.target.files[0]);
  $("#lang").value = savedPref("epiroute_lang", "en"); applyLang($("#lang").value); $("#lang").onchange = e => applyLang(e.target.value);
  $("#themeBtn").onclick = () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  S.datasets = await api("/api/datasets");
  $("#dataset").innerHTML = S.datasets.map(d => `<option value="${d.id}">${d.name}</option>`).join("") + `<option value="__gen">Generate a random region</option>`;
  const q = new URLSearchParams(location.search);
  const hasHosp = S.datasets.some(d => d.id === "hospital_surveillance_network");
  $("#dataset").value = q.get("dataset") || (hasHosp ? "hospital_surveillance_network" : "maharashtra_districts");
  $("#dataset").onchange = async () => { $("#genBox").style.display = $("#dataset").value === "__gen" ? "" : "none"; await loadNetwork(false); run(); };
  for (const k of ["genN", "genSeed"]) $("#" + k).onchange = async () => { await loadNetwork(false); run(); };
  await loadNetwork(false);
  window.addEventListener("resize", () => { clearTimeout(S._rs); S._rs = setTimeout(() => S.data && renderAll(), 250); });
  run();
}
boot().catch(e => toast(e.message));
