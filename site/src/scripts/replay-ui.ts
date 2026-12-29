// The "run it yourself" panel: a button, a list of steps and a result box.
type Job = { bytecode: string; trace: unknown };
const pause = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 230;
let worker: Worker | null = null;

export function panel(go: HTMLButtonElement, out: HTMLElement, items: HTMLElement[], load: () => Promise<Job>) {
  const say = (kind: string, title: string, text: string) => {
    out.dataset.kind = kind;
    const b = document.createElement("b"), t = document.createElement("p");
    b.textContent = title; t.textContent = text; out.replaceChildren(b, t);
  };
  const clear = () => items.forEach((li) => { delete li.dataset.state; li.querySelector(".tag")?.remove(); });
  items.forEach((li) => {
    const c = li.querySelector<HTMLInputElement>("[data-toggle]");
    if (!c) return;
    c.checked = true;
    c.addEventListener("change", () => { li.toggleAttribute("data-off", !c.checked); clear(); });
  });
  go.addEventListener("click", async () => {
    clear(); go.disabled = true; go.textContent = "Running";
    say("", "Starting the machine", "Loading the contract\u2019s compiled code.");
    try {
      const job = await load();
      const skip = items.filter((li) => li.hasAttribute("data-off")).map((li) => +li.dataset.step!);
      worker ??= new Worker(new URL("./replay.worker.ts", import.meta.url), { type: "module" });
      const rows: any[] = [];
      const end: any = await new Promise((ok, no) => {
        worker!.onmessage = (e) => { if (e.data.row) rows.push(e.data.row); else if (e.data.error) no(new Error(e.data.error)); else ok(e.data); };
        worker!.onerror = (e) => no(new Error(e.message));
        worker!.postMessage({ ...job, skip });
      });
      for (const row of rows) {
        const li = items[row.index];
        if (!li) continue;
        li.dataset.state = row.broke ? "break" : row.ok ? "run" : "fail";
        const tag = document.createElement("span");
        tag.className = `tag ${row.broke ? "text-break" : row.ok ? "text-proof" : ""}`;
        tag.textContent = row.broke ? "rule fails" : row.ok ? "ran" : "rejected by the contract";
        li.querySelector("p")!.append(tag);
        await new Promise((ok) => setTimeout(ok, pause));
      }
      const ms = `${Math.max(1, Math.round(end.ms))} ms`;
      if (end.end.broken) say("broken", "The rule is broken", `Your browser ran the real contract and its own check failed. It took ${ms}.`);
      else say("refused", "Evidence refused", `The rule did not fail with ${skip.length ? "these steps" : "this list"}, so a validator would reject it and pay nothing. It took ${ms}.`);
    } catch (err) {
      worker?.terminate(); worker = null;
      say("refused", "The replay could not run", `${(err as Error).message}. Check your connection and try again.`);
    }
    go.disabled = false; go.textContent = "Run again";
  });
}
