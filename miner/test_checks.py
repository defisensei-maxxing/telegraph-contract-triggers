"""Run: python3 miner/test_checks.py. Written cases for the return, delivery, fare, uptime, email and CVE checks.
The live checks are tested against recorded-style stand-ins, so this needs no network."""
import datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_engine as live
from delivery_engine import check_delivery
from fare_engine import check_fare
from returns_engine import check_return
T = dt.date(2026, 12, 23); bad = n = 0

def expect(name, got, **want):
    global bad, n; n += 1
    miss = {k: (v, got.get(k)) for k, v in want.items() if not (v(got.get(k)) if callable(v) else got.get(k) == v)}
    if miss: bad += 1; print(f"FAIL {name}\n  want/got {miss}\n  {got['answer']}")

Y, N, U = "Returnable", "Not returnable", "Unclear"
P30 = "Policy: items can be returned within 30 days of delivery. "
for q, v, by, fee in [
    (P30 + "Delivered 2 March 2026, returned 1 April 2026.", Y, "2026-04-01", None),
    (P30 + "Delivered 2 March 2026, returned 2 April 2026.", N, "2026-04-01", None),
    (P30 + "The parcel arrived on 28 November 2026. Can it still go back?", Y, "2026-12-28", None),
    (P30 + "The parcel arrived on 20 November 2026. Can it still go back?", N, "2026-12-20", None),
    ("Returns accepted up to 14 days after purchase. I bought a lamp 3 weeks ago. Can I return it?", N, None, None),
    ("Returns accepted up to 6 weeks after purchase. I bought a lamp 5 weeks ago. Can I return it?", Y, None, None),
    ("We offer a 90-day return window from the date of purchase. Customer purchased on 30 September 2026 and wants to return on 29 December 2026.", Y, "2026-12-29", None),
    ("We offer a 90-day return window from the date of purchase. Customer purchased on 30 September 2026 and wants to return on 30 December 2026.", N, "2026-12-29", None),
    ("You have 10 business days from receipt to return goods. Received on Friday 4 December 2026, returned on 18 December 2026.", Y, "2026-12-18", None),
    ("You have 10 business days from receipt to return goods. Received on Friday 4 December 2026, returned on 21 December 2026.", N, "2026-12-18", None),
    ("Returns are accepted within one month of purchase. Bought 31 January 2026, returned 28 February 2026.", Y, "2026-02-28", None),
    ("Return within 30 days. Opened items have a 20% restocking fee. Bought 10 days ago for $250 and opened.", Y, None, 50.0),
    ("Return within 30 days. Opened items have a 20% restocking fee. Bought 10 days ago for $250, still sealed.", Y, None, None),
    ("Return within 30 days with a flat USD 12.50 restocking fee. Purchased 12 days ago for $80.", Y, None, 12.5),
    ("The shop only accepts unopened items, within 30 days of purchase. I bought a game 4 days ago and opened it. Can I return it?", N, None, None),
    ("Policy: 60 day returns. Items must be unused. I used the blender twice; it was purchased 20 days ago and was used. Return?", N, None, None),
    ("Returns within 28 days. Underwear cannot be returned. I bought underwear 3 days ago. Can I return it?", N, None, None),
    ("Returns within 28 days. Underwear cannot be returned. I bought a coat 3 days ago. Can I return it?", Y, None, None),
    ("Can I return AirPods to Apple? They were delivered on 12 December 2026.", Y, "2026-12-26", None),
    ("Can I return AirPods to Apple? They were delivered on 1 December 2026.", N, "2026-12-15", None),
    ("I bought a TV at Walmart on 2 October 2026. Can I still return it?", Y, "2027-01-31", None),
    ("I bought a sofa at Home Depot 40 days ago. Can I return it?", N, None, None),
    ("I bought a drill at Home Depot 40 days ago. Can I return it?", Y, None, None),
    ("I bought opened headphones? No: I bought headphones at IKEA 300 days ago and they are unopened. Return?", Y, None, None),
    ("Zara jacket bought in store on 20 November 2026, can I return it today?", N, "2026-12-20", None),
    ("ASOS order delivered on 20 November 2026. Still returnable?", Y, "2027-01-18", None),
    ("Is an item bought 10 days ago returnable?", U, None, None),
    ("What restocking fee applies?", U, None, None)]:
    expect(q, check_return(q, T), verdict=v, return_by=by, restocking_fee=lambda x, f=fee: (x or {}).get("amount") == f)
