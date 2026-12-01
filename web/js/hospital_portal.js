/* EpiRoute Hospital Portal client */
const $ = s => document.querySelector(s);
const fmt = n => n == null ? "–" : Math.round(n).toLocaleString("en-US");
const ST = { mode: "login", token: sessionStorage.getItem("hp_token") || "", hospitalId: sessionStorage.getItem("hp_id") || "", registry: null };

async function api(path, body) {
  const headers = { "Content-Type": "application/json" };
  if (ST.token) headers["X-Hospital-Token"] = ST.token;
  const r = await fetch(path, body ? { method: "POST", headers, body: JSON.stringify(body) } : { headers });
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); }
  return r.json();
}

function toast(msg) {
  const t = document.createElement("div"); t.className = "toast"; t.textContent = msg;
  document.body.appendChild(t); setTimeout(() => t.remove(), 5000);
}

function renderRegistry(reg) {
  ST.registry = reg;
  const wh = new Set(reg.warehouses || []);
  $("#regCount").textContent = `${reg.hospitals.length} hospitals registered`;
  $("#regBody").innerHTML = reg.hospitals.map(h => `
    <tr class="${h.id === ST.hospitalId ? "hl" : ""}">
      <td class="mono small"><b>${h.id}</b></td>
      <td><b>${h.name}</b></td>
      <td class="n">${fmt(h.population)}</td>
      <td class="n">${fmt(h.beds)}</td>
      <td class="n">${fmt(h.icu_beds)}</td>
      <td class="n">${fmt(h.active_cases)}</td>
      <td class="n">${(h.risk * 100).toFixed(0)}%</td>
      <td>${wh.has(h.id) ? '<span class="badge ok">Depot + Hospital</span>' : '<span class="badge">Hospital</span>'}</td>
    </tr>`).join("");
}

function populateForm(h, isDepot) {
  $("#curHospTitle").textContent = `${h?.name || ST.hospitalId} (${ST.hospitalId})`;
  $("#f_name").value = h?.name || ST.hospitalId;
  $("#f_pop").value = h?.population || 500000;
  $("#f_beds").value = h?.beds ?? 500;
  $("#f_icu").value = h?.icu_beds ?? 50;
  $("#f_cases").value = h?.active_cases ?? 50;
  $("#f_risk").value = h?.risk ?? 0.50;
  $("#f_lat").value = h?.y ?? 19.07;
  $("#f_lon").value = h?.x ?? 72.88;
  $("#f_depot").checked = !!isDepot;
}

function showPortal(hosp, warehouses) {
  $("#authSection").style.display = "none";
  $("#portalSection").style.display = "";
  $("#hpStatus").textContent = `Signed in: ${ST.hospitalId}`;
  populateForm(hosp, (warehouses || []).includes(ST.hospitalId));
}

function showAuth() {
  ST.token = ""; ST.hospitalId = "";
  sessionStorage.removeItem("hp_token"); sessionStorage.removeItem("hp_id");
  $("#authSection").style.display = "";
  $("#portalSection").style.display = "none";
  $("#hpStatus").textContent = "Not signed in";
}

async function boot() {
  const data = await api("/api/hospital/accounts");
  renderRegistry(data.registry);

  $("#demoAccounts").innerHTML = data.accounts.map(a => `
    <button type="button" class="btn sm" style="justify-content:space-between;width:100%" data-id="${a.id}" data-pin="${a.pin_hint}">
      <span><b>${a.name}</b> <span class="mono small">(${a.id})</span></span>
      <span class="mono small">PIN: ${a.pin_hint}</span>
    </button>`).join("");
  document.querySelectorAll("#demoAccounts button").forEach(b => b.onclick = () => {
    $("#hpId").value = b.dataset.id;
    $("#hpPin").value = b.dataset.pin;
  });

  document.querySelectorAll("#authMode button").forEach(b => b.onclick = () => {
    ST.mode = b.dataset.m;
    document.querySelectorAll("#authMode button").forEach(x => x.classList.toggle("on", x === b));
    $("#regNameBox").style.display = ST.mode === "register" ? "" : "none";
    $("#authSubmit").textContent = ST.mode === "register" ? "Register & Open Form" : "Sign in to Hospital Portal";
  });

  $("#authForm").onsubmit = async e => {
    e.preventDefault();
    try {
      const path = ST.mode === "register" ? "/api/hospital/register" : "/api/hospital/login";
      const res = await api(path, { hospital_id: $("#hpId").value, pin: $("#hpPin").value, name: $("#hpRegName").value });
      ST.token = res.token; ST.hospitalId = res.hospital_id;
      sessionStorage.setItem("hp_token", ST.token); sessionStorage.setItem("hp_id", ST.hospitalId);
      const existing = ST.registry.hospitals.find(h => h.id === ST.hospitalId) || res.hospital || { name: res.name };
      showPortal(existing, res.warehouses || ST.registry.warehouses);
      renderRegistry(ST.registry);
    } catch (err) { toast(err.message); }
  };

  $("#autoRiskBtn").onclick = () => {
    const beds = Math.max(1, parseFloat($("#f_beds").value) || 500);
    const cases = Math.max(0, parseFloat($("#f_cases").value) || 0);
    $("#f_risk").value = Math.min(0.95, Math.max(0.15, 0.25 + (cases / beds) * 0.8)).toFixed(2);
  };

  $("#entryForm").onsubmit = async e => {
    e.preventDefault();
    try {
      const res = await api("/api/hospital/submit", {
        name: $("#f_name").value,
        population: parseInt($("#f_pop").value, 10),
        beds: parseInt($("#f_beds").value, 10),
        icu_beds: parseInt($("#f_icu").value, 10),
        active_cases: parseInt($("#f_cases").value, 10),
        risk: parseFloat($("#f_risk").value),
        lat: parseFloat($("#f_lat").value),
        lon: parseFloat($("#f_lon").value),
        is_depot: $("#f_depot").checked,
      });
      $("#saveFeedback").textContent = `Saved & synced (${res.total_hospitals} hospitals in dataset).`;
      const refreshed = await api("/api/hospital/accounts");
      renderRegistry(refreshed.registry);
      toast("Hospital data saved and synced to the Vaccine Optimizer!");
    } catch (err) {
      if (/log in/i.test(err.message)) showAuth();
      toast(err.message);
    }
  };

  $("#logoutBtn").onclick = showAuth;

  if (ST.token && ST.hospitalId) {
    const existing = data.registry.hospitals.find(h => h.id === ST.hospitalId);
    showPortal(existing, data.registry.warehouses);
  }
}

boot().catch(e => toast(e.message));
