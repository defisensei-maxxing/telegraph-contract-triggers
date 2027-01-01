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

## Day 4: 25 December 2026, 01:54 to 02:07 UTC

A builder who uses #7040 found that it ignored a request sent as JSON inside the `contract` field. We fixed that, and the
same fault in #7044, then asked both through Telegraph. The return, delivery and uptime Miners were asked for the first time.
6 answers, 0.06 test USDC. Receipts are in `day4-signals.json`.

| Question | Correct answer | Miner | Its answer |
|---|---|---|---|
| Credits and exit for 24 hours, 7 days or 30 days, sent as JSON inside `contract` | AUD 5,000, 25,000 and 25,000; exit after 7 and 30 days | #7040 | Same [0xf9de0510](https://devnode.telegraphprotocol.com/engine/v1/signal/0xf9de05106f763add66a4243cb9af770c298bbec908ea372d38e5562ac10823df) |
| The same request in its own fields | The same | #7040 | Same [0x70201f06](https://devnode.telegraphprotocol.com/engine/v1/signal/0x70201f06c89324539b1fb67fe1d395594916e1f42ada31a499a1a98d86da54bd) |
| Invoice and order as JSON inside `ledger`: 40 desks at USD 125, ordered at USD 120 | Overbilled USD 200 | #7044 | Overbilled USD 200 [0x78d25012](https://devnode.telegraphprotocol.com/engine/v1/signal/0x78d250122c1b4344f35eaf2bdd4d26a58193562b157a07d9da11cddcdf0aed7f) |
| Is wikipedia.org up? | Up | #7074 | Up [0x43ebaa3c](https://devnode.telegraphprotocol.com/engine/v1/signal/0x43ebaa3ccbd4221c696fc6b5ef8d0bea0db9f1e179709e214a301f7774182991) |
| Last return day, 30 days from delivery on 1 December 2026 | 31 December 2026 | #7069 | Same [0x62d0b9d2](https://devnode.telegraphprotocol.com/engine/v1/signal/0x62d0b9d2e30dde95b97d09f23a81b92df420c43a50293fe0eb6cd0d0dc4b5710) |
| Latest delivery day, 3 to 5 business days from 10 December 2026 | 17 December 2026 | #7070 | Same [0x0f1d0087](https://devnode.telegraphprotocol.com/engine/v1/signal/0x0f1d008731926261d9882aad7a80e001e1b79f8fa2d001aa16d326da9cf4de5c) |

The return and delivery questions were refused in three earlier tries, at no cost. Those Intents take only `retailer`, or
`carrier` and `route`, so the facts of a case have to go to the Miner's own endpoint, as in `day4-retry-calls.json`.

### Three Miners by other builders, 10:47 UTC

We asked three Miners we did not build about the Woolworths case. 3 answers, 0.03 test USDC. The full receipts are in
`day4-partner-signals.json`.

| Question | Miner | Its answer | What we checked |
|---|---|---|---|
| Delay risk for a chilled container from Singapore to Melbourne and Sydney | #6596 countersign-maritime | Severe, 78%. Estimated waits: 3 h Singapore, 8 h Melbourne, 36 h Sydney [0xb0650bcc](https://devnode.telegraphprotocol.com/engine/v1/signal/0xb0650bccf53de5517ae852357fa9def948fe33209308f1c94837eaa4022c3776) | The Bureau of Meteorology forecast for Sydney that day had southerly winds of 35 to 50 km/h and hazardous surf. The waits come from the Miner's weather model. We could not check them against ship counts |
| Who sells to or relies on Woolworths Group | #7039 osuwon-footing | Six suppliers, and Endeavour Group relies on it. Each has a dated quote and a link [0xf81aa69a](https://devnode.telegraphprotocol.com/engine/v1/signal/0xf81aa69ac2eb6c159c32996b07460895b4f847a9d95f1497efb6649da6f6a1a8) | Our own data has the ASX notices from Inghams and Endeavour on this incident. We did not open the other five sources |
| Where shoppers' spending went | #7083 spillway | Coles estimates about AUD 360 million more supermarket sales, 8 to 22 December. No figure for Aldi or independent grocers [0x0238fb6e](https://devnode.telegraphprotocol.com/engine/v1/signal/0x0238fb6eb5e13bde584d41ac602cca58d0bfc58b15878015f4cf02e55545867e) | ABC News, 23 December, says the same |

