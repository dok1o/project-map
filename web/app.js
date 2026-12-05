"use strict";
// Text from files and GitHub is only ever added as text, never as HTML.
const KEY = new URLSearchParams(location.search).get("k");
// One set of project colours per look, so they stay clear on its background.
const COLORS = {
  space: ["#5fd6c8", "#ff8dbb", "#f5c451", "#86a9ff", "#b6d84e", "#c59cff", "#ff9b66", "#7fcbe6"],
  lines: ["#e4002b", "#0057b8", "#00843d", "#f08a00", "#8031a7", "#009ca6", "#d6006d", "#7a5c3e"],
  garden: ["#e2557f", "#ee8434", "#7866d4", "#d9a514", "#3b8fce", "#c8449a", "#cf4b43", "#5f9a3c"],
};
const ICONS = {
  ask: "M12 5v14M5 12h14", map: "M12 12m-2 0a2 2 0 104 0a2 2 0 10-4 0M3 14c-2-4 5-9 11-9s9 4 7 6c-3 5-15 8-18 3", agents: "M3 13l3-8h12l3 8v6H3zM3 13h5l1.5 3h5L16 13h5",
  settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4", lock: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 017 0v3", send: "M12 19V5M6 11l6-6 6 6", down: "M6 9l6 6 6-6", check: "M5 12l5 5 9-10", plus: "M12 5v14M5 12h14", alert: "M12 5v9M12 18.5v.5", find: "M11 4a7 7 0 100 14 7 7 0 000-14zM16 16l5 5", files: "M4 6h6l2 2h8v11H4z", folder: "M4 6h6l2 2h8v11H4z", file: "M6 3h8l4 4v14H6zM14 3v4h4", image: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15 9h.1", spark: "M12 4v16M4 12h16M7 7l10 10M17 7L7 17", talks: "M4 5h16v11H10l-4 4v-4H4z", close: "M6 6l12 12M18 6L6 18", wide: "M9 5H4v5M15 19h5v-5M4 5l6 6M20 19l-6-6",
};
const TARGETS = {
  find: ["Быстрый поиск", "Ответ сразу, без ИИ. Сначала в этом проекте"],
  claude: ["Claude Code", "Список нужных файлов, коротко"], gpt: ["GPT", "Вместе с нужным кодом"], local: ["Локальный ИИ", "Ответит прямо здесь, без интернета"],
};
const CHECKS = { SUCCESS: ["ok", "Проверки пройдены"], FAILURE: ["warn", "Проверки не прошли"], ERROR: ["warn", "Проверки не прошли"], PENDING: ["wait", "Проверки ещё идут"], EXPECTED: ["wait", "Проверки ещё идут"] };
const STATUS = { added: "новый", removed: "удалён", renamed: "переименован" };
const LOOK = () => document.documentElement.dataset.look;
let Scene, S, inbox = null, view = "ask", cur = localStorage.project, target = localStorage.target || "claude", smart = false, sel = null, checkedAt = 0;

const $ = s => document.querySelector(s);
function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k.includes("-") ? e.setAttribute(k, v) : e[k] = v;
  e.append(...kids.flat().filter(x => x != null && x !== false));
  return e;
}
function svg(tag, attrs, text) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text) e.textContent = text;
  return e;
}
function icon(name) { const s = svg("svg", { class: "icon", viewBox: "0 0 24 24", "aria-hidden": "true" }); s.append(svg("path", { d: ICONS[name] })); return s; }
async function api(name, body = {}) {
  let r;
  try { r = await fetch("/api/" + name, { method: "POST", headers: { "X-Token": KEY }, body: JSON.stringify(body) }); }
  catch { throw Error("Приложение закрыто. Откройте его ярлыком на рабочем столе."); }
  if (r.status === 403) throw Error("Приложение перезапущено. Закройте это окно и откройте его ярлыком.");
  const j = await r.json();
  if (!r.ok) throw Error(j.error || "Не получилось");
  return j;
}
const btn = (text, onclick, cls = "") => el("button", { type: "button", className: "btn " + cls, textContent: text, onclick });
const color = id => COLORS[LOOK()][Math.max(0, (S.projects.length ? S.projects : SAMPLE).findIndex(p => p.id === id)) % 8];
const project = id => S.projects.find(p => p.id === id);
const nameOf = id => project(id)?.name || id;
function star(id) { const e = el("span", { className: "star" }); e.style.setProperty("--c", color(id)); return e; }
const count = (n, one, few, many) => `${n.toLocaleString("ru")} ${{ one, few }[new Intl.PluralRules("ru").select(n)] || many}`;
const thousands = n => n < 950 ? String(Math.round(n / 100) * 100) : `${(n / 1000).toLocaleString("ru", { maximumFractionDigits: n < 10000 ? 1 : 0 })} тыс.`;
const answerSize = a => a ? `Ответ ИИ: обычно около ${thousands(a[0])} токенов, иногда больше ${thousands(a[1])}` : "";
const checks = s => CHECKS[s] || ["soft", "Проверок нет"];
function ago(date) {
  const h = (Date.now() - new Date(date)) / 36e5, f = new Intl.RelativeTimeFormat("ru", { numeric: "auto" });
  return h < 1 ? "только что" : h < 24 ? f.format(-Math.floor(h), "hour") : f.format(-Math.floor(h / 24), "day");
}
let toastTimer;
const pause = ms => new Promise(r => setTimeout(r, CALM() ? 0 : ms));
// A flag at the top of the window. good: true for success, false for a problem.
function toast(text, good) {
  const t = $("#toast"), ms = 2600 + text.length * 45;
  t.replaceChildren(good === undefined ? "" : icon(good ? "check" : "alert"), el("span", { textContent: text }), el("i"));
  t.className = good === undefined ? "" : good ? "good" : "bad";
  t.style.setProperty("--ms", ms + "ms");
  t.hidePopover(); t.showPopover();
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.hidePopover(), ms);
}
async function busy(b, label, fn) {
  const old = b.textContent;
  b.disabled = true; b.textContent = label;
  try { return await fn(); } catch (e) { toast(e.message, false); } finally { b.disabled = false; b.textContent = old; }
}
async function copy(text) { try { await navigator.clipboard.writeText(text); return true; } catch { return false; } }
function ask(title, body, yes, fn) {
  const go = btn(yes, () => busy(go, "Выполняю…", async () => { await fn(); d.close(); }), "main");
  const d = el("dialog", { onclose: () => d.remove() }, el("h2", { textContent: title }), body, el("div", { className: "row" }, btn("Отмена", () => d.close()), go));
  d.onkeydown = e => { if (e.key === "Enter" && e.target.matches("input") && !e.isComposing) { e.preventDefault(); go.click(); } };
  document.body.append(d); d.showModal();
  return d;
}
const field = (value, label, placeholder = "", max = 80) => el("input", { type: "text", value, placeholder, maxLength: max, autocomplete: "off", writingSuggestions: "false", "aria-label": label });

