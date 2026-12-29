// Talks to the front desk, the service that takes in contracts and shows the answers.
export type Rule = { params: string; rule: string; statement: string; blocked?: string };
export type Found = { contracts: { name: string; rules: Rule[]; variables: string[] }[] };
export type Job = {
  id: number; state: "open" | "done" | "undecided"; created: number; finished?: number; now?: number; offered?: number; block: number;
  contract: string; rule: string; params: string; statement: string; source: string; task: string;
  verdict?: "HOLDS" | "BROKEN"; hotkey?: string; sealed?: number; seal?: string; judging?: { block: number; since: number };
  result?: { reason: string; obligations?: number }; after?: { name: string; total?: boolean; value: string }[]; bytecode?: string; calls?: { name: string; args: { name: string; type: string; value: unknown }[] }[];
  certificate?: { verdict: string; invariants?: Record<string, string>[]; trace?: { constructor_args?: string; steps: any[] } };
};

export async function ask<T>(path: string, body?: unknown): Promise<T> {
  let r: Response;
  const url = `/api/jobs${path}`.replace(/\/$/, "");
  try {
    r = await fetch(url, body === undefined ? { cache: "no-store" } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch { throw new Error("We could not reach the desk. Check your connection and try again."); }
  const value = await r.json().catch(() => null);
  if (!r.ok || !value) throw new Error(value?.error ?? "The desk is not answering right now. Try again in a few minutes.");
  return value;
}

/** Build elements without ever treating a visitor's text as HTML. */
export function el(tag: string, props: Record<string, unknown> = {}, ...children: (Node | string)[]): HTMLElement {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") e.className = String(v);
    else if (k in e) (e as any)[k] = v;
    else e.setAttribute(k, String(v));
  }
  e.append(...children);
  return e;
}
export const ago = (seconds: number) => (seconds < 90 ? "just now" : seconds < 5400 ? `${Math.round(seconds / 60)} min ago` : seconds < 129600 ? `${Math.round(seconds / 3600)} h ago` : `${Math.round(seconds / 86400)} days ago`);
export const verdictOf = (j: { state: string; verdict?: string }) => (j.verdict === "HOLDS" ? ["holds", "Proven"] : j.verdict === "BROKEN" ? ["broken", "Broken"] : j.state === "open" ? ["open", "Working"] : ["open", "Not settled"]);
