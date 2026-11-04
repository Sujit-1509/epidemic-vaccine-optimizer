/* Landing page: live results from the engine on a real map. */
(async () => {
  const post = (u, b) => fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) }).then(r => r.json());
  const box = document.getElementById("proofBox");
  try {
    const net = await post("/api/network", { dataset: "maharashtra_districts" });
    const r = await post("/api/run", { dataset: "maharashtra_districts", scenario: { seeds: [net.default_seed], r0: 1.8, budget_pct: 0.25 } });
    const pols = Object.fromEntries(r.policies.map(p => [p.id, p]));
    const none = pols.none.metrics.infections, o = pols.optimized.metrics;
    const col = { none: "#7b8696", proportional: "#b9791d", risk_first: "#7a6aa6", burden_first: "#3f8a8a", optimized: "#1f4e8c" };
    const seed = r.areas.find(a => a.seed).name;

    // map: final infected share without intervention
    const host = document.getElementById("heromap");
    const M = makeMap(host, { net: r.network, height: 330 }, "hero");
    if (M.map) M.map.dragging.disable();
    M.paint({ fill: a => Color.heat(pols.none.area_attack[a.id]), marks: { seed: new Set(r.scenario.seeds) },
      tipRows: a => [["Population", Fmt.num(a.population)], ["Final infected, no action", Fmt.pct(pols.none.area_attack[a.id], 0)], ["Final infected, optimized", Fmt.pct(pols.optimized.area_attack[a.id], 0)]] });
    M.addLegend("heat", "0%", "100% infected");
    document.getElementById("heroSeed").textContent = "origin: " + seed.replace(/\s*\(.*\)/, "");

    const best = Math.min(...["proportional", "risk_first", "burden_first"].map(k => pols[k].metrics.infections));
    document.getElementById("hs1").textContent = Fmt.num(o.infections_averted);
    document.getElementById("hs2").textContent = Fmt.num(best - o.infections);
    document.getElementById("hs3").textContent = o.campaign_days;
    document.getElementById("resIntro").textContent = `Live from the engine: an outbreak starting in ${seed.replace(/\s*\(.*\)/, "")}, ${Fmt.num(r.total_population)} people across ${r.network.areas.length} districts, with doses for 25% of the population. Total infections over ${r.days} days:`;
    box.innerHTML = r.policies.map(p => `<div class="bar-row"><div><span class="dot" style="--c:${col[p.id]}"></span>${p.name}</div><div class="track"><div class="fill" data-w="${p.metrics.infections / none * 100}" style="background:${col[p.id]}"></div></div><div class="val">${Fmt.num(p.metrics.infections)}</div></div>`).join("");
    document.getElementById("proofNotes").innerHTML = r.insights.slice(0, 2).map(i => `<div class="note ${i.kind}"><b>${i.title}</b><p>${i.text}</p></div>`).join("");
    requestAnimationFrame(() => box.querySelectorAll(".fill").forEach(f => f.style.width = f.dataset.w + "%"));
  } catch (e) {
    box.innerHTML = '<div class="small">Start the server with <code>python server.py</code> to see live results.</div>';
  }
})();
