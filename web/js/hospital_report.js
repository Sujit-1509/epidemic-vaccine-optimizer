/* EpiRoute: Hospital CSV ingestion & Comprehensive Executive Report generator. */

function parseCsvLine(line) {
  const out = [];
  let cur = "", inQ = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (inQ && line[i + 1] === '"') { cur += '"'; i++; }
      else inQ = !inQ;
    } else if (ch === "," && !inQ) {
      out.push(cur.trim()); cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur.trim());
  return out;
}

function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371, toRad = d => d * Math.PI / 180;
  const dLat = toRad(lat2 - lat1), dLon = toRad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return Math.max(5, Math.round(2 * R * Math.asin(Math.sqrt(a))));
}

function parseHospitalCsv(text, filename) {
  const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  if (lines.length < 3) throw new Error("Hospital CSV needs a header row and at least 2 hospital/city rows.");
  const headers = parseCsvLine(lines[0]).map(h => h.toLowerCase().replace(/\s+/g, "_"));
  const idx = (...names) => names.map(n => headers.indexOf(n)).find(i => i >= 0) ?? -1;

  const iId = idx("id", "hospital_id", "code");
  const iName = idx("name", "hospital_name", "city", "area");
  const iPop = idx("population", "catchment_population", "pop");
  const iRisk = idx("risk", "risk_score", "positivity_rate");
  const iBeds = idx("beds", "total_beds");
  const iIcu = idx("icu_beds", "icu");
  const iCases = idx("active_cases", "cases", "admissions");
  const iLat = idx("lat", "latitude", "y");
  const iLon = idx("lon", "lng", "longitude", "x");
  const iWh = idx("warehouse", "depot", "is_depot");

  if (iName < 0 || iPop < 0) {
    throw new Error("CSV must include at least 'name' and 'population' columns (click 'Sample Hospital CSV' for the template).");
  }

  const areas = [];
  const warehouses = [];
  const seenIds = new Set();

  for (let r = 1; r < lines.length; r++) {
    const cols = parseCsvLine(lines[r]);
    if (cols.length < 2) continue;
    const name = cols[iName] || `Hospital ${r}`;
    const pop = Math.max(1000, Math.round(parseFloat(cols[iPop]) || 100000));
    let id = (iId >= 0 && cols[iId]) ? cols[iId].replace(/[^A-Za-z0-9_-]/g, "").toUpperCase() : `HOSP_${r}`;
    while (seenIds.has(id)) id += "_" + r;
    seenIds.add(id);

    const beds = iBeds >= 0 && cols[iBeds] !== "" ? Math.max(0, Math.round(parseFloat(cols[iBeds]) || 0)) : null;
    const icu_beds = iIcu >= 0 && cols[iIcu] !== "" ? Math.max(0, Math.round(parseFloat(cols[iIcu]) || 0)) : null;
    const active_cases = iCases >= 0 && cols[iCases] !== "" ? Math.max(0, Math.round(parseFloat(cols[iCases]) || 0)) : null;

    let risk = iRisk >= 0 && cols[iRisk] !== "" ? parseFloat(cols[iRisk]) : NaN;
    if (!Number.isFinite(risk)) {
      risk = active_cases != null ? Math.min(0.95, Math.max(0.2, 0.25 + (active_cases / Math.max(1, beds || 500)) * 0.8)) : 0.5;
    }
    risk = Math.min(0.99, Math.max(0.05, risk));

    const lat = iLat >= 0 && cols[iLat] !== "" ? parseFloat(cols[iLat]) : (18.5 + (r % 5) * 0.6);
    const lon = iLon >= 0 && cols[iLon] !== "" ? parseFloat(cols[iLon]) : (73.5 + Math.floor(r / 5) * 0.8);

    const isWh = iWh >= 0 && /^(1|true|yes|y|depot)$/i.test(cols[iWh] || "");
    if (isWh) warehouses.push(id);

    areas.push({
      id, name, population: pop, risk: +risk.toFixed(3),
      doses_required: isWh ? 0 : Math.max(10, Math.round((pop * 0.02) / 1000)),
      x: lon, y: lat,
      ...(beds != null ? { beds } : {}),
      ...(icu_beds != null ? { icu_beds } : {}),
      ...(active_cases != null ? { active_cases } : {}),
    });
  }

  if (areas.length < 2) throw new Error("Need at least 2 valid hospital rows in CSV.");
  if (!warehouses.length) {
    // Pick top 2 hospitals by beds (or population) as vaccine distribution depots
    const sorted = areas.slice().sort((a, b) => (b.beds ?? b.population) - (a.beds ?? a.population));
    warehouses.push(sorted[0].id);
    if (areas.length >= 6) warehouses.push(sorted[1].id);
  }
  areas.forEach(a => { if (warehouses.includes(a.id)) a.doses_required = 0; });

  // Build connected road network: Prim's MST + 1 extra nearest neighbor per node
  const n = areas.length;
  const dist = Array.from({ length: n }, (_, i) => Array.from({ length: n }, (__, j) =>
    i === j ? 0 : haversineKm(areas[i].y, areas[i].x, areas[j].y, areas[j].x)
  ));
  const inTree = new Set([0]);
  const roadSet = new Set();
  const roads = [];
  const addRoad = (i, j) => {
    const u = areas[i].id, v = areas[j].id;
    const key = u < v ? `${u}|${v}` : `${v}|${u}`;
    if (roadSet.has(key)) return;
    roadSet.add(key);
    const cap = Math.max(50, Math.min(200, Math.round((areas[i].population + areas[j].population) / 120000)));
    roads.push({ u, v, distance_km: dist[i][j], capacity: cap });
  };
  while (inTree.size < n) {
    let bestI = -1, bestJ = -1, bestD = Infinity;
    for (const i of inTree) {
      for (let j = 0; j < n; j++) {
        if (!inTree.has(j) && dist[i][j] < bestD) { bestD = dist[i][j]; bestI = i; bestJ = j; }
      }
    }
    inTree.add(bestJ);
    addRoad(bestI, bestJ);
  }
  for (let i = 0; i < n; i++) {
    const neigh = Array.from({ length: n }, (_, j) => [dist[i][j], j]).filter(([, j]) => j !== i).sort((a, b) => a[0] - b[0]);
    for (const [, j] of neigh.slice(0, 2)) addRoad(i, j);
  }

  return {
    name: `Hospital CSV: ${filename.replace(/\.csv$/i, "")} (${areas.length} Hospitals)`,
    geo: true,
    warehouses,
    areas,
    roads,
  };
}

