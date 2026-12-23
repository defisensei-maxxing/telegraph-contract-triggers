# Sensei Contract Trigger Calculator

A Telegraph Miner for `CONTRACT_OBLIGATION_AUDIT_GENERAL`, built for Telegraph Hackathon Season II Part 2.
It answers one question: something went wrong, so what does the contract now give each side?

| It works out | Example result |
| --- | --- |
| Service credits: tiers, steps, per-hour rates, allowances and caps | "owes a 12% service credit, which is EUR 2,400" |
| Credit claim, incident and force majeure notice deadlines, in hours, days or business days and across time zones | "late by 1 h: it was due by 08:00 UTC on 9 August 2026" |
| Termination rights: repeated SLA misses, long outages, cure periods, notice periods | "the longest run below 99% is 1 month and the clause needs 2 in a row" |
| Liability caps and their exceptions | "At most USD 600,000 can be recovered" |
| Late payment and interest, renewal notices | "Notice was 3 days too late, so the agreement renews" |
| Delay damages by the day, week or part week, with free periods and caps | "3 x USD 10,000 = USD 30,000" |
| Purchase shortfalls, price-rise limits, support times, warranties, milestones, lapsed certificates | "The rise is 3% and the limit is 2.4%" |

Dates and amounts are computed in code, with no language model. If a deciding fact is missing, the
answer is `Unclear` and names that fact.

## Try it

    python3 miner/server.py &
    curl -s localhost:8090/contract-triggers -H 'Content-Type: application/json' -d '{"contract":
      "Vendor must report data breaches within 24 hours of discovery. The breach was discovered on 8 August 2026 at 6 pm AEST and the report arrived at 9 am UTC on 9 August 2026."}'

Python 3 standard library only. `deploy/setup.sh <commit>` serves it over HTTPS on an Ubuntu VM.

## Tests

    python3 miner/test_triggers.py    # 232 cases
    python3 miner/test_clauses.py     # 62 cases: everyday clauses, delay costs and invoices

All are written cases. The rules are pattern-based, so unusual wording can still come back as `Unclear`.
Public holidays are not known: business-day counts only leave out weekends.

## Use it in Cascade

Inputs, outputs, examples and limits for other builders: [docs/cascade.md](docs/cascade.md).

## Other Miners on this server

Cyber reporting deadlines, disruption cost and invoice matching are described in [docs/cascade.md](docs/cascade.md).
Return policy, delivery windows, airline fare rules, server uptime, email security and CVE lookup are in
[docs/more-miners.md](docs/more-miners.md), built but not switched on yet.

## Reused work

- `miner/engine.py` comes from the author's Part 1 Miner
  ([telegraph-coa-evaluator](https://github.com/defisensei-maxxing/telegraph-coa-evaluator), Miner #6351).
  It handles delivery, payment and renewal clauses when no trigger clause is found.
- `miner/sla_engine.py` comes from the author's Part 2 SLA Miner (#6830) and reads uptime and clock times.
- New here: `miner/trigger_engine.py`, `miner/clause_engine.py`, its tests and this server.

## Data

The server logs each request's time, hash, verdict and first 4,000 characters. Do not send confidential contracts.

## Licence

MIT, see [LICENSE](LICENSE).
