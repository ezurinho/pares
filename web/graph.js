"use strict";

/**
 * Correlation network of the universe.
 *
 * Nodes are symbols, edges are the strongest daily-return correlations in the
 * selected window. The layout is deterministic (force simulation, no random
 * seed) so the picture is stable between refreshes.
 */
(() => {
  const GROUP_COLORS = {
    core: "#b9a2ff",
    liquid: "#74dcb8",
    alt_l1: "#f0c983",
    l2_defi: "#ff8fa3",
  };
  const FALLBACK = "#8aa0ff";
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function create({ canvas, tip, chip, sub, top }) {
    const ctx = canvas.getContext("2d");
    let nodes = [];
    let edges = [];
    let byId = new Map();
    let width = 0;
    let height = 0;
    let hover = null;
    let pointer = { x: 0, y: 0 };
    let clock = 0;
    let raf = null;
    let lastPayload = null;
    // Adjacency is rebuilt only when the data changes, never inside the frame.
    let neighboursOf = new Map();

    function colorFor(group) {
      return GROUP_COLORS[group] ?? FALLBACK;
    }

    function radiusFor(node) {
      const adv = Math.max(node.adv_usd || 0, 1);
      return 3.2 + Math.min(5.6, Math.log10(adv / 1e6) * 1.9);
    }

    /* ---------- layout ---------- */

    function layout(payload) {
      width = canvas.clientWidth || 800;
      height = canvas.clientHeight || 320;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const total = payload.nodes.length;
      nodes = payload.nodes.map((node, index) => {
        const angle = (index / Math.max(total, 1)) * Math.PI * 2;
        return {
          ...node,
          x: width / 2 + Math.cos(angle) * width * 0.28,
          y: height / 2 + Math.sin(angle) * height * 0.28,
          vx: 0,
          vy: 0,
        };
      });
      byId = new Map(nodes.map((node) => [node.symbol, node]));
      edges = payload.edges.filter((edge) => byId.has(edge.a) && byId.has(edge.b));
      neighboursOf = new Map(nodes.map((node) => [node.symbol, new Set()]));
      for (const edge of edges) {
        neighboursOf.get(edge.a)?.add(edge.b);
        neighboursOf.get(edge.b)?.add(edge.a);
      }

      for (let step = 0; step < 380; step += 1) simulate();
      separate();
      fit();
      // Labels need air in the final coordinates too: fit() compresses, and two
      // nodes that were apart before the scale can end up on top of each other.
      separate();
      updateChip(payload);
      renderRanking(payload);
    }

    function simulate() {
      for (let i = 0; i < nodes.length; i += 1) {
        for (let j = i + 1; j < nodes.length; j += 1) {
          const a = nodes[i];
          const b = nodes[j];
          const dx = b.x - a.x;
          const dy = b.y - a.y;
          const dist2 = dx * dx + dy * dy || 0.01;
          const dist = Math.sqrt(dist2);
          const force = 4200 / dist2;
          const fx = (dx / dist) * force;
          const fy = (dy / dist) * force;
          a.vx -= fx;
          a.vy -= fy;
          b.vx += fx;
          b.vy += fy;
        }
      }
      for (const edge of edges) {
        const a = byId.get(edge.a);
        const b = byId.get(edge.b);
        const target = 130 * (1.18 - Math.abs(edge.rho));
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.hypot(dx, dy) || 0.01;
        const force = (dist - target) * 0.014;
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        a.vx += fx;
        a.vy += fy;
        b.vx -= fx;
        b.vy -= fy;
      }
      for (const node of nodes) {
        node.vx += (width / 2 - node.x) * 0.004;
        node.vy += (height / 2 - node.y) * 0.006;
        node.vx *= 0.84;
        node.vy *= 0.84;
        node.x += node.vx;
        node.y += node.vy;
      }
    }

    function fit() {
      if (!nodes.length) return;
      const pad = 40;
      // A symbol with no edges only widens the bounding box and squashes the
      // network into a corner, leaving a dead gap, so it gets its own gutter.
      // That only works for a handful: with none, or with many (the lake is
      // empty and every symbol is alone), a column would stack labels on top of
      // each other and everyone shares the same pool instead.
      const isolated = nodes.filter((node) => neighboursOf.get(node.symbol)?.size === 0);
      const useGutter = isolated.length > 0 && isolated.length <= 4;
      const pool = useGutter ? nodes.filter((node) => neighboursOf.get(node.symbol)?.size > 0) : [];
      const frame = pool.length ? pool : nodes;
      const gutter = useGutter ? 56 : 0;
      const xs = frame.map((node) => node.x);
      const ys = frame.map((node) => node.y);
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = Math.min(...ys);
      const maxY = Math.max(...ys);
      const availW = width - pad * 2 - gutter;
      const scaleX = availW / Math.max(maxX - minX, 1);
      const scaleY = (height - pad * 2) / Math.max(maxY - minY, 1);
      // Fit by the tighter axis: a uniform scale larger than scaleY would push
      // the drawing above and below the canvas. The wide panel is used by
      // stretching x only, up to 2.6× so a 1920 px monitor still fills instead
      // of leaving a third of the canvas empty.
      const scale = Math.min(scaleX, scaleY);
      const stretch = Math.min(scaleX / scale, 2.6);
      const offsetX = gutter + pad + (availW - (maxX - minX) * scale * stretch) / 2;
      const offsetY = (height - (maxY - minY) * scale) / 2;
      for (const node of frame) {
        node.x = offsetX + (node.x - minX) * scale * stretch;
        node.y = offsetY + (node.y - minY) * scale;
      }
      if (!useGutter) return;
      isolated.forEach((node, index) => {
        node.x = pad * 0.7;
        node.y = pad + ((index + 0.5) * (height - pad * 2)) / isolated.length;
      });
    }

    /* ---------- drawing ---------- */

    // Labels and node circles need air: push apart anything closer than 30 px.
    function separate() {
      const minDist = 30;
      for (let pass = 0; pass < 14; pass += 1) {
        for (let i = 0; i < nodes.length; i += 1) {
          for (let j = i + 1; j < nodes.length; j += 1) {
            const a = nodes[i];
            const b = nodes[j];
            const dx = b.x - a.x;
            const dy = b.y - a.y;
            const dist = Math.hypot(dx, dy) || 0.01;
            if (dist >= minDist) continue;
            const push = (minDist - dist) / 2;
            const ux = dx / dist;
            const uy = dy / dist;
            a.x -= ux * push;
            a.y -= uy * push;
            b.x += ux * push;
            b.y += uy * push;
          }
        }
      }
      // 30 px keeps the symbol label (drawn ~22 px under the node) inside.
      const pad = 30;
      for (const node of nodes) {
        node.x = Math.min(Math.max(node.x, pad), width - pad);
        node.y = Math.min(Math.max(node.y, pad), height - pad);
      }
    }

    function draw() {
      ctx.clearRect(0, 0, width, height);
      const focus = hover;

      for (const edge of edges) {
        const a = byId.get(edge.a);
        const b = byId.get(edge.b);
        const incident = focus && (edge.a === focus || edge.b === focus);
        const strength = Math.min(Math.abs(edge.rho), 1);
        const dim = focus && !incident ? 0.16 : 1;
        const alpha = (0.08 + 0.42 * strength) * dim;
        ctx.strokeStyle =
          edge.rho >= 0 ? `rgba(167,139,250,${alpha.toFixed(3)})` : `rgba(255,143,163,${alpha.toFixed(3)})`;
        ctx.lineWidth = 0.5 + 1.9 * strength * (incident ? 1.5 : 1);
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }

      // A single pulse travels the strongest edge, slowly. Decorative but tied
      // to real data: there is no pulse if there are no edges.
      if (edges.length && !reducedMotion) {
        const top = edges[0];
        const a = byId.get(top.a);
        const b = byId.get(top.b);
        const phase = (Math.sin(clock * 0.9) + 1) / 2;
        const px = a.x + (b.x - a.x) * phase;
        const py = a.y + (b.y - a.y) * phase;
        ctx.fillStyle = "rgba(237,226,255,0.85)";
        ctx.beginPath();
        ctx.arc(px, py, 2.2, 0, Math.PI * 2);
        ctx.fill();
      }

      for (const node of nodes) {
        const isFocus = node.symbol === focus;
        const incident = focus && neighboursOf.get(focus)?.has(node.symbol);
        const dim = focus && !isFocus && !incident ? 0.28 : 1;
        const radius = radiusFor(node);
        const scale = isFocus ? 1.35 : 1;

        ctx.globalAlpha = dim;
        ctx.fillStyle = colorFor(node.group);
        ctx.beginPath();
        ctx.arc(node.x, node.y, radius * scale, 0, Math.PI * 2);
        ctx.fill();

        if (isFocus) {
          ctx.strokeStyle = "rgba(242,236,251,0.75)";
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.arc(node.x, node.y, radius * scale + 4, 0, Math.PI * 2);
          ctx.stroke();
        }

        ctx.font = `${isFocus ? "600" : "500"} ${isFocus ? 11 : 10}px ui-monospace, monospace`;
        ctx.textAlign = "center";
        ctx.lineWidth = 3;
        ctx.strokeStyle = "rgba(10,8,16,0.9)";
        ctx.strokeText(node.symbol, node.x, node.y + radius + 13);
        ctx.fillStyle = isFocus ? "rgba(242,236,251,0.98)" : "rgba(186,168,212,0.95)";
        ctx.fillText(node.symbol, node.x, node.y + radius + 13);
        ctx.globalAlpha = 1;
      }
    }

    function loop() {
      clock += 0.016;
      draw();
      raf = requestAnimationFrame(loop);
    }

    function start() {
      if (reducedMotion || raf) return;
      raf = requestAnimationFrame(loop);
    }

    function stop() {
      if (raf) cancelAnimationFrame(raf);
      raf = null;
    }

    /* ---------- tooltip ---------- */

    function neighbours(symbol) {
      return edges
        .filter((edge) => edge.a === symbol || edge.b === symbol)
        .sort((a, b) => Math.abs(b.rho) - Math.abs(a.rho))
        .slice(0, 4)
        .map((edge) => ({
          symbol: edge.a === symbol ? edge.b : edge.a,
          rho: edge.rho,
        }));
    }

    function showTip(node) {
      const origin = byId.get(node.symbol);
      const rows = neighbours(node.symbol)
        .map(
          (item) =>
            `<div class="tip-row"><span>${item.symbol}</span><b class="${item.rho >= 0 ? "pos" : "neg"}">${item.rho.toFixed(2)}</b></div>`,
        )
        .join("");
      const adv = origin.adv_usd
        ? ` · ${new Intl.NumberFormat("es-AR", { notation: "compact", maximumFractionDigits: 1 }).format(origin.adv_usd)} USD/día`
        : "";
      tip.innerHTML =
        `<div class="tip-head">${node.symbol}<span>${node.group}${adv}</span></div>` +
        (rows || '<div class="tip-row muted">sin correlaciones sobre el umbral</div>');
      const box = canvas.getBoundingClientRect();
      const x = pointer.x - box.left;
      const y = pointer.y - box.top;
      tip.hidden = false;
      const tw = tip.offsetWidth;
      const th = tip.offsetHeight;
      tip.style.left = `${Math.min(Math.max(8, x + 14), width - tw - 8)}px`;
      tip.style.top = `${Math.min(Math.max(8, y - th - 12), height - th - 8)}px`;
    }

    function nearest(event) {
      const box = canvas.getBoundingClientRect();
      const x = event.clientX - box.left;
      const y = event.clientY - box.top;
      let best = null;
      let bestDist = 26;
      for (const node of nodes) {
        const dist = Math.hypot(node.x - x, node.y - y);
        if (dist < bestDist) {
          best = node.symbol;
          bestDist = dist;
        }
      }
      return best;
    }

    function renderRanking(payload) {
      if (!top) return;
      const rows = payload.edges.slice(0, 9).map((edge, index) => {
        const width = Math.round(Math.abs(edge.rho) * 100);
        const tone = edge.rho < 0 ? "neg" : "";
        return (
          `<li><span class="rank">${index + 1}</span>` +
          `<span class="pair">${edge.a}–${edge.b}</span>` +
          `<span class="bar"><i style="width:${width}%"></i></span>` +
          `<span class="rho ${tone}">${edge.rho.toFixed(2)}</span></li>`
        );
      });
      top.innerHTML = rows.length
        ? rows.join("")
        : '<li><span class="rank">·</span><span class="pair muted">sin enlaces sobre el umbral</span></li>';
    }

    function updateChip(payload) {
      if (!chip) return;
      chip.textContent = `${payload.nodes.length} símbolos · ${payload.edges.length} enlaces`;
      if (sub) {
        const threshold = (payload.min_rho ?? 0.45).toFixed(2).replace(".", ",");
        sub.textContent =
          `Retornos diarios · ${payload.window_days} d · |ρ| ≥ ${threshold} · ` +
          `${payload.top ?? 3} aristas por símbolo`;
      }
    }

    /* ---------- wiring ---------- */

    canvas.addEventListener("mousemove", (event) => {
      pointer = { x: event.clientX, y: event.clientY };
      const found = nearest(event);
      if (found === hover) {
        if (hover) draw();
        return;
      }
      hover = found;
      if (hover) {
        const node = byId.get(hover);
        showTip(node);
        canvas.style.cursor = "pointer";
      } else {
        tip.hidden = true;
        canvas.style.cursor = "default";
      }
      draw();
    });

    canvas.addEventListener("mouseleave", () => {
      hover = null;
      tip.hidden = true;
      canvas.style.cursor = "default";
      draw();
    });

    new ResizeObserver(() => {
      if (!lastPayload || !nodes.length) return;
      layout(lastPayload);
      // The cursor is no longer where the tooltip was anchored.
      hover = null;
      tip.hidden = true;
      draw();
    }).observe(canvas);

    document.addEventListener("visibilitychange", () => {
      if (document.hidden) stop();
      else start();
    });

    return {
      setData(payload) {
        // New data invalidates both the hover target and the tooltip numbers.
        lastPayload = payload;
        hover = null;
        tip.hidden = true;
        canvas.style.cursor = "default";
        layout(payload);
        draw();
        start();
      },
    };
  }

  window.ParesGraph = { create };
})();
