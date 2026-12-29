"""HTTP front for the contract trigger Miner. Standard library only.

POST /contract-triggers   {"contract": "<contract terms and what happened>"}
GET  /contract-triggers?contract=...
POST /cyber-reporting     {"question": "<who was hit, what happened and when>"}
GET  /cyber-reporting?question=...
POST /disruption-cost     {"question": "<contract terms and how long the disruption lasts>"}
                          or {"contracts": [{"supplier": "...", "terms": "..."}], "lasts_hours": [24, 168, 720]},
                          sent as the body or as JSON text inside "contract" (the field Telegraph passes on) or "question"
POST /invoice-match       {"ledger": "<invoice, purchase order and receipt as text or JSON>"}
POST /return-policy       {"question": "<the shop or its policy, and what was bought and when>"}
POST /delivery-window     {"question": "<the promise or the carrier service, and what happened>"}
POST /fare-rules          {"question": "<the fare rules or the airline and fare, and the question>"}
POST /server-uptime       {"question": "<a website or host>"}
POST /email-security      {"question": "<a domain>"}
POST /cve-lookup          {"question": "<a CVE number>"}
GET  works for each of these with ?question=...
GET  /                   the page people use: contract cost and reports due, answered by the routes above
GET  /incident.json      the dated facts, map outlines and model figures behind that page (tools/build_incident.py)
GET  /health
GET  /status             requests, errors and response times since logging began, from the server's own log
Each answered request is logged (time, input hash, verdict and the first 4000 characters) as
evidence of use and for debugging. A request sent with the header "X-Keep-Text: no", as the page does,
is logged without its text.
"""
import hashlib, json, os, re, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import books, reader
from engine import audit
from impact_engine import impact
from reporting_engine import check
from recon_engine import reconcile
from returns_engine import check_return
from delivery_engine import check_delivery
from fare_engine import check_fare
from engine import currencies
from frames import CONTRACT, COST, INVOICE, first
from plain import NUM, tidy
from live_engine import check_uptime, check_email, check_cve, keep_kev

def cost(text, contracts=None, lasts=None):
    """The disruption cost, or the ordinary contract audit when the text asks something else."""
    r = impact(text, contracts, lasts); rep = check(text) if not contracts and re.search(r"(?i)\bregulator|\breports? (?:is |are |may be |might be )?due|\bwhich (?:\w+ ){0,4}reports?\b|\b(?:must|should|does|do|has|have) (?:it|we|they|I|\w+)(?: have)?(?: to)? (?:report|notify)\b", text) else None
    if rep and rep["deadlines"]:
        if r and r["totals"]: return {**r, "summary": r["summary"] + " Regulator reports: " + rep["answer"], "answer": r["summary"] + " Regulator reports: " + rep["answer"]}
        return {"verdict": rep["verdict"], "summary": rep["answer"], "answer": rep["answer"], "obligations": [f"{x['report']} ({x['report_to']})" for x in rep["deadlines"]], "totals": [], "providers": [], "suppliers": [], "reporting": {k: rep[k] for k in ("answer", "deadlines", "missing", "checked_on")},
                "missing": rep["missing"], "confidence": 0.85 if rep["verdict"] != "Unclear" else 0.6, "clauses": [], "engine": "reporting"}
    if contracts or r and r["verdict"] != "Unclear": return r or audit(text)
    x = audit(text)  # a single clause the cost calculator could not price
    if not r and x.get("engine") in ("general_answer", "needs_terms") and re.search(r"(?i)\b(?:I|we|my|our|me|us)\b", text) and not re.search(r"(?i)\b(?:contracts?|clauses?|agreements?|terms|credits?|damages|sla|warranty|milestones?)\b", text):
        need = "what your agreement with that supplier says about outages, credits or late delivery"  # someone describing their own situation, with no terms to work from
        say = f"What you are owed cannot be worked out yet, because no agreement was given. Still needed: {need}. Paste that part and say how long the problem lasted."
        return {**x, "summary": say, "reason": say, "answer": f"Unclear: {say}", "missing": [need], "obligations": [], "confidence": 0.8, "engine": "needs_terms"}
    if str(x.get("summary", "")).startswith(f"{x['verdict']}: "): x = {**x, "summary": x["summary"].split(": ", 1)[1]}
    return x if not r or x.get("engine", "").startswith("clause_") and x["verdict"] != "Unclear" else r

