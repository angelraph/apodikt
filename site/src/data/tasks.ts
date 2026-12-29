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

export { ether, person, show } from "./show";

/** "No balance exceeds the supply" needs a fact about the sum of all balances, which proofs cannot state yet. */
export const needsSum = (t: Task) => verdict(t) === "OPEN" && /(balance|saved|staked).*<=.*supply/i.test(t.rule);
