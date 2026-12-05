"use strict";
// The choice of look, the first setup and a short tour.
const PICTURES = {
  space: () => {
    // The stars turn in a flattened plane, so each one keeps to its own ellipse around the core. A star turns back as much, so it stays round.
    const r = seeded("card"), dots = [...Array(46)].map((_, i) => { const a = i * 2.4, d = 12 + i * 1.25, s = .5 + r() * 1.1;
      return ["g", { transform: `translate(${(Math.cos(a) * d).toFixed(2)} ${(Math.sin(a) * d).toFixed(2)})` }, [["ellipse", { class: "back", rx: s, ry: s / .42, fill: i % 9 ? "#dfe9ee" : COLORS.space[i % 8] }]]]; });
    return [["rect", { width: 160, height: 100, fill: "#020304" }], ["g", { transform: "translate(80 50) scale(1 .42)" }, [["g", { class: "spin" }, dots]]], ...[16, 32, 50, 66].map(x => ["ellipse", { cx: 80, cy: 50, rx: x, ry: x * .42, fill: "none", stroke: "#fff", "stroke-opacity": .16, "stroke-width": .6 }]), ["circle", { cx: 80, cy: 50, r: 4.5, fill: "#e6edf0" }]];
  },
  lines: () => [["rect", { width: 160, height: 100, fill: "#eef1f4" }],
    ...[["M-5 72H40L64 48H165", "#e4002b"], ["M-5 84H70L104 50V-5", "#0057b8"], ["M-5 30H52L96 74H165", "#00843d"]].map(([d, c]) => ["path", { d, pathLength: 1, class: "draw", fill: "none", stroke: c, "stroke-width": 7, "stroke-linejoin": "round" }]),
    ...[[28, 72], [132, 48], [28, 30], [128, 74], [104, 20]].map(([cx, cy]) => ["circle", { cx, cy, r: 4.4, fill: "#fff", stroke: "#0e1420", "stroke-width": 2.4 }])],
  garden: () => [["rect", { width: 160, height: 100, fill: "#cfe8ea" }], ["path", { d: "M0 78Q40 70 80 77T160 74V100H0Z", fill: "#8cc08a" }],
    ...[[36, 44, 13, 0], [80, 32, 17, 2], [124, 48, 12, 4]].flatMap(([x, y, r, c]) => [["path", { d: `M${x} ${y}Q${x + 5} ${(y + 92) / 2} ${x} 92`, pathLength: 1, class: "draw", fill: "none", stroke: "#3f7d4e", "stroke-width": 2.4 }],
      ["g", { class: "bloom" }, [...[...Array(8)].map((_, i) => ["ellipse", { cx: x, cy: y - r * .6, rx: r * .3, ry: r * .56, fill: COLORS.garden[c], transform: `rotate(${i * 45} ${x} ${y})` }]), ["circle", { cx: x, cy: y, r: r * .27, fill: "#ffdf7a" }]]]])],
};
const LOOKS = { space: ["Космос", "Проекты кружат как планеты"], lines: ["Линии", "Чётко, как схема метро"], garden: ["Сад", "Проекты растут цветами"] };
function picture(name) {
  const make = ([tag, attrs, kids = []]) => { const e = svg(tag, attrs); e.append(...kids.map(make)); return e; };
  return make(["svg", { viewBox: "0 0 160 100", "aria-hidden": "true", preserveAspectRatio: "xMidYMid slice" }, PICTURES[name]()]);
}
// A group where one answer is chosen. items: {id, node or title and note}
function choice(cls, label, items, now, change) {
  const all = items.map(i => el("button", { type: "button", role: "radio", className: i.cls, "aria-checked": String(i.id === now), onclick: async () => { all.forEach(b => b.setAttribute("aria-checked", String(b === all[items.indexOf(i)]))); await change(i.id); } }, i.kids));
  return el("div", { className: cls, role: "radiogroup", "aria-label": label }, all);
}
const keep = s => { Object.assign(S.settings, s); return api("settings", s).catch(e => toast(e.message, false)); };
function looks() {
  return choice("looks", "Внешний вид", Object.entries(LOOKS).map(([id, [t, note]]) => ({ id, cls: "look", kids: [picture(id), el("b", { textContent: t }), el("small", { textContent: note })] })), LOOK(),
    async id => { if (id !== LOOK()) { await look(id); keep({ look: id }); } });
}
function motion() {
  const b = btn("", async () => { const m = document.documentElement.dataset.motion === "calm" ? "full" : "calm"; document.documentElement.dataset.motion = m; keep({ motion: m }); await look(LOOK()); });
  b.textContent = document.documentElement.dataset.motion === "calm" ? "Включить полную" : "Сделать спокойной";
  return b;
}