def same(r, f):
    """Do the engine and the second reader agree on the verdict and on every sum of money?"""
    owed = [o["amount"] for t in f.get("totals", []) for o in t["owed"]] + [b["amount"] for b in f.get("mismatches", []) if b.get("amount")]
    if len(f.get("totals", [])) > max(1, len(r.get("totals", []))): return False  # one length of several was answered
    text = json.dumps(r, default=str).replace(",", ""); seen = {round(float(x), 2) for x in re.findall(r"\d+(?:\.\d+)?", text)}
    return r.get("verdict") == f["verdict"] and all(round(float(x), 2) in seen for x in owed if x)

def spoken(run, readers=None):
    """The same engine, reading casual writing. A second reader, which must use every figure in the text, takes over when the engine has no answer or the two disagree."""
    def go(text, *a, **k):
        text = tidy(text); r = run(text, *a, **k)
        if not readers or a or any(k.values()) or not isinstance(text, str) or "{" in text or len(text) > 1200: return r
        f = first(readers, currencies(text))
        if not f or same(r, f): return r
        return {**r, **f, "reason": f["summary"], "answer": f"{f['verdict']}: {f['summary']}"} if readers is CONTRACT else f
    return go

GUARD = None
UNREAD = re.compile(r"could not be matched to a clause|and none was given|No specific contract text|^\d+ obligation\(s\) and")
# A plain "days late times the rate" or "part of the whole" answer is held back when the text has a condition that the simple reading passes over.
SIMPLE = re.compile(r"the delay damages are|^If the disruption lasts [^;]*owed|^(?:Pass: t|T)he target was (?:met|missed)[.:] ?[\d,]+ of ")
DOUBT = re.compile(r"(?i)\bunless\b|\b(?:contract|agreement|terms|clause|deal|policy|which) (?:also )?(?:excuses?|exempts?)\b|\b(?:is|are|was|were) excused\b|\bextension\b|\bextra (?:hours?|days?|weeks?|time)\b|\bmore time\b|\bstop(?:s|ping)? at\b|\b(?:once|when|if) \w+(?:'s| is| are| has)? (?:gone )?(?:more than|over) \d+ (?:hours?|days?|weeks?) (?:over|late)\b")
BELOW = re.compile(r"(?i)\b(?:must ?n[o']t|must not|can ?not|can't|may not|should ?n[o']t|should not) (?:\w+ ){0,2}(?:pass|top|exceed|go over|go above|be over|be above|beat)\b")
def careful(text, r):
    s = r.get("summary", "")
    if r["verdict"] == "Unclear" or not SIMPLE.search(s) or not (BELOW if "target was" in s else DOUBT).search(text): return r
    say = "The figures could not be matched to a clause safely, because the terms carry a condition, a cap or extra time that changes the sum. Still needed: the clause and what happened, in separate sentences."
    return {**r, "verdict": "Unclear", "summary": say, "reason": say, "answer": "Unclear: " + say, "obligations": [], "missing": ["the clause and what happened, in separate sentences"], "confidence": 0.8}

def labelled(run):
    """The contract rules with the AI reader behind them. It is on only when a key is set, and is asked only when the rules say they could not
    read the question, never when they answered or named the missing fact. The model labels words; reader.py checks them and works out the answer."""
    def go(text, *a, **k):
        r = run(text, *a, **k)
        if isinstance(text, str) and len(text) <= 1200: r = careful(text, r)
        if not os.environ.get("READER_KEY") or not isinstance(text, str) or "{" in text or len(text) > 1200 or not re.search(r"\d", text): return r
        if r["verdict"] != "Unclear" or not UNREAD.search(r["summary"]): return r
        f = ask_reader(text)
        if not f: return r
        return {**r, **f, "reason": f["summary"], "answer": f"{f['verdict']}: {f['summary']}", "read_by": "language model, checked and worked out in code"}
    return go

def ask_reader(text, book=None):
    global GUARD
    GUARD = GUARD or reader.Guard(os.path.join(LOG_DIR, "reader-spend.json"), float(os.environ.get("READER_DAILY_USD", "1")))
    return reader.read(currencies(tidy(text)), model=GUARD, book=book)