for q, d in [("Nike return policy", 60), ("How many days do I have to return shoes to Nike?", 60), ("Best Buy return window for a phone", 14), ("Best Buy return window for a laptop", 15), ("IKEA return policy for opened items", 180), ("John Lewis returns policy", 30),
             ("What is the return window at Walmart?", 90), ("Target return policy for electronics", 30), ("retailer: Kmart", 60), ("M&S return window", 28), ("Costco return policy", None), ("Apple return window", 14), ("Uniqlo returns", 30), ("What is the uptime target?", None)]:
    expect(q, check_return(q, T), return_window_days=d)

for q, v, lo, hi, by in [
    ("USPS Ground Advantage from Denver to Miami", "Window found", 2, 5, None), ("USPS Priority Mail Express transit time", "Window found", 1, 3, None), ("UPS 2nd Day Air", "Window found", 2, 2, None),
    ("carrier: UPS Ground\nroute: Dallas, TX to Boston, MA", "Window found", 1, 5, None), ("Royal Mail Tracked 48 delivery time?", "Window found", 2, 3, None), ("Royal Mail International Standard, London to Rome", "Window found", 3, 5, None),
    ("Express Post from Brisbane to Cairns", "Window found", 1, 2, None), ("Express Post from Brisbane to Perth", "Window found", 1, 3, None), ("DHL Parcel International Standard to Toronto", "Window found", 4, 8, None), ("DHL Parcel International Standard to Tokyo", "Window found", 8, 14, None),
    ("Xpresspost from Toronto to Chicago", "Window found", 2, 3, None), ("Xpresspost from Toronto to Paris", "Window found", 4, 7, None),
    ("Delivery within 3 business days. Dispatched Friday 4 December 2026, delivered Wednesday 9 December 2026.", "On time", 1, 3, "2026-12-09"),
    ("Delivery within 3 business days. Dispatched Friday 4 December 2026, delivered Thursday 10 December 2026.", "Late", 1, 3, "2026-12-09"),
    ("Delivery takes 2 to 4 days. Shipped 1 December 2026 and arrived 5 December 2026.", "On time", 2, 4, "2026-12-05"),
    ("Delivery takes 2 to 4 days. Shipped 1 December 2026 and arrived 6 December 2026.", "Late", 2, 4, "2026-12-05"),
    ("Delivery takes 1-2 weeks. Shipped 1 December 2026. When is it due?", "Window found", 7, 14, "2026-12-15"),
    ("The supplier must deliver within 10 days of the order. Ordered 1 December 2026, delivered 11 December 2026.", "On time", 1, 10, "2026-12-11"),
    ("The parcel took 6 days and the seller promised delivery in 4 days.", "Late", 4, 4, None),
    ("Delivery was due on 3 December 2026 and it was delivered on 1 December 2026.", "On time", None, None, None),
    ("Shipped 7 December 2026 by UPS 3 Day Select. It has not arrived. Late?", "Late", 3, 3, "2026-12-10"),
    ("Appointment window 14:00-16:00. Driver arrived at 13:40.", "Early", None, None, None), ("Appointment window 14:00-16:00. Driver arrived at 16:00.", "On time", None, None, None),
    ("Appointment window 14:00-16:00. Driver arrived at 16:01.", "Late", None, None, None), ("Slot between 10am and noon. Delivered at 12:30pm.", "Late", None, None, None),
    ("Delivery slot 9 to 11am. Arrived at 10:15.", "On time", None, None, None), ("Slot 11am to 1pm. Arrived 12:59.", "On time", None, None, None),
    ("Window 08:00 to 10:00 UTC. Arrived at 11:30 CET.", "Unclear", None, None, None), ("What is my delivery slot?", "Unclear", None, None, None)]:
    expect(q, check_delivery(q, T), verdict=v, transit_days_min=lo, transit_days_max=hi, deliver_by=by)
