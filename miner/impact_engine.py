"""What a disruption costs under the contract: credits, delay damages, caps, exit rights and reports, for each length asked about.

Every figure comes from the terms or losses supplied. Nothing is estimated. No language model."""
import re, datetime as dt
import trigger_engine as T, engine as E, sla_engine as S
from reporting_engine import check

AMT = rf"(?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:million|m|k)\b)?"
NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "seven": 7, "ten": 10, "fourteen": 14, "thirty": 30, "a": 1, "an": 1}
LEN = r"(?P<n>\d+(?:\.\d+)?|" + "|".join(NUM) + r")(?:\s*|-)(?P<u>hours?|hrs?|h|days?|weeks?)\b"

def cash(s):
    c, x = E.money(s)[0]; k = 1e6 if re.search(r"(?i)\d\s?(?:million|m)\b", s) else 1e3 if re.search(r"(?i)\d\s?k\b", s) else 1
    return c, x * k

def fmt(c, x): return E.fmt_money(c, round(x, 2))

def hours(m):
    n = m.group("n").lower(); n = NUM.get(n) or float(n); u = m.group("u").lower()
    return n * (1 if u[0] == "h" else 24 if u[0] == "d" else 168)

def name(h): return f"{h:g} hours" if h < 48 else f"{h / 24:g} days"

def reword(s):
    """Common ways of writing a credit clause, put into the wording the credit calculator reads."""
    s = re.sub(r"(?i)\b(uptime|availability|it) (?:drops?|falls?|dips?|goes|is) (?:under|to under|below|to below)\b", r"\1 is below", s); s = re.sub(r"(?i)\bunder (\d{2}(?:\.\d+)?\s?%)", r"below \1", s)
    s = re.sub(r"(?i)\b(?:the )?(?:client|customer|it|we) (?:gets?|receives?|are given|is given) (\d+(?:\.\d+)?\s?%) (?:of (?:the |its )?(?:monthly )?(?:fees?|charges?) )?back\b", r"a \1 service credit applies", s)
    s = re.sub(r"(?i)\b(?:a )?(\d+(?:\.\d+)?\s?%) (?:service )?credit (?:(?:of|on|off) (?:the |its |our )?(?:monthly )?(?:fees?|charges?) )?(?=(?:for each|for every|per|each|every)\s+(?:full |started |part |whole |complete |calendar )?(?:day|week)\b)", r"a service credit of \1 of the monthly fee ", s)
    s = re.sub(r"(?i)\b(?:gives?|pays?|get|gets|receives?|owes?) (?:us |the customer |back )?(\d+(?:\.\d+)?\s?%) of (?:the |its |our )?(?:monthly )?(?:fees?|charges?|bill) (?=(?:back )?(?:for each|for every|per|each|every)\s+(?:full |started )?(?:day|week)\b)", r"gives a service credit of \1 of the monthly fee ", s)
    s = re.sub(r"(?i)\b(each|every|per) (day|week) (?:down|offline|out)\b", r"\1 \2 of outage", s)
    s = re.sub(r"(?i)\b(we|I|the customer|the client) (can|could|may) (?:walk away|leave|quit|get out|end it|exit)\b", r"\1 \2 terminate the contract", s)
    s = re.sub(r"(?i)\b(\d+|" + "|".join(NUM) + r") (?:consecutive|continuous|straight) (hours?|days?)\b", r"\1 \2", s)
    return re.sub(rf"(?i)\b(?:each|every) (full |started )?(hour|minute) of (?:downtime|outage) (?:earns?|gives?|attracts?|carries) (?:a |the customer a )?(?:service )?credit of ({AMT})", lambda m: f"A service credit of {m.group(3)} applies for each {m.group(1) or ''}{m.group(2)} of downtime", s)