# For the other Miners: the answers that show the rules did not read the question, or read only a part of it.
OPEN = {"/disruption-cost": (books.COST, UNREAD.pattern + r"|no agreement was given|^The cost under the contract cannot be worked out"), "/invoice-match": (books.INVOICE, r"^This cannot be reconciled yet"),
        "/return-policy": (books.RETURNS, r"^No return window is stated and the shop's policy is not one we hold|^The policy allows [\w ]+\.$"),
        "/delivery-window": (books.DELIVERY, r"^The promise is [^.]*\.$|^No delivery|Still needed"), "/fare-rules": (books.FARES, r"^$|^The fare rules are not in the text and this fare is not one we hold|^Changes are not allowed\.$|^Changing it costs [A-Z]{3} [\d,.]+\.$")}
NUMBER = {"both": 2, "couple": 2, "pair": 2, "double": 2, "twice": 2, "half": 50, "quarter": 25, "fortnight": 14, "eleven": 11, "fifteen": 15, "twenty": 20, "thirty": 30, **NUM}
def passed_over(text, r):
    """Figures in the question that the rules' answer does not show. An answer that skips one may have skipped the fact that decides it."""
    said = str(r.get("summary") or r.get("explanation") or r.get("answer") or "").replace(",", ""); have = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", said)}
    have |= {float(NUMBER[w]) for w in re.findall(r"[a-z]+", said.lower()) if w in NUMBER}
    t = re.sub(r"(?i)\b(?:once|after|until|over|within|than|first) (?:a|an|the first) (day|week|month|hour)\b", r"1 \1", text.lower()); left = []
    for m in re.finditer(r"(?<![\w.])[$£€]?(\d[\d,]*(?:\.\d+)?)(:\d\d)?(?: ?([ap])\.?m\b)?(?:[ -](hour|day|week)s?\b)?|\b(" + "|".join(NUMBER) + r")\b(?:[ -](hour|day|week)s?\b)?", t):
        n = float(m.group(1).replace(",", "")) if m.group(1) else float(NUMBER[m.group(5)]); u = m.group(4) or m.group(6)
        if m.group(5) == "one" and not u: continue  # "that one", "one of them"
        same_ = {n} | ({n + 12} if m.group(3) == "p" and n < 12 else set()) | {"hour": {n / 24}, "day": {n * 24, n / 7}, "week": {n * 7}}.get(u, set())
        if m.group(2): miss = not re.search(rf"\b0?(?:{int(n)}|{int(n) + 12 if m.group(3) == 'p' and n < 12 else int(n)}){m.group(2)}", said)
        else: miss = not same_ & have
        if miss: left.append(m.group(0))
    return left
OPENERS = ("Window found", "Policy found", "Rules found", "Obligation found")  # verdicts that state a rule without deciding the case
def outranks(r, f):
    """May the reader's answer replace a confident one from the rules? Not when both decide the case differently, or when only the rules decide it.
    An answer from the rules with no figure in it has not weighed the figures, so it always gives way."""
    said = str(r.get("summary") or r.get("explanation") or r.get("answer") or "")
    return r["verdict"] in ("Unclear", *OPENERS) or not re.search(r"\d", said) or r["verdict"] == f["verdict"]
def helped(route, run):
    """The rules of one of the other Miners with the AI reader behind them, used as in labelled(). The reader is also asked when the rules' answer skips a figure."""
    book, unread = OPEN[route]; unread = re.compile(unread)
    def go(text, *a, **k):
        r = run(text, *a, **k)
        if route == "/disruption-cost" and not a and not any(k.values()) and isinstance(text, str) and len(text) <= 1200: r = careful(text, r)
        if not os.environ.get("READER_KEY") or a or any(k.values()) or not isinstance(text, str) or "{" in text or len(text) > 1200 or not re.search(r"\d", text): return r
        if not unread.search(str(r.get("summary") or r.get("explanation") or r.get("answer") or "")) and (r["verdict"] == "Unclear" or not passed_over(text, r)): return r
        f = ask_reader(text, book)
        if not f or not outranks(r, f): return r
        mark = {"read_by": "language model, checked and worked out in code"}
        if route == "/invoice-match": return {**r, **{x: v for x, v in f.items() if x != "summary"}, **mark}
        if route == "/disruption-cost": return {**r, "providers": [], "suppliers": [], "clauses": [], **f, "reason": f["summary"], "answer": f"{f['verdict']}: {f['summary']}", "engine": "reader", **mark}
        return {**r, **{x: v for x, v in f.items() if x != "summary"}, "answer": f["summary"], **mark}
    return go

