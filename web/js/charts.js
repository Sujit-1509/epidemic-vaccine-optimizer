/* Tiny dependency-free SVG chart helpers. */
const Fmt = {
  num(n, d = 1) {
    if (n === null || n === undefined || Number.isNaN(n)) return "–";
    const a = Math.abs(n);
    if (a >= 1e9) return (n / 1e9).toFixed(d) + "B";
    if (a >= 1e6) return (n / 1e6).toFixed(d) + "M";
    if (a >= 1e4) return (n / 1e3).toFixed(0) + "k";
    if (a >= 1e3) return (n / 1e3).toFixed(1) + "k";
    return a < 10 && !Number.isInteger(n) ? n.toFixed(1) : Math.round(n).toString();
  },
  pct(x, d = 0) { return (x * 100).toFixed(d) + "%"; },
  full(n) { return Math.round(n).toLocaleString("en-US"); },
};

const Charts = {
  _ticks(max, n = 5) {
    const raw = max / n, mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) || mag;
    const out = [];
    for (let v = 0; v <= max + step * 0.01; v += step) out.push(v);
    return out;
  },

  line(el, o) {
    const W = Math.max(280, el.clientWidth || 600), H = o.height || 260;
    const m = { l: 50, r: 14, t: 12, b: 28 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const n = Math.max(...o.series.map(s => s.values.length));
    let ymax = o.ymax || Math.max(...o.series.flatMap(s => s.values.concat(s.band ? s.band.hi : []).filter(v => v !== null)), 1e-9);
    const ticks = this._ticks(ymax); ymax = ticks[ticks.length - 1] || ymax;
    const xs = i => m.l + (i / Math.max(1, n - 1)) * iw;
    const ys = v => m.t + ih - (v / ymax) * ih;
    const yf = o.yFmt || (v => Fmt.num(v));
    let g = `<g class="axis">`;
    ticks.forEach(t => { g += `<line class="grid-l" x1="${m.l}" x2="${W - m.r}" y1="${ys(t)}" y2="${ys(t)}"/><text x="${m.l - 8}" y="${ys(t) + 3}" text-anchor="end">${yf(t)}</text>`; });
    const xt = this._ticks(n - 1, Math.max(3, Math.floor(iw / 90))).filter(t => Number.isInteger(t));
    xt.forEach(t => { if (t <= n - 1) g += `<text x="${xs(t)}" y="${H - 8}" text-anchor="middle">${(o.xFmt || (v => v))(t)}</text>`; });
    g += `</g>`;
    let paths = "";
    o.series.forEach(s => {
      let pen = false;
      const d = s.values.map((v, i) => { if (v === null) { pen = false; return ""; } const c = `${pen ? "L" : "M"}${xs(i).toFixed(1)},${ys(v).toFixed(1)}`; pen = true; return c; }).join("");
      if (s.band) {   // shaded range between band.lo and band.hi (e.g. P10-P90)
        const up = s.band.hi.map((v, i) => `${i ? "L" : "M"}${xs(i).toFixed(1)},${ys(v).toFixed(1)}`).join("");
        const dn = s.band.lo.map((v, i) => `L${xs(i).toFixed(1)},${ys(v).toFixed(1)}`).reverse().join("");
        paths += `<path d="${up}${dn}Z" fill="${s.color}" opacity=".16"/>`;
      }
      if (s.area) paths += `<path d="${d}L${xs(s.values.length - 1)},${ys(0)}L${xs(0)},${ys(0)}Z" fill="${s.color}" opacity=".10"/>`;
      paths += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="${s.width || 2}" ${s.dash ? `stroke-dasharray="${s.dash}"` : ""} stroke-linejoin="round" stroke-linecap="round" opacity="${s.dim ? 0.55 : 1}"/>`;
    });
    const mk = `<line id="mk" x1="${xs(o.marker || 0)}" x2="${xs(o.marker || 0)}" y1="${m.t}" y2="${m.t + ih}" stroke="#18212d" stroke-opacity=".55" stroke-dasharray="3 3" style="display:${o.marker != null ? "" : "none"}"/>`;
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}">${g}${paths}${mk}<line id="hv" y1="${m.t}" y2="${m.t + ih}" stroke="#18212d" stroke-opacity=".35" style="display:none"/><rect x="${m.l}" y="${m.t}" width="${iw}" height="${ih}" fill="transparent" id="ov"/></svg><div class="tip"></div>`;
    const tip = el.querySelector(".tip"), hv = el.querySelector("#hv"), ov = el.querySelector("#ov");
    ov.addEventListener("mousemove", e => {
      const r = ov.getBoundingClientRect();
      const i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left) / r.width) * (n - 1))));
      hv.setAttribute("x1", xs(i)); hv.setAttribute("x2", xs(i)); hv.style.display = "";
      tip.innerHTML = `<b>${(o.xLabel || "Day")} ${(o.xFmt || (v => v))(i)}</b>` + o.series.map(s => `<div><span><span class="dot" style="--c:${s.color}"></span>${s.name}</span><span>${s.values[Math.min(i, s.values.length - 1)] === null ? "–" : yf(s.values[Math.min(i, s.values.length - 1)])}</span></div>`).join("");
      tip.style.opacity = 1;
      const left = Math.min(xs(i) + 14, W - 200);
      tip.style.left = left + "px"; tip.style.top = "8px";
      if (o.onHover) o.onHover(i);
    });
    ov.addEventListener("mouseleave", () => { tip.style.opacity = 0; hv.style.display = "none"; });
    if (o.onClick) ov.addEventListener("click", e => {
      const r = ov.getBoundingClientRect();
      o.onClick(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left) / r.width) * (n - 1)))));
    });
    const mkEl = el.querySelector("#mk");
    return { setMarker(i) { mkEl.setAttribute("x1", xs(i)); mkEl.setAttribute("x2", xs(i)); mkEl.style.display = ""; } };
  },

  /* horizontal bars: rows = [{label, value, color, note}] */
  hbars(el, rows, o = {}) {
    const W = Math.max(280, el.clientWidth || 500), rh = o.rowH || 26;
    const lw = o.labelW || 128, vw = 64, H = rows.length * rh + 6;
    const max = o.max || Math.max(...rows.map(r => r.value), 1e-9);
    const f = o.fmt || (v => Fmt.num(v));
    let s = `<svg viewBox="0 0 ${W} ${H}" height="${H}" class="axis">`;
    rows.forEach((r, i) => {
      const y = i * rh + 3, bw = Math.max(0, (r.value / max) * (W - lw - vw - 8));
      s += `<text x="${lw - 8}" y="${y + rh / 2 + 1}" text-anchor="end" style="fill:#3e4a5a;font-family:var(--font);font-size:12px">${r.label}</text>
        <rect x="${lw}" y="${y + 4}" width="${W - lw - vw - 8}" height="${rh - 9}" rx="5" fill="#eceff3"/>
        <rect x="${lw}" y="${y + 4}" width="${bw}" height="${rh - 9}" rx="5" fill="${r.color || "var(--primary)"}"/>
        <text x="${W - 4}" y="${y + rh / 2 + 1}" text-anchor="end" style="fill:#18212d;font-size:11.5px">${f(r.value)}</text>`;
    });
    el.innerHTML = s + "</svg>";
  },

  /* grouped vertical-ish: rows with several series -> small multiples as grouped horizontal bars */
  grouped(el, labels, series, o = {}) {
    const W = Math.max(300, el.clientWidth || 600), lw = o.labelW || 110;
    const bh = 7, gap = 10, rh = series.length * bh + gap;
    const H = labels.length * rh + 8;
    const max = Math.max(...series.flatMap(s => s.values), 1e-9);
    const f = o.fmt || (v => Fmt.num(v));
    let s = `<svg viewBox="0 0 ${W} ${H}" height="${H}" class="axis">`;
    labels.forEach((lab, i) => {
      const y = i * rh + 4;
      s += `<text x="${lw - 8}" y="${y + (series.length * bh) / 2 + 4}" text-anchor="end" style="fill:#3e4a5a;font-family:var(--font);font-size:12px">${lab}</text>`;
      series.forEach((se, k) => {
        const w = (se.values[i] / max) * (W - lw - 60);
        s += `<rect x="${lw}" y="${y + k * bh}" width="${Math.max(0, w)}" height="${bh - 1.5}" rx="2" fill="${se.color}" opacity="${se.dim ? 0.55 : 1}"/>`;
        if (k === series.length - 1 || se.label) s += `<text x="${lw + w + 5}" y="${y + k * bh + bh - 1}" style="font-size:10px">${se.values[i] > 0 ? f(se.values[i]) : ""}</text>`;
      });
    });
    el.innerHTML = s + "</svg>";
  },

  /* timeline bars: rows = [{label, start, end, color}] */
  gantt(el, rows, o = {}) {
    const W = Math.max(300, el.clientWidth || 600), lw = o.labelW || 110, rh = 20;
    const H = rows.length * rh + 28;
    const max = o.max || Math.max(...rows.map(r => r.end), 1);
    const x = d => lw + (d / max) * (W - lw - 14);
    let s = `<svg viewBox="0 0 ${W} ${H}" height="${H}" class="axis">`;
    this._ticks(max, 6).forEach(t => { if (t <= max) s += `<line class="grid-l" x1="${x(t)}" x2="${x(t)}" y1="0" y2="${H - 20}"/><text x="${x(t)}" y="${H - 6}" text-anchor="middle">${t}d</text>`; });
    rows.forEach((r, i) => {
      const y = i * rh + 2;
      s += `<text x="${lw - 8}" y="${y + 13}" text-anchor="end" style="fill:#3e4a5a;font-family:var(--font);font-size:11.5px">${r.label}</text>
        <rect x="${x(r.start)}" y="${y + 3}" width="${Math.max(3, x(r.end + 1) - x(r.start))}" height="${rh - 8}" rx="4" fill="${r.color}"><title>${r.title || ""}</title></rect>`;
      if (r.mark != null) s += `<line x1="${x(r.mark)}" x2="${x(r.mark)}" y1="${y + 1}" y2="${y + rh - 3}" stroke="#9b2f22" stroke-width="2"/>`;
    });
    el.innerHTML = s + "</svg>";
  },
};