def spell_out(s):
    """Rates written against a stated sum become plain sums, and '3, 7 and 14 days' becomes three lengths."""
    kind = r"(?:contract|order|purchase|project|total)? ?(?:value|price|sum|amount)|(?:monthly |annual )?(?:fees?|charges?)|contract|order"
    per = r"(?=\s*(?:per|a|for each|for every|each|every) (?:full |started )?(?:day|week)\b)"; base = []
    def rate(p, a): c, x = cash(a); base.append((c, x)); return fmt(c, x * float(p) / 100)
    s = re.sub(rf"(?i)\b(\d+(?:\.\d+)?)\s?% of (?:the |its |a |our )?(?:{kind}) of ({AMT}){per}", lambda m: rate(m.group(1), m.group(2)), s)
    s = re.sub(rf"(?i)\b(\d+(?:\.\d+)?)\s?% of (?:the |its |a |our )?({AMT}) (?:{kind}){per}", lambda m: rate(m.group(1), m.group(2)), s)
    if len(base) == 1: s = re.sub(r"(?i)\b(capped at|cap of|maximum of|up to|max(?:imum)?) (\d+(?:\.\d+)?)\s?%(?: of (?:the |its )?(?:contract|order|total)?(?: ?(?:value|price|sum|fee))?)?", lambda m: f"{m.group(1)} {fmt(base[0][0], base[0][1] * float(m.group(2)) / 100)}", s)
    s = re.sub(r"(?i)(?<![\d.,$€£])(\d{1,3}), (\d{1,3}),? (and|or) (\d{1,3}) (hours?|days?|weeks?)\b", r"\1 \5, \2 \5 \3 \4 \5", s)
    s = re.sub(r"(?i)(?<=\bat )(\d{1,3}) (and|or) (\d{1,3}) (hours?|days?|weeks?)\b", r"\1 \4 \2 \3 \4", s)
    return re.sub(rf"(?i)\b(?:and )?((?:the customer |the client |we |they )?(?:may|can) (?:terminate|cancel|leave|walk away))(?: the (?:contract|agreement))? after ({LEN})(?=[.;,]|$| of (?:outage|downtime))(?: of (?:outage|downtime))?", lambda m: f". {m.group(1) if ' ' in m.group(1)[:5] or m.group(1)[:3].lower() in ('the', 'we ') else 'The customer ' + m.group(1)} if an outage lasts longer than {m.group(2)}", s)

def apart(s):
    """'We pay $2,000 a month and were down 8 hours in a 30-day month': the fee gets its own sentence, and the length of the month is not an outage."""
    s = re.sub(r"(?i)\b(?:a |the )?30[- ]day (?=(?:calendar |billing )?month\b)", "a ", s); s = re.sub(rf"(?i)({AMT}) ?/ ?month\b", r"\1 a month", s)
    return re.sub(rf"(?i)\b((?:pay(?:ing)?|fees?|bill|costs?)\b[^.;?!]{{0,30}}?{AMT} (?:a |per |each |every )month),? (?:and|but) ((?:we|it|they|the \w+) )?(?=(?:was|were|went|had been) (?:down|offline|unavailable|out)\b)", lambda m: f"{m.group(1)}. {(m.group(2) or 'we ').capitalize()}", s)

def several(text, spans):
    """'A pays $500 a day, B pays $400 a day, C pays nothing': one outage, added up over the suppliers."""
    if len(spans) != 1: return None
    who = r"(?<![\w'])((?:[Ss]upplier |[Vv]endor |[Pp]rovider )?[A-Z][\w&.-]*(?: [A-Z][\w&.-]*)?|[Tt]he \w+)"; got = [(m.group(1), cash(m.group(2)), m.group(3).lower()) for m in re.finditer(rf"{who} (?:pays?|gives?|owes?|credits?) (?:us )?({AMT}) (?:per|a|an|for each|each|every) (hour|day|week)\b", text)]
    none = re.findall(rf"{who} (?:pays?|gives?|owes?) (?:us )?(?:nothing|no\b)", text)
    if len(got) < 2 or len({x[0] for _, x, _ in got}) != 1 or re.search(r"(?i)\bcap|maximum|up to|\bafter the first\b", text): return None
    h = spans[0]; rows = [(n, c, x * h / {"hour": 1, "day": 24, "week": 168}[u], x, u) for n, (c, x), u in got]; c = rows[0][1]; total = sum(r[2] for r in rows)
    lines = [f"{n}: {fmt(c, a)} ({fmt(c, x)} a {u} for {name(h)})" for n, _, a, x, u in rows] + [f"{n}: nothing" for n in none]
    return {"verdict": "Non-compliant", "summary": f"If the disruption lasts {name(h)}: {fmt(c, total)} owed in all. {'; '.join(lines)}.", "obligations": lines, "totals": [{"length": name(h), "hours": h, "owed": [{"currency": c, "amount": round(total, 2)}], "can_terminate": []}], "providers": [], "suppliers": [], "missing": [], "confidence": 0.86, "clauses": []}

def is_term(s): return bool(re.search(r"(?i)\b(?:may|must|shall|will|if|is entitled|are entitled|capped|cap|exceed|longer than|more than|within|below|per|each|every)\b", s))