for q, s in [("Slot 9am to 11am on 14 December 2026. Signature required.", True), ("Slot 9am to 11am. No signature needed.", False), ("Slot 9am to 11am. Does it need a signature?", None)]: expect(q, check_delivery(q, T), signature_required=s)

R, X = True, False
for q, ref, ch, back in [
    ("Delta Main Basic refundable?", X, None, None), ("American Airlines basic economy: can I get a refund?", X, None, None), ("Southwest Choice Preferred refundable?", R, 0, None), ("Virgin Australia Flex to Fiji refundable?", R, 0, None), ("easyJet standard fare refundable?", X, None, None),
    ("The ticket is non-refundable. Changes cost USD 200.", X, 200.0, None), ("This fare is fully refundable and changes are free. The fare was USD 350. How much is refunded if cancelled?", R, 0, 350.0),
    ("Refundable with a cancellation fee of EUR 60. The fare was EUR 240. What is refunded on cancellation?", R, None, 180.0), ("Cancellation charge 30% of the fare. Fare GBP 500. What is refunded?", R, None, 350.0),
    ("Cancellation fee is USD 300. The ticket cost USD 250. What is refunded if I cancel?", R, None, 0), ("Refunds are not permitted. Changes are not allowed.", X, None, None),
    ("I booked a JetBlue flight 10 hours ago. It departs in 3 weeks. Non-refundable. Can I cancel?", R, None, None), ("I booked a JetBlue flight 30 hours ago. It departs in 3 weeks. Non-refundable. Can I cancel?", X, None, None),
    ("I booked a JetBlue flight 10 hours ago. It departs in 5 days. Non-refundable. Can I cancel?", X, None, None), ("I booked a JetBlue flight on Expedia 10 hours ago. It departs in 3 weeks. Non-refundable. Can I cancel?", X, None, None),
    ("Non-refundable United ticket, Chicago to Denver, delayed by 2 hours. Refund?", X, None, None), ("Non-refundable United ticket, Chicago to Denver, delayed by 3 hours. Refund?", R, None, None),
    ("The airline cancelled my American Airlines flight. The ticket was non-refundable. Refund?", R, None, None), ("Lufthansa Light fare refundable?", None, None, None)]:
    expect(q, check_fare(q, T), refundable=ref, change_fee=ch, refund=lambda x, b=back: (x or {}).get("amount") == b)
expect("change total", check_fare("Change fee EUR 50 plus fare difference. My ticket cost EUR 180. The new flight costs EUR 210. Total?", T), answer=lambda a: "costs EUR 80 in all" in a)
expect("cheaper new fare", check_fare("Change fee EUR 50 plus fare difference. My ticket cost EUR 180. The new flight costs EUR 150. Total?", T), answer=lambda a: "costs EUR 50 in all" in a)

# uptime, with stand-in probes
def stub(rs):
    it = iter(rs)
    def f(*a):
        x = next(it)
        if isinstance(x, Exception): raise x
        return x
    return f
ok = lambda s, loc=None: dict(status=s, location=loc, ip="1.1.1.1", dns_ms=1, connect_ms=1, tls_ms=1, first_byte_ms=1, total_ms=4, certificate_days_left=60)
dead = dict(error="no answer within 6 seconds", kind="timeout"); cert = dict(error="the TLS certificate was refused (expired)", kind="certificate")
for name, rs, v, up in [("up", [ok(200)] * 3, "Up", True), ("server error", [ok(503)] * 3, "Down", False), ("404 is up", [ok(404)] * 3, "Up", True), ("one failure", [ok(200), dead, ok(200)], "Up", True), ("dead", [dead] * 3, "Down", False), ("bad certificate", [cert] * 3, "Down", False)]:
    live._try = stub(rs); expect(name, live.check_uptime("Is https://example.com/ up?"), verdict=v, is_up=up)
