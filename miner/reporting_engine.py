"""Which Australian cyber-incident reports are due, to whom and by when. Rules and dates in code, no language model."""
import re, datetime as dt
from zoneinfo import ZoneInfo
import trigger_engine as T, engine as E

CHECKED = "2026-12-22"
SRC = {
    "soci": ("Security of Critical Infrastructure Act 2018, Part 2B", "https://cyber.gov.au/threats/report-cybercrime/report-a-cyber-security-incident"),
    "ransom": ("Cyber Security Act 2024, Part 3 (s 27)", "https://www.homeaffairs.gov.au/cyber-security-subsite/files/factsheet-ransomware-payment-reporting.pdf"),
    "cps234": ("APRA Prudential Standard CPS 234, para 35", "https://apra.gov.au/sites/default/files/cps_234_july_2019_for_public_release.pdf"),
    "cps230_32": ("APRA Prudential Standard CPS 230, para 32", "https://www.apra.gov.au/sites/default/files/2026-04/Prudential%20Standard%20-%20CPS%20230%20Operational%20Risk%20Management%20-%20clean.pdf"),
    "cps230_41": ("APRA Prudential Standard CPS 230, para 41", "https://www.apra.gov.au/sites/default/files/2026-04/Prudential%20Standard%20-%20CPS%20230%20Operational%20Risk%20Management%20-%20clean.pdf"),
    "ndb": ("Privacy Act 1988, Part IIIC (s 26WH, 26WK)", "https://www.oaic.gov.au/privacy/notifiable-data-breaches/preventing-preparing-for-and-responding-to-data-breaches/data-breach-preparation-and-response/part-4-notifiable-data-breach-ndb-scheme"),
}
CITY = {"sydney": "Australia/Sydney", "melbourne": "Australia/Melbourne", "canberra": "Australia/Sydney", "hobart": "Australia/Hobart", "brisbane": "Australia/Brisbane", "adelaide": "Australia/Adelaide", "darwin": "Australia/Darwin", "perth": "Australia/Perth"}
# Named in the Security of Critical Infrastructure (Definitions) Rules (LIN 21/039) 2021 as critical food and grocery assets.
GROCER = r"\b(?:Woolworths|Coles|Aldi|Metcash)\b"
GROCER_SRC = "https://www.cisc.gov.au/information-for-your-industry/food-and-grocery/legislation-regulation-and-compliance/soci-act-2018"
STOPPED = r"(?i)\b(?:disrupt(?:ed|ing)|stopp(?:ed|ing)|suspend(?:ed|ing)|halt(?:ed|ing)|affecting|shut(?:ting)? down|knocked out|took down)\b[^.;]{0,80}\b(?:cent(?:re|er)s?|shopping|order(?:ing|s)|deliver\w+|operations?|services?|supply|stores?|systems?|production|payments?|warehouses?)\b|\b(?:shopping|order(?:ing|s)|deliver\w+|services?|stores?|cent(?:re|er)s?|warehouses?)\b[^.;]{0,30}(?:\((?:suspended|down|offline|stopped|recovering)\)|\b(?:was|were|is|are|been) (?:suspended|stopped|halted|disrupted|down|offline))"
SYD, UTC = ZoneInfo("Australia/Sydney"), dt.timezone.utc
NO = r"(?i)\b(?:no|not|never|without|isn't|wasn't|weren't|didn't|neither|nor|none)\b[^.;,]{0,45}$"

def said(text, rx, asked=False):
    """True if stated, False if denied, None if the text does not say."""
    seen = None
    for m in re.finditer(rf"(?i)\b(?:{rx})", text):
        s = max(text.rfind(c, 0, m.start()) for c in ".;?!") + 1; e = min([i for i in (text.find(c, m.end()) for c in ".;?!") if i >= 0] or [len(text)])
        if (text[e:e + 1] == "?" and not asked) or re.search(r"(?i)\b(?:if|whether|may have|might have|unclear|unknown|suspected ransom)\b", text[s:m.start()]): continue
        v = not (re.search(r"(?i)\b(?:not|never|no|without)\b|n't\b", m.group(0)) or re.search(NO, text[s:m.start()]) or re.match(r"(?i)[^.;,]{0,20}\b(?:was|were|has|have|had|is|are) not\b|[^.;,]{0,25}\bwas(?:n't)\b", text[m.end():e]))
        if v: return True
        seen = False
    return seen

