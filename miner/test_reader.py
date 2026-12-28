"""The AI reader with stand-in replies: right labels give the right answer, bad ones give no answer. No model is called."""
import datetime as dt, http.server, json, os, threading, time
import reader

DAY = dt.date(2026, 12, 28); bad = 0; n = 0
def P(kind, choice="none", **roles): return {"kind": kind, "choice": choice, "pieces": [{"role": r.rstrip("_"), "words": w} for r, ws in roles.items() for w in (ws if isinstance(ws, list) else [ws])]}
def t(name, text, reply, *want):
    """`want`: the verdict and words that must be in the summary, or nothing when no answer may be given."""
    global bad, n; n += 1
    got = reader.read(text, DAY, lambda _: reply)
    ok = got is None if not want else bool(got) and got["verdict"] == want[0] and all(w in got["summary"] for w in want[1:])
    if not ok: bad += 1; print("FAIL", name, "->", got and (got["verdict"], got["summary"]))

# right labels
LD = "The contractor owes liquidated damages of 0.1% of the £850,000 contract price per day. Completion was due 2 November 2026; it actually completed 20 November 2026."
ld = dict(rate="0.1%", per="per day", base="£850,000", due="2 November 2026", done="20 November 2026")
t("damages", LD, P("late_payment", **ld), "Non-compliant", "GBP 15,300", "18 days")
FREE = "Penalty is $750 a day after the first 3 days, max $6,000. It came 9 days late."
t("free days", FREE, P("late_payment", rate="$750", per="a day", free="after the first 3 days", cap="$6,000", delay="9 days"), "Non-compliant", "USD 4,500")
t("cap bites", FREE.replace("9 days", "20 days"), P("late_payment", rate="$750", per="a day", free="after the first 3 days", cap="$6,000", delay="20 days"), "Non-compliant", "USD 6,000", "cap")
t("not late", LD.replace("20 November", "1 November"), P("late_payment", **{**ld, "done": "1 November 2026"}), "Compliant")
NOTE = "Notice of 30 days before the end date is needed. The contract ends 15 February 2027 and we gave notice on 20 January 2027. Was it in time?"
t("notice late", NOTE, P("deadline", length="30 days", before="15 February 2027", done="20 January 2027"), "Non-compliant", "16 January 2027", "4 days late")
t("last day", "Notice must be given at least 28 days before the event. Event is 30 January 2027.", P("deadline", length="28 days", before="30 January 2027"), "Obligation found", "2 January 2027")
t("disputed late", "Dispute an invoice within 10 days of getting it. Got it 1 December 2026, disputed 14 December 2026.", P("deadline", length="10 days", from_="1 December 2026", done="14 December 2026"), "Non-compliant", "3 days late")
t("outages", "SLA says 99.5% uptime per month. In October 2026 they had two outages, 2h 10m and 1h 50m.", P("uptime", target="99.5%", down=["2h 10m", "1h 50m"], period="October 2026"), "Non-compliant", "99.4624%")
t("credit", "down like 9 hrs in november 2026, deal is 99.9% or we get 10% off the $2,400 monthly bill", P("uptime", target="99.9%", down="9 hrs", period="november 2026", credit="10%", fee="$2,400"), "Non-compliant", "USD 240")
t("greater of", "Our cap is the greater of $1m or fees paid in the last 12 months. We paid $85,000 a month.", P("cap", "greater", amounts=["$1m", "$85,000"], per="a month", over="12 months"), "Obligation found", "USD 1,020,000")
t("lower of", "Our cap is the lower of £500k or fees paid in 6 months. We pay £100,000 a month.", P("cap", "lower", amounts=["£500k", "£100,000"], per="a month", over="6 months"), "Obligation found", "GBP 500,000")
t("percent cap", "Liability is limited to 150% of annual fees. Annual fees are €60,000. The claim is €120,000.", P("cap", amounts="150%", base="€60,000", claim="€120,000"), "Obligation found", "EUR 90,000 is covered")
t("share", "Pick up 90% of calls. 1,710 of 2,000 calls made it.", P("share", "at_least", target="90%", part="1,710", whole="2,000"), "Non-compliant", "85.5%")
t("faulty share", "No more than 2% of 5,000 units may be faulty. 90 of 5,000 were faulty.", P("share", "at_most", target="2%", part="90", whole="5,000"), "Compliant", "1.8%")
t("added up", "We can leave if they are down over 10 days. They were down 6 days in March and 5 days in July.", P("duration_limit", limit="10 days", took=["6 days", "5 days"]), "Non-compliant", "11 days")
t("bare unit", "We get $90 an hour, nothing for the first two hours, never more than $500. It was out 9 hours.", P("late_payment", rate="$90", per="hour", free="first two hours", cap="$500", delay="9 hours"), "Non-compliant", "USD 500")
t("months in one phrase", "The higher of £250,000 or 12 months of fees at £30,000 a month.", P("cap", "greater", amounts=["£250,000", "12 months of fees at £30,000 a month"]), "Obligation found", "GBP 360,000")
t("share of a sum", "Liability stops at 200% of the yearly charge, which is $45,000. We lost $130,000.", P("cap", amounts=["200%", "$45,000"], claim="$130,000"), "Obligation found", "USD 90,000 is covered")

