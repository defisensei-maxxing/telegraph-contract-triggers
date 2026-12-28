"""Three checks read live when asked: is a site up, is a domain protected from email spoofing, how serious is a CVE.

Standard library only. The uptime probe connects only to public addresses, on ports 80 and 443. Every answer
says what was read and when; a source that cannot be reached is reported as unreachable, never as a pass.
"""
import concurrent.futures as cf, datetime as dt, http.client, ipaddress, json, re, socket, ssl, threading, time, urllib.parse, urllib.request
from dates import say

UA = "sensei-miners/1.0 (+https://github.com/defisensei-maxxing/telegraph-contract-triggers)"
POOL = cf.ThreadPoolExecutor(16)
_cache, _lock = {}, threading.Lock()

def stamp(): return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def fetch_json(url, timeout=8, headers=None, keep=0):
    """The JSON at a fixed public source, kept for `keep` seconds."""
    with _lock:
        hit = _cache.get(url)
        if hit and time.time() - hit[0] < keep: return hit[1]
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})}), timeout=timeout) as r: d = json.loads(r.read(20_000_000))
    if keep:
        with _lock:
            if len(_cache) > 500: _cache.clear()
            _cache[url] = (time.time(), d)
    return d

HOST = r"(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+(?:xn--[a-z0-9-]{2,59}|[a-z]{2,63})"
FILE = r"(?i)\.(?:pdf|txt|csv|json|html?|js|py|png|jpe?g|docx?|xlsx?|zip|exe)$"
def hosts(t): return [m.group(0).lower().rstrip(".") for m in re.finditer(rf"(?i)(?<![\w.-]){HOST}(?![\w-])", t)]

# ---- is it up

def public_ips(host):
    found = []
    for *_, sa in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(sa[0].split("%")[0]); ip = getattr(ip, "ipv4_mapped", None) or ip
        if str(ip) not in found: found.append(str(ip))
    bad = [i for i in found if not ipaddress.ip_address(i).is_global or ipaddress.ip_address(i).is_multicast]
    if bad: raise PermissionError("private")
    return sorted(found, key=lambda i: ":" in i)