function setup() {
  const d = el("dialog", { className: "setup", "aria-label": "Настройка" }), card = el("div", { className: "card" }), dots = el("div", { className: "path grow" });
  const known = S.settings.user;
  let at = 0;
  const back = btn("Назад", () => step(at - 1)), next = btn("Дальше", () => at < steps.length - 1 ? step(at + 1) : finish(true), "main"), skip = btn("Пропустить", () => finish(false));
  const steps = [
    () => {
      const name = field(S.settings.user || "", "Имя", "Имя", 40);
      name.onchange = () => keep({ user: name.value.trim() });
      name.onkeydown = e => { if (e.key === "Enter" && !e.isComposing) { name.blur(); next.click(); } };
      return [el("h1", { textContent: "Здравствуйте! Как вас зовут?" }), el("p", { textContent: "Приложение будет здороваться по имени. Оно хранится только на этом ПК." }), name];
    },
    () => { // a tiny demo of what the app does
      const line = el("div", { className: "option" }), out = el("div");
      const say = "когда платить за аренду";
      (async () => { for (let i = 1; i <= say.length; i++) { line.replaceChildren(icon("find"), el("b", { textContent: say.slice(0, i) })); await pause(45); } await pause(250);
        out.replaceChildren(el("div", { className: "found fresh reply" }, el("span", {}, "Арендатор вносит ", el("mark", { textContent: "оплату" }), " до 5 числа каждого месяца."), el("small", { textContent: "Документы, договор.pdf" }))); })();
      line.append(icon("find"));
      return [el("h1", { textContent: "Все ваши проекты в одном месте" }), el("p", { textContent: "Напишите, что нужно. Приложение найдёт это в коде, договорах и заметках и даст короткий ответ или готовый текст для ИИ." }), line, out];
    },
    () => [el("h1", { textContent: "Как это будет выглядеть?" }), el("p", { textContent: "Нажмите, и фон сразу поменяется. Потом можно выбрать другой в «Настройках»." }), looks()],
    () => {
      const have = el("ul", { className: "have" });
      const list = () => have.replaceChildren(...S.projects.map(p => el("li", {}, p.access === "ok" ? icon("check") : icon("lock"), el("span", { className: "grow" }, el("b", { textContent: p.name }), el("small", { className: "soft", textContent: p.access === "ok" ? `  ${count(p.files, "файл", "файла", "файлов")}` : p.path ? "  папка закрыта" : "  папка не выбрана" })),
        p.access === "denied" && btn("Разрешить", e => busy(e.currentTarget, "Открываю…", async () => { await api("allow", { id: p.id }); await load(); list(); })))));
      const add = btn("Выбрать папку", () => busy(add, "Выберите в окне Windows…", async () => {
        const r = await api("pick"); if (!r.path) return;
        const name = field(r.name, "Название проекта");
        ask("Как назвать проект?", el("div", {}, name, el("p", { className: "soft wrap", textContent: r.path })), "Добавить", async () => { await api("add", { name: name.value, folder: true }); await load(); list(); toast(`Проект успешно добавлен: ${name.value.trim()}`, true); });
        name.select();
      }), "main");
      list();
      return [el("h1", { textContent: "Что показать приложению?" }), el("p", { textContent: "Выберите папки с проектами или документами. Приложение их только читает. Windows не даёт читающей части менять файлы и выходить в интернет." }), el("div", { className: "row" }, add), have];
    },
    () => [el("h1", { textContent: "Каким ИИ вы пользуетесь?" }), el("p", { textContent: "От этого зависит, какой текст приложение приготовит. Сменить можно в поле запроса." }),
      choice("options", "ИИ", Object.entries(TARGETS).filter(([t]) => t !== "local" || S.ai).sort((a, b) => (a[0] === "find") - (b[0] === "find")).map(([id, [t, note]]) => ({ id, cls: "option", kids: [icon(id === "find" ? "find" : "spark"), el("span", { className: "grow" }, el("b", { textContent: id === "find" ? "Пока без ИИ" : t }), el("small", { textContent: note }))] })), target, t => { target = localStorage.target = t; })],
  ];
  function step(n) {
    const s = el("div", { className: "step" + (n < at ? " prev" : "") }, steps[n]());
    at = n;
    dots.replaceChildren(...steps.map((_, i) => el("i", { className: i === n ? "now" : i < n ? "past" : "" })));
    back.hidden = !n; skip.hidden = n > 0; next.textContent = n === steps.length - 1 ? "Готово" : "Дальше";
    card.replaceChildren(s, el("div", { className: "row" }, dots, skip, back, next));
    (s.querySelector("input") || next).focus();
  }
  function finish(show) { keep({ done: true }); document.documentElement.classList.remove("setting"); d.close(); d.remove(); go("ask"); asking.greet(known ? "open" : "met"); if (show) tour(); }
  d.oncancel = e => { e.preventDefault(); finish(false); };
  d.append(card); document.body.append(d); document.documentElement.classList.add("setting"); go("ask"); d.showModal(); step(0);
}

// Three hints on the real buttons.
function tour() {
  const side = i => () => document.querySelectorAll("#side button")[i];
  const stops = [
    [() => $(".composer"), "Здесь начинается работа", "Выберите проект справа, напишите задачу и нажмите Enter."],
    [side(2), "Файлы", "Поиск по всем папкам и просмотр. Открывается из любого места: Ctrl+K."],
    [side(3), "Карта проектов", "Нажмите на проект, папку или файл, чтобы открыть."],
  ];
  const tip = el("div", { className: "tip", popover: "manual", role: "dialog" }); document.body.append(tip);
  const show = n => {
    document.querySelector(".spot")?.classList.remove("spot");
    if (tip.matches(":popover-open")) tip.hidePopover();
    if (n === stops.length) return tip.remove();
    const [find, title, text] = stops[n], target = find(), r = target.getBoundingClientRect(), ok = btn(n < stops.length - 1 ? "Дальше" : "Понятно", () => show(n + 1));
    target.classList.add("spot");
    tip.replaceChildren(el("b", { textContent: title }), el("p", { textContent: text }), ok, n < stops.length - 1 ? btn("Закрыть", () => show(stops.length), "plain") : "");
    tip.showPopover();
    tip.style.left = (r.right < 150 ? r.right + 16 : r.left + r.width / 2 - 155) + "px";
    tip.style.top = (r.right < 150 ? Math.max(10, r.top - 10) : r.bottom + 18) + "px";
    ok.focus();
  };
  setTimeout(() => show(0), 500);
}