def local(t):
    """'8 am Perth time' becomes '8 am AWST', with daylight saving taken from the date in the same sentence."""
    def sub(m):
        z = CITY[m.group(1).lower()]; a = max(t.rfind(". ", 0, m.start()) + 1, 0); near = re.findall(r"\d{4}-\d\d-\d\d|\d{1,2} [A-Z][a-z]+ \d{4}", t[a:m.end() + 40])
        d = next((x for x in (E.parse_date(n) for n in near) if x), None) or next((x for x in (E.parse_date(n) for n in re.findall(r"\d{4}-\d\d-\d\d|\d{1,2} [A-Z][a-z]+ \d{4}", t)) if x), None)
        return dt.datetime.combine(d or dt.date.today(), dt.time(12), ZoneInfo(z)).tzname()
    return re.sub(rf"(?i)\b({'|'.join(CITY)}) (?:local )?time\b", sub, t)

def show(u, timed=True, zoned=True):
    if timed and not zoned: return f"{u.strftime('%H:%M')} on {u.day} {u.strftime('%B %Y')} in the local time zone used in the question"
    a = u.replace(tzinfo=UTC).astimezone(SYD)
    return f"{a.strftime('%H:%M')} {a.tzname()} on {a.day} {a.strftime('%B %Y')} ({u.strftime('%H:%M')} UTC on {u.day} {u.strftime('%B')})" if timed else f"{u.day} {u.strftime('%B %Y')}"

def span(d):
    m = round(d.total_seconds() / 60); h, m = divmod(m, 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "") if x) or "0 min"

ROLE = {
    "report": r"report(?:ed)?|notif(?:ied|ies)|told|inform(?:ed)?|lodged|submitted",
    "paid": r"paid|payment (?:was )?made|payment|transferred",
    "aware": r"(?:told|informed|notified|alerted) (?:us|me|it)|aware|discover(?:ed|y)|detect(?:ed|ion)|found|learn(?:ed|t)|identified|noticed|determined",
    "start": r"began|started|went down|outage|disruption|disrupted|offline|hit",
    "suspect": r"suspect(?:ed)?",
}

def when(t):
    """The first moment for each role, by the nearest verb in the same clause; reports keep the body named."""
    out, reps, near = {}, [], {}
    for m in T.moments(t):
        if not m["timed"]: m["lo"] -= dt.timedelta(hours=11); m["hi"] -= dt.timedelta(hours=8)
        s = max(t.rfind(". ", 0, m["i"]), t.rfind("; ", 0, m["i"])) + 1; e = min([i for i in (t.find(c, m["j"]) for c in (". ", "; ", "? ")) if i >= 0] or [len(t)])
        best = None
        for k, rx in ROLE.items():
            if k == "paid" and re.search(rf"(?i)\b(?:{ROLE['report']})\b", t[s:e]): rx = r"paid|payment (?:was )?made|made the payment|transferred"  # "reported the payment" is a report
            for v in re.finditer(rf"(?i)\b(?:{rx})\b", t[s:e]):
                a, b = s + v.start(), s + v.end(); d = m["i"] - b if b <= m["i"] else a - m["j"] + 30
                between = t[b:m["i"]] if b <= m["i"] else t[m["j"]:a]
                if T.moments(between): d += 200
                if best is None or d < best[0]: best = (d, k, a, b)
        if not best: continue
        if best[1] == "report" and re.match(r"(?i)(?:told|informed|notified|alerted) (?:us|me|it)\b", t[best[2]:]): best = (best[0], "aware", *best[2:])
        if best[1] == "report":
            seg = t[best[2]:min(e, m["j"] + 60)]; nxt = re.search(r"(?i)\band (?:then )?(?:told|notified|reported|informed)", seg[8:]); seg = seg[:nxt.start() + 8] if nxt else seg
            who = {k for k, rx in (("ASD", r"\bASD\b|ACSC|Cyber Security Centre|Signals Directorate"), ("APRA", r"\bAPRA\b"), ("OAIC", r"\bOAIC\b|Privacy Commissioner|Information Commissioner")) if re.search(rx, seg)}
            reps.append((m, who))
        elif best[0] < near.get(best[1], 1e9): near[best[1]] = best[0]; out[best[1]] = m
    return out, reps

