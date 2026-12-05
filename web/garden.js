"use strict";
// Garden: every project is a flower, its biggest files are leaves, branches that wait for a decision are buds.
// Flower heads are painted once and then only moved, so the wind costs very little.
Scenes.garden = () => {
  const stage = Stage(2, paint), [back, front] = stage.list, sky = back.getContext("2d"), ctx = front.getContext("2d"), still = CALM(), PI = Math.PI;
  const INK = "#14352c", FONT = "'Sitka Text', Constantia, Georgia, serif";
  let plants = [], links = [], mode = "ask", active = "", hover = null, marks = new Map(), pick = () => {}, W = 1, H = 1, T = still ? 4 : 0, born = null, gust = 0, petals = [], spots = [], blades = [], wild = [];

  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const mix = (a, b, t) => { const y = rgb(b); return "#" + rgb(a).map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, "0")).join(""); };

  // Rings of petals (how many, length, half width), tip (0 round, 1 with a notch, 2 pointed), size and colours of the heart.
  const KINDS = [
    { rings: [[8, 1, .37]], tip: 1, heart: .17, core: ["#ffd75e", "#d9930f"] },
    { rings: [[21, 1, .13], [19, .84, .13], [17, .62, .12]], tip: 0, heart: .2, core: ["#7a3b1e", "#3c1c12"] },
    { rings: [[7, 1, .44], [6, .86, .4]], tip: 0, heart: .17, core: ["#3b3158", "#1c1730"], halo: "#f4efff" },
    { rings: [[19, 1, .14], [19, .88, .14]], tip: 2, heart: .4, core: ["#8a5526", "#4a2a14"] },
    { rings: [[13, 1, .17], [12, .74, .15], [9, .5, .12]], tip: 1, heart: .13, core: ["#5b3fa0", "#2c2260"] },
    { rings: [[16, 1, .2], [15, .84, .19], [13, .67, .18], [10, .49, .16], [7, .3, .13]], tip: 2, heart: 0, core: ["#fff", "#fff"] },
    { rings: [[4, 1, .74], [4, .84, .66]], tip: 1, heart: .16, core: ["#5a6b3a", "#1d1a20"], halo: "#3a1620" },
    { rings: [[5, 1, .56], [5, .7, .44]], tip: 0, heart: .18, core: ["#fff1a8", "#b8a032"] },
  ];
  function petal(c, L, w, tip) {
    c.beginPath(); c.moveTo(0, 0);
    if (tip === 1) { c.bezierCurveTo(w * .5, -L * .2, w * 1.35, -L * .72, w * .62, -L * .97); c.quadraticCurveTo(w * .25, -L * 1.05, 0, -L * .92); c.quadraticCurveTo(-w * .25, -L * 1.05, -w * .62, -L * .97); c.bezierCurveTo(-w * 1.35, -L * .72, -w * .5, -L * .2, 0, 0); }
    else { const a = tip ? .62 : 1.1, b = tip ? .72 : .96; c.bezierCurveTo(w * 1.05, -L * .28, w * a, -L * b, 0, -L); c.bezierCurveTo(-w * a, -L * b, -w * 1.05, -L * .28, 0, 0); }
  }
  const sheet = (w, h = w) => Object.assign(document.createElement("canvas"), { width: w, height: h });
  function head(kind, color, seed, size) {
    const s = sheet(size), c = s.getContext("2d"), R = size / 2 * .95, k = KINDS[kind], r = seeded(seed), deep = mix(color, "#3a0f3c", .42), light = mix(color, "#ffffff", .42);
    c.translate(size / 2, size / 2); c.lineCap = "round";
    k.rings.forEach(([n, len, wid], ring) => {
      const turn = ring * PI / n + r();
      // every second petal lies on top of its neighbours
      for (const odd of [0, 1]) for (let i = odd; i < n; i += 2) {
        const L = R * len * (.93 + r() * .07), w = R * wid;
        c.save(); c.rotate(turn + i * 2 * PI / n + (r() - .5) * .07);
        const g = c.createLinearGradient(0, 0, 0, -L); g.addColorStop(0, deep); g.addColorStop(.42, mix(color, "#ffffff", ring * .07)); g.addColorStop(1, mix(light, color, r() * .4));
        c.shadowColor = "rgb(40 10 40 / .3)"; c.shadowBlur = size * .025; petal(c, L, w, k.tip); c.fillStyle = g; c.fill(); c.shadowBlur = 0;
        c.strokeStyle = "rgb(255 255 255 / .16)"; c.lineWidth = size / 260;
        for (const v of [-.45, 0, .45]) { c.beginPath(); c.moveTo(0, -L * .25); c.quadraticCurveTo(w * v * .8, -L * .6, w * v, -L * .86); c.stroke(); }
        c.restore();
      }
    });
    if (k.halo) { const g = c.createRadialGradient(0, 0, 0, 0, 0, R * .36); g.addColorStop(.45, k.halo); g.addColorStop(1, k.halo + "00"); c.fillStyle = g; c.beginPath(); c.arc(0, 0, R * .36, 0, 7); c.fill(); }
    if (k.heart) {
      const q = R * k.heart, g = c.createRadialGradient(-q * .3, -q * .3, 0, 0, 0, q); g.addColorStop(0, k.core[0]); g.addColorStop(1, k.core[1]);
      c.shadowColor = "rgb(30 10 20 / .5)"; c.shadowBlur = size * .03; c.fillStyle = g; c.beginPath(); c.arc(0, 0, q, 0, 7); c.fill(); c.shadowBlur = 0;
      for (let i = 0; i < 90; i++) { const a = i * 2.39996, d = q * 1.06 * Math.sqrt(i / 90); c.fillStyle = i % 3 ? mix(k.core[0], "#ffe9a0", .35) : k.core[1]; c.globalAlpha = .75; c.beginPath(); c.arc(Math.cos(a) * d, Math.sin(a) * d, q * .062, 0, 7); c.fill(); }
      c.globalAlpha = 1;
    }
    return s;
  }
  const leaf = (() => { // one leaf, its base at the left middle
    const s = sheet(200, 84), c = s.getContext("2d"), g = c.createLinearGradient(0, 0, 200, 84); g.addColorStop(0, "#2f7a4c"); g.addColorStop(.6, "#5aa763"); g.addColorStop(1, "#93cd83");
    c.beginPath(); c.moveTo(2, 42); c.bezierCurveTo(50, -10, 140, -2, 198, 40); c.bezierCurveTo(140, 70, 60, 92, 2, 42); c.fillStyle = g; c.fill();
    c.strokeStyle = "rgb(225 250 215 / .5)"; c.lineWidth = 2.4; c.beginPath(); c.moveTo(4, 42); c.quadraticCurveTo(100, 34, 190, 40); c.stroke(); c.lineWidth = 1.2;
    for (let x = 34; x < 160; x += 22) for (const d of [-1, 1]) { c.beginPath(); c.moveTo(x, 39); c.quadraticCurveTo(x + 16, 39 + d * 13, x + 30, 39 + d * 22); c.stroke(); }
    return s;
  })();

  function set(projects, branches, between) {
    const old = new Map(plants.map(p => [p.id, p]));
    plants = projects.map((p, i) => {
      const o = old.get(p.id), r = seeded(p.id);
      return { id: p.id, name: p.name, color: p.color, i, now: o?.now, born: o?.born, lean: (r() - .5) * .5, turn: r() * 6, files: [...p.stars].sort((a, b) => b[1] - a[1]).slice(0, 9).map(s => s[0]),
        img: o?.color === p.color ? o.img : head(i % 8, p.color, p.id, 320), buds: branches.filter(b => b.id === p.id).slice(0, 3).map(b => ({ kind: "branch", project: p.id, id: b.name, label: b.title })) };
    });
    const seen = new Set(); links = between.filter(l => { const k = [l.from, l.to].sort().join("|"); return l.from !== l.to && !seen.has(k) && seen.add(k); }).slice(0, 4);
    stage.wake();
  }

  // The sky, the hills and the far meadow are painted once.
  function scenery() {
    const c = sky, r = seeded("meadow"), fill = (a, b, y0, y1) => { const g = c.createLinearGradient(0, y0, 0, y1); g.addColorStop(0, a); g.addColorStop(1, b); c.fillStyle = g; };
    c.setTransform(stage.scale, 0, 0, stage.scale, 0, 0);
    const g = c.createLinearGradient(0, 0, 0, H * .8); g.addColorStop(0, "#a9d5df"); g.addColorStop(.5, "#d9eeea"); g.addColorStop(.82, "#fdf1d8"); g.addColorStop(1, "#fbe3c4"); c.fillStyle = g; c.fillRect(0, 0, W, H);
    const sun = c.createRadialGradient(W * .7, H * .5, 0, W * .7, H * .5, H * .6); sun.addColorStop(0, "rgb(255 250 228 / .95)"); sun.addColorStop(.18, "rgb(255 243 205 / .5)"); sun.addColorStop(1, "rgb(255 243 205 / 0)"); c.fillStyle = sun; c.fillRect(0, 0, W, H);
    const hill = (y, amp, k, ph) => { c.beginPath(); c.moveTo(0, H); for (let x = 0; x <= W + 20; x += 20) c.lineTo(x, H * (y + amp * Math.sin(x * k / W + ph) + amp * .4 * Math.sin(x * k * 2.3 / W + ph * 2))); c.lineTo(W, H); c.fill(); };
    fill("#b9d8cf", "#cfe5d4", H * .6, H * .8); hill(.66, .035, 5, .6);
    fill("#9ccbb0", "#b5d9b0", H * .66, H * .86); hill(.72, .028, 7, 2.4);
    // a soft line of far trees
    c.fillStyle = "#86bb9f"; for (let x = -10; x < W + 20; x += 15 + r() * 26) { const s = 7 + r() * 15; c.beginPath(); c.ellipse(x, H * (.735 + .012 * Math.sin(x * .006)), s * .85, s, 0, 0, 7); c.fill(); }
    fill("#8cc48b", "#4f9a60", H * .74, H); hill(.765, .014, 6, 1);
    const tones = ["#ffffff", "#ffe08a", "#f3a6c0", "#c9b4f2", "#ffffff", "#f8c08c"];
    for (let i = 0; i < W * .42; i++) { const z = r() ** 1.5, y = H * (.785 + z * .2); c.globalAlpha = .45 + z * .4; c.fillStyle = tones[Math.floor(r() * 6)]; c.beginPath(); c.ellipse(r() * W, y, 1 + z * 4.4, .8 + z * 3, 0, 0, 7); c.fill(); }
    c.globalAlpha = 1;
    const q = seeded("grass"), make = (n, h) => [...Array(Math.round(n))].map(() => ({ x: q() * (W + 40) - 20, h: h * (.45 + q() * .75), w: 1.6 + q() * 2.6, l: (q() - .5) * 26, c: Math.floor(q() * 3) }));
    blades = [make(W / 8, H * .1), make(W / 5, H * .075)];
    const small = [head(0, "#ffffff", "a", 64), head(0, "#f7b6cf", "b", 64), head(7, "#fff0b0", "c", 64), head(4, "#9a8be8", "d", 64)];
    wild = [...Array(Math.round(W / 34))].map(() => ({ x: q() * W, h: H * (.05 + q() * .12), r: 7 + q() * 9, img: small[Math.floor(q() * 4)], a: q() * 6 })).sort((a, b) => b.h - a.h);
  }

  const wind = x => still ? .25 : (Math.sin(T * 1.05 + x * .005) * .6 + Math.sin(T * .43 + x * .011) * .5) * (1 + gust * 2.2) + gust * 1.6;
  const SPOTS = [[.885, .5], [.135, .43], [.955, .33], [.205, .27], [.3, .17], [.7, .19], [.43, .15], [.57, .16], [.79, .24], [.36, .14], [.64, .15], [.5, .13]];
  function goal(p) { // ground point, height and size of the flower
    const n = plants.length, on = p.id === active;
    if (mode === "map") {
      const x0 = 124, x1 = W > 1000 ? W - 400 : W - 20, per = Math.max(Math.min(n, Math.floor((x1 - x0) / 142)), Math.ceil(n / 3)), row = Math.floor(p.i / per), inRow = Math.min(per, n - row * per), k = .74 ** row, gap = (x1 - x0) / inRow;
      const r = Math.min(gap * .42, 74) * k * (on ? 1.14 : 1);
      return [x0 + gap * (p.i % per + .5), H * (.93 - row * .14), H * (.5 + (p.i % 2 ? -.11 : .05)) * k, r, gap];
    }
    const [u, h] = SPOTS[p.i] || [.07 + p.i * .618 % 1 * .88, .13], low = mode === "read" ? .6 : 1;
    return [W * u, H * .965, H * h * low * (on ? 1.1 : 1), (22 + h * 68) * (on ? 1.2 : 1), 0];
  }
  const along = (p, t) => { const a = (1 - t) ** 2, b = 2 * t * (1 - t), c = t * t; return [a * p.x0 + b * p.cx + c * p.x, a * p.y0 + b * p.cy + c * p.y]; };
  function put(img, x, y, a, w, h, ox = .5, oy = .5) { const s = stage.scale, c = Math.cos(a) * s, d = Math.sin(a) * s; ctx.setTransform(c, d, -d, c, x * s, y * s); ctx.drawImage(img, -w * ox, -h * oy, w, h); }
  const flat = () => ctx.setTransform(stage.scale, 0, 0, stage.scale, 0, 0);
  function grass(list, y, tones) {
    tones.forEach((tone, c) => {
      ctx.beginPath();
      for (const b of list) if (b.c === c) { const l = b.l + wind(b.x) * b.h * .16; ctx.moveTo(b.x - b.w, y); ctx.quadraticCurveTo(b.x + l * .15, y - b.h * .6, b.x + l, y - b.h); ctx.quadraticCurveTo(b.x + b.w + l * .3, y - b.h * .55, b.x + b.w, y); }
      ctx.fillStyle = tone; ctx.fill();
    });
  }
  function sign(text, x, y, o = {}) { // a paper tag
    ctx.font = `${o.bold ? 700 : 400} ${o.size || 14}px ${FONT}`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    let t = text; if (o.max && ctx.measureText(t).width > o.max - 22) { while (t.length > 3 && ctx.measureText(t + "…").width > o.max - 22) t = t.slice(0, -1); t = t.trimEnd() + "…"; }
    const w = ctx.measureText(t).width + 22, h = (o.size || 14) + 14; x = Math.max(100 + w / 2, Math.min(W - 8 - w / 2, x));
    ctx.beginPath(); ctx.roundRect(x - w / 2, y - h / 2, w, h, 7); ctx.shadowColor = "rgb(20 60 50 / .3)"; ctx.shadowBlur = 10; ctx.shadowOffsetY = 3; ctx.fillStyle = o.dark ? INK : "#fffdf6"; ctx.fill(); ctx.shadowColor = "transparent"; ctx.shadowBlur = ctx.shadowOffsetY = 0;
    ctx.fillStyle = o.dark ? "#fff" : INK; ctx.fillText(t, x, y + 1);
  }

  function plant(p, map) {
    const [x, y, h, r] = p.now, on = p.id === active, up = ease(p.grow / .75), open = p.grow < .6 ? 0 : 1 + 2.7 * (Math.min(1, (p.grow - .6) / .4) - 1) ** 3 + 1.7 * (Math.min(1, (p.grow - .6) / .4) - 1) ** 2, w = wind(x) * h * .045;
    Object.assign(p, { x0: x, y0: y, x: x + (p.lean * h * .22 + w) * up, y: y - h * up, cx: x - p.lean * h * .18, cy: y - h * .55 * up });
    const thick = Math.max(2.5, r * .1);
    ctx.lineCap = "round"; ctx.beginPath(); ctx.moveTo(x, y); ctx.quadraticCurveTo(p.cx, p.cy, p.x, p.y); ctx.strokeStyle = "#2c6e45"; ctx.lineWidth = thick; ctx.stroke(); ctx.strokeStyle = "#7dbd74"; ctx.lineWidth = thick * .35; ctx.stroke();
    // leaves are files; the ones found or changed last carry a ladybird
    const found = marks.get(p.id) || [], files = [...found, ...p.files.filter(f => !found.includes(f))].slice(0, map ? 8 : 4), n = Math.max(files.length, 2);
    for (let i = 0; i < n; i++) {
      const t = .12 + .62 * (i + .5) / n, side = i % 2 ? 1 : -1, k = Math.max(0, Math.min(1, (p.grow - t * .6) * 4)), [lx, ly] = along(p, t), a = (side > 0 ? -.42 : PI + .42) + side * wind(x + i * 40) * .05, f = files[i], h2 = f && hover?.id === f && hover.project === p.id, len = r * (map ? 1.02 : .92) * (1 - t * .45) * k * (h2 ? 1.18 : 1);
      if (!k) continue;
      put(leaf, lx, ly, a, len, len * .42, 0, .5);
      if (f) {
        const mx = lx + Math.cos(a) * len * .55, my = ly + Math.sin(a) * len * .55;
        if (map) spots.push({ kind: "file", project: p.id, id: f, label: f.split("/").pop(), x: mx, y: my, r: Math.max(11, len * .4) });
        if (i < found.length) { flat(); ctx.fillStyle = "#d8322f"; ctx.beginPath(); ctx.ellipse(mx, my - 3, 6, 5, a, 0, 7); ctx.fill(); ctx.fillStyle = "#1d1a20"; ctx.beginPath(); ctx.arc(mx + 5.5, my - 4, 2.6, 0, 7); ctx.arc(mx - 2, my - 5, 1.2, 0, 7); ctx.arc(mx, my - 1.4, 1.2, 0, 7); ctx.fill(); }
      }
    }
    flat();
    if (on && open > 0) { const g = ctx.createRadialGradient(p.x, p.y, r * .5, p.x, p.y, r * 1.9); g.addColorStop(0, "rgb(255 250 220 / .85)"); g.addColorStop(1, "rgb(255 250 220 / 0)"); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p.x, p.y, r * 1.9, 0, 7); ctx.fill(); }
    const big = 2 * r * open * (hover?.id === p.id ? 1.06 : 1);
    if (big > 0) put(p.img, p.x, p.y, p.turn + w * .008 - (1 - Math.min(1, open)) * 1.2, big, big);
    flat();
    spots.push({ kind: "project", id: p.id, project: p.id, x: p.x, y: p.y, r });
    p.buds.forEach((b, i) => { // closed buds on their own thin stems
      const d = (i % 2 ? -1 : 1) * (r * .75 + i * 13), bx = x + d + wind(x + d) * 4, by = y - h * (.3 + i * .07) * up, glow = still ? .5 : .5 + .5 * Math.sin(T * 2.4 + i);
      ctx.beginPath(); ctx.moveTo(x + d * .25, y); ctx.quadraticCurveTo(x + d * .9, y - h * .1, bx, by); ctx.strokeStyle = "#3f8452"; ctx.lineWidth = 2.6; ctx.stroke();
      ctx.globalAlpha = .28 + glow * .3; ctx.fillStyle = "#fff3b8"; ctx.beginPath(); ctx.arc(bx, by - 9, 15 + glow * 5, 0, 7); ctx.fill(); ctx.globalAlpha = 1;
      ctx.fillStyle = p.color; ctx.beginPath(); ctx.moveTo(bx - 8, by); ctx.bezierCurveTo(bx - 11, by - 13, bx - 3, by - 19, bx, by - 25); ctx.bezierCurveTo(bx + 3, by - 19, bx + 11, by - 13, bx + 8, by); ctx.fill();
      ctx.fillStyle = "#4c9a5c"; ctx.beginPath(); ctx.moveTo(bx - 9, by - 8); ctx.quadraticCurveTo(bx - 4, by - 4, bx, by - 13); ctx.quadraticCurveTo(bx + 4, by - 4, bx + 9, by - 8); ctx.quadraticCurveTo(bx + 8, by + 4, bx, by + 4); ctx.quadraticCurveTo(bx - 8, by + 4, bx - 9, by - 8); ctx.fill();
      if (map) spots.push({ ...b, x: bx, y: by - 10, r: 18 });
    });
  }
  function butterfly(l, i) { // projects that share a service send each other butterflies
    const a = plants.find(p => p.id === l.from), b = plants.find(p => p.id === l.to); if (!a || !b || a.grow < 1 || b.grow < 1) return;
    const s = .5 - .5 * Math.cos(T * .16 + i * 2.1), x = a.x + (b.x - a.x) * s + Math.sin(T * 1.3 + i) * 16, y = a.y + (b.y - a.y) * s - Math.sin(s * PI) * H * .13 - 26 + Math.sin(T * 2.3 + i * 2) * 9, flap = .25 + .75 * Math.abs(Math.sin(T * 7 + i)), tilt = Math.sin(T * 1.3 + i) * .3;
    for (const d of [-1, 1]) {
      ctx.save(); ctx.translate(x, y); ctx.rotate(tilt); ctx.scale(d * flap, 1);
      ctx.strokeStyle = "rgb(60 30 10 / .55)"; ctx.lineWidth = 1.3; ctx.fillStyle = "#f2922e"; ctx.beginPath(); ctx.moveTo(0, 2); ctx.bezierCurveTo(6, -18, 23, -19, 21, -6); ctx.bezierCurveTo(19, 1, 9, 3, 0, 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#ffd27a"; ctx.beginPath(); ctx.moveTo(0, 1); ctx.bezierCurveTo(10, 2, 18, 7, 13, 14); ctx.bezierCurveTo(8, 18, 2, 10, 0, 1); ctx.fill(); ctx.stroke(); ctx.restore();
    }
    ctx.strokeStyle = INK; ctx.lineWidth = 2.2; ctx.beginPath(); ctx.moveTo(x + tilt * 5, y - 5); ctx.lineTo(x - tilt * 5, y + 8); ctx.stroke();
  }

  function paint(dt, resized) {
    if (!still) T += dt;
    if (resized) { W = stage.W; H = stage.H; scenery(); }
    flat(); ctx.clearRect(0, 0, W, H);
    const map = mode === "map", k = still || !dt ? 1 : 1 - Math.exp(-dt * 4.5);
    gust *= Math.exp(-dt * 1.1); spots = []; born ??= T;
    for (const p of plants) {
      const want = goal(p); p.now ??= [...want]; p.now = p.now.map((v, i) => v + (want[i] - v) * k);
      p.born ??= Math.max(T, born + p.i * .16); p.grow = still ? 1 : Math.max(0, Math.min(1, (T - p.born) / 1.9));
    }
    grass(blades[0], H * .985, ["#6fb277", "#5aa269", "#83c083"]);
    ctx.beginPath(); for (const w of wild) { const l = wind(w.x) * w.h * .1; ctx.moveTo(w.x, H); ctx.quadraticCurveTo(w.x, H - w.h * .6, w.x + l, H - w.h); } ctx.strokeStyle = "#4f9460"; ctx.lineWidth = 1.6; ctx.stroke();
    for (const w of wild) put(w.img, w.x + wind(w.x) * w.h * .1, H - w.h, w.a, w.r * 2, w.r * 2);
    flat();
    const order = [...plants].sort((a, b) => a.now[1] - b.now[1] || (a.id === active) - (b.id === active));
    for (const p of order) plant(p, map);
    grass(blades[1], H + 2, ["#3f8a57", "#4f9a60", "#347a4c"]);
    if (!still) {
      links.slice(0, map ? 4 : 1).forEach(butterfly);
      if (petals.length < 5 && Math.random() < dt * .5) drop(plants[Math.floor(Math.random() * plants.length)], 1);
      petals = petals.filter(q => {
        q.a += dt * q.s; q.x += (34 + wind(q.y) * 22 + gust * 330 * q.v) * dt; q.y += (17 + Math.sin(q.a) * 22 - gust * 40 * q.v) * dt; q.t += dt;
        ctx.globalAlpha = Math.min(1, q.t * 2, (9 - q.t) / 2); ctx.fillStyle = q.c; ctx.beginPath(); ctx.ellipse(q.x, q.y, q.r, q.r * (.25 + .35 * Math.abs(Math.sin(q.a * .8))), q.a * .5, 0, 7); ctx.fill();
        return q.t < 8.9 && q.x < W + 20 && q.y < H;
      });
      ctx.globalAlpha = 1;
    }
    if (map) for (const p of order) { const on = p.id === active, [x, y, , , gap] = p.now, ty = Math.min(H - 24, y + 16); ctx.globalAlpha = ease(p.grow * 2 - 1); sign(p.name, x, ty, { bold: on, dark: on, size: 15, max: gap - 8 }); spots.push({ kind: "project", id: p.id, project: p.id, x, y: ty, r: 24 }); ctx.globalAlpha = 1; }
    if (hover && hover.kind !== "project") { const s = spots.find(s => s.id === hover.id && s.project === hover.project); if (s) sign(s.label, s.x, s.y - 30, { max: 380 }); }
    stage.rest = mode === "read" ? 50 : 15; // behind a page the wind may be less smooth
    return !still;
  }
  function drop(p, n) { for (; p && p.grow === 1 && n--;) petals.push({ x: p.x + (Math.random() - .5) * p.now[3], y: p.y + (Math.random() - .5) * p.now[3], r: 4 + Math.random() * 5, a: Math.random() * 6, s: .8 + Math.random() * 1.6, v: .4 + Math.random() * .8, t: 0, c: mix(p.color, "#ffffff", Math.random() * .5) }); }

  front.onpointermove = e => {
    const h = spots.filter(s => Math.hypot(s.x - e.clientX, s.y - e.clientY) < s.r).sort((a, b) => a.r - b.r)[0] || null;
    if (h?.id !== hover?.id || h?.project !== hover?.project) { hover = h; front.style.cursor = h ? "pointer" : ""; stage.wake(100); }
  };
  front.onclick = () => { if (hover) pick(hover); };
  front.onpointerleave = () => { hover = null; stage.wake(100); };

  return {
    set, stop: stage.stop,
    view(m) { mode = m; hover = null; front.classList.toggle("live", m === "map"); stage.wake(); },
    select(id) { if (id === active) return; active = id; if (!still) { gust = Math.max(gust, .35); drop(plants.find(p => p.id === id), 7); } stage.wake(); },
    pulse() { if (still) return; gust = 1; const p = plants.find(p => p.id === active); drop(p, 26); for (const o of plants) if (o !== p) drop(o, 4); stage.wake(3000); },
    mark(id, paths) { marks = new Map([[id, paths]]); stage.wake(); },
    onpick(fn) { pick = fn; },
  };
};
