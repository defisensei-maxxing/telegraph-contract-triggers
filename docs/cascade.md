# Using these Miners in Telegraph Cascade

An outage or cyber incident hits a supplier. The first two Miners below work out what the customer's contract
does next: what is owed, what must be reported and by when, whether the customer can leave, and how much
of the loss can be recovered. That covers part of Cascade's financial consequences (4.5), enterprise
exposure (4.10) and duration scenarios (4.4 and Detonate).

They do not discover incidents and hold no contract data. Send the contract terms and the incident facts.
All figures are computed in code. The contract and cost Miners (#6893, #7040) ask a language model to mark the words that matter when their
rules cannot read a question ([how](ai-reader.md)); the model never supplies a figure or a verdict. If a deciding fact is missing they name it
instead of guessing.

| | Contract Trigger Calculator | SLA Compliance Checker |
|---|---|---|
| Registration | #6893, `sensei-contract-triggers` | #6830, `sensei-sla-check` |
| Intent | `CONTRACT_OBLIGATION_AUDIT_GENERAL` | `SLA_COMPLIANCE_GENERAL` |
| Status on 28 December 2026 | Active | Active |
| Current status | [6893](https://devnode.telegraphprotocol.com/api/miners/6893/validation) | [6830](https://devnode.telegraphprotocol.com/api/miners/6830/validation) |
| Direct endpoint | `POST https://34-153-169-35.sslip.io/contract-triggers` | `POST https://34-39-1-153.sslip.io/miner/sla-compliance` |
| Input | `{"contract": "<terms and what happened>"}` | `{"service": "...", "period": "...", "question": "<terms and what was measured>"}` |
| Main output | `verdict`, `summary`, `obligations`, `missing` | `compliant`, `uptime_pct`, `sla_target_pct`, `answer`, `missing` |

Two more Miners run beside them, both active:

- #7040 `sensei-disruption-cost`, `POST https://34-153-169-35.sslip.io/disruption-cost`: what each supplier owes for each outage length.
- #7044 `sensei-invoice-match`, `POST https://34-153-169-35.sslip.io/invoice-match`: purchase order, invoice and receipt matched line by line.

No key is needed for the direct endpoints. To get a public receipt, call it through Telegraph with
`telegraph_ask_miner` and its slug. Requests are logged, so do not send confidential contracts.

## Example: was the customer told in time?

    curl -s https://34-153-169-35.sslip.io/contract-triggers -H 'Content-Type: application/json' -d '{"contract":
      "The software supplier must notify the customer of a data breach within 24 hours of discovery. It discovered the breach at 6 pm AEDT on 12 November 2026 and gave notice at 9 am AEDT on 14 November 2026. Was notice given in time?"}'

> The incident notice was late by 15 h: it was due by 07:00 UTC on 13 November 2026 and was given at 22:00 UTC on 13 November 2026.

## Example: the three Detonate durations

The contract is invented and the outages are simulated. Credits are 10% of an AUD 120,000 monthly fee below
99.9% uptime, 25% below 99.0% and 50% below 95.0%. The customer may leave if one outage lasts longer than 72 hours.

| Outage in November 2026 | Service credit | Right to terminate |
|---|---|---|
| 24 hours | 25%, AUD 30,000 | Not arisen |
| 7 days (168 hours) | 50%, AUD 60,000 | Arisen |
| 30 days (720 hours) | 50%, AUD 60,000 | Arisen |

Ask the credit and the termination question separately, one request each.

## Showing the results honestly

- `Non-compliant` means an obligation was missed or a right was triggered. Show `summary`, not the verdict alone.
- `Unclear` is a real answer. Show `missing` as the open question.
- `confidence` is a fixed value for each type of rule. It is not a probability that an event will happen.
- A result depends on the terms sent. Do not present an invented contract as a real company's contract.
- This is a calculation, not legal advice.

## Everyday clauses (`/contract-triggers`)

It also reads payment terms and late interest, renewal notices, delay damages, purchase shortfalls, support times,
price-rise limits, warranties and other "within N days" deadlines, part deliveries, milestones, royalties and lapsed certificates.

    curl -s https://34-153-169-35.sslip.io/contract-triggers -H 'Content-Type: application/json' -d '{"contract":
      "The agreement renews automatically unless notice is given at least 60 days before the end of the term. The term ends on 31 January 2027. Notice was sent on 5 December 2026. Does it renew?"}'

> Notice was 3 days too late, so the agreement renews: it was given on 5 December 2026 and the last day was 2 December 2026.

Interest is simple. A month counts as 30 days and a year as 365, and the answer says so.

## Reliability

`GET https://34-153-169-35.sslip.io/status` shows requests, failures and response times for each service, from the server's own log.

## Known limits

- Rules are matched by pattern, so unusual wording can come back `Unclear`. Short sentences work best.
- Exclusions (cyber attack, third party, the customer's own fault, strikes, unpaid invoices, planned maintenance) remove a credit
  only when the text gives that cause as a fact. If the cause is not stated, the answer says it assumes the exclusion does not
  apply. Whether an event is force majeure, and exclusions such as "the first 4 hours", come back `Unclear`, with the amount before the exclusion.
- Business days leave out weekends only. Australian public holidays are not known.
- The contract route works out contract deadlines only. Deadlines set by Australian law are on `/cyber-reporting`, below.
- Tests: 232 written cases, 25 of them Australian supplier incidents (`python3 miner/test_triggers.py`).


## Australian cyber reporting deadlines (`/cyber-reporting`)

Works out which reports an Australian cyber incident triggers, who receives them and when they are due.
It is a direct endpoint for now. It is not yet a registered Miner, because no Telegraph intent fits it.

| Rule | Report to | Limit |
|---|---|---|
| SOCI Act, critical incident | ASD | 12 hours from awareness |
| SOCI Act, other relevant impact | ASD | 72 hours from awareness |
| Cyber Security Act 2024, ransomware payment | ASD | 72 hours from the payment |
| APRA CPS 234, para 35 | APRA | 72 hours from awareness |
| APRA CPS 230, para 41, outside tolerance | APRA | 24 hours from the disruption |
| Privacy Act, assess a suspected eligible breach | Notify OAIC and people if confirmed | 30 calendar days |

    curl -s https://34-153-169-35.sslip.io/cyber-reporting -H 'Content-Type: application/json' -d '{"question":
      "A bank became aware at 9 am AEDT on 4 December 2026 that hackers stole customer data."}'