// A menu like the model picker in a chat. items: {title, note, star, on, run}, or null for a divider
function menu(anchor, items) {
  if (Date.now() - (anchor.closedAt || 0) < 250) return; // the click that closed it
  const m = el("div", { className: "menu", popover: "auto", role: "menu" }, items.map(i => !i ? el("hr") : typeof i === "string" ? el("p", { className: "soft", textContent: i }) : el("button", {
    type: "button", role: "menuitemradio", "aria-checked": String(!!i.on), onclick: () => { m.hidePopover(); i.run(); },
  }, i.star && star(i.star), i.icon && icon(i.icon), el("span", { className: "grow" }, el("b", { textContent: i.title }), i.note && el("small", { textContent: i.note })), i.on && icon("check"))));
  m.addEventListener("toggle", e => { if (e.newState === "closed") { anchor.closedAt = Date.now(); m.remove(); } });
  m.onkeydown = e => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key], all = [...m.querySelectorAll("button")];
    if (step) { e.preventDefault(); all[(all.indexOf(document.activeElement) + step + all.length) % all.length].focus(); }
  };
  document.body.append(m); m.showPopover();
  const r = anchor.getBoundingClientRect(), w = m.offsetWidth, h = m.offsetHeight;
  const beside = r.right < 120; // opened from the side bar
  m.style.left = (beside ? r.right + 8 : Math.max(8, Math.min(r.right - w, innerWidth - w - 8))) + "px";
  m.style.top = (beside ? Math.min(r.top, innerHeight - h - 8) : r.bottom + 8 + h < innerHeight ? r.bottom + 8 : Math.max(8, r.top - 8 - h)) + "px";
  (m.querySelector("[aria-checked=true]") || m.querySelector("button"))?.focus();
}
const about = p => (p.card.match(/^## Суть\n+(.+)/m) || [])[1] || p.repo || "";
const projectMenu = anchor => menu(anchor, [...S.projects.map(p => ({ title: p.name, note: about(p), star: p.id, on: p.id === cur, run: () => choose(p.id) })), null, { title: "Добавить проект", icon: "plus", run: addProject }]);
function projectBtn() { const p = project(cur), b = el("button", { type: "button", className: "choose", "aria-haspopup": "menu", title: "Выбрать проект", onclick: () => projectMenu(b) }, p && star(p.id), el("span", { textContent: p ? p.name : "Выбрать проект" }), icon("down")); return b; }
function choose(id) { cur = localStorage.project = id; Scene.select(id); view === "map" ? draw() : asking.sync(); }

// Loading
async function load() {
  S = await api("state");
  if (!project(cur)) cur = S.projects[0]?.id;
  reading.hidden = S.projects.every(p => p.ready >= 1); // "watch" reads the rest and loads again
  sky(); draw();
}
function sky() {
  const list = S.projects.length ? S.projects : SAMPLE; // an example until there is a first project
  Scene.set(list.map(p => ({ ...p, color: color(p.id), name: p.name.replace(/ \(.*/, "") })), pending(), S.links);
  Scene.select(cur);
}
async function refresh() {
  checkedAt = Date.now();
  const before = JSON.stringify(inbox), known = inbox && new Set(pending().map(b => b.id + b.sha));
  try { inbox = await api("inbox"); } catch (e) { inbox ??= []; toast(e.message, false); }
  if (JSON.stringify(inbox) === before) return; // keep the reader's place when nothing changed
  const fresh = known && pending().find(b => !known.has(b.id + b.sha));
  if (fresh) toast(`Новые изменения, ${fresh.agent}: ${fresh.title}`, true);
  sky();
  view === "agents" ? draw() : side();
}
// Looks at the folders while the window is in front, so new and changed files show up by themselves.
async function watch() {
  let wait = 5000;
  if (document.hasFocus() && !document.hidden) try {
    const t = performance.now(), r = await api("watch");
    wait = Math.max(r.ready < 1 ? 300 : 5000, (performance.now() - t) * 15);
    if (r.ready >= 1 && !reading.hidden) await load();
    reading.hidden = r.ready >= 1; reading.style.setProperty("--p", r.ready * 100 + "%");
    if (r.changed.length) { Files.changed(); const id = r.changed[0].id; Scene.mark(id, r.changed.filter(c => c.id === id).map(c => c.path)); }
  } catch { wait = 20000; }
  setTimeout(watch, wait);
}
const pending = () => (inbox || []).flatMap(r => r.pending.map(b => ({ ...b, id: r.id, repo: r.repo, base: r.base, branches: r.branches }))).sort((a, b) => b.date.localeCompare(a.date));
function go(v) { view = v; draw(); }

function side() {
  const n = pending().length;
  const item = (v, text, run, extra) => { const b = el("button", { type: "button", onclick: run || (() => go(v)) }, icon(v), text, extra); if (view === v) b.setAttribute("aria-current", "page"); return b; };
  $("#side").replaceChildren(el("img", { src: "/galaxy.png", alt: "Карта проектов" }), item("ask", "Новый запрос", () => { if (view === "ask") asking.reset(); go("ask"); }), item("talks", "Диалоги", e => asking.list(e.currentTarget)), item("files", "Файлы"), item("map", { space: "Галактика", lines: "Схема", garden: "Сад" }[LOOK()]),
    item("agents", "От агентов", null, n > 0 && el("span", { className: "count", textContent: n, title: "Ждут вашего решения" })), item("settings", "Настройки"), reading);
}
const reading = el("div", { className: "load", hidden: true }, el("i"), "Читаю файлы");
let shown = "";
function draw() {
  side();
  Scene.view(view === "ask" ? (asking.busy() ? "read" : "ask") : view === "map" ? "map" : "read");
  $("#main").className = view === "map" ? "through" : "";
  const old = $("#main").firstElementChild, at = shown === view ? old.scrollTop : 0, page = { ask: () => asking.root, agents, map, files: Files.page, settings }[view]();
  if (page !== old) { $("#main").replaceChildren(page); page.scrollTop = at; }
  if (view === "ask") asking.sync();
  if (view === "files") Files.sync();
  if (shown !== view) $("#main").firstElementChild.classList.add("enter"); // only when the section changes
  shown = view;
}

// New request. Dialogs stay in the app's memory until it closes and are never written to disk.
const asking = (() => {
  const text = el("textarea", { rows: 1, writingSuggestions: "false", placeholder: "Опишите задачу", "aria-label": "Задача", autocomplete: "off" }), thread = el("div", { className: "thread" }), tools = el("div", { className: "row" }), hint = el("div", { className: "hint" });
  const fire = el("button", { type: "button", className: "send", "aria-label": "Собрать контекст", title: "Собрать контекст (Enter)", onclick: send }, icon("send"));
  const peek = el("section", { className: "pane view peek", hidden: true, "aria-label": "Просмотр" });
  const hello = el("h1"), root = el("section", { className: "ask empty" }, thread, hello, el("div", { className: "dock" }, el("div", { className: "composer" }, text, tools), hint), peek);
  const cardOnly = new Set(); // projects where the person chose to go on without a folder
  let talk = null, talks = [], told = false, seen = null, turn = 0;
  // "open" when the app opens, "met" right after the name is given, otherwise a new dialog
  function greet(when) {
    const n = S.settings.user, h = new Date().getHours(), name = n ? ", " + n : "";
    const line = when === "met" && n ? `Приятно познакомиться${name}!` : when ? h < 5 ? `Не спится${name}?` : `${h < 12 ? "Доброе утро" : h < 18 ? "Добрый день" : "Добрый вечер"}${name}!` : n ? ["С чего начнём", "Что делаем", "Чем займёмся", "Что на этот раз"][turn++ % 4] + name + "?" : "Что делаем?";
    hello.replaceChildren(...line.split(" ").flatMap((w, i) => { const s = el("span", { textContent: w }); s.style.setProperty("--i", i); return [s, " "]; }),
      n ? when ? el("small", { textContent: "Что делаем?" }) : "" : el("small", {}, el("button", { type: "button", className: "link", textContent: "Как вас зовут?", onclick: () => {
        const i = field("", "Имя", "Имя", 40);
        ask("Как к вам обращаться?", el("div", {}, i, el("p", { className: "soft", textContent: "Имя хранится только на этом ПК. Поменять его можно в «Настройках»." })), "Сохранить", async () => { await keep({ user: i.value.trim() }); greet("met"); });
      } })));
    if (when) Scene.pulse();
  }
  root.addEventListener("keydown", e => { if (e.key === "Escape" && !e.defaultPrevented && !peek.hidden) hide(); });
  text.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!fire.disabled) send(); } };
  const down = () => thread.scrollTo({ top: thread.scrollHeight, behavior: CALM() ? "auto" : "smooth" });

  function sync() {
    const p = project(cur);
    if (!S.ai && target === "local") target = "claude";
    const set = t => () => { target = localStorage.target = t; sync(); };
    const what = el("button", { type: "button", className: "choose", "aria-haspopup": "menu", title: "Для кого контекст", onclick: () => menu(what, [
      ...Object.entries(TARGETS).filter(([t]) => t !== "local" || S.ai).map(([t, [title, note]]) => ({ title, note, on: t === target, run: set(t) })),
      ...(S.ai ? [null, { title: "Искать точнее", note: "Медленнее, помогает локальный ИИ", on: smart, run: () => { smart = !smart; sync(); } }] : [])]) },
      el("span", { className: "soft", textContent: TARGETS[target][0] }), icon("down"));
    tools.replaceChildren(what, el("span", { className: "grow" }), projectBtn(), fire);
    hint.replaceChildren(...(p?.access === "denied" ? [el("span", { textContent: "Папка проекта закрыта, в контекст попадёт только карточка." }), allowBtn(p)] : p?.access === "missing" ? [el("span", { className: "warn", textContent: "Папка проекта не найдена" }), folderBtn(p, "main")] : p?.access === "none" ? [el("span", { textContent: "У проекта нет папки на этом ПК." }), folderBtn(p, "main")] : []));
    text.focus();
  }

  // The document on the right. `set` holds one document for each request of a line, so several open as tabs.
  function look(set, n) {
    const f = set.docs[n], box = el("div", { className: "body" }), my = seen = { set, n, f };
    const tool = (name, title, run) => el("button", { type: "button", className: "choose", title, "aria-label": title, onclick: run }, icon(name));
    const tabs = set.docs.map((d, i) => d && el("button", { type: "button", role: "tab", "aria-selected": String(i === n), onclick: () => look(set, i) }, Paper.sign(d.path, d.dir), el("span", { textContent: d.path ? Files.name(d.path) : nameOf(d.id) })));
    const back = f.from && btn("Назад", () => look(Object.assign(set, { docs: set.docs.with(n, f.from) }), n));
    peek.replaceChildren(el("div", { className: "bar" }, back, el("div", { className: "tabs grow", role: "tablist" }, tabs.filter(Boolean).length > 1 && tabs), tool("wide", "На всю ширину", () => root.classList.toggle("wide")), tool("close", "Закрыть просмотр", hide)), box);
    peek.hidden = false; root.classList.add("with");
    for (const b of thread.querySelectorAll(".file, .found")) b.doc === f ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current");
    const still = () => my === seen, pick = d => look(Object.assign(set, { docs: set.docs.with(n, d) }), n);
    f.dir ? Files.shelf(box, f, still, pick) : Files.sheet(box, { ...f, line: f.line || f.hits?.[0]?.line }, still);
  }
  function hide() { seen = null; peek.hidden = true; peek.replaceChildren(); root.classList.remove("with", "wide"); Paper.free(); for (const b of thread.querySelectorAll("[aria-current]")) b.removeAttribute("aria-current"); }

  const AMONG = { Word: "документов Word", Excel: "таблиц Excel", PDF: "файлов PDF", презентация: "презентаций", таблица: "таблиц", картинка: "картинок", скан: "сканов", видео: "видео", аудио: "аудио", архив: "архивов", документ: "документов", папка: "папок" };
  // The answer of the quick search: a list for each request.
  function results(parts, cls, fresh) {
    const good = p => p.files.length > 0 && p.sure && !p.missing, set = { docs: parts.map(p => good(p) ? p.files[0] : null) }, many = parts.length > 1, first = set.docs.findIndex(Boolean);
    const where = p => project(p.here)?.access === "ok" ? `В проекте «${nameOf(p.here)}»` : "";
    const say = p => p.more?.length && !p.files.length ? where(p) ? `${where(p)} этого нет.` : `Папка проекта «${nameOf(p.here)}» не подключена.` : p.more?.length && !(p.sure && !p.missing) ? `${where(p)} точного совпадения нет. Вот самое похожее.` : p.none && !p.files.length ? `В добавленных папках нет ${AMONG[p.missing] || "таких файлов"}.` : !p.files.length ? p.missing ? `Среди ${AMONG[p.missing] || "файлов такого типа"} этого нет.` : "Ничего не нашлось. Попробуйте другие слова." : p.missing ? `Среди ${AMONG[p.missing] || "файлов такого типа"} этого нет. Вот самое похожее.` : p.sure ? "" : "Точного совпадения нет. Вот самое похожее.";
    const box = el("div", { className: cls }, el("h2", { textContent: many && !parts.some(p => p.files.length || p.more?.length) ? "Ничего не нашлось" : many ? `Нашлось: ${parts.filter(good).length} из ${parts.length}` : say(parts[0]) || "Вот что нашлось" }), parts.map((p, n) => {
      const row = f => { const b = el("button", { type: "button", className: "file", title: f.path, onclick: () => { set.docs[n] = f; look(set, n); } }, Paper.sign(f.path, f.dir), el("span", { className: "grow" }, el("b", { textContent: f.path ? Files.name(f.path) : nameOf(f.id) }), Files.place(f), f.hits[0] && el("small", { className: "hit" }, Files.marked(f.hits[0].text)))); b.doc = f; return b; };
      const list = (files, n) => { const rest = files.slice(n), more = rest.length > 0 && btn(`Ещё ${rest.length}`, () => more.replaceWith(...rest.map(row))); return [files.slice(0, n).map(row), more].flat(); };
      const lines = p.text && Files.gist(p, (id, path, line) => { const f = p.files.find(x => x.id === id && x.path === path); set.docs[n] = { ...f, line }; look(set, n); });
      return el("section", { className: "answer" }, many && el("h3", { textContent: p.ask }), many && say(p) && el("p", { className: "soft", textContent: say(p) }), lines, list(p.files, p.more?.length ? 3 : 5),
        p.more?.length > 0 && el("div", { className: "else" }, el("h3", { textContent: "Возможно, вы искали это" }), el("p", { className: "soft", textContent: "Нашлось в других проектах" }), list(p.more, 3)));
    }), parts.some(p => !p.more?.length && (p.missing || !p.files.length)) && el("div", { className: "row" }, el("span", { className: "soft grow", textContent: "Поиск видит только добавленные папки." }), btn("Добавить папку", () => addProject())));
    if (fresh && first >= 0 && innerWidth > 1000) box.begin = () => look(set, first);
    return box;
  }

  const mine = i => el("div", { className: "mine", textContent: i.task || `Общий контекст: ${nameOf(i.project)}` });
  async function send() {
    const p = project(cur), item = { project: cur, task: text.value.trim(), kind: target, smart }, slot = el("div");
    if (!p) return addProject();
    if ((item.kind === "local" || item.kind === "find") && !item.task) return toast("Напишите, что найти", false);
    const here = talk ??= { id: crypto.randomUUID(), title: item.task || `Общий контекст: ${p.name}`, project: p.id, items: [] };
    const open = () => { if (talk !== here) return; root.classList.remove("empty"); thread.append(mine(item), slot); text.value = ""; Scene.view("read"); down(); };
    Scene.pulse(); fire.disabled = true;
    // The transition runs `open` a moment later, so wait for it before replacing anything.
    if (root.classList.contains("empty") && document.startViewTransition && !document.hidden) await document.startViewTransition(open).updateCallbackDone; else open();
    try { await run(here, slot, item); } finally { fire.disabled = false; text.focus(); }
  }

  // The folder is closed, lost or was never chosen: ask for it right here, then go on with the same task.
  function closed(here, item, p) {
    const [title, text, label] = { denied: ["Папка проекта закрыта", `Чтобы найти нужные файлы, приложению надо читать ${p.path}. Изменять файлы оно не сможет.`, "Разрешить и продолжить"],
      missing: ["Папка проекта не найдена", `Раньше она была здесь: ${p.path}. Покажите, где она теперь.`, "Выбрать папку и продолжить"],
      none: ["У проекта нет папки на этом ПК", "Выберите папку, и приложение найдёт в ней нужные файлы. Изменять их оно не сможет.", "Выбрать папку и продолжить"] }[p.access];
    const yes = btn(label, () => busy(yes, "Открываю папку…", async () => { if (await (p.access === "denied" ? allow(p) : moveTo(p))) await run(here, box, item); }), "main");
    const no = btn("Только карточка", () => busy(no, "Собираю…", () => { cardOnly.add(p.id); return run(here, box, item); }));
    const box = el("div", { className: "reply fresh" }, el("h2", { textContent: title }), el("p", { className: "wrap", textContent: text }), el("div", { className: "row" }, yes, no));
    return box;
  }
  async function run(here, slot, item) {
    const p = project(item.project), local = item.kind === "local", find = item.kind === "find";
    if (find ? S.projects.every(x => x.access === "denied") : p.access !== "ok" && !cardOnly.has(p.id)) { slot.replaceWith(closed(here, item, p)); return down(); }
    const rows = (find ? [`Ищу в проекте ${p.name}`, "Выбираю главное"] : ["Читаю проект", local ? "Спрашиваю локальный ИИ" : "Выбираю нужные файлы", local ? "Ответ готов" : "Контекст готов"]).map((n, i) => el("li", { className: i ? "" : "on" }, icon("check"), n));
    const box = el("div", { className: "reply fresh" }, el("ol", { className: "steps" }, rows));
    slot.replaceWith(box); down();
    let copied = false;
    try {
      item.result = find ? { find: await api("search", { task: item.task, here: p.id }) } : local ? { say: (await api("ask", { id: p.id, task: item.task })).answer } : await api("pack", { id: p.id, task: item.task, target: item.kind, smart: item.smart });
      copied = !local && !find && await copy(item.result.text);
    } catch (e) { box.className = "reply warn"; box.textContent = e.message; text.value ||= item.task; return; }
    here.items.push(item);
    api("dialogs", { save: here }).then(list => talks = list, () => {});
    // The work is done and copied by now. The steps are only ticked off slowly enough to be noticed.
    for (const r of rows) { r.className = "on"; await pause(260); r.className = "done"; await pause(170); }
    if (copied) toast(`Скопировано. Вставьте в ${TARGETS[item.kind][0]}.`, true);
    if (!thread.contains(box)) { if (talk === here) show(here); return; }
    const done = reply(item, true, copied); box.replaceWith(done); done.begin?.(); down();
    if (done.offsetHeight > thread.clientHeight - 90) done.previousElementSibling.scrollIntoView({ behavior: CALM() ? "auto" : "smooth" }); // a long answer is read from its start
  }
  function reply(item, fresh, copied) {
    const r = item.result, p = nameOf(item.project), name = TARGETS[item.kind][0], cls = fresh ? "reply fresh lit" : "reply";
    if (r.find) return results(r.find.parts, cls, fresh);
    if (r.say != null) return el("div", { className: cls }, el("div", { className: "say wrap", textContent: r.say }), el("p", { className: "soft", textContent: "Ответ локального ИИ. Может ошибаться." }));
    const again = btn(copied ? "Скопировать ещё раз" : "Скопировать", async () => { const ok = await copy(r.text); toast(ok ? `Скопировано. Вставьте в ${name}.` : "Не удалось скопировать. Выделите текст и нажмите Ctrl+C.", ok); }, copied ? "" : "main");
    return el("div", { className: cls }, el("h2", {}, copied && icon("check"), copied ? `Скопировано. Вставьте в ${name}.` : `Контекст для ${name} готов`),
      el("p", { className: "soft" }, `${p}. Вход: примерно `, number(r.tokens, fresh), `. ${r.note || ""}`),
      r.answer && el("p", { className: "soft", textContent: answerSize(r.answer), title: "Оценка по длине задачи и прошлым задачам." }),
      r.files.length > 0 && el("ul", {}, r.files.map(f => el("li", { className: "wrap" }, el("button", { type: "button", className: "link", textContent: f, title: "Посмотреть файл", onclick: () => look({ docs: [{ id: item.project, path: f, hits: [] }] }, 0) })))),
      el("details", {}, el("summary", { textContent: "Показать текст" }), el("pre", { textContent: r.text })),
      el("div", { className: "row" }, again, r.files.length > 0 && btn({ space: "Показать в галактике", lines: "Показать на схеме", garden: "Показать в саду" }[LOOK()], () => { Scene.mark(item.project, r.files); choose(item.project); go("map"); })));
  }
  function number(n, moving) {
    const say = x => count(x, "токен", "токена", "токенов"), e = el("b", { textContent: say(n) }), t0 = performance.now();
    if (moving && !CALM() && !document.hidden) requestAnimationFrame(function step(t) { const k = Math.max(0, Math.min(1, (t - t0) / 900)); e.textContent = say(Math.round(n * (1 - (1 - k) ** 3))); if (k < 1) requestAnimationFrame(step); });
    return e;
  }

  function show(d) {
    hide(); talk = d;
    root.classList.toggle("empty", !d.items.length);
    thread.replaceChildren(...d.items.flatMap(i => [mine(i), reply(i)]));
    thread.scrollTop = thread.scrollHeight;
  }
  function list(anchor) {
    menu(anchor, [...talks.map(d => ({ title: d.title, note: nameOf(d.project), star: d.project, on: d.id === talk?.id && view === "ask", run: async () => {
      try { show(await api("dialogs", { id: d.id })); if (project(d.project)) choose(d.project); go("ask"); } catch (e) { toast(e.message, false); }
    } })), talks.length ? null : "Диалогов пока нет.", "Хранятся только до закрытия приложения."]);
  }
  function reset() {
    if (talk?.items.length && !told) { told = true; toast("Диалог сохранён до закрытия приложения", true); }
    hide(); talk = null; thread.replaceChildren(); root.classList.add("empty"); text.value = ""; greet();
  }
  return { root, sync, list, reset, greet, about(path) { if (target === "find") target = "claude"; reset(); go("ask"); text.value = `Файл ${path}: `; text.focus(); }, busy: () => !root.classList.contains("empty"), load: () => api("dialogs").then(l => talks = l, () => {}) };
})();

