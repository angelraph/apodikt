// Reads Bittensor directly from its public nodes. Nothing here is stored or invented:
// if a node cannot be reached, the page says so.
import { COMMIT_BLOCKS, REVEAL_BLOCKS, ROUND_BLOCKS } from "../data/site";

const NODES = { test: "wss://test.finney.opentensor.ai:443", main: "wss://entrypoint-finney.opentensor.ai:443" };
const TOTAL_NETWORKS = "0x658faa385070e074c85bf6b568cf05555f3bb7bcd0a076a48abf8c256d221721";
type Net = keyof typeof NODES;
const slots = (net: Net, name: string) => document.querySelectorAll<HTMLElement>(`[data-${net}="${name}"]`);
const put = (net: Net, name: string, text: string) => slots(net, name).forEach((e) => { if (e.textContent !== text) e.textContent = text; });
const num = new Intl.NumberFormat("en-US");

function state(net: Net, live: "on" | "off" | "wait") {
  document.querySelectorAll<HTMLElement>(`[data-net="${net}"]`).forEach((e) => (e.dataset.live = live));
  put(net, "state", { on: "Live", off: "Could not reach the network. Retrying.", wait: "Connecting" }[live]);
}

function clock(block: number) {
  const into = block % ROUND_BLOCKS;
  const [phase, left] = into < COMMIT_BLOCKS ? ["commit", COMMIT_BLOCKS - into]
    : into < COMMIT_BLOCKS + REVEAL_BLOCKS ? ["reveal", COMMIT_BLOCKS + REVEAL_BLOCKS - into] : ["settle", ROUND_BLOCKS - into];
  put("test", "round", num.format(Math.floor(block / ROUND_BLOCKS)));
  put("test", "left", `${left} block${left === 1 ? "" : "s"} left, about ${Math.max(1, Math.round((left as number) * 12 / 60))} min`);
  document.querySelectorAll<HTMLElement>("[data-phase]").forEach((e) => e.toggleAttribute("data-now", e.dataset.phase === phase));
  document.querySelectorAll<HTMLElement>("[data-hand]").forEach((e) => e.style.setProperty("--at", String(into / ROUND_BLOCKS)));
}

function connect(net: Net, tries = 0) {
  if (!slots(net, "block").length) return;
  state(net, "wait");
  const ws = new WebSocket(NODES[net]);
  const waiting = new Map<number, (r: any) => void>();
  let id = 0, latest = 0, seenAt = 0, quiet = 0, closed = false;
  const call = (method: string, params: unknown[] = []) => new Promise<any>((ok) => {
    waiting.set(++id, ok);
    ws.send(JSON.stringify({ jsonrpc: "2.0", id, method, params }));
  });
  const watch = () => { clearTimeout(quiet); quiet = window.setTimeout(() => ws.close(), 45_000); };
  const facts = async () => {
    const [cost, nets] = await Promise.all([call("subnetInfo_getLockCost"), call("state_getStorage", [TOTAL_NETWORKS])]);
    if (typeof cost === "number") put(net, "cost", `${num.format(Math.round(cost / 1e7) / 100)} TAO`);
    if (typeof nets === "string") put(net, "subnets", num.format(parseInt(nets.slice(4, 6) + nets.slice(2, 4), 16)));
  };
  let first = true;
  const blockRow = async (n: number) => {
    const hash = await call("chain_getBlockHash", [n]);
    const full = hash && (await call("chain_getBlock", [hash]));
    if (!full) return null;
    // The first entry of every block sets its time: the last six bytes are milliseconds.
    const raw: string = full.block.extrinsics[0].slice(-12);
    const at = new Date(parseInt(raw.match(/../g)!.reverse().join(""), 16));
    const row = document.createElement("li");
    const cells = [num.format(n), `${hash.slice(0, 10)}…${hash.slice(-6)}`, `${full.block.extrinsics.length} transactions`,
      at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })];
    row.append(...cells.map((t) => Object.assign(document.createElement("span"), { textContent: t })));
    return row;
  };
  watch();
  ws.onopen = () => { call("chain_subscribeNewHeads"); facts(); };
  ws.onmessage = async (e) => {
    const m = JSON.parse(e.data);
    if (m.id) { waiting.get(m.id)?.(m.result); waiting.delete(m.id); return; }
    if (m.method !== "chain_newHead") return;
    watch(); tries = 0; state(net, "on");
    const n = parseInt(m.params.result.number, 16);
    if (n <= latest) return;
    latest = n; seenAt = Date.now();
    put(net, "block", num.format(n));
    slots(net, "block").forEach((el) => el.animate?.([{ opacity: .35 }, { opacity: 1 }], { duration: 500, easing: "ease-out" }));
    if (net === "test") clock(n);
    if (n % 10 === 0) facts();
    const feed = document.querySelector<HTMLElement>(`[data-feed="${net}"]`);
    if (feed) {
      const wanted = first ? Array.from({ length: 8 }, (_, i) => n - 7 + i) : [n];
      first = false;
      const rows = await Promise.all(wanted.map(blockRow));
      feed.querySelector("[data-empty]")?.remove();
      for (const row of rows) if (row) feed.prepend(row);
      while (feed.children.length > 8) feed.lastElementChild!.remove();
    }
  };
  const tick = window.setInterval(() => { if (seenAt) put(net, "age", `${Math.round((Date.now() - seenAt) / 1000)} s ago`); }, 1000);
  ws.onclose = () => {
    if (closed) return;
    closed = true; clearInterval(tick); clearTimeout(quiet);
    if (leaving) return;
    state(net, "off");
    setTimeout(() => connect(net, tries + 1), Math.min(30_000, 1500 * 2 ** tries));
  };
  sockets.add(ws);
}
const sockets = new Set<WebSocket>();
let leaving = false;
const begin = () => { leaving = false; connect("test"); connect("main"); };
// Pages are prepared ahead of a click; only connect once the page is really shown.
if ((document as any).prerendering) document.addEventListener("prerenderingchange", begin, { once: true });
else begin();
addEventListener("pagehide", () => { leaving = true; sockets.forEach((s) => s.close()); sockets.clear(); });
addEventListener("pageshow", (e) => { if (e.persisted) begin(); });
