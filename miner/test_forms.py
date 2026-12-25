"""Every Miner must give the same answer however the request is sent: under any text field, as JSON inside one, or in its own fields.

Starts the server on a free port. All cases are invented. The Miners that make live look-ups are left out.
"""
import json, os, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request

with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]

SLA = ("Monthly fee AUD 100,000. 99.5% uptime with 5% service credit per 24 hours of outage, capped at 25% of the monthly fee. "
       "The customer may terminate if an outage lasts longer than 72 hours. ")
LISTED = {"contracts": [{"supplier": "Example Cloud", "terms": SLA}], "lasts_hours": [24, 168, 720]}
POLICY = "The shop's policy allows returns within 30 days of delivery with receipt. Delivered 1 December 2026, returned 20 December 2026. Can it be returned?"
PARCEL = "USPS Priority Mail from Denver to Miami, posted Monday 7 December 2026 and delivered Friday 11 December 2026. Was it on time?"
FARE = "The fare rules say changes cost USD 75 plus any fare difference and cancellation costs USD 150. The new fare is USD 40 higher. What does a change cost?"
# route: the question as text, the same kind of request in the route's own fields, and words the answer must contain
CASES = {
    "/contract-triggers": (SLA + "The outage lasted 48 hours. What is owed?", {"contract": SLA + "The outage lasted 48 hours. What is owed?"}, "10%"),
    "/disruption-cost": (SLA + "What is owed if the outage lasts 24 hours or 7 days?", LISTED, "AUD 25,000"),
    "/cyber-reporting": ("Coles had a ransomware incident and became aware at 9 am AEDT on 4 December 2026. Customer data was stolen. Which reports are due?", None, "OAIC"),
    "/invoice-match": ("Invoice INV-1: 10 widgets at $5.00, total $50.00. PO-1: 10 widgets at $4.50, total $45.00. Receipt: 10 widgets received. Do they match?",
                       {"invoice": "INV-1: 10 widgets at $5.00, total $50.00", "ledger": "PO-1: 10 widgets at $4.50, total $45.00. Receipt: 10 widgets received."}, "$4.50"),
    "/return-policy": (POLICY, {"retailer": "shop", "question": POLICY}, "31 December 2026"),
    "/delivery-window": (PARCEL, {"carrier": "USPS Priority Mail", "route": "Denver to Miami", "question": PARCEL}, "2 to 3 days"),
    "/fare-rules": (FARE, {"fare": "Standard fare", "question": FARE}, "USD 75"),
}

def ask(route, body):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{route}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try: d = json.load(urllib.request.urlopen(req, timeout=20))
    except urllib.error.HTTPError as e: return e.code, e.read().decode()
    return d.get("verdict"), d.get("answer") or d.get("summary") or d.get("explanation")

n = bad = 0
def same(name, got, want):
    global n, bad
    n += 1
    if got != want: bad += 1; print(f"FAIL {name}\n  want {want}\n  got  {got}")

env = {**os.environ, "PORT": str(PORT), "MORE_MINERS": "1", "MINER_LOG": tempfile.mkdtemp()}
server = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")], env=env, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try: socket.create_connection(("127.0.0.1", PORT), 0.2).close(); break
        except OSError: time.sleep(0.1)
    for route, (text, own, words) in CASES.items():
        want = ask(route, {"question": text})
        same(f"{route} answers", words in str(want[1]), True)
        for k in ("contract", "ledger", "query", "prompt", "text"): same(f"{route} under {k}", ask(route, {k: text}), want)
        for k in ("contract", "question", "query", "ledger"):
            for inner in ("question", "contract"): same(f"{route} JSON {inner} inside {k}", ask(route, {k: json.dumps({inner: text})}), want)
        if own:
            want = ask(route, own)
            same(f"{route} answers in its own fields", words in str(want[1]), True)
            for k in ("contract", "question", next(iter(own))): same(f"{route} own fields as JSON inside {k}", ask(route, {k: json.dumps(own)}), want)
    one = {"contracts": [{"supplier": "Example Cloud", "terms": CASES["/contract-triggers"][0]}]}
    want = ask("/contract-triggers", {"contract": CASES["/contract-triggers"][0]})
    for body in (one, {"contract": json.dumps(one)}): same("/contract-triggers with a list of one contract", ask("/contract-triggers", body), want)
    same("/contract-triggers with several contracts", ask("/contract-triggers", {"contracts": one["contracts"] * 2})[0], 400)
    same("/disruption-cost with its lists sent as text", ask("/disruption-cost", {k: json.dumps(v) for k, v in LISTED.items()}), ask("/disruption-cost", LISTED))
finally:
    server.terminate()
print(f"{n - bad}/{n} passed")
raise SystemExit(bool(bad))