def lengths(sents):
    """Lengths the question asks about: 'lasts 24 hours, 7 days or 30 days', 'was down for 3 days'."""
    out = []
    for s in sents:
        ask = re.search(r"(?i)\b(?:was|were|went|been|is) (?:down|offline|unavailable|out|disrupted|stopped|closed)|\b(?:lasts?|lasted|lasting|disrupt\w*|outages?|has been down|have been down|down|scenario|simulate\w*|what if|suppose|closure|clos(?:es|ed)|shuts?|knock(?:s|ed)|offline|los(?:es?|t|ing) (?:power|electricity)|without (?:power|electricity)|power cut)\b|\?", s)
        if not ask and not (s.rstrip().endswith("?") and re.search(r"(?i)\bafter \d|\bafter (?:a|one|two|three|four|five) ", s)): continue
        for m in re.finditer(rf"(?i)\b{LEN}", s):
            pre = s[max(0, m.start() - 34):m.start()]; event = re.match(r"(?i)\s*(?:outages?|disruption|closure|delay|stoppage|shutdown|incident)\b", s[m.end():]) and s.rstrip().endswith("?")
            if not event and re.search(r"(?i)\b(?:longer than|more than|exceed\w*|at least|over|within|(?<!do we get )(?<!and )after|beyond|each|every|per|first|than)\s+(?:the |a |an )?(?:\w+ )?$", pre) or re.search(r"(?i)\bgrace (?:period )?(?:of )?(?:the first )?$", pre) or re.match(r"(?i)(?:'|’)?\s*(?:written )?(?:notice|prior|after|before|of (?:becoming|discovery|the end))", s[m.end():]): continue
            if re.search(r"(?i)\b(?:may|must|shall)\b", s) and not s.rstrip().endswith("?"): continue
            h = hours(m)
            if h and h not in out: out.append(h)
    return sorted(out)

