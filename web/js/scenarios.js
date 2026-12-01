/* EpiRoute "Scenarios" tab: save the current setup with its results, load it back, compare up to four. */
const SCN = { list: [], picked: new Set(), cmp: null };
const SCN_METRICS = { infections: "Infections", deaths: "Deaths", peak_infectious: "Peak infectious", peak_day: "Peak day",
                      campaign_days: "Campaign days", doses_wasted: "Doses wasted", infections_averted: "Infections averted" };
const SCN_SETTINGS = { network: "Region", seeds: "Outbreak origin", r0: "R₀", mobility: "Travel between areas", horizon: "Horizon (days)",
                       budget_pct: "Doses (% of population)", efficacy: "Efficacy", max_coverage: "Coverage ceiling",
                       admin_rate: "Clinic throughput", speed_kmpd: "Truck speed (km/day)", closure_day: "Lockdown day",
                       protect_value: "Protection weight" };

function renderScenarios() {
  const el = $("#view-scen");
  if (!el.dataset.init) {
    el.dataset.init = 1;
    el.innerHTML = `<p class="lead">Save the current region and settings together with their results, then compare up to four saved scenarios side by side. Saved scenarios stay on this computer (a small database next to the app).</p>
    <div class="panel" style="margin-bottom:16px"><div class="toolbar" style="margin:0;flex-wrap:wrap">
      <input type="text" id="scnName" maxlength="80" placeholder="Name, e.g. Pune outbreak, R0 2.5" style="flex:1;min-width:220px">
      <button class="btn sm primary" id="scnSave">Save current scenario</button>
      <button class="btn sm" id="scnCompare" disabled>Compare selected</button></div>
      <div class="small" id="scnHint" style="margin-top:6px">Saving re-runs the analysis on the server, so the stored results always match the settings.</div></div>
    <div class="panel" style="margin-bottom:16px"><h3>Saved scenarios</h3><div id="scnList" class="small">Loading…</div></div>
    <div id="scnCmp"></div>`;
    $("#scnSave").onclick = saveScenario;
    $("#scnCompare").onclick = compareScenarios;
  }
  loadScenarioList();
}

async function loadScenarioList() {
  try { SCN.list = await api("/api/scenarios"); drawScenarioList(); } catch (e) { toast(e.message); }
}

async function saveScenario() {
  const name = $("#scnName").value.trim();
  if (!name) return toast("Give the scenario a name first.");
  const b = $("#scnSave"); b.disabled = true; b.textContent = "Saving…";
  try {
    await api("/api/scenarios", { name, request: payload() });
    $("#scnName").value = "";
    await loadScenarioList();
  } catch (e) { toast(e.message); }
  b.disabled = false; b.textContent = "Save current scenario";
}

function drawScenarioList() {
  const L = SCN.list;
  SCN.picked = new Set([...SCN.picked].filter(id => L.some(s => s.id === id)));
  if (!L.length) { $("#scnList").innerHTML = "No saved scenarios yet. Set up a scenario in the left panel, give it a name above, and save it."; updateCompareBtn(); return; }
  $("#scnList").innerHTML = `<div class="tablewrap"><table class="t"><thead><tr><th></th><th>Name</th><th>Region</th><th class="n">R₀</th><th class="n">Doses</th>
    <th class="n">Infections (optimized)</th><th class="n">Deaths</th><th class="n">Campaign</th><th>Saved</th><th></th></tr></thead><tbody>
    ${L.map(s => { const o = s.summary.policies.optimized || {}, st = s.summary.settings;
      return `<tr><td><input type="checkbox" data-pick="${s.id}" ${SCN.picked.has(s.id) ? "checked" : ""}></td><td><b>${esc(s.name)}</b></td>
        <td class="small">${esc(s.summary.network)}</td><td class="n">${(+st.r0).toFixed(1)}</td><td class="n">${Fmt.pct(st.budget_pct)}</td>
        <td class="n">${Fmt.num(o.infections)}</td><td class="n">${Fmt.num(o.deaths)}</td><td class="n">${o.campaign_days} d</td>
        <td class="small">${new Date(s.created * 1000).toLocaleString()}</td>
        <td style="white-space:nowrap"><button class="btn sm" data-load="${s.id}">Load</button> <button class="btn sm" data-del="${s.id}" title="Delete">✕</button></td></tr>`; }).join("")}
    </tbody></table></div>`;
  $$("#scnList [data-pick]").forEach(c => c.onchange = () => { const id = +c.dataset.pick; c.checked ? SCN.picked.add(id) : SCN.picked.delete(id); updateCompareBtn(); });
  $$("#scnList [data-load]").forEach(b => b.onclick = () => loadScenario(+b.dataset.load));
  $$("#scnList [data-del]").forEach(b => b.onclick = () => deleteScenario(+b.dataset.del));
  updateCompareBtn();
}

