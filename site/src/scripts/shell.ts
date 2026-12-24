// Menus, search and copy buttons. Every page works without this file except search.
const $ = <T extends Element>(s: string, r: ParentNode = document) => r.querySelector<T>(s);
const $$ = <T extends Element>(s: string, r: ParentNode = document) => [...r.querySelectorAll<T>(s)];

const head = $("[data-head]")!;
const stuck = () => head.classList.toggle("stuck", scrollY > 8);
addEventListener("scroll", stuck, { passive: true });
stuck();

const tops = $$<HTMLButtonElement>(".menu button");
const show = (b: HTMLButtonElement | null) => tops.forEach((t) => t.setAttribute("aria-expanded", String(t === b)));
let timer = 0;
for (const b of tops) {
  const li = b.parentElement!;
  b.addEventListener("click", () => {
    clearTimeout(timer);
    show(b.getAttribute("aria-expanded") === "true" ? null : b);
  });
  li.addEventListener("pointerenter", (e) => {
    if (e.pointerType !== "mouse") return;
    clearTimeout(timer);
    timer = window.setTimeout(() => show(b), 70);
  });
  li.addEventListener("pointerleave", (e) => {
    if (e.pointerType !== "mouse") return;
    clearTimeout(timer);
    timer = window.setTimeout(() => show(null), 180);
  });
  li.addEventListener("focusout", (e) => {
    if (!li.contains(e.relatedTarget as Node)) show(null);
  });
}

const search = $<HTMLDialogElement>("#search")!;
const input = $<HTMLInputElement>("input", search)!;
const list = $("ul", search)!;
let index: [string, string, string][] | null = null;
let active = 0;

function results() {
  index ??= JSON.parse($("#find-data")!.textContent!);
  const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
  const hits = index!
    .map(([href, title, blurb], i) => {
      const t = title.toLowerCase(), all = `${t} ${blurb.toLowerCase()}`;
      if (!words.every((w) => all.includes(w))) return null;
      return { href, title, blurb, i, rank: words.length && t.startsWith(words[0]) ? 0 : words.every((w) => t.includes(w)) ? 1 : 2 };
    })
    .filter((x) => x !== null)
    .sort((a, b) => a.rank - b.rank || a.i - b.i)
    .slice(0, words.length ? 12 : 8);
  list.replaceChildren(...hits.map((h) => {
    const li = document.createElement("li"), a = document.createElement("a"), s = document.createElement("small");
    a.href = h.href; a.textContent = h.title; s.textContent = h.blurb; a.append(s); li.append(a);
    return li;
  }));
  $(".none", search)!.toggleAttribute("hidden", hits.length > 0);
  mark(0);
}
function mark(n: number) {
  const items = [...list.children] as HTMLElement[];
  if (!items.length) return;
  active = (n + items.length) % items.length;
  items.forEach((el, i) => el.toggleAttribute("data-active", i === active));
  items[active].scrollIntoView({ block: "nearest" });
}
function open(name: string) {
  const d = document.getElementById(name) as HTMLDialogElement;
  d.showModal();
  if (name === "search") { input.value = ""; results(); input.focus(); }
}
input.addEventListener("input", results);
input.addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); mark(active + (e.key === "ArrowDown" ? 1 : -1)); }
  if (e.key === "Enter") { const a = $<HTMLAnchorElement>("[data-active] a", list); if (a) { search.close(); a.click(); } }
});
for (const b of $$<HTMLElement>("[data-open]")) b.addEventListener("click", () => open(b.dataset.open!));
for (const d of $$<HTMLDialogElement>("dialog")) {
  d.addEventListener("click", (e) => {
    const t = e.target as Element;
    if (t === d || t.closest("[data-close], a")) d.close();
  });
}
addEventListener("keydown", (e) => {
  if (e.key === "Escape") show(null);
  const typing = (e.target as Element).closest?.("input, textarea, select, [contenteditable]");
  if (!typing && !e.altKey && (e.key === "/" || (e.key === "k" && (e.metaKey || e.ctrlKey)))) { e.preventDefault(); if (!search.open) open("search"); }
});

for (const b of $$<HTMLButtonElement>("[data-copy]")) {
  b.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(b.dataset.copy!); b.textContent = "Copied"; } catch { b.textContent = "Select and copy"; }
    setTimeout(() => (b.textContent = "Copy"), 1600);
  });
}

// A link to one question opens that question.
const reveal = () => {
  const el = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if (el instanceof HTMLDetailsElement) el.open = true;
};
addEventListener("hashchange", reveal);
reveal();