// Work from agents
function agents() {
  const items = pending();
  let now = items.find(b => sel && b.id === sel.id && b.name === sel.name) || items[0];
  const detail = el("section", { className: "pane" });
  const upd = btn("Обновить", () => busy(upd, "Обновляю…", refresh));
  const list = el("section", { className: "pane list" }, el("div", { className: "row" }, el("h1", { className: "grow", textContent: "От агентов" }), upd));
  const buttons = items.map(b => {
    const [cls, text] = checks(b.checks);
    const e = el("button", { className: "item", onclick: () => { sel = now = b; mark(); branch(detail, b); } }, star(b.id),
      el("span", { className: "grow wrap" }, el("b", { textContent: b.title }), el("small", { className: "soft", textContent: `${nameOf(b.id)}, ${b.agent}, ${ago(b.date)}` }), el("small", { className: cls, textContent: text })));
    return [b, e];
  });
  const mark = () => buttons.forEach(([b, e]) => b === now ? e.setAttribute("aria-current", "true") : e.removeAttribute("aria-current"));
  list.append(...buttons.map(x => x[1]));
  if (inbox) {
    for (const r of inbox.filter(r => r.error)) list.append(el("p", { className: "warn", textContent: `${nameOf(r.id)}: ${r.error}` }));
    const quiet = inbox.filter(r => !r.error && !r.pending.length).map(r => nameOf(r.id));
    if (quiet.length) list.append(el("p", { className: "soft", textContent: "Всё влито: " + quiet.join(", ") }));
  }
  mark();
  if (now) branch(detail, now);
  else if (!S.settings.github) detail.append(el("h2", { textContent: "GitHub выключен" }), el("p", { className: "soft", textContent: "После включения здесь появятся ветки, которые присылают агенты." }), el("div", { className: "row" }, btn("Открыть настройки", () => go("settings"), "main")));
  else detail.append(el("h2", { textContent: !inbox ? "Смотрю ветки на GitHub…" : inbox.length ? "Ничего не ждёт" : "Репозитории не подключены" }),
    inbox && el("p", { className: "soft", textContent: inbox.length ? "Новые ветки агентов появятся здесь." : "Подключите репозиторий в «Настройках»." }) || "");
  return el("div", { className: "two agents" }, list, detail);
}
async function branch(box, b) {
  const [cls, text] = checks(b.checks), args = { id: b.id, base: b.base, name: b.name };
  const base = el("select", { "aria-label": "Куда вливать", onchange: async () => { try { await api("base", { id: b.id, base: base.value }); sel = b; await refresh(); } catch (e) { toast(e.message, false); } } },
    b.branches.filter(n => n !== b.name).map(n => el("option", { value: n, textContent: n, selected: n === b.base })));
  const review = btn("Скопировать для проверки ИИ", () => busy(review, "Собираю…", async () => {
    const r = await api("review", args);
    if (!await copy(r.text)) throw Error("Не удалось скопировать. Нажмите ещё раз.");
    toast(`Скопировано. Вход: примерно ${count(r.tokens, "токен", "токена", "токенов")}. ${answerSize(r.answer)}`, true);
  }), "main");
  const merge = btn(`Влить в ${b.base}`, null); merge.disabled = true;
  const body = el("div", {}, el("p", { className: "soft", textContent: "Загружаю изменения…" }));
  box.replaceChildren(el("h1", { className: "wrap", textContent: b.title }),
    el("p", { className: "soft wrap", textContent: `${nameOf(b.id)}, ${b.agent}, ветка ${b.name}, ${ago(b.date)}` }),
    el("p", {}, el("span", { className: cls, textContent: text }), b.behind ? el("span", { className: "soft", textContent: `. Отстаёт от ${b.base} на ${count(b.behind, "коммит", "коммита", "коммитов")}` }) : null),
    el("div", { className: "row" }, review, merge, el("a", { className: "btn", target: "_blank", rel: "noopener noreferrer", textContent: "Открыть на GitHub",
      href: `https://github.com/${b.repo}/` + (b.pr ? `pull/${b.pr}` : `compare/${encodeURIComponent(b.base)}...${encodeURIComponent(b.name)}`) })),
    el("div", { className: "row" }, el("span", { className: "soft", textContent: "Вливать в" }), base), body);
  box.scrollTop = 0;
  let d;
  try { d = await api("branch", args); } catch (e) { return body.replaceChildren(el("p", { className: "warn", textContent: e.message })); }
  const add = d.files.reduce((n, f) => n + f.add, 0), sub = d.files.reduce((n, f) => n + f.sub, 0), files = count(d.files.length, "файл", "файла", "файлов");
  body.replaceChildren(el("h2", { textContent: count(d.commits.length, "коммит", "коммита", "коммитов") }), el("ul", {}, d.commits.slice(-20).map(c => el("li", { className: "wrap", textContent: c.title }))),
    el("div", { className: "row" }, el("h2", { textContent: files }), el("span", { className: "ok", textContent: "+" + add }), el("span", { className: "warn", textContent: "−" + sub })),
    ...d.files.map((f, i) => {
      const e = el("details", { open: !i && f.patch.length < 40000 }, el("summary", {}, f.path + " ", el("span", { className: "soft", textContent: `${STATUS[f.status] ? STATUS[f.status] + ", " : ""}+${f.add} −${f.sub}` })));
      const show = () => { if (e.open && e.children.length < 2) e.append(f.patch ? diff(f.patch) : el("p", { className: "soft", textContent: "Файл большой или не текстовый. Посмотрите его на GitHub." })); };
      e.ontoggle = show; show();
      return e;
    }));
  if (d.sha !== b.sha) return toast("Агент только что добавил изменения. Нажмите «Обновить».", false);
  merge.disabled = false;
  merge.onclick = () => ask(`Влить в ${b.base}?`, el("div", {}, el("p", { className: "wrap", textContent: `${b.repo}: ветка ${b.name}, ${files}.` }), el("p", { className: cls, textContent: text + "." }),
    el("p", { className: "soft", textContent: "Изменения сразу появятся на GitHub. Сама ветка останется." })), "Влить", async () => {
      await api("merge", { ...args, sha: d.sha }); toast(`Влито в ${b.base}`, true); sel = null; await refresh();
    });
}
function diff(patch) {
  return el("div", { className: "diff", tabIndex: 0 }, patch.split("\n").map(l => el("span", { className: { "+": "a", "-": "s", "@": "h" }[l[0]] || "", textContent: l })));
}