function downloadSampleHospitalCsv() {
  const rows = [
    ["id", "name", "population", "risk", "beds", "icu_beds", "active_cases", "lat", "lon", "warehouse"],
    ["SGH_PUN", "Sassoon General Hospital Pune", "4850000", "0.42", "1850", "210", "145", "18.52", "73.87", "yes"],
    ["KEM_MUM", "KEM Hospital Mumbai", "6800000", "0.88", "2250", "280", "610", "19.00", "72.84", "no"],
    ["JJ_MUM", "JJ Hospital Mumbai", "5640000", "0.82", "1950", "230", "490", "18.96", "72.83", "no"],
    ["CIV_THA", "Civil Hospital Thane", "5200000", "0.76", "1450", "160", "395", "19.20", "72.97", "no"],
    ["CIV_NAS", "District Civil Hospital Nashik", "3800000", "0.58", "1100", "115", "210", "20.00", "73.79", "no"],
    ["GMCH_AUR", "GMCH Hospital Aurangabad", "2950000", "0.61", "1180", "130", "190", "19.88", "75.32", "no"],
    ["AIIMS_NAG", "AIIMS Hospital Nagpur", "3100000", "0.36", "1400", "180", "88", "21.09", "79.05", "yes"],
    ["SCS_SOL", "SCSMSR General Hospital Solapur", "2800000", "0.48", "950", "95", "130", "17.66", "75.91", "no"],
  ];
  const csv = rows.map(r => r.join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = "sample_hospital_dataset.csv";
  a.click();
}

async function downloadFullReport(openPrintWindow = false) {
  if (!S.data) { toast("Please run the analysis first before downloading the report."); return; }
  const D = S.data, O = pol("optimized"), N = pol("none"), m = O.metrics, n = N.metrics, sc = D.scenario;
  const plan = D.plan || [];
  const totalDosesFixed = D.budget_units * 1000;
  const totalAllocated = plan.reduce((s, r) => s + r.doses, 0);
  const spreadRedPct = n.infections > 0 ? (m.infections_averted / n.infections) * 100 : 0;
  const peakRedPct = n.peak_infectious > 0 ? ((n.peak_infectious - m.peak_infectious) / n.peak_infectious) * 100 : 0;

  const rivals = D.policies.filter(p => ["proportional", "risk_first", "burden_first"].includes(p.id));
  const bestSimple = rivals.slice().sort((a, b) => a.metrics.infections - b.metrics.infections)[0];
  const vsBestGain = bestSimple ? (bestSimple.metrics.infections - m.infections) : 0;

  // Fetch hospital capacity & uncertainty model if available
  let hospData = null;
  try {
    const p = payload();
    p.hospital = { beds_per_1000: 1.3, icu_per_1000: 0.1 };
    const mod = await api("/api/model", p);
    hospData = mod?.hospital?.policies || null;
  } catch (e) { /* optional */ }

  const hospTotals = D.areas.reduce((acc, a) => {
    if (a.beds != null) acc.beds += a.beds;
    if (a.icu_beds != null) acc.icu += a.icu_beds;
    if (a.active_cases != null) acc.cases += a.active_cases;
    return acc;
  }, { beds: 0, icu: 0, cases: 0 });
  const hasHospMeta = hospTotals.beds > 0;

  const firstCity = plan[0];
  const top3Text = plan.slice(0, 3).map(r => `<b>#${r.rank} ${r.name}</b> (${Fmt.full(r.doses)} doses, Day ${r.first_dose_day ?? "–"})`).join(", ");
  const unallocated = D.areas.filter(a => !a.depot && !plan.some(r => r.id === a.id));
  const comb = D.containment?.infections ? ((D.containment.infections.unchecked - D.containment.infections.both) / D.containment.infections.unchecked) * 100 : null;
  const nowStr = new Date().toLocaleString();

  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>EpiRoute Executive Report · ${D.network.name}</title>
<style>
  body { font-family: "Inter", "Segoe UI", system-ui, sans-serif; color: #18212d; margin: 0; padding: 32px; background: #fff; line-height: 1.5; font-size: 13px; }
  .wrap { max-width: 980px; margin: 0 auto; }
  .top { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #1f4e8c; padding-bottom: 14px; margin-bottom: 20px; }
  .top h1 { margin: 0 0 4px; font-size: 22px; color: #163a69; }
  .top .sub { color: #5f6b7a; font-size: 12.5px; }
  .actions { display: flex; gap: 8px; }
  .btn { padding: 7px 14px; border-radius: 5px; border: 1px solid #c6ccd4; background: #f8f9fa; cursor: pointer; font-weight: 600; font-size: 12.5px; }
  .btn.pri { background: #1f4e8c; color: #fff; border-color: #1f4e8c; }
  .verdict { background: #e9eff7; border-left: 4px solid #1f4e8c; padding: 14px 16px; border-radius: 0 6px 6px 0; margin-bottom: 20px; }
  .verdict h2 { margin: 0 0 6px; font-size: 15px; color: #163a69; }
  .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 22px; }
  .kpi { border: 1px solid #dde1e6; border-radius: 6px; padding: 11px 13px; background: #f8f9fa; }
  .kpi small { display: block; color: #5f6b7a; font-size: 11.5px; font-weight: 600; }
  .kpi b { display: block; font-size: 20px; color: #18212d; margin: 3px 0 2px; }
  .kpi span { font-size: 11.5px; color: #5f6b7a; }
  h3 { font-size: 15px; color: #163a69; border-bottom: 1px solid #dde1e6; padding-bottom: 5px; margin: 22px 0 10px; }
  table { width: 100%; border-collapse: collapse; margin-bottom: 14px; font-size: 12.5px; }
  th, td { padding: 7px 9px; border-bottom: 1px solid #dde1e6; text-align: left; }
  th { background: #f3f4f6; color: #3e4a5a; font-weight: 600; font-size: 11.5px; }
  .n { text-align: right; font-variant-numeric: tabular-nums; }
  tr.hl td { background: #e9eff7; font-weight: 600; }
  .badge { display: inline-block; padding: 2px 7px; border-radius: 3px; font-size: 11px; font-weight: 600; }
  .ok { background: #e9f3ee; color: #2e6b4f; }
  .no { background: #f8ebe8; color: #9b2f22; }
  .w { background: #fbf3e4; color: #9a6212; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .box { border: 1px solid #dde1e6; border-radius: 6px; padding: 12px 14px; }
  @media print { .actions { display: none; } body { padding: 12px; } }
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div>
      <h1>EpiRoute · Outbreak Response &amp; Vaccine Allocation Report</h1>
      <div class="sub">Dataset: <b>${D.network.name}</b> · Outbreak Origin: <b>${nmShort(sc.seeds[0])}</b> · Generated: ${nowStr}</div>
    </div>
    <div class="actions">
      <button class="btn pri" onclick="window.print()">Print / Save as PDF</button>
    </div>
  </div>

  <div class="verdict">
    <h2>Executive Recommendation (First-Dose Priority &amp; Spread Reduction)</h2>
    <p style="margin:0">
      With <b>${Fmt.full(totalDosesFixed)} fixed vaccine doses</b> (${Fmt.pct(sc.budget_pct)} of ${Fmt.full(D.total_population)} population),
      the network optimizer reduces total epidemic spread by <b>${spreadRedPct.toFixed(1)}%</b> (preventing <b>${Fmt.full(Math.round(m.infections_averted))} infections</b> and <b>${Fmt.full(Math.round(m.deaths_averted))} deaths</b>, and cutting peak daily burden by <b>${peakRedPct.toFixed(1)}%</b>).
      ${firstCity ? `To maximize output, <b>${firstCity.name}</b> should receive the <b>#1 priority first dose</b> (${Fmt.full(firstCity.doses)} doses, ${((firstCity.doses / Math.max(1, totalAllocated)) * 100).toFixed(1)}% of dispatched stock, starting Day ${firstCity.first_dose_day ?? "–"}). Top priority sequence: ${top3Text}.` : ""}
    </p>
  </div>

  <div class="kpis">
    <div class="kpi"><small>Fixed Vaccine Stock</small><b>${Fmt.full(totalDosesFixed)}</b><span>${Fmt.full(totalAllocated)} doses dispatched</span></div>
    <div class="kpi"><small>Spread Reduction</small><b>${spreadRedPct.toFixed(1)}%</b><span>${Fmt.full(Math.round(m.infections_averted))} infections prevented</span></div>
    <div class="kpi"><small>Deaths Averted</small><b>${Fmt.full(Math.round(m.deaths_averted))}</b><span>at ${(sc.ifr * 100).toFixed(1)}% IFR</span></div>
    <div class="kpi"><small>Peak Burden Cut</small><b>${peakRedPct.toFixed(1)}%</b><span>${Fmt.full(Math.round(m.peak_infectious))} vs ${Fmt.full(Math.round(n.peak_infectious))} unchecked</span></div>
  </div>

  <h3>1. Fixed Input Parameters &amp; Dataset Configuration</h3>
  <div class="grid2">
    <table>
      <tbody>
        <tr><th>Dataset / Network</th><td>${D.network.name}</td></tr>
        <tr><th>Areas / Hospitals</th><td>${D.network.areas.length} nodes (${D.network.roads.length} road links)</td></tr>
        <tr><th>Total Population</th><td>${Fmt.full(D.total_population)}</td></tr>
        <tr><th>Outbreak Origin (Seed)</th><td>${nm(sc.seeds[0])} (${(sc.seed_fraction * 100).toFixed(3)}% initial)</td></tr>
        <tr><th>Vaccine Depots</th><td>${D.depots.map(nmShort).join(", ")}</td></tr>
        ${hasHospMeta ? `<tr><th>Hospital Registry Totals</th><td>${Fmt.full(hospTotals.beds)} beds · ${Fmt.full(hospTotals.icu)} ICU · ${Fmt.full(hospTotals.cases)} active cases</td></tr>` : ""}
      </tbody>
    </table>
    <table>
      <tbody>
        <tr><th>Fixed Vaccine Doses</th><td><b>${Fmt.full(totalDosesFixed)} doses</b> (${Fmt.pct(sc.budget_pct)} of pop.)</td></tr>
        <tr><th>Vaccine Efficacy / Max Coverage</th><td>${Fmt.pct(sc.efficacy)} efficacy · ${Fmt.pct(sc.max_coverage)} ceiling</td></tr>
        <tr><th>Reproduction Number (R₀) &amp; Mobility</th><td>R₀ = ${sc.r0.toFixed(1)} · Mobility = ${Fmt.pct(sc.mobility)}</td></tr>
        <tr><th>Planning Horizon / Clinic Rate</th><td>${sc.horizon} days · ${(sc.admin_rate * 100).toFixed(1)}% pop/day</td></tr>
        <tr><th>Truck Speed &amp; Lockdown Day</th><td>${sc.speed_kmpd} km/day · Cordon Day ${sc.closure_day}</td></tr>
      </tbody>
    </table>
  </div>

  <h3>2. Spread Reduction &amp; Policy Comparison (Maximizing Output)</h3>
  <table>
    <thead><tr><th>Policy</th><th class="n">Total Infected</th><th class="n">Infections Prevented</th><th class="n">Spread Reduction</th><th class="n">Deaths Averted</th><th class="n">Peak Infectious</th><th class="n">Campaign</th><th class="n">vs Best Simple Rule</th></tr></thead>
    <tbody>
      ${D.policies.map(p => {
        const mm = p.metrics;
        const red = n.infections > 0 ? (mm.infections_averted / n.infections) * 100 : 0;
        const diff = bestSimple ? (bestSimple.metrics.infections - mm.infections) : 0;
        const isRule = ["none", "proportional", "risk_first", "burden_first"].includes(p.id);
        return `<tr class="${p.id === "optimized" ? "hl" : ""}">
          <td>${p.name}</td>
          <td class="n">${Fmt.full(Math.round(mm.infections))}</td>
          <td class="n">${p.id === "none" ? "–" : Fmt.full(Math.round(mm.infections_averted))}</td>
          <td class="n">${p.id === "none" ? "0.0%" : red.toFixed(1) + "%"}</td>
          <td class="n">${p.id === "none" ? "–" : Fmt.full(Math.round(mm.deaths_averted))}</td>
          <td class="n">${Fmt.full(Math.round(mm.peak_infectious))}</td>
          <td class="n">${mm.campaign_days ? mm.campaign_days + " d" : "–"}</td>
          <td class="n">${isRule ? "–" : (diff >= 0 ? "−" : "+") + Fmt.full(Math.abs(Math.round(diff)))}</td>
        </tr>`;
      }).join("")}
    </tbody>
  </table>

  <h3>3. City-by-City First-Dose Priority &amp; Dose Allocation</h3>
  <p style="margin:0 0 8px;color:#5f6b7a">Ordered by optimizer urgency score: Rank #1 receives the first dose dispatch to maximize infections prevented across the network.</p>
  <table>
    <thead><tr><th>Rank</th><th>City / Hospital</th><th class="n">Population</th><th class="n">Doses Allocated</th><th class="n">% of Stock</th><th class="n">Coverage</th><th>Depot &amp; Route</th><th class="n">Dispatch</th><th class="n">First Dose</th><th class="n">Infection Arrives</th><th>Status</th></tr></thead>
    <tbody>
      ${plan.map(r => `<tr>
        <td><b>#${r.rank}</b></td>
        <td><b>${r.name}</b></td>
        <td class="n">${Fmt.full(r.population)}</td>
        <td class="n"><b>${Fmt.full(r.doses)}</b></td>
        <td class="n">${((r.doses / Math.max(1, totalAllocated)) * 100).toFixed(1)}%</td>
        <td class="n">${(r.coverage * 100).toFixed(1)}%</td>
        <td>${r.route.length > 1 ? r.route.map(nmShort).join(" → ") : nmShort(r.depot) + " (on site)"}</td>
        <td class="n">${dayName(r.dispatch_day)}</td>
        <td class="n"><b>${dayName(r.first_dose_day)}</b></td>
        <td class="n">${r.infection_day == null ? "Not forecast" : "Day " + r.infection_day}</td>
        <td><span class="badge ${r.status === "ahead of infection" ? "ok" : r.status === "no delivery" ? "w" : "no"}">${r.status}</span></td>
      </tr>`).join("")}
    </tbody>
  </table>
  ${unallocated.length ? `<p style="color:#5f6b7a;font-size:12px"><b>Unallocated areas (0 doses under current ${Fmt.full(totalDosesFixed)} dose limit):</b> ${unallocated.map(a => a.name).join(", ")}.</p>` : ""}

  <h3>4. Hospital Capacity, Containment &amp; Bottlenecks</h3>
  <div class="grid2">
    <div class="box">
      <b>Hospital Bed &amp; ICU Impact</b>
      ${hospData ? `<ul style="margin:8px 0 0;padding-left:18px">
        <li>Regional capacity: <b>${Fmt.full(Math.round(hospData.none.capacity.beds))}</b> beds, <b>${Fmt.full(Math.round(hospData.none.capacity.icu))}</b> ICU beds.</li>
        <li>Peak beds needed: <b>${Fmt.full(Math.round(hospData.optimized.peak_beds))}</b> (optimized) vs <b>${Fmt.full(Math.round(hospData.none.peak_beds))}</b> (unchecked).</li>
        <li>Overflow bed-days: <b>${Fmt.full(Math.round(hospData.optimized.overflow_bed_days))}</b> (optimized) vs <b>${Fmt.full(Math.round(hospData.none.overflow_bed_days))}</b> (unchecked).</li>
      </ul>` : `<p style="margin:8px 0 0;color:#5f6b7a">Open the Risk &amp; capacity tab for interactive hospital bed &amp; ambulance transfer modeling.</p>`}
    </div>
    <div class="box">
      <b>Containment Cordon &amp; Road Bottlenecks</b>
      <ul style="margin:8px 0 0;padding-left:18px">
        <li>Optimal min-cut cordon closes <b>${D.containment.closed_roads.length} roads</b> on Day ${sc.closure_day}${comb != null ? `, achieving <b>${comb.toFixed(1)}%</b> combined spread reduction with vaccination` : ""}.</li>
        <li>Saturated delivery corridors: ${O.campaign.saturated.length ? O.campaign.saturated.slice(0, 4).map(([u, v]) => nmShort(u) + "–" + nmShort(v)).join(", ") : "None"}.</li>
      </ul>
    </div>
  </div>

  <h3>5. Algorithmic &amp; Mathematical Methodology</h3>
  <p style="color:#3e4a5a;margin:0">
    <b>1) SEIR Metapopulation Model:</b> Coupled compartmental ODEs across all nodes weighted by inter-area mobility.<br>
    <b>2) CELF Submodular Greedy + Exchange Search:</b> Evaluates marginal infections prevented per dose chunk (${D.optimizer.stats.simulations} simulations run) with (1 − 1/e) approximation guarantee.<br>
    <b>3) Min-Cost Flow Delivery Scheduling:</b> Routes daily vaccine shipments from depots under road capacity &amp; clinic throughput constraints.<br>
    <b>4) Edmonds–Karp Max-Flow / Min-Cut:</b> Computes optimal containment lockdown boundaries and hospital patient transfer capacity.
  </p>
</div>
</body>
</html>`;

  const slug = D.network.name.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
  const blob = new Blob([html], { type: "text/html" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `EpiRoute_Report_${slug}.html`;
  a.click();

  if (openPrintWindow) {
    const w = window.open("", "_blank");
    if (w) { w.document.write(html); w.document.close(); }
  }
}