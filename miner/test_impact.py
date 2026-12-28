"""Disruption-cost cases, all invented, with amounts worked out by hand."""
import json
from impact_engine import impact
from server import unpack, cost
bad = n = 0
FEE = "Service credits are 10% of the AUD 120,000 monthly fee below 99.9% uptime, 25% below 99.0% and 50% below 95.0%. "
OUT = "The customer may terminate if an outage lasts longer than 72 hours. "
def t(q, owed=None, leave=None, miss=None, none=False, **k):
    """owed: amount for each length in order; leave: whether the customer can terminate at each length."""
    global bad, n
    n += 1; r = impact(q, **k)
    if none: ok = r is None
    else:
        ok = r is not None
        if ok and owed is not None: ok = [sum(o["amount"] for o in x["owed"]) if x["owed"] else None for x in r["totals"]] == owed
        if ok and leave is not None: ok = [bool(x["can_terminate"]) for x in r["totals"]] == leave
        if ok and miss: ok = any(miss in m for m in r["missing"])
        if ok and not miss: ok = not r["missing"]
    if not ok: bad += 1; print("FAIL", q[-150:], "\n  want", owed, leave, miss, "\n  got ", r and (r["verdict"], r["summary"], r["missing"]))
DAY = "Fee AUD 50,000 a month. Credit of 2% of the monthly fee per full day. "
HIT = "A cyber attack on the supplier caused the disruption. What does the disruption cost?"
t(HIT, [5000, 25000], [False, True], contracts=[{"supplier": "X", "terms": "Monthly fee AUD 100,000. If the supplier cannot deliver, it pays a credit of 5% of the monthly fee for each full 24 hours, capped at 25% of the monthly fee. The customer may terminate if a disruption lasts longer than 72 hours. The supplier is not liable for lost profits."}], lasts=[24, 168])
for clause, owed in (("The supplier is not liable for cyber incidents.", 0), ("The supplier shall not be liable for any disruption caused by a cyber attack.", 0), ("The supplier is not responsible for events beyond its reasonable control.", 10000),
                     ("The supplier is not liable for lost profits.", 10000), ("The supplier is responsible for cyber incidents.", 10000)):
    t(HIT, [owed], contracts=[{"supplier": "X", "terms": DAY + clause}], lasts=[240])
