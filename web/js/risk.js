/* EpiRoute "Risk & capacity" tab: uncertainty, hospitals, priority groups, vaccine products, supply, calibration. */
const RISK = { data: null, key: "", cal: null, busy: false };

function riskParams() {
  return { runs: +$("#rk_runs").value, spread: +$("#rk_spread").value, noise: $("#rk_noise").checked,
           elderly_share: +$("#rk_elderly").value,
           hospital: { beds_per_1000: +$("#rk_beds").value, hosp_rate: +$("#rk_hosp").value } };
}

function renderRisk() {
  const el = $("#view-risk");
  if (!el.dataset.init) {
    el.dataset.init = 1;
    el.innerHTML = `<p class="lead">The other tabs show one expected outcome. This tab asks how sure that outcome is, whether hospitals cope, who is protected, which vaccine to use, how fast the factory must be, and whether the model fits real case data.</p>
    <div class="panel" style="margin-bottom:16px"><div class="row" style="grid-template-columns:repeat(auto-fit,minmax(190px,1fr));margin:0 0 12px">
      <div class="fld" style="margin:0"><label>Monte Carlo runs <b id="v_rk_runs">60</b></label><input type="range" id="rk_runs" min="20" max="200" step="10" value="60"></div>
      <div class="fld" style="margin:0"><label>Parameter uncertainty <b id="v_rk_spread">±15%</b></label><input type="range" id="rk_spread" min="0" max="0.4" step="0.05" value="0.15"></div>
      <div class="fld" style="margin:0"><label>Hospital beds per 1,000 <b id="v_rk_beds">1.3</b></label><input type="range" id="rk_beds" min="0.5" max="5" step="0.1" value="1.3"></div>
      <div class="fld" style="margin:0"><label>Infections needing a bed <b id="v_rk_hosp">3.0%</b></label><input type="range" id="rk_hosp" min="0.005" max="0.1" step="0.005" value="0.03"></div>
      <div class="fld" style="margin:0"><label>Population aged 60+ <b id="v_rk_elderly">10%</b></label><input type="range" id="rk_elderly" min="0.04" max="0.25" step="0.01" value="0.10"></div></div>
      <div class="toolbar" style="margin:0"><label class="small" style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="rk_noise" checked> Random chance (binomial noise)</label>
        <button class="btn sm primary" id="rk_run">Re-run analysis</button></div></div>
    <div id="riskOut"><div class="small" style="padding:20px">Running…</div></div>
    <div id="calOut"></div>`;
    const fmt = { rk_runs: v => v, rk_spread: v => "±" + Math.round(v * 100) + "%", rk_beds: v => (+v).toFixed(1),
                  rk_hosp: v => (v * 100).toFixed(1) + "%", rk_elderly: v => Math.round(v * 100) + "%" };
    for (const [k, f] of Object.entries(fmt)) $("#" + k).oninput = e => $("#v_" + k).textContent = f(+e.target.value);
    $("#rk_run").onclick = () => loadRisk(true);
    drawCalibrationShell();
  }
  const key = JSON.stringify([payload(), riskParams()]);
  if (!RISK.data || RISK.key !== key) loadRisk(false); else drawRisk();
}

async function loadRisk(force) {
  if (RISK.busy) return;
  const p = payload(), params = riskParams(), key = JSON.stringify([p, params]);
  if (!force && RISK.data && RISK.key === key) return drawRisk();
  RISK.busy = true;
  const b = $("#rk_run"); b.disabled = true; b.textContent = "Running…";
  try { p.model = params; RISK.data = await api("/api/model", p); RISK.key = key; drawRisk(); }
  catch (e) { toast(e.message); }
  RISK.busy = false; b.disabled = false; b.textContent = "Re-run analysis";
}

const pname = id => (RISK.data.policies.find(p => p.id === id) || { name: id }).name;

