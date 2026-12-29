# Six everyday checks

The server serves these routes when it is started with `MORE_MINERS=1`, which `deploy/setup.sh` does.

Each is its own Miner with its own engine and Intent, on the same server. All take `POST` with `{"question": "..."}`
or `GET ?question=...`, need no key, and return `verdict`, `answer`, `confidence` and `missing`. The first three ask a
language model to mark the words that matter when their rules cannot read a question or skip a figure in it ([how](ai-reader.md)); the other three use none.
Requests are logged, so send example data only.

| Route | Intent | It answers | What it relies on |
| --- | --- | --- | --- |
| `/return-policy` | `RETURN_POLICY_VERIFY_GENERAL` | Can this still go back, by when, at what fee? | The policy in the request, or 22 shops' and services' published pages |
| `/delivery-window` | `DELIVERY_WINDOW_VERIFY_GENERAL` | When was it due, and was it late? | The promise in the request, or carriers' published times |
| `/fare-rules` | `FARE_RULE_VERIFY_GENERAL` | Is this air ticket refundable, and what does a change cost? | The rules in the request, 15 published fares, US refund rules, UK and EU delay compensation |
| `/server-uptime` | `SERVER_UPTIME_MONITOR_GENERAL` | Is this site up right now, and if not, why? | Three live requests from London |
| `/email-security` | `EMAIL_SECURITY_GENERAL` | Can this domain be spoofed? Did this DNS lookup succeed? | Live MX, SPF, DKIM and DMARC records |
| `/cve-lookup` | `CVE_LOOKUP_CVSS` | How serious is this CVE, and is it being exploited? | NVD, the CVE Program, CISA's exploited list, EPSS |

## Try them

    H=https://34-153-169-35.sslip.io
    curl -sG $H/return-policy --data-urlencode "question=I bought a TV at Walmart on 2 October 2026. Can I still return it?"
    curl -sG $H/delivery-window --data-urlencode "question=Delivery within 3 business days. Dispatched Friday 4 December 2026, delivered 10 December 2026."
    curl -sG $H/fare-rules --data-urlencode "question=Change fee EUR 50 plus fare difference. My ticket cost EUR 180. The new flight costs EUR 210. Total?"
    curl -sG $H/server-uptime --data-urlencode "question=Is https://github.com up?"
    curl -sG $H/email-security --data-urlencode "question=Is google.com protected against email spoofing?"
    curl -sG $H/cve-lookup --data-urlencode "question=How serious is CVE-2021-44228?"

## Limits

- **Published policies are copies.** Each one carries its page and the date it was read (some are from late October 2026).
  Shops, services and fares that are not held get `Unclear`, unless the request quotes the rules. Amazon has only its
  holiday window, because its ordinary one is set per item.
- **Business days leave out weekends, not public holidays.** The delivery check does not track parcels.
- **Fare rules are not live fares or bookings.** The US refund rules are applied to US flights and to airlines selling them.
  UK and EU compensation is worked out from the cities named and the hours late; other countries' passenger rights are not covered.
- **Uptime is one moment from one place.** Only public addresses on ports 80 and 443 are checked, and redirects are reported, not followed.
- **DKIM selectors cannot be listed.** Common ones are tried, so "no key found" does not prove there is none.
- **Only CVSS v3 is given as the score.** If a CVE has only a v2 or v4 score, the score field is empty and the text says so.

Tests: `python3 miner/test_checks.py`, 178 written cases. The three live checks are tested with stand-ins for the network.
Everyday questions for three of them, and for the contract, cost and invoice Miners: `python3 miner/test_questions.py`.
