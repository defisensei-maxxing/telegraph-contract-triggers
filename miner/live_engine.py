"""Three checks read live when asked: is a site up, is a domain protected from email spoofing, how serious is a CVE.

Standard library only. The uptime probe connects only to public addresses, on ports 80 and 443. Every answer
says what was read and when; a source that cannot be reached is reported as unreachable, never as a pass.
"""
import concurrent.futures as cf, datetime as dt, http.client, ipaddress, json, re, socket, ssl, threading, time, urllib.parse, urllib.request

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

def check_uptime(text, probes=3):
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

def check_email(text):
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

def check_cve(text):
    ids = list(dict.fromkeys(x.upper().replace("_", "-") for x in re.findall(r"(?i)\bCVE[-_]\d{4}[-_]\d{4,7}\b", text)))[:5]
    if not ids: return _cve("Unclear", None, {}, "No CVE number was given.", 0.3, missing=["a CVE number such as CVE-2021-44228"])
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
    if ep: a += f" EPSS puts the chance of exploitation in the next 30 days at {float(ep['epss']) * 100:.1f}%."
    return _cve(band(score) if pick else "Unclear", cve, d, a, 0.95 if pick else 0.7, src, [] if pick else ["a CVSS v3 score, which has not been published"])

def _cve(verdict, cve, d, answer, conf, sources=(), missing=()):
    base = dict.fromkeys(("cvss_score", "cvss_version", "severity", "vector", "known_exploited", "kev_added", "epss", "published", "summary"))
    return {"cve": cve, **base, **d, "verdict": verdict, "answer": answer, "sources": list(sources), "checked_at": stamp(), "confidence": conf, "missing": list(missing), "engine": "cve"}
