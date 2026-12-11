"use strict";

const $ = (sel) => document.querySelector(sel);
const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});
const int = new Intl.NumberFormat("en-US");

const state = { symbol: "BTC", market: "spot", days: 90, overview: null, screenWindow: null };
const charts = { price: null, funding: null, basis: null, walkforward: null };
const REFRESH_MS = 60_000;
const graphView = window.ParesGraph.create({
  canvas: $("#graph"),
  tip: $("#graph-tip"),
  chip: $("#graph-chip"),
  sub: $("#graph-sub"),
  top: $("#graph-top"),
});
const screenView = window.ParesScreen.create({
  select: $("#screen-window"),
  body: $("#screen-body"),
  empty: $("#screen-empty"),
  chip: $("#screen-chip"),
  sub: $("#screen-sub"),
  funnel: $("#screen-funnel"),
  meta: $("#screen-meta"),
  table: $("#screen-pairs"),
  scroll: $("#screen-table-scroll"),
  onSelect: (windowId) => {
    state.screenWindow = windowId;
    loadScreen(true);
  },
});
const reportsView = {
  chip: $("#reports-chip"),
  sub: $("#reports-sub"),
  hint: $("#reports-hint"),
  empty: $("#reports-empty"),
  scroll: $("#reports-table-scroll"),
  rows: $("#reports-rows"),
};

/* ---------- formatting ---------- */