live._try = stub([dead, ok(200), ok(200), ok(200)]); expect("http only", live.check_uptime("Is example.com up?"), is_up=True, answer=lambda a: "plain HTTP only" in a)
for ip in ["127.0.0.1", "10.0.0.1", "169.254.169.254", "192.168.1.1", "0.0.0.0", "100.64.0.1", "::1", "::ffff:127.0.0.1", "fd00::1", "224.0.0.1"]:
    live.socket = type("S", (), dict(getaddrinfo=staticmethod(lambda *a, i=ip, **k: [(0, 0, 0, "", (i, 0))]), SOCK_STREAM=1)); n += 1
    try: live.public_ips("x.example"); bad += 1; print("FAIL reached", ip)
    except PermissionError: pass

# email security, with a stand-in for DNS
def zone(z): return lambda name, rt: (z[(name, rt)][0], z[(name, rt)][1], "Test") if (name, rt) in z else (3 if name.startswith("_") or "_domainkey" in name else 0, [], "Test")
KEY = "v=DKIM1; k=rsa; p=" + "A" * 200
def mail(q, spf=None, dmarc=None, dkim=False, mx=("10 mx.a.com",), extra=None):
    z = {("a.com", "MX"): (0, list(mx)), ("a.com", "TXT"): (0, spf or [])}
    if dmarc: z[("_dmarc.a.com", "TXT")] = (0, dmarc)
    if dkim: z[("google._domainkey.a.com", "TXT")] = (0, [KEY])
    z.update(extra or {}); live.dns = zone(z); return live.check_email(q)
Q = "Does a.com publish valid SPF, DKIM and DMARC records?"
expect("strict", mail(Q, ["v=spf1 -all"], ["v=DMARC1; p=reject"], True), verdict="Protected", dmarc_policy="reject", dkim_selectors_found=["google"])
expect("quarantine", mail(Q, ["v=spf1 mx ~all"], ["v=DMARC1; p=quarantine"], True), verdict="Protected")
expect("monitor only", mail(Q, ["v=spf1 -all"], ["v=DMARC1; p=none"]), verdict="Partly protected")
expect("nothing", mail(Q), verdict="Unprotected")
expect("open spf", mail(Q, ["v=spf1 +all"], ["v=DMARC1; p=none"]), verdict="Unprotected")
expect("two spf", mail(Q, ["v=spf1 -all", "v=spf1 mx -all"], ["v=DMARC1; p=reject"]), verdict="Partly protected", answer=lambda a: "2 SPF records" in a)
expect("half", mail(Q, ["v=spf1 -all"], ["v=DMARC1; p=reject; pct=50"]), verdict="Partly protected", answer=lambda a: "only for 50%" in a)
expect("many lookups", mail(Q, ["v=spf1 " + " ".join(f"include:s{i}.b.com" for i in range(11)) + " -all"], ["v=DMARC1; p=reject"]), spf_lookups=11, verdict="Partly protected")
expect("nested lookups", mail(Q, ["v=spf1 include:b.com -all"], ["v=DMARC1; p=reject"], extra={("b.com", "TXT"): (0, ["v=spf1 a mx include:c.com ~all"]), ("c.com", "TXT"): (0, ["v=spf1 ip4:1.2.3.4 ~all"])}), spf_lookups=4, verdict="Protected")
expect("subdomain", mail("Is m.a.com protected from spoofing?", extra={("m.a.com", "TXT"): (0, ["v=spf1 -all"]), ("_dmarc.a.com", "TXT"): (0, ["v=DMARC1; p=reject; sp=none"])}), dmarc_policy="none")
expect("missing domain", mail(Q, extra={("a.com", "TXT"): (3, []), ("a.com", "MX"): (3, [])}), lookup_ok=False)
expect("resolver down", mail(Q, extra={("a.com", "TXT"): (None, [])}), verdict="Unclear", lookup_ok=None)
expect("mx lookup", mail("domain: a.com\nrecord type: MX"), lookup_ok=True, record_type="MX", verdict="Lookup succeeded")
expect("txt lookup nx", mail("TXT record for gone.a.com", extra={("gone.a.com", "TXT"): (3, [])}), lookup_ok=False, dns_status="NXDOMAIN")
expect("failed message", mail("From: boss@a.com\nAuthentication-Results: spf=fail dkim=none dmarc=fail", ["v=spf1 -all"], ["v=DMARC1; p=reject"]), answer=lambda a: a.startswith("The message failed SPF and DMARC"))

