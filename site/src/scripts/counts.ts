// Live totals from our own public records. If they cannot be read, the page says so.
const num = new Intl.NumberFormat("en-US");
const put = (name: string, v: string) => document.querySelectorAll<HTMLElement>(`[data-count="${name}"]`).forEach((e) => (e.textContent = v));
const get = async (u: string) => { const r = await fetch(u, { cache: "no-store" }); if (!r.ok) throw new Error(String(r.status)); return r.json(); };

async function load() {
  await Promise.all([
    get("/api/jobs").then((d) => put("jobs", num.format(d.count))).catch(() => put("jobs", "Offline")),
    get("/api/records/attacks.json").then((d) => {
      const done = d.rounds.filter((r: any) => r.paid);
      const tries = done.flatMap((r: any) => [...Object.values(r.copycat), ...Object.values(r.forger)]) as { ok?: boolean }[];
      put("tries", num.format(tries.length));
      put("accepted", num.format(tries.filter((t) => t.ok).length));
    }).catch(() => { put("tries", "Offline"); put("accepted", "Offline"); }),
  ]);
}
if (document.querySelector("[data-count]")) {
  if ((document as any).prerendering) document.addEventListener("prerenderingchange", load, { once: true }); else load();
}
