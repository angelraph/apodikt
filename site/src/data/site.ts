export const REPO = "https://github.com/angelraph/apodikt";
export const STATUS_DATE = "30 December 2026";
/** The subnet number on Bittensor testnet, registered at block 8,743,563. */
export const NETUID = 790;
/** Our validator's public records. */
export const VALIDATOR = "http://91.90.80.176:8090";

/** Protocol constants. They mirror apodikt/params.py, score.py and rounds.py. */
export const ROUND_BLOCKS = 150;
export const COMMIT_BLOCKS = 100;
export const REVEAL_BLOCKS = 15;
export const TASKS_PER_ROUND = 6;
export const PRICE_RISE = 0.25;
export const PRICE_CAP = 3;
export const WINDOW = 14;

export type Page = { href: string; title: string; blurb: string };

export const groups: { name: string; pages: Page[] }[] = [
  {
    name: "Learn",
    pages: [
      { href: "/start", title: "New here", blurb: "The whole idea in plain words. No crypto knowledge needed." },
      { href: "/demo", title: "Watch the demo", blurb: "The whole product in about three minutes, with voice." },
      { href: "/how-it-works", title: "How it works", blurb: "One round, from question to payment." },
      { href: "/faq", title: "FAQ", blurb: "Short answers to common questions." },
      { href: "/glossary", title: "Glossary", blurb: "Every technical word, explained simply." },
    ],
  },
  {
    name: "Explore",
    pages: [
      { href: "/check", title: "Check a contract", blurb: "Paste your code, pick a rule, get a proof or a break." },
      { href: "/hacks", title: "Real bugs", blurb: "Famous token bugs: broken, fixed and proven." },
      { href: "/explore", title: "Results", blurb: "Real contracts, real rules and what was found." },
      { href: "/verify", title: "Replay a break", blurb: "Run the evidence in your own browser." },
      { href: "/attacks", title: "Live attacks", blurb: "Two cheats attack us every round. See what they earn." },
      { href: "/test-rounds", title: "Test rounds", blurb: "An honest miner against two cheats, on a private chain." },
      { href: "/network", title: "Live network", blurb: "Bittensor blocks as they arrive." },
    ],
  },
  {
    name: "Build",
    pages: [
      { href: "/docs", title: "Get started", blurb: "Install Apodikt and check your first contract." },
      { href: "/docs/github", title: "GitHub check", blurb: "Settle your rules every time your code changes." },
      { href: "/docs/miners", title: "For miners", blurb: "Find proofs and breaks, and get paid." },
      { href: "/docs/validators", title: "For validators", blurb: "Judge answers and set weights." },
      { href: "/docs/certificates", title: "Certificates", blurb: "The format of a proof and of a break." },
      { href: "/economics", title: "Rewards", blurb: "Who gets paid, how much and why." },
      { href: "/security", title: "Security", blurb: "Known attacks, defences and limits." },
    ],
  },
];

export const more: Page[] = [
  { href: "/pitch", title: "The pitch", blurb: "Who needs this, what it could cost and the road to mainnet." },
  { href: "/compare", title: "Compare", blurb: "How this differs from tests, audits and AI reviews." },
  { href: "/roadmap", title: "Status and roadmap", blurb: "What works today and what does not yet." },
  { href: "/changelog", title: "Changelog", blurb: "What changed, day by day." },
  { href: "/about", title: "About", blurb: "Why Apodikt exists and what the name means." },
  { href: "/privacy", title: "Privacy", blurb: "What this site does with your data." },
];