# CVE, with stand-ins for the four sources
def cve(q, nvd="skip", mitre="skip", kev=(), ep=None):
    def boom(*a): raise OSError
    live._nvd = boom if nvd == "skip" else lambda c: nvd; live._mitre = boom if mitre == "skip" else lambda c: mitre
    live.fetch_json = lambda url, *a: {"vulnerabilities": [{"cveID": k, "dateAdded": "2021-12-10"} for k in kev]} if "cisa" in url else {"data": [{"epss": str(ep)}] if ep else []}
    return live.check_cve(q)
rec = lambda **m: {"found": True, "status": "Analyzed", "published": "2021-12-10", "text": "x", **m}
LOG = "What is the CVSS v3 base score of CVE-2021-44228?"
expect("log4shell", cve(LOG, rec(cvssMetricV31=(10.0, "V", "nvd")), kev=["CVE-2021-44228"], ep=0.97), cvss_score=10.0, severity="Critical", known_exploited=True, epss=0.97)
expect("nvd down", cve(LOG, "skip", rec(cvssMetricV31=(9.8, "V", "cna"))), cvss_score=9.8, answer=lambda a: "CVE Program record" in a)
expect("both down", cve(LOG), cvss_score=None, verdict="Unclear")
expect("unknown", cve("CVE-2099-99999", {"found": False}, {"found": False}), verdict="Unclear", answer=lambda a: "is not in" in a)
expect("rejected", cve(LOG, {**rec(), "status": "Rejected"}), verdict="Rejected", cvss_score=None)
expect("v2 only", cve("CVE-2001-0001", rec(cvssMetricV2=(7.5, "V", "nvd"))), cvss_score=None, answer=lambda a: "CVSS v2.0 score is 7.5" in a)
expect("medium", cve(LOG, rec(cvssMetricV31=(6.9, "V", "nvd"))), severity="Medium", known_exploited=False)
expect("no id", cve("What are the worst vulnerabilities?"), verdict="Unclear")
live.WAIT = 0.2
def slow(c): live.time.sleep(0.5); return rec(cvssMetricV31=(10.0, "V", "nvd"))
def late(mitre): cve(LOG); live._nvd = slow; live._mitre = lambda c: mitre; return live.check_cve(LOG)
expect("slow NVD, scored elsewhere", late(rec(cvssMetricV31=(9.8, "V", "cna"))), cvss_score=9.8)
expect("slow NVD, no score elsewhere", late(rec()), cvss_score=10.0)
# messages described in words: whose domain sent it, and what the results prove
def mailq(q): return live.triage(q)
expect("lookalike", mailq("An email from 'support@paypal-billing-help.com' with display name 'PayPal' passes SPF and DKIM and asks me to log in. Is it genuine?"), verdict="Phishing", impersonates="paypal")
expect("real domain, dmarc fail", mailq("An email from 'HSBC' <alerts@hsbc.com> shows SPF pass, DKIM fail and DMARC fail and asks me to open an attachment. What is the threat?"), verdict="Suspicious", impersonates=None)
expect("real domain, all pass", mailq("An email from 'GitHub' <noreply@github.com> shows SPF pass, DKIM pass, DMARC pass. Is this genuine?"), verdict="Authenticated")
expect("subdomain of the brand", mailq("An email from 'LinkedIn' <news@mail.linkedin.com> shows SPF pass, DKIM pass, DMARC pass. Is this genuine?"), verdict="Authenticated")
n += 1
if mailq(Q) is not None: bad += 1; print("FAIL a DNS question was read as a message")
expect("p90 of a list", live.check_uptime('What is the p90 connect time from Frankfurt? { "Frankfurt": [10, 90, 30, 40, 50, 60, 70, 80, 20, 100], "Tokyo": [1, 2, 3] } milliseconds'), value=90.0, verdict="Computed")
expect("median of a list", live.check_uptime('Median for Tokyo? { "Frankfurt": [10, 90], "Tokyo": [1, 2, 3, 8] } ms'), value=2.5)
expect("which list", live.check_uptime('p95? { "Frankfurt": [10, 90], "Tokyo": [1, 2, 3] }'), verdict="Unclear")
live._try = lambda *a: dict(status=200, location=None, ip="1.1.1.1", dns_ms=1, connect_ms=2, tls_ms=3, first_byte_ms=4, total_ms=10, certificate_days_left=60)
expect("past date", live.check_uptime("Did https://example.com return 200 on 3 March 2025?"), verdict="Unclear", is_up=None, answer=lambda a: "cannot confirm what happened on 3 March 2025" in a)
expect("now", live.check_uptime("Is https://example.com up? Show the TLS time."), verdict="Up", answer=lambda a: "TLS 3 ms" in a)

