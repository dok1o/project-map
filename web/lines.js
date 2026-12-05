"use strict";
// Lines: every project is a thick line, like on an underground map. Its folders are stops.
// The line of the chosen project runs through the request field. Nothing is drawn while nothing moves.
Scenes.lines = () => {
  const stage = Stage(1, paint), canvas = stage.list[0], ctx = canvas.getContext("2d"), still = CALM();
  const INK = "#0e1420", BG = "#eef1f4", FONT = "Bahnschrift, 'Segoe UI', sans-serif";
  let rows = [], links = [], mode = "ask", active = "", hover = null, marks = new Map(), pick = () => {}, born = 0, train = null, scroll = 0, W = 1, H = 1, T = 0, spots = [];

  function set(projects, branches, between) {
    const old = new Map(rows.map(r => [r.id, r]));
    rows = projects.map(p => {
      const dirs = new Map();
      for (const [path, n] of p.stars) { const d = path.includes("/") ? path.split("/")[0] : ""; if (d) dirs.set(d, (dirs.get(d) || 0) + n); }
      const stops = [...dirs].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([d]) => ({ kind: "folder", project: p.id, id: d + "/", label: d }));
      return { id: p.id, name: p.name, color: p.color, stops, now: old.get(p.id)?.now, services: p.integrations, branches: branches.filter(b => b.id === p.id).map(b => ({ kind: "branch", project: p.id, id: b.name, label: b.title })) };
    });
    const seen = new Set(); links = between.filter(l => { const k = [l.from, l.to].sort().join("|"); return l.from !== l.to && !seen.has(k) && seen.add(k); });
    if (!born) born = still ? -9 : T;
    stage.wake();
  }
  // Where the six corners of a line should be now.
  function goal(r, i) {
    const n = rows.length;
    if (mode === "map") {
      const gap = Math.max(92, Math.min(150, (H - 150) / n)), y = 96 + i * gap - scroll, x0 = 132, x1 = W > 1000 ? W - 440 : W - 60, jog = Math.min(24, gap / 4), xm = x0 + (x1 - x0) * .54;
      return [[x0, y + jog], [xm - jog, y + jog], [xm, y], [xm + 60, y], [x1 - 20, y], [x1, y]];
    }
    const y = H * (mode === "read" ? .84 : .77) + (i - (n - 1) / 2) * Math.min(24, H * .3 / n), box = document.querySelector(".composer")?.getBoundingClientRect();
    if (r.id !== active || !box) return [[-30, y], [W * .2, y], [W * .3, y], [W * .7, y], [W * .8, y], [W + 30, y]];
    const yc = box.top + box.height / 2, d = Math.abs(y - yc), a = box.left - 34, b = box.right + 34;
    return [[-30, y], [a - d, y], [a, yc], [b, yc], [b + d, y], [W + 30, y]];
  }
  function trace(p) {
    ctx.beginPath(); ctx.moveTo(...p[0]);
    for (let i = 1; i < 5; i++) ctx.arcTo(...p[i], ...p[i + 1], 26);
    ctx.lineTo(...p[5]);
  }
  const length = p => p.slice(1).reduce((s, q, i) => s + Math.hypot(q[0] - p[i][0], q[1] - p[i][1]), 0);
  function at(p, x) { for (let i = 1; i < 6; i++) if (x <= p[i][0]) { const a = p[i - 1], k = (x - a[0]) / (p[i][0] - a[0] || 1); return a[1] + (p[i][1] - a[1]) * k; } return p[5][1]; }
  function text(t, x, y, o = {}) {
    ctx.font = `${o.bold ? 700 : 500} ${o.size || 13}px ${FONT}`; ctx.textAlign = o.align || "center";
    if (o.max) { let s = t; while (s.length > 3 && ctx.measureText(s + "…").width > o.max) s = s.slice(0, -1); if (ctx.measureText(t).width > o.max) t = s.trimEnd() + "…"; }
    ctx.lineWidth = 5; ctx.strokeStyle = BG; ctx.strokeText(t, x, y); ctx.fillStyle = o.color || INK; ctx.fillText(t, x, y);
  }
  function stop(s, x, y, color, big) {
    spots.push({ ...s, x, y });
    ctx.beginPath(); ctx.arc(x, y, big ? 11 : 8, 0, 7); ctx.fillStyle = s.marked ? "#ffd23c" : "#fff"; ctx.fill(); ctx.lineWidth = big ? 5 : 4; ctx.strokeStyle = s.kind === "branch" ? color : INK; ctx.stroke();
  }

  function paint(dt, resized) {
    T += dt;
    if (resized) { W = stage.W; H = stage.H; }
    ctx.setTransform(stage.scale, 0, 0, stage.scale, 0, 0); ctx.clearRect(0, 0, W, H); ctx.lineCap = ctx.lineJoin = "round";
    const map = mode === "map", k = still || !dt ? 1 : 1 - Math.exp(-dt * 7);
    let moving = false, busy = false;
    spots = [];
    rows.forEach((r, i) => {
      const want = goal(r, i);
      r.now ??= want.map(p => [...p]);
      r.now.forEach((p, j) => [0, 1].forEach(c => { const d = want[j][c] - p[c]; if (Math.abs(d) > .4) { p[c] += d * k; moving = true; } else p[c] = want[j][c]; }));
      r.grow = ease((T - born - i * .12) / 1.1); if (r.grow < 1) moving = true;
    });
    const order = [...rows].sort((a, b) => (a.id === active) - (b.id === active));
    for (const r of order) {
      const on = r.id === active, len = length(r.now) + 40, lit = on || hover?.project === r.id || hover?.id === r.id;
      ctx.globalAlpha = mode === "read" && !on ? .35 : 1;
      ctx.setLineDash(r.grow < 1 ? [len * r.grow, len] : []);
      trace(r.now); ctx.strokeStyle = BG; ctx.lineWidth = on ? 22 : 16; ctx.stroke();
      trace(r.now); ctx.strokeStyle = r.color; ctx.lineWidth = lit ? 14 : 10; ctx.stroke();
      if (on && train) { // a train runs along the line
        const g = (T - train.t) / train.s, w = 70;
        if (g < 1) { ctx.setLineDash([w, len * 3]); ctx.lineDashOffset = w - g * (len + w); trace(r.now); ctx.strokeStyle = "#fff"; ctx.lineWidth = 5; ctx.stroke(); ctx.lineDashOffset = 0; moving = true; } else train = null;
      }
      ctx.setLineDash([]); ctx.globalAlpha = 1;
    }
    if (map) for (const r of order) {
      if (r.grow < .6) continue;
      const p = r.now, x0 = p[0][0], x1 = p[5][0], on = r.id === active, found = marks.get(r.id) || [];
      const list = found.length ? found.slice(0, 5).map(f => ({ kind: "file", project: r.id, id: f, label: f.split("/").pop(), marked: true })) : r.stops, step = (x1 - x0 - 70) / Math.max(1, list.length);
      if (on) links.filter(l => l.from === r.id || l.to === r.id).forEach((l, n) => { const o = rows.find(q => q.id === (l.from === r.id ? l.to : l.from)); if (!o) return; // linked projects
        const x = x1 - 14 - n * 18, a = at(p, x), b = at(o.now, x); ctx.beginPath(); ctx.moveTo(x, a); ctx.lineTo(x, b); ctx.strokeStyle = INK; ctx.lineWidth = 4; ctx.setLineDash([1, 9]); ctx.stroke(); ctx.setLineDash([]); stop({ kind: "project", id: o.id, project: o.id, label: o.name, quiet: true }, x, b, o.color); });
      text(r.name, x0 - 6, p[0][1] - 18, { bold: true, size: on ? 21 : 18, align: "left", max: (x1 - x0) * .5 });
      spots.push({ kind: "project", id: r.id, project: r.id, label: r.name, x: x0, y: p[0][1], quiet: true });
      list.forEach((s, n) => { const x = x0 + 46 + step * n, y = at(p, x), h = hover && hover.id === s.id && hover.project === r.id; stop(s, x, y, r.color, h); text(s.label, x, y + 27, { bold: h, max: h ? 0 : step - 12 }); });
      r.branches.slice(0, 3).forEach((s, n) => { // a branch that waits for a decision leaves the line
        const x = x1 - 60 - n * 90, y = at(p, x), q = 30; ctx.beginPath(); ctx.moveTo(x - q, y); ctx.lineTo(x, y - q); ctx.lineTo(x + 22, y - q); ctx.strokeStyle = r.color; ctx.lineWidth = 6; ctx.stroke();
        if (!still) { ctx.globalAlpha = .35; ctx.beginPath(); ctx.arc(x + 22, y - q, 11 + 5 * (1 + Math.sin(T * 3)), 0, 7); ctx.fillStyle = r.color; ctx.fill(); ctx.globalAlpha = 1; busy = true; }
        const h = hover?.id === s.id; stop(s, x + 22, y - q, r.color, h); if (h) text(s.label, x, y - q - 18, { bold: true, max: 330 });
      });
    }
    stage.rest = moving ? 0 : 33; // only the waiting branches blink, they do not need every frame
    return moving || busy;
  }

  canvas.onpointermove = e => {
    const near = spots.map(s => [Math.hypot(s.x - e.clientX, s.y - e.clientY), s]).sort((a, b) => a[0] - b[0])[0];
    let h = near && near[0] < 24 ? near[1] : null;
    if (!h) { const r = rows.find(r => e.clientX > r.now[0][0] - 20 && e.clientX < r.now[5][0] + 20 && Math.abs(at(r.now, e.clientX) - e.clientY) < 16); if (r) h = { kind: "project", id: r.id, project: r.id }; }
    if (h?.id !== hover?.id || h?.project !== hover?.project) { hover = h; canvas.style.cursor = h ? "pointer" : ""; stage.wake(100); }
  };
  canvas.onclick = () => { if (hover) pick(hover); };
  canvas.onpointerleave = () => { hover = null; stage.wake(100); };
  canvas.addEventListener("wheel", e => { const most = Math.max(0, rows.length * 92 + 100 - H); scroll = Math.max(0, Math.min(most, scroll + e.deltaY * .6)); stage.wake(600); }, { passive: true });

  return {
    set, stop: stage.stop,
    view(m) { mode = m; hover = null; canvas.classList.toggle("live", m === "map"); stage.wake(); },
    select(id) { if (id !== active) { active = id; train = still ? null : { t: T + .35, s: 1.5 }; stage.wake(2200); } },
    pulse() { if (!still) { train = { t: T, s: 1.2 }; stage.wake(1500); } },
    mark(id, paths) { marks = new Map([[id, paths]]); stage.wake(); },
    onpick(fn) { pick = fn; },
  };
};