function updateCompareBtn() {
  const n = SCN.picked.size, b = $("#scnCompare");
  b.disabled = n < 2 || n > 4;
  b.textContent = n ? `Compare selected (${n})` : "Compare selected";
  $("#scnHint").textContent = n > 4 ? "Pick at most four scenarios to compare." : "Saving re-runs the analysis on the server, so the stored results always match the settings.";
}

async function deleteScenario(id) {
  const s = SCN.list.find(x => x.id === id);
  if (!confirm(`Delete “${s ? s.name : id}”? This cannot be undone.`)) return;
  try { await api(`/api/scenarios/${id}`, null, "DELETE"); SCN.picked.delete(id); if (SCN.cmp && SCN.cmp.scenarios.some(x => x.id === id)) { SCN.cmp = null; $("#scnCmp").innerHTML = ""; } await loadScenarioList(); }
  catch (e) { toast(e.message); }
}

async function loadScenario(id) {
  try {
    const s = await api(`/api/scenarios/${id}`), req = s.request, sc = req.scenario || {};
    if (req.network) {
      S.custom = req.network;
      let opt = $("#dataset option[value=__custom]"); if (!opt) { opt = document.createElement("option"); opt.value = "__custom"; $("#dataset").appendChild(opt); }
      opt.textContent = "Imported: " + (req.network.name || s.name); $("#dataset").value = "__custom";
    } else if (req.generate) {
      $("#dataset").value = "__gen"; $("#genN").value = req.generate.n; $("#genSeed").value = req.generate.seed;
      for (const k of ["genN", "genSeed"]) $("#" + k).dispatchEvent(new Event("input"));
    } else $("#dataset").value = req.dataset;
    $("#genBox").style.display = $("#dataset").value === "__gen" ? "" : "none";
    await loadNetwork(false);
    // compare values in JS: an id inside a CSS selector would break on quotes
    if (sc.seeds && sc.seeds[0] && [...$("#origin").options].some(o => o.value === sc.seeds[0])) $("#origin").value = sc.seeds[0];
    for (const k of Object.keys(SLIDERS)) if (sc[k] != null) { $("#" + k).value = sc[k]; $("#" + k).dispatchEvent(new Event("input")); }
    toast(`Loaded “${s.name}”.`);
    showView("overview");
    run();
  } catch (e) { toast(e.message); }
}

async function compareScenarios() {
  try { SCN.cmp = await api(`/api/scenarios/compare?ids=${[...SCN.picked].join(",")}`); drawComparison(); } catch (e) { toast(e.message); }
}

function drawComparison() {
  const C = SCN.cmp, cols = C.scenarios;
  const setVal = (s, k) => k === "network" ? esc(s.network) : k === "seeds" ? s.seeds.map(nmSafe).join(", ")
    : ["mobility", "budget_pct", "efficacy", "max_coverage"].includes(k) ? Fmt.pct(s.settings[k]) : k === "admin_rate" ? (s.settings[k] * 100).toFixed(1) + "%" : s.settings[k];
  const fmtOut = (m, v) => v == null ? "–" : m === "peak_day" || m === "campaign_days" ? Math.round(v) + " d" : Fmt.num(v);
  const block = policy => C.outcomes.filter(o => o.policy === policy).map(o => `<tr><td>${SCN_METRICS[o.metric]}<span class="small"> (${o.lower_is_better ? "lower" : "higher"} is better)</span></td>
    ${o.values.map((v, i) => `<td class="n"${o.best[i] ? ' style="background:var(--ok-soft);font-weight:650"' : ""}>${fmtOut(o.metric, v)}</td>`).join("")}</tr>`).join("");
  $("#scnCmp").innerHTML = `<div class="panel"><h3>Side-by-side comparison</h3><div class="hint">${C.differing_settings.length ? "Settings that differ are listed first. Green marks the best value in each row." : "These scenarios have identical settings."}</div>
    <div class="tablewrap"><table class="t"><thead><tr><th></th>${cols.map(s => `<th class="n">${esc(s.name)}</th>`).join("")}</tr></thead><tbody>
    ${C.differing_settings.length ? `<tr><td colspan="${cols.length + 1}" class="small"><b>Settings that differ</b></td></tr>` + C.differing_settings.map(k => `<tr><td>${SCN_SETTINGS[k] || k}</td>${cols.map(s => `<td class="n">${setVal(s, k)}</td>`).join("")}</tr>`).join("") : ""}
    <tr><td colspan="${cols.length + 1}" class="small"><b>Network optimizer</b></td></tr>${block("optimized")}
    <tr><td colspan="${cols.length + 1}" class="small"><b>No vaccination (baseline)</b></td></tr>${block("none")}
    </tbody></table></div></div>`;
}

const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nmSafe = id => { try { return esc(S.data && S.data.areas.some(a => a.id === id) ? nmShort(id) : id); } catch (e) { return esc(id); } };