W = "Report damage within 5 days for a full refund; ordinary returns run 20 days and the customer pays the postage. A lamp delivered 1 December 2026 arrived broken; I report it "
expect("damage in time", check_return(W + "6 December 2026.", T), verdict=Y, return_by="2026-12-06")
expect("damage late", check_return(W + "7 December 2026.", T), verdict=Y, return_by="2026-12-21", answer=lambda a: "1 day late" in a and "customer pays the postage" in a)
expect("both closed", check_return(W + "22 December 2026.", T), verdict=N)
expect("allows N days from delivery", check_return("Fernhill Lamps allows 14 days from delivery. It arrived 02 December; it is 17 December. May I send it back?", T), verdict=N, return_by="2026-12-16")
expect("shipping kept", check_return("Returns within 30 days of delivery. Shipping is not refunded. Delivered 1 December 2026, a USD 80 lamp plus USD 7 shipping. Returned on 10 December 2026.", T), verdict=Y, answer=lambda a: "shipping of USD 7 is not refunded" in a)
expect("B&H", check_return("B&H Photo return window and holiday extension?", T), return_window_days=30, answer=lambda a: "1 February 2027" in a)
expect("48 hours", check_return("What refund window does 1ClickVPN state, going by the 2026-11-13 policy capture?", T), verdict="Policy found", answer=lambda a: "48 hours" in a)
expect("minimum fee applies", check_fare("Cancellation fee 20% of the fare, at least 40. Fare 150. What is kept?", T), refund=lambda x: x["amount"] == 110)
expect("percent above minimum", check_fare("Cancellation fee 20% of the fare, at least 40. Fare 300. What is kept?", T), refund=lambda x: x["amount"] == 240)
expect("terse rules", check_fare("Check this fare: 0 checked bags, no changes, $0 refund.", T), refundable=X, changes_allowed=False, answer=lambda a: "No checked bag" in a)

