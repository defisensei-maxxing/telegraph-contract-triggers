"""Run: python3 miner/test_page.py. The page, its data file and the figures behind the what-if model."""
import json, os, threading, urllib.request
os.environ["MORE_MINERS"] = "1"; os.environ.setdefault("MINER_LOG", "/tmp/page-test-log")
import server
srv = server.Server(("127.0.0.1", 0), server.H); threading.Thread(target=srv.serve_forever, daemon=True).start()
get = lambda p: urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}{p}")
bad = 0
def ok(name, v):
    global bad
    if not v: bad += 1; print("FAIL", name)
r = get("/"); ok("page", r.headers["Content-Type"].startswith("text/html") and b"What happened" in r.read())
r = get("/incident.json"); d = json.load(r); m = d["model"]
ok("open to other apps", r.headers["Access-Control-Allow-Origin"] == "*")
ok("stores add up", sum(x["stores"] for x in m["regions"]) == m["stores"] == 1130)
ok("each state in one region", sorted(s for x in m["regions"] for s in x["states"]) == sorted(d["states"]))
ok("sources", all(e["source"] in d["sources"] for e in d["events"] + d["shelves"]) and all(s["url"].startswith("https://") for s in d["sources"].values()))
ok("events in order", [e["day"] for e in d["events"]] == sorted(e["day"] for e in d["events"]))
ok("shelf levels", all(v in (0, 1, 2) and c in d["states"] for x in d["shelves"] for c, v in x["states"].items()))
per_day = m["food_sales_quarter_aud"] / m["quarter_days"]; rate = m["reported_food_loss_aud"] / m["reported_days"] / per_day
ok("starting share", round(rate * 100) == 15)
body = {"contracts": [{"supplier": "X", "terms": "Monthly fee AUD 100,000. If the supplier cannot deliver, it pays a credit of 5% of the monthly fee for each full 24 hours, capped at 25% of the monthly fee. The customer may terminate if a disruption lasts longer than 72 hours."}], "lasts_hours": [24 * x for x in range(1, 11)]}
q = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/disruption-cost", json.dumps(body).encode(), {"Content-Type": "application/json", "X-Keep-Text": "no"})
s = json.load(urllib.request.urlopen(q))["suppliers"][0]["scenarios"]
ok("day by day", [x["owed"]["amount"] for x in s] == [5000, 10000, 15000, 20000] + [25000] * 6 and [x["can_terminate"] for x in s] == [False] * 3 + [True] * 7)
ok("words not kept", "text" not in json.loads(open(os.path.join(os.environ["MINER_LOG"], "requests.ndjson")).readlines()[-1]))
page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "page.html")).read()
# the question box: every example gets a decided answer from the route it names
import re
rows = re.findall(r"\['(\d{4})','[^']+','([^']+)','(\w+)','([^']+)'\]", page); ok("ten Miners", len({r[0] for r in rows}) == 10)
for n, path, field, text in rows:
    if path in server.ROUTES and path not in ("/server-uptime", "/email-security", "/cve-lookup"): ok("example " + n, server.ROUTES[path][0] == field and server.ROUTES[path][1](text)["verdict"] != "Unclear")
# what the page says about other builders' Miners must match the saved receipts
f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evidence", "mcp", "day4-partner-signals.json")
if os.path.exists(f):
    ship, links, spend = [x["payload"]["response"] for x in json.load(open(f))["records"]]
    ok("receipts linked", all(x["signal_hash"] in page for x in json.load(open(f))["records"]))
    ok("suppliers", len(links["result"]["sells_to_it"]) == 6 and all(x["organisation"].split()[0] in page for x in links["result"]["sells_to_it"]) and links["result"]["relies_on_it"][0]["organisation"] in page)
    ok("coles", any("$360 million" in x["quote"] and x["measure"].endswith("8 to 22 December") for x in spend["estimated"]))
    ok("ship waits", {x["locode"]: x["wait_hours"] for x in ship["ports_assessed"]} == {"SGSIN": 3, "AUMEL": 8, "AUSYD": 36} and ship["risk_level"] == "severe")
print("failed", bad); raise SystemExit(bool(bad))