def probe(scheme, host, port, path, timeout=6):
    """One request to an address checked to be public. The name is resolved once and the socket goes to that address."""
    t0 = time.perf_counter(); ip = public_ips(host)[0]; t1 = time.perf_counter()
    s = socket.create_connection((ip, port), timeout=timeout); t2 = time.perf_counter(); days = None
    try:
        if scheme == "https":
            s = ssl.create_default_context().wrap_socket(s, server_hostname=host)
            days = int((ssl.cert_time_to_seconds(s.getpeercert()["notAfter"]) - time.time()) // 86400)
        t3 = time.perf_counter(); c = http.client.HTTPConnection(host, port, timeout=timeout); c.sock = s
        c.request("GET", path, headers={"User-Agent": UA, "Accept": "*/*", "Connection": "close"}); r = c.getresponse(); t4 = time.perf_counter()
        return {"status": r.status, "location": r.getheader("Location"), "ip": ip, "dns_ms": round((t1 - t0) * 1000), "connect_ms": round((t2 - t1) * 1000), "tls_ms": round((t3 - t2) * 1000) if scheme == "https" else None, "first_byte_ms": round((t4 - t3) * 1000), "total_ms": round((t4 - t0) * 1000), "certificate_days_left": days}
    finally: s.close()

def _try(scheme, host, port, path):
    try: return probe(scheme, host, port, path)
    except PermissionError: raise
    except ssl.SSLCertVerificationError as e: return {"error": f"the TLS certificate was refused ({e.verify_message or 'not valid'})", "kind": "certificate"}
    except ssl.SSLError: return {"error": "the TLS handshake failed", "kind": "tls"}
    except socket.gaierror: return {"error": "the name does not resolve in DNS", "kind": "dns"}
    except (TimeoutError, socket.timeout): return {"error": "no answer within 6 seconds", "kind": "timeout"}
    except ConnectionRefusedError: return {"error": "the connection was refused", "kind": "refused"}
    except (OSError, http.client.HTTPException) as e: return {"error": f"the connection failed ({type(e).__name__})", "kind": "error"}

def sample_stat(text):
    """A percentile, median or mean of timings listed in the text, for the region asked about. None if there is no list."""
    groups = [(m.group(1), [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", m.group(2))]) for m in re.finditer(r"[\"']?([A-Za-z][\w .()/-]{1,60}?)[\"']?\s*[:=]\s*\[([\d\s.,-]+)\]", text)]
    groups = [g for g in groups if len(g[1]) > 1]; ask = text[:text.index("[")] if "[" in text else text
    p = re.search(r"(?i)\bp(\d{2}(?:\.\d+)?)\b|\b(\d{1,2}(?:\.\d+)?)(?:st|nd|rd|th)[- ]percentile", ask); other = re.search(r"(?i)\b(median|average|mean|max(?:imum)?|min(?:imum)?|slowest|fastest)\b", ask)
    if not groups or not (p or other): return None
    head = re.split(r"[{\[]", text)[0].lower(); named = [g for g in groups if g[0].lower() in head] or [g for g in groups if re.sub(r"\s*\(.*", "", g[0]).lower() in head]
    if len(named) != 1 and len(groups) > 1: return _up("Unclear", None, None, "The text lists more than one sample and does not say which one to use.", 0.4, missing=["which region or sample"])
    label, v = (named or groups)[0]; v = sorted(v); n = len(v); unit = " ms" if re.search(r"(?i)\bms\b|millisecond", text) else " s" if re.search(r"(?i)\bseconds?\b", text) else ""
    if p:
        q = float(p.group(1) or p.group(2)); k = max(1, -int(-(q * n / 100) // 1)); x = v[k - 1]; how = f"nearest rank: position {k} of {n} sorted values"; what = f"p{q:g}"
    else:
        w = other.group(1).lower(); what = w; how = f"{n} values"
        x = (v[(n - 1) // 2] + v[n // 2]) / 2 if w == "median" else sum(v) / n if w in ("average", "mean") else v[-1] if w[:3] == "max" or w == "slowest" else v[0]
    r = _up("Computed", None, None, f"The {what} for {label} is {round(x, 2):g}{unit} ({how}). The sample runs from {v[0]:g} to {v[-1]:g}{unit}. This comes from the figures in the request; no live check was made.", 0.95)
    return {**r, "value": round(x, 2), "sample_size": n}

def past_date(text):
    """A date before today that the question asks about, or None."""
    from dates import found_dates, say
    today = dt.datetime.now(dt.timezone.utc).date(); t = re.sub(r"https?://\S+", " ", text)
    if not re.search(r"(?i)\b(?:did|was|were|had|on|yesterday|as of|between)\b|\d{4}-\d\d-\d\d", t): return None
    if re.search(r"(?i)\b(?:last|past|yesterday|previous) (?:night|week|month|year|\d+ (?:hours|days))\b|\byesterday\b", t): return "the period you ask about"
    d = next((d for *_, d, given in found_dates(t, today) if given and d < today), None)
    return say(d) if d else None

NAMES = {"github": "github.com", "gitlab": "gitlab.com", "google": "google.com", "gmail": "mail.google.com", "youtube": "youtube.com", "netflix": "netflix.com", "facebook": "facebook.com", "instagram": "instagram.com", "whatsapp": "web.whatsapp.com", "twitter": "x.com", "reddit": "reddit.com",
         "wikipedia": "wikipedia.org", "discord": "discord.com", "slack": "slack.com", "spotify": "spotify.com", "paypal": "paypal.com", "amazon": "amazon.com", "linkedin": "linkedin.com", "tiktok": "tiktok.com", "twitch": "twitch.tv", "chatgpt": "chatgpt.com", "openai": "openai.com",
         "cloudflare": "cloudflare.com", "stripe": "stripe.com", "shopify": "shopify.com", "dropbox": "dropbox.com", "ebay": "ebay.com", "etsy": "etsy.com", "netlify": "netlify.com", "vercel": "vercel.com", "microsoft": "microsoft.com", "figma": "figma.com", "bbc": "bbc.co.uk", "npm": "npmjs.com"}
def named(text):
    """A well-known site called by its name alone gets its address: 'is github working?'."""
    if hosts(text) or re.search(r"://|localhost|(?:\d{1,3}\.){3}\d", text): return text
    got = {w.lower() for w in re.findall(r"[A-Za-z]+", text)} & set(NAMES)
    if len(got) != 1: return text
    k = got.pop(); return re.sub(rf"(?i)\b{k}\b", NAMES[k], text, count=1)

def check_uptime(text, probes=3):
    text = named(text)
    s = sample_stat(text)
    if s: return s
    r = _check_uptime(text, probes); d = past_date(text) if r["checked_at"] else None
    if d:
        r["answer"] = f"A live check cannot confirm what happened on {d}; only a monitoring record from then can. What it shows now: " + r["answer"] if d != "the period you ask about" else "A live check cannot confirm the past; only a monitoring record from then can. What it shows now: " + r["answer"]
        r["missing"] = [*r["missing"], "a monitoring record for the date asked about"]
        if re.search(r"(?i)^\W*(?:did|was|were|had)\b", text.strip()): r["verdict"], r["is_up"], r["confidence"] = "Unclear", None, 0.5
    if r["certificate_days_left"] is not None and re.search(r"(?i)\bcert\w*|\bssl\b", text) and "certificate expires" not in r["answer"]:
        n = r["certificate_days_left"]; end = dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(n); r["answer"] = f"The TLS certificate has {n} day{'' if n == 1 else 's'} left, so it runs out around {say(end)}. " + r["answer"]
    if r["timings_ms"] and re.search(r"(?i)timing|\btls\b|\bconnect\b|latency|numbers|phase|breakdown", text):
        r["answer"] += " Timings: " + ", ".join(f"{k.replace('_', ' ').replace('dns', 'DNS').replace('tls', 'TLS')} {v} ms" for k, v in r["timings_ms"].items()) + f", total {r['response_ms']} ms."
    return r

def _check_uptime(text, probes=3):
    m = re.search(rf"(?i)\b(https?)://({HOST}|\d{{1,3}}(?:\.\d{{1,3}}){{3}}|\[[0-9a-f:]+\]|localhost)(?::(\d+))?(/[^\s\"'<>)\]]*)?", text)
    if m: scheme, host, port, path = m.group(1).lower(), m.group(2).lower().strip("[]"), int(m.group(3) or 0), (m.group(4) or "/").rstrip(".,;?!") or "/"
    else:
        hs = [h for h in hosts(text) if not re.search(FILE, h)]
        ip = re.search(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", text)
        if not hs and not ip: return _up("Unclear", None, None, "No web address or host name was given.", 0.3, missing=["the website or host to check"])
        scheme, host, path = "https", hs[0] if hs else ip.group(0), "/"
        port = re.search(rf"(?i){re.escape(host)}:(\d{{1,5}})\b", text); port = int(port.group(1)) if port else 0
    port = port or (443 if scheme == "https" else 80); url = f"{scheme}://{host}{'' if port in (80, 443) else f':{port}'}{path}"
    if port not in (80, 443): return _up("Unclear", None, url, "Only the standard web ports, 80 and 443, are checked.", 0.3, missing=["an address on port 80 or 443"])
    note = ""; checked = stamp()
    try:
        first = _try(scheme, host, port, path)
        if not m and first.get("kind") in ("refused", "timeout", "tls"):
            plain = _try("http", host, 80, path)
            if "status" in plain: scheme, port, first, url, note = "http", 80, plain, f"http://{host}{path}", " It answers over plain HTTP only, not HTTPS."
        rs = [first] + list(POOL.map(lambda _: _try(scheme, host, port, path), range(probes - 1)))
    except PermissionError: return _up("Unclear", None, url, "This name points to a private or reserved address, which is not checked.", 0.3, missing=["a public address"])
    good = [r for r in rs if "status" in r]; up = [r for r in good if r["status"] < 500]
    if good:
        r = sorted(good, key=lambda x: x["total_ms"])[len(good) // 2]; st = r["status"]
        what = "is up" if up and len(up) == len(rs) else "is unstable" if up else "is reachable but failing"
        meaning = " The server is running but refused this request." if st in (401, 403, 429) else " The server is running, but this page was not found." if st in (404, 410) else f" It redirects to {r['location'][:200]}." if 300 <= st < 400 and r["location"] else ""
        a = f"{host} {what}: {len(up)} of {len(rs)} requests answered normally, HTTP {st}, {r['total_ms']} ms in total.{meaning}{note}"
        if r["certificate_days_left"] is not None and r["certificate_days_left"] < 14: a += f" Its TLS certificate expires in {r['certificate_days_left']} days."
        return _up("Up" if up else "Down", bool(up), url, a + f" Checked from London at {checked}; this is one moment, not a history.", 0.95 if len(up) in (0, len(rs)) else 0.7, checked, r, len(up), len(rs))
    why = rs[0]["error"]; k = rs[0].get("kind")
    a = f"{host} {'answers but is not safely reachable' if k == 'certificate' else 'is down from here'}: {why}, in {len(rs)} of {len(rs)} tries. Checked from London at {checked}; a problem on the path from this one place would look the same."
    return _up("Down", False, url, a, 0.9 if k in ("dns", "certificate", "refused") else 0.75, checked, {"error": why}, 0, len(rs))

def _up(verdict, is_up, url, answer, conf, checked=None, r=None, ok=None, n=None, missing=()):
    r = r or {}
    return {"is_up": is_up, "url": url, "status_code": r.get("status"), "response_ms": r.get("total_ms"), "timings_ms": {k: r[k + "_ms"] for k in ("dns", "connect", "tls", "first_byte") if r.get(k + "_ms") is not None} or None, "probes_ok": ok, "probes": n,
            "certificate_days_left": r.get("certificate_days_left"), "error": r.get("error"), "checked_at": checked, "checked_from": "London, UK", "verdict": verdict, "answer": answer, "confidence": conf, "missing": list(missing), "engine": "uptime"}

# ---- email security

RESOLVERS = [("Cloudflare", "https://cloudflare-dns.com/dns-query"), ("Google", "https://dns.google/resolve")]
RCODE = {0: "NOERROR", 1: "FORMERR", 2: "SERVFAIL", 3: "NXDOMAIN", 4: "NOTIMP", 5: "REFUSED"}
TYPES = {"A": 1, "NS": 2, "CNAME": 5, "SOA": 6, "MX": 15, "TXT": 16, "AAAA": 28, "CAA": 257}

def dns(name, rtype):
    """(status or None, [answers], resolver): the second resolver is asked when the first fails or cannot say."""
    out = (None, [], None)
    for who, base in RESOLVERS:
        try: d = fetch_json(f"{base}?{urllib.parse.urlencode({'name': name, 'type': rtype})}", 5, {"Accept": "application/dns-json"})
        except Exception: continue
        vals = [a["data"] for a in d.get("Answer", []) if a.get("type") == TYPES[rtype]]
        if rtype == "TXT": vals = ["".join(re.findall(r'"((?:[^"\\]|\\.)*)"', v)) or v.strip('"') for v in vals]
        out = (d.get("Status"), vals, who)
        if out[0] in (0, 3): return out
    return out

def spf_lookups(rec, depth=0, seen=None):
    """DNS lookups an SPF record causes. More than 10 makes receivers fail it."""
    seen = seen if seen is not None else set(); n = 0
    for term in rec.split()[1:]:
        q = term.lstrip("+-~?").lower()
        if re.match(r"(?:a|mx|ptr|exists)(?:[:/]|$)", q): n += 1
        inc = re.match(r"(?:include:|redirect=)([^\s]+)", q)
        if inc:
            n += 1
            if "%" not in inc.group(1) and inc.group(1) not in seen and depth < 6 and len(seen) < 25:
                seen.add(inc.group(1)); sub = next((x for x in dns(inc.group(1), "TXT")[1] if x.lower().startswith("v=spf1")), None)
                if sub: n += spf_lookups(sub, depth + 1, seen)
    return n

SELECTORS = ["google", "selector1", "selector2", "default", "k1", "k2", "s1", "s2", "dkim", "mail", "smtp", "mxvault", "zoho", "protonmail", "fm1"]

BRANDS = {"instagram": ["instagram.com", "mail.instagram.com"], "facebook": ["facebook.com", "facebookmail.com"], "microsoft": ["microsoft.com", "office.com", "outlook.com"], "office 365": ["microsoft.com", "office.com"], "google": ["google.com"], "gmail": ["google.com"], "apple": ["apple.com"], "icloud": ["apple.com", "icloud.com"], "paypal": ["paypal.com"], "amazon": ["amazon.com", "amazon.co.uk"], "netflix": ["netflix.com"],
          "linkedin": ["linkedin.com"], "docusign": ["docusign.com", "docusign.net"], "dropbox": ["dropbox.com", "dropboxmail.com"], "github": ["github.com"], "whatsapp": ["whatsapp.com"], "coinbase": ["coinbase.com"], "binance": ["binance.com"], "chase": ["chase.com"], "wells fargo": ["wellsfargo.com"], "dhl": ["dhl.com"], "fedex": ["fedex.com"], "ups": ["ups.com"], "usps": ["usps.com"], "hsbc": ["hsbc.com", "hsbc.co.uk"], "barclays": ["barclays.co.uk", "barclays.com"],
          "square": ["squareup.com", "square.com"], "stripe": ["stripe.com"], "saudia": ["saudia.com"], "emirates": ["emirates.com", "emirates.email"], "qatar airways": ["qatarairways.com", "qatarairways.com.qa"], "british airways": ["ba.com", "britishairways.com"], "delta air lines": ["delta.com"], "lufthansa": ["lufthansa.com"], "qantas": ["qantas.com", "qantas.com.au"],
          "adobe": ["adobe.com"], "zoom": ["zoom.us", "zoom.com"], "slack": ["slack.com"], "spotify": ["spotify.com"], "ebay": ["ebay.com", "ebay.co.uk"], "shopify": ["shopify.com"], "steam": ["steampowered.com"], "booking.com": ["booking.com"], "airbnb": ["airbnb.com"], "citibank": ["citi.com", "citibank.com"], "bank of america": ["bankofamerica.com", "bofa.com"], "american express": ["americanexpress.com", "aexp.com"], "revolut": ["revolut.com"], "royal mail": ["royalmail.com"], "salesforce": ["salesforce.com"], "okta": ["okta.com"], "atlassian": ["atlassian.com"]}
RISKY = {"iso": "a disc image, which can carry a hidden program past the usual download warnings", "img": "a disc image, which can carry a hidden program past the usual download warnings", "exe": "a program", "scr": "a program", "msi": "an installer", "js": "a script", "vbs": "a script", "hta": "a script", "bat": "a script", "ps1": "a script", "lnk": "a shortcut that can run commands", "html": "a web page, often a fake sign-in form", "htm": "a web page, often a fake sign-in form", "zip": "an archive, which hides what is inside from mail filters", "rar": "an archive, which hides what is inside from mail filters", "7z": "an archive, which hides what is inside from mail filters", "docm": "a document with macros", "xlsm": "a workbook with macros"}
FREE = r"(?i)^(?:gmail|googlemail|outlook|hotmail|live|yahoo|ymail|proton(?:mail)?|aol|gmx|icloud|mail|yandex|tutanota)\.\w+(?:\.\w+)?$"
LURE = [(r"log ?in|sign ?in|password|credential", "asks for a sign-in"), (r"confirm your identity|verify your (?:identity|account)|account verification", "asks to confirm an identity"), (r"download|attachment|open the", "asks to open or download something"), (r"wire|payment|invoice|gift cards?|bank details|transfer|credit card|card (?:number|details)", "asks for money or payment details"), (r"voucher|prize|reward|discount|exclusive|winner|refund due", "offers something to tempt the reader"),
        (r"urgent|immediately|avoid (?:deletion|suspension|closure)|flagged|suspend\w*|within \d+ hours|quota|maintain service", "presses for quick action")]

def triage(text):
    """Is a described message genuine? Reads the sender's domain, the name shown and the SPF, DKIM and DMARC results. None if no message is described."""
    t = re.sub(r"\s+", " ", text); frm = re.search(rf"(?i)[\w.+-]+@({HOST})", re.sub(r"(?i)\b(?:reply-?to|return-?path)\b[^@]{{0,30}}[\w.+-]+@\S+".replace("{{", "{").replace("}}", "}"), " ", t)) or re.search(rf"(?i)\bsender(?:'s)?(?: domain| address)?(?: is|:)? ?['\"“]?({HOST})", t)
    res = {m.group(1).lower(): m.group(2).lower() for m in re.finditer(r"(?i)\b(spf|dkim|dmarc)\b\s*(?:=|:|is |was |shows? |result |check )?\s*\(?(pass|fail|softfail|none|neutral)\w*", t)}
    for m in re.finditer(r"(?i)\b(spf|dkim|dmarc)(?:,? (?:and|&) |, |/)(spf|dkim|dmarc)(?:(?:,? and |/)(dmarc))? (?:both |all )?(?:are |is )?(pass|fail)\w*", t):
        for k in m.groups()[:3]:
            if k: res[k.lower()] = m.group(4).lower()
    if not frm or not re.search(r"(?i)\b(?:e-?mail|message|sender|display name|from)\b", t) or not (re.search(r"(?i)display name|the body|says|asks you|link points|claims to be|pretend|is this (?:a )?(?:spoof|phish|legit|genuine|real|scam)|threat|suspicious|lookalike|receives an e?-?mail|\battachment\b|\bsubject\b|(?:should|can) (?:the |i |we |they )?(?:\w+ )?trust this", t)): return None
    dom = frm.group(1).lower(); shown = " ".join(re.findall(r"(?i)display name (?:is |of |reads |shows )?['\"“]([^'\"”]{2,60})|from:? ['\"“]([^'\"”@]{2,60})['\"”]", t) and [x for m in re.findall(r"(?i)display name (?:is |of |reads |shows )?['\"“]([^'\"”]{2,60})|from:? ['\"“]([^'\"”@]{2,60})['\"”]", t) for x in m if x])
    real = lambda ds: any(dom == d or dom.endswith("." + d) for d in ds)
    flat = re.sub(r"[^a-z0-9]", "", dom.rsplit(".", 1)[0].replace("0", "o").replace("1", "l")); brand = next((b for b in BRANDS if re.search(rf"(?i)\b{b}\b", shown) or b.replace(" ", "") in flat), None)
    said = re.search(rf"(?i)\breal\b[^.]{{0,60}}?(?:from|is|use)\s+['\"“]?({HOST})", t); owners = [said.group(1).lower()] if said else BRANDS.get(brand, []); fake = bool(owners) and not real(owners) or bool(re.search(r"(?i)\blookalike|look-alike", t)) and not real(owners)
    lures = [w for r, w in LURE if re.search(rf"(?i)\b(?:{r})\b", t)]; bad = [k.upper() for k in ("spf", "dkim", "dmarc") if res.get(k) in ("fail", "softfail")]; ok = [k.upper() for k in ("spf", "dkim", "dmarc") if res.get(k) == "pass"]
    links = [h for h in hosts(re.sub(r"[\w.+-]+@\S+", " ", t)) if h != dom and not (owners and any(h == o or h.endswith("." + o) for o in owners))]
    files = list(dict.fromkeys(m.group(1).lower() for m in re.finditer(rf"(?i)[\w-]+\.({'|'.join(RISKY)})\b(?![\w./-])", t) if not re.search(rf"(?i)https?://\S*$", t[:m.start()])))
    reply = re.search(rf"(?i)\breply-?to\b[^@]{{0,30}}[\w.+-]+@({HOST})", t); reply = reply.group(1).lower() if reply and reply.group(1).lower() != dom and not dom.endswith("." + reply.group(1).lower()) else None
    extra = []
    if files: extra.append(f"the attachment is a .{files[0]} file, {RISKY[files[0]]}")
    if reply: extra.append(f"replies go to {reply}, " + ("a free mail service, " if re.search(FREE, reply) else "") + f"not to {dom}")
    why = []; who = {"paypal": "PayPal", "linkedin": "LinkedIn", "github": "GitHub", "docusign": "DocuSign", "whatsapp": "WhatsApp", "dhl": "DHL", "ups": "UPS", "usps": "USPS", "hsbc": "HSBC", "ebay": "eBay", "fedex": "FedEx"}.get(brand, (brand or "").title()) if brand else "the organisation it names"
    if fake:
        why.append(f"{dom} is not {who}'s domain" + (f" ({owners[0]})" if owners else "") + ", it only contains the name")
        if ok: why.append(f"{' and '.join(ok)} passing proves only that the mail was sent with the approval of whoever controls {dom}, not that {who} sent it")
        if lures or extra: why.append("; ".join(extra + ["the message " + " and ".join(lures[:3])] * bool(lures)))
        else: why.append("")
        exact = f" It is a lookalike domain with a borrowed display name, which is impersonation, rather than forgery of {owners[0] if owners else 'the real domain'} itself."
        v, act, conf = "Phishing", f"Treat it as phishing. Do not click, reply or sign in. Report it, block {dom}, and open {who}'s site or app yourself to check the account. If anyone entered a password, change it and turn on two-step sign-in.", 0.95
        why = [x for x in why if x]; a = f"High risk, not to be trusted. Treat this as phishing: {why[0]}." + "".join(f" {x[0].upper() + x[1:]}." for x in why[1:]) + exact + " " + act.split(". ", 1)[1]
    elif bad:
        dm = res.get("dmarc") in ("fail",)
        a = f"Treat this as {'probably spoofed' if dm else 'suspicious'}: high risk until checked. The address shows {dom}, but {' and '.join(bad)} failed" + (f", so the mail is not proven to come from {dom}" if dm else "") + "."
        if ok and dm: a += f" {' and '.join(ok)} passing does not rescue it: with DMARC failing, the domain that passed does not match the one shown in From, or the check would have succeeded." if "SPF" in ok else ""
        a += " A display name, address or link that looks right can be forged, so a match is not proof." + (f" The message also {' and '.join(lures[:2])}." if lures else "") + f" Forwarding or a faulty mail set-up can cause the same result, so it is not certain. Do not open the file or link; go to {dom} by typing the address, or call the number on your card or contract, and report the message."
        v, conf = "Suspicious", 0.9; act = "Do not open it; verify by a known channel and report it."
    elif not real(owners) and (extra or len(lures) > 1 or lures and "DMARC" not in ok):
        high = bool(extra) or len(lures) > 1 and "DMARC" not in ok
        a = f"{'High' if high else 'Medium'} risk: treat this as likely phishing. " + "; ".join(extra + ["the message " + " and ".join(lures[:3])] * bool(lures)).capitalize().replace("reply-to", "Reply-To") + "."
        a += (f" {' and '.join(ok)} passing proves only that whoever controls {dom} approved the mail. It says nothing about whether that owner is honest or is who the display name says." if ok else f" No SPF, DKIM or DMARC result is given, so nothing shows that the mail really came from {dom}.")
        a += " Do not open the file, use the link or reply. Contact the organisation through an address you find yourself, and report the message. The text alone cannot prove intent."
        v, conf, act = "Phishing" if high else "Suspicious", 0.85, "Do not open, click or reply; check with the organisation by a channel you already know, and report it."
    elif ok and "DMARC" in ok:
        a = f"The mail is authenticated as coming from {dom}: {' and '.join(ok)} passed." + (f" That is {who}'s own domain." if owners else " That shows the domain is genuine, not that its owner can be trusted.") + (f" The message {' and '.join(lures[:2])}, so still open the site yourself instead of using its link." if lures else ""); v, conf, act = "Authenticated", 0.8, "Check the domain is the one you expect."
    else: return None
    r = _mail(v, dom, None, {"message_results": res or None, "impersonates": brand if fake else None, "real_domains": owners or None}, a, conf); r["sources"] = ["the message described in the request"]; r["action"] = act; return r

def supplied_dns(text):
    """A saved DNS response pasted into the request is read as it stands. None if there is none."""
    i = text.find('{"Status"')
    if i < 0: i = next((m.start() for m in re.finditer(r'\{\s*"(?:Status|status|TC|Question|Answer)"', text)), -1)
    if i < 0: return None
    try: d, _ = json.JSONDecoder().raw_decode(text[i:])
    except ValueError: return None
    if not isinstance(d, dict) or type(d.get("Status")) is not int: return None
    st = d["Status"]; q = (d.get("Question") or [{}])[0]; q = q if isinstance(q, dict) else {}; name = str(q.get("name") or (hosts(text) or [""])[0]).rstrip(".").lower(); kinds = {v: k for k, v in TYPES.items()}; kind = kinds.get(q.get("type"), f"type {q.get('type')}")
    vals = [str(a.get("data")) for a in d.get("Answer") or [] if isinstance(a, dict)]; at = re.search(r"\b\d{4}-\d\d-\d\d(?:T[\d:.]+(?:Z|[+-]\d\d:\d\d)?)?", text[:i])
    a = f"The saved {kind} lookup for {name}" + (f", captured {at.group(0)}," if at else "") + f" {'succeeded' if st == 0 else 'failed'}: DNS status {st} ({RCODE.get(st, 'other')})"
    a += ", which means the name did not exist in DNS at that moment, so it had no " + kind + " record and no SPF policy there" if st == 3 else ", which means the server could not complete the lookup, so nothing is shown about the record" if st else ""
    a += "." + (" Answers: " + "; ".join(v[:200] for v in vals[:8]) + "." if vals else " The excerpt lists no answer records." if "Answer" in d or st == 0 else "")
    if d.get("TC") is False: a += " TC is false, so the response was not cut short."
    elif d.get("TC"): a += " TC is true, so the response was cut short and may be incomplete."
    r = _mail("Lookup succeeded" if st == 0 else "Lookup failed", name, st, {"record_type": kind, "records": vals[:20]}, a + " This describes the saved response only, not the domain today.", 0.95); r["sources"] = ["the DNS response in the request"]; return r

def dmarc_line(r):
    """What the DMARC record does, in the words of the tag that decides it."""
    p, d = r.get("dmarc_policy"), r["domain"]; rec = r.get("dmarc") or ""
    if not p: return f"{d} has no working DMARC record, so nothing is asked of receivers and nothing is enforced. "
    does = {"none": "take no special action, so failing mail is delivered as usual and only reported", "quarantine": "treat failing mail as suspicious, usually by sending it to spam", "reject": "refuse failing mail outright"}.get(p, f"apply the policy {p}")
    pct = re.search(r"(?i)\bpct\s*=\s*(\d+)", rec); sp = re.search(r"(?i)\bsp\s*=\s*(\w+)", rec); part = f" The pct tag applies this to only {pct.group(1)}% of failing mail." if pct and pct.group(1) != "100" else ""
    return f"{d}'s DMARC record {'only monitors' if p == 'none' else 'is enforced'}: its p={p} tag asks receivers to {does}.{part}" + (f" Subdomains follow sp={sp.group(1)}." if sp else "") + f" Record: {rec} "

def check_email(text):
    x = supplied_dns(text) or triage(text)
    if x: return x
    r = _check_email(named(text)); ask = re.search(r"(?i)\b(?:what|show|give|see|find|get|look up|which|full|exact)\b[^.?]*\b(spf|dmarc)\b(?! policy)|\b(spf|dmarc) (?:record|entry|txt)\b", text)
    if ask and r["lookup_ok"] and r.get((ask.group(1) or ask.group(2)).lower()): k = (ask.group(1) or ask.group(2)).lower(); r["answer"] = f"The {k.upper()} record of {r['domain']} is \"{r[k][:400]}\". " + r["answer"]
    if r["lookup_ok"] and r.get("mx") and re.search(r"(?i)\b(?:receiv\w*|get|gets|handl\w+|deliver\w*|route\w*|goes?|go)\b[^.?]{0,20}\be?-?mails?\b|\bmail servers?\b|\bwho (?:hosts|runs)\b[^.?]*\bmail", text) and not re.search(r"(?i)fake|spoof|phish|spam", text): r["answer"] = f"Mail for {r['domain']} goes to: " + ", ".join(x.split()[-1].rstrip(".") for x in r["mx"][:6]) + ". " + r["answer"]
    p = r.get("dmarc_policy")
    if r["lookup_ok"] and re.search(r"(?i)\bdmarc\b", text) and re.search(r"(?i)enforc\w*|monitor\w*|ask\w* (?:of )?receivers|tell\w* receivers|do with (?:mail|messages|e-?mail)|mechanism|\btag\b", text): r["answer"] = dmarc_line(r) + r["answer"]; return r
    if r["lookup_ok"] and re.search(r"(?i)dmarc policy", text): r["answer"] = (f"The DMARC policy of {r['domain']} is {p}. " if p else f"{r['domain']} has no working DMARC policy. ") + r["answer"]
    return r

def _check_email(text):
    hdr = re.search(r"(?i)\b(spf|dkim|dmarc)\s*=\s*(pass|fail|softfail|none|neutral|permerror|temperror|quarantine|reject)", text)
    hs = [h for h in hosts(text) if not re.search(FILE, h)]; frm = re.search(rf"(?im)^\s*from:.*?@({HOST})", text) or re.search(rf"(?i)[\w.+-]+@({HOST})", text)
    if not hs: return _mail("Unclear", None, None, {}, "No email domain was given.", 0.3, missing=["the domain to check"])
    name = frm.group(1).lower() if frm else hs[0]
    rt = re.search(r"\b(MX|TXT|AAAA|A|NS|CNAME|SOA|CAA)\b(?=\s*(?:dns |resource )?(?:record|lookup|entr|type|quer))|(?i:\b(?:type|lookup|record|query)\b)\W{0,3}(?:of |for |is )?\b(MX|TXT|AAAA|NS|CNAME|SOA|CAA)\b", text)
    if rt and not re.search(r"(?i)\b(?:spf|dkim|dmarc|spoof\w*|secur\w*|protect\w*)\b", re.sub(re.escape(name), "", text)):
        rtype = rt.group(1) or rt.group(2); st, vals, who = dns(name, rtype)
        if st is None: return _mail("Unclear", name, None, {"record_type": rtype}, f"Neither DNS resolver answered for {name}, so the lookup result is not known.", 0.2, missing=["a DNS answer"])
        a = f"The DNS {rtype} lookup for {name} {'succeeded' if st == 0 else 'failed'}: status {st} ({RCODE.get(st, 'other')}), {len(vals)} {rtype} record{'' if len(vals) == 1 else 's'} returned by {who}." + (" " + "; ".join(v[:200] for v in vals[:8]) if vals else "")
        return _mail("Lookup succeeded" if st == 0 else "Lookup failed", name, st, {"record_type": rtype, "records": vals[:20]}, a, 0.95)
    org = name if not name.startswith(("www.", "_dmarc.")) else name.split(".", 1)[1]; name = org
    parts = name.split("."); parents = [".".join(parts[i:]) for i in range(1, len(parts) - 1)][:3]
    sel = re.search(r"(?i)selector\W+(?:is |of )?[\"']?([\w-]{1,60})[\"']?|\bs=([\w-]{1,60})", text); sels = [(sel.group(1) or sel.group(2)).lower()] if sel else SELECTORS
    mx, txt, dm = POOL.map(lambda q: dns(*q), [(name, "MX"), (name, "TXT"), ("_dmarc." + name, "TXT")])
    ks = list(POOL.map(lambda s: (s, dns(f"{s}._domainkey.{name}", "TXT")), sels))
    if txt[0] == 3 or (mx[0] == 3): return _mail("Unprotected", name, 3, {}, f"{name} does not exist in DNS (NXDOMAIN), so it cannot send or receive mail.", 0.9)
    if txt[0] != 0 or dm[0] not in (0, 3): return _mail("Unclear", name, txt[0], {}, f"DNS did not give a usable answer for {name}, so its protection is not known.", 0.2, missing=["a DNS answer"])
    out, good, bad = {}, [], []
    spf = [x for x in txt[1] if x.lower().startswith("v=spf1")]; out["spf"] = spf[0] if spf else None
    if not spf: bad.append("it has no SPF record")
    elif len(spf) > 1: bad.append(f"it has {len(spf)} SPF records, which makes receivers reject them all as invalid")
    else:
        q = re.search(r"([+\-~?]?)all\b", spf[0].lower()); n = spf_lookups(spf[0]); out["spf_lookups"] = n; red = "redirect=" in spf[0].lower()
        if n > 10: bad.append(f"its SPF record needs {n} DNS lookups and the limit is 10")
        elif q and q.group(1) in ("+", ""): bad.append("its SPF record allows any sender (+all)")
        elif q and q.group(1) == "?" or not q and not red: bad.append("its SPF record does not say what to do with other senders")
        else: good.append("SPF " + ("fails other senders (-all)" if q and q.group(1) == "-" else "marks other senders as suspect (~all)" if q else "is set through a redirect"))
    recs = [x for x in dm[1] if x.lower().replace(" ", "").startswith("v=dmarc1")]; at = name
    if not recs:
        for p in parents:
            recs = [x for x in dns("_dmarc." + p, "TXT")[1] if x.lower().replace(" ", "").startswith("v=dmarc1")]
            if recs: at = p; break
    out["dmarc"] = recs[0] if len(recs) == 1 else None; policy = None
    if len(recs) == 1:
        tags = dict(re.findall(r"(\w+)\s*=\s*([^;\s]+)", recs[0])); policy = (tags.get("sp") if at != name and tags.get("sp") else tags.get("p", "")).lower(); out["dmarc_policy"] = policy
        pct = int(tags["pct"]) if tags.get("pct", "").isdigit() else 100
        if policy in ("reject", "quarantine"):
            (good if pct == 100 else bad).append(f"DMARC tells receivers to {policy} mail that fails" + (f" (set on {at})" if at != name else "") + ("" if pct == 100 else f", but only for {pct}% of it"))
        else: bad.append("its DMARC policy is none, so it only reports and blocks nothing")
    else: bad.append("it has no DMARC record" if not recs else "it has more than one DMARC record, so none applies")
    keys = [s for s, (st, v, _) in ks if any(re.search(r"\bp=\s*[A-Za-z0-9+/]{20,}", x) for x in v)]; out["dkim_selectors_found"] = keys
    dk = f"A DKIM key was found (selector {', '.join(keys[:3])})." if keys else f"No DKIM key was found at {'that selector' if sel else 'the common selectors tried'}; " + ("mail signed with it cannot be verified." if sel else "the domain may use another selector.")
    out["mx"] = mx[1][:10]; nomail = [x.strip() for x in mx[1]] in (["0 ."], ["0"])
    v = "Protected" if policy in ("reject", "quarantine") and not bad else "Partly protected" if policy in ("reject", "quarantine") or good else "Unprotected"
    a = {"Protected": f"{name} is protected against direct spoofing", "Partly protected": f"{name} is only partly protected against spoofing", "Unprotected": f"{name} can be spoofed"}[v]
    a += ": " + "; ".join(bad + good) + ". " + dk + (" It publishes that it accepts no mail." if nomail else " It has no MX record." if not mx[1] else "")
    if hdr:
        res = {k.lower(): r.lower() for k, r in re.findall(r"(?i)\b(spf|dkim|dmarc)\s*=\s*(pass|fail|softfail|none|neutral|permerror|temperror)", text)}
        if res:
            failed = [k.upper() for k, r in res.items() if r in ("fail", "softfail", "permerror")]
            out["message_results"] = res; a = (f"The message failed {' and '.join(failed)}, so treat it as possibly spoofed. " if failed else "The message headers show " + ", ".join(f"{k.upper()} {r}" for k, r in res.items()) + ". ") + a
    return _mail(v, name, 0, out, a + " This covers forged use of this exact domain, not lookalike names.", 0.9 if txt[2] else 0.6)

def _mail(verdict, domain, status, d, answer, conf, missing=()):
    return {"domain": domain, "lookup_ok": None if status is None else status == 0, "dns_status": RCODE.get(status) if status is not None else None, **d, "checked_at": stamp(), "verdict": verdict, "answer": answer, "sources": ["DNS over HTTPS (Cloudflare, Google)"], "confidence": conf, "missing": list(missing), "engine": "email"}

# ---- CVE

KEV = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
WAIT = 4  # seconds; NVD is often slower than the CVE Program, which usually has the same score
def keep_kev():
    """Hold a fresh copy of CISA's list, so that no request waits for the download."""
    while True: _safe(fetch_json, KEV, 30, None, 3000); time.sleep(3100)

def band(s): return "None" if s == 0 else "Low" if s < 4 else "Medium" if s < 7 else "High" if s < 9 else "Critical"

def _nvd(cve):
    d = fetch_json(f"https://services.nvd.nist.gov/rest/json/cves/2.0?cveId={cve}", 9, keep=21600)
    if not d.get("vulnerabilities"): return {"found": False}
    c = d["vulnerabilities"][0]["cve"]; m = c.get("metrics", {}); out = {"found": True, "status": c.get("vulnStatus"), "published": c.get("published", "")[:10], "text": next((x["value"] for x in c.get("descriptions", []) if x["lang"] == "en"), "")}
    for k in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV40", "cvssMetricV2"):
        if m.get(k): x = sorted(m[k], key=lambda y: y.get("type") != "Primary")[0]; out[k] = (x["cvssData"]["baseScore"], x["cvssData"].get("vectorString"), x.get("source"))
    return out

def _mitre(cve):
    try: d = fetch_json(f"https://cveawg.mitre.org/api/cve/{cve}", 8, keep=21600)
    except urllib.error.HTTPError as e:
        if e.code == 404: return {"found": False}
        raise
    cna = d["containers"].get("cna", {}); out = {"found": True, "status": d["cveMetadata"].get("state"), "published": (d["cveMetadata"].get("datePublished") or "")[:10], "text": next((x["value"] for x in cna.get("descriptions", []) if x["lang"].startswith("en")), "")}
    for box in [cna] + d["containers"].get("adp", []):
        for x in box.get("metrics", []):
            for k, name in (("cvssV3_1", "cvssMetricV31"), ("cvssV3_0", "cvssMetricV30"), ("cvssV4_0", "cvssMetricV40"), ("cvssV2_0", "cvssMetricV2")):
                if k in x and name not in out: out[name] = (x[k]["baseScore"], x[k].get("vectorString"), box.get("providerMetadata", {}).get("shortName"))
    return out

def _safe(f, *a):
    try: return f(*a)
    except Exception: return None

# Names people use for well-known flaws, and the CVE each one stands for
NAMED = {r"log4 ?shell|log4j": "CVE-2021-44228", r"heart ?bleed": "CVE-2014-0160", r"shell ?shock": "CVE-2014-6271", r"eternal ?blue|wanna ?cry": "CVE-2017-0144", r"blue ?keep": "CVE-2019-0708",
         r"print ?nightmare": "CVE-2021-34527", r"zero ?logon": "CVE-2020-1472", r"proxy ?logon": "CVE-2021-26855", r"spring4 ?shell": "CVE-2022-22965", r"follina": "CVE-2022-30190", r"citrix ?bleed(?! ?2)": "CVE-2023-4966",
         r"regre ?sshion": "CVE-2024-6387", r"xz(?: utils)?(?: backdoor)?": "CVE-2024-3094", r"moveit": "CVE-2023-34362", r"dirty ?cow": "CVE-2016-5195", r"dirty ?pipe": "CVE-2022-0847", r"meltdown": "CVE-2017-5754",
         r"poodle": "CVE-2014-3566", r"looney ?tunables": "CVE-2023-4911", r"baron samedit": "CVE-2021-3156", r"pwn ?kit": "CVE-2021-4034"}

def check_cve(text):
    ids = list(dict.fromkeys(x.upper().replace("_", "-") for x in re.findall(r"(?i)\bCVE[-_ ]?\d{4}[-_]\d{4,19}\b", re.sub(r"(?i)\bCVE[ -]?(?=\d{4}-)", "CVE-", text))))[:5]
    if not ids:
        named = next(((m.group(0), c) for k, c in NAMED.items() for m in [re.search(rf"(?i)\b(?:{k})\b", text)] if m), None)
        if named: r = check_cve(named[1]); return {**r, "answer": f"{named[0][0].upper() + named[0][1:]} is {named[1]}. " + r["answer"]}
        odd = re.search(r"(?i)\bCVE[-_ ]?[\d-]+", text)
        if odd: return _cve("Unclear", None, {}, f"{odd.group(0).strip()} is not a complete CVE number. One looks like CVE-2021-44228: a year, then at least four digits.", 0.6, missing=["the full CVE number"])
        return _cve("Unclear", None, {}, "No CVE number was given, and no flaw we know by name.", 0.3, missing=["a CVE number such as CVE-2021-44228"])
    if len(ids) > 1:
        rs = list(map(check_cve, ids)); rs.sort(key=lambda r: (not r.get("known_exploited"), -(r["cvss_score"] or 0)))
        return {**rs[0], "answer": f"Fix {rs[0]['cve']} first. " + " ".join(r["answer"] for r in rs), "all": [{k: r[k] for k in ("cve", "cvss_score", "severity", "known_exploited", "epss")} for r in rs]}
    cve = ids[0]
    fs = [POOL.submit(_safe, _nvd, cve), POOL.submit(_safe, _mitre, cve), POOL.submit(_safe, fetch_json, KEV, 12, None, 21600), POOL.submit(_safe, fetch_json, f"https://api.first.org/data/v1/epss?cve={cve}", 6, None, 21600)]
    cf.wait(fs, WAIT)
    scored = lambda x: bool(x) and ("cvssMetricV31" in x or "cvssMetricV30" in x)
    if not any(f.done() and scored(f.result()) for f in fs[:2]): cf.wait(fs[:2], 2 * WAIT)  # only a missing score is worth a longer wait
    nvd, mitre, kev, epss = [f.result() if f.done() else None for f in fs]; src = [n for n, x in (("NVD (NIST)", nvd), ("CVE Program record", mitre), ("CISA known exploited list", kev), ("FIRST EPSS", epss)) if x]
    if not nvd and not mitre: return _cve("Unclear", cve, {}, f"Neither NVD nor the CVE Program answered, so the score of {cve} is not known right now.", 0.2, src, ["an answer from NVD or the CVE Program"])
    if not any(x and x["found"] for x in (nvd, mitre)): return _cve("Unclear", cve, {}, f"{cve} is not in {' or '.join(src[:2])}.", 0.7 if nvd and mitre else 0.4, src, ["a published CVE number"])
    recs = [x for x in (nvd, mitre) if x and x["found"]]; info = recs[0]
    if any(str(x["status"]).upper() == "REJECTED" for x in recs): return _cve("Rejected", cve, {}, f"{cve} was rejected or withdrawn, so it has no score.", 0.9, src)
    pick = next(((k, x[k], "NVD" if x is nvd else "the CVE Program record") for k in ("cvssMetricV31", "cvssMetricV30") for x in recs if k in x), None); other = next((("4.0" if k.endswith("40") else "2.0", x[k]) for k in ("cvssMetricV40", "cvssMetricV2") for x in recs if k in x), None)
    hit = next((v for v in (kev or {}).get("vulnerabilities", []) if v.get("cveID") == cve), None); ep = next(iter((epss or {}).get("data") or []), None)
    score = pick[1][0] if pick else None; d = {"cvss_score": score, "cvss_version": {"cvssMetricV31": "3.1", "cvssMetricV30": "3.0"}[pick[0]] if pick else None, "severity": band(score) if pick else None, "vector": pick[1][1] if pick else None,
         "known_exploited": bool(hit) if kev else None, "kev_added": hit.get("dateAdded") if hit else None, "epss": float(ep["epss"]) if ep else None, "published": info["published"], "summary": info["text"][:400]}
    a = f"{cve} has a CVSS v{d['cvss_version']} base score of {score:g} out of 10 ({band(score)}), from {pick[2]}." if pick else f"{cve} is published but has no CVSS v3 score" + (f"; its CVSS v{other[0]} score is {other[1][0]:g}, on a different scale." if other else " yet.")
    a += f" It is on CISA's list of vulnerabilities known to be exploited, added {hit['dateAdded']}, so patch it now whatever the score." if hit else " It is not on CISA's list of known exploited vulnerabilities." if kev else " CISA's exploited list could not be read."
    if ep: a += f" EPSS puts the chance of exploitation in the next 30 days at {'over 99.9' if float(ep['epss']) >= 0.9995 else format(float(ep['epss']) * 100, '.1f')}%."
    return _cve(band(score) if pick else "Unclear", cve, d, a, 0.95 if pick else 0.7, src, [] if pick else ["a CVSS v3 score, which has not been published"])

def _cve(verdict, cve, d, answer, conf, sources=(), missing=()):
    base = dict.fromkeys(("cvss_score", "cvss_version", "severity", "vector", "known_exploited", "kev_added", "epss", "published", "summary"))
    return {"cve": cve, **base, **d, "verdict": verdict, "answer": answer, "sources": list(sources), "checked_at": stamp(), "confidence": conf, "missing": list(missing), "engine": "cve"}
