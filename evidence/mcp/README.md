# Telegraph MCP evidence

**Who asked:** we did, from our own wallet, to test our work. This is not outside demand.

**Objective:** after a cloud outage, find what the contract gives the customer: the credit, whether the
claim and the incident notice were in time, whether the customer can terminate, and how much is recoverable.
We wanted to know whether Miners already on the network answer this, before relying on them.

**Method:** the official MCP server (`@telegraphprotocol/telegraph-protocol-mcp` 2.4.4) over stdio, paid from
testnet escrow. `run.mjs` sends the calls in `day1-calls.json`. Every answered call has a public receipt,
linked below and copied in full in `day1-signals.json`. The run cost 0.10 test USDC.

## Day 1: 22 December 2026, 11:03 to 11:05 UTC

16 calls: 1 balance check, 2 Miner searches, 12 answered questions, 1 refused question.

| Question | Correct answer | `contract-obligation-auditor` (ranked first that day) | `sensei-contract-audit` (our earlier Miner) |
|---|---|---|---|
| Credit for 3 hours down | 10%, USD 1,800 | Opens with USD 1,080, then works out USD 1,800 [0xaea85308](https://devnode.telegraphprotocol.com/engine/v1/signal/0xaea8530883147b9de44557af519681071bd3677ef39808b22a91b84d6dce18fc) | Breach found, but read the outage as 30 minutes; no credit [0x058a80df](https://devnode.telegraphprotocol.com/engine/v1/signal/0x058a80df3c47bca812cd36aa12c84c39e0da16db6d3f439fa74e251c545f8311) |
| Claim within 10 business days of 24 Nov, sent 10 Dec | Late by 2 days, due 8 Dec | Late, but gives 7 Dec as the due date [0x6f885f79](https://devnode.telegraphprotocol.com/engine/v1/signal/0x6f885f79863e587691f8ecc8b394f01033947219b6e1e1885dea0f99e1efbd4e) | Unclear [0xb1c2518c](https://devnode.telegraphprotocol.com/engine/v1/signal/0xb1c2518c72b7cc0415c83575b585df59f23174736b27478fbb82894ebe427d38) |
| Report within 24 hours of 6 pm AEDT, 12 Nov; sent 9 am UTC, 13 Nov | Late by 2 hours, due 07:00 UTC | Late, but by 4 hours, from a wrong time conversion [0x9eaf4079](https://devnode.telegraphprotocol.com/engine/v1/signal/0x9eaf407929c3b390738dc30d164e2f3cfbbf6b8c6b4196b261a3f8ab5c31fbb7) | Unclear [0xf072cbb6](https://devnode.telegraphprotocol.com/engine/v1/signal/0xf072cbb612727dfe945e62516c498e12075271be540e7e02b53671266ef4aa54) |
| Terminate after two consecutive months under 99.5% | Yes, October and November | Yes [0x1ad26202](https://devnode.telegraphprotocol.com/engine/v1/signal/0x1ad26202975a6e2deb588fdf97b92976509b9d41ef65572d943a3e8a2c5d615e) | Unclear [0x8df056e1](https://devnode.telegraphprotocol.com/engine/v1/signal/0x8df056e19255c6f451d326e8af95113144ae1667156e32a835d14978df355ded) |
| Recover USD 310,000 under a cap of 125% of annual fees | USD 270,000 | USD 270,000 [0xfbaa2890](https://devnode.telegraphprotocol.com/engine/v1/signal/0xfbaa28901f78b67c9c619f8c444612e2aff4806b8baba84e8a03f223523dea5d) | Unclear [0x1d062fdc](https://devnode.telegraphprotocol.com/engine/v1/signal/0x1d062fdc5d8b66188f5d61fbbcc42082318b99d3dd0f5b7c50c199d5d65e3727) |

What we learned and did about it:

1. Our earlier Miner could not answer any of the five. That is the gap `sensei-contract-triggers` (#6893) fills.
   Run directly, its engine gives the correct answer to all five. It was still waiting for Telegraph's
   validation on this date, so it is not in this run. We wrote these questions while building it, so
   they show the gap and are not an independent test.
2. The first-ranked Miner reached the right verdict each time, but two of its five answers had a wrong date
   or time and one contradicted itself. Deadlines and amounts should be computed in code.
3. Two plain `telegraph_ask` questions ([0xf2779c69](https://devnode.telegraphprotocol.com/engine/v1/signal/0xf2779c69862b00ed9988103343c78443c894b26f99b9c72fd6407980758ab26c), [0xb01202ac](https://devnode.telegraphprotocol.com/engine/v1/signal/0xb01202ac7c0e011c582959098db04532867e119dbf5c3c65c7e4b8a93b9965f1)) were answered correctly, but the receipts
   name no Miner. To use a specific Miner, call `telegraph_ask_miner`.
4. The SLA question to `sla-uptime-auditor` was refused with `service is required (string)`. SLA questions
   must name the service. The next run does.

Business days here are Monday to Friday with no public holidays.

## Day 2: 23 December 2026, 12:52 to 12:53 UTC

`sensei-sla-check` (#6830) became active this morning, so it could be asked through Telegraph for the first time.
Two questions went to it and to `sla-uptime-auditor`: 4 answers, 0.04 test USDC. Receipts are in `day2-signals.json`.

| Question | Correct answer | `sensei-sla-check` (ours) | `sla-uptime-auditor` |
|---|---|---|---|
| 99.9% target, 70 minutes down in November, 30 of them excluded maintenance | Met, 99.9074% | Met, 99.907407% [0x40ef1fc2](https://devnode.telegraphprotocol.com/engine/v1/signal/0x40ef1fc2fbd7b55a7f5e1379db70d75d4e554012ebbb7ddc74594cebe5d0cb53) | Met, but gives 99.925% [0xa0a25ba5](https://devnode.telegraphprotocol.com/engine/v1/signal/0xa0a25ba5be87838a89a68b6025eb2daabb2ad8bd09a16083d85175211213e488) |
| 99.95% target, 20 minutes down in October | Met, 99.9552% | Met, 99.955197% [0x7818a2ae](https://devnode.telegraphprotocol.com/engine/v1/signal/0x7818a2ae24acceda66a4e6f4f638c2de7410ef2da75d92d5b006bb15528a4371) | Met, 99.9552% [0x9be7aa30](https://devnode.telegraphprotocol.com/engine/v1/signal/0x9be7aa30dd837be3d7762c9e8ed7e5ffeff859069257dac0fd8452b906494119) |

The written answers differ more than the fields do. Both answers from `sla-uptime-auditor` open with "The SLA was breached",
although its `compliant` field is true and the SLA was met both times. An app that shows the text would tell the customer the
opposite of the result. Ours states the same result in the text and in the field.

A third question, on response and resolution times, was refused for both Miners before it reached them:
`period is required (string)`. Sending `service`, `period` and `question` as params was refused too, because
this Intent takes only `service` and `period`. So an SLA question sent this way must name the service and the
month in its own wording. We wrote the questions, so this is a check of our own work and not an independent test.

The contract trigger Miner (#6893) was still queued, so its questions in `day2-calls.json` wait for a later run.

## Run it again

`TELEGRAPH_PRIVATE_KEY=<testnet key with escrow> node run.mjs day1-calls.json results.json`
