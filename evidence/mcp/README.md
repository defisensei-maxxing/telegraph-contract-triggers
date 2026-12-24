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

The contract trigger Miner (#6893) was still queued on this date. Its questions were sent on day 3.

## Run it again

`TELEGRAPH_PRIVATE_KEY=<testnet key with escrow> node run.mjs day1-calls.json results.json`

## Day 3: 24 December 2026, 13:15 to 13:18 UTC

`sensei-contract-triggers` (#6893), `sensei-disruption-cost` (#7040) and `sensei-cve-lookup` (#7073) were active, so they
could be asked through Telegraph for the first time. 8 answers, 0.08 test USDC. Receipts are in `day3-signals.json`.

| Question | Correct answer | Miner | Its answer |
|---|---|---|---|
| Credit for 3 hours down | 10%, USD 1,800 | #6893 | USD 1,800 [0x4201b0db](https://devnode.telegraphprotocol.com/engine/v1/signal/0x4201b0dbf7bd01ad9c917944805d88ef1513a093e8cb1e5cd9f389f444f8b164) |
| Claim within 10 business days of 24 Nov, sent 10 Dec | Late by 2 days, due 8 Dec | #6893 | Same [0xef33b256](https://devnode.telegraphprotocol.com/engine/v1/signal/0xef33b2560128325e1eb23edd60a909aff6e3309b2af5011031f205571199d6b7) |
| Report within 24 hours of 6 pm AEDT, 12 Nov; sent 9 am UTC, 13 Nov | Late by 2 hours, due 07:00 UTC | #6893 | Same [0xbd5342e1](https://devnode.telegraphprotocol.com/engine/v1/signal/0xbd5342e1f3bf1b12d71246f4123386bfda6737bc417508761b2ac98963fe1e37) |
| Terminate after two consecutive months under 99.5% | Yes, October and November | #6893 | Yes [0x7d49dcf0](https://devnode.telegraphprotocol.com/engine/v1/signal/0x7d49dcf0ce3ab48096857216631e44a674b423e81ac018d89fd9704b4d8e5424) |
| Recover USD 310,000 under a cap of 125% of annual fees | USD 270,000 | #6893 | USD 270,000 [0x2a6f9293](https://devnode.telegraphprotocol.com/engine/v1/signal/0x2a6f9293bb0949a74bd744bc4215f5083edfe320c310bae16eb7185ae2c23cb7) |
| Credits and exit for 24 hours, 7 days or 30 days | AUD 20,000 each time; exit only after 30 days | #7040 | Same [0xbb593a79](https://devnode.telegraphprotocol.com/engine/v1/signal/0xbb593a79c79e0210cd2a56169b6bfa24084ceaf34b523c72f081df216397e720) |
| Delay damages of USD 12,000 a day after 2 days of grace, cap USD 60,000 | USD 0, 60,000 and 60,000 | #7040 | **Wrong for 24 hours**: USD 12,000, because it missed the grace period [0xfc4cbf54](https://devnode.telegraphprotocol.com/engine/v1/signal/0xfc4cbf5486c23055787157994ee3c2ac5e1fb84c0f1551f6ecabb598dcd056f2) |
| CVSS score of CVE-2023-4863 | 8.8 | #7073 | 8.8, and known to be exploited [0xb69b200b](https://devnode.telegraphprotocol.com/engine/v1/signal/0xb69b200b263ba2a7b0cd59daba75fde6aa12b25abe82b83626d1c4e7ca478ec5) |

The five questions to #6893 are the ones from day 1, so they can be compared with the two Miners asked then.

What the run changed:

1. The wrong answer above is fixed in the code, with a test for it.
2. Five calls were refused before they reached a Miner, at no cost. `CONTRACT_OBLIGATION_AUDIT_GENERAL` takes only `contract`,
   so questions for #7040 go in that field. `INVOICE_LEDGER_RECONCILE_GENERAL` needs both `invoice` and `ledger`. Our server
   read only `ledger` when both came, which lost the invoice. That is fixed too.

Both fixes went live at about 13:27 UTC, and we asked again through Telegraph (2 answers, 0.02 test USDC):

| Question | Correct answer | Miner | Its answer |
|---|---|---|---|
| The same delay damages question | USD 0, 60,000 and 60,000 | #7040 | Same [0x8229419f](https://devnode.telegraphprotocol.com/engine/v1/signal/0x8229419f4886f9cc3da143f7766a97df35fd6c388e6f17e7bfe3104c3211541e) |
| 40 desks invoiced at USD 125; 40 ordered at USD 120, 38 received | Overbilled USD 440 | #7044 | Overbilled USD 440 [0xefccc011](https://devnode.telegraphprotocol.com/engine/v1/signal/0xefccc01125416167caa8efda7d657d44b52d8efdd06b86381cd0194c50740534) |
