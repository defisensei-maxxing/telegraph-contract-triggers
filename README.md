# Ten Miners for when something goes wrong

> Designed, tested and run by Sensei (@defisensei7), built with AI coding assistance.

A supplier goes down, an invoice looks wrong, a parcel is late. These Telegraph Miners work out what you are owed,
what you must do and by when. They were built for Telegraph Hackathon Season II Part 2 and are active on Telegraph's testnet.

- **Try all ten in a browser:** https://34-153-169-35.sslip.io/#ask
- **See the Cascade story:** [Knock-on](https://34-153-169-35.sslip.io/) replays the December 2026 Woolworths cyber attack on a map, then prices an outage under your own contract
- **Watch the demo (2:15):** https://x.com/defisensei7/status/2137581452967481363
- **Check the paid Telegraph calls:** [receipts and results](evidence/mcp/README.md)

Dates and amounts are computed in code. For six Miners (#6893, #7040, #7044, #7069, #7070, #7071), a question the rules cannot read, or answer without using every figure, goes to a
language model, which marks the words that matter. Code checks those words against the question and works out the answer
([how it works](docs/ai-reader.md)). The other four use no language model. If a deciding fact is missing, the answer is
`Unclear` and names that fact.

## The Miners

| Miner | It answers | Route | Intent |
| --- | --- | --- | --- |
| #7040 `sensei-disruption-cost` | What does an outage cost, and when can we leave? | `/disruption-cost` | `CONTRACT_OBLIGATION_AUDIT_GENERAL` |
| #6893 `sensei-contract-triggers` | What does the contract now give each side? | `/contract-triggers` | `CONTRACT_OBLIGATION_AUDIT_GENERAL` |
| #7044 `sensei-invoice-match` | Does this invoice match the order and delivery? | `/invoice-match` | `INVOICE_LEDGER_RECONCILE_GENERAL` |
| #6830 `sensei-sla-check` | Was the service level met? | [separate server](https://34-39-1-153.sslip.io/miner/health) | `SLA_COMPLIANCE_GENERAL` |
| #7069 `sensei-return-policy` | Can this still go back, by when, at what fee? | `/return-policy` | `RETURN_POLICY_VERIFY_GENERAL` |
| #7070 `sensei-delivery-window` | When was it due, and was it late? | `/delivery-window` | `DELIVERY_WINDOW_VERIFY_GENERAL` |
| #7071 `sensei-fare-rules` | Is this air ticket refundable, and what does a change cost? | `/fare-rules` | `FARE_RULE_VERIFY_GENERAL` |
| #7074 `sensei-server-uptime` | Is this site up right now, and if not, why? | `/server-uptime` | `SERVER_UPTIME_MONITOR_GENERAL` |
| #7072 `sensei-email-security` | Can this domain be faked in email? | `/email-security` | `EMAIL_SECURITY_GENERAL` |
| #7073 `sensei-cve-lookup` | How serious is this flaw, and is it being exploited? | `/cve-lookup` | `CVE_LOOKUP_CVSS` |

Inputs, outputs and limits: [docs/cascade.md](docs/cascade.md) for the contract, cost, invoice and SLA Miners,
[docs/more-miners.md](docs/more-miners.md) for the other six.

## Run it

    MORE_MINERS=1 python3 miner/server.py &
    curl -s localhost:8090/disruption-cost -H 'Content-Type: application/json' -d '{"question":
      "Our cloud provider pays a 5% credit for every hour of downtime up to 50% of the monthly fee of $2,000. What do we get if it is down for 6 hours?"}'

> If the disruption lasts 6 hours: USD 600 owed.

Python 3 standard library only. `deploy/setup.sh <commit>` serves it over HTTPS on an Ubuntu VM.

## Tests

    for t in triggers clauses recon impact checks forms questions reporting page; do python3 miner/test_$t.py; done

| File | Cases | What they cover |
| --- | --- | --- |
| `test_triggers.py` | 232 | Outages, notice deadlines, termination, liability caps |
| `test_clauses.py` | 82 | Everyday clauses, delay costs, invoices |
| `test_recon.py` | 107 | Orders, receipts, invoices, ledgers |
| `test_impact.py` | 81 | Cost by length of outage, several contracts at once |
| `test_checks.py` | 178 | The six everyday checks; live ones use stand-ins for the network |
| `test_forms.py` | 126 | Common invoice and statement layouts |
| `test_questions.py` | 310 | Everyday questions in people's own words, for six Miners |
| `test_reporting.py`, `test_page.py` | | Regulator deadlines, and the Knock-on page |

The rules are pattern-based, so new wording can still miss. The questions in `test_questions.py` were written before
their answers were seen, then every miss was fixed, which is why the file passes now. First-try results are lower: on the
last unseen set, 28 December 2026, 19 of 52 casual questions to six Miners were right first time, 26 came back as `Unclear` or
incomplete and 7 were wrong.

`miner/frames.py` is a second reader. It answers only when every figure in the question has a part to play, and it takes over
when the main engine has no answer or the two disagree. `miner/plain.py` tidies typos and short forms first.

Business-day counts leave out weekends, not public holidays.

## Used by other builders

Rita's AdversarialEval and Anthony's Countersign call #7040. Both agreed to be named, and their receipts are in
[docs/entries/miner_7040.json](docs/entries/miner_7040.json). The Knock-on page also shows answers from three
other builders' Miners, with their agreement.

## Reused work

- `miner/engine.py` comes from the author's Part 1 Miner
  ([telegraph-coa-evaluator](https://github.com/defisensei-maxxing/telegraph-coa-evaluator), Miner #6351).
  It handles delivery, payment and renewal clauses when no trigger clause is found.
- `miner/sla_engine.py` comes from the author's Part 2 SLA Miner (#6830) and reads uptime and clock times.
- Everything else in `miner/` is new for Part 2.

## Data

The server logs each request's time, hash, verdict and first 4,000 characters. A request sent with the header
`X-Keep-Text: no`, as the page does, is logged without its words. Do not send confidential contracts.
A contract question the rules cannot read is also sent to Google's Gemini model, through a paid Google Cloud account.

## Licence

MIT, see [LICENSE](LICENSE).