t(FEE + OUT + "What is owed if the outage lasts 24 hours, 7 days or 30 days?", [30000, 60000, 60000], [False, True, True])
t(FEE + "Credits are capped at AUD 50,000 per month. " + OUT + "What is owed if the outage lasts 24 hours, 7 days or 30 days?", [30000, 50000, 50000], [False, True, True])
t(FEE + "How much is owed for a 30 minute outage?", none=True)
t(FEE + "What is the exposure if the service is down for 3 hours?", [12000])
t(FEE + "What would a 72-hour outage cost? " + OUT, [60000], [False])
t(FEE + "The liability cap is AUD 40,000. What is our exposure to a 7 day outage?", [40000])
t(FEE + "What is owed if the outage lasts 40 days?", [None], miss="splits across months")
t(FEE + "What is owed if the outage lasts 31 days in January 2027?", [60000])
t("The fee is USD 10,000 per month. Service credits are 5% of the monthly fee for each full hour of downtime, capped at 100% of the monthly fee. What does a 6 hour outage cost?", [3000])
t("The fee is USD 10,000 per month. Service credits are 5% of the monthly fee for each full hour of downtime, capped at 100% of the monthly fee. What does a 2 day outage cost?", [10000])
t("Service credits are 10% of the monthly fee below 99.9% uptime. How much is owed after a 24 hour outage?", miss="fee")
D = "The carrier pays delay damages of AUD 2,000 per day"
t(D + ", up to 10% of the AUD 300,000 contract price. What would a 7-day or 30-day port closure cost?", [14000, 30000])
t(D + ", capped at AUD 12,000. What would a 7 day delay cost?", [12000])
t(D + ". What is owed if the disruption lasts 36 hours?", [None], miss="part day")
t("The carrier pays delay damages of AUD 2,000 per full day. What is owed if the disruption lasts 36 hours?", [2000])
t("The carrier pays delay damages of AUD 2,000 per started day. What is owed if the disruption lasts 36 hours?", [4000])
t("Liquidated damages are EUR 5,000 per week of delay, up to 5% of the contract price. The contract price is EUR 200,000. What would two weeks of delay cost if the disruption lasts 14 days?", [10000])
t("Liquidated damages are EUR 5,000 per week of delay, up to 5% of the contract price. What would it cost if the disruption lasts 14 days?", [None], miss="contract price")
t("The customer may terminate if a delay lasts longer than 14 days. What is the impact if the closure lasts 14 days or 15 days?", [None, None], [False, True])
t("The customer may terminate if an outage lasts 72 hours or more. What is the impact if the outage lasts 72 hours?", [None], [True])
t("A supplier went offline for 3 days. How much does it cost?", [], miss="contract terms")
t("The supplier must notify the customer within 24 hours of a breach. It discovered the breach on 1 November 2026 and gave notice on 5 November 2026. Was notice given in time?", none=True)
t("Extract every deliverable and payment milestone from this contract: deliver 500 units by 1 May 2026; pay within 30 days.", none=True)
t("Hosting agreement: monthly charges of A$80,000. If availability drops under 99.5% the client gets 15% back; under 97% it gets 40% back. Total credits in a month can't exceed A$20,000. Suppose AWS Sydney is down for a week. What are we owed and can we walk away? Either party may terminate if services are unavailable for more than 5 consecutive days.", [20000], [True])
t("Port of Melbourne closes for 30 days. The shipping line owes liquidated damages of USD 10,000 per day of delay after a grace period of 3 days, capped at USD 200,000. How much is owed?", [200000])
t("The SLA guarantees 99.9% uptime. Each hour of downtime earns a credit of AUD 500. How much would a 24-hour outage and a 7-day outage be worth?", [12000, 84000])
t("Supplier fee AUD 60,000 a year. Credits are 20% of the monthly fee if uptime is below 99%. What is owed if the outage lasts 2 days?", [1000])
t("Force majeure events do not give rise to credits. The monthly fee is AUD 10,000 and a 10% credit applies below 99.9% uptime. A bushfire knocks the service out for 24 hours. What is owed?", [1000], miss="force majeure")
t("Our revenue loss is AUD 1 million per day. The contract excludes all liability for loss of revenue. Liability is capped at AUD 500,000. What is our exposure if the outage lasts 7 days?", [None], miss="contract terms")
t("The customer may terminate on 30 days' notice. What does an outage of 24 hours cost? Credits are 5% of the AUD 1,000 monthly fee below 99% uptime.", [50], [False])
t("Payment is due within 30 days of invoice. Late payment interest is 2% per month. An invoice of AUD 10,000 was paid 45 days late. How much is owed?", none=True)
Q = "Credits are 10% of the AUD 20,000 monthly fee below 99.9% uptime"
t(Q + ". Credits do not apply to cyber attacks. What are we owed if a cyber attack takes it down for 24 hours?", [0])
t(Q + ", except where the outage results from a cyber attack. What are we owed if a cyber attack takes it down for 24 hours?", [0])
t(Q + ". Credits do not apply to cyber attacks. What are we owed if it is down for 24 hours?", [2000])
t(Q + ". The first 4 hours of any outage are excluded. What are we owed if it is down for 24 hours?", [2000], miss="exclusion")
t("Delay damages are AUD 1,000 per day. No delay damages are payable for delays caused by strikes. What is owed if a strike delays delivery by 5 days?", [0])
t("What happens if the courier is out for 3 days? The courier pays AUD 1,500 for each day of delay, up to AUD 4,000 in total.", [4000])
C = [{"supplier": "Cloud host", "terms": FEE}, {"supplier": "Carrier", "terms": D + ", capped at AUD 30,000. The customer may terminate if a delay lasts longer than 14 days."}]
t("What do we recover?", [32000, 74000, 90000], [False, False, True], contracts=C, lasts=[24, 168, 720])
t("What do we recover?", [30000], miss="Carrier: the contract terms", contracts=[C[0], {"supplier": "Carrier", "terms": "It is a freight company."}], lasts=[24])
r = impact(FEE + "We lose AUD 15,000 an hour. Credits are the sole remedy. What is our exposure if the outage lasts 24 hours?"); n += 1
if r["suppliers"][0]["scenarios"][0].get("loss_not_covered", {}).get("amount") != 330000: bad += 1; print("FAIL loss", r)
r = impact("A bank was hit by ransomware and became aware at 9 am AEDT on 4 December 2026. Customer data was stolen. " + FEE + "What would a 24-hour outage cost?"); n += 1
if "9 am" in str(r) and not any(d.get("due") == "2026-12-06T22:00:00Z" for d in r.get("reporting", {}).get("deadlines", [])): bad += 1; print("FAIL reporting", r.get("reporting"))
t("Delay damages are 1,000 GBP per day up to 10% of the contract price of GBP 50,000. What is owed if delivery is delayed by 1 day or 30 days?", [1000, 5000])
t("The carrier pays 2,000 AUD for every day of delay, up to 30,000 AUD in total. What is owed if the disruption lasts 24 hours or 30 days?", [2000, 30000])
t("The monthly fee is 20,000 AUD. Credits are 10% below 99.9% uptime. What is owed if the outage lasts 24 hours?", [2000])
# the flat result for each provider
P = [{"id": "p1", "supplier": "Cloud host", "terms": FEE + "Credits are capped at AUD 50,000 per month. Credits do not apply to cyber attacks."},
     {"supplier": "Carrier", "terms": D + ", capped at AUD 30,000. The customer may terminate if a delay lasts longer than 14 days. Liability is capped at AUD 25,000."},
     {"supplier": "SaaS", "terms": "Credits are 5% of the monthly fee below 99.9% uptime, capped at 20%."}]
