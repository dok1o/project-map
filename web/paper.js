"use strict";
// Draws documents as they look: Word pages, Excel sheets, slides, PDF. Data comes from projmap/preview.py, and texts are only ever added as text.
const Paper = (() => {
  const put = (e, styles) => { for (const k in styles) if (styles[k] != null && styles[k] !== false) e.style.setProperty(k, styles[k]); return e; };
  let links = [];
  const free = () => { links.forEach(URL.revokeObjectURL); links = []; };
  async function load(f, part) {
    const r = await api("bytes", { id: f.id, path: f.path, part }), raw = atob(r.data), data = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) data[i] = raw.charCodeAt(i);
    return [r, data];
  }
  // Pictures inside a document come when they are about to be seen.
  const eye = new IntersectionObserver(list => { for (const x of list) if (x.isIntersecting) { eye.unobserve(x.target); x.target.show(); } }, { rootMargin: "600px" });
  function later(e, f, part, set) {
    e.show = async () => { try { const r = await api("bytes", { id: f.id, path: f.path, part }); set(`data:${r.type};base64,${r.data}`); } catch { e.classList.add("lost"); } };
    eye.observe(e);
    return e;
  }
  function run([text, s], unit) {
    if (!Object.keys(s).length) return text;
    const e = el(s.v ? s.v === "sup" ? "sup" : "sub" : "span", { textContent: text });
    return put(e, { "font-size": s.z && unit(s.z), "font-weight": s.b ? 700 : s.b === 0 ? 400 : null, "font-style": s.i ? "italic" : null, "text-decoration": s.u || s.s ? [s.u && "underline", s.s && "line-through"].filter(Boolean).join(" ") : null,
      color: s.c, background: s.m && "#ffec80", "font-family": s.ff && `"${s.ff}", "Segoe UI", sans-serif`, "text-transform": s.up && "uppercase" });
  }

  function word(d, f) {
    const unit = z => `max(${(z / 595 * 100).toFixed(2)}cqw, ${(z * .9).toFixed(1)}px)`, pages = [el("div", { className: "a4" })];
    const block = b => {
      if (b.k === "table") return el("table", { className: b.bare ? "bare" : "" }, b.rows.map(r => el("tr", {}, r.map(c => put(el("td", { colSpan: c.span || 1, rowSpan: c.down || 1 }, c.b.map(block)), { background: c.c })))));
      if (b.k === "page") return "";
      const p = el(b.h ? "h" + b.h : "p", {}, b.n && el("i", { textContent: b.n }), b.r.map(r => { if (!r.pic) return run(r, unit); const img = put(el("img", { alt: "" }), { width: r.w ? `${(r.w / 794 * 100).toFixed(1)}cqw` : null }); return later(img, f, r.pic, src => img.src = src); }));
      return put(p, { "text-align": b.a, "padding-left": b.in && `${b.in * 1.6}em`, "font-size": !b.r.length ? unit(11) : null });
    };
    for (const b of d.blocks) b.k === "page" ? pages.push(el("div", { className: "a4" })) : pages.at(-1).append(block(b));
    return el("div", { className: "word" + (d.wide ? " land" : "") }, pages, d.cut && el("p", { className: "soft", textContent: "Показано начало. Целиком документ откроется в программе." }));
  }

  const letter = n => (n > 25 ? letter(Math.floor(n / 26) - 1) : "") + String.fromCharCode(65 + n % 26);
  function grid(s) {
    const cols = Math.max(1, ...s.rows.map(r => r.length), ...s.merges.map(m => m[3] + 1)), skip = new Set(), span = {};
    for (const [a, b, c, d] of s.merges) { span[a + "," + b] = [c - a + 1, d - b + 1]; for (let r = a; r <= c; r++) for (let k = b; k <= d; k++) if (r !== a || k !== b) skip.add(r + "," + k); }
    const on = [...Array(cols).keys()].filter(c => s.widths[c] !== -1);
    return el("table", {}, el("colgroup", {}, el("col"), on.map(c => put(el("col"), { width: (s.widths[c] || 88) + "px" }))), el("thead", {}, el("tr", {}, el("th"), on.map(c => el("th", { textContent: letter(c) })))),
      el("tbody", {}, s.rows.map((r, n) => el("tr", {}, el("th", { textContent: n + 1 }), on.filter(c => !skip.has(n + "," + c)).map(c => {
        const [text, l] = Array.isArray(r[c]) ? r[c] : [r[c] || "", {}], m = span[n + "," + c];
        return put(el("td", { textContent: text, title: text.length > 40 ? text : "", rowSpan: m?.[0] || 1, colSpan: m?.[1] || 1 }), { "font-weight": l.b && 700, "font-style": l.i && "italic", color: l.c, background: l.f, "text-align": l.a });
      })))));
  }
  function excel(d) {
    const box = el("div", { className: "cells", tabIndex: 0 }), tabs = el("div", { className: "tabs", role: "tablist" });
    const show = n => {
      const s = d.sheets[n];
      box.replaceChildren(s.later ? el("p", { className: "soft", textContent: "Лист большой. Откройте файл в программе." }) : s.rows.length ? grid(s) : el("p", { className: "soft", textContent: "Лист пустой." }), s.total > s.rows.length && s.rows.length >= 400 ? el("p", { className: "soft", textContent: `Показаны первые ${s.rows.length} строк из ${s.total}.` }) : "");
      tabs.replaceChildren(...d.sheets.map((x, i) => el("button", { type: "button", role: "tab", "aria-selected": String(i === n), textContent: x.name, onclick: () => show(i) })));
      box.scrollTo(0, 0);
    };
    show(Math.max(0, d.sheets.findIndex(s => s.rows.length)));
    return el("div", { className: "excel" }, box, d.sheets.length > 1 && tabs);
  }

  function chart(c, w) {
    const s = svg("svg", { viewBox: "0 0 400 240", preserveAspectRatio: "xMidYMid meet" }), top = Math.max(1e-9, ...c.rows.flatMap(r => r.v)), low = Math.min(0, ...c.rows.flatMap(r => r.v)), n = Math.max(1, ...c.rows.map(r => r.v.length));
    const x = i => 20 + 360 * i / n, y = v => 200 - 175 * (v - low) / (top - low), say = (t, a) => s.append(svg("text", { "font-size": 9, fill: "#555", "text-anchor": "middle", ...a }, t));
    if (c.kind === "pie") {
      const v = c.rows[0].v, all = v.reduce((a, b) => a + b, 0) || 1; let a = -Math.PI / 2;
      v.forEach((q, i) => { const b = a + q / all * Math.PI * 1.99999, p = t => `${200 + 90 * Math.cos(t)} ${110 + 90 * Math.sin(t)}`; s.append(svg("path", { d: `M200 110L${p(a)}A90 90 0 ${b - a > Math.PI ? 1 : 0} 1 ${p(b)}Z`, fill: c.colors[i % 6], stroke: "#fff" })); say(c.names[i] || "", { x: 200 + 112 * Math.cos((a + b) / 2), y: 110 + 108 * Math.sin((a + b) / 2) }); a = b; });
    } else {
      s.append(svg("path", { d: "M20 200H380", stroke: "#aaa" }));
      c.rows.forEach((r, k) => { const b = 360 / n * .7 / c.rows.length;
        if (c.kind === "line") s.append(svg("polyline", { points: r.v.map((v, i) => `${x(i + .5)},${y(v)}`).join(" "), fill: "none", stroke: r.c, "stroke-width": 2.5 }));
        else r.v.forEach((v, i) => s.append(svg("rect", { x: x(i) + 360 / n * .15 + b * k, y: Math.min(y(v), y(0)), width: b * .92, height: Math.abs(y(v) - y(0)), fill: r.c })));
        if (c.rows.length > 1) say(r.name, { x: 400 * (k + .5) / c.rows.length, y: 234, fill: r.c }); });
      c.names.forEach((t, i) => n < 14 && say(t.slice(0, 16), { x: x(i + .5), y: 214 }));
    }
    if (c.title) say(c.title, { x: 200, y: 13, "font-size": 12 });
    return s;
  }
  function slides(d, f) {
    const unit = z => (z / d.w * 100).toFixed(3) + "cqw";
    const fill = (e, x) => { if (x?.c) put(e, { background: x.c }); if (x?.g) put(e, { background: x.g }); if (x?.pic) later(put(e, { "background-size": "100% 100%" }), f, x.pic, src => put(e, x.duo ? { "background-image": `linear-gradient(${x.duo[0]},${x.duo[0]}), url("${src}")`, "background-color": x.duo[1], "background-blend-mode": "lighten, multiply" } : { "background-image": `url("${src}")` })); return e; };
    const lines = ps => ps.map(p => put(el("div", { className: "line" }, p.n && put(el("i", {}, run([p.n, { ...(p.r[0]?.[1] || {}), b: 0, ff: "", ...(p.nc && { c: p.nc }) }], unit)), { "margin-left": unit(p.m?.[1] || -18) }), p.r.map(r => run(r, unit))),
      { "text-align": p.a, "margin-top": p.gap && unit(p.gap), "line-height": ((p.lh || 1) * 1.2).toFixed(2), "padding-left": (p.m?.[0] || p.n) && unit(p.m?.[0] || 18), "text-indent": !p.n && p.m?.[1] && unit(p.m[1]), "min-height": p.e && unit(p.e * 1.2) }));
    const one = s => {
      const e = put(el("div", { className: "shape" }), { left: s.x + "%", top: s.y + "%", width: s.w + "%", height: s.h + "%", rotate: s.rot && s.rot + "deg" }), mirror = s.flip && { scale: s.flip.join(" ") };
      const back = put(el("div", { className: "back" }), { "border-radius": s.round && (s.round === 50 ? "50%" : unit(Math.min(s.w * d.w, s.h * d.h) / 100 * .17)), "clip-path": s.clip && `polygon(${s.clip})`, ...mirror });
      if (s.line) { const v = svg("svg", { width: "100%", height: "100%", overflow: "visible" }); v.append(svg("line", { x1: 0, y1: 0, x2: "100%", y2: "100%", stroke: s.l?.[0] || "#888", "stroke-width": Math.max(1, s.l?.[1] || 1) })); back.append(v); }
      else if (s.path) { const v = svg("svg", { width: "100%", height: "100%", viewBox: `0 0 ${s.path.w} ${s.path.h}`, preserveAspectRatio: "none" }); v.append(svg("path", { d: s.path.d, fill: s.f?.c || (s.f?.g?.match(/#\w+/) || ["none"])[0], stroke: s.l?.[0] || "none", "stroke-width": (s.l?.[1] || 0) / d.w * 100 * s.path.w / Math.max(1, s.w), "vector-effect": "non-scaling-stroke" })); back.append(v); }
      else { fill(back, s.f); if (s.l) put(back, { border: `${unit(s.l[1])} solid ${s.l[0]}` }); }
      if (s.pic) { const [l, t, r, b] = s.crop || [0, 0, 0, 0], kx = 100 / Math.max(1, 100 - l - r), ky = 100 / Math.max(1, 100 - t - b), img = put(el("img", { alt: "" }), { width: kx * 100 + "%", height: ky * 100 + "%", left: -l * kx + "%", top: -t * ky + "%" }); back.append(img); later(img, f, s.pic, src => img.src = src); }
      e.append(back);
      if (s.table) {
        const all = s.cols.reduce((a, b) => a + b, 0), dark = "#ffffff";
        e.append(put(el("table", {}, el("colgroup", {}, s.cols.map(c => put(el("col"), { width: c / all * 100 + "%" }))), s.table.map((r, n) => el("tr", {}, r.map(c => put(el("td", { colSpan: c.span, rowSpan: c.down }, lines(s.styled && !n ? c.p.map(p => ({ ...p, r: p.r.map(([t, l]) => [t, { ...l, c: dark, b: 1 }]) })) : c.p)),
          { padding: `${unit(3.6)} ${unit(7.2)}`, background: c.f || (s.styled && (n ? `color-mix(in srgb, ${s.styled} ${n % 2 ? 22 : 10}%, #fff)` : s.styled)) }))))), { height: "100%" }));
      }
      if (s.chart) e.append(chart(s.chart, d.w));
      if (s.note) put(e, { background: "#f3f4f6", color: "#374151" });
      if (s.p || s.note) e.append(put(el("div", { className: "words" }, s.note && !s.p?.length && s.note, s.p && lines(s.p)), { "justify-content": s.v, padding: (s.pad || [3.6, 7.2, 3.6, 7.2]).map(unit).join(" "), "writing-mode": s.turn && "vertical-rl" }));
      return e;
    };
    return el("div", { className: "deck" }, d.slides.map((s, n) => el("figure", {}, fill(put(el("div", { className: "slide" }, s.bad ? el("p", { textContent: "Этот слайд лучше открыть в программе." }) : s.s.map(one)), { "aspect-ratio": d.w + " / " + d.h }), s.bg), el("figcaption", { textContent: n + 1 }))),
      d.total > d.slides.length && el("p", { className: "soft", textContent: `Показаны первые ${d.slides.length} слайдов из ${d.total}.` }));
  }

  // What `view` returned, drawn. Null for plain text.
  function draw(v, f) {
    if (v.pdf) {
      const box = el("div", { className: "pdf" }, el("p", { className: "soft", textContent: "Загружаю…" }));
      load(f, "").then(([r, data]) => { const src = URL.createObjectURL(new Blob([data], { type: r.type })); links.push(src); if (box.isConnected) box.replaceChildren(el("iframe", { src: src + "#navpanes=0&view=FitH", title: f.path })); }, e => box.replaceChildren(el("p", { className: "soft", textContent: e.message })));
      return box;
    }
    return v.paper ? { word, excel, slides }[v.paper.kind](v.paper, f) : null;
  }
  // The sign of a file: a small page with its type.
  const TYPES = [["W", "docx doc odt rtf docm", "#2b6cd4"], ["X", "xlsx xls ods csv xlsm", "#1c8a4e"], ["P", "pptx ppt odp ppsx", "#d2562b"], ["PDF", "pdf", "#c8242f"], ["IMG", "png jpg jpeg gif webp svg bmp heic", "#8b5cf6"], ["MP4", "mp4 mov avi mkv webm mp3 wav", "#0e8f9e"], ["ZIP", "zip rar 7z", "#8a6d3b"]];
  function sign(path, dir) {
    if (dir) return el("span", { className: "sign dir" }, icon("folder"));
    const ext = (path.match(/[^/]\.(\w{1,4})$/) || [])[1]?.toLowerCase() || "", t = TYPES.find(x => x[1].split(" ").includes(ext));
    const e = el("span", { className: "sign", textContent: t ? t[0] : ext.toUpperCase() || "—" });
    e.style.setProperty("--k", t ? t[2] : "#64748b");
    return e;
  }
  return { draw, sign, free };
})();
