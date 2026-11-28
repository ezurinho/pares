"use strict";

/**
 * Screening panel view.
 *
 * Owns the saved-report selector and the funnel/table rendering. Fetching,
 * retries and request ordering stay in app.js; this module only paints an API
 * payload. The shape is intentionally the same as web/graph.js.
 */
(() => {
  const STAGES = [
    ["Símbolos", "symbols"],
    ["Pares", "pairs_total"],
    ["ρ ≥ 0,50", "pairs_corr"],
    ["EG p ≤ 0,05", "eg_pass"],
    ["BH q ≤ 0,10", "fdr_pass"],
    ["OU", "ou_pass"],
    ["ADF/KPSS", "stationarity_pass"],
    ["Shortlist", "passed"],
  ];
  const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ESCAPES[char]);
  }

  function fmtNum(value, digits = 2) {
    if (!Number.isFinite(value)) return "—";
    return value.toFixed(digits);
  }

  function fmtP(value) {
    if (!Number.isFinite(value)) return "—";
    if (value < 0.001) return "<0.001";
    return value.toFixed(3);
  }

  function fmtPct(value, digits = 2) {
    if (!Number.isFinite(value)) return "—";
    return (value * 100).toFixed(digits) + "%";
  }

  function fmtDateTime(ms) {
    if (!ms) return "—";
    return new Date(ms).toISOString().slice(0, 16).replace("T", " ") + " UTC";
  }

  function create({ select, body, empty, chip, sub, funnel, meta, table, scroll, onSelect }) {
    const tbody = table.querySelector("tbody");

    function renderFunnel(stages) {
      funnel.innerHTML = STAGES.map(
        ([name, key]) =>
          `<li class="funnel-step"><span class="funnel-k">${esc(name)}</span>` +
          `<span class="funnel-v">${stages[key] ?? "—"}</span></li>`,
      ).join("");
    }

    function renderMeta(report, stages, pairs) {
      const universe = report.universe;
      const pairFlagsRecorded = pairs.some(
        (pair) =>
          typeof pair.flagged_for_beta === "boolean" ||
          typeof pair.direction_dependent === "boolean",
      );
      const betaPairs = pairs.filter((pair) => pair.flagged_for_beta === true).length;
      const dirPairs = pairs.filter((pair) => pair.direction_dependent === true).length;
      const bits = [];
      if (!universe) bits.push("universo <b>no registrado</b>");
      else if (universe.enabled === false) bits.push("universo <b>sin filtro</b>");
      bits.push(`β flag etapa <b>${stages.beta_flagged ?? "—"}</b>`);
      bits.push(`dir en shortlist <b>${stages.direction_dependent_passed ?? "—"}</b>`);
      if (pairs.length === 0) bits.push("sin pares testeados");
      else if (pairFlagsRecorded) {
        bits.push(`flags por par <b>${betaPairs} β / ${dirPairs} dir</b>`);
      } else bits.push("β/dir por par <b>no registrados</b>");
      meta.innerHTML = bits.map((bit) => `<span>${bit}</span>`).join("");
    }

    function renderRows(pairs) {
      const previous = scroll.scrollTop;
      const rows = pairs
        .map((pair) => {
          const flags = [];
          if (pair.passed) flags.push('<span class="tag short">shortlist</span>');
          if (pair.flagged_for_beta) {
            const div = pair.beta_divergence != null ? fmtPct(pair.beta_divergence) : "—";
            flags.push(`<span class="tag beta" title="β OLS/TLS diverge ${div}">β</span>`);
          }
          if (pair.direction_dependent) {
            flags.push(
              `<span class="tag dir" title="p(EG) reverso ${fmtP(pair.reverse_eg_p)}">dir</span>`,
            );
          }
          const flagCell = flags.length ? flags.join("") : '<span class="muted">—</span>';
          return (
            `<tr class="${pair.passed ? "shortlist" : ""}">` +
            `<td><span class="pair-name">${esc(pair.a)}–${esc(pair.b)}</span></td>` +
            `<td class="num">${fmtNum(pair.beta, 3)}</td>` +
            `<td class="num">${fmtNum(pair.beta_tls, 3)}</td>` +
            `<td class="num">${fmtNum(pair.q, 4)}</td>` +
            `<td class="num">${fmtNum(pair.half_life_days, 2)}</td>` +
            `<td class="num">${fmtP(pair.adf_p)}</td>` +
            `<td class="num">${fmtP(pair.kpss_p)}</td>` +
            `<td><span class="pair-flags">${flagCell}</span></td>` +
            "</tr>"
          );
        })
        .join("");
      tbody.innerHTML =
        rows || '<tr><td colspan="8" class="muted">Sin pares testeados en esta ventana.</td></tr>';
      scroll.scrollTop = previous;
    }

    function render(payload) {
      const windows = payload.windows || [];
      const report = payload.report;
      select.innerHTML = windows
        .map((item) => `<option value="${esc(item.id)}">${esc(item.label)}</option>`)
        .join("");
      select.disabled = windows.length === 0;
      const chosen = payload.selected || windows[0]?.id || null;
      if (chosen) select.value = chosen;

      if (!report) {
        body.hidden = true;
        empty.hidden = false;
        empty.textContent =
          "No hay corridas de screening guardadas. Genera una con `pares screen --from … --save`.";
        chip.textContent = "sin reporte";
        chip.className = "chip";
        sub.textContent = "Sin JSON de screening en data/reports";
        return null;
      }

      empty.hidden = true;
      body.hidden = false;
      const stages = report.stages || {};
      const win = report.window || {};
      const chosenWindow = windows.find((item) => item.id === chosen);
      const label = chosenWindow?.label || `${win.venue ?? ""} ${win.market ?? ""}`.trim() || "reporte";
      sub.textContent = `${label} · guardado ${fmtDateTime(payload.saved_at)}`;
      chip.textContent = stages.passed == null ? "shortlist —" : `${stages.passed} en shortlist`;
      chip.className = stages.passed ? "chip ok" : "chip";

      const pairs = [...(Array.isArray(report.pairs) ? report.pairs : [])]
        .filter((pair) => pair && typeof pair === "object")
        .sort((a, b) => {
          if (Boolean(a.passed) !== Boolean(b.passed)) return a.passed ? -1 : 1;
          return (a.q ?? Infinity) - (b.q ?? Infinity);
        });
      renderFunnel(stages);
      renderMeta(report, stages, pairs);
      renderRows(pairs);
      return chosen;
    }

    function setLoading() {
      chip.textContent = "cargando…";
      chip.className = "chip";
    }

    function showError(message) {
      chip.textContent = "sin datos";
      chip.className = "chip bad";
      empty.hidden = false;
      empty.textContent = message;
      body.hidden = true;
    }

    select.addEventListener("change", () => {
      if (onSelect) onSelect(select.value || null);
    });

    return { render, setLoading, showError };
  }

  window.ParesScreen = { create };
})();