Show `answer` first, then `missing`. In `deadlines`, `applies: null` means the text does not settle whether the rule applies.
Every rule carries its official `source`. The pages were checked on 22 December 2026.

Limits: written follow-up reports, CPS 230 para 32, CPS 234 control weaknesses, state privacy laws and contracts are not
covered. Tests: 40 invented cases (`python3 miner/test_reporting.py`). This is not legal advice.

## What a disruption costs (`/disruption-cost`)

Give the contract terms and how long the disruption lasts. Get what is owed at each length, the caps, the loss left
uncovered and whether the customer can terminate. It takes one supplier as plain text, or several as a list.

    curl -s https://34-153-169-35.sslip.io/disruption-cost -H 'Content-Type: application/json' -d '{
      "contracts": [
        {"supplier": "Cloud host", "terms": "Service credits are 10% of the AUD 120,000 monthly fee below 99.9% uptime, 25% below 99.0% and 50% below 95.0%."},
        {"supplier": "Carrier", "terms": "The carrier pays delay damages of AUD 2,000 per day, capped at AUD 30,000. The customer may terminate if a delay lasts longer than 14 days."}],
      "lasts_hours": [24, 168, 720]}'

> If the disruption lasts 24 hours: AUD 32,000 owed; 7 days: AUD 74,000 owed; 30 days: AUD 90,000 owed, and the customer can leave Carrier.

| Field | Use |
|---|---|
| `summary` | One sentence to show first |
| `providers[]` | The flat result for an app: `provider`, `by_length`, `caps`, `exclusions`, `missing` (below) |
| `totals` | For each length: `owed` by currency and `can_terminate`, a list of suppliers |
| `suppliers[].scenarios[]` | `service_credit`, `delay_damages`, `liability_cap`, `stated_loss`, `loss_not_covered`, and `lines` with the working |
| `missing` | What the terms do not say. Show it; the figure is incomplete without it |
| `assumptions`, `simulated` | Show both when the disruption is hypothetical |
| `reporting` | Regulator reports, when the text describes an Australian cyber incident |

### One entry for each provider

`providers[1]` for the carrier in the example above, with the 30-day row only:

    {"provider": "Carrier",
     "by_length": [{"hours": 720, "length": "30 days", "currency": "AUD", "amount_owed": 30000, "cap_reached": true, "can_terminate": true}],
     "caps": [{"applies_to": "delay damages", "currency": "AUD", "amount": 30000}],
     "exclusions": [], "missing": []}

- `provider` is the `supplier` you sent, unchanged up to 200 characters. Add an `id` to a contract and it comes back too.
- `amount_owed` is `null` when it cannot be worked out, and 0 when nothing is owed. `missing` says what is needed.
- `can_terminate` is `null` when the terms say nothing about it or a fact is missing.
- `caps[].applies_to` is `service credit`, `delay damages` or `total liability`. A credit cap given as a share of the fee has `percent_of_fee` instead of an amount.
- `exclusions[].status` is `applied`, `assumed not to apply` (the cause was not stated) or `needs checking`. State the cause of the
  incident in `question` to have an exclusion applied. Only the exclusion that matters most is listed for each provider.

### Calling it through Telegraph

Send `contracts` and `lasts_hours` as their own fields, or put the whole request in `contract` as JSON text. Call this Miner's own endpoint
(`"method": "POST", "endpoint": "/disruption-cost"`), because that form returns the full answer, `providers` included. The shaped form
returns only the Intent's fields. #7040 is active.

    "payload": {"contracts": [{"supplier": "Carrier", "terms": "..."}], "lasts_hours": [24, 168, 720]}

Limits: a loss is used only if the text states it, never estimated. The disruption is assumed to fall in one month.
Maintenance windows are not applied. Contract terms are what you send, so do not present invented terms as a real company's.
Tests: 62 invented cases (`python3 miner/test_impact.py`).

## Do the supplier's documents match? (`/invoice-match`)

Send the invoice, purchase order and receipt, or an invoice list and a ledger. Text, tables and JSON work.

    curl -s https://34-153-169-35.sslip.io/invoice-match -H 'Content-Type: application/json' -d '{"ledger":
      "PO: 30 drums of solvent at AUD 145. Goods receipt: 28 drums of solvent. Invoice: 30 drums of solvent at AUD 145, total AUD 4,350."}'

> The documents do not reconcile. 1 mismatch: Solvent: 30 invoiced against 28 received. Overbilled before tax: AUD 290.00.

`reconciled` is true, false or null. `discrepancies` lists each mismatch with its type and amount. A figure it cannot place is
named in `missing`, and the set is then not called reconciled. It works only from the documents sent: it cannot look one up.
Tests: 107 invented cases (`python3 miner/test_recon.py`).
