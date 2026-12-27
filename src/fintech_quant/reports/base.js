/* Shared by every workbench page: helpers, theme switch and a small SVG chart. */
const VD = (() => {
  "use strict";
  const root = document.documentElement;
  const $ = (id) => document.getElementById(id);
  const css = (name) => getComputedStyle(root).getPropertyValue(name).trim();
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const missing = (v) => v == null || v === "" || Number.isNaN(Number(v));
  /* signed number and percentage, with a real minus sign */
  const signed = (v, d = 2) => {
    if (missing(v)) return "—";
    const text = Math.abs(v).toFixed(d);
    return `${Number(text) === 0 ? "" : v > 0 ? "+" : "−"}${text}`;
  };
  const signedPct = (v, d = 2) => missing(v) ? "—" : `${signed(v * 100, d)}%`;
  const direction = (v) => missing(v) || Math.abs(v) < 5e-5 ? "" : v > 0 ? "up" : "down";

  // On a phone the navigation scrolls sideways; keep the current page in view.
  document.querySelector('.nav [aria-current="page"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });

  const listeners = [];
  const onTheme = (fn) => listeners.push(fn);
  const label = () => { const b = $("theme-toggle"); if (b) b.textContent = root.dataset.theme === "dark" ? "浅色" : "深色"; };
  function setTheme(theme) { root.dataset.theme = theme; label(); listeners.forEach((fn) => fn()); }
  const stored = () => { try { return localStorage.getItem("vibe_theme"); } catch (_) { return null; } };
  label();
  $("theme-toggle")?.addEventListener("click", () => {
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("vibe_theme", next); } catch (_) {}
    setTheme(next);
  });
  addEventListener("storage", (ev) => { if (ev.key === "vibe_theme" && ev.newValue) setTheme(ev.newValue); });
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", (ev) => { if (!stored()) setTheme(ev.matches ? "light" : "dark"); });

  async function request(url, options) {
    const r = await fetch(url, options);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  }

  /* Bars or lines on one shared axis with a hover tooltip.
     series: [{label, color: "--s1", values: [number|null]}] */
  function chart(labels, series, { kind = "lines", fmt, name, height = 170, width = 420, ticks = labels.length }) {
    const W = width, H = height, L = 52, B = 22, T = 8;
    const values = series.flatMap((s) => s.values).filter((v) => v != null).concat(kind === "bars" ? 0 : []);
    const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
    const y = (v) => T + (hi - v) / span * (H - T - B);
    const step = (W - L) / labels.length;
    const x = (i) => L + step * (i + 0.5);
    const rough = span / 4, pow = 10 ** Math.floor(Math.log10(rough));
    const gap = [1, 2, 5, 10].map((m) => m * pow).find((g) => g >= rough);
    const marks = [];
    for (let k = Math.ceil(lo / gap - 1e-9); k * gap <= hi + gap * 1e-9; k++) marks.push(k * gap);
    let out = marks.map((v) => `<line x1="${L}" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="var(--${Math.abs(v) < gap / 1e6 ? "border" : "grid"})"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text>`).join("");
    out += labels.map((_, i) => `<rect class="hit" data-i="${i}" x="${L + step * i}" y="${T}" width="${step}" height="${H - T - B}"/>`).join("");
    const bar = Math.min(18, (step - 8) / series.length);
    // The first series is the subject of the chart, so it is drawn last, on top.
    series.map((s, k) => [s, k]).reverse().forEach(([s, k]) => {
      if (kind === "bars") {
        out += s.values.map((v, i) => v == null ? "" : `<rect x="${x(i) + (k - series.length / 2) * (bar + 2) + 1}" y="${Math.min(y(v), y(0))}" width="${bar}" height="${Math.max(1, Math.abs(y(v) - y(0)))}" rx="${Math.min(3, bar / 3)}" fill="var(${s.color})" pointer-events="none"/>`).join("");
        return;
      }
      const points = s.values.map((v, i) => v == null ? null : [x(i), y(v)]).filter(Boolean);
      out += `<polyline fill="none" stroke="var(${s.color})" stroke-width="2" stroke-linejoin="round" pointer-events="none" points="${points.map((p) => p.join(",")).join(" ")}"/>`;
      if (labels.length <= 12) out += points.map(([a, b]) => `<circle cx="${a}" cy="${b}" r="4" fill="var(${s.color})" stroke="var(--surface-1)" stroke-width="2" pointer-events="none"/>`).join("");
    });
    const every = Math.max(1, Math.ceil(labels.length / ticks));
    out += labels.map((t, i) => i % every ? "" : `<text x="${x(i)}" y="${H - 5}" text-anchor="middle">${esc(t)}</text>`).join("");
    const box = document.createElement("div");
    box.className = "chart";
    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(name)}">${out}</svg><div class="tip" hidden></div>`;
    const tip = box.querySelector(".tip");
    box.addEventListener("pointermove", (ev) => {
      const i = ev.target.dataset && ev.target.dataset.i;
      if (i == null) { tip.hidden = true; return; }
      tip.innerHTML = `${esc(labels[i])}<br>` + series.map((s) => `${esc(s.label)} ${s.values[i] == null ? "—" : fmt(s.values[i])}`).join("<br>");
      tip.hidden = false;
      const half = tip.offsetWidth / 2, wide = box.clientWidth;
      tip.style.left = `${Math.min(Math.max(x(Number(i)) / W * wide, half), wide - half)}px`;
      tip.style.top = `${T / H * box.clientHeight + 4}px`;
    });
    box.addEventListener("pointerleave", () => { tip.hidden = true; });
    return box;
  }

  return { $, css, esc, signed, signedPct, direction, onTheme, request, chart };
})();