### Evening, 19:39 UTC

#7072 passed Telegraph's check on 25 December, so we asked it for the first time. We also asked #6227, a Miner by onchaindc.
2 answers, 0.02 test USDC. The full receipts are in `day4-evening-signals.json`.

| Question | Correct answer | Miner | Its answer |
|---|---|---|---|
| Is google.com protected against email spoofing? | Yes, its DMARC policy is reject | #7072 | Yes, DMARC tells receivers to reject mail that fails [0xdf21758a](https://devnode.telegraphprotocol.com/engine/v1/signal/0xdf21758a5f1e1dc8cb9aec038aebe5d54efa96d0585e818273ac49a4735cd154) |
| CVSS v3 base score of CVE-2021-44228 | 10.0 | #6227 nightshift-cve | 10 [0xc07539a6](https://devnode.telegraphprotocol.com/engine/v1/signal/0xc07539a6b382d9bec1c00fc037ac9980198b1d853a47b1848d42f78932c82c2d) |

## Day 7: 28 December 2026, 14:40 UTC

`sensei-fare-rules` (#7071) became active on 26 December, so we asked it through Telegraph for the first time. 1 answer,
0.01 test USDC. The receipt is in `day7-signals.json`.

| Question | Correct answer | Miner | Its answer |
|---|---|---|---|
| Change fee EUR 50 plus the fare difference, from a EUR 180 ticket to a EUR 210 one | EUR 80 | #7071 | EUR 80 [0x00dfb096](https://devnode.telegraphprotocol.com/engine/v1/signal/0x00dfb0962f207b31b997fe7b10da4c86a5e12d5ece9fc86aa375cb536eb714eb) |

## Day 11: 1 January 2027, 01:27 to 01:31 UTC, with LangChain

**Client:** LangChain 1.7.1 with langchain-mcp-adapters 0.3.2. LangChain is one of the platforms on Telegraph's Integrations page.
**Server:** the official MCP server, `@telegraphprotocol/telegraph-protocol-mcp` 2.4.5, on testnet, paid from escrow.
**What it does:** an agent reads a question, calls the Miner through Telegraph MCP once, and answers from what the Miner said. The
model is gemini-3.5-flash-lite. We picked the questions and the Miner for each, from our own wallet. This is not outside demand.

10 answers, 0.10 test USDC, all ten right. A first try for #7040 was refused before payment, because the agent sent the
payload as text. We fixed that in `agent.py`. The agent, the questions and the full receipts are in [`langchain/`](langchain).

| Question | Correct answer | Miner | The agent's answer |
|---|---|---|---|
| The SLA promises 99.9% monthly uptime. In November 2026 the service was down for 50 minutes. Was the SLA met? | No. 43,200 minutes, 99.884%, below 99.9% | #6830 | According to the Sensei SLA Compliance Checker, the SLA was not met because the service achieved 99.8843% uptime in November 2026, falling short of the 99.9% target. [0x3714f269](https://devnode.telegraphprotocol.com/engine/v1/signal/0x3714f269ce8e7c9c3f7c1a5e819ba2b5c4e6e66ce27c0664b8de686a70e20f73) |
| Invoices are payable within 30 days of receipt. The invoice was received on 1 December 2026 and paid on 8 January 2027. Was it paid on time? | No, 8 days late, due 31 December 2026 | #6893 | According to Sensei Contract Trigger Calculator, the invoice was not paid on time and was 8 days late, as it was due by 31 December 2026 and paid on 8 January 2027. [0xa194f1ad](https://devnode.telegraphprotocol.com/engine/v1/signal/0xa194f1ada5a29046643e926b109ae2c7a14b87c5134672e38bd4370abb0cc2f2) |
| Our hosting SLA gives a 10% credit if uptime falls below 99.9% in a month and 25% below 99%. We pay $2,000 a month and were down 8 hours in a 30-day month. What credit are we owed? | USD 500 | #7040 | According to the Sensei Disruption Cost Calculator, you are owed a service credit of USD 500 (25% of your $2,000 monthly fee) because your uptime of 98.8889% falls below the 99% threshold. [0x6d3a0c9d](https://devnode.telegraphprotocol.com/engine/v1/signal/0x6d3a0c9da52ebd232294432b1620ee1cbd60a858fa27d0eb3491377ec854f62c) |
| We ordered 20 lamps at $15 each. The invoice bills 20 lamps at $18. What should we pay? | USD 300, not 360 | #7044 | According to Sensei Invoice Match, the documents are not reconciled because the lamps were overbilled by $60 ($18 invoiced versus $15 ordered), meaning you should pay for the ordered amount at $15 each. [0x847bc343](https://devnode.telegraphprotocol.com/engine/v1/signal/0x847bc343af1462d8d8667853eb904c085ac88887cd41f48cf2bdd557c2d5d5e0) |
| The shop allows returns within 14 days of delivery. It was delivered on 10 December 2026. Can I return it on 27 December 2026? | No, last day 24 December 2026 | #7069 | According to Sensei Return Policy Check, the last day to return the item was 24 December 2026, making a return on 27 December 2026 three days late and therefore not returnable. [0xe26d58d4](https://devnode.telegraphprotocol.com/engine/v1/signal/0xe26d58d4744b87c6ff11cdf32672369f6eaa05e7cf04393bb31e427b2e22af85) |
| Order placed Tuesday 15 December 2026, delivery promised in 2 to 3 business days. What is the latest date it should arrive? | 18 December 2026 | #7070 | According to Sensei Delivery Window Check, the latest date it should arrive is 18 December 2026, which is 3 working days from 15 December 2026. [0xbf97d5de](https://devnode.telegraphprotocol.com/engine/v1/signal/0xbf97d5defe3b8ec011739f5bca4799e3b32292befdef338522fe84837b7036ca) |
| My ticket cost $620 and cancelling costs $200 with the rest refunded. How much do I get back? | USD 420 | #7071 | According to Sensei Airline Fare Rules, you will get back $420 after the $200 cancellation charge is deducted from your $620 ticket. [0x74695820](https://devnode.telegraphprotocol.com/engine/v1/signal/0x7469582030168f8bb029a315c2c81dd2cb3592f8a25c202858c172fa7d1660c1) |
| Does github.com have a DMARC record? | Yes, p=quarantine | #7072 | Yes, github.com has the DMARC record: `"v=DMARC1; p=quarantine; sp=reject; pct=100; rua=mailto:dmarc@github.com; ruf=mailto:dmarc@github.com; fo=1"`. This information was provided by Sensei Email Security Check. [0x6692d492](https://devnode.telegraphprotocol.com/engine/v1/signal/0x6692d492eb49796b21b6924857e7afd1b35ec93181a08928ddc733700b3afb60) |
| How severe is CVE-2014-0160 and is it being exploited? | CVSS 7.5 High, on the CISA list | #7073 | CVE-2014-0160 has a High severity with a CVSS score of 7.5 and is actively known to be exploited (appearing on CISA's KEV list), with EPSS rating its 30-day exploitation probability at over 99.9%. According to Sensei CVE Lookup. [0x8f6b9a78](https://devnode.telegraphprotocol.com/engine/v1/signal/0x8f6b9a78999a17063e321aceaafc5f1d4925e7a5a7d68eecd516bf46c1218a2f) |
| Is https://github.com up right now? | Up, at the time of asking | #7074 | According to Sensei Server Uptime Check, github.com is currently up with all 3 requests answering normally with an HTTP 200 status code in 93 ms total. [0x3ecab738](https://devnode.telegraphprotocol.com/engine/v1/signal/0x3ecab738971a30b9652ff3c51b8e1384d53224718311fc346f2ab47670cabc74) |

To run it again: `pip install -r requirements.txt`, then `TELEGRAPH_PRIVATE_KEY=<testnet key with escrow> CLOUDSDK_CORE_PROJECT=<Google Cloud project> python agent.py questions.json out.json`.
