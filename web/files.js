"use strict";
// Files: search in all open folders, look through them, open in a program.
const Files = (() => {
  let root, q, left, right, only = "", folder = null, shown = null, found = null, turn = 0, timer, news = [];
  const name = p => p.slice(p.lastIndexOf("/") + 1), up = p => p.slice(0, p.lastIndexOf("/") + 1), size = n => n < 1024 ? `${n} Б` : n < 1048576 ? `${Math.round(n / 1024)} КБ` : `${(n / 1048576).toLocaleString("ru", { maximumFractionDigits: 1 })} МБ`;
  const when = t => ago(t * 1000);
  const has = p => p.access === "ok" ? count(p.files, "файл", "файла", "файлов") : p.access === "denied" ? "Папка закрыта" : p.repo && S.settings.github ? "Только GitHub" : "Папка не выбрана";
  const marked = parts => parts.map(x => typeof x === "string" ? x : el("mark", { textContent: x[0] }));

  function build() {
    q = el("input", { type: "search", placeholder: "Искать во всех файлах", "aria-label": "Искать в файлах", autocomplete: "off", spellcheck: false });
    const filter = el("div", { className: "row" });
    left = el("div", { className: "scroll" }); right = el("section", { className: "pane view" });
    const list = el("section", { className: "pane list" }, el("div", { className: "search" }, icon("find"), q), filter, left);
    root = el("div", { className: "two files" }, list, right);
    q.oninput = () => { clearTimeout(timer); timer = setTimeout(search, q.value.length < 3 ? 160 : 70); };
    list.onkeydown = e => { // arrows walk through the results, Enter opens
      const all = [...left.querySelectorAll(".file")], at = all.indexOf(document.activeElement), step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (step) { e.preventDefault(); (at + step < 0 ? q : all[Math.min(all.length - 1, at + step)])?.focus(); }
      if (e.key === "Enter" && e.target === q) { clearTimeout(timer); search().then(() => left.querySelector(".file")?.click()); }
      if (e.key === "Escape" && q.value) { q.value = ""; search(); q.focus(); }
    };
    root.filter = filter;
  }
  function chips() {
    const b = el("button", { type: "button", className: "choose", "aria-haspopup": "menu", onclick: () => menu(b, [{ title: "Все проекты", icon: "files", on: !only, run: () => set("") }, ...S.projects.map(p => ({ title: p.name, note: has(p), star: p.id, on: only === p.id, run: () => set(p.id) }))]) },
      only && star(only), el("span", { textContent: only ? nameOf(only) : "Все проекты" }), icon("down"));
    const set = id => { only = id; folder = id ? { id, path: "" } : null; chips(); search(); };
    root.filter.replaceChildren(b);
  }

  const row = (f, extra) => { const b = el("button", { type: "button", className: "file", title: f.path, onclick: () => f.dir ? into(f.id, f.path && f.path + "/") : open(f.id, f.path, f.hits?.[0]?.line) }, Paper.sign(f.path, f.dir), el("span", { className: "grow" }, el("b", { textContent: f.path ? name(f.path) : nameOf(f.id) }), extra)); b.key = f.id + f.path; return b; };
  // Where a found thing is: the project with its color, and the folder.
  const place = f => el("small", { className: "place" }, star(f.id), [nameOf(f.id), up(f.path).slice(0, -1), f.dir && f.files && count(f.files, "файл", "файла", "файлов")].filter(Boolean).join(", "));
  function current() { for (const b of left.querySelectorAll(".file")) b.key === (shown && shown.id + shown.path) ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current"); }

  async function search() {
    const text = q.value.trim(), my = ++turn;
    if (!text) { found = null; return browse(); }
    let r;
    try { r = await api("search", { task: text, id: only || undefined, typing: true }); } catch (e) { return toast(e.message, false); }
    if (my !== turn) return; // a newer request is on its way
    found = { files: r.parts.flatMap(p => p.files), gist: r.parts.flatMap(p => p.gist).slice(0, 4) };
    left.replaceChildren(...r.parts.flatMap(p => [r.parts.length > 1 && el("h3", { className: "part-name", textContent: p.ask }), ...p.files.map(f => row(f, [place(f), f.hits[0] && el("small", { className: "hit" }, marked(f.hits[0].text))]))].filter(Boolean)));
    if (!found.files.length) left.replaceChildren(el("p", { className: "soft", textContent: closedNote() || "Ничего не нашлось. Попробуйте другое слово." }));
    left.scrollTop = 0; current();
    if (!shown) summary();
  }
  const closedNote = () => { const n = S.projects.filter(p => p.access === "denied").length; return n === S.projects.length && n ? "Все папки закрыты. Откройте доступ в «Настройках»." : ""; };
  // A short answer made of the best lines, each with its source.
  function gist(r, opener) {
    return r.gist.map(g => { const b = el("button", { type: "button", className: "found", title: "Открыть это место", onclick: () => opener(g.id, g.path, g.line) }, el("span", {}, marked(g.text)), el("small", { textContent: `${nameOf(g.id)}, ${g.path}` })); b.style.setProperty("--c", color(g.id)); return b; });
  }
  function summary() {
    shown = null;
    if (found?.gist.length) return right.replaceChildren(el("h1", { textContent: "Коротко по запросу" }), el("div", { className: "scroll" }, gist(found, open)));
    feed();
  }
  async function feed() { // what changed lately
    const my = turn;
    const r = await api("recent", { id: only || undefined }).catch(() => []);
    if (my !== turn || shown) return;
    right.replaceChildren(el("h1", { textContent: "Недавно изменённые" }), el("p", { className: "soft", textContent: r.length ? "Список обновляется сам, пока приложение открыто." : closedNote() || "Добавьте папку, и её файлы появятся здесь." }), !S.projects.length && el("div", { className: "row" }, btn("Добавить папку", addProject, "main")),
      el("div", { className: "scroll" }, r.map(f => row(f, el("small", { textContent: `${nameOf(f.id)}, ${when(f.mtime)}` })))));
  }

  async function browse() {
    const my = ++turn, at = folder;
    if (!shown) feed();
    if (!at) return left.replaceChildren(...S.projects.map(p => el("button", { type: "button", className: "file", onclick: () => p.access === "ok" ? into(p.id, "") : toast(p.access === "denied" ? "Папка закрыта. Откройте доступ в «Настройках»." : "Папка не выбрана. Выберите её в «Настройках».", false) }, star(p.id),
      el("span", { className: "grow" }, el("b", { textContent: p.name }), el("small", { textContent: has(p) })))));
    const r = await api("list", { id: at.id, folder: at.path }).catch(e => (toast(e.message, false), null));
    if (my !== turn || !r) return;
    const parts = at.path.split("/").filter(Boolean), crumb = (t, path) => el("button", { type: "button", textContent: t, onclick: () => path == null ? (folder = null, only = "", chips(), browse()) : into(at.id, path) });
    left.replaceChildren(el("div", { className: "crumbs" }, crumb("Проекты"), "/", crumb(nameOf(at.id), ""), parts.flatMap((p, i) => ["/", crumb(p, parts.slice(0, i + 1).join("/") + "/")])),
      ...r.dirs.map(([d, n]) => el("button", { type: "button", className: "file", onclick: () => into(at.id, at.path + d + "/") }, icon("folder"), el("span", { className: "grow" }, el("b", { textContent: d }), el("small", { textContent: count(n, "файл", "файла", "файлов") })))),
      ...r.files.map(f => { const b = row({ ...f, id: at.id }, el("small", { textContent: `${size(f.size)}, ${when(f.mtime)}` })); return b; }));
    left.scrollTop = 0; current();
  }
  function into(id, path) { only = id; folder = { id, path }; if (q.value) { q.value = ""; found = null; } chips(); browse(); }

  async function open(id, path, line) {
    if (view !== "files") go("files");
    shown = { id, path }; current();
    const my = shown;
    await sheet(right, { id, path, line, hits: (found?.files || []).flatMap(f => f.hits) }, () => my === shown, found && btn("К выжимке", () => { shown = null; current(); summary(); }));
  }
  // Fills a box with one file: its name, what can be done with it, and the file as it looks. The chat uses it too.
  async function sheet(box, { id, path, line, hits = [] }, still, extra) {
    const f = await api("view", { id, path }).catch(e => (toast(e.message, false), null));
    if (!f || !still()) return;
    const prose = /\.(md|txt|docx|pdf|odt|pptx|rtf|rst|srt)$/i.test(path), lines = f.text.split("\n"), parts = [];
    Paper.free();
    const paper = Paper.draw(f, { id, path });
    if (!paper) for (let i = 0; i < lines.length; i += 200) { const t = lines.slice(i, i + 200); parts.push(el("div", { className: "part" }, el("pre", { className: "nums", textContent: t.map((_, n) => i + n + 1).join("\n") }), el("pre", { className: "code", textContent: t.join("\n") }))); }
    const page = el("div", { className: "page" + (paper ? " paper" : prose ? " prose" : ""), tabIndex: 0 }, paper || (f.image ? el("img", { src: f.image, alt: name(path) }) : f.note ? el("p", { className: "soft", textContent: f.note }) : parts), f.cut && el("p", { className: "soft", textContent: "Показано начало файла. Целиком он откроется в программе." }));
    const run = extra => () => api("show", { id, path, line: Math.max(1, line || 1), ...extra }).catch(e => toast(e.message, false));
    const more = f.symbols.length > 1 && btn(`Содержание (${f.symbols.length})`, e => menu(e.currentTarget, f.symbols.map(s => ({ title: s.name, note: `строка ${s.line}`, run: () => jump(page, s.line) }))));
    box.replaceChildren(el("h1", { className: "wrap", textContent: name(path) }), el("p", { className: "soft wrap", textContent: `${nameOf(id)}, ${up(path).slice(0, -1) || "в корне папки"}, ${size(f.size)}, изменён ${when(f.mtime)}` }),
      el("div", { className: "row" }, btn("Открыть", run(), "main"), btn("Показать в папке", run({ folder: true })), btn("Спросить ИИ", () => { choose(id); asking.about(path); }), more, extra), page);
    const first = light(page, hits);
    if (paper) first && page.scrollTo(0, first.getBoundingClientRect().top - page.getBoundingClientRect().top - page.clientHeight * .3); else if (line) jump(page, line);
  }
  // A found folder: what is inside.
  async function shelf(box, f, still, pick) {
    const r = await api("list", { id: f.id, folder: f.path && f.path + "/" }).catch(e => (toast(e.message, false), null));
    if (!r || !still()) return;
    const item = (path, dir, note) => el("button", { type: "button", className: "file", onclick: () => pick({ id: f.id, path, dir, hits: [], from: f }) }, Paper.sign(path, dir), el("span", { className: "grow" }, el("b", { textContent: name(path) }), el("small", { textContent: note })));
    box.replaceChildren(el("h1", { className: "wrap", textContent: f.path ? name(f.path) : nameOf(f.id) }), el("p", { className: "soft wrap", textContent: [nameOf(f.id), up(f.path).slice(0, -1)].filter(Boolean).join(", ") }),
      el("div", { className: "row" }, btn("Открыть папку", () => api("show", { id: f.id, path: f.path }).catch(e => toast(e.message, false)), "main"), btn("В разделе «Файлы»", () => into_(f.id, f.path && f.path + "/"))),
      el("div", { className: "page list-page", tabIndex: 0 }, r.dirs.map(([d, n]) => item((f.path && f.path + "/") + d, true, count(n, "файл", "файла", "файлов"))), r.files.map(x => item(x.path, false, `${size(x.size)}, ${when(x.mtime)}`))));
  }
  function jump(page, line) {
    const part = page.querySelectorAll(".code")[Math.floor((line - 1) / 200)], node = part?.firstChild;
    if (!node) return;
    part.parentNode.style.contentVisibility = "visible";
    let at = 0; for (let i = (line - 1) % 200; i > 0; i--) at = node.data.indexOf("\n", at) + 1;
    const r = document.createRange(); r.setStart(node, at); r.setEnd(node, Math.min(node.length, at + 1));
    page.scrollTop += r.getBoundingClientRect().top - page.getBoundingClientRect().top - page.clientHeight * .3;
  }
  function light(page, hits) { // highlight the found words without touching the text. Returns the first place.
    if (!window.Highlight) return;
    const words = new Set(hits.flatMap(h => h.text.filter(x => typeof x !== "string").map(x => x[0].toLowerCase()))), ranges = [];
    if (words.size) {
      const re = new RegExp([...words].map(w => w.replace(/[^\wа-яё]/gi, "\\$&")).join("|"), "gi"), walk = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
      for (let node; ranges.length < 2000 && (node = walk.nextNode());) if (!node.parentNode.closest(".nums")) for (let m; (m = re.exec(node.data));) { const r = new Range(); r.setStart(node, m.index); r.setEnd(node, m.index + m[0].length); ranges.push(r); }
    }
    CSS.highlights.set("found", new Highlight(...ranges));
    return ranges[0];
  }
  const into_ = (id, path) => { if (!root) build(); go("files"); shown = null; into(id, path); };

  return {
    open, gist, sheet, shelf, place, marked, name, into: into_,
    page() { if (!root) build(); return root; },
    sync() { chips(); if (!q.value) browse(); q.focus(); },
    focus() { q.focus(); q.select(); },
    changed() { if (view === "files" && !shown && !found) feed(); }, // files on disk changed
  };
})();
