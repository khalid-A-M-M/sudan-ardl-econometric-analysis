"use strict";

const byId = (id) => document.getElementById(id);
const formatNumber = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });

let macro = [];
let longRun = [];
let ardlSummary = [];
let ecmSummary = [];
let unitRoot = [];
let descriptive = [];

const VAR_META = {
  GDP_Growth: { label: "GDP Growth", unit: "%", color: "var(--green)" },
  Inflation: { label: "Inflation", unit: "%", color: "var(--gold)" },
  Trade_Openness: { label: "Trade Openness", unit: "%", color: "var(--accent)" },
};

async function boot() {
  const [m, lr, as, es, ur, ds] = await Promise.all([
    fetch("data/macro.json").then((r) => r.json()),
    fetch("data/longrun.json").then((r) => r.json()),
    fetch("data/ardl_summary.json").then((r) => r.json()),
    fetch("data/ecm_summary.json").then((r) => r.json()),
    fetch("data/unitroot.json").then((r) => r.json()),
    fetch("data/descriptive.json").then((r) => r.json()),
  ]);
  macro = m;
  longRun = lr;
  ardlSummary = as;
  ecmSummary = es;
  unitRoot = ur;
  descriptive = ds;

  initControls();
  initTooltips();
  renderKpis();
  renderLongRunTable();
  renderUnitRootTable();
  renderFitCards();
  renderDescTable();
  drawTimeSeries();
  window.addEventListener("resize", () => drawTimeSeries());
}

function initControls() {
  byId("varSelect").addEventListener("change", () => drawTimeSeries());
  byId("scaleSelect").addEventListener("change", () => drawTimeSeries());
}

function summaryValue(rows, stat) {
  const r = rows.find((x) => x.Statistic === stat);
  return r ? r.Value : null;
}

function renderKpis() {
  const last = macro[macro.length - 1];
  const inflRow = descriptive.find((d) => d.variable === "Inflation");
  const r2 = summaryValue(ardlSummary, "R-squared");

  byId("gdpKpi").textContent = `${last.GDP_Growth.toFixed(2)}%`;
  byId("inflKpi").textContent = `${inflRow.mean.toFixed(2)}%`;
  byId("tradeKpi").textContent = `${last.Trade_Openness.toFixed(2)}%`;
  byId("r2Kpi").textContent = (r2 != null ? r2 : 0).toFixed(4);
  byId("gdpSub").textContent = `answers: short-run output performance (2022)`;
  byId("inflSub").textContent = `answers: average price-stability pressure (mean)`;
  byId("tradeSub").textContent = `answers: integration with world markets (2022)`;
  byId("r2Sub").textContent = `answers: in-sample model fit (${ (r2 != null ? r2 : 0).toFixed(4) })`;
}

