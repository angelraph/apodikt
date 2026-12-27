# Public rounds on Bittensor testnet, subnet 790

These are the records of our first 17 rounds on the public test network, from 26 and 27 December 2026. Its coins have no value. We run the only miner and the only validator so far, so these rounds show that the protocol works in public. They do not show competition.

Together they hold 15 accepted proofs and 2 accepted breaks. In some rounds our miner found nothing, and nobody was paid for those tasks. Their share of the weight went to the burn account.

| Round | Settled | Tasks | Sealed at blocks | Accepted | Weights set in |
| --- | --- | --- | --- | --- | --- |
| 58295 | 26 December | 6 | 8744297, 8744300, 8744303 | 3 proofs | 8744377-0006 |
| 58313 | 26 December | 6 | 8746977, 8746980 | 2 proofs | 8747068-0006 |
| 58314 | 26 December | 6 | 8747111, 8747114 | 2 proofs | 8747218-0006 |
| 58315 | 26 December | 6 | 8747266, 8747271 | 2 proofs | 8747369-0007 |
| 58316 | 26 December | 6 | 8747402, 8747405 | 2 proofs | 8747517-0006 |
| 58317 | 26 December | 6 | 8747561 | 1 break | 8747668-0006 |
| 58320 | 26 December | 6 | 8748037 | 1 break | 8748117-0006 |
| 58321 | 26 December | 6 | 8748172 | 1 proof | 8748282-0008 |
| 58322 | 26 December | 6 | none | none | 8748416-0006 |
| 58338 | 27 December | 6 | none | none | 8750836-0007 |
| 58339 | 27 December | 6 | none | none | 8750966-0008 |
| 58340 | 27 December | 6 | 8751032 | 1 proof | 8751122-0008 |
| 58341 | 27 December | 6 | 8751157, 8751171 | 2 proofs | 8751271-0007 |
| 58342 | 27 December | 6 | none | none | 8751417-0006 |
| 58343 | 27 December | 6 | none | none | 8751566-0006 |
| 58344 | 27 December | 6 | none | none | 8751716-0006 |
| 58345 | 27 December | 6 | none | none | 8751866-0006 |

The gaps are rounds we missed. Up to round 58342 both programs ran on a laptop, and rounds stopped when it slept or lost its connection. From round 58343 they run on [a server that stays on](../../deploy/README.md).

- Validator: `5GW9xPaW6Hs7LXUrxjjp4ehbvruEFdcZzwcjhjW6ZamYdn7L`
- Miner: `5E9tYLKFinBbLSVun6cJkJbfQPogb1BVeDfcpzDSUYc5wzuw`

To redo every judgement and every weight from these files:

    .venv/bin/apodikt recompute evidence/testnet-790

Newer rounds are public as soon as they settle. This redoes them straight from our validator:

    .venv/bin/apodikt recompute http://91.90.80.176:8090
