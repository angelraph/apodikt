// Famous token bugs. The words are ours; every answer in bugs.json came from the live subnet.
import checks from "./bugs.json";
const files = import.meta.glob<string>("../../../examples/bugs/*.sol", { query: "?raw", import: "default", eager: true });
const file = (name: string) => files[`../../../examples/bugs/${name}.sol`];

export type Line = { kind: "same" | "gone" | "new"; text: string };

/** What changed, shown inside the function it happened in. A line that only moved in or out is not a change,
 * but a line that did not move at all is the better match (100 against 99), so brackets pair up correctly. */
export function diff(before: string, after: string): Line[] {
  const a = before.split(/\r?\n/), b = after.split(/\r?\n/), match = (i: number, j: number) => (a[i] === b[j] ? 100 : a[i].trim() === b[j].trim() ? 99 : 0);
  const best = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) {
    const m = match(i, j);
    best[i][j] = Math.max(best[i + 1][j], best[i][j + 1], m && best[i + 1][j + 1] + m);
  }
  const all: Line[] = [];
  for (let i = 0, j = 0; i < a.length || j < b.length; ) {
    if (i < a.length && j < b.length && match(i, j) && best[i][j] === best[i + 1][j + 1] + match(i, j)) { all.push({ kind: "same", text: b[j] }); i++; j++; }
    else if (i < a.length && (j === b.length || best[i + 1][j] >= best[i][j + 1])) all.push({ kind: "gone", text: a[i++] });
    else all.push({ kind: "new", text: b[j++] });
  }
  const changed = all.flatMap((l, i) => (l.kind === "same" ? [] : [i]));
  let from = changed[0], to = changed[changed.length - 1];
  while (from > 0 && !/^ {4}function /.test(all[from].text)) from--;
  while (to < all.length - 1 && all[to].text !== "    }") to++;
  return all.slice(from, to + 1).map((l) => ({ ...l, text: l.text.replace(/^ {4}/, "") }));
}

const words = [
  {
    key: "bzx" as const, name: "bZx", when: "September 2020", title: "Send tokens to yourself, get them twice",
    story: "bZx lent out crypto. Its iToken read both balances before it changed either one. When the sender and the receiver were the same account, the second write undid the first, and tokens appeared from nowhere. Reports at the time put the loss at about $8 million. Two audit firms had looked at the code and missed it.",
    fix: "Read the receiver’s balance after the sender has paid, not before.",
    sources: [["CryptoSlate", "https://cryptoslate.com/defi-protocol-bzx-suffers-8-million-hack-customer-funds-safe/"], ["crypto.news", "https://crypto.news/defi-protocol-bzx-suffers-third-major-hack-incurs-losses-of-8-million/"]],
  },
  {
    key: "bec" as const, name: "BeautyChain", when: "April 2018", title: "A total that wraps around to zero",
    story: "BeautyChain let holders pay many people at once. The amount to charge was the number of people times the payment. With a huge payment that total went past the largest number Solidity can hold and came out as zero. The sender paid nothing, and each receiver got a fortune. The exchange OKEx stopped trading the token.",
    fix: "Let Solidity check the multiplication, so a total that is too large stops the payment.",
    sources: [["CVE-2018-10299", "https://nvd.nist.gov/vuln/detail/CVE-2018-10299"], ["CoinDesk", "https://www.coindesk.com/markets/2018/04/25/crypto-exchanges-pause-services-over-contract-bugs"]],
  },
  {
    key: "smt" as const, name: "SmartMesh", when: "April 2018", title: "A fee so large it looks like nothing",
    story: "SmartMesh let someone else send a payment for you and take a fee. The contract added the fee to the payment and checked that you could afford both. Two huge numbers added up to almost nothing, the check passed, and tokens appeared out of thin air.",
    fix: "Let Solidity check every sum in the function, so a fee and payment that are too large stop it.",
    sources: [["CVE-2018-10376", "https://nvd.nist.gov/vuln/detail/CVE-2018-10376"], ["PeckShield", "https://peckshield.com/2018/04/25/proxyOverflow/"]],
  },
];

export const bugs = words.map((w) => ({ ...w, ...(checks as any)[w.key], change: diff(file(`${w.key}-broken`), file(`${w.key}-fixed`)) }));
