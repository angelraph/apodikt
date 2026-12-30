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
  const said = [good.length ? "" : "None accepted", ...kinds.filter(([c]) => c).map(([c, t]) => `${c} ${t}`)].filter(Boolean).join(", ");
  const q = Object.keys(d.tasks).length;
  return row(`Round ${num.format(n)}`, `${q} question${q === 1 ? "" : "s"}`, said || "No answer in time");
}
// Hard rules stay in the draw until someone settles them, so quiet rounds are normal. The last two days say more than the last eight rounds.
async function settled() {
  const { rounds } = await fetch("/api/records/attacks.json", { cache: "no-store" }).then((r) => r.json());
  const paid = rounds.filter((r: any) => r.paid).slice(-96), some = paid.filter((r: any) => r.paid.honest > 0).length;
  const p = document.querySelector<HTMLElement>("[data-settled]")!;
  p.textContent = `Our miner was paid in ${some} of the last ${paid.length} rounds. Rules nobody can settle stay in the draw, so quiet rounds are normal.`;
  p.hidden = !paid.length;
}
let shown = 0;
async function load() {
  const now = Number(document.querySelector('[data-test="round"]')!.textContent!.replace(/\D/g, ""));
  if (!now || now === shown || document.hidden) return;
  const rows = (await Promise.all(Array.from({ length: 9 }, (_, i) => one(now - i).catch(() => null)))).filter((x) => x !== null).slice(0, 8);
  shown = rows.length ? now : 0;
  settled().catch(() => {});
  list.replaceChildren(...(rows.length ? rows : [row("Our records could not be read just now. Trying again.")]));
}
setInterval(load, 3000);