def unpack(body, keys=("contracts", "lasts_hours")):
    """The request when it arrives as JSON inside one text field, as some callers send it through Telegraph. `keys` name the fields that mark it."""
    if body.get(keys[0]) and not (isinstance(body[keys[0]], str) and body[keys[0]].lstrip().startswith("{")): return body
    for k in ("contract", "question", "query", "prompt", "text", "ledger", "invoice", *keys):
        v = body.get(k)
        if isinstance(v, str) and "{" in v:
            i = v.index("{")
            try: got, end = json.JSONDecoder().raw_decode(v[i:])
            except ValueError: continue
            if isinstance(got, dict) and any(got.get(x) for x in keys):
                asked = (v[:i] + " " + v[i + end:]).strip()  # a question written around the JSON still counts
                return {**{"question": asked}, **got} if asked else got
        elif isinstance(v, dict) and any(v.get(x) for x in keys): return v
    return body

def documents(body, c):
    """Invoice, ledger, order and receipt as sent: one text, several texts, or JSON objects. No field that was sent is left out."""
    parts = {k: v for k, v in body.items() if v and k not in ("query", "question", "prompt", "text", "contract")}
    if len(parts) < 2 or not all(isinstance(v, str) for v in parts.values()): return c or (next(iter(parts.values())) if len(parts) == 1 and isinstance(next(iter(parts.values())), str) else body or "")
    said = [c] if c and c not in parts.values() else []
    for k, v in parts.items():
        if not any(v.strip() in x for x in said): said.append(v if re.match(rf"(?i)\W*(?:{k}|PO\b|GRN\b|INV\b)", v) else f"{k.replace('_', ' ').capitalize()}: {v}")
    return " ".join(x if x.rstrip().endswith((".", "?")) else x.rstrip() + "." for x in said)

LOG_DIR = os.environ.get("MINER_LOG", "/var/log/contract-triggers")
VERSION = "contract-triggers/1.0"
MAX_CHARS = 20000
ROUTES = {"/contract-triggers": ("contract", labelled(spoken(audit, CONTRACT))), "/cyber-reporting": ("question", check), "/disruption-cost": ("question", spoken(cost, COST)), "/invoice-match": ("ledger", spoken(reconcile, INVOICE)),
          "/return-policy": ("question", spoken(check_return)), "/delivery-window": ("question", spoken(check_delivery)), "/fare-rules": ("question", spoken(check_fare)),
          "/server-uptime": ("question", spoken(check_uptime)), "/email-security": ("question", spoken(check_email)), "/cve-lookup": ("question", spoken(check_cve))}
if not os.environ.get("MORE_MINERS"):  # deploy/setup.sh sets it
    for r in ("/return-policy", "/delivery-window", "/fare-rules", "/server-uptime", "/email-security", "/cve-lookup"): del ROUTES[r]
# Other fields Telegraph may fill for these Intents. They are added to the question when it does not already contain them.
EXTRA = {"/return-policy": ("retailer", "policy"), "/delivery-window": ("carrier", "route"), "/fare-rules": ("fare",), "/server-uptime": ("url", "host"), "/email-security": ("domain", "record_type"), "/cve-lookup": ("cve", "cve_id")}
EXTRA = {r: f for r, f in EXTRA.items() if r in ROUTES}
VERSIONS = {"/cyber-reporting": "cyber-reporting/1.0", "/disruption-cost": "disruption-cost/1.0", "/invoice-match": "invoice-match/1.0", **{r: r[1:] + "/1.0" for r in EXTRA}}

# Each Miner gets the reader only after it did better with it than without it on questions neither had seen.
READS = set(filter(None, os.environ.get("READER_ROUTES", ",".join(OPEN)).split(",")))
for _r in READS & set(ROUTES) & set(OPEN): ROUTES[_r] = (ROUTES[_r][0], helped(_r, ROUTES[_r][1]))