# messages with risky files, reply addresses and names we do not hold; saved DNS responses; what a DMARC tag does
expect("unknown brand, free reply address and archive", mailq("A message to a teacher shows display name 'Grant Office', sender 'info@grant-office-news.net', SPF/DKIM pass. It offers an exclusive award but requires downloading an attachment titled 'form.zip'. The Reply-To is 'grants@gmail.com'. Grade it."), verdict="Phishing", domain="grant-office-news.net", answer=lambda a: "SPF and DKIM passing" in a and "gmail.com, a free mail service" in a)
expect("sender domain only", mailq("Evaluate the email: Sender domain 'dhl-parcel-fee.com', Subject 'Urgent: pay the fee', attachment 'Label.img'."), verdict="Phishing", impersonates="dhl", answer=lambda a: "disc image" in a)
expect("plain message with DMARC pass", mailq("An email from 'Example Shop' <news@example.com> shows SPF pass, DKIM pass, DMARC pass. Is this genuine?"), verdict="Authenticated")
expect("asks for money, fully authenticated", mailq("An email from 'Example Ltd' <accounts@example.com> shows SPF pass, DKIM pass, DMARC pass. It asks me to download an invoice and pay by transfer. Is this genuine?"), verdict="Suspicious")
expect("saved response", live.check_email('Read the saved TXT lookup of 2026-11-02 for nothing.example: {"Status":3,"TC":false,"Question":[{"name":"nothing.example.","type":16}]}'), verdict="Lookup failed", record_type="TXT", dns_status="NXDOMAIN", answer=lambda a: "did not exist in DNS at that moment" in a)
expect("monitoring only", mail("Does a.com's DMARC record enforce anything or only monitor? Name the tag.", ["v=spf1 -all"], ["v=DMARC1; p=none; rua=mailto:x@a.com"]), dmarc_policy="none", answer=lambda a: a.startswith("a.com's DMARC record only monitors: its p=none tag"))
expect("what receivers are asked", mail("What does the DMARC record of a.com ask receivers to do with mail that fails?", ["v=spf1 -all"], ["v=DMARC1; p=quarantine; pct=50"]), answer=lambda a: "sending it to spam" in a and "only 50%" in a)
# fares: the airline's own cancellation, claims about the rules, and rules in short form
expect("airline cancelled, no country", check_fare("A non-refundable ticket is cancelled by the airline itself; the passenger declines rebooking and wants cash back. Must the airline refund?", T), refundable=True, answer=lambda a: a.startswith("Yes, a full refund is due."))
expect("passenger cancelled", check_fare("The flight was cancelled by the passenger. The ticket is non-refundable. Refund?", T), refundable=X)
expect("a claim is not a rule", check_fare("An agent told me two things: (1) the change fee is EUR 90.00; (2) an extra bag costs EUR 65.00. Do these match the fare rules?", T), verdict="Unclear", change_fee=None, answer=lambda a: "cannot be confirmed" in a)
expect("a claim against given rules", check_fare("The fare rules say changes cost EUR 90. An agent told me changes cost EUR 50. Is that right?", T), change_fee=90.0)
expect("short rules", check_fare("Check the penalty rules for Harbour Rail Value (3 Mar): 2 checked bags, free change, 25% cancel fee.", T), refundable=True, change_fee=0, answer=lambda a: "Cancelling costs 25% of the fare" in a)
expect("short rules, one free change", check_fare("Verify the conditions on Harbour Rail Reserved: 2 bags, 1 free change before departure, JPY340 cancel.", T), cancellation_charge=lambda x: x["amount"] == 340, answer=lambda a: "One change is free" in a)
# fares: missed trains, advance purchase, fees for several people, bag costs
expect("booked train only", check_fare("The ticket states 'Valid only for the booked train'. The passenger missed it by 5 minutes. Can they take the next one?", T), verdict="Not allowed", answer=lambda a: a.startswith("No."))
expect("too late to book", check_fare("Can this fare be booked 3 days before the flight?\nfare: TICKETS MUST BE PURCHASED AT LEAST 7 DAYS BEFORE DEPARTURE", T), verdict="Not allowed", answer=lambda a: "4 days too late" in a)
expect("in time to book", check_fare("Can this fare be booked 10 days before the flight?\nfare: TICKETS MUST BE PURCHASED AT LEAST 7 DAYS BEFORE DEPARTURE", T), verdict="Allowed")
expect("fee for each person and flight", check_fare("The change fee is 40 euros per passenger and per flight. Three passengers move both their outward and return flights, with no difference in fare. What is the total?", T), change_fee=40.0, answer=lambda a: a.startswith("EUR 240 in total"))
expect("fee for each person", check_fare("The change fee is GBP 25 per passenger. Two passengers change. What is the total?", T), answer=lambda a: a.startswith("GBP 50 in total"))
expect("two bags, round trip", check_fare("American Airlines Main Cabin, domestic round trip Dallas-Miami, no airline card or status. What do two checked bags cost?", T), answer=lambda a: a.startswith("USD 220 in all"))
expect("bags with a card", check_fare("Delta Main ticket, domestic round trip, I hold a Delta Amex card. What do two checked bags cost?", T), verdict="Unclear")
expect("24-hour rule leads", check_fare("Under the US DOT 24-hour rule, a non-refundable ticket bought from the airline 12 days before departure is cancelled 3 hours after purchase. Is a refund due?", T), refundable=True, answer=lambda a: a.startswith("Yes, a full refund is due."))

print(f"{n - bad}/{n} passed"); sys.exit(bool(bad))
