// The last settled rounds, from our validator's public files. The live block says which round is running.
const num = new Intl.NumberFormat("en-US");
const list = document.querySelector<HTMLElement>("[data-rounds]")!;
const row = (...cells: string[]) => {
  const li = document.createElement("li");
  li.append(...cells.map((t) => Object.assign(document.createElement("span"), { textContent: t })));
  return li;
};
async function one(n: number) {
  const r = await fetch(`/api/records/rounds/${n}.json`);
  if (!r.ok) return null;
  const d = await r.json();
  const good = d.answers.filter((a: any) => a.result?.ok), refused = d.answers.length - good.length;
  const kinds = [[good.filter((a: any) => a.verdict === "HOLDS").length, "proven"], [good.filter((a: any) => a.verdict === "BROKEN").length, "broken"], [refused, "refused or too late"]] as const;
  const said = kinds.filter(([c]) => c).map(([c, t]) => `${c} ${t}`).join(", ");
  const q = Object.keys(d.tasks).length;
  return row(`Round ${num.format(n)}`, `${q} question${q === 1 ? "" : "s"}`, said || "No answer in time");
}
let shown = 0;
async function load() {
  const now = Number(document.querySelector('[data-test="round"]')!.textContent!.replace(/\D/g, ""));
  if (!now || now === shown || document.hidden) return;
  const rows = (await Promise.all(Array.from({ length: 9 }, (_, i) => one(now - i).catch(() => null)))).filter((x) => x !== null).slice(0, 8);
  shown = rows.length ? now : 0;
  list.replaceChildren(...(rows.length ? rows : [row("Our records could not be read just now. Trying again.")]));
}
setInterval(load, 3000);
