# Public rounds on Bittensor testnet, subnet 790

These are the records of rounds on the public test network. Its coins have no value. We run the only miner and the only validator so far, on one machine, so these rounds show that the protocol works in public. They do not show competition.

| Round | Settled | Tasks | Sealed at blocks | Accepted | Weights set in |
| --- | --- | --- | --- | --- | --- |
| 58295 | 26 December 2026 | 6 | 8744297, 8744300, 8744303 | 3 proofs | 8744377-0006 |

The three tasks nobody settled earned nobody anything. Their half of the weight went to the burn account.

- Validator: `5GW9xPaW6Hs7LXUrxjjp4ehbvruEFdcZzwcjhjW6ZamYdn7L`
- Miner: `5E9tYLKFinBbLSVun6cJkJbfQPogb1BVeDfcpzDSUYc5wzuw`

To redo every judgement and every weight from these files:

    .venv/bin/apodikt recompute evidence/testnet-790
