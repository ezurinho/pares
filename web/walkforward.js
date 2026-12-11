"use strict";

/*
 * The saved walk-forward study as one flat panel.
 *
 * Bars are the OOS net of each window. The line is the running total. The
 * panel never invents a window: an empty directory says how to create one.
 */
(() => {
  const AXIS = {
    stroke: "#a893c4",
    grid: { stroke: "rgba(203,178,232,0.07)", width: 1 },
    ticks: { stroke: "rgba(203,178,232,0.10)", width: 1 },
    font: "11px ui-monospace, monospace",
  };

  function view(payload) {
    const rows = payload && payload.available ? payload.windows || [] : [];
    let running = 0;
    const cumulative = rows.map((row) => {
      running += Number(row.net_usd) || 0;
      return Math.round(running * 100) / 100;
    });
    return {
      hasData: rows.length > 0,
      rows,
      labels: rows.map((row) => Date.parse(`${row.oos_end}T00:00:00Z`) / 1000),
      nets: rows.map((row) => Number(row.net_usd) || 0),
      cumulative,
      summary: payload.summary || {},
      reason: payload.reason || "No saved walk-forward report",
      source: payload.source || "",
    };
  }

  function options() {
    const label = (u, splits) => {
      if (!Array.isArray(splits)) return "";
      return splits.map((value) => {
        const date = new Date(value * 1000);
        return `${date.getUTCMonth() + 1}/${String(date.getUTCDate()).padStart(2, "0")}`;
      });
    };
    return {
      height: 170,
      padding: [10, 8, 4, 8],
      legend: { show: true },
      scales: { x: { time: true } },
      axes: [AXIS, { ...AXIS, size: 58, label: "USD" }],
      series: [
        {},
        {
          label: "window net",
          stroke: "#74dcb8",
          fill: "rgba(116,220,184,0.22)",
          paths: () => null,
          points: { show: false },
          bars: { size: [0.62, 8] },
        },
        {
          label: "running total",
          stroke: "#b9a2ff",
          width: 1.4,
          points: { show: true, size: 4 },
        },
      ],
    };
  }

  function paint(doc, payload, money) {
    const query = (selector) => doc.querySelector(selector);
    const panel = query("#walkforward-panel");
    const chip = query("#walkforward-chip");
    const sub = query("#walkforward-sub");
    const empty = query("#walkforward-empty");
    const target = query("#walkforward-chart");
    const data = view(payload);

    empty.hidden = data.hasData;
    target.hidden = !data.hasData;
    panel.classList.toggle("is-empty", !data.hasData);
    if (!data.hasData) {
      chip.textContent = "no study";
      sub.textContent = data.reason;
      return data;
    }

    const spec = options();
    // uPlot expects the bar path helper on each bar series.
    spec.series[1].paths = window.uPlot.paths.bars({ size: [0.62, 8] });
    const values = [data.labels, data.nets, data.cumulative];
    if (!target._walkforwardChart) {
      target._walkforwardChart = new window.uPlot(spec, values, target);
    } else {
      target._walkforwardChart.setData(values);
    }
    if (target.clientWidth) {
      target._walkforwardChart.setSize({ width: target.clientWidth, height: 170 });
    }
    target.dataset.windows = String(data.rows.length);
    target.dataset.cumulative = String(data.cumulative[data.cumulative.length - 1]);
    chip.textContent = `${data.summary.passed_windows || 0}/${data.summary.windows || data.rows.length} pass`;
    sub.textContent =
      `OOS net ${money.format(data.summary.net_usd || 0)} · ` +
      `${data.summary.killed_windows || 0} killed · ${data.source}`;
    return data;
  }

  window.ParesWalkforward = { view, options, paint };
})();