function drawRisk() {
  const D = RISK.data, U = D.uncertainty, H = D.hospital.policies, cmp = U.comparison;
  const show = ["none", cmp ? cmp.rival : "proportional", "optimized"];
  const dayFmt = i => i * D.stride;
  const pct3 = q => `${Fmt.num(q.p10)} – ${Fmt.num(q.p90)}`;
  const opt = U.policies.optimized, none = U.policies.none;
  const g = D.groups.strategies, gBest = g.reduce((a, b) => a.deaths < b.deaths ? a : b), gProp = g.find(s => s.strategy === "proportional");
  const vBest = D.vaccines.reduce((a, b) => a.averted > b.averted ? a : b);
  const sRows = D.supply.rows, s0 = sRows[0];
  $("#riskOut").innerHTML = `
  <div class="row r21">
    <div class="panel"><h3>How sure are we? Monte Carlo uncertainty</h3><div class="hint">${U.runs} outbreaks with R0 between ${U.r0.p10.toFixed(2)} and ${U.r0.p90.toFixed(2)} (P10–P90)${U.noise ? ", plus random chance" : ""}. Lines are medians; shading is the P10–P90 range of people infectious.</div>
      <div class="chart" id="mcChart"></div></div>
    <div class="panel"><h3>Policy results across all runs</h3>
      ${cmp ? `<div class="note win"><b>Optimizer vs ${pname(cmp.rival)}</b><p>Fewer infections in <strong>${Fmt.pct(cmp.win_share)}</strong> of runs; it averts ${Fmt.num(cmp.averted.p50)} more (P10–P90: ${Fmt.num(cmp.averted.p10)} to ${Fmt.num(cmp.averted.p90)}). Every policy faces the same outbreaks, so this is a fair comparison.</p></div>` : ""}
      <div class="tablewrap"><table class="t"><thead><tr><th>Policy</th><th class="n">Infections (median)</th><th class="n">P10 – P90</th><th class="n">Deaths (median)</th></tr></thead><tbody>
      ${D.policies.map(p => { const r = U.policies[p.id]; return `<tr><td><span class="dot" style="--c:${POL[p.id]}"></span>${p.name}</td><td class="n">${Fmt.num(r.infections.p50)}</td><td class="n small">${pct3(r.infections)}</td><td class="n">${Fmt.num(r.deaths.p50)}</td></tr>`; }).join("")}</tbody></table></div></div>
  </div>
  <div class="row r21">
    <div class="panel"><h3>Hospital beds needed vs available</h3><div class="hint">${Fmt.pct(D.hospital.params.hosp_rate, 1)} of infections need a bed ${D.hospital.params.onset_days} days later for ${D.hospital.params.stay_days} days. Capacity: ${Fmt.num(H.none.capacity.beds)} beds (${D.hospital.params.beds_per_1000} per 1,000), ${Fmt.num(H.none.capacity.icu)} ICU beds.</div>
      <div class="chart" id="bedChart"></div></div>
    <div class="panel"><h3>Overflow and transfers</h3>
      <div class="stats" style="margin:0 0 10px">${stat("Peak beds (optimized)", Fmt.num(H.optimized.peak_beds), Fmt.pct(H.optimized.peak_beds / Math.max(H.optimized.capacity.beds, 1)) + " of capacity")}${stat("Overflow bed-days", Fmt.num(H.optimized.overflow_bed_days), "vs " + Fmt.num(H.none.overflow_bed_days) + " unvaccinated")}</div>
      <div class="small" style="margin-bottom:8px">${H.optimized.first_overflow_day == null ? "Hospitals never overflow under the optimized plan." : `First overflow on <b>day ${H.optimized.first_overflow_day}</b>; ${H.optimized.areas_overflowing.length} of ${S.data.areas.length} areas overflow at some point.`}</div>
      <div class="note"><b>Transfers at the peak (max flow)</b><p>${transferText(H.optimized.transfers_at_peak)}</p></div></div>
  </div>
  <div class="row">
    <div class="panel"><h3>Who gets vaccinated first? Priority groups</h3><div class="hint">Same doses and outbreak (optimized plan); only the order inside each area changes. 60+ have ${D.groups.shares.find(s => s.key === "elderly").fatality_rr}× the fatality risk; health workers ${D.groups.shares.find(s => s.key === "workers").exposure}× the exposure.</div>
      <div class="tablewrap"><table class="t"><thead><tr><th>Strategy</th><th class="n">Deaths</th>${D.groups.shares.map(s => `<th class="n">${s.name} infected</th>`).join("")}</tr></thead><tbody>
      ${g.map(s => `<tr><td><b>${s.name}</b></td><td class="n">${Fmt.num(s.deaths)}</td>${s.groups.map(x => `<td class="n">${Fmt.num(x.infections)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      <div class="footnote">${gBest.name} saves ${Fmt.num(gProp.deaths - gBest.deaths)} lives compared with vaccinating everyone equally. Post-hoc split: it changes who is infected, not how many.</div></div>
  </div>
  <div class="row">
    <div class="panel"><h3>Which vaccine? Products compared</h3><div class="hint">Same doses on the same routes. Two-dose products protect half as many people; ultra-cold doses spoil on long trips.</div>
      <div class="tablewrap"><table class="t"><thead><tr><th>Product</th><th class="n">Protection</th><th class="n">People reached</th><th class="n">Doses spoiled</th><th class="n">Infections averted</th></tr></thead><tbody>
      ${D.vaccines.map(v => `<tr${v.key === vBest.key ? ' style="background:var(--ok-soft)"' : ""}><td><b>${v.name}</b><div class="small">${v.doses === 2 ? `2 doses, ${v.interval} days apart` : "1 dose"} · ${Fmt.pct(v.wastage)} vial wastage · max ${v.max_transit_days} day trip</div></td>
        <td class="n">${v.doses === 2 ? Fmt.pct(v.first_dose_efficacy) + " → " : ""}${Fmt.pct(v.efficacy)}</td><td class="n">${Fmt.num(v.people_reached)}</td><td class="n">${Fmt.num(v.doses_spoiled)}</td><td class="n">${Fmt.num(v.averted)}</td></tr>`).join("")}</tbody></table></div></div>
  </div>
  <div class="row r11">
    <div class="panel"><h3>How fast must the factory be? Supply chain</h3><div class="hint">${Fmt.pct(D.supply.initial_stock_share)} of the doses are in the depots on day 0; the factory makes the rest at a steady rate.</div>
      <div class="tablewrap"><table class="t"><thead><tr><th>Factory makes full budget in</th><th class="n">Doses/day</th><th class="n">Campaign length</th><th class="n">Extra infections</th></tr></thead><tbody>
      ${sRows.map(r => `<tr><td>${r.days_to_produce ? r.days_to_produce + " days" : "All in stock on day 0"}</td><td class="n">${r.production_per_day ? Fmt.num(r.production_per_day) : "–"}</td><td class="n">${r.campaign_days} days</td><td class="n">${r.days_to_produce ? "+" + Fmt.num(r.infections - s0.infections) : "–"}</td></tr>`).join("")}</tbody></table></div>
      <div class="footnote">Until production falls below what the roads and clinics can handle, a slower factory costs nothing; after that every day of delay adds infections.</div></div>
    <div class="panel"><h3>What the numbers mean</h3>
      <div class="note"><b>P10 – P90</b><p>8 in 10 simulated outbreaks fall inside this range. A wide range means the decision should hold up across it, not just at the median.</p></div>
      <div class="note warn"><b>Illustrative inputs</b><p>Bed counts, fatality risks and vaccine figures are round numbers in realistic ranges. Replace them with local data before drawing conclusions.</p></div></div>
  </div>`;
  const band = id => U.policies[id].band;
  Charts.line($("#mcChart"), { height: 280, xFmt: dayFmt, series: show.map(id => ({ name: pname(id), color: POL[id], values: band(id).p50, width: id === "optimized" ? 2.6 : 1.8, band: { lo: band(id).p10, hi: band(id).p90 } })) });
  const cap = H.none.capacity.beds, n = H.none.curve.beds.length;
  Charts.line($("#bedChart"), { height: 260, xFmt: dayFmt, series: [
    { name: "Capacity", color: "#b3261e", values: Array(n).fill(cap), dash: "5 4", width: 1.6 },
    ...show.map(id => ({ name: pname(id), color: POL[id], values: H[id].curve.beds, width: id === "optimized" ? 2.6 : 1.8 }))] });
}

function transferText(t) {
  if (!t.moved && !t.unplaced) return "No area is over capacity at the peak.";
  const paths = t.paths.slice(0, 4).map(([p, b]) => `${p.map(nmShort).join(" → ")} (${Fmt.num(b)})`).join("; ");
  return `${Fmt.num(t.moved)} patients can be moved to neighbours with spare beds${paths ? ": " + paths : ""}. ${t.unplaced > 0.5 ? `<strong>${Fmt.num(t.unplaced)} still have no bed</strong>, so the whole region is short of capacity.` : "Every overflow patient finds a bed."}`;
}

/* ---------------------------------------------------------------- calibration */
function drawCalibrationShell() {
  $("#calOut").innerHTML = `<div class="panel"><h3>Does the model fit real data? Calibration</h3>
    <div class="hint">Upload daily reported cases (a CSV with one count per line, or <span class="mono">day,cases</span>). The fit finds the R0 and reporting rate that best match them, using golden-section search over R0.</div>
    <div class="toolbar" style="margin:0 0 12px"><button class="btn sm" id="calDemo">Try with demo data (true R0 = 2.2)</button><button class="btn sm" id="calUpload">Upload case CSV</button><input type="file" id="calFile" accept=".csv,.txt" style="display:none"></div>
    <div id="calResult" class="small">No data yet.</div></div>`;
  $("#calDemo").onclick = () => runCalibration({ demo: { r0: 2.2, rho: 0.3 } });
  $("#calUpload").onclick = () => $("#calFile").click();
  $("#calFile").onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    const nums = (await f.text()).split(/\r?\n/).map(l => l.split(/[,;\t]/).map(x => x.trim()).filter(Boolean)).filter(c => c.length)
      .map(c => +c[c.length - 1]).filter(v => Number.isFinite(v));
    if (nums.length < 7) return toast("Need at least 7 daily counts in the file.");
    runCalibration({ cases: nums });
    e.target.value = "";
  };
}

async function runCalibration(extra) {
  $("#calResult").textContent = "Fitting…";
  try { const p = payload(); Object.assign(p, extra); RISK.cal = await api("/api/calibrate", p); drawCalibration(); }
  catch (e) { toast(e.message); $("#calResult").textContent = "Fit failed."; }
}

function drawCalibration() {
  const C = RISK.cal;
  $("#calResult").innerHTML = `
    <div class="stats" style="margin:0 0 12px">${stat("Fitted R0", C.r0.toFixed(2), C.truth ? "true value " + C.truth.r0 : "scenario uses " + C.scenario_r0)}${stat("Reporting rate", Fmt.pct(C.rho), C.truth ? "true value " + Fmt.pct(C.truth.rho) : "share of infections reported")}${stat("Fit quality (R²)", C.r2 == null ? "–" : C.r2.toFixed(3), C.days + " days of data")}${stat("Simulations", C.evaluations, "golden-section steps")}</div>
    <div class="row r11" style="margin:0"><div><div class="small"><b>Reported cases vs fitted model</b></div><div class="chart" id="calChart"></div></div>
      <div><div class="small"><b>Fit error vs R0</b>: RMS error in cases/day. One dip, so golden-section search applies.</div><div class="chart" id="calProfile"></div></div></div>`;
  Charts.line($("#calChart"), { height: 220, series: [
    { name: "Reported", color: "#7b8696", values: C.cases, width: 1.4 }, { name: "Fitted", color: "#1f4e8c", values: C.fitted, width: 2.4 }] });
  Charts.line($("#calProfile"), { height: 220, xLabel: "R0", xFmt: i => C.profile[i] ? C.profile[i].r0.toFixed(1) : "",
    series: [{ name: "RMS error", color: "#9b2f22", values: C.profile.map(r => Math.sqrt(r.sse / C.days)), width: 2 }] });
}