# labels that must not be used
t("made-up rate", LD, P("late_payment", **{**ld, "rate": "0.2%"}))
t("made-up date", LD, P("late_payment", **{**ld, "done": "21 November 2026"}))
t("part of a number", LD, P("late_payment", **{**ld, "base": "£850"}))
t("tail of a number", LD, P("late_payment", **{**ld, "rate": "1%"}))
t("a date passed over", LD + " An extension to 10 November 2026 was agreed.", P("late_payment", **ld))
t("a sum passed over", LD + " £2,000 has been paid.", P("late_payment", **ld))
t("two rates", LD, P("late_payment", **{**ld, "rate": ["0.1%", "£850,000"]}))
t("fourth day", FREE.replace("after the first 3 days", "from the fourth day"), P("late_payment", rate="$750", per="a day", free="from the fourth day", cap="$6,000", delay="9 days"))
t("part day", FREE.replace("9 days", "100 hours"), P("late_payment", rate="$750", per="a day", free="after the first 3 days", cap="$6,000", delay="100 hours"))
t("two figures in one phrase", "The higher of £250,000 or 6 times the £30,000 fee.", P("cap", "greater", amounts=["£250,000", "6 times the £30,000 fee"]))
CAP = "The liability cap is USD 1 million but does not apply to breach of confidentiality. The loss is USD 2.5 million."
t("exception to a cap", CAP, P("cap", amounts="USD 1 million", claim="USD 2.5 million"))
t("credit for each hour", "99.9% uptime. Credits are 5% of the AUD 10,000 fee per hour of downtime. Downtime in October 2026 was 3 hours.", P("uptime", target="99.9%", credit="5%", fee="AUD 10,000", down="3 hours", period="October 2026"))
t("clock times as a length", "Tell us within 1 hour. It began at 9:10 am on 8 December 2026 and we heard at 11:25 am on 8 December 2026.", P("duration_limit", limit="1 hour", took=["9:10 am on 8 December 2026", "11:25 am on 8 December 2026"]))
t("no year", "Notice of 30 days before 15 February. We gave it 20 January.", P("deadline", length="30 days", before="15 February", done="20 January"))
t("planned work", "99.9% uptime. In June 2026: 3 hours of planned maintenance, 20 minutes of outage.", P("uptime", target="99.9%", down="20 minutes", planned="3 hours", period="June 2026"))
t("role of another kind", LD, P("uptime", **ld))
t("other", LD, P("other"))
for i, r in enumerate((None, {}, [], "yes", {"kind": "cap"}, {"kind": "deadline", "choice": "none", "pieces": [{"role": "length"}]}, {"kind": "answer", "choice": "none", "pieces": []})): t(f"broken reply {i}", LD, r)

# the call itself, against a stand-in service on this machine
class H(http.server.BaseHTTPRequestHandler):
    mode = "ok"; seen = {}; reply = P("late_payment", **ld)
    def log_message(self, *a): pass
    def do_POST(self):
        H.seen = {"path": self.path, "key": self.headers.get("x-goog-api-key"), "body": json.loads(self.rfile.read(int(self.headers["Content-Length"])))}
        if H.mode == "slow": time.sleep(1.5)
        try:
            self.send_response(500 if H.mode == "error" else 200); self.end_headers()
            reply = "not json" if H.mode == "text" else json.dumps(H.reply)
            self.wfile.write(json.dumps({} if H.mode == "empty" else {"candidates": [{"content": {"parts": [{"text": reply}]}}]}).encode())
        except OSError: pass
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
os.environ.pop("READER_KEY", None); n += 1
if reader.read(LD, DAY) is not None or H.seen: bad += 1; print("FAIL called without a key")
os.environ.update(READER_KEY="stand-in", READER_URL=f"http://127.0.0.1:{s.server_port}/models", READER_TIMEOUT="0.5", no_proxy="127.0.0.1")
for mode in ("ok", "slow", "error", "text", "empty"):
    H.mode = mode; n += 1; a = time.time(); got = reader.read(LD, DAY); took = time.time() - a
    if bool(got) != (mode == "ok") or took > 1.2: bad += 1; print("FAIL service", mode, got, round(took, 2))

# the daily limit, the rest after faults, and the server route with the service up, down and switched off
import tempfile
d = tempfile.mkdtemp(); os.environ["MINER_LOG"] = d
def ok(name, x):
    global bad, n; n += 1
    if not x: bad += 1; print("FAIL", name)
H.mode = "ok"; g = reader.Guard(d + "/a.json", limit=0.0025); ok("spending stops at the limit", [bool(g(LD)) for _ in range(5)] == [True] * 3 + [False] * 2)
ok("the limit outlives a restart", reader.Guard(d + "/a.json", limit=0.0025)(LD) is None)
g.day = "2020-01-01"; ok("a new day starts again", g(LD))
H.mode = "error"; g = reader.Guard(d + "/b.json"); [g(LD) for _ in range(3)]; H.mode = "ok"; H.seen = {}; ok("rests after three faults", g(LD) is None and not H.seen)
g.until = 0; ok("comes back after the rest", g(LD))
import server
run = server.ROUTES["/contract-triggers"][1]
H.mode = "ok"; H.seen = {}; ok("not asked when the rules have an answer", "read_by" not in run(LD) and not H.seen)
named = "If uptime falls below 99.9% the customer gets a 10% credit. The fee is USD 5,000 per month. There was an outage in October 2026. Is a credit due?"
ok("not asked when the rules name the missing fact", run(named)["verdict"] == "Unclear" and not H.seen)
ok("the rules cannot read this one", server.UNREAD.search(run(NOTE)["summary"]))
H.reply = P("deadline", length="30 days", before="15 February 2027", done="20 January 2027"); server.GUARD = None
r = run(NOTE); ok("asked when the rules cannot read it", r["verdict"] == "Non-compliant" and "16 January 2027" in r["answer"] and r["read_by"])
for name, change in (("down", lambda: setattr(H, "mode", "error")), ("off", lambda: os.environ.pop("READER_KEY"))):
    change(); ok("the rules answer when the service is " + name, "read_by" not in run(NOTE) and run(NOTE)["verdict"] == "Unclear")
print(f"reader: {n - bad} of {n} right"); raise SystemExit(bool(bad))