def _file(name):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), name), "rb") as f: return f.read()
PAGES = {"": ("text/html; charset=utf-8", _file("page.html")), "/incident.json": ("application/json", _file("incident.json"))}

def now(): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def log(rec):
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "requests.ndjson"), "a") as f: f.write(json.dumps(rec) + "\n")
    except OSError:
        pass

_status = (0.0, None)
def status():
    """Counts from the request log. It holds no request text, and is worked out at most once a minute."""
    global _status
    if time.time() - _status[0] < 60 and _status[1]: return _status[1]
    by, days, first = {}, {}, None
    try:
        with open(os.path.join(LOG_DIR, "requests.ndjson")) as f:
            for line in f:
                try: r = json.loads(line)
                except ValueError: continue
                first = first or r["t"]; b = by.setdefault(r.get("route", "/contract-triggers"), {"ms": [], "errors": 0, "requests": 0}); b["requests"] += 1; days[r["t"][:10]] = days.get(r["t"][:10], 0) + 1
                if "error" in r: b["errors"] += 1
                else: b["ms"].append(r.get("ms", 0))
    except OSError: pass
    def row(b):
        m = sorted(b["ms"]); at = lambda q: m[min(len(m) - 1, int(q * len(m)))] if m else None
        return {"requests": b["requests"], "failed": b["errors"], "median_ms": at(0.5), "p95_ms": at(0.95), "slowest_ms": m[-1] if m else None}
    out = {"since": first, "as_of": now(), "services": {k: row(b) for k, b in sorted(by.items())}, "requests_by_day": days,
           "note": "Every answered or failed request, our own tests included. Times are the server's own working time, without the network. Requests refused for bad input are not counted."}
    _status = (time.time(), out); return out

