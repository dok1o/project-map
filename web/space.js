"use strict";
// The galaxy: each project is an orbit, its files are stars, its functions are dust, shared services circle the core.
// Stars move on the graphics card. Labels and lines are drawn on a second, flat canvas.
// A real graphics card, not a processor pretending to be one (that takes several cores).
function fast() {
  const g = document.createElement("canvas").getContext("webgl", { failIfMajorPerformanceCaveat: true }); if (!g) return false;
  const i = g.getExtension("WEBGL_debug_renderer_info"), name = String(g.getParameter(i ? i.UNMASKED_RENDERER_WEBGL : g.RENDERER));
  g.getExtension("WEBGL_lose_context")?.loseContext();
  return !/swiftshader|basic render|llvmpipe|software|warp/i.test(name);
}
Scenes.space = () => {
  const stage = Stage(2, paint), [canvas, flat] = stage.list, ctx = flat.getContext("2d");
  const gl = fast() ? canvas.getContext("webgl", { alpha: false, antialias: level < 2, depth: false, stencil: false, failIfMajorPerformanceCaveat: true }) : null;
  const soft = gl ? null : canvas.getContext("2d", { alpha: false }); // no graphics card: the stars are drawn by the processor, fewer times a second
  if (soft && level < 2) setLevel(2);
  const still = CALM(), FOCAL = 1.7, TAU = Math.PI * 2;
  const cam = { yaw: .6, pitch: 1.25, dist: 15, x: 0, y: 0, glow: 0 }, want = { pitch: .3, dist: 3.1, x: 0, y: .36, glow: 1 };
  let built = "";
  let nodes = [], branchStars = [], edges = [], count = { points: 0, lines: 0 }, size = 2, T = 40, wave = -9, mode = "ask", zoom = 1;
  let active = null, grown = 0, ripple = 1, hover = null, marks = new Set(), mouse = null, drag = null, pick = () => {}, W = 1, H = 1;

  const SPACE = `attribute vec4 a, b; attribute vec3 c; varying vec4 v; varying float s;
    uniform float time, yaw, pitch, dist, aspect, px, wave, glow; uniform vec2 shift;
    void main() {
      float g = a.y + a.z * time;
      vec3 p = vec3(a.x * cos(g), a.w + a.x * b.z * sin(g + b.w), a.x * sin(g));
      p = vec3(cos(yaw) * p.x + sin(yaw) * p.z, p.y, cos(yaw) * p.z - sin(yaw) * p.x);
      p = vec3(p.x, cos(pitch) * p.y - sin(pitch) * p.z, sin(pitch) * p.y + cos(pitch) * p.z);
      float w = dist - p.z, d = a.x - wave;
      gl_Position = vec4(p.x * ${FOCAL} / aspect + shift.x * w, p.y * ${FOCAL} + shift.y * w, 0., w);
      s = min(b.x * px / max(w, .05), 120.);
      gl_PointSize = max(s, 1.6);
      v = vec4(c, b.y * glow * min(1., .25 + s / 2.) * smoothstep(.15, 1., w) * (1. + 5. * exp(-d * d * 14.)));
    }`;
  const LIGHT = `precision mediump float; varying vec4 v; varying float s; uniform float line;
    void main() {
      float d = min(1., length(gl_PointCoord - .5) * 2.), k = 1. - smoothstep(.08, .3, d) + .4 * pow(1. - d, 2.6);
      gl_FragColor = vec4(v.rgb * v.a * (line > .5 ? 1. : mix(1., k, smoothstep(2., 5., s))), 1.);
    }`;
  const QUAD = "attribute vec2 p; varying vec2 q; void main() { q = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }";
  const SMOKE = `precision highp float; varying vec2 q;
    float h(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
    float n(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
      return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + 1.), f.x), f.y); }
    float m(vec2 p) { float r = 0., k = .5; for (int i = 0; i < 6; i++) { r += k * n(p); p = p * 2.03 + 7.1; k *= .5; } return r; }
    void main() { vec2 p = q * 4.; float f = m(p + 2.4 * vec2(m(p + 1.7), m(p + 9.2)));
      gl_FragColor = vec4(vec3(pow(smoothstep(.34, .86, f), 1.5) * smoothstep(.3, .56, m(p * 1.7 + 20.))), 1.); }`;
  const SKY = `precision highp float; varying vec2 q; uniform sampler2D smoke; uniform vec2 move; uniform float glow;
    void main() { float f = texture2D(smoke, q * .55 + move).r, g = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
      gl_FragColor = vec4(mix(vec3(.13, .155, .165), vec3(.2, .185, .155), q.x * q.y) * f * glow + (g - .5) / 200., 1.); }`;

  function program(vs, fs) {
    const p = gl.createProgram();
    for (const [t, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    const u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < n; i++) { const name = gl.getActiveUniform(p, i).name; u[name] = gl.getUniformLocation(p, name); }
    return { p, u };
  }
  let stars, sky, quad, points, lines;
  if (gl) {
    stars = program(SPACE, LIGHT); sky = program(QUAD, SKY); points = gl.createBuffer(); lines = gl.createBuffer(); quad = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    // The smoke is computed once and then only moved.
    const N = level ? 512 : 1024, make = program(QUAD, SMOKE), fb = gl.createFramebuffer();
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, N, N, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.MIRRORED_REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, gl.getParameter(gl.TEXTURE_BINDING_2D), 0);
    gl.viewport(0, 0, N, N); full(make);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.deleteFramebuffer(fb); gl.deleteProgram(make.p);
    stars.at = [["a", 4, 0], ["b", 4, 16], ["c", 3, 32]].map(([name, len, at]) => [gl.getAttribLocation(stars.p, name), len, at]);
    gl.blendFunc(gl.ONE, gl.ONE);
  }
  function full(prog) {
    gl.useProgram(prog.p); gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    for (let i = 1; i < 3; i++) gl.disableVertexAttribArray(i);
    const at = gl.getAttribLocation(prog.p, "p");
    gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0);
    gl.disable(gl.BLEND); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.disableVertexAttribArray(at);
  }

  const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255), GREY = [.88, .94, .97];

  // projects: [{id, name, color, stars: [[path, lines]], symbols, integrations}], branches: [{id, title}], links: [{from, to}]
  function set(projects, branches, links) {
    const now = JSON.stringify([projects, branches, links]);
    if (now === built) return; // nothing new: keep the stars where they are
    built = now;
    const P = [], L = [], orbit = o => TAU / (70 * Math.pow(o, 1.2));
    nodes = [];
    const put = n => P.push(n.r, n.a, n.v, n.h || 0, n.size, n.light, n.tilt || 0, n.phase || 0, ...(n.color || GREY));
    const add = n => { nodes.push(n); put(n); };
    const ring = (r, tilt, phase, light) => {
      for (let i = 0; i < 220; i++) for (const k of [i, i + 1]) L.push(r, k / 220 * TAU, 0, 0, 1, light * (.45 + .55 * Math.sin(k / 220 * TAU * 2 + phase) ** 2), tilt, phase, ...GREY);
    };
    const belt = (r, n, wide, rnd) => {
      const v = orbit(r) * .8, knots = [rnd() * TAU, rnd() * TAU, rnd() * TAU];
      for (let i = 0; i < n; i++) {
        const g = () => (rnd() + rnd() + rnd() - 1.5) / 1.5, far = rnd() < .3;
        put({ r: r + g() * wide * (far ? 2 : 1), a: far ? rnd() * TAU : knots[i % 3] + g() * 1.9, v, h: g() * wide * .45, size: .004 + rnd() ** 4 * .016, light: .25 + rnd() * .6 });
      }
    };
    const names = [...new Set(projects.flatMap(p => p.integrations))];
    [.42, .6, .78].forEach((r, i) => ring(r, .05 * i, i * 2, .1));
    names.forEach((name, i) => { const k = i % 3; add({ kind: "service", id: name, label: name, r: [.42, .6, .78][k], a: i * 2.4, v: orbit(.5 + k * .12), tilt: .05 * k, phase: k * 2, size: .05, light: .9 }); });
    projects.forEach((p, i) => {
      const R = 1.12 + i * .52, rnd = seeded(p.id), v = orbit(R), color = rgb(p.color), paths = [0, 1, 2].map(k => ({ r: R + (k - 1) * .05, tilt: .015 + rnd() * .035, phase: rnd() * TAU }));
      paths.forEach(o => ring(o.r, o.tilt, o.phase, .13));
      add({ kind: "project", id: p.id, label: p.name, r: R, a: rnd() * TAU, v, tilt: paths[1].tilt, phase: paths[1].phase, size: .2, light: 1, color });
      for (const [path, n] of p.stars) add({ kind: "file", project: p.id, id: path, label: path, ...paths[Math.floor(rnd() * 3)], a: rnd() * TAU, v, size: .022 + Math.min(.05, Math.sqrt(n) / 700), light: .75 });
      if (!p.stars.length) for (let k = 0; k < 26; k++) put({ ...paths[k % 3], a: rnd() * TAU, v, size: .02 + rnd() * .03, light: .6 });
      branches.filter(b => b.id === p.id).forEach(b => add({ kind: "branch", project: p.id, id: b.name, label: b.title, ...paths[0], a: rnd() * TAU, v, size: .09, light: 1 }));
      belt(R + .26, 1500 + Math.min(4500, p.symbols * 3), .07, rnd);
    });
    const rnd = seeded("sky"), edge = 1.12 + projects.length * .52;
    belt(edge + .45, 3500, .12, rnd); [edge + .15, edge + .8].forEach((r, i) => ring(r, .03, i, .08));
    for (let i = 0; i < 2600; i++) put({ r: 3 + rnd() * 11, a: rnd() * TAU, v: .0006, h: (rnd() - .5) * 11, size: .006 + rnd() ** 5 * .03, light: .2 + rnd() * .45 });
    branchStars = nodes.filter(n => n.kind === "branch");
    const find = (kind, id) => nodes.find(n => n.kind === kind && n.id === id);
    edges = projects.flatMap(p => p.integrations.map(s => [find("project", p.id), find("service", s)])).concat(links.map(l => [find("project", l.from), find("project", l.to)])).filter(e => e[0] && e[1]);
    count = { points: P.length / 11, lines: L.length / 11 }; size = edge;
    if (soft) { dots = new Float32Array(P); segs = new Float32Array(L); }
    if (gl) for (const [buf, data] of [[points, P], [lines, L]]) { gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW); }
    if (active) active = nodes.find(n => n.kind === active.kind && n.id === active.id) || null;
    hover = null;
    aim(); stage.wake();
  }

  function aim() {
    Object.assign(want, {
      ask: { pitch: .3, dist: 3.1, x: 0, y: .36, glow: 1 }, read: { pitch: .55, dist: 4.4, x: 0, y: .1, glow: .3 },
      map: { pitch: want.hand ?? .6, dist: (size * 1.85 + 1.1) * zoom, x: innerWidth > 1000 ? -.27 : 0, y: .02, glow: 1.1 },
    }[mode]);
    flat.classList.toggle("live", mode === "map");
  }
  const CORE = { r: 0, a: 0, v: 0 };
  function place(n) { // same maths as the shader, for labels and the mouse; the result is kept in the star itself
    const g = n.a + n.v * T, y = (n.h || 0) + n.r * (n.tilt || 0) * Math.sin(g + (n.phase || 0)), x0 = n.r * Math.cos(g), z0 = n.r * Math.sin(g);
    const x = Math.cos(cam.yaw) * x0 + Math.sin(cam.yaw) * z0, z = Math.cos(cam.yaw) * z0 - Math.sin(cam.yaw) * x0;
    const w = cam.dist - (Math.sin(cam.pitch) * y + Math.cos(cam.pitch) * z), up = Math.cos(cam.pitch) * y - Math.sin(cam.pitch) * z;
    n.x = (1 + x * FOCAL / (W / H) / w + cam.x) / 2 * W; n.y = (1 - up * FOCAL / w - cam.y) / 2 * H; n.w = w;
    return n;
  }

  function draw3d() {
    const { u, p } = stars;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.useProgram(sky.p); gl.uniform1f(sky.u.glow, .35 + cam.glow * .65); gl.uniform2f(sky.u.move, cam.yaw * .06 + T * .0012, cam.pitch * .12);
    full(sky);
    gl.useProgram(p); gl.enable(gl.BLEND);
    gl.uniform1f(u.time, T); gl.uniform1f(u.yaw, cam.yaw); gl.uniform1f(u.pitch, cam.pitch); gl.uniform1f(u.dist, cam.dist);
    gl.uniform1f(u.aspect, W / H); gl.uniform1f(u.px, canvas.height * FOCAL / 2); gl.uniform1f(u.wave, wave); gl.uniform1f(u.glow, cam.glow);
    gl.uniform2f(u.shift, cam.x, cam.y);
    for (let line = 1; line >= 0; line--) {
      gl.bindBuffer(gl.ARRAY_BUFFER, line ? lines : points); gl.uniform1f(u.line, line);
      for (const [i, len, at] of stars.at) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, len, gl.FLOAT, false, 44, at); }
      gl.drawArrays(line ? gl.LINES : gl.POINTS, 0, line ? count.lines : count.points);
    }
  }
  let dots, segs, img, at = { x: 0, y: 0, s: 0, v: 0 };
  function spot(D, i, cy, sy, cp, sp, px) { // the same maths as the shader
    const r = D[i], g = D[i + 1] + D[i + 2] * T, x0 = r * Math.cos(g), z0 = r * Math.sin(g), y0 = D[i + 3] + (D[i + 6] ? r * D[i + 6] * Math.sin(g + D[i + 7]) : 0);
    const x = cy * x0 + sy * z0, z = cy * z0 - sy * x0, w = cam.dist - sp * y0 - cp * z;
    if (w < .2) return false;
    at.x = (1 + x * FOCAL * canvas.height / canvas.width / w + cam.x) / 2 * canvas.width | 0; at.y = (1 - (cp * y0 - sp * z) * FOCAL / w - cam.y) / 2 * canvas.height | 0;
    at.s = Math.min(D[i + 4] * px / w, 60); at.v = 255 * D[i + 5] * cam.glow * Math.min(1, .25 + at.s / 2) * Math.min(1, w) * (wave > -9 ? 1 + 5 * Math.exp(-((r - wave) ** 2) * 14) : 1);
    return true;
  }
  function drawSoft() {
    const w = canvas.width, h = canvas.height, cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch), px = h * FOCAL / 2;
    if (!img || img.width !== w || img.height !== h) img = soft.createImageData(w, h);
    const d = img.data; new Uint32Array(d.buffer).fill(0xff070605);
    const dot = (x, y, v, D, i) => { if (x >= 0 && x < w && y >= 0 && y < h) { const o = (y * w + x) * 4; d[o] += v * D[i + 8]; d[o + 1] += v * D[i + 9]; d[o + 2] += v * D[i + 10]; } };
    for (let i = 0; i < segs.length; i += 22) {
      if (!spot(segs, i, cy, sy, cp, sp, px)) continue;
      const { x, y, v } = at; if (!spot(segs, i + 11, cy, sy, cp, sp, px)) continue;
      const n = Math.max(Math.abs(at.x - x), Math.abs(at.y - y)); if (n > w) continue;
      for (let k = 0; k < n; k++) dot(x + (at.x - x) * k / n | 0, y + (at.y - y) * k / n | 0, v, segs, i);
    }
    for (let i = 0; i < dots.length; i += 11) {
      if (!spot(dots, i, cy, sy, cp, sp, px)) continue;
      const { x, y, s, v } = at;
      if (s < 2.4) { dot(x, y, v, dots, i); dot(x + 1, y, v * .5, dots, i); dot(x, y + 1, v * .5, dots, i); continue; }
      const r = s / 2; // a soft disc
      for (let b = -r | 0; b <= r; b++) for (let a = -r | 0; a <= r; a++) { const q = Math.hypot(a, b) / r; if (q < 1) dot(x + a, y + b, v * ((q < .08 ? 1 : q > .3 ? 0 : (.3 - q) / .22) + .4 * (1 - q) ** 2.6), dots, i); }
    }
    soft.putImageData(img, 0, 0);
  }
  let taken = [];
  function text(t, x, y, light, big) {
    ctx.font = `${big ? 600 : 400} ${big ? 14 : 12}px ${big ? "Bahnschrift, 'Segoe UI'" : "'Cascadia Mono', Consolas"}, monospace`;
    const w = ctx.measureText(t).width;
    // Never print over another label: try the other side, then above and below.
    const free = [[x, y], [x - w - 28, y], [x, y - 17], [x, y + 17]].find(([l, t]) => !taken.some(o => l < o[2] && l + w > o[0] && Math.abs(t - o[1]) < 15));
    if (!free) return;
    [x, y] = free;
    taken.push([x - 4, y, x + w + 4]);
    ctx.fillStyle = `rgba(0,0,0,${.75 * light})`; ctx.fillText(t, x + 1, y + 1); ctx.fillStyle = `rgba(236,242,245,${light})`; ctx.fillText(t, x, y);
  }
  function beam(a, b, light, grow = 1) {
    const x = a.x + (b.x - a.x) * grow, y = a.y + (b.y - a.y) * grow, g = ctx.createLinearGradient(a.x, a.y, x, y);
    g.addColorStop(0, `rgba(236,242,245,${light * .15})`); g.addColorStop(1, `rgba(236,242,245,${light})`);
    ctx.strokeStyle = g; ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(x, y); ctx.stroke();
  }
  function circle(p, r, light) { ctx.strokeStyle = `rgba(236,242,245,${light})`; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, TAU); ctx.stroke(); }
  function draw2d(dt) {
    ctx.clearRect(0, 0, W, H); ctx.textAlign = "left";
    const core = place(CORE), r = H * FOCAL / 2 / core.w * .045, map = mode === "map", glow = Math.min(1, cam.glow), g = ctx.createRadialGradient(core.x - r * .3, core.y - r * .3, 0, core.x, core.y, r);
    if (active) { grown = still ? 1 : Math.min(1, grown + dt * .95); ctx.lineWidth = 1.6; beam(core, place(active), .8 * glow, 1 - (1 - grown) ** 3); }
    if (active && grown === 1 && ripple < 1 && !still) { ripple += dt * .8; for (const late of [0, .22]) if (ripple > late) circle(active, 8 + 46 * (ripple - late), (1 - ripple) * .9 * glow); }
    ctx.lineWidth = 1;
    const focus = hover || active;
    if (map && focus) for (const [a, b] of edges) if (a === focus || b === focus) beam(place(a === focus ? a : b), place(a === focus ? b : a), .38);
    g.addColorStop(0, `rgba(225,231,234,${glow})`); g.addColorStop(1, `rgba(120,130,136,${glow})`);
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(core.x, core.y, r, 0, TAU); ctx.fill(); circle(core, r * 1.45, .4 * glow);
    if (!map && !(mode === "ask")) return;
    let near = null, best = 18;
    const names = [];
    taken = [];
    for (const n of map ? nodes : branchStars) {
      const p = place(n); if (p.w < .2) continue;
      if (n.kind === "branch") circle(p, 9 + 5 * Math.sin(T * 2.4), .65 * glow);
      if (!map) continue;
      const d = mouse ? Math.hypot(p.x - mouse.x, p.y - mouse.y) - (n.kind === "file" ? 0 : 7) : 99;
      if (d < best) { best = d; near = n; }
      const marked = n.kind === "file" && marks.has(n.project + "/" + n.id);
      if (marked) circle(p, 8, .9);
      if (n.kind === "project") names.push([n === hover ? 0 : 1, n.label, p.x + 14, p.y + 5, .95, true]);
      else if (n === hover || marked || n.kind === "branch" || (focus && n.kind === "service" && edges.some(e => e.includes(focus) && e.includes(n)))) names.push([n === hover ? 0 : marked ? 2 : 3, n.label, p.x + 13, p.y + 4, .88]);
    }
    names.sort((a, b) => a[0] - b[0]).forEach(([, ...label]) => text(...label));
    if (!drag) { hover = near; flat.style.cursor = near ? "pointer" : "grab"; }
    if (hover) circle(place(hover), hover.kind === "project" ? 15 : 8, .8);
  }
  function paint(dt, resized) {
    if (resized) { W = stage.W; H = stage.H; ctx.setTransform(stage.scale, 0, 0, stage.scale, 0, 0); aim(); }
    if (!still) { T += dt; if (!drag) cam.yaw += dt * .012; }
    if (wave > -9) wave = wave > size + 3 ? -9 : wave + dt * 2.3;
    const k = still ? 1 : 1 - Math.exp(-dt * 2.2);
    for (const key of ["pitch", "dist", "x", "y", "glow"]) cam[key] += (want[key] - cam[key]) * k;
    if (gl && count.points) draw3d(); else if (soft && dots) drawSoft();
    draw2d(dt);
    return !still;
  }

  flat.onpointerdown = e => { drag = { x: e.clientX, y: e.clientY, moved: 0 }; flat.setPointerCapture(e.pointerId); };
  flat.onpointermove = e => {
    mouse = { x: e.clientX, y: e.clientY }; stage.wake(200);
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    Object.assign(drag, { x: e.clientX, y: e.clientY, moved: drag.moved + Math.abs(dx) + Math.abs(dy) });
    cam.yaw -= dx * .004; want.pitch = want.hand = Math.max(.08, Math.min(1.5, want.pitch + dy * .004));
  };
  flat.onpointerup = () => { if (drag && drag.moved < 5 && hover) pick(hover); drag = null; };
  flat.onpointercancel = () => drag = null;
  flat.onpointerleave = () => mouse = null;
  flat.addEventListener("wheel", e => { e.preventDefault(); zoom = Math.max(.35, Math.min(1.6, zoom * Math.exp(e.deltaY * .001))); aim(); }, { passive: false });
  if (soft) stage.rest = 80;
  stage.wake();

  return {
    set,
    stop() { stage.stop(); gl?.getExtension("WEBGL_lose_context")?.loseContext(); },
    view(m) { if (mode !== m) { mode = m; hover = null; stage.rest = soft ? m === "read" ? 250 : 80 : m === "read" ? 33 : 0; aim(); stage.wake(); } },
    select(id) { const n = nodes.find(x => x.kind === "project" && x.id === id) || null; if (n !== active) { active = n; grown = 0; ripple = 0; stage.wake(); } },
    pulse() { if (!still) wave = 0; },
    mark(id, paths) { marks = new Set(paths.map(p => id + "/" + p)); stage.wake(); },
    onpick(fn) { pick = fn; },
  };
};