function drawTimeSeries() {
  const varKey = byId("varSelect").value;
  const scale = byId("scaleSelect").value;
  const meta = VAR_META[varKey];
  byId("tsTitle").textContent = `${meta.label} over time (1980–2022)`;
  byId("tsHint").textContent = `Annual ${meta.label.toLowerCase()} path. Hover points for year and value.`;

  const svg = byId("chartTs");
  if (!svg) return;
  const width = svg.clientWidth || 560;
  const height = svg.clientHeight || 280;
  const pad = { top: 22, right: 18, bottom: 40, left: 54 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const values = macro.map((r) => r[varKey]);
  const years = macro.map((r) => r.Year);
  let lo = Math.min(...values);
  let hi = Math.max(...values);
  if (scale === "log") {
    lo = Math.log10(Math.max(0.1, lo));
    hi = Math.log10(Math.max(0.1, hi));
  }
  if (lo === hi) { hi = lo + 1; lo = lo - 1; }
  const span = hi - lo;
  lo -= span * 0.08;
  hi += span * 0.08;

  const x = (i) => pad.left + (years.length === 1 ? innerW / 2 : (i / (years.length - 1)) * innerW);
  const y = (v) => {
    const val = scale === "log" ? Math.log10(Math.max(0.1, v)) : v;
    return pad.top + innerH - ((val - lo) / (hi - lo)) * innerH;
  };

  const ticks = 5;
  let grid = "";
  for (let i = 0; i <= ticks; i++) {
    const t = lo + ((hi - lo) * i) / ticks;
    const gy = pad.top + innerH - ((t - lo) / (hi - lo)) * innerH;
    const label = scale === "log" ? Math.pow(10, t).toFixed(1) : t.toFixed(1);
    grid += `<line class="grid-line" x1="${pad.left}" x2="${pad.left + innerW}" y1="${gy}" y2="${gy}"></line><text class="chart-label" x="${pad.left - 8}" y="${gy + 4}" text-anchor="end">${label}</text>`;
  }

  const xTicks = years.filter((_, i) => i % 5 === 0 || i === years.length - 1);
  let xlabels = "";
  macro.forEach((r, i) => {
    if (i % 5 === 0 || i === years.length - 1) {
      xlabels += `<text class="chart-label" x="${x(i)}" y="${height - 12}" text-anchor="middle">${r.Year}</text>`;
    }
  });

  const pts = macro.map((r, i) => ({ i, year: r.Year, v: r[varKey] }));
  const linePath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${x(p.i).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");
  const areaPath = `${linePath} L${x(pts.length - 1).toFixed(1)},${pad.top + innerH} L${x(0).toFixed(1)},${pad.top + innerH} Z`;

  const dots = pts
    .map((p) => `<circle cx="${x(p.i).toFixed(1)}" cy="${y(p.v).toFixed(1)}" r="3.2" fill="${meta.color}" data-tip="${p.year}&#10;${meta.label}: ${p.v.toFixed(2)}${meta.unit}"></circle>`)
    .join("");

  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.innerHTML = `${grid}<line class="axis" x1="${pad.left}" x2="${pad.left}" y1="${pad.top}" y2="${pad.top + innerH}"></line><line class="axis" x1="${pad.left}" x2="${pad.left + innerW}" y1="${pad.top + innerH}" y2="${pad.top + innerH}"></line><path d="${areaPath}" fill="${meta.color}" opacity="0.10"></path><path d="${linePath}" fill="none" stroke="${meta.color}" stroke-width="2.2"></path>${dots}${xlabels}`;
}

function renderLongRunTable() {
  const rows = longRun
    .map((r) => {
      const prob = r["Prob."];
      const sig = prob < 0.05;
      const cls = r.Variable === "C" ? "" : sig ? "best" : "";
      return `<tr class="${cls}"><td>${r.Variable}</td><td>${r.Coefficient.toFixed(4)}</td><td>${r["Std. Error"].toFixed(4)}</td><td>${r["t-Statistic"].toFixed(3)}</td><td>${prob.toFixed(4)}${sig ? " *" : ""}</td></tr>`;
    })
    .join("");
  byId("longRunTable").innerHTML = `<table class="data-table"><thead><tr><th>Variable</th><th>Coefficient</th><th>Std. Error</th><th>t-Statistic</th><th>Prob.</th></tr></thead><tbody>${rows}</tbody></table><p class="hint">* significant at 5%. No regressor is individually significant at conventional levels in the long-run equation.</p>`;
}

function renderUnitRootTable() {
  const vars = [...new Set(unitRoot.map((r) => r.Variable))];
  const rows = vars
    .map((v) => {
      const level = unitRoot.find((r) => r.Variable === v && r.Form === "Level");
      const diff = unitRoot.find((r) => r.Variable === v && r.Form === "First Difference");
      const stationary = diff && diff["Approx. Prob."] < 0.05;
      const cls = stationary ? "best" : "";
      return `<tr class="${cls}"><td>${v}</td><td>${level["ADF t-Statistic"].toFixed(3)} (p=${level["Approx. Prob."].toExponential(2)})</td><td>${diff["ADF t-Statistic"].toFixed(3)} (p=${diff["Approx. Prob."].toExponential(2)})</td><td>${stationary ? "Stationary (I(1))" : "Non-stationary"}</td></tr>`;
    })
    .join("");
  byId("unitRootTable").innerHTML = `<table class="data-table"><thead><tr><th>Variable</th><th>Level ADF / p</th><th>First-diff ADF / p</th><th>Conclusion</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function renderFitCards() {
  const ardlR2 = summaryValue(ardlSummary, "R-squared");
  const ardlAdj = summaryValue(ardlSummary, "Adjusted R-squared");
  const ecmR2 = summaryValue(ecmSummary, "R-squared");
  const ecmAdj = summaryValue(ecmSummary, "Adjusted R-squared");
  const fStat = summaryValue(ardlSummary, "F-statistic");
  const fProb = summaryValue(ardlSummary, "Prob(F-statistic)");
  const dw = summaryValue(ardlSummary, "Durbin-Watson stat");
  const cards = [
    { k: "ARDL R²", v: (ardlR2 != null ? ardlR2 : 0).toFixed(4), s: "long-run model fit" },
    { k: "ARDL Adj R²", v: (ardlAdj != null ? ardlAdj : 0).toFixed(4), s: "adjusted for df" },
    { k: "ECM R²", v: (ecmR2 != null ? ecmR2 : 0).toFixed(4), s: "short-run dynamics" },
    { k: "ECM Adj R²", v: (ecmAdj != null ? ecmAdj : 0).toFixed(4), s: "adjusted for df" },
    { k: "ARDL F-stat", v: (fStat != null ? fStat : 0).toFixed(3), s: `p=${fProb.toExponential(2)}` },
    { k: "Durbin-Watson", v: (dw != null ? dw : 0).toFixed(3), s: "resid. autocorrelation" },
  ];
  byId("fitCards").innerHTML = `<div class="fit-grid">${cards
    .map((c) => `<div class="fit-card"><div class="fit-k">${c.k}</div><div class="fit-v">${c.v}</div><div class="fit-s">${c.s}</div></div>`)
    .join("")}</div>`;
}

function renderDescTable() {
  const rows = descriptive
    .filter((d) => d.variable !== "Year")
    .map((d) => `<tr><td>${d.variable}</td><td>${d.count.toFixed(0)}</td><td>${d.mean.toFixed(2)}</td><td>${d.std.toFixed(2)}</td><td>${d.min.toFixed(2)}</td><td>${d.max.toFixed(2)}</td></tr>`)
    .join("");
  byId("descTable").innerHTML = `<table class="data-table"><thead><tr><th>Variable</th><th>Count</th><th>Mean</th><th>Std</th><th>Min</th><th>Max</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function initTooltips() {
  const tip = byId("chartTooltip");
  if (!tip) return;
  document.addEventListener("mouseover", (event) => {
    const node = event.target.closest("[data-tip]");
    if (!node) return;
    tip.textContent = node.getAttribute("data-tip").replace(/&#10;/g, "\n");
    tip.classList.add("is-visible");
  });
  document.addEventListener("mousemove", (event) => {
    if (!tip.classList.contains("is-visible")) return;
    const offset = 14;
    let left = event.clientX + offset;
    let top = event.clientY + offset;
    const rect = tip.getBoundingClientRect();
    if (left + rect.width > window.innerWidth) left = event.clientX - rect.width - offset;
    if (top + rect.height > window.innerHeight) top = event.clientY - rect.height - offset;
    tip.style.left = `${left}px`;
    tip.style.top = `${top}px`;
  });
  document.addEventListener("mouseout", (event) => {
    const node = event.target.closest("[data-tip]");
    if (!node) return;
    tip.classList.remove("is-visible");
  });
}

boot();
