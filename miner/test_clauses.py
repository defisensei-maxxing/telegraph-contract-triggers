"""Run: python3 miner/test_clauses.py. Everyday clauses, with the expected figure worked out by hand for each."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import audit
from recon_engine import reconcile
from server import cost

N, C, P, U = "Non-compliant", "Compliant", "Partially compliant", "Unclear"
CASES = [  # question, verdict, words the answer must contain
 # paying late
 ("Payment terms are net 30. The invoice is dated 15 November 2026. It was paid on 15 December 2026. Was it late?", C, "on time"),
 ("Payment terms are net 30. The invoice is dated 15 November 2026. It was paid on 18 December 2026. Was it late?", N, "3 days late"),
 ("The customer must pay each invoice within 14 days of receipt. The invoice, dated 2 March 2026, was received on 6 March 2026 and paid on 23 March 2026.", N, "3 days late"),
 ("The customer must pay each invoice within 14 days of the invoice date. The invoice, dated 2 March 2026, was received on 6 March 2026 and paid on 16 March 2026.", C, "on time"),
 ("Invoices are due 60 days after issue and carry 8% interest per annum if late. An invoice for GBP 36,500 was issued on 1 April 2026 and paid on 30 June 2026. What interest is owed?", N, "GBP 240"),
 ("Pay within 10 business days of the invoice. Invoice dated Friday 4 December 2026, paid Monday 21 December 2026.", N, "due by 18 December 2026"),
 ("Invoices are payable within 30 days of receipt. Interest of 2% per month applies after a 5-day grace period. An invoice for USD 9,000 was received on 1 May 2026 and paid on 20 June 2026.", N, "USD 90"),
 ("Our supplier's terms are 30 days end of month. The invoice is dated 10 September 2026 and we paid on 30 October 2026. Late?", C, "due by 30 October 2026"),
 ("Net 45. Invoice dated 1 October 2026 for EUR 5,000 is still unpaid as of 30 November 2026.", N, "15 days late"),
 # renewals
 ("The contract renews automatically each year unless cancelled with 90 days' notice before expiry. It expires on 30 June 2026. We gave notice on 1 April 2026. Did we stop the renewal?", C, "does not renew"),
 ("The contract renews automatically each year unless cancelled with 90 days' notice before expiry. It expires on 30 June 2026. We gave notice on 2 April 2026. Did we stop the renewal?", N, "1 day too late"),
 ("Auto-renewal: either side may opt out by written notice at least 3 months before the end date. The term ends on 31 May 2026. Notice was given on 27 February 2026.", C, "last day was 28 February 2026"),
 ("This lease renews automatically unless the tenant gives 2 months' notice. The lease ends on 31 December 2026. When is the last day to give notice?", U, "31 October 2026"),
 # delay damages
 ("Delay damages of 1% of the contract price per full week, up to 10%. The contract price is AUD 400,000. Completion was due on 1 May 2026 and took place on 20 May 2026.", N, "AUD 8,000"),
 ("Delay damages of 1% of the contract price per week or part thereof, up to 10%. The contract price is AUD 400,000. Completion was due on 1 May 2026 and took place on 20 May 2026.", N, "AUD 12,000"),
 ("Delay damages of 1% of the contract price per week, up to 10%. The contract price is AUD 400,000. Completion was due on 1 May 2026 and took place on 20 May 2026.", U, "whether a part week counts"),
 ("The builder pays USD 2,500 for each day of delay, to a maximum of USD 40,000. Handover was due by 3 August 2026 and happened on 28 August 2026.", N, "USD 40,000"),
 ("Liquidated damages: GBP 750 per working day. Delivery due on Friday 4 December 2026, delivered on Thursday 10 December 2026.", N, "GBP 3,000"),
 ("Late delivery costs the supplier EUR 400 per day after a grace period of 5 days. The goods came 12 days late.", N, "EUR 2,800"),
 ("Late delivery costs the supplier EUR 400 per day after a grace period of 5 days. The goods came 4 days late.", C, "no delay damages"),
 ("LDs are 0.2% of the order value per day of delay. The order value is USD 85,000. The shipment is 11 days late.", N, "USD 1,870"),
 ("LDs are 0.2% of the order value per day of delay. The shipment is 11 days late.", U, "contract price"),
 # shortfalls
 ("Take-or-pay: the buyer must take at least 5,000 tonnes a year at USD 60 per tonne. It took 4,150 tonnes in 2026.", N, "USD 51,000"),
 ("Annual minimum commitment of 1,200 licences at EUR 25 each, with a shortfall fee of 40%. The client bought 1,230 licences.", C, "minimum was met"),
 # support times
 ("P2 tickets: first response within 2 hours, resolution within 8 hours. A P2 ticket was logged at 08:30, acknowledged at 10:45 and resolved at 16:10.", N, "15 minutes over"),
 ("Response within 15 minutes, fix within 2 hours. Ticket opened at 23:50, answered at 00:01 and fixed at 01:30.", C, "The SLA was met"),
 # price rises
 ("Annual price increases may not exceed CPI plus 1%. CPI was 3.1%. The fee went up from GBP 20,000 to GBP 20,900.", N, "GBP 80 over"),
 ("Annual price increases may not exceed CPI plus 1%. CPI was 3.1%. The fee went up from GBP 20,000 to GBP 20,800.", C, "allowed"),
 ("Price rises are capped at 5% a year. The supplier increased prices by 7%.", N, "limit is 5%"),
 ("Price rises are limited to inflation. The supplier raised the fee from EUR 1,000 to EUR 1,060.", U, "inflation figure"),
 # certificates and insurance
 ("The contractor must maintain a valid licence at all times. The licence expired on 5 May 2026 and was renewed on 6 May 2026.", C, "no gap"),
 ("The supplier must maintain public liability insurance of at least GBP 10 million. The policy covers GBP 5 million with an excess of GBP 10,000.", N, "GBP 5,000,000 too low"),
 # credits past a limit, and exclusions
 ("If an outage lasts longer than 2 hours, a credit of 3% of the monthly fee applies per additional hour, capped at 30%. The monthly fee is USD 12,000. The outage lasted 6 hours.", N, "USD 1,440"),
 ("If an outage lasts longer than 2 hours, a credit of 3% of the monthly fee applies per additional hour, capped at 30%. The monthly fee is USD 12,000. The outage lasted 2 hours.", C, "No "),
 ("The SLA credits 2% of the monthly fee of GBP 60,000 for each full 6 hours of downtime but excludes attacks on the customer's own systems. A cyber attack stopped the provider's data centre for 36 hours.", N, "GBP 7,200"),
 # deadlines, parts, milestones and shares
 ("The buyer must inspect goods and reject them within 10 days of delivery. Goods arrived on 3 November 2026 and were rejected on 16 November 2026.", N, "3 days late"),
 ("Data must be deleted within 30 days of termination. The contract ended on 30 September 2026 and the data was deleted on 30 October 2026.", C, "in time"),
 ("The vendor warrants the software for 12 months from acceptance. Acceptance was on 10 January 2026. A defect was reported on 5 January 2027. Is it covered?", C, "It is covered"),
 ("The vendor warrants the software for 12 months from acceptance. Acceptance was on 10 January 2026. A defect was reported on 15 January 2027. Is it covered?", N, "not covered"),
 ("Employee non-compete lasts 6 months after leaving. She left on 31 March 2026 and joined a competitor on 15 September 2026. Breach?", N, "inside the restricted period"),
 ("The contract says support must answer within 1 business day. A ticket was raised on Friday 11 December 2026 and answered on Tuesday 15 December 2026.", N, "1 day late"),
 ("The supplier must deliver 500 units by 1 November 2026. 460 units were delivered on 30 October 2026 and the remaining 40 on 6 November 2026. Compliant?", P, "40 came 5 days late"),
 ("Milestone 1 (design) is due 1 March 2026, milestone 2 (build) 1 June 2026, milestone 3 (launch) 1 September 2026. Design was delivered 27 February, build on 10 June and launch on 1 September 2026. Which were late?", P, "Build: due 1 June 2026, done 10 June 2026, 9 days late"),
 ("The franchisee must pay a royalty of 6% of gross sales, monthly. October sales were USD 82,000 and it paid USD 4,500. Is it compliant?", N, "USD 420 is still owed"),
 ("The contractor retains 5% of each payment. The contract sum is GBP 640,000. How much is retained?", C, "GBP 32,000"),
 # nothing to find
 ("The supplier must deliver good quality services. Is the supplier compliant?", U, ""),
 ("What happens if payment is late?", U, ""),
]
COST = [
 ("Delay damages are AUD 1,000 per day, capped at AUD 9,000. What would a 2 week delay cost?", N, "AUD 9,000"),
 ("Penalties: EUR 1,500 per day after the third day, capped at 10% of the EUR 120,000 order. A strike delays delivery by 8 days. What does it cost?", N, "EUR 7,500"),
 ("Our port supplier is closed for 1 week. The contract pays AUD 3,000 per working day of delay, up to AUD 25,000. What will we recover?", N, "AUD 15,000"),
 ("Delay damages USD 10,000 per week or part week. The delay is 15 days. What is owed?", N, "USD 30,000"),
 ("The port is closed for 2 weeks. What does it cost us?", U, "contract terms"),
]
RECON = [
 ("PO: 20 boxes of 12 pens at $6 per box. Received 240 pens. Invoice: 20 boxes at $6, total $120.", True, None),
 ("PO: 20 boxes of 12 pens at $6 per box. Received 228 pens. Invoice: 20 boxes at $6, total $120.", False, "19"),
 ("Invoice A-12 for $900 and invoice A-12 for $900 were both paid. PO total $900.", False, "appears twice"),
 ("PO: 50 chairs at $40, freight $75. Receipt: 50 chairs. Invoice: 50 chairs at $40, freight $75, tax 8%, total $2,241.00.", True, None),
 ("PO: 50 chairs at $40, freight $75. Receipt: 50 chairs. Invoice: 50 chairs at $40, freight $75, tax 8%, total $2,235.00.", True, None),
 ("PO: 50 chairs at $40, freight $75. Receipt: 50 chairs. Invoice: 50 chairs at $40, freight $75, tax 8%, total $2,260.00.", False, "parts add up"),
 ("| Item | Ordered | Received | Invoiced | PO price | Invoice price |\n| Bolts | 1000 | 1000 | 1000 | 0.10 | 0.12 |\n| Nuts | 500 | 450 | 500 | 0.05 | 0.05 |", False, "500 invoiced against 450"),
 ("We ordered 30 monitors at £150 each and got 30. The invoice says 30 monitors at £150, VAT at 20%, total £5,400. Does it match?", True, None),
 ("Invoice 501 is $1,000. A credit note of $150 was issued. We paid $850. Is it settled?", True, None),
 ("Invoice 501 is $1,000. A credit note of $150 was issued. We paid $900. Is it settled?", False, "$900.00"),
]
bad = 0
for run, cases in ((audit, CASES), (cost, COST)):
    for q, v, w in cases:
        r = run(q); s = r.get("answer") or r["summary"]
        if r["verdict"] != v or w not in s: bad += 1; print("FAIL", q, "\n  want", v, "|", w, "\n  got ", r["verdict"], "|", s[:400])
for q, v, w in RECON:
    r = reconcile(q)
    if r["reconciled"] is not v or w and w not in r["discrepancy"]: bad += 1; print("FAIL", q, "\n  want", v, "|", w, "\n  got ", r["reconciled"], "|", r["explanation"][:400])
n = len(CASES) + len(COST) + len(RECON); print(f"{n - bad}/{n} passed"); sys.exit(bool(bad))
