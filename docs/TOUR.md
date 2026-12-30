# A tour of Apodikt

Eight stops, about three minutes. Every picture was taken from the live site on 30 December 2026. Click one to open that page and try it. If you would rather watch, there is a [three-minute video](https://youtu.be/Rp_kqeqGemo).

## 1. The idea in one screen

<a href="https://apodikt.vercel.app"><img src="images/tour-home.webp" alt="Home page: Prove it, or break it"></a>

The card on the right is not an illustration. It is a real token bug, settled by our miner on testnet. The three tabs show it broken, fixed and proven.

## 2. New to this? Start with a vending machine

<a href="https://apodikt.vercel.app/start"><img src="images/tour-start.webp" alt="A plain introduction that uses a vending machine"></a>

A machine with one rule: nobody gets a drink without paying. You break it with three buttons, fix it, and watch the page check every situation it can be in. No crypto knowledge needed.

## 3. Bring a contract

<a href="https://apodikt.vercel.app/check"><img src="images/tour-check.webp" alt="The page where you paste a contract"></a>

Paste your code, or pick one of the examples. Apodikt reads it and suggests rules in plain words, such as "tokens never appear from nowhere". You can also write your own.

## 4. The answer: broken

<a href="https://apodikt.vercel.app/r/3"><img src="images/tour-broken.webp" alt="A broken rule, with the two transactions that break it"></a>

You get the exact transactions, in order. Press the button and your own browser runs them on an Ethereum machine. Switch one off and run it again to see which step does the damage. On the right is when the answer was sealed on Bittensor.

## 5. The answer: proven

<a href="https://apodikt.vercel.app/r/2"><img src="images/tour-proven.webp" alt="A proven rule, with what the proof covers"></a>

The same token after a small fix. The page explains why nobody can break the rule, and you can read the proof itself. It also says what the proof does not cover.

## 6. Real contracts

<a href="https://apodikt.vercel.app/explore"><img src="images/tour-explore.webp" alt="Results for contracts published on Ethereum"></a>

Rules about contracts published on Ethereum mainnet, including the ones nobody has settled yet. "Free tools failed on this" means the easy way was tried first.

## 7. The subnet, live

<a href="https://apodikt.vercel.app/network"><img src="images/tour-network.webp" alt="The live round clock and our latest rounds"></a>

The red line moves with the testnet block. Below it are the latest rounds, including the quiet ones where nobody found an answer.

## 8. Cheats, in the open

<a href="https://apodikt.vercel.app/attacks"><img src="images/tour-attacks.webp" alt="What the honest miner and two cheats have earned"></a>

One of our miners copies answers. Another makes them up. Both play in every round, and this page shows what it has earned them.

## Where to go next

- [Three famous bugs](https://apodikt.vercel.app/hacks), broken and then proven fixed
- [Every settled rule, with its certificate](../evidence/testnet-790/README.md)
- [How it all fits together](../README.md#how-it-works)
- [Mine on the subnet](https://apodikt.vercel.app/docs/miners)