def check(text, **f):
    """f may hold critical_infrastructure, apra_regulated, turnover_aud, availability_impact, personal_information, ransom_paid (true, false or missing)."""
    t = local(re.sub(r"\s+", " ", text or "")); at, reps = when(t); rows, miss = [], []
    ZONE = rf"\b(?:{T.S.ZONES}|UTC|GMT)\b|\dZ\b"; zoned = bool(re.search(rf"(?i){ZONE}", t))
    if not zoned:
        cities = {CITY[c.lower()] for c in re.findall(rf"(?i)\b({'|'.join(CITY)})\b", t)}
        if len(cities) == 1:
            z = ZoneInfo(cities.pop()); zoned = True
            for m in list(at.values()) + [m for m, _ in reps]:
                if m["timed"]: m["lo"] = m["hi"] = m["lo"].replace(tzinfo=z).astimezone(UTC).replace(tzinfo=None)
    ci = f.get("critical_infrastructure"); ci = said(t, r"critical[- ]infrastructure|SOCI\b", True) if ci is None else ci
    g = re.search(rf"(?i:{GROCER})", t); grocer = bool(g) and not re.search(r"(?i)\b(?:supplier|vendor|provider|contractor)s? (?:to|of|for|used by) (?:\w+ ){0,3}$", t[:g.start()]); ci = True if ci is None and grocer else ci
    fin = f.get("apra_regulated"); fin = said(t, r"APRA[- ]regulated|regulated by APRA|(?<!data )(?<!food )banks?\b(?! account| detail| transfer)|insurer|insurance company|superannuation fund|super fund|RSE licensee|authori[sz]ed deposit", True) if fin is None else fin
    if fin is None and re.search(r"(?i)\bsupermarket|\bgrocer", t): fin = False
    paid = f.get("ransom_paid"); paid = said(t, r"paid it\b|(?:have|has|had)(?: not|n't)(?: yet)? paid|paid (?:a |the |an )?(?:\w+ ){0,3}(?:ransom|extortion|demand|attackers?|hackers?)|ransom(?:ware)? (?:payment )?(?:was |had been )?(?:paid|made)|(?:ransom|extortion) payment|paid (?:the )?(?:AUD|A\$|\$|USD|US\$)[^.;]{0,30}(?:ransom|attackers?|hackers?)") if paid is None else paid
    pii = f.get("personal_information"); pii = said(t, r"personal (?:information|data|details)|(?:customer|patient|employee|staff|member|client|passenger|donor|citizen|subscriber)s?'? (?:records|data|details|information|accounts)|(?:passport|licence|medicare|tax file) numbers?|identity documents?") if pii is None else pii
    avail = f.get("availability_impact")
    if avail is None:
        avail = said(t, r"(?:without|no) (?:any )?(?:disruption|interruption|outage)|(?:locked|encrypted) (?:\w+ ){0,4}(?:systems?|servers?|network)|(?:services?|systems?|operations?|supply|production|deliver\w+|ordering|payments?|network|site|platform)[^.;]{0,40}\b(?:down|offline|unavailable|disrupted|stopped|halted|shut)|(?:materially|significantly|seriously|severely) disrupted|significant impact on (?:the )?availability|(?:shut|knocked|took|taken) (?:down|out|offline)|outage")
    big = f.get("turnover_aud"); tm = re.search(r"(?i)(?:turnover|turns? over|turned over|revenue)[^.;]{0,40}?(?:AUD|A\$|\$)\s?([\d,.]+)\s?(billion|million|bn|m|k)?\b|(?:AUD|A\$|\$)\s?([\d,.]+)\s?(billion|million|bn|m|k)?\b[^.;]{0,25}(?:turnover|revenue)", t)
    if big is None and tm:
        n, u = (tm.group(1), tm.group(2)) if tm.group(1) else (tm.group(3), tm.group(4)); big = float(n.rstrip(".").replace(",", "")) * {"b": 1e9, "m": 1e6, "k": 1e3}.get((u or " ")[0].lower(), 1)
    over = (True if grocer else None) if big is None else big > 3e6
    if big is not None and tm:  # "above AUD 3 million" gives a limit, not the figure itself
        g = re.sub(r"(?i)turn(?:s|ed)? over", "", tm.group(0))
        low = re.search(r"(?i)\b(?:not|never|below|under|less than|up to|at most|(?:does|did)n't)\b", g); high = re.search(r"(?i)\b(?:above|over|more than|exceed(?:s|ed|ing)?|greater than|at least)\b", g)
        if low: over = False if big <= 3e6 else None
        elif high: over = True if big > 3e6 or big == 3e6 and "at least" not in high.group(0).lower() else None
    partly = avail is None and bool(re.search(STOPPED, t))
    if over is None and said(t, r"government agency|federal department|Department of"): gov = True
    else: gov = None
    state = bool(re.search(r"(?i)\b(?:NSW|New South Wales|Victorian?|Queensland|Tasmanian?|Western Australian?|South Australian?|Northern Territory|state|local|ACT) (?:government|council|health district|police)\b", t)); gov = None if state else gov
    aware, start, pay = at.get("aware") or at.get("suspect"), at.get("start"), at.get("paid")
    def need(x):
        if x not in miss: miss.append(x)
    def row(key, body, title, applies, clock, hours, missing, clockname, days=None):
        r = {"rule": SRC[key][0], "report_to": body, "report": title, "applies": applies, "source": SRC[key][1]}
        if applies is None: r["needs"] = missing; [need(x) for x in missing]
        if applies is not False:
            if clock is None: need(clockname); r["due"] = None; r["limit"] = f"{days} calendar days" if days else f"{hours} hours"; r["clock_starts"] = clockname
            elif days:
                r["due"] = (clock["day"] + dt.timedelta(days)).isoformat(); r["working"] = f"{days} calendar days from {show(dt.datetime.combine(clock['day'], dt.time()), False)}"
            else:
                due = clock["hi"] + dt.timedelta(hours=hours)
                if clock["timed"]: r["due"] = due.isoformat() + ("Z" if zoned else ""); r["working"] = f"{hours} hours from {show(clock['lo'], True, zoned)}"; zoned or need("the time zone")
                else: lo = dt.datetime.combine(clock["day"], dt.time()) + dt.timedelta(hours=hours); r["due"] = None; r["due_date"] = lo.date().isoformat(); r["working"] = f"{hours} hours from an unstated time on {show(dt.datetime.combine(clock['day'], dt.time()), False)}"; need(f"the time of day {clockname[5:]}")
                b = body.split()[0]; named = [m for m, w in reps if b in w] or ([m for m, w in reps if not w] if len(reps) == 1 else [])
                if named and applies and clock["timed"]:
                    g = named[0]
                    if g["timed"]: late = g["lo"] - due; r["status"] = f"late by {span(late)}" if late.total_seconds() > 0 else "in time"; r["reported"] = g["lo"].isoformat() + ("Z" if zoned else "")
                    elif g["lo"] >= due: r["status"] = "late"
                    elif g["hi"] <= due: r["status"] = "in time"
                    else: r["status"] = "cannot tell"; need("the time of day the report was made")
        rows.append(r)
    A = "when the entity became aware of the incident"
    if ci is not False:
        c12 = ci and avail if ci is not None else (None if avail is not False else False); q = ([] if ci else ["whether it is the responsible entity for a critical infrastructure asset"])
        if avail is None: c12 = None; q = q + ["whether the incident materially disrupted an essential service, such as the supply of food"]
        if ci is None: rows.append({"rule": SRC["soci"][0], "report_to": "ASD (Australian Cyber Security Centre)", "report": "Critical infrastructure incident, 12 or 72 hours from awareness", "applies": None, "needs": q[:1], "source": SRC["soci"][1]}); need(q[0])
        elif avail is not False: row("soci", "ASD (Australian Cyber Security Centre)", "Critical cyber security incident", c12 if c12 is None else bool(c12), aware, 12, q, A)
        if ci and not avail: row("soci", "ASD (Australian Cyber Security Centre)", "Other cyber security incident with a relevant impact", True if partly or pii else None, aware, 72, [] if partly or pii else q or ["whether the incident affected the asset's integrity, reliability or confidentiality"], A)
    if paid is not False and (paid or said(t, r"ransom\w*|extortion")):
        ok = True if over or ci else False if over is False and ci is False else None
        q = [] if paid else ["whether a ransom was paid"]
        if ok is None: q.append("whether annual turnover was above AUD 3 million last financial year")
        row("ransom", "ASD (through cyber.gov.au)", "Ransomware or cyber extortion payment", None if q else ok, pay, 72, q, "when the payment was made, or when the entity learned of it")
    if fin is not False and (fin or ci is None and paid is None and pii is None):
        row("cps234", "APRA", "Information security incident", True if fin and (avail or pii or re.search(r"(?i)\bmaterial(?:ly)?\b", t)) else None, aware, 72, ["whether it is regulated by APRA"] if not fin else ["whether the incident was material or was reported to another regulator"], A)
        tol = said(t, r"(?:outside|beyond|exceed\w*|breach\w*) (?:its |the |of )?(?:\w+ )?tolerance")
        if fin and avail is not False: row("cps230_41", "APRA", "Disruption to a critical operation outside tolerance", True if tol else False if tol is False else None, start, 24, ["whether the disruption to a critical operation went outside its tolerance level"], "when the disruption started")
    if pii is not False:
        cov = True if over or gov or fin or said(t, r"health (?:service )?provider|hospital|clinic|medical practice") else False if over is False else None
        if state: cov = None
        q = ([] if pii else ["whether personal information was accessed, disclosed or lost"]) + ([] if cov else ["whether the federal Privacy Act covers it (state and local government bodies usually follow state law instead)" if state else "whether the Privacy Act covers it (generally annual turnover above AUD 3 million)"] if cov is None else [])
        if cov is False: rows.append({"rule": SRC["ndb"][0], "report_to": "OAIC", "report": "Assess a suspected eligible data breach", "applies": None, "needs": ["whether a small-business exception applies"], "source": SRC["ndb"][1]}); need("whether a small-business exception to the Privacy Act applies")
        else:
            row("ndb", "OAIC and affected people", "Finish assessing a suspected eligible data breach", None if q else True, aware, None, q, A, 30)
            rows[-1]["then"] = "If serious harm is likely, notify the OAIC and affected people as soon as practicable. The law sets no fixed hour limit for that notice."
    live = [r for r in rows if r["applies"] is not False]; sure = sorted([r for r in live if r["applies"]], key=lambda r: r.get("due") or r.get("due_date") or "9")
    if not re.search(r"(?i)cyber|ransom|breach|hack|incident|attack|malware|outage|intrusion|unauthori[sz]ed|leak|stole|exposed|encrypted", t): return {"verdict": "Unclear", "answer": "This does not describe a cyber incident. Send who was hit, what happened and when they became aware.", "deadlines": [], "missing": ["the incident"], "checked_on": CHECKED}
    if re.search(r"\b(?:US|USA|UK|EU|United States|United Kingdom|Texas|California|London|Germany|France|India|Canada|New Zealand|Singapore)\b", t) and not re.search(rf"(?i)\bAustralia|\bAPRA\b|\bASD\b|ACSC|OAIC|SOCI\b|\b(?:{'|'.join(CITY)})\b|\bA[CEW][SD]?[SD]?T\b|\bAUD\b", t):
        return {"verdict": "Unclear", "answer": "This covers Australian reporting rules only, and nothing in the text links the entity to Australia.", "deadlines": [], "missing": ["whether the entity carries on business in Australia"], "checked_on": CHECKED}
    # With no stated moment of awareness, a date given for the incident or its disclosure shows what the deadlines would be.
    day = None if aware else next((m["day"] for m in ([at["start"]] if "start" in at else []) + [m for m, w in reps if not w] + T.moments(t)), None)
    def soon(r):
        n = re.match(r"(\d+) (\S+)", r.get("limit", ""))
        if not day or not n or "aware" not in r["clock_starts"]: return ""
        lo = day + dt.timedelta(days=int(n.group(1)) if n.group(2) == "calendar" else int(n.group(1)) // 24); on = lambda d: f"{d.day} {d:%B %Y}"
        return f" (if it became aware on {on(day)}: " + (f"by {on(lo)})" if n.group(2) == "calendar" else f"by {on(lo)}, at the same time of day)" if int(n.group(1)) % 24 == 0 else f"on {on(lo)} or {on(lo + dt.timedelta(1))}, depending on the time of day)")
    def line(r):
        if r.get("due"): d = dt.datetime.fromisoformat(r["due"].rstrip("Z")); w = f"by {show(d, 'T' in r['due'], r['due'].endswith('Z'))}"
        elif r.get("due_date"): w = f"{r['working'].split(' from')[0]} from the exact time of day, so on {show(dt.datetime.fromisoformat(r['due_date']), False)}" + ("" if r["working"].startswith("72") or r["working"].startswith("24") else " or the next day")
        elif "limit" in r: w = f"within {r['limit']} of {r['clock_starts'].replace('when ', 'the time ', 1)}" + soon(r)
        else: w = "within 12 hours of becoming aware for a critical incident, or 72 hours for another incident with a relevant impact" if "12 or 72" in r["report"] else ""
        return f"{r['report'].split(', 12 or')[0]}: {r['report_to']}" + (f", {w}" if w else "") + (f" ({r['status']})" if r.get("status") else "")
    maybe = [r for r in live if r["applies"] is None]
    def cond(r): return " and ".join(re.sub(r"^whether (?:the )?", lambda m: "the " if m.group(0).endswith("the ") else "", x) for x in r["needs"])
    ans = ("Due: " + "; ".join(line(r) for r in sure) + "." if sure else "No report is confirmed as due on the facts given.")
    if maybe: ans += (" Also due if a condition is met: " if sure else " These are due if the condition is met: ") + "; ".join(f"{line(r)}, only if {cond(r)}" for r in maybe) + "."
    if ci and grocer: ans += f" {g.group(0)} is named in the federal rules as a critical food and grocery business, so ASD reporting covers it for its critical assets."; sure and live[0].update(asset_source=GROCER_SRC)
    if any("then" in r for r in live): ans += " If serious harm to people is likely, the OAIC and those people must be told as soon as practicable."
    if len(set(re.findall(r"(?i)\b\d+ (?:hours|days)\b", t))) > 1 and re.search(r"(?i)\blasts?\b", t): ans += " These clocks run from awareness, not from how long the disruption lasts, so they are the same for each length; a longer disruption to supply makes the 12-hour report more likely."
    late = [r for r in sure if str(r.get("status", "")).startswith("late")]
    return {"verdict": "Late" if late else "Reports due" if sure else "Unclear", "answer": ans, "deadlines": live, "missing": miss, "checked_on": CHECKED, "basis": "Rules read from the linked official pages. Dates computed in code. Not legal advice."}
