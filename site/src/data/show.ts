// How addresses, amounts and times are written for readers.
const people: Record<string, string> = {
  "0xd0": "The deployer", "0xb0": "Person A", "0xb1": "Person B", "0xb2": "Person C", "0xb3": "Person D", "0xaa": "The contract",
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
export const wait = (s: number) => (s >= 86400 ? Math.round(s / 86400) === 1 ? "1 day" : `${Math.round(s / 86400)} days` : s >= 3600 ? `${Math.round(s / 3600)} h` : `${s} s`);
/** A whole number for readers: exact while it is readable, rounded when it is absurd. */
export const big = (v: string) => (v.length > 27 ? `about ${v[0]}.${v.slice(1, 3)} × 10^${v.length - 1}` : new Intl.NumberFormat("en-US").format(BigInt(v)));
