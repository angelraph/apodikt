import raw from "./tasks.json";

export type Step = { from: string; data?: string; value?: number; wait?: number; deploy?: string; at?: string; to?: string };
export type Call = { name: string; args: { name: string; type: string; value: unknown }[] };
export type Task = {
  id: string; address: string; contract: string; params: string; rule: string; statement: string; sha256: string;
  free_tool: string | null; miner: string | null; lines: number; bytecode?: string; calls?: Call[];
  certificate?: { task: string; verdict: "HOLDS" | "BROKEN"; invariants?: Record<string, string>[]; trace?: { constructor_args?: string; deploy_value?: number; steps: Step[] } } | null;
};

export const tasks = raw as unknown as Task[];
export type Verdict = "HOLDS" | "BROKEN" | "OPEN";
/** A certificate of ours, or a proof by the automatic prover, which leaves no certificate to publish. */
export const certified = (t: Task) => t.miner === "HOLDS" || t.miner === "BROKEN";
export const verdict = (t: Task): Verdict => (certified(t) ? (t.miner as Verdict) : t.free_tool === "spacer" ? "HOLDS" : "OPEN");
export const slug = (t: Task) => t.id.slice(0, 12);
export const hard = tasks.filter((t) => !t.free_tool);
export const solvedHard = hard.filter((t) => verdict(t) !== "OPEN");
export const contracts = new Set(tasks.map((t) => t.address)).size;
export const breaks = tasks.filter((t) => t.miner === "BROKEN");
export const freeTool: Record<string, string> = { tester: "a random tester", spacer: "an automatic prover" };

/** The two examples used across the site: one real contract, two rules, both missed by the free tools. */
export const proofExample = tasks.find((t) => t.contract === "FlipBattle" && t.miner === "HOLDS" && t.rule.includes("=="))!;
if (hard.length && [...tasks].some((t) => t.contract === "FlipBattle" && t.free_tool)) console.warn("CHECK: a FlipBattle example was settled by a free tool");
export const breakExample = tasks.find((t) => t.contract === "FlipBattle" && t.miner === "BROKEN")!;

const people: Record<string, string> = {
  "0xd0": "The deployer", "0xb0": "Person A", "0xb1": "Person B", "0xaa": "The contract",
};
export function person(a: string): string {
  const k = a.slice(0, 4).toLowerCase();
  return people[k] && /^0x(..)\1{19}$/i.test(a) ? people[k] : `${a.slice(0, 6)}…${a.slice(-4)}`;
}
export function show(v: unknown): string {
  if (Array.isArray(v)) return `[${v.map(show).join(", ")}]`;
  const s = String(v);
  if (/^0x[0-9a-fA-F]{40}$/.test(s)) return person(s).replace(/^The /, "the ");
  if (s.length > 24) return `${s.slice(0, 10)}…${s.slice(-4)}`;
  return s;
}
export function ether(wei: number): string {
  return wei >= 1e14 ? `${wei / 1e18} ETH` : `${wei} wei`;
}

/** "No balance exceeds the supply" needs a fact about the sum of all balances, which proofs cannot state yet. */
export const needsSum = (t: Task) => verdict(t) === "OPEN" && /(balance|saved|staked).*<=.*supply/i.test(t.rule);
