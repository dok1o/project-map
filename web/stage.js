"use strict";
// Shared by all looks: the canvases, the animation loop and how much work it may do.
// A look is Scenes.name = () => ({set, view, select, pulse, mark, onpick, stop}).
const Scenes = {};
const CALM = () => document.documentElement.dataset.motion === "calm" || matchMedia("(prefers-reduced-motion: reduce)").matches;
// For each level: sharpness, then the shortest time between frames (ms) while something happens and while only the background lives.
const LEVELS = [[2, 7, 16], [1, 14, 33], [.75, 30, 50], [.6, 45, 100]]; // from 1 on there is no blur behind panels
const CORES = navigator.hardwareConcurrency || 4, MEMORY = navigator.deviceMemory || 8;
let level = Number(sessionStorage.level ?? (CORES <= 2 || MEMORY <= 2 ? 2 : MEMORY <= 4 ? 1 : 0)), touched = performance.now(), current = null;
function setLevel(n) { level = sessionStorage.level = n; document.documentElement.classList.toggle("lite", n > 0); }
setLevel(level);
for (const e of ["pointermove", "pointerdown", "keydown", "wheel", "focus"]) addEventListener(e, () => { touched = performance.now(); current?.go(); }, { passive: true, capture: true });

// sheets: how many canvases. paint(dt, resized) draws one frame and returns true while something moves.
function Stage(sheets, paint) {
  const box = document.createElement("div"), list = [...Array(sheets)].map(() => document.createElement("canvas"));
  box.className = "sheet-box"; box.append(...list); document.getElementById("sky").append(box);
  const me = current = { box, list, W: 1, H: 1, scale: 1, rest: 0, wake, stop, go };
  let last = 0, slow = 0, n = 0, running = false, over = false, awake = 0;
  function go() { if (!running && !over) { running = true; last = 0; requestAnimationFrame(frame); } }
  function wake(ms = 1600) { awake = Math.max(awake, performance.now() + ms); go(); }
  function frame(now) {
    if (over) return;
    const [sharp, fast, calm] = LEVELS[level], busy = now < awake, gap = Math.max(busy ? fast : calm, me.rest), past = now - last;
    if (past < gap - 1.5) return requestAnimationFrame(frame);
    // The PC cannot keep up: a third of the frames come late. One long pause does not count. Make the picture lighter instead of letting it stutter.
    if (last && now > 3000) { slow += past > Math.max(gap, 17) + 12; if (slow > 11 && level < 3) { setLevel(level + 1); slow = n = 0; } else if (++n > 30) slow = n = 0; }
    const dt = Math.min(.1, past / 1000), scale = Math.min(sharp, devicePixelRatio || 1); last = now;
    const resized = me.W !== innerWidth || me.H !== innerHeight || me.scale !== scale;
    if (resized) {
      Object.assign(me, { W: innerWidth, H: innerHeight, scale });
      for (const c of list) { c.width = Math.round(me.W * scale); c.height = Math.round(me.H * scale); }
    }
    const moving = paint(dt, resized);
    // Nobody is looking: another window is in front, or the person has been away for two minutes. The picture waits.
    const alone = now > awake + 8000 && (!document.hasFocus() || now - touched > 120000);
    if (!(moving || busy) || alone) { running = false; return; }
    const spare = gap - (performance.now() - now) - 9; // sleep instead of asking for every frame of a fast screen
    spare > 2 ? setTimeout(() => requestAnimationFrame(frame), spare) : requestAnimationFrame(frame);
  }
  function stop() { over = true; box.classList.add("gone"); setTimeout(() => box.remove(), 900); removeEventListener("resize", grow); }
  const grow = () => wake(300);
  addEventListener("resize", grow);
  return me;
}
function seeded(text) { // the same project always looks the same
  let s = 7; for (const ch of text) s = Math.imul(s ^ ch.codePointAt(0), 16777619);
  return () => { s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}
const ease = t => t < 0 ? 0 : t > 1 ? 1 : 1 - (1 - t) ** 3;