function fmtPrice(value) {
  if (!Number.isFinite(value)) return "—";
  const digits = value >= 1000 ? 2 : value >= 1 ? 3 : 5;
  return value.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function fmtDay(ts) {
  if (!ts) return "—";
  return new Date(ts).toISOString().slice(0, 10);
}

function fmtPct(value, digits = 2) {
  if (!Number.isFinite(value)) return "—";
  return (value * 100).toFixed(digits) + "%";
}

function quantile(sorted, q) {
  if (!sorted.length) return 0;
  const pos = (sorted.length - 1) * q;
  const base = Math.floor(pos);
  const rest = pos - base;
  const next = sorted[base + 1] ?? sorted[base];
  return sorted[base] + rest * (next - sorted[base]);
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function dayLabel(seconds) {
  const d = new Date(seconds * 1000);
  return `${MONTHS[d.getUTCMonth()]} ${String(d.getUTCDate()).padStart(2, "0")}`;
}

// uPlot calls `values` with a splits array, but also with a bare number while
// measuring space. Handle both instead of assuming an array.
function axisDate(u, splits) {
  if (Array.isArray(splits)) return splits.map(dayLabel);
  if (typeof splits === "number") return dayLabel(splits);
  return "";
}

const AXIS = {
  stroke: "#a893c4",
  grid: { stroke: "rgba(203,178,232,0.07)", width: 1 },
  ticks: { stroke: "rgba(203,178,232,0.10)", width: 1 },
  font: "11px ui-monospace, monospace",
};

/* ---------- charts ---------- */

function makeChart(elementId, spec) {
  const target = document.getElementById(elementId);
  const options = {
    height: spec.height,
    padding: [10, 8, 4, 8],
    cursor: { drag: { x: true, y: false, setScale: false } },
    legend: { show: false },
    scales: { x: { time: true } },
    axes: [
      { ...AXIS, values: axisDate, size: 30 },
      {
        ...AXIS,
        size: 58,
        label: spec.yLabel,
        labelSize: 12,
        labelFont: "10px ui-monospace, monospace",
      },
    ],
    series: [
      {},
      {
        label: spec.label,
        stroke: spec.stroke,
        width: spec.width ?? 1.2,
        fill: spec.fill,
        paths: spec.bars ? uPlot.paths.bars({ size: [0.62, 8] }) : undefined,
        points: { show: false },
      },
    ],
  };
  const chart = new uPlot(options, [[], []], target);
  const fit = () => chart.setSize({ width: target.clientWidth, height: target.clientHeight });
  new ResizeObserver(fit).observe(target);
  fit();
  return chart;
}

function ensureChart(kind) {
  if (charts[kind]) return charts[kind];
  const specs = {
    price: {
      height: 300,
      yLabel: "USD",
      label: "close",
      stroke: "#b9a2ff",
      width: 1.4,
      fill: (u) => {
        const g = u.ctx.createLinearGradient(0, 0, 0, u.bbox.height);
        g.addColorStop(0, "rgba(167,139,250,0.20)");
        g.addColorStop(1, "rgba(167,139,250,0.00)");
        return g;
      },
    },
    funding: {
      height: 150,
      yLabel: "%",
      label: "rate",
      stroke: "#74dcb8",
      fill: "rgba(116,220,184,0.22)",
      bars: true,
    },
    basis: { height: 150, yLabel: "bp", label: "basis", stroke: "#f0c983" },
    walkforward: {
      height: 170,
      yLabel: "USD",
      label: "OOS net",
      stroke: "#74dcb8",
      fill: "rgba(116,220,184,0.22)",
      bars: true,
    },
  };
  charts[kind] = makeChart(`${kind}-chart`, specs[kind]);
  return charts[kind];
}

function mount(kind, hasData, data) {
  $(`#${kind}-chart`).hidden = !hasData;
  if (hasData) ensureChart(kind).setData(data);
}

/* ---------- data ---------- */

async function getJSON(url) {
  const response = await fetch(url);
  if (!response.ok) {
    const error = new Error(`${response.status} ${url}`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

/* ---------- rendering ---------- */

function renderFacts(ov) {
  const facts = [
    ["capital", money.format(ov.capital_usd)],
    ["universe", `${ov.universe_size} symbols`],
    ["venues", `${ov.venues.primary} + ${ov.venues.secondary}`],
    ["last candle", fmtDay(ov.last_bar_ts)],
  ];
  $("#facts").innerHTML = facts
    .map(([k, v]) => `<div class="fact"><span class="k">${k}</span><span class="v">${v}</span></div>`)
    .join("");
  $("#mode").textContent = ov.mode;
  $("#rules").textContent =
    `entry |z| ≥ ${ov.strategy.entry_z.toFixed(1)} · exit |z| ≤ ${ov.strategy.exit_z.toFixed(1)}` +
    ` · stop |z| ≥ ${ov.strategy.stop_z.toFixed(1)} · time-stop ${ov.strategy.time_stop_days} d` +
    ` · ${ov.strategy.max_pairs} max pairs · kill at ${money.format(ov.strategy.max_drawdown_usd)}`;
}

function renderSymbols(ov) {
  const missing = new Set(ov.series.filter((row) => row.rows === 0).map((row) => row.symbol));
  const failed = new Set(
    ov.series.filter((row) => row.rows > 0 && !row.passed).map((row) => row.symbol),
  );
  const groups = new Map();
  for (const row of ov.series.filter((s) => s.market === "spot")) {
    const list = groups.get(row.group) ?? [];
    list.push(row.symbol);
    groups.set(row.group, list);
  }
  $("#symbols").innerHTML = [...groups.entries()]
    .map(([group, names]) => {
      const items = names
        .map((name) => {
          const flag = missing.has(name) ? "–" : failed.has(name) ? "!" : "";
          const tone = missing.has(name) ? "none" : failed.has(name) ? "bad" : "";
          return (
            `<button class="sym" data-symbol="${name}" aria-current="${name === state.symbol}">` +
            `<span>${name}</span><span class="flag ${tone}">${flag}</span></button>`
          );
        })
        .join("");
      return `<div class="group-label">${group}</div>${items}`;
    })
    .join("");
  const missingCount = missing.size;
  const failedCount = failed.size;
  const notes = [
    missingCount ? `${missingCount} without data` : "",
    failedCount ? `${failedCount} failed` : "",
  ].filter(Boolean).join(" · ");
  $("#rail-foot").textContent = `${ov.universe_size} symbols · ${ov.venues.primary.toUpperCase()}${notes ? ` · ${notes}` : ""}`;
}

function renderTable(ov) {
  const funding = new Map(ov.funding.map((f) => [f.symbol, f]));
  const rows = [...ov.series]
    .sort((a, b) => a.symbol.localeCompare(b.symbol) || a.market.localeCompare(b.market))
    .map((row) => {
      const fund = row.market === "perp" ? funding.get(row.symbol) : null;
      const fundingCell = fund
        ? `${int.format(fund.rows)} · ${fund.interval_h} h`
        : `<span class="muted">—</span>`;
      let status;
      if (row.rows === 0) status = '<span class="tag muted">no data</span>';
      else if (row.passed) status = '<span class="tag ok">pass</span>';
      else
        status = `<span class="tag bad" title="${(row.failures || []).join("; ")}">fail</span>`;
      return (
        `<tr><td>${row.symbol} · ${row.market}</td>` +
        `<td class="num">${row.rows ? int.format(row.rows) : "—"}</td>` +
        `<td class="num">${row.rows ? fmtPct(row.coverage) : "—"}</td>` +
        `<td class="num">${row.rows ? row.max_gap_bars : "—"}</td>` +
        `<td class="num">${fundingCell}</td>` +
        `<td>${fmtDay(row.last_ts)}</td>` +
        `<td>${status}</td></tr>`
      );
    })
    .join("");

  const body = $("#coverage tbody");
  const scroll = $(".table-scroll").scrollTop;
  body.innerHTML = rows;
  $(".table-scroll").scrollTop = scroll;

  const noCandles = ov.series.length > 0 && ov.series.every((row) => !row.rows);
  $("#coverage-table-scroll").hidden = noCandles;
  const coverageEmpty = $("#coverage-empty");
  coverageEmpty.hidden = !noCandles;
  coverageEmpty.textContent = noCandles
    ? "No candles in the lake yet. Run pares backfill to load a range."
    : "";
  $("#coverage-panel").classList.toggle("is-empty", noCandles);

  const quality = ov.quality;
  const asOf = quality?.generated_at ? quality.generated_at.slice(0, 10) : null;
  const sources = {
    report: asOf ? `from the quality gate on ${asOf}` : "from the quality gate",
    live: "recomputed from the lake",
    mixed: "mixed: report and lake",
  };
  $("#coverage-sub").textContent =
    `${ov.series.length} series · 1 h · ${sources[ov.series_source] ?? sources.live}`;

  const chip = $("#quality-chip");
  if (!quality) {
    chip.textContent = "no report";
    chip.className = "chip";
  } else {
    chip.textContent = quality.passed
      ? `quality ok · ${quality.checks} checks`
      : `quality fail · ${quality.failed}`;
    chip.className = `chip ${quality.passed ? "ok" : "bad"}`;
  }
}

let screenRequest = 0;
async function loadScreen(showLoading = false) {
  const request = ++screenRequest;
  if (showLoading) screenView.setLoading();
  try {
    const query = state.screenWindow
      ? `?window=${encodeURIComponent(state.screenWindow)}`
      : "";
    const payload = await getJSON(`/api/screen${query}`);
    if (request !== screenRequest) return;
    state.screenWindow = screenView.render(payload);
  } catch (error) {
    if (request !== screenRequest) return;
    // A saved report can disappear between refreshes. Fall back to the latest
    // one instead of leaving the selector stuck on a dead id.
    if (state.screenWindow && error.status === 404) {
      state.screenWindow = null;
      return loadScreen(showLoading);
    }
    console.warn("screen unavailable", error);
    screenView.showError("Could not read the screening report.");
  }
}

/* ---------- saved reports ---------- */

function renderReports(payload) {
  const summary = payload.summary || {};
  const rows = Array.isArray(payload.reports) ? payload.reports : [];
  const available = payload.available !== false;
  if (available) {
    reportsView.chip.textContent =
      `${summary.verified} verified | ${summary.missing} missing | ` +
      `${summary.mismatched} mismatched | ${summary.absent} absent`;
    reportsView.chip.className =
      "chip " + (summary.missing || summary.mismatched ? "bad" : "ok");
    reportsView.sub.textContent =
      `${summary.reports} saved report(s), ${summary.with_provenance} declare provenance` +
      (payload.truncated ? `, showing ${rows.length}` : "");
  } else {
    reportsView.chip.textContent = "not available";
    reportsView.chip.className = "chip";
    reportsView.sub.textContent = "Manifest status, from the inventory";
  }
  reportsView.hint.textContent = available ? payload.hint || "" : "";
  reportsView.hint.hidden = !reportsView.hint.textContent;
  reportsView.empty.textContent = available
    ? rows.length
      ? ""
      : "No saved reports yet."
    : (() => {
        const reason = payload.reason || "The reports directory is missing";
        const sentence = reason.charAt(0).toUpperCase() + reason.slice(1);
        return /[.!?]$/.test(sentence) ? sentence : `${sentence}.`;
      })();
  reportsView.empty.hidden = available && rows.length > 0;
  reportsView.scroll.hidden = rows.length === 0;
  $("#reports-panel").classList.toggle("is-empty", rows.length === 0);
  reportsView.rows.replaceChildren();
  for (const row of rows) {
    const tr = document.createElement("tr");
    const report = document.createElement("td");
    report.textContent = row.report;
    const kind = document.createElement("td");
    kind.textContent = row.kind;
    const trials = document.createElement("td");
    trials.className = "num";
    trials.textContent = int.format(row.trials || 0);
    const provenance = document.createElement("td");
    provenance.textContent = row.provenance ? "recorded" : "missing";
    const manifest = document.createElement("td");
    const tag = document.createElement("span");
    tag.className = `tag ${row.tone || "bad"}`;
    tag.textContent = row.label || "manifest mismatch";
    if (row.error) manifest.title = row.error;
    manifest.append(tag);
    const age = document.createElement("td");
    age.className = "num";
    age.textContent = row.age || "unknown";
    tr.title = row.modified_at
      ? `Evidence file last modified ${row.modified_at}`
      : "Evidence file age unknown";
    tr.append(report, kind, trials, provenance, manifest, age);
    reportsView.rows.append(tr);
  }
}

async function loadReports() {
  try {
    renderReports(await getJSON("/api/reports"));
  } catch (error) {
    console.warn("reports unavailable", error);
  }
}

async function loadSymbol() {
  const { symbol, market, days } = state;
  $("#chart-title").textContent = `${symbol} · ${market}`;

  const [series, funding, basis] = await Promise.all([
    getJSON(`/api/series/${symbol}?market=${market}&days=${days}`),
    getJSON(`/api/funding/${symbol}?days=${Math.min(days, 180)}`),
    getJSON(`/api/basis/${symbol}?days=${days}`),
  ]);

  const hasPrice = series.t.length > 0;
  mount("price", hasPrice, [series.t, series.c]);
  $("#chart-sub").textContent = hasPrice
    ? `1 h close in UTC · ${fmtPrice(series.c[series.c.length - 1])} USD · ${days} days`
    : "No 1-hour candles in range";

  const hasFunding = funding.t.length > 0;
  mount("funding", hasFunding, [funding.t, funding.rate]);
  $("#funding-sub").textContent = hasFunding
    ? `OKX · latest ${funding.rate[funding.rate.length - 1].toFixed(4)}% · ${funding.t.length} settlements`
    : "OKX · no settlements in range";

  const hasBasis = basis.available && basis.t.length > 0;
  mount("basis", hasBasis, [basis.t, basis.bps]);
  if (hasBasis) {
    const absc = basis.bps.map(Math.abs).sort((a, b) => a - b);
    $("#basis-sub").textContent =
      `|${basis.venue.toUpperCase()}−${basis.reference.toUpperCase()}| ` +
      `median ${quantile(absc, 0.5).toFixed(1)} bp · p95 ${quantile(absc, 0.95).toFixed(1)} bp`;
  } else {
    $("#basis-sub").textContent = `${basis.reference.toUpperCase()} does not cover this symbol`;
  }
}

async function loadWalkforward() {
  try {
    const payload = await getJSON("/api/walkforward");
    const rows = payload.available ? payload.windows : [];
    const hasData = rows.length > 0;
    $("#walkforward-empty").hidden = hasData;
    $("#walkforward-chart").hidden = !hasData;
    $("#walkforward-panel").classList.toggle("is-empty", !hasData);
    if (!hasData) {
      $("#walkforward-chip").textContent = "no study";
      $("#walkforward-sub").textContent = payload.reason || "No saved walk-forward report";
      return;
    }
    const dates = rows.map((row) => Date.parse(`${row.oos_end}T00:00:00Z`) / 1000);
    const nets = rows.map((row) => row.net_usd);
    mount("walkforward", true, [dates, nets]);
    const summary = payload.summary;
    $("#walkforward-chip").textContent = `${summary.passed_windows}/${summary.windows} pass`;
    $("#walkforward-sub").textContent =
      `OOS net ${money.format(summary.net_usd)} · ${summary.killed_windows} killed · ${payload.source}`;
  } catch (error) {
    $("#walkforward-empty").hidden = false;
    $("#walkforward-empty").textContent = "Walk-forward data is unavailable. The rest of the dashboard still works.";
    $("#walkforward-chip").textContent = "unavailable";
  }
}

async function loadGraph(showLoading = false) {
  if (showLoading) $("#graph-chip").textContent = "computing…";
  try {
    const graph = await getJSON(`/api/graph?days=${state.days}`);
    const empty = !graph.edges || graph.edges.length === 0;
    $("#graph-panel").classList.toggle("is-empty", empty);
    graphView.setData(graph);
    if (empty) {
      $("#graph-top").innerHTML = '<li class="empty">No pairs above the correlation threshold in this window.</li>';
      $("#graph-chip").textContent = "no pairs";
    }
  } catch (error) {
    // The graph is informational: a failure must not blank the dashboard.
    console.warn("graph unavailable", error);
    $("#graph-panel").classList.add("is-empty");
    $("#graph-top").innerHTML = '<li class="empty">Correlation data is unavailable. The rest of the dashboard still works.</li>';
    $("#graph-chip").textContent = "unavailable";
  }
}

function applyFilter() {
  const query = $("#filter").value.trim().toUpperCase();
  let group = null;
  const groups = [];
  for (const el of $("#symbols").children) {
    if (el.classList.contains("group-label")) {
      group = { label: el, shown: 0 };
      groups.push(group);
      continue;
    }
    const visible = query.length === 0 || el.dataset.symbol.includes(query);
    el.hidden = !visible;
    if (visible && group) group.shown += 1;
  }
  for (const entry of groups) entry.label.hidden = entry.shown === 0;
}

/* ---------- mesh ---------- */

function drawMesh() {
  const canvas = $("#mesh");
  const ctx = canvas.getContext("2d");
  const nodes = [
    [8, 28], [30, 12], [34, 32], [56, 8], [60, 24], [64, 36],
    [86, 16], [90, 30], [110, 10], [116, 26], [126, 36],
  ];
  const edges = [[0, 1], [0, 2], [1, 3], [1, 4], [2, 4], [2, 5], [3, 6], [4, 6], [4, 7], [5, 7], [6, 8], [6, 9], [7, 9], [7, 10], [8, 9], [9, 10]];
  const flows = [
    { edge: [2, 4], offset: 0.0 },
    { edge: [6, 9], offset: 0.45 },
    { edge: [0, 2], offset: 0.7 },
  ];

  // A static header drawing. The old loop repainted 16 lines and 3 dots at
  // 60 fps while the user was reading a paper-only report.
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.lineWidth = 1;
  for (const [a, b] of edges) {
    const pulse = 0.05 + 0.05 * Math.sin(a);
    ctx.strokeStyle = `rgba(167,139,250,${pulse.toFixed(3)})`;
    ctx.beginPath();
    ctx.moveTo(nodes[a][0], nodes[a][1]);
    ctx.lineTo(nodes[b][0], nodes[b][1]);
    ctx.stroke();
  }
  for (const flow of flows) {
    const [from, to] = flow.edge;
    const phase = flow.offset;
    const x = nodes[from][0] + (nodes[to][0] - nodes[from][0]) * phase;
    const y = nodes[from][1] + (nodes[to][1] - nodes[from][1]) * phase;
    ctx.fillStyle = "rgba(237,226,255,0.7)";
    ctx.beginPath();
    ctx.arc(x, y, 1.2, 0, Math.PI * 2);
    ctx.fill();
  }
  for (let i = 0; i < nodes.length; i += 1) {
    const glow = 0.35 + 0.35 * Math.sin(i * 0.9);
    ctx.fillStyle = `rgba(203,178,232,${glow.toFixed(3)})`;
    ctx.beginPath();
    ctx.arc(nodes[i][0], nodes[i][1], 1.5, 0, Math.PI * 2);
    ctx.fill();
  }
}

/* ---------- clock ---------- */

function tickClock() {
  $("#clock").textContent = new Date().toISOString().slice(0, 16).replace("T", " ") + " UTC";
  if (dataError) return;
  const last = state.overview?.last_bar_ts;
  if (!last) {
    $("#status").className = "status";
    $("#status-text").textContent = "no data";
    return;
  }
  const stale = (Date.now() - last) / 3_600_000 > 3;
  $("#status").className = `status ${stale ? "" : "ok"}`;
  $("#status-text").textContent = stale ? "stale data" : "up to date";
}

/* ---------- events ---------- */

$("#symbols").addEventListener("click", (event) => {
  const button = event.target.closest(".sym");
  if (!button) return;
  state.symbol = button.dataset.symbol;
  for (const el of document.querySelectorAll(".sym")) {
    el.setAttribute("aria-current", String(el === button));
  }
  loadSymbol().catch(reportError);
});

$("#market-seg").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  state.market = button.dataset.market;
  for (const el of $("#market-seg").children) el.classList.toggle("on", el === button);
  loadSymbol().catch(reportError);
});

$("#range-seg").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  state.days = Number(button.dataset.days);
  for (const el of $("#range-seg").children) el.classList.toggle("on", el === button);
  Promise.all([loadSymbol(), loadGraph(true)]).catch(reportError);
});

$("#filter").addEventListener("input", applyFilter);

$("#retry").addEventListener("click", () => {
  $("#error-banner").hidden = true;
  refresh().catch(reportError);
});

let retryTimer = null;
let dataError = false;

function reportError(error, fatal = false) {
  dataError = true;
  console.error(error);
  $("#status").className = "status bad";
  $("#status-text").textContent = "data error";
  $("#error-banner").hidden = false;
  if (fatal) document.body.classList.add("has-error");
  // A restart of the server should not leave the board dead for a full minute.
  clearTimeout(retryTimer);
  retryTimer = setTimeout(() => {
    refresh().catch(() => {});
  }, 15_000);
}

/* ---------- boot ---------- */

let refreshing = false;

async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    const overview = await getJSON("/api/overview");
    state.overview = overview;
    renderFacts(overview);
    renderSymbols(overview);
    applyFilter();
    renderTable(overview);
    tickClock();
    await loadSymbol();
    await loadScreen();
    await loadReports();
    await loadWalkforward();
    await loadGraph();
    dataError = false;
    $("#error-banner").hidden = true;
    document.body.classList.remove("has-error");
  } finally {
    refreshing = false;
  }
}

async function boot() {
  drawMesh();
  setInterval(tickClock, 1000);
  try {
    await refresh();
  } catch (error) {
    reportError(error, true);
  }
  setInterval(() => {
    if (!document.hidden) refresh().catch(reportError);
  }, REFRESH_MS);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refresh().catch(reportError);
  });
}

boot();