# credits by 0.1% steps, delay damages by calendar day after a cure period, a cap for each incident
SKU = "The uptime SLA is 99.5% a month. Service credit: 4% of monthly fees for each 0.1% below SLA, capped at 20% of monthly fees. Delay damages: EUR 3,000 per calendar day of stoppage after a 48-hour cure period, capped at EUR 80,000 per incident. Monthly service fee: EUR 60,000."
t("What is owed?", [12000, 27000, 92000], contracts=[{"supplier": "X", "terms": SKU}], lasts=[24, 168, 720])
t("What is owed?", [27000, 92000], contracts=[{"supplier": "X", "terms": "Uptime target 99.5%. A 4% credit applies for every 0.1% below target, up to 20% of the monthly fee. For each calendar day of delay after the 48-hour cure period the supplier pays liquidated damages of EUR 3,000, not exceeding EUR 80,000. Monthly fee: EUR 60,000."}], lasts=[168, 720])
t("What is owed?", [None], miss="how the delay damages", contracts=[{"supplier": "X", "terms": "Delay damages rise in line with the table in Schedule 2, to a maximum of EUR 80,000."}], lasts=[168])
t("What is owed?", [None], miss="part step", contracts=[{"supplier": "X", "terms": "Uptime SLA: 99.5%. Service credit: 5% of monthly fees for each 0.1% below SLA, capped at 50% of monthly fees. Monthly service fee: $40,000."}], lasts=[5])
t("What is owed?", [None], miss="part day", contracts=[{"supplier": "X", "terms": "Delay damages: $2,000 per calendar day after a 24-hour cure period, capped at $60,000."}], lasts=[36])
t("What is owed?", [14000], contracts=[{"supplier": "X", "terms": "Delay damages are $2,000 per calendar day of delay. The customer may terminate after notice and a 5-day cure period."}], lasts=[168])
def p(got, want):
    global bad, n
    n += 1
    if got != want: bad += 1; print("FAIL provider\n  want", want, "\n  got ", got)
