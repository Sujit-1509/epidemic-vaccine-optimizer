/* Printable outbreak response report: one page per section, ready for "Save as PDF". */
const POLC = { none: "#7b8696", proportional: "#b9791d", risk_first: "#7a6aa6", burden_first: "#3f8a8a", optimized: "#1f4e8c" };
const h = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function buildReport() {
  let payload = { dataset: "maharashtra_districts" };
  try { payload = JSON.parse(localStorage.getItem("epiroute_report")) || payload; } catch (e) { /* use the default */ }
  const r = await fetch("/api/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) { /* keep status text */ } throw new Error(m); }
  const D = await r.json();
  const name = id => (D.areas.find(a => a.id === id) || { name: id }).name.replace(/\s*\(.*\)/, "");
  const pol = Object.fromEntries(D.policies.map(p => [p.id, p]));
  const opt = pol.optimized.metrics, none = pol.none.metrics, sc = D.scenario;
  const rivals = D.policies.filter(p => !["none", "optimized"].includes(p.id));
  const best = rivals.reduce((a, b) => a.metrics.infections < b.metrics.infections ? a : b);
  const cont = D.containment;
  const settings = [["Outbreak origin", sc.seeds.map(name).join(", ")], ["Reproduction number R₀", sc.r0], ["Travel between areas", Fmt.pct(sc.mobility)],
    ["Planning horizon", sc.horizon + " days"], ["Doses available", Fmt.pct(sc.budget_pct) + " of population (" + Fmt.num(D.budget_units * 1000) + ")"],
    ["Vaccine efficacy", Fmt.pct(sc.efficacy)], ["Coverage ceiling per area", Fmt.pct(sc.max_coverage)],
    ["Clinic throughput", (sc.admin_rate * 100).toFixed(1) + "% of population per day"], ["Truck speed", sc.speed_kmpd + " km/day"],
    ["Lockdown starts", "day " + sc.closure_day]];
  const plan = D.plan.slice(0, 40);
  $("#sheet").innerHTML = `
    <h1>Outbreak response report</h1>
    <div class="meta">${h(D.network.name)} · ${D.areas.length} areas · ${Fmt.num(D.total_population)} people · generated ${new Date().toLocaleString()} by EpiRoute</div>
    <div class="kpis">
      <div><small>Infections averted</small><b>${Fmt.num(opt.infections_averted)}</b><div class="meta">${Fmt.pct(opt.infections_averted / Math.max(none.infections, 1))} of the unchecked outbreak</div></div>
      <div><small>Deaths averted</small><b>${Fmt.num(opt.deaths_averted)}</b><div class="meta">at ${Fmt.pct(sc.ifr, 1)} fatality</div></div>
      <div><small>Better than best rule</small><b>${Fmt.num(Math.max(0, best.metrics.infections - opt.infections))}</b><div class="meta">fewer infections than “${h(best.name)}”</div></div>
      <div><small>Campaign length</small><b>${opt.campaign_days} days</b><div class="meta">peak on day ${opt.peak_day}</div></div>
    </div>

    <h2>1. Scenario</h2>
    <table>${settings.map(([k, v]) => `<tr><td style="width:45%">${k}</td><td>${h(v)}</td></tr>`).join("")}</table>

    <h2>2. Policies compared</h2>
    <table><thead><tr><th>Policy</th><th class="n">Infections</th><th class="n">Deaths</th><th class="n">Averted</th><th class="n">Peak day</th><th class="n">Campaign</th><th class="n">Doses wasted</th></tr></thead><tbody>
    ${D.policies.map(p => `<tr class="${p.id === "optimized" ? "best" : ""}"><td>${h(p.name)}</td><td class="n">${Fmt.num(p.metrics.infections)}</td><td class="n">${Fmt.num(p.metrics.deaths)}</td>
      <td class="n">${Fmt.num(p.metrics.infections_averted)}</td><td class="n">${p.metrics.peak_day}</td><td class="n">${p.metrics.campaign_days} d</td><td class="n">${Fmt.num(p.metrics.doses_wasted)}</td></tr>`).join("")}
    </tbody></table>
    <div class="chart" id="curve" style="margin-top:12px"></div>
    <div class="meta">People infectious per day under each policy.</div>

    <h2>3. Action plan (network optimizer)</h2>
    <table><thead><tr><th class="n">#</th><th>Area</th><th class="n">Doses</th><th class="n">Coverage</th><th>From depot</th><th class="n">Dispatch</th><th class="n">First dose</th><th class="n">Virus arrives</th><th>Status</th></tr></thead><tbody>
    ${plan.map(p => `<tr><td class="n">${p.rank}</td><td>${h(name(p.id))}</td><td class="n">${Fmt.full(p.doses)}</td><td class="n">${Fmt.pct(p.coverage)}</td><td>${h(name(p.depot))}</td>
      <td class="n">${p.dispatch_day ?? "–"}</td><td class="n">${p.first_dose_day ?? "–"}</td><td class="n">${p.infection_day ?? "–"}</td><td>${h(p.status)}</td></tr>`).join("")}
    </tbody></table>
    ${D.plan.length > plan.length ? `<div class="meta">${D.plan.length - plan.length} more areas in the planner's Action plan tab.</div>` : ""}

    <h2>4. Containment</h2>
    <p style="font-size:12.5px">The minimum-cost cordon closes <b>${cont.closed_roads.length}</b> road(s) around ${cont.contained.length} area(s) on day ${cont.closure_day}:
      ${cont.closed_roads.length ? cont.closed_roads.map(c => `${h(name(c.u))}–${h(name(c.v))}`).join(", ") : "none"}.</p>
    <table><thead><tr><th>Strategy</th><th class="n">Infections</th><th class="n">Change vs doing nothing</th></tr></thead><tbody>
    ${[["unchecked", "Do nothing"], ["cordon", "Cordon only"], ["vaccine", "Vaccination only"], ["both", "Cordon + vaccination"]].map(([k, l]) =>
      `<tr><td>${l}</td><td class="n">${Fmt.num(cont.infections[k])}</td><td class="n">${k === "unchecked" ? "–" : "−" + Fmt.pct(1 - cont.infections[k] / Math.max(cont.infections.unchecked, 1))}</td></tr>`).join("")}
    </tbody></table>

    <h2>5. Key findings</h2>
    ${D.insights.map(i => `<div class="ins ${i.kind}"><b>${h(i.title)}</b>${h(i.text)}</div>`).join("")}

    <div class="foot"><b>Method.</b> Metapopulation SEIR model on the road network; doses allocated by simulation-guided CELF greedy search and routed by min-cost flow; cordon by max-flow / min-cut.
      <b>Limits.</b> Educational decision-support model. Risk scores, road capacities and clinic throughput in the bundled datasets are illustrative; validate against local data before operational use.</div>`;
  $("#status").style.display = "none"; $("#sheet").style.display = "";
  document.title = `Outbreak response report · ${D.network.name}`;
  const n = pol.none.curve.infectious.length;
  Charts.line($("#curve"), { height: 230, xFmt: i => i, series: D.policies.map(p => ({ name: p.name, color: POLC[p.id] || "#555", values: p.curve.infectious, width: p.id === "optimized" ? 2.6 : 1.5 })).filter(s => s.values.length === n) });
  $("#printBtn").disabled = false;
}

const $ = s => document.querySelector(s);
$("#printBtn").onclick = () => window.print();
buildReport().catch(e => { $("#status").textContent = "Could not build the report: " + e.message; });