class H(BaseHTTPRequestHandler):
    server_version = VERSION
    timeout = 30
    def log_message(self, *a): pass
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", "application/json"), ("Content-Length", str(len(b))), ("Access-Control-Allow-Origin", "*")): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)
    def _page(self, kind, body):
        self.send_response(200)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-cache"), ("X-Content-Type-Options", "nosniff"), ("Access-Control-Allow-Origin", "*")): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def do_OPTIONS(self):
        self.send_response(204)
        for k, v in (("Access-Control-Allow-Origin", "*"), ("Access-Control-Allow-Headers", "Content-Type"), ("Access-Control-Allow-Methods", "GET, POST, OPTIONS")): self.send_header(k, v)
        self.end_headers()
    def _answer(self, route, text, **more):
        field, run = ROUTES[route]
        if not text.strip(): return self._send(400, {"error": f"missing '{field}'"})
        if len(text) > MAX_CHARS: return self._send(413, {"error": f"{field} must be at most {MAX_CHARS} characters"})
        t0 = time.time(); base = {"t": now(), "route": route, "sha256": hashlib.sha256(text.encode()).hexdigest(), "chars": len(text), "text": text[:4000], "ua": self.headers.get("User-Agent", "")[:80]}
        if self.headers.get("X-Keep-Text", "").lower() == "no": del base["text"]
        try: r = run(text, **more)
        except Exception as e:
            log({**base, "error": repr(e)[:200]})
            return self._send(500, {"error": "the text could not be read; send what happened and when in short sentences"})
        r["as_of"] = base["t"]; r["miner"] = VERSIONS.get(route, VERSION)
        log({**base, "verdict": r["verdict"], "engine": r.get("engine"), **({"read_by": "model"} if r.get("read_by") else {}), "ms": int(1000 * (time.time() - t0))})
        self._send(200, r)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query); p = u.path.rstrip("/")
        if p in PAGES: return self._page(*PAGES[p])
        if p == "/health": return self._send(200, {"ok": True, "miner": VERSION})
        if p == "/status": return self._send(200, status())
        if p in EXTRA and not (q.get("question") or q.get("query") or q.get("q")): return self._answer(p, "\n".join(f"{k.replace('_', ' ')}: {q[k][0]}" for k in EXTRA[p] if q.get(k)))
        if p in ROUTES: return self._answer(p, (q.get("contract") or q.get("ledger") or q.get("question") or q.get("query") or q.get("q") or [""])[0])
        self._send(404, {"error": "not found"})
    def do_POST(self):
        route = urllib.parse.urlparse(self.path).path.rstrip("/")
        if route not in ROUTES: return self._send(404, {"error": "not found"})
        try: n = int(self.headers.get("Content-Length") or 0)
        except ValueError: return self._send(400, {"error": "bad Content-Length"})
        if not 0 <= n <= 200_000: return self._send(413, {"error": "body too large (max 200000 bytes)"})
        raw = self.rfile.read(n)
        try: body = json.loads(raw or b"{}")
        except ValueError: body = {"contract": raw.decode("utf-8", "replace")}
        if not isinstance(body, dict): return self._send(400, {"error": "send a JSON object"})
        if route in ("/disruption-cost", "/contract-triggers"): body = unpack(body)
        if route in ("/disruption-cost", "/contract-triggers"):
            for k in ("contracts", "lasts_hours"):  # a list sent as text
                try: body = {**body, k: json.loads(body[k])} if isinstance(body.get(k), str) else body
                except ValueError: pass
            f, k = body.get("facts"), next((k for k in ("contract", "question", "query", "prompt", "text") if isinstance(body.get(k), str) and body[k].strip()), None)
            if k and isinstance(f, str) and f.strip() and f not in body[k]: body = {**body, k: f"{body[k].strip()} {f.strip()}"}  # what happened, sent beside the terms
        if route in EXTRA: body = unpack(body, (*EXTRA[route], "question"))
        if route == "/invoice-match":  # only documents sent as text; structured ones are read by the engine itself
            got = unpack(body, ("ledger",))
            if got is not body and all(isinstance(v, str) for v in got.values()): body = got
        if route == "/contract-triggers" and body.get("contracts"):
            cs = body["contracts"]
            if not (isinstance(cs, list) and len(cs) == 1 and isinstance(cs[0], dict) and isinstance(cs[0].get("terms"), str)): return self._send(400, {"error": "send one contract here, or several contracts to /disruption-cost"})
            body = {"contract": f"{cs[0]['terms']} {body.get('question') or ''}".strip()}
        cs, hs = body.get("contracts"), body.get("lasts_hours")
        if route == "/disruption-cost" and (cs or hs):
            if cs is not None and not (isinstance(cs, list) and 0 < len(cs) <= 20 and all(isinstance(x, dict) and isinstance(x.get("terms"), str) for x in cs)): return self._send(400, {"error": "contracts must be a list of 1 to 20 objects with supplier and terms"})
            if hs is not None and not (isinstance(hs, list) and 0 < len(hs) <= 10 and all(type(x) in (int, float) and 0 < x <= 8784 for x in hs)): return self._send(400, {"error": "lasts_hours must be a list of 1 to 10 numbers of hours, up to 8784"})
            q = str(next((body[k] for k in ("question", "contract", "query") if body.get(k)), "") or "What does the disruption cost?")
            if not cs: q += " What is owed if the disruption lasts " + " or ".join(f"{x:g} hours" for x in hs) + "?"
            if len(q) + sum(len(x["terms"]) for x in cs or []) > MAX_CHARS: return self._send(413, {"error": f"the terms must be at most {MAX_CHARS} characters in all"})
            return self._answer(route, q, contracts=cs, lasts=hs)
        c = next((body[k] for k in ("contract", "ledger", "query", "question", "prompt", "text") if body.get(k)), "")
        if route in EXTRA:
            c = c if isinstance(c, str) else json.dumps(c)
            more = [f"{k.replace('_', ' ')}: {body[k]}" for k in EXTRA[route] if isinstance(body.get(k), (str, int)) and str(body[k]).strip() and str(body[k]).lower() not in c.lower()]
            c = "\n".join([c] * bool(c) + more)
        if route == "/invoice-match": c = documents(body, c)
        self._answer(route, json.dumps(c) if isinstance(c, (list, dict)) else str(c))

class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # the default of 5 made bursts wait more than a second

if __name__ == "__main__":
    if "/cve-lookup" in ROUTES: threading.Thread(target=keep_kev, daemon=True).start()
    Server(("127.0.0.1", int(os.environ.get("PORT", "8090"))), H).serve_forever()