a, b, c = impact("What is owed?", P, [24, 168, 720])["providers"]
p((a["id"], a["provider"], [x["amount_owed"] for x in a["by_length"]], [x["cap_reached"] for x in a["by_length"]]), ("p1", "Cloud host", [30000, 50000, 50000], [False, True, True]))
p([(x["applies_to"], x["currency"], x["amount"]) for x in a["caps"] + b["caps"]], [("service credit", "AUD", 50000), ("delay damages", "AUD", 30000), ("total liability", "AUD", 25000)])
p([(x["cause"], x["status"]) for x in a["exclusions"]], [("a cyber attack", "assumed not to apply")])
p([(x["amount_owed"], x["can_terminate"]) for x in b["by_length"]], [(2000, False), (14000, False), (25000, True)])
p((c["by_length"][0]["amount_owed"], bool(c["missing"]), "id" in c), (None, True, False))
a = impact("A cyber attack caused the outage. What is owed?", P, [24, 168])["providers"][0]
p((a["exclusions"][0]["status"], [(x["amount_owed"], x["cap_reached"]) for x in a["by_length"]]), ("applied", [(0, False), (0, False)]))
L = [{"supplier": "Logistics", "terms": "Monthly fee is $100,000. Outage exceeds 48 hours triggers 10% monthly fee credit capped at 30%; continuous disruption over 7 days grants termination for cause unless cyber force majeure applies."}]
a = impact("What is owed?", L, [24, 168, 720])["providers"][0]
p(([x["amount_owed"] for x in a["by_length"]], [x["can_terminate"] for x in a["by_length"]], a["exclusions"][0]["status"]), ([0, 10000, 10000], [False, False, True], "assumed not to apply"))
a = impact("A cyber attack caused the outage. What is owed?", L, [720])["providers"][0]
p((a["by_length"][0]["can_terminate"], a["exclusions"][0]["status"], len(a["missing"])), (None, "needs checking", 1))
# the request as JSON inside one text field, which is how it arrives through Telegraph
J = {"contracts": P, "lasts_hours": [24, 168, 720]}
for body in (J, {"contract": json.dumps(J)}, {"question": json.dumps(J)}, {"contract": J}, {"contract": json.dumps(J, indent=2)}): p(unpack(body), J)
p(unpack({"contract": "A cyber attack caused the outage. What is owed? " + json.dumps(J)}), {"question": "A cyber attack caused the outage. What is owed?", **J})
for body in ({"contract": FEE}, {"contract": '{"contracts": ['}, {"contract": '{"note": 1}'}, {}): p(unpack(body), body)
# the wording the shared Cascade app sends from Simulate, and people describing their own situation
SIM = "FreshFreight has a disruption. It could last 24 hours, 7 days or 30 days. Contract terms supplied by the user: "
t(SIM + "Supplier pays liquidated damages of AUD 5,000 per day of delay after a grace period of 2 days, not exceeding AUD 60,000.", [0, 25000, 60000])
t(SIM + "Uptime target 99.9% per month. Credit of 10% of the monthly fee of AUD 40,000 below 99.9% and 50% below 95%.", [4000, 20000, 20000])
p([x["can_terminate"] for x in impact(SIM + "The customer may terminate if the disruption continues for more than 14 days.")["totals"]], [[], [], ["The supplier"]])
p(impact("A force majeure event may last 30 days. The event began on 1 June 2026."), None)
r = cost("I sell strawberries. What am I owed if the market shuts?"); p((r["engine"], "milestone" in r["answer"]), ("needs_terms", False))
r = cost("I sell strawberries at a roadside stand. My cold store loses power for 3 days. What do I owe?"); p((r["verdict"], "milestone" in r["summary"], len(r["missing"])), ("Unclear", False, 1))
p(cost("What happens under this contract if a milestone is missed?")["engine"], "general_answer")
print(f"{n - bad}/{n} passed")
raise SystemExit(bool(bad))