def delay_damages(sents, h):
    """Delay damages per hour, day or week, with a cap stated as an amount or as a share of the price."""
    for s in sents:
        m = re.search(rf"(?i)({AMT})[^.;]{{0,40}}?\b(?:per|for each|for every|a|each|every)\s+(full |started |part )?(?:calendar )?(hour|day|week)\b", s)
        pre = not m and re.search(rf"(?i)\b(?:per|for each|for every|each|every)\s+(full |started |part )?(?:calendar )?(hour|day|week)\b[^.;]{{0,120}}?({AMT})", s)
        if pre: m = pre; parts = (pre.group(3), pre.group(1), pre.group(2))
        else: parts = m and m.groups()
        if not m or not re.search(r"(?i)delay|late\b|liquidated|damages|penalt", s) or re.search(r"(?i)\bcredit", s): continue
        c, each = cash(parts[0]); unit = {"hour": 1, "day": 24, "week": 168}[parts[2].lower()]; q = h / unit
        g = re.search(rf"(?i)\b{LEN} (?:cure|remedy|waiting|grace)(?: period)?\b", s) or re.search(rf"(?i)\b{LEN} (?:of )?grace\b", " ".join(sents)) or re.search(rf"(?i)\bgrace (?:period )?(?:of )?{LEN}|\bafter (?:the first |an initial ){LEN.replace('<n>', '<n2>').replace('<u>', '<u2>')}", " ".join(sents)); free = 0
        if g: free = hours(g) if g.groupdict().get("n") else float(NUM.get(g.group("n2").lower()) or g.group("n2")) * {"h": 1, "d": 24, "w": 168}[g.group("u2")[0].lower()]
        q = max(0, h - free) / unit
        how = (parts[1] or "").strip().lower(); k = int(q) if how == "full" else -int(-q // 1) if how in ("started", "part") else q
        if k != int(k): return {"missing": f"whether a part {parts[2].lower()} of delay counts"}
        k = int(k); raw = k * each; cap = None
        for z in sents:
            tail = z[m.end():] if z == s else z
            if z != s and not re.search(r"(?i)delay|liquidated", z): continue
            p = re.search(rf"(?i)\b(?:cap\w*|max\w*|exceed\w*|up to|limit\w*)\b[^.;]{{0,30}}?(\d+(?:\.\d+)?)\s?%\s*of\s+(?:the |its )?[^.;]{{0,40}}", tail); a = re.search(rf"(?i)\b(?:cap\w*|max\w*|exceed\w*|up to|limit\w*)\b[^.;%]{{0,30}}?({AMT})", tail)
            if p:
                base = re.search(AMT, p.group(0), re.I) or next((x for y in sents for x in [re.search(rf"(?i)(?:contract )?(?:price|value|sum)\b[^.;]{{0,20}}?({AMT})", y)] if x), None)
                if not base: return {"missing": "the contract price the delay cap is based on"}
                cap = cash(base.group(base.lastindex or 0))[1] * float(p.group(1)) / 100; break
            if a: cap = cash(a.group(1))[1]; break
        got = min(raw, cap) if cap is not None else raw
        return {"currency": c, "amount": got, "cap": cap, "working": (f"after {name(free)} of grace, " if free else "") + f"{k} {parts[2].lower()}{'' if k == 1 else 's'} x {fmt(c, each)} = {fmt(c, raw)}" + (f", held at the {fmt(c, cap)} cap" if cap is not None and raw > cap else "")}
    if any(re.search(r"(?i)\b(?:delay|liquidated) damages\b", s) and re.search(AMT, s, re.I) and not re.search(r"(?i)\bcredit|\bliab", s) for s in sents): return {"missing": "how the delay damages are worked out"}
    return None

def time_credit(terms, h):
    """A credit of so much per cent of the fee for each hour, day or week of outage, up to the credit cap."""
    for s in terms:
        m = re.search(r"(?i)(\d+(?:\.\d+)?)\s?% of (?:the |its )?(?:total )?(?:monthly )?(?:fees?|charges?)\b[^.;%]{0,20}?\b(?:for each|for every|per|each|every)\s+(full |started |part |whole |complete )?(?:\w+ )?(day|week)\b", s)
        if not m or not re.search(r"(?i)credit|rebate|refund", s) or re.search(r"(?i)\bbelow\b", s): continue
        fee = T.fee_of(" ".join(terms))
        if not fee: return {"missing": "the monthly fee"}
        rate, how, unit = float(m.group(1)), (m.group(2) or "").strip().lower(), m.group(3).lower(); q = h / {"hour": 1, "day": 24, "week": 168}[unit]
        if q != int(q) and not how: return {"missing": f"whether a part {unit} of outage counts"}
        k = int(-q // 1 * -1) if how in ("started", "part") else int(q); raw = k * rate / 100 * fee[1]; lim = credit_cap(terms)
        top = None if not lim else lim["amount"] if "amount" in lim else lim["percent_of_fee"] / 100 * fee[1]; got = raw if top is None else min(raw, top)
        return {"currency": fee[0], "amount": round(got, 2), "working": f"{k} {unit}{'' if k == 1 else 's'} x {rate:g}% of {fmt(fee[0], fee[1])} = {fmt(fee[0], raw)}" + (f", held at the {fmt(fee[0], top)} cap" if top is not None and raw > top else "")}
    return None

def exit_right(term, h):
    """A plain 'may terminate if an outage lasts longer than 14 days' rule, or None when the clause needs the full calculator."""
    m = re.search(rf"(?i)\b(longer than|more than|exceed\w*|over|at least)\s+{LEN}", term) or re.search(rf"(?i)\b(?:lasts?|continues? for)\s+()(?:for )?{LEN}\s+or (?:more|longer)", term)
    if not m or len(re.findall(rf"(?i)\b{LEN}", term)) != 1 or re.search(r"(?i)\b(?:business|cumulative|aggregate|total|notice|cure|remed\w+|months?|fails? to|unless|only if|and)\b", term) or not re.search(r"(?i)outage|delay|disruption|closure|down|unavailable|interruption|suspension|event", term): return None
    lim = hours(m); incl = not m.group(1) or m.group(1).lower() == "at least"
    ok = h >= lim if incl else h > lim
    return ok, f"The right to terminate has {'' if ok else 'not '}arisen, because the disruption lasted {name(h)} and the limit is {name(lim)}."

def own_loss(sents, h):
    """The customer's own loss, only when the text gives a rate or a total for this event."""
    for s in sents:
        if not re.search(r"(?i)\b(?:los[et]s?|losing|loss(?:es)?|costs? (?:us|them|it|the customer)|revenue|sales|margin)\b", s) or re.search(r"(?i)\b(?:liab\w+|capped|credit|damages)\b", s): continue
        m = re.search(rf"(?i)({AMT})[^.;]{{0,30}}?\b(?:per|a|an|each|every|/)\s*(hour|day|week)\b", s)
        if m:
            c, x = cash(m.group(1)); u = {"hour": 1, "day": 24, "week": 168}[m.group(2).lower()]
            return c, x * h / u, f"{h / u:g} {m.group(2).lower()}{'' if h == u else 's'} x {fmt(c, x)}"
    return None

def credit_cap(terms):
    """The limit on service credits, as an amount or as a share of the monthly fee."""
    for s in terms:
        if not re.search(r"(?i)credit|rebate|refund", s) or re.search(r"(?i)liab", s): continue
        a = re.search(rf"(?i)\b(?:cap(?:ped)?|max\w*|exceed|limit(?:ed)?|up to|no more than)\b[^.;%]{{0,25}}?({AMT})", s); p = re.search(r"(?i)\b(?:cap\w*(?: at)?|max\w*(?: of| credit(?: is| of)?)?|(?:not|never) exceed|up to|limit\w* to)\s*(?:a total of )?(\d+(?:\.\d+)?)\s?%", s)
        if a: c, x = cash(a.group(1)); return {"applies_to": "service credit", "currency": c, "amount": x}
        if p: return {"applies_to": "service credit", "percent_of_fee": float(p.group(1))}
    return None

def supplier(label, text, spans, month, context=""):
    sents = [reword(s.strip()) for _, s in S.sentences(T.tier_words(text))]; terms = [s for s in sents if not s.endswith("?")]
    cred = " ".join(s for s in terms if re.search(r"(?i)credit|rebate|refund|\b(?:fees?|charges?)\b|uptime|availab|\d (?:a|per|each) month\b|\bmonthly\b", s) and not re.search(r"(?i)terminat|liab|claim\w* within|\bwas down|\bwere down", s))
    term = " ".join(s for s in terms if re.search(r"(?i)terminat|\bexit\b|cancel|walk away|end the (?:contract|agreement)", s) and not (re.search(r"(?i)notice", s) and not re.search(r"(?i)outage|delay|disruption|closure|down|unavailable|interruption|suspension|breach|uptime", s)))
    liab = " ".join(s for s in terms if re.search(r"(?i)liab", s) and not re.search(r"(?i)\bnot (?:be )?liable for\b[^\d]*$", s)); sole = next((s for s in terms if re.search(r"(?i)\b(?:sole|only|exclusive)\b[^.;]{0,30}\bremed", s)), None)
    days = 30; rows, miss = [], []; caps = [x for x in [credit_cap(terms)] if x]
    def cap(kind, c, x):
        x = {"applies_to": kind, "currency": c, "amount": round(x, 2)}
        if x not in caps: caps.append(x)
    def need(x):
        if x and x not in miss: miss.append(x)
    if month:
        y, mo = month; days = ((dt.date(y + mo // 12, mo % 12 + 1, 1)) - dt.date(y, mo, 1)).days
    fact = f"{dt.date(*month, 1):%B %Y}" if month else "a 30-day month"
    x = T.exclusion(sents, sents + [reword(s.strip()) for _, s in S.sentences(context)]); void = None; note = None; gate = None
    found = x
    if x:
        cred = cred.replace(x[2], ""); term = term.replace(x[2], "")
        if x[0] == "applies" and x[1] != "force majeure": void = x
        elif x[0] == "applies" and "force majeure" not in " ".join(terms).lower(): need("whether this event counts as an excluded event under the contract, which could remove what is owed")
        elif x[0] == "possible": note = f"The exclusion for {x[1]} is assumed not to apply."
        elif x[0] == "open": need(f"how this exclusion applies: {x[2].strip().rstrip('.')}")
    if re.search(r"(?i)force majeure", " ".join(terms)) and re.search(r"(?i)\b(?:bush ?fires?|floods?|storms?|cyclone|earthquake|strike|war|pandemic|cyber[- ]?attack|ransomware)\b", text): need("whether this event counts as force majeure under the contract, which could remove what is owed")
    gone = next((s for s in terms if re.search(r"(?i)\b(?:exclud\w+|not (?:be )?liable for|no liability for)\b[^.;]{0,60}\b(?:revenue|profits?|sales|indirect|consequential)", s)), None)
    for h in spans:
        r = {"length": name(h), "hours": h, "lines": []}; owed = {}
        tc = time_credit(terms, h)
        if tc and tc.get("missing"): need(tc["missing"])
        elif tc: owed["service credit"] = (tc["currency"], tc["amount"]); r["service_credit"] = {k: tc[k] for k in ("currency", "amount")}; r["lines"].append(f"Service credit: {fmt(tc['currency'], tc['amount'])} ({tc['working']}).")
        elif re.search(r"(?i)credit|rebate|refund", cred) and re.search(r"\d", cred):
            if h > days * 24: need(f"how the {name(h)} outage splits across months, because credits are worked out monthly")
            else:
                a = T.triggers(f"{cred} In {dt.date(*(month or (2026, 11)), 1):%B %Y} the service was down for {h:g} hours. What service credit is due?")
                m = re.search(rf"(?:which is|service credit is) ({AMT})", a["summary"]) if a else None
                if m: c, x = cash(m.group(1)); owed["service credit"] = (c, x); r["service_credit"] = {"currency": c, "amount": x}; r["lines"].append("Service credit: " + a["summary"].split("which is ", 1)[1] if "which is " in a["summary"] else a["summary"])
                elif a and "No service credit" in a["summary"]:
                    r["service_credit"] = {"amount": 0}; r["lines"].append("No service credit is due."); f = T.fee_of(cred)
                    if f: owed["service credit"] = (f[0], 0.0)
                else: [need(x) for x in (a or {}).get("missing", []) or ["the service credit rate and the monthly fee"]]
        d = delay_damages(terms, h)
        if d and d.get("missing"): need(d["missing"])
        elif d: owed["delay damages"] = (d["currency"], d["amount"]); r["delay_damages"] = {k: d[k] for k in ("currency", "amount")}; d["cap"] is None or cap("delay damages", d["currency"], d["cap"]); r["lines"].append(f"Delay damages: {fmt(d['currency'], d['amount'])} ({d['working']}).")
        plain = exit_right(term, h) if term else None
        if plain: r["can_terminate"] = plain[0]; r["lines"].append(plain[1])
        elif term:
            a = T.triggers(f"{term} In {dt.date(*(month or (2026, 11)), 1):%B %Y} a single outage lasted {h:g} hours. Can the customer terminate?")
            if a and "has arisen" in a["summary"]: r["can_terminate"] = True; r["lines"].append(a["summary"])
            elif a and "has not arisen" in a["summary"]: r["can_terminate"] = False; r["lines"].append(a["summary"])
            but = a and re.search(r"This assumes the exception \(([^)]+)\) does not apply", a["summary"])
            if but:  # termination clause with an 'unless': decided only if the text does not name that cause
                stated = any(re.search(rf"(?i)\b(?:{c})", but.group(1)) and re.search(rf"(?i)\b(?:{f})", context if context else text.replace(term, "")) for _, c, f in T.CAUSES)
                if stated: r["can_terminate"] = None; need(f"whether this event falls under the exception to the right to terminate ({but.group(1)})")
                gate = (but.group(1), "needs checking" if stated else "assumed not to apply", term.strip())
            elif a and ("has arisen" in a["summary"] or "has not arisen" in a["summary"]): pass
            else: r["can_terminate"] = None; [need(x) for x in (a or {}).get("missing", []) or ["what gives the customer the right to terminate"]]
        if void and owed:
            r["before_exclusion"] = [{"for": k, "currency": c, "amount": round(v, 2)} for k, (c, v) in owed.items()]; owed = {k: (c, 0.0) for k, (c, v) in owed.items()}
            for k in ("service_credit", "delay_damages"): r.get(k, {}).update(amount=0) if k in r else None
            r["lines"].append(f"Nothing is owed after all, because the contract rules it out for {void[1]}: {void[2].strip()}")
        cur = {c for c, _ in owed.values()}
        if len(cur) == 1: c = cur.pop(); r["owed"] = {"currency": c, "amount": round(sum(x for _, x in owed.values()), 2)}
        elif len(cur) > 1: need("the exchange rate between the currencies in the contract")
        if liab:
            a = T.triggers(liab + " " + " ".join(s for s in terms if re.search(r"(?i)\bfees?\b", s) and s not in liab) + " What is the most the customer can recover?"); m = re.search(rf"(?:most that can be recovered is|cap is) ({AMT})", a["summary"]) if a else None
            if m:
                c, x = cash(m.group(1)); r["liability_cap"] = {"currency": c, "amount": x}; cap("total liability", c, x)
                if "owed" in r and r["owed"]["currency"] == c and r["owed"]["amount"] > x: r["owed"]["amount"] = x; r["lines"].append(f"The amounts owed are held at the {fmt(c, x)} liability cap.")
            else: [need(x) for x in (a or {}).get("missing", []) if "loss" not in x]
        lo = own_loss(terms, h)
        if lo:
            c, x, w = lo; r["stated_loss"] = {"currency": c, "amount": round(x, 2)}; r["lines"].append(f"Stated loss: {fmt(c, x)} ({w}).")
            if "owed" in r and r["owed"]["currency"] == c: g = max(0, x - r["owed"]["amount"]); r["loss_not_covered"] = {"currency": c, "amount": round(g, 2)}; r["lines"].append(f"The amounts owed leave {fmt(c, g)} of that loss uncovered" + ("." if gone else ", and the contract makes them the only remedy." if sole else ". A claim for more would need to be proved" + (f" and cannot pass the {fmt(c, r['liability_cap']['amount'])} cap." if r.get("liability_cap", {}).get("currency") == c else ".")))
            elif r.get("liability_cap", {}).get("currency") == c and x > r["liability_cap"]["amount"] and not gone: r["lines"].append(f"At most {fmt(c, r['liability_cap']['amount'])} of that loss can be recovered, which is the liability cap.")
            if gone: r["loss_excluded_by"] = gone; r["lines"].append("The contract excludes liability for this kind of loss: " + gone)
        rows.append(r)
    if not any("owed" in r or "can_terminate" in r or "service_credit" in r for r in rows) and not miss: need("the contract terms: service credits or delay damages, the fee and any cap")
    if not miss and not any(r["lines"] for r in rows): need("the contract terms: service credits or delay damages, the fee and any cap")
    x = found; state = x and ("needs checking" if x[0] == "open" or x[0] == "applies" and x[1] == "force majeure" else "applied" if x[0] == "applies" else "assumed not to apply")
    excl = [{"cause": x[1] or None, "status": state, "clause": x[2].strip()}] if x else []
    if gate: excl.append({"cause": gate[0], "status": gate[1], "clause": gate[2]})
    if gate and gate[1] != "needs checking" and not note: note = f"The exclusion on termination ({gate[0]}) is assumed not to apply."
    return {"supplier": label, "caps": caps, "exclusions": excl, "scenarios": rows, "missing": miss, "assumptions": [f"The whole disruption falls in {fact}." if month else "The whole disruption falls in one 30-day month.", "The disruption counts in full. Maintenance windows are not applied."] + ([note] if note else [])}

def provider(s, c):
    """One supplier's result in a flat shape for an app: a row for each length, then the caps, exclusions and missing facts."""
    rows = [{"hours": r["hours"], "length": r["length"], "currency": r.get("owed", {}).get("currency"), "amount_owed": r.get("owed", {}).get("amount"), "cap_reached": bool(r.get("owed", {}).get("amount")) and any(re.search(r"\bheld at the\b|\bcap\)|\bafter the cap\b|\bbefore the [^.]{1,30} cap\b", x) for x in r["lines"]), "can_terminate": r.get("can_terminate")} for r in s["scenarios"]]
    return {"provider": s["supplier"], **({"id": c["id"]} if isinstance(c.get("id"), (str, int)) else {}), "by_length": rows, "caps": s["caps"], "exclusions": s["exclusions"], "missing": s["missing"]}

def impact(text, contracts=None, lasts=None):
    """None when the text does not ask what a disruption of a given length costs."""
    text = T.exceptions(E.currencies(re.sub(r"\s+", " ", text or "").strip())); text = apart(spell_out(text)); sents = [s for _, s in S.sentences(text)]
    spans = sorted({float(x) for x in (lasts or []) if isinstance(x, (int, float)) and 0 < x <= 8784}) or lengths(sents)
    if spans and not contracts and (y := several(text, spans)): return y
    if not spans or not (contracts or re.search(r"(?i)\b(?:owe[ds]?|cost\w*|expos\w*|financial\w*|impact|consequence\w*|worth|recover|compensat\w*|how much|what (?:do|would|will|can) (?:we|I|they) (?:get|receive|claim)|(?:we|I) (?:lose|lost|are losing)|(?:how do|where do) (?:we|I|they) stand|give (?:us|me)|get back|can (?:we|I|they)(?=\?)|outages? of \d|what (?:is|are) (?:due|payable)|scenario\w*|simulate\w*|what happens|our (?:legal |contract )?position|where do we stand|(?:could|may|might|can) last|(?:can|could|may) (?:I|we|they|the customer) (?:leave|terminate|walk away|exit|cancel|get out))\b", text)): return None
    out = re.search(r"(?i)\b(?:contract|agreement|policy|terms|sla|supplier|provider)\b[^.;]{0,30}\b(?:exclud\w+|(?:is|are) not liable for|do(?:es)? not cover)\b([^.;]*)", text)
    if out and not contracts and not re.search(r"(?i)revenue|profit|indirect|consequential|\bunless\b|\bexcept", out.group(1)):  # the event itself is named as excluded
        rest = text.replace(out.group(0), " "); hit = next((w for w in (r"cyber\W?(?:attack|incident)s?|ransomware|hack\w*", r"floods?|flooding", r"strikes?|industrial action", r"fires?|bush ?fires?", r"storms?|cyclones?|hurricanes?", r"power (?:cuts?|outages?|failures?)", r"pandemics?", r"earthquakes?") if re.search(rf"(?i)\b(?:{w})\b", out.group(1)) and re.search(rf"(?i)\b(?:{w})\b", rest)), None)
        if hit:
            why = re.search(rf"(?i)\b(?:{hit})\b", out.group(1)).group(0).lower(); say = f"Nothing is owed. The disruption came from an event the contract excludes ({why}), so its credits or delay payments do not apply."
            return {"verdict": "Compliant", "summary": say, "obligations": [f"Excluded: {out.group(0).strip()}."], "totals": [{"length": name(h), "hours": h, "owed": [], "can_terminate": []} for h in spans], "providers": [], "suppliers": [], "missing": [], "confidence": 0.85, "clauses": [out.group(0).strip()]}
    m = re.search(r"(?i)\b(January|February|March|April|May|June|July|August|September|October|November|December) (20\d\d)\b", text)
    month = (int(m.group(2)), dt.datetime.strptime(m.group(1).title(), "%B").month) if m else None
    subs = [supplier(str(c.get("supplier") or f"Contract {i + 1}")[:200], T.exceptions(E.currencies(str(c.get("terms") or ""))), spans, month, text) for i, c in enumerate(contracts)] if contracts else [supplier("The supplier", text, spans, month)]
    need = "the contract terms: service credits or delay damages, the fee and any cap"
    if all(s["missing"] == [need] and not any(r["lines"] for r in s["scenarios"]) for s in subs):
        return {"verdict": "Unclear", "summary": f"The cost under the contract cannot be worked out. Still needed: {need}.", "obligations": [], "totals": [], "providers": [provider(s, c) for s, c in zip(subs, contracts or [{}])], "suppliers": subs, "missing": [need], "confidence": 0.8, "clauses": []}
    tot, parts = [], []
    for k, h in enumerate(spans):
        rs = [(s["supplier"], s["scenarios"][k]) for s in subs]; by = {}
        for _, r in rs:
            if "owed" in r: by[r["owed"]["currency"]] = by.get(r["owed"]["currency"], 0) + r["owed"]["amount"]
        out = [n for n, r in rs if r.get("can_terminate")]; und = [n for n, r in rs if "can_terminate" in r and r["can_terminate"] is None]
        tot.append({"length": name(h), "hours": h, "owed": [{"currency": c, "amount": round(x, 2)} for c, x in by.items()], "can_terminate": out})
        s = f"{name(h)}: " + (" and ".join(fmt(c, x) for c, x in by.items()) + " owed" if by else "" if "can_terminate" in rs[0][1] and len(subs) == 1 and not rs[0][1].get("service_credit") else f"your own loss is {fmt(rs[0][1]['stated_loss']['currency'], rs[0][1]['stated_loss']['amount'])}, by the figures you gave" if len(subs) == 1 and "stated_loss" in rs[0][1] else "no amount can be worked out")
        if len(subs) > 1: s += f", and the customer can leave {', '.join(out)}" if out else ""
        elif "can_terminate" in rs[0][1]: s += ", and the customer can terminate" if out else ", and the right to terminate is undecided" if und else ", and the customer cannot terminate yet"
        parts.append(s.replace(": , and ", ": "))
    miss = list(dict.fromkeys(x if len(subs) == 1 else f"{s['supplier']}: {x}" for s in subs for x in s["missing"]))
    owed = any(any(o["amount"] for o in t["owed"]) or t["can_terminate"] for t in tot)
    res = {"verdict": "Non-compliant" if owed and not miss else "Unclear" if miss else "Compliant", "summary": "If the disruption lasts " + "; ".join(parts) + "." + (" Still needed: " + "; ".join(miss) + "." if miss else "") + "".join(f" {a}" for a in dict.fromkeys(a for s in subs for a in s["assumptions"] if a.startswith("The exclusion"))),
           "obligations": [f"{s['supplier'] + ', ' if len(subs) > 1 else ''}{r['length']}: {x}" for s in subs for r in s["scenarios"] for x in r["lines"]], "totals": tot, "providers": [provider(s, c) for s, c in zip(subs, contracts or [{}])], "suppliers": subs, "missing": miss,
           "simulated": bool(re.search(r"(?i)\b(?:if|what if|suppose|simulat\w*|scenario\w*|would|hypothetical\w*)\b", text)) or bool(lasts), "assumptions": list(dict.fromkeys(a for s in subs for a in s["assumptions"])), "confidence": 0.8 if miss else 0.9, "clauses": [x for x in sents if is_term(x) and not x.rstrip().endswith("?")][:12]}
    if re.search(r"(?i)\b(?:cyber|ransom\w*|breach of (?:personal )?data|data breach|hack\w*|malware)\b", text):
        rep = check(text)
        if rep["deadlines"]: res["reporting"] = {k: rep[k] for k in ("answer", "deadlines", "missing", "checked_on")}
    return res