// The picture behind everything: space, lines or a garden. Only the chosen one is loaded.
const SAMPLE = ["Работа", "Учёба", "Дом", "Идеи"].map((name, i) => ({ id: "sample" + i, name, stars: [...Array(40)].map((_, n) => [["Документы", "Планы", "Отчёты", "Заметки"][n % 4] + "/" + n, 60 + n * 9]), symbols: 400, integrations: [], sample: true }));
async function look(name) {
  if (!Scenes[name]) await new Promise((ok, no) => document.head.append(el("script", { src: `/${name}.js`, onload: ok, onerror: no })));
  Scene?.stop();
  document.documentElement.dataset.look = name;
  Scene = Scenes[name]();
  Scene.onpick(n => {
    if (!S.projects.length) return;
    if (n.kind === "branch") { sel = { id: n.project, name: n.id }; return go("agents"); }
    if (n.kind === "file") return Files.open(n.project, n.id);
    if (n.kind === "folder") return Files.into(n.project, n.id);
    if (n.kind === "project") choose(n.id);
  });
  if (S) { sky(); draw(); }
}
function map() {
  const p = project(cur);
  if (!p) return el("section", { className: "pane map-panel" }, el("h1", { textContent: "Пока нет проектов" }), el("div", { className: "row" }, btn("Добавить проект", addProject, "main")));
  const fact = (t, a) => a.length ? [el("h3", { textContent: t }), el("ul", {}, a.map(x => el("li", { className: "wrap", textContent: x })))] : [];
  const card = el("section");
  showCard(card, p);
  const shared = p.integrations.map(s => { const also = S.projects.filter(x => x.id !== p.id && x.integrations.includes(s)).map(x => x.name); return also.length ? `${s}, также в ${also.join(", ")}` : s; });
  return el("section", { className: "pane map-panel" }, projectBtn(),
    el("div", { className: "row" }, btn("Новый запрос", () => go("ask"), "main"), p.path && btn("Открыть папку", () => api("open", { id: p.id }).catch(e => toast(e.message, false))), p.access === "ok" && btn("Файлы", () => Files.into(p.id, ""))),
    p.access === "denied" && el("div", { className: "row" }, el("span", { className: "soft grow", textContent: "Папка закрыта, поэтому её файлов не видно." }), allowBtn(p)),
    (p.access === "none" || p.access === "missing") && el("div", { className: "row" }, el("span", { className: "soft grow", textContent: p.path ? "Папка не найдена." : "Папка на этом ПК не выбрана." }), folderBtn(p, "main")),
    card, ...fact("Сервисы", shared), ...fact("Папки", p.dirs), ...fact("Названия ключей (без значений)", p.env));
}
function showCard(box, p) {
  const clean = x => x.replace(/^[-*] +/, "").replace(/\[\[([^\]|]+)[^\]]*\]\]/g, (_, i) => nameOf(i)).replace(/`/g, "");
  const parts = p.card.split(/^## +/m).slice(1).flatMap(part => {
    const [title, ...rest] = part.split("\n"), ls = rest.map(x => x.trim()).filter(Boolean);
    return ls.length ? [el("h3", { textContent: title }), ls.length > 1 ? el("ul", {}, ls.map(x => el("li", { className: "wrap", textContent: clean(x) }))) : el("p", { className: "wrap", textContent: clean(ls[0]) })] : [];
  });
  box.replaceChildren(el("div", { className: "row" }, el("h2", { className: "grow", textContent: "Карточка" }), btn("Изменить", () => {
    const t = el("textarea", { rows: 22, value: p.card, "aria-label": "Текст карточки" });
    const save = btn("Сохранить", () => busy(save, "Сохраняю…", async () => { await api("card", { id: p.id, text: t.value }); await load(); toast("Карточка сохранена", true); }), "main");
    box.replaceChildren(el("h2", { textContent: "Карточка" }), el("p", { className: "soft wrap", textContent: `Связь с другим проектом: [[${S.projects.find(x => x.id !== p.id)?.id || "id"}]]: причина` }), t, el("div", { className: "row" }, save, btn("Отмена", () => showCard(box, p))));
    t.focus();
  })), ...(parts.length ? parts : [el("p", { className: "soft", textContent: "Пока пусто. Опишите проект в паре строк, и ИИ получит это вместе с задачей." })]));
}
// Permissions
async function allow(p) { await api("allow", { id: p.id }); await load(); toast(`Чтение разрешено: ${p.name}`, true); return true; }
async function moveTo(p) { // another folder for a project, false if the person changed their mind
  if (!(await api("pick")).path) return false;
  await api("edit", { id: p.id, folder: true }); await load(); toast(`Папка подключена: ${p.name}`, true);
  return true;
}
function allowBtn(p) { const b = btn("Разрешить чтение", () => busy(b, "Открываю доступ…", () => allow(p)), "main"); return b; }
function folderBtn(p, cls) { const b = btn(p.path ? "Сменить папку" : "Выбрать папку", () => busy(b, "Выберите в окне Windows…", () => moveTo(p)), cls); return b; }
function settings() {
  const rows = S.projects.map(p => {
    const close = btn("Закрыть доступ", () => busy(close, "Закрываю…", async () => { await api("deny", { id: p.id }); await load(); toast(`Доступ закрыт: ${p.name}`, true); }));
    const folder = el("div", { className: "row" }, el("span", { className: "grow wrap" }, p.path || "Папка не подключена", " ", p.path && el("span", { className: { ok: "ok", denied: "soft", missing: "warn" }[p.access], textContent: { ok: "чтение разрешено", denied: "закрыто", missing: "не найдена" }[p.access] })),
      folderBtn(p, p.access === "none" || p.access === "missing" ? "main" : ""), p.access === "ok" && close, p.access === "denied" && allowBtn(p));
    const off = btn("Отключить", () => busy(off, "Отключаю…", async () => { await api("connect", { id: p.id }); await load(); refresh(); toast(`GitHub отключён: ${p.name}`, true); }));
    const on = btn(p.repo ? "Сменить" : "Подключить", () => busy(on, "Загружаю…", async () => {
      const pick = repoSelect(await api("repos"), false);
      ask("Подключить репозиторий", el("label", {}, p.name, pick), "Подключить", async () => { await api("connect", { id: p.id, repo: pick.value }); await load(); refresh(); toast(`Подключён ${pick.value}`, true); });
    }));
    const repo = S.settings.github && el("div", { className: "row" }, el("span", { className: "grow wrap", textContent: p.repo ? "GitHub: " + p.repo : "GitHub не подключён" }), on, p.repo && off);
    const rename = btn("Переименовать", () => { const n = field(p.name, "Название проекта"); ask("Название проекта", n, "Сохранить", async () => { await api("edit", { id: p.id, name: n.value }); await load(); toast("Название сохранено", true); }); n.select(); });
    const del = btn("Убрать проект", () => ask(`Убрать «${p.name}»?`, el("p", { textContent: "Приложение забудет проект и закроет доступ к его папке. Сами файлы и репозиторий не изменятся." }), "Убрать", async () => { await api("remove", { id: p.id }); await load(); refresh(); toast(`Проект убран: ${p.name}`, true); }));
    return el("section", { className: "access" }, el("div", { className: "row" }, star(p.id), el("h2", { className: "grow", textContent: p.name }), rename, del), folder, repo);
  });
  const hub = el("button", { type: "button", className: "switch", role: "switch", "aria-checked": String(!!S.settings.github), "aria-label": "Подключить GitHub", onclick: async () => {
    const on = !S.settings.github;
    hub.disabled = true; hub.setAttribute("aria-checked", String(on));
    try { await api("settings", { github: on }); await pause(250); await load(); toast(on ? "GitHub подключён. Теперь выберите репозитории у проектов" : "GitHub выключен", true); refresh(); }
    catch (e) { hub.disabled = false; hub.setAttribute("aria-checked", String(!on)); toast(e.message, false); }
  } }, el("i"));
  const user = field(S.settings.user || "", "Имя", "Имя", 40);
  const save = btn("Сохранить", () => busy(save, "Сохраняю…", async () => { await keep({ user: user.value.trim() }); asking.greet(); toast(S.settings.user ? `Имя сохранено: ${S.settings.user}` : "Имя убрано", true); }));
  user.onkeydown = e => { if (e.key === "Enter") save.click(); };
  return el("div", { className: "pane sheet" }, el("div", { className: "narrow" }, el("h1", { textContent: "Как к вам обращаться" }), el("div", { className: "row" }, el("div", { className: "grow" }, user), save), el("h1", { textContent: "Внешний вид" }), looks(),
    el("div", { className: "row" }, el("span", { className: "grow" }, "Анимация", el("small", { className: "soft", textContent: " Спокойная легче для слабого ПК и для глаз." })), motion()),
    el("div", { className: "row" }, btn("Пройти настройку заново", () => setup())),
    el("div", { className: "row" }, el("span", { className: "grow" }, "Подключить GitHub", el("small", { className: "soft", textContent: S.settings.github ? " Репозитории выбираются ниже, у каждого проекта." : " После включения к проектам можно добавить репозитории." })), hub),
    el("div", { className: "row" }, el("h1", { className: "grow", textContent: "Проекты и доступ" }), btn("Добавить проект", addProject, "main")),
    el("p", { className: "soft", textContent: "Файлы читает отдельная часть программы, запертая средствами Windows. Из ваших папок ей видны только разрешённые здесь, менять файлы она не может, интернета у неё нет." }), ...rows));
}
function repoSelect(repos, optional) {
  return el("select", {}, optional && el("option", { value: "", textContent: "Без репозитория" }), repos.map(r => el("option", { value: r.repo, textContent: r.repo + (r.private ? " (закрытый)" : "") })));
}
async function addProject() {
  let folder = "", auto = "";
  const name = field("", "Название проекта", "Например, Магазин"), where = el("span", { className: "soft grow wrap", textContent: "Папка не выбрана" }), slot = el("div", { className: "soft", textContent: "Загружаю репозитории…" });
  let repo = null;
  const suggest = n => { if (!name.value.trim() || name.value === auto) name.value = auto = n; }; // never over a name the person typed
  const choose = btn("Выбрать папку", () => busy(choose, "Выберите в окне Windows…", async () => { const r = await api("pick"); folder = r.path; where.textContent = folder || "Папка не выбрана"; suggest(r.name); name.select(); }));
  ask("Добавить проект", el("div", {}, [el("label", {}, "Название проекта", name), el("div", { className: "row" }, choose, where), S.settings.github && el("label", {}, "Репозиторий на GitHub", slot)].filter(Boolean)), "Добавить", async () => {
    const p = await api("add", { name: name.value, folder: !!folder, repo: repo?.value || null });
    await load(); choose(p.id); refresh(); toast(`Проект успешно добавлен: ${p.name}`, true);
  });
  if (S.settings.github) try { repo = repoSelect(await api("repos"), true); repo.onchange = () => suggest(repo.value.split("/")[1] || ""); slot.replaceChildren(repo); } catch (e) { slot.textContent = e.message; }
}

new EventSource("/alive?k=" + encodeURIComponent(KEY));
addEventListener("keydown", e => { if ((e.ctrlKey || e.metaKey) && e.code === "KeyK" && S && !$("dialog[open]")) { e.preventDefault(); if (view !== "files") go("files"); Files.focus(); } });
addEventListener("focus", () => { if (S && Date.now() - checkedAt > 120000 && !$("dialog")) refresh(); });
const boot = async () => { await look(LOOK()); await load(); asking.greet("open"); asking.load(); if (!S.settings.done) setup(); watch(); await refresh(); };
boot().catch(e => $("#main").replaceChildren(el("div", { className: "pane sheet" }, el("p", { className: "warn", textContent: e.message }))));
