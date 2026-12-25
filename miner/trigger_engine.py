"""What a contract triggers after an outage or other event, worked out from plain English.

Covers service credits and their caps, claim deadlines, force majeure and incident notices,
termination rights, cure periods and liability caps. Dates and amounts are computed in code.
A module returns None when its clause is not in the text, and names the missing fact when the
clause is there but cannot be applied. Standard library only.
"""
import re, math, calendar, datetime as dt

try:
    import engine as E, sla_engine as S
except ImportError:
    from . import engine as E, sla_engine as S

N = r"(\d+(?:\.\d+)?)"
WITHIN = re.compile(r"(?i)(?:within|no later than|not later than|inside)\s+(?:a maximum of |the first )?" + N + r"[ -]?(?:\(\d+\)\s*)?(calendar |business |working |clear )?(minute|hour|day|week|month)s?\b(?:'s?)?\s*(?:of|after|from|following|once)?\s*([^.;]*)")
NOTICE = r"notif\w+|notice\w*|inform\w*|report\w*|tell|told|advis\w+|alert\w*|claim\w*|request\w*|submit\w*|lodg\w+|fil(?:e|ed)|dispute[sd]?|written to|wrote to"
ROLE = [
    ("notice", r"notif(?:ied|ication)|notice of [\w ]{1,40}?(?:given|sent|served|issued|received)|notice (?:was |is )?(?:given|sent|served|issued|received|reached|came|arrived|dated|went)|(?:gave|sent|served|issued|received|provided) (?:[\w'’]+ ){0,4}?(?:notice|notification|claim|request|report)|informed|reported|told|advised|alerted|claimed|submitted|lodged|filed|(?:claim|request|report|notice|notification|email|letter) (?:was |is |came |went |only |finally )*(?:made|sent|in|out|on|at|arrived|received|reached|landed|came|got)|(?:reported|notified|disclosed) (?:the |a |its )?(?:\w+ )?(?:breach|incident|outage|event|attack|fault)|made (?:\w+ ){0,3}claim|asked for|requested|applied for|emailed|wrote|disputed|(?:claim|notice|report)(?=:)"),
    ("aware", r"(?:discover\w*|detect\w*|identified|noticed|found|confirmed|aware of) (?:the |a |its |an )?(?:\w+ )?(?:breach|incident|outage|event|attack|fault|fire|flood)|aware|discover\w*|detect\w*|learn\w*|found out|noticed|identified|realis\w+|realiz\w+|confirmed"),
    ("cure", r"(?:cured|remedied|fixed|corrected|rectified|resolved) (?:the |its |that )?(?:\w+ )?(?:breach|fault|problem|defect|failure)|cured|remedied|fixed|corrected|rectified|put right|resolved"),
    ("terminate", r"terminated|termination (?:notice|letter)|ended the (?:contract|agreement)"),
    ("event", r"began|begun|started|struck|occur\w*|happen\w*|hit|went down|outages?|fail\w*|flood\w*|fire|storm|cyclone|strike|breach\w*|incident|earthquake|burst|trip\w*|collaps\w+|explo\w+|spill\w*|leak\w*|invoice(?: is| was)?(?: dated| issued)?|crash\w*|loss|was down|offline|lost|cut|shut|closed|blocked|event|attack\w*|downtime"),
]
MISS = r"(?i)\b(?:no (?:written )?(?:notice|notification|claim|report)|never (?:notified|informed|told|claimed|reported)|(?:has|have|had|was|were|did) ?n[o']t (?:yet )?(?:been )?(?:notif\w+|inform\w*|give\w* notice|claim\w*|report\w*|told|tell|submit\w*|made))"


def _add(d, n, unit, biz):
    if unit == "week": return d + dt.timedelta(weeks=n)
    if unit == "month":
        y, m = divmod(d.month - 1 + int(n), 12); y += d.year
        return d.replace(year=y, month=m + 1, day=min(d.day, calendar.monthrange(y, m + 1)[1]))
    if not biz: return d + dt.timedelta(days=n)
    k = int(n)
    while k:
        d += dt.timedelta(1); k -= d.weekday() < 5
    return d

def _d(x): return f"{x.day} {x:%B %Y}"
def _t(x): return f"{x:%H:%M} on {_d(x)}"

def moments(t):
    """Every date or date and time: position, earliest and latest possible instant, text."""
    out = []
    for x in S.stamps(t):  # a bare time takes the date before it
        if x["explicit"] or x["dated"] or out: out.append(dict(i=x["i"], j=x["j"], lo=x["utc"], hi=x["utc"], day=x["local"].date(), timed=True, dated=x["dated"] or bool(out and out[-1]["dated"])))
    year = re.search(r"\b20\d\d\b", t)
    for m in re.finditer(S.SHORT_DATE, t, re.I):
        if any(o["i"] <= m.start() < o["j"] for o in out): continue
        s = m.group(0); has = re.search(r"\d{4}", s)
        d = E.parse_date(s if has else f"{s} {year.group(0) if year else 2026}")
        if d: a = dt.datetime.combine(d, dt.time()); out.append(dict(i=m.start(), j=m.end(), lo=a, hi=a + dt.timedelta(1), day=d, timed=False, dated=bool(has or year)))
    return sorted(out, key=lambda o: o["i"])

def split(t):
    """Contract terms and facts, by sentence. A sentence with a duty or 'within N days' and no date is a term."""
    terms, facts = [], []
    for p, s in S.sentences(t):
        rule = re.search(r"(?i)\b(?:must|shall|(?<!in )(?<!for )(?<!during )may(?! 20\d\d)|will|capped|caps|limited to|not exceed|entitle\w*|requires?|only if|provided|unless|if|credit of|per cent|guarantees?|promises|commits|allows?|lapses?|expires?|clause|exclud\w+|terminate if|(?:gives|lets|grants|credits) (?:us|the|a|an|you)|grants|triggers|allowed if|permitted if|\d+ (?:business |working )?days'? notice|earns|has \d+ (?:business |working |calendar )?days to|cap on (?:the )?liability|can (?:end|exit|leave|cancel|terminate)|liability cap|service credit schedule|sole remedy|credits? (?:is|are|applies|of) \d+|do(?:es)? not apply|refunds?)\b", s) or re.search(rf"(?i)\bcredits? (?:{E.CUR})?\s?\d|\d\s?% (?:service )?(?:credit|refund|rebate)|\b(?:contract|terms?|credits?|clause|sla|cap):", s) or WITHIN.search(s) and not re.search(r"(?i)\b(?:was|were|did)\b", s)
        dated = re.search(S.SHORT_DATE, s, re.I) or re.search(r"\b\d{1,2}:\d\d\b", s)
        q = s.rstrip().endswith("?")
        (terms if rule and not dated and not q else facts).append((p, s))
    return terms, facts

def roles(t, facts):
    """First moment for each role, taken from the verb nearest to it in the same sentence."""
    out = {}
    for m in moments(t):
        hit = next(((p, s) for p, s in facts if p <= m["i"] < p + len(s)), None)
        if not hit: continue
        p, s = hit; i, j = m["i"] - p, m["j"] - p; a, b = S.clause_bounds(s, i, j); best = None
        for rank, (k, rx) in enumerate(ROLE):
            for v in re.finditer(rf"(?i)\b(?:{rx})\b", s):
                d = (i - v.end()) if v.end() <= i else (v.start() - j + 25 if v.start() >= j else 0)
                if not a <= v.start() < b: d += 40
                if best is None or (d, rank) < best[:2]: best = (d, rank, k)
        asof = re.search(r"(?i)(?:as (?:of|at)|today is|it is now|by now, |now)\s*$|\bstill\b[^,;]{0,30}\b(?:on|at|by)\s*$", s[:i])
        k = "asof" if asof else best[2] if best else None
        if k: out.setdefault(k, m)
        else: out.setdefault("other", m)
    if "event" not in out and "other" in out: out["event"] = out["other"]
    return out

def result(verdict, lines, summary, conf=0.9, missing=()):
    return dict(verdict=verdict, obligations=lines, summary=summary, confidence=conf, missing=list(missing))

def tier_words(t):
    """'below 98% it gets 25%, which is the cap' in the wording the tier reader knows."""
    return re.sub(r"(?i)(\b(?:below|under|less than) \d{2}(?:\.\d+)?\s?%),? (?:it|they|we|the (?:customer|client|buyer)) (?:gets?|receives?|(?:is|are) (?:owed|due)) (?:a )?(\d+(?:\.\d+)?\s?%)(?: (?:service )?credit)?(?:,? which is the (?:cap|maximum|most))?(?! of| back)", r"\1 a \2 service credit applies", t)

def fee_of(t):
    """(currency, amount per month, amount per year, wording)"""
    t = re.sub(rf"(?i)\b(?:cap(?:ped)?|max\w*|exceed\w*|limit(?:ed)?|up to|no more than)\b[^.;%]{{0,25}}?(?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?(?:\s*(?:per|a|an|each|every|in any)\s*(?:month|year|quarter|annum))?", " ", t)  # a cap is not the fee
    lead = re.search(rf"(?i)((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?)\s*(monthly|annual|yearly|quarterly)\s+(?:\w+\s){{0,2}}?(?:fees?|charges?|price|subscription|payment|rent)\b", t)
    if lead: (c, x), u = E.money(lead.group(1))[0], lead.group(2).lower(); k = 12 if u[0] == "m" else 4 if u[0] == "q" else 1; return c, x * k / 12, x * k, u
    m = re.search(rf"(?i)(monthly|annual|yearly|quarterly)\s+(?:\w+\s){{0,2}}?(?:fees?|charges?|price|subscription|payment|rent|spend|bill|invoice)\s*(?:is|are|was|were|of|:|=|at)?\s*(?:(?:{E.CUR})\s?[\d,.]+)", t)
    m2 = re.search(rf"(?i)((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?)\s*(?:per|a|an|each|every|/)\s*(month|year|quarter|annum)", t) or re.search(rf"(?i)(?:fees?|charges?|pays?|paid|price)\b[^.;]{{0,40}}?((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?)\s*(monthly|annually|yearly|quarterly)", t)
    m4 = re.search(rf"(?i)(?:charged|paid|pay|billed|invoiced) ((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?) (?:for|in) (?:the|that|this) (month|year)", t)
    if not m and not m2: m2 = m4
    if not m and not m2:
        m5 = re.search(rf"(?i)(?:fees?|charges?|amounts?|sums?)\b[^.;]{{0,30}}?\b(?:last|preceding|previous|prior|past|trailing) (?:(\d+) months|(year|quarter|month))\b[^.;\d%]{{0,25}}?((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?)", t) or re.search(rf"(?i)()(?:()((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?))\s+(?:in|of) (?:fees|charges)[^.;]{{0,30}}?(?:last|preceding|previous|prior|past|trailing) (?:12 months|year)\b", t)
        if m5:
            c, x = E.money(m5.group(3))[0]; n = int(m5.group(1) or {"quarter": 3, "month": 1}.get((m5.group(2) or "").lower(), 12))
            return c, x / n, x / n * 12, "year"
    if m: c, x = E.money(m.group(0))[0]; u = m.group(1).lower()
    elif m2: c, x = E.money(m2.group(1))[0]; u = m2.group(2).lower()
    else:
        m3 = re.search(rf"(?i)\b(?:fees?|charges?)\b[^.;]{{0,30}}?\b(?:for (?:the|that) month|in \w+|that month)\b[^.;]{{0,12}}?((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?)", t)
        m3 = m3 or re.search(rf"(?i)(?:^|[.;,]\s)(?:the |our |its )?(?:service )?(?:fees?|charges?|price)\s*(?:is|are|was|of|:|=|at)?\s*((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?)", t) if re.search(r"(?i)\bper month|monthly|in (?:january|february|march|april|may|june|july|august|september|october|november|december)\b|(?:january|february|march|april|may|june|july|august|september|october|november|december) 20\d\d", t) else m3
        if not m3: return None
        c, x = E.money(m3.group(1))[0]; u = "month"
    k = 12 if u.startswith(("mon",)) else 4 if u.startswith("q") else 1
    return c, x * k / 12, x * k, u

# ------------------------------------------------------------------ service credits
def tiers_of(terms):
    """Tiers in one sentence, or spread over several ('99% to 99.9% earns 10%; below 99% earns 25%')."""
    one = _tiers(terms)
    if len(terms) < 2: return one
    if not one[1]: return _tiers([(0, " ".join(s for _, s in terms))])
    each = [(s, x) for p, s in terms for x in [_tiers([(p, s)])[1]] if x]  # further tiers in later sentences
    every = [y for _, x in each for y in x]
    return (" ".join(s for s, _ in each), every) if len({a for a, _ in every}) == len(every) > len(one[1]) else one

def _tiers(terms):
    """[(threshold %, credit %)] read from 'below 99.9% ... 10%' or '10% ... below 99.9%' wording."""
    for _, s in terms:
        if not re.search(r"(?i)credit|refund|rebate|% off|% of (?:the |that |its |a )?(?:\w+ )?(?:fee|charge)", s): continue
        toks = []
        for m in S.PCT_RE.finditer(s):
            pre, post = s[:m.start()], s[m.end():]; v = float(m.group(1))
            if re.search(r"(?i)(?:cap\w*(?: at)?|max\w*(?: of)?|exceed|up to|limit\w* to)\s*$", pre): continue
            if v >= 80 and re.match(r"(?i)\s*(?:uptime |availability )?(?:or (?:higher|above|more|better|over)|and above|\+)", post.lstrip("% ")): continue
            low = re.search(r"(?i)(?:below|less than|under|<|lower than|short of|miss(?:es|ed)?|(?:fails?|failed) to (?:reach|meet)|(?:not|n't) (?:reach|meet)|not reached)\s*$", pre)
            rng = v >= 80 and re.match(r"(?i)\s*(?:to|-|and|but)\s*(?:less than |below |under )?\d", post)
            if v >= 80 and toks and re.search(r"(?i)(?:but|and|,)\s*(?:is |it is |was )?(?:still )?(?:at least|not (?:below|less than|under)|no (?:lower|less) than|at or above|above|over)\s*$", pre): continue
            top = v >= 80 and re.search(r"(?i)(?:%|per ?cent)\s*(?:to|-|and|but|or)\s*(?:less than |below |under )?$", pre)
            if low or rng or top: toks.append(("T", v))
            elif v >= 80 and re.search(r"(?i)(?:guarantee[sd]?|commit\w*|target|sla|promis\w+|uptime of|availability of)\s*(?:is |of )?$", pre): continue
            else: toks.append(("C", v))
        joined = []
        for k, v in toks:  # '99.0% to below 99.9%' is one tier with the upper limit as its threshold
            if k == "T" and joined and joined[-1][0] == "T": joined[-1] = ("T", max(v, joined[-1][1]))
            else: joined.append((k, v))
        if len(joined) >= 2 and len(joined) % 2 == 0 and all(a[0] != b[0] for a, b in zip(joined[::2], joined[1::2])):
            return s, [(a[1], b[1]) if a[0] == "T" else (b[1], a[1]) for a, b in zip(joined[::2], joined[1::2])]
    return None, []

def steps(t, terms, facts):
    """'2% credit for each 0.1% below 99.9%': the credit grows with the shortfall."""
    for _, s in terms:
        m = re.search(rf"(?i)\b(?:each|every|per)\s+(?:(full|whole|complete)\s+)?{N}\s?(?:%|percentage points?)(?: points?)?\s*(?:\w+\s+){{0,5}}?(?:below|under|short of)\s*(?:the )?(?:{N}\s?%|(?:sla|target|guarantee))", s)
        if not m: continue
        rest = s[:m.start()] + " | " + s[m.end():]
        rate = next((x for x in re.finditer(rf"(?i){N}\s?%", rest) if float(x.group(1)) < 80 and not re.search(r"(?i)(?:cap\w*(?: at)?|max\w*(?: of)?|exceed|up to|limit\w* to)\s*$", rest[:x.start()])), None)
        if not rate: return None
        T = " ".join(x for _, x in terms); tg = float(m.group(3)) if m.group(3) else next((float(x.group(1)) for x in S.PCT_RE.finditer(T) if float(x.group(1)) >= 80), None)
        if tg is None:  # "The uptime SLA is 99.5% a month" states the target, not what happened
            aim = [(x, float(v.group(1))) for x in facts for v in [S.PCT_RE.search(x[1])] if v and float(v.group(1)) >= 80 and re.search(r"(?i)\b(?:sla|target|commit\w*|guarantee\w*|service level)\b", x[1]) and not re.search(r"(?i)\b(?:was|were|fell|dropped|achieved|actual|recorded|came in|came to)\b", x[1])]
            if len({v for _, v in aim}) == 1: tg = aim[0][1]; facts = [x for x in facts if x not in [y for y, _ in aim]]
        if tg is None: return result("Unclear", [s.strip()], "The service credit cannot be worked out. Still needed: the uptime target.", 0.8, ["the uptime target"])
        r = S.check(f"The SLA is {tg:g}% uptime. " + " ".join(x for _, x in facts)); up = [c for c in r["checks"] if c["metric"] == "uptime"]
        if len(up) != 1: return result("Unclear", [s.strip()], "The service credit cannot be worked out. Still needed: the measured uptime or downtime.", 0.8, ["the measured uptime or downtime"])
        u = up[0]["measured_pct"]; q = max(0.0, tg - u) / float(m.group(2)); k = round(q) if abs(q - round(q)) < 1e-6 else math.floor(q) if m.group(1) else None
        top = re.search(rf"(?i)(?:cap\w*(?: at)?|max\w*(?: of| credit(?: is| of)?)?|(?:not|never) exceed|up to|limit\w* to)\s*(?:a total of )?{N}\s?%", T)
        if k is None and top and math.floor(q) * float(rate.group(1)) >= float(top.group(1)): k = math.floor(q)  # already at the cap, so the part step changes nothing
        if k is None: return result("Unclear", [up[0]["working"]], f"The service credit cannot be worked out. Still needed: whether part of a {m.group(2)}% step counts, because the shortfall is {q:.2f} steps.", 0.8, ["how a part step is counted"])
        if not k: return result("Compliant", [up[0]["working"]], f"No service credit is due. Uptime was {S.pct(u)} against {S.pct(tg)}.")
        pc = raw = k * float(rate.group(1)); cap = re.search(rf"(?i)(?:cap\w*(?: at)?|max\w*(?: of| credit(?: is| of)?)?|(?:not|never) exceed|up to|limit\w* to)\s*(?:a total of )?{N}\s?%", T)
        why = f"uptime of {S.pct(u)} is {k} step{'' if k == 1 else 's'} of {float(m.group(2)):g}% below {S.pct(tg)}, at {float(rate.group(1)):g}% each"
        if cap and pc > float(cap.group(1)): pc = float(cap.group(1)); why += f", which is {raw:g}% before the {pc:g}% cap"
        fee = fee_of(t); money = f", which is {E.fmt_money(fee[0], round(fee[1] * pc / 100, 2))} on a monthly fee of {E.fmt_money(fee[0], round(fee[1], 2))}" if fee else ""
        return result("Non-compliant", [up[0]["working"], f"Service credit: {why} -> {pc:g}%{money}."], f"The provider missed the uptime level and owes {'an' if f'{pc:g}'.startswith(('8', '11', '18')) and not f'{pc:g}'.startswith('110') else 'a'} {pc:g}% service credit{money}, because {why}." + ("" if fee else " The fee is not stated, so the amount cannot be given."), 0.92, [] if fee else ["the fee, to turn the percentage into an amount"])
    return None

CAUSES = [  # (name, in the clause, stated as the cause in the facts)
    ("a cyber attack", r"cyber|hack\w*|malicious|ransom\w*|malware|security (?:incident|breach|attack)", r"cyber|hack\w*|ransom\w*|malware|security (?:incident|breach|attack)"),
    ("a strike", r"strikes?\b|industrial action", r"strikes?\b|industrial action"),
    ("force majeure", r"force majeure|natural disaster|act of god|beyond [\w' ]{0,30}control", r"force majeure|flood\w*|storm\w*|cyclone|bush ?fires?|earthquake|lightning|strikes?\b|war\b|pandemic"),
    ("the customer's own systems", r"(?:customer|client|user)(?:'s|s')? own (?:\w+ )?(?:systems?|sites?|premises|equipment|network|infrastructure|facilit\w+|buildings?)", r"(?:warehouse|site|system|network|server|equipment|building|facility|premises|plant)s? (?:is|are|was|were|belongs? to) (?:ours|us|the customer(?:'s)?|the client(?:'s)?)\b|\b(?:our|the customer's|the client's) own (?:\w+ )?(?:warehouse|site|system|network|server|equipment|building|facility|premises|plant)"),
    ("the customer's own actions", r"(?:customer|client|user)s?(?:'s|')? (?:own |has |have )?(?:caus\w+|fault|act\w*|error|equipment|misuse|negligen\w+)|caused by (?:the |a )?(?:customer|client|user)", r"(?:customer|client|user|we)(?:'s|')? (?:own |had |itself |did not |didn't |has not |hasn't )?(?:caus\w+|fault|error|equipment|hardware|misuse|negligen\w+)|caused by (?:the |a |our )?(?:customer|client|user|own)"),
    ("a third party", r"third[- ]part\w+|upstream|subcontractor|(?:internet|telecom\w*|network|power|cloud) (?:provider|supplier|carrier)", r"third[- ]part\w+|upstream|subcontractor|(?:internet|telecom\w*|network|power|cloud) (?:provider|supplier|carrier)"),
    ("the customer's unpaid invoices", r"arrears|overdue|unpaid|not paid|late (?:in )?pay\w*", r"arrears|overdue|unpaid|owes|behind (?:on|with)"),
    ("maintenance", r"mainten\w+|planned|scheduled|upgrade", r"mainten\w+|planned|scheduled|upgrade"),
]
EXCL = r"(?i)\b(?:not|never|n't) (?:be )?(?:owe|pay|give|liable|responsible)\b[^.;]{0,30}\b(?:credits?|rebates?|damages|outages?|downtime|delays?|interruptions?|disruptions?)\b|\bnot (?:be )?(?:liable|responsible) for (?:any |a )?(?:cyber|hack|ransomware|malware|malicious|security (?:incident|breach|attack)|force majeure|(?:events?|causes?|matters?|anything) beyond)|\b(?:credits?|rebates?|compensation|(?:delay |liquidated )?damages)\b[^.;]{0,50}\b(?:not (?:be )?(?:appl\w+|payable|due|owed|given|available|accrue|earned)|excluded)|\bno (?:service )?(?:credits?|rebates?|compensation|(?:delay |liquidated )?damages)\b[^.;]{0,20}\b(?:is|are|will be|shall be|apply|applies|due|payable|for)\b|\b(?:outages?|downtime|hours?|minutes?|time|periods?|delays?|closures?|interruptions?|events?)\b[^.;]{0,60}\b(?:(?:is|are|be) (?:excluded|disregarded|ignored|exempt)|(?:do|does|will|shall)(?: not|n't) count)|\bexclud(?:es|ing)\b[^.;]{0,40}\b(?:outages?|downtime|delays?|time)|\bexcludes?\b[^.;]{0,50}\bown (?:\w+ )?(?:systems?|sites?|premises|equipment|network|infrastructure|facilit\w+|buildings?)"

def exceptions(t):
    """An exception inside the credit clause ('..., except where a cyber attack causes it') becomes a sentence of its own."""
    t = re.sub(r"(?i)\b(credits? [^.;]{4,200}?),? but (excludes? [^.;]+)", r"\1. It \2", t)
    known = lambda y: not re.search(r"\d", y) and any(re.search(rf"(?i)\b(?:{c})", y) for _, c, _ in CAUSES)
    out = []
    for _, s in S.sentences(t):
        what = "damages" if re.search(r"(?i)\bdamages\b", s) else "credits" if re.search(r"(?i)\b(?:credits?|rebates?)\b", s) else None
        if what and not s.rstrip().endswith("?") and re.search(r"\d", s):
            m = re.match(r"(?i)(\s*)(?:unless|except (?:where|when|if|for)|other than (?:where|when|for))\s+([^,;]+),\s*(.+)$", s)
            if m and known(m.group(2)): s = f"{m.group(1)}{m.group(3)[0].upper()}{m.group(3)[1:]} No {what} are payable for this: {m.group(2)}."
            else:
                m = re.match(r"(?i)(.+?),?\s*\(?\b(?:unless|except(?:ing)?(?: (?:where|when|if|for|in the case of|to the extent))?|other than(?: (?:where|when|for))?|but not (?:where|when|if|for))\s+([^,;)]+?)\)?\.?\s*$", s)
                if m and known(m.group(2)): s = f"{m.group(1)}. No {what} are payable for this: {m.group(2)}."
        out.append(s)
    return "".join(out)

def exclusion(sents, facts):
    """(state, name, clause): 'applies', 'possible' when the cause is not stated, 'open' when the clause is not understood."""
    out = []
    for s in sents:
        if s.rstrip().endswith("?") or not re.search(EXCL, s) or re.search(r"\d\s?%", s) or re.search(r"(?i)unless (?:it is |they are )?(?:claimed|requested)|if (?:not claimed|claimed late)", s): continue
        F = " ".join(x for x in facts if x.strip() != s.strip() and x.strip() not in s); names = [(n, f) for n, c, f in CAUSES if re.search(rf"(?i)\b(?:{c})", s)]
        if re.search(r"(?i)\bfirst (?:\d+|\w+) (?:hours?|minutes?|days?)", s) and not names: out.append(("open", "", s)); continue
        if not names: out.append(("open", "", s)); continue
        state = []
        for n, f in names:
            if n == "maintenance":  # a maintenance period given in hours is left to the uptime calculation
                if re.search(r"(?i)\b(?:all (?:of (?:it|which|that|this) )?(?:was |for |during )?|entirely |because of |due to |caused by |resulted from |(?:was|were) (?:for |during )?)(?:the |a )?(?:planned|scheduled) maintenance", F): state.append(("applies", n))
                continue
            m = re.search(rf"(?i)\b(?:{f})", F)
            no = m and re.search(r"(?i)\bnot\b|n't", m.group(0)) or m and re.search(r"(?i)\b(?:not|no|never|nothing|without|n't)\b[^.;]{0,40}$", F[:m.start()]) or m and re.match(r"(?i)[^.;]{0,20}\b(?:did not|was not|were not|didn't|wasn't)\b", F[m.end():])
            state.append(("possible" if not m else "denied" if no else "applies", n))
        for k in ("applies", "possible"):
            hit = [n for a, n in state if a == k]
            if hit: out.append((k, " or ".join(hit), s)); break
    order = ["applies", "open", "possible"]
    return min(out, key=lambda x: order.index(x[0])) if out else None

LEN = r"(\d+(?:\.\d+)?)[ -]?(hour|day|week)s?\b"
STOP = r"(?:outages?|downtime|disruptions?|interruptions?|delays?|stoppages?|closures?|shutdowns?|unavailability)"
OVER = rf"(?i)(?:\b(?:longer than|more than|exceed(?:s|ing|ed)?|over|beyond|past|at least)\s+(?:a period of )?{LEN}(?! (?:notice|of notice))|\b{LEN}\s+or (?:more|longer))"

def limit(m):
    """(hours, whether the limit itself counts) from an OVER match."""
    n, u = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    return float(n) * {"hour": 1, "day": 24, "week": 168}[u.lower()], bool(m.group(3)) or m.group(0).lower().startswith("at least")

def span(h): return f"{h:g} hour{'' if h == 1 else 's'}" if h <= 72 or h % 24 else f"{h / 24:g} days"

def lasted(facts):
    """Hours the one outage lasted, when the facts give a length or a start and an end."""
    F = " ".join(s for _, s in facts if not s.rstrip().endswith("?"))
    if re.search(r"(?i)\b(?:outages|disruptions|twice|two|three|several|another|second)\b", F): return None
    got = {float(m.group(1)) * {"hour": 1, "day": 24, "week": 168}[m.group(2).lower()] for m in re.finditer(rf"(?i)\b(?:lasted|(?:ran|continued|went on|down|offline|unavailable|out|disrupted|stopped|closed|interrupted) for|{STOP} (?:of|was))\s+(?:about |a total of |a )?{LEN}", F)}
    if len(got) == 1 and not re.search(r"(?i)\d ?(?:hours?|days?|weeks?),? (?:and )?\d+ ?(?:hours?|min)", F): return got.pop()
    up = [c for c in S.check("The SLA is 99.9% uptime. " + F)["checks"] if c["metric"] == "uptime" and c.get("downtime_minutes") is not None]
    return up[0]["downtime_minutes"] / 60 if len(up) == 1 else None

def flat_credit(t, terms, facts):
    """'An outage over 48 hours triggers a 10% credit': one credit set by the length of the outage, with no uptime figure."""
    rules, clause = [], []
    for _, s in terms:
        if not re.search(r"(?i)\b(?:credits?|refunds?|rebates?)\b", s) or not re.search(OVER, s) or not re.search(rf"(?i)\b{STOP}\b|\b(?:down|offline|unavailable)\b|\blasts?\b", s): continue
        if re.search(rf"(?i)\b(?:per|each|every|claim\w*|request\w*|first)\b|\bless than\b|{N}\s?% (?:uptime|availab)", s): return None
        toks = [(m.start(), "D", limit(m)) for m in re.finditer(OVER, s)]
        for m in re.finditer(rf"(?i){N}\s?%|((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?)", s):
            if not re.search(r"(?i)(?:cap\w*(?: at)?|max\w*(?: of)?|exceed|up to|limit\w* to)\s*(?:a total of )?$", s[:m.start()]): toks.append((m.start(), "C", (float(m.group(1)), None) if m.group(1) else (None, E.money(m.group(2))[0])))
        toks.sort(key=lambda x: x[0])
        if len(toks) % 2 or any(a[1] == b[1] for a, b in zip(toks[::2], toks[1::2])) or len({(a[1], b[1]) for a, b in zip(toks[::2], toks[1::2])}) != 1: return None
        rules += [(a[2], b[2]) if a[1] == "D" else (b[2], a[2]) for a, b in zip(toks[::2], toks[1::2])]; clause.append(s.strip())
    if not rules or len({bool(c[1]) for _, c in rules}) != 1: return None
    fee, pct = fee_of(t), rules[0][1][1] is None; h = lasted(facts)
    if h is None:
        miss = ["how long the outage lasted"] + (["the monthly fee"] if pct and not fee else [])
        each = "; ".join(f"{'at least' if inc else 'over'} {span(l)}: {f'{p:g}% credit' if p is not None else E.fmt_money(*a) + ' credit'}" for (l, inc), (p, a) in sorted(rules, key=lambda r: r[0][0]))
        return result("Unclear", clause, f"The contract sets a service credit by the length of the outage ({each}), but the text does not say an outage happened. Still needed: {' and '.join(miss)}.", 0.8, miss)
    hit = [r for r in rules if h > r[0][0] or r[0][1] and h == r[0][0]]; low = min(r[0][0] for r in rules)
    if not hit: return result("Compliant", clause, f"No service credit is due, because the outage lasted {span(h)} and the credit needs {'at least' if rules[0][0][1] else 'more than'} {span(low)}.")
    (lim, inc), (pc, amt) = max(hit, key=lambda r: r[0][0]); why = f"the outage lasted {span(h)}, which {'reaches' if h == lim else 'is over'} the limit of {span(lim)}"
    A = " ".join(clause)
    if amt: return result("Non-compliant", clause, f"The provider owes a service credit of {E.fmt_money(*amt)}, because {why}.")
    cap = re.search(rf"(?i)(?:cap\w*(?: at)?|max\w*(?: of)?|(?:not|never) exceed|up to|limit\w* to)\s*(?:a total of )?{N}\s?%", A)
    if cap: pc = min(pc, float(cap.group(1)))
    money = f", which is {E.fmt_money(fee[0], round(fee[1] * pc / 100, 2))} on a monthly fee of {E.fmt_money(fee[0], round(fee[1], 2))}" if fee else ""
    return result("Non-compliant", clause + [f"Service credit: {pc:g}%{money}."], f"The provider owes {'an' if f'{pc:g}'.startswith(('8', '11', '18')) else 'a'} {pc:g}% service credit{money}, because {why}." + ("" if fee else " The fee is not stated, so the amount cannot be given."), 0.9, [] if fee else ["the monthly fee, to turn the percentage into an amount"])

def exit_by_length(terms, facts):
    """'Disruption over 7 days allows termination', when the facts give the length of the outage or say nothing about one."""
    hit = [s for _, s in terms if re.search(r"(?i)terminat\w*|(?:exit|end|leave|cancel) (?:the |this |our )?(?:contract|agreement)|walk away", s) and re.search(OVER, s) and re.search(rf"(?i)\b{STOP}\b", s)]
    if len(hit) != 1 or re.search(r"(?i)\b(?:business|working|cumulative|aggregate|total|notice|cure\w*|remed\w+|months?|quarter|year|restor\w+|fixed)\b|%", hit[0]) or len(re.findall(rf"(?i){LEN}", hit[0])) != 1: return None
    s = hit[0].strip(); lim, inc = limit(re.search(OVER, s)); h = lasted(facts); F = " ".join(x for _, x in facts)
    but = re.search(r"(?i)\b(?:unless|except)\b\s*([^.;]+)", s); known = [(n, f) for n, c, f in CAUSES if but and re.search(rf"(?i)\b(?:{c})", but.group(1))]
    if h is None:
        if moments(F) or re.search(r"(?i)\boutage|disrupt|down\b|closed|offline", F): return None
        return result("Unclear", [s], f"The customer may terminate if a disruption lasts {'at least' if inc else 'more than'} {span(lim)}" + (f", {but.group(0).strip()}" if but else "") + ". Still needed: how long the disruption lasted" + (" and what caused it" if but else "") + ".", 0.8, ["how long the disruption lasted"] + (["what caused the disruption"] if but else []))
    ok = h > lim or inc and h == lim; why = f"the disruption lasted {span(h)} and the limit is {span(lim)}"
    if ok and but and any(re.search(rf"(?i)\b(?:{f})", F) for _, f in known): return result("Unclear", [s], f"The time limit for termination has passed, because {why}. Still needed: whether this event falls under the exception ({but.group(0).strip()}).", 0.8, ["whether the exception applies"])
    return result("Non-compliant" if ok else "Compliant", [s, f"The disruption lasted {span(h)} against a limit of {span(lim)}."], f"The right to terminate has {'' if ok else 'not '}arisen, because {why}." + (f" This assumes the exception ({but.group(0).strip()}) does not apply." if ok and but else ""))

def credits(t, terms, facts):
    """The credit, after any exclusion in the contract."""
    x = exclusion([s for _, s in terms + facts], [s for _, s in facts]); drop = [] if not x else [p for p in terms + facts if p[1] == x[2]]
    late = [p for p in facts if re.search(r"(?i)\b(?:claim|request)\w*\b", p[1]) and not re.search(r"(?i)\bdown\b|outage|uptime|\?", p[1])]  # a claim date is not the outage period
    pos, at = {}, 0
    for q in S.sentences(t):  # sentence positions once the dropped ones are gone
        if q not in drop + late: pos[q] = (at, q[1]); at += len(q[1])
    r = _credits("".join(v for _, v in pos.values()), [pos[q] for q in terms if q in pos], [pos[q] for q in facts if q in pos])
    if not x or not r or r["verdict"] == "Compliant" or r["missing"] and r["verdict"] == "Unclear": return r
    if x[0] == "applies" and x[1] != "force majeure": return result("Compliant", [x[2].strip()] + r["obligations"], f"No service credit is due, because the contract rules it out for {x[1]}, and the text gives that as a fact.", 0.85)
    if x[0] == "possible": return dict(r, summary=r["summary"] + f" This assumes the exclusion for {x[1]} does not apply.")
    need = "whether this event counts as force majeure under the contract" if x[0] == "applies" else f"how this exclusion applies: {x[2].strip().rstrip('.')}"
    return result("Unclear", r["obligations"] + [x[2].strip()], f"Before any exclusion: {r['summary']} Still needed: {need}.", 0.8, [need])

def _credits(t, terms, facts):
    tg = {float(m.group(1)) for _, s in terms for m in S.PCT_RE.finditer(s) if float(m.group(1)) >= 80 and not re.search(r"(?i)(?:below|under|less than)\s*$", s[:m.start()])}
    if len(tg) == 1:  # "if it falls short" means below the only target given
        terms = [(p, re.sub(r"(?i)\b(?:falls? short|(?:is|it is) (?:missed|not met)|misses (?:it|this|the target))\b", f"is below {tg.copy().pop():g}%", s)) for p, s in terms]
    A = " ".join(s for _, s in terms + facts); pre = re.search(rf"(?i)credits? (?:of|worth|totalling|came to|come to|total(?:led)?|were|was|add up to|reached) {N}\s?%(?: of [\w ]+?)?,? (?:before|ignoring|without) (?:the |any )?cap", A); top = re.search(rf"(?i)cap\w*(?: at)?\s*{N}\s?%", A)
    if pre and top:
        raw, lim, fee = float(pre.group(1)), float(top.group(1)), fee_of(t); pc = min(raw, lim)
        return result("Non-compliant" if pc else "Compliant", [f"Credits of {raw:g}% against a cap of {lim:g}% -> {pc:g}%."], f"The credit payable is {pc:g}% of the monthly fee" + (f", which is {E.fmt_money(fee[0], round(fee[1] * pc / 100, 2))} on {E.fmt_money(fee[0], round(fee[1], 2))}" if fee else "") + f", because the {raw:g}% earned is {'over' if raw > lim else 'inside'} the {lim:g}% cap.", 0.9, [] if fee else ["the monthly fee"])
    step = steps(t, terms, facts)
    if step: return step
    line, tiers = tiers_of(terms); per = None
    if len(tiers) == 1 and re.search(rf"(?i){N}\s?%[^.;%]{{0,60}}?\b(?:for|per)\s+(?:each |every )?(?:full |whole |completed? |started )?(?:\d+[ -])?(?:minute|hour)s?\b", line): tiers = []  # a rate per hour, not a flat tier
    if not tiers:
        for _, s in terms:
            m = re.search(rf"(?i)(?:{N}\s?%|((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?))([^.;]{{0,60}}?)\b(?:for|per)\s+(?:each |every )?(full |whole |complete(?:d)? |started )?(?:(\d+)[ -])?(minute|hour)s?\b([^.;]*)", s)
            if m and m.group(1) and m.group(3).strip() and not re.match(r"(?i)\s*(?:service )?(?:credit|refund|rebate|of (?:the |its |that )?(?:\w+ )?(?:fee|charge)|applies|accrues|(?:is|are) (?:due|payable|owed|given|earned|paid))", m.group(3)): continue
            if m and (re.search(r"(?i)credit|refund|rebate|fee", s) or m.group(2) and re.search(r"(?i)\bdown\w*|outage|offline|unavailable|\boff\b|without", s)): line, per = s, m; break
    if not tiers and not per:  # '99.9% uptime; 10% credit if missed'
        T = " ".join(s for _, s in terms); one = re.search(rf"(?i){N}\s?% (?:service )?(?:credit|refund|rebate)[^.;]{{0,30}}(?:if|when(?:ever)?) (?:it is |this is |the (?:target|sla|level) is )?(?:missed|not met|breached)", T)
        tg = [float(m.group(1)) for m in S.PCT_RE.finditer(T) if float(m.group(1)) >= 80]
        if not one or len(set(tg)) != 1:
            flat = flat_credit(t, terms, facts)
            if flat: return flat
            if re.search(r"(?i)\bcredits?\b", T) and re.search(r"(?i)uptime|availab\w+|downtime|outage", T) and re.search(r"(?i)\bcredit", " ".join(s for _, s in facts)) and not re.search(rf"(?i){N}\s?%[^.;]{{0,40}}(?:credit|refund|fee)|credit[^.;]{{0,40}}(?:{E.CUR})\s?\d|\bclaim\w*|\brequest\w*|within \d+", T):
                miss = ["the size of the credit in the contract"] + ([] if fee_of(t) else ["the fee it is based on"])
                return result("Unclear", ["Service credit clause found, with no rate."], "The service credit cannot be worked out. Still needed: " + " and ".join(miss) + ".", 0.8, miss)
            return None
        line, tiers = "", [(tg[0], float(one.group(1)))]
    cap = re.search(rf"(?i)(?:cap\w*(?: at)?|max\w*(?: of| credit(?: is| of)?)?|(?:not|never) exceed|up to|limit\w* to)\s*(?:a total of )?{N}\s?%", " ".join(s for _, s in terms if re.search(r"(?i)credit|fee|refund", s)))
    fee = fee_of(t); flat = None  # a credit cap stated as an amount
    for _, s in terms + facts:
        m = re.search(rf"(?i)\b(?:cap(?:ped)?|max\w*|exceed|limit(?:ed)?|up to|no more than)\b[^.;%]{{0,25}}?((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?)", s) if re.search(r"(?i)credit", s) and not re.search(r"(?i)liab", s) else None
        if m: flat = E.money(m.group(1))[0]; break
    rest = " ".join(s for p, s in S.sentences(t) if s != line and (p, s) in terms + facts and not (line and len(s) < len(line) and s in line))
    if tiers and not re.search(r"(?i)(?:guarantee|commit|target|sla|promis)\w*[^.;]{0,40}\d\s?%", rest): rest = f"The SLA is {max(a for a, _ in tiers):g}% uptime. " + rest
    stated = True
    if per and not tiers and not S.PCT_RE.search(rest):
        own = [m.group(1) for m in S.PCT_RE.finditer(line) if float(m.group(1)) >= 80]; stated = bool(own)
        rest = f"The SLA is {own[0] if own else 99.9}% uptime. " + rest
    r = S.check(rest, period_hint=line); up = [c for c in r["checks"] if c["metric"] == "uptime"]
    if not up: return result("Unclear", ["Service credit clause found: " + line.strip()], "The service credit cannot be worked out. Still needed: " + "; ".join(r["missing"] or ["the measured uptime or downtime"]) + ".", 0.8, r["missing"])
    if len(up) > 1: return None
    u = up[0]["measured_pct"]; work = up[0]["working"]; money = ""
    if tiers:
        hit = [x for x in tiers if u < x[0]]
        if not hit: return result("Compliant", [work, "No credit tier applies."], f"No service credit is due. Uptime was {S.pct(u)}, which is not below {S.pct(max(a for a, _ in tiers))}.")
        thr, pc = min(hit); why = f"uptime of {S.pct(u)} is below {S.pct(thr)}"
        if len(tiers) > 1:
            lower = [a for a, _ in tiers if a < thr]; why += f" but not below {S.pct(max(lower))}" if lower else ""
    else:
        down = up[0].get("downtime_minutes")
        if down is None: return result("Unclear", [work], "The service credit cannot be worked out. Still needed: the minutes of downtime.", 0.8, ["the minutes of downtime"])
        unit = float(per.group(5) or 1) * (60 if per.group(6).lower() == "hour" else 1); tail = line[per.start(7):]
        x = re.search(rf"(?i)(?:beyond|over|above|after|in excess of|exceeding|past)\s+(?:the first |the |an? )?(?:{N}[ -](minute|hour)s?|(?P<one>hour|minute)\b|(?:monthly |sla )?(?:allowance|limit|sla|target|threshold|permitted)|(?:what )?(?:the |a |an )?\d{{2}}(?:\.\d+)?\s*%\s*(?:monthly |target )?(?:uptime|availability|sla|target|allowance|allows))", tail)
        base = 0.0
        if x:
            base = float(x.group(1)) * (60 if x.group(2).lower() == "hour" else 1) if x.group(1) else {"hour": 60.0, "minute": 1.0}[x.group("one").lower()] if x.group("one") else up[0]["allowed_minutes"]
            if not stated and not x.group(1) and not x.group("one"): return result("Unclear", ["Credits run on downtime beyond the allowance, and no uptime target is stated."], "The service credit cannot be worked out. Still needed: the uptime target, which sets the downtime allowance.", 0.8, ["the uptime target"])
        q = max(0.0, down - base) / unit; how = (per.group(4) or "").strip().lower()
        if how in ("full", "whole", "complete", "completed"): k = math.floor(q + 1e-9)
        elif how == "started" or re.search(r"(?i)part (?:of|thereof)|or part|rounded up", tail): k = math.ceil(q - 1e-9)
        elif abs(q - round(q)) < 1e-9: k = round(q)
        else: return result("Unclear", [work], f"The service credit cannot be worked out. Still needed: whether a part {per.group(6).lower()} counts, because the chargeable time is {q:.2f} units.", 0.8, ["how a part unit is counted"])
        why = f"{S.fmt(down)} of downtime" + (f" less {S.fmt(base)}" if base else "") + f" gives {k} chargeable {'unit' if k == 1 else 'units'} of {S.fmt(unit)}"
        if per.group(2):
            c, each = E.money(per.group(2))[0]; amt = k * each
            if cap and fee: amt = min(amt, fee[1] * float(cap.group(1)) / 100)
            if flat and flat[0] == c and amt > flat[1]: why += f", which is {E.fmt_money(c, amt)} before the {E.fmt_money(*flat)} cap"; amt = flat[1]
            v = "Non-compliant" if k else "Compliant"
            return result(v, [work, f"Service credit: {why}, {k} x {E.fmt_money(c, each)} = {E.fmt_money(c, amt)}."], f"The service credit is {E.fmt_money(c, amt)}: {why}.")
        pc = k * float(per.group(1)); why += f" at {float(per.group(1)):g}% each"
        if not k: return result("Compliant", [work, why], f"No service credit is due: {why}.")
    raw = pc
    if cap and pc > float(cap.group(1)): pc = float(cap.group(1)); why += f", which is {raw:g}% before the {pc:g}% cap"
    if fee:
        yearly = re.search(r"(?i)% of (?:the |that |its )?(?:annual|yearly)", line or ""); c = fee[0]; baseamt = fee[2] if yearly else fee[1]
        full = round(baseamt * pc / 100, 2); over = flat and flat[0] == c and full > flat[1]
        money = f", which is {E.fmt_money(c, flat[1] if over else full)}{f' after the cap ({E.fmt_money(c, full)} before it)' if over else ''} on a {'yearly' if yearly else 'monthly'} fee of {E.fmt_money(c, round(baseamt, 2))}"
    miss = [] if fee else ["the fee, to turn the percentage into an amount"]
    return result("Non-compliant", [work, f"Service credit: {why} -> {pc:g}%{money}."], f"The provider missed the uptime level and owes {'an' if f'{pc:g}'.startswith(('8', '11', '18')) and not f'{pc:g}'.startswith('110') else 'a'} {pc:g}% service credit{money}, because {why}." + ("" if fee else " The fee is not stated, so the amount cannot be given."), 0.92, miss)

# ------------------------------------------------------------------ notices and claims
def notices(t, terms, facts):
    rules = []
    for _, s in terms:
        for m in WITHIN.finditer(s):
            if re.search(r"(?i)\b(?:cur(?:e|ed)|remed\w+|respond|resolv\w+|restor\w+|pay|paid|deliver\w*)\b[^,;]{0,40}$", s[:m.start()]): continue
            if not re.search(rf"(?i)\b(?:{NOTICE})\b", s): continue
            rules.append((s, m))
    if not rules: return None
    r = roles(t, facts); F = " ".join(s for _, s in facts); lines, bad, miss, good, summ = [], False, [], False, []
    for s, m in rules:
        n, qual, unit, trig = float(m.group(1)), (m.group(2) or "").strip().lower(), m.group(3).lower(), m.group(4)
        limit0 = f"{n:g} {unit}{'' if n == 1 else 's'}"
        if unit == "minute": n, unit = n / 60, "hour"
        biz = qual in ("business", "working")
        name = "credit claim" if re.search(r"(?i)\bcredit", s if len(terms) > 1 and "credit" in s.lower() else " ".join(x for _, x in terms)) and re.search(r"(?i)\b(?:claim|credit)", s) and not re.search(r"(?i)force majeure", s) else "claim" if re.search(r"(?i)\bclaim", s) and not re.search(r"(?i)force majeure", s) else "force majeure notice" if re.search(r"(?i)force majeure", s) else "incident notice" if re.search(r"(?i)incident|breach|outage", s) else "notice"
        limit = limit0 if not biz else f"{n:g} business {unit}{'' if n == 1 else 's'}"
        aware = bool(re.search(r"(?i)aware|discover|detect|learn|knowledge|identif|confirm", trig)); eom = bool(re.search(r"(?i)end of (?:the |that |each )?(?:\w+ )?(?:month|period|quarter)|month[- ]end", trig))
        ev, nt, asof = r.get("event"), r.get("notice"), r.get("asof"); start = r.get("aware") if aware else ev or (r.get("aware") if not re.search(r"(?i)\w", trig.strip(" .?")) else None)
        certain_only = False
        if eom:
            mo = S.month_days(F); lab = None
            if ev: base = ev["day"]
            elif len(mo) >= 1: y = int(mo[0][0][-4:]); base = dt.date(y, E.MONTHS[mo[0][0].split()[0].lower()], 1)
            else: miss.append(f"the month the {name} relates to"); continue
            last = dt.date(base.year, base.month, calendar.monthrange(base.year, base.month)[1]); a = dt.datetime.combine(last, dt.time()); start = dict(lo=a, hi=a + dt.timedelta(1), day=last, timed=False, dated=True); what = f"the end of {last:%B %Y}"
        elif aware and not start and ev: start, certain_only, what = ev, True, "the event"
        else: what = {"aware": "the party became aware"}.get("aware" if aware else "", "the event")
        if not start: miss.append(f"the date {'the party became aware' if aware else 'of the event'}, which starts the {limit}"); continue
        if start["day"] == dt.date(2026, 1, 5) and not start["dated"]: start = dict(start, dated=False)
        if unit == "hour": dl_lo, dl_hi = (start["lo"] + dt.timedelta(hours=n), start["hi"] + dt.timedelta(hours=n)); dl_txt = _t(dl_lo) if start["timed"] else f"between {_t(dl_lo)} and {_t(dl_hi)}"
        else:
            dd = _add(start["day"], n, unit, biz); dl_lo = dl_hi = dt.datetime.combine(dd, dt.time()) + dt.timedelta(1); dl_txt = _d(dd)
        head = f"{name[0].upper() + name[1:]}: due within {limit} of {what} ({_t(start['lo']) if start['timed'] and unit == 'hour' else _d(start['day'])}), so by {dl_txt}."
        cons = re.search(r"(?i)(?:lose[sd]?|loss of|waive[sd]?|forfeit\w*|laps\w+|barred|not (?:be )?(?:entitled|eligible|valid|payable)|invalid|only if|void|no relief|expires?)", " ".join(x for _, x in terms))
        if nt is None:
            if re.search(MISS, F) and asof:
                late = asof["lo"] >= dl_hi
                if late: bad = True; lines.append(head + f" None had been given by {_d(asof['day'])}, so it was missed."); summ.append(f"The {name} deadline of {dl_txt} was missed.")
                else: lines.append(head + f" Still open on {_d(asof['day'])}."); miss.append(f"whether the {name} is given by {dl_txt}")
            else: lines.append(head); miss.append(f"the date the {name} was given (the deadline is {dl_txt})")
            continue
        if nt["hi"] < start["lo"]: miss.append("consistent dates (the notice is dated before the event)"); continue
        sure_ok = nt["hi"] <= dl_lo if unit == "hour" and not nt["timed"] else nt["lo"] <= dl_lo if unit == "hour" else nt["day"] <= dd
        sure_late = nt["lo"] > dl_hi if unit == "hour" else nt["day"] > dd
        gave = _t(nt["lo"]) if nt["timed"] and unit == "hour" else _d(nt["day"])
        if sure_ok:
            good = True; lines.append(head + f" Given at {gave}: in time." if nt["timed"] and unit == "hour" else head + f" Given on {gave}: in time."); summ.append(f"The {name} was in time: it was due by {dl_txt} and was given {'at' if nt['timed'] and unit == 'hour' else 'on'} {gave}.")
        elif sure_late and not certain_only:
            bad = True; gap = nt["lo"] - dl_lo
            by = f"{S.fmt(gap.total_seconds() / 60)}" if unit == "hour" and nt["timed"] and start["timed"] else f"{(nt['day'] - (dd if unit != 'hour' else dl_lo.date())).days} days".replace("1 days", "1 day") if (nt["day"] - (dd if unit != "hour" else dl_lo.date())).days in (1,) else f"{(nt['day'] - (dd if unit != 'hour' else dl_lo.date())).days} days"
            lines.append(head + f" Given {'at' if nt['timed'] and unit == 'hour' else 'on'} {gave}: late by {by}."); summ.append(f"The {name} was late by {by}: it was due by {dl_txt} and was given {'at' if nt['timed'] and unit == 'hour' else 'on'} {gave}." + (" The terms make timely notice a condition, so the right or relief that depends on it is lost." if cons else ""))
        elif certain_only: lines.append(head); miss.append(f"when the party became aware, because the {limit} runs from then")
        else: lines.append(head); miss.append(f"the exact time of the event and of the {name}, because dates alone do not settle a limit of {limit}")
        if biz: lines.append("Weekends are left out. Public holidays are not known, so check any that fall in the period.")
    if not lines and not miss: return None
    if bad: return result("Non-compliant", lines, " ".join(summ), 0.9, miss)
    if miss: return result("Unclear", lines, " ".join(summ + ["This cannot be decided yet. Still needed: " + "; ".join(dict.fromkeys(miss)) + "."]), 0.8, miss)
    return result("Compliant", lines, " ".join(summ))

# ------------------------------------------------------------------ termination
def termination(t, terms, facts):
    terms = [(p, re.sub(r"(?i)\b(?:fails? to (?:restore|resume|fix)|(?:does|do|has|have|is|are) not (?:been )?restored?)\b[^.;,]{0,40}?within (\d+) (hours?)", r"the outage lasts longer than \1 \2", s)) for p, s in terms]
    plain = exit_by_length(terms, facts)
    if plain: return plain
    END = r"(?i)terminat\w*|(?:exit|end|leave|cancel) (?:the |this |our )?(?:contract|agreement)|walk away"
    run = next((x for _, s in terms if re.search(END, s) for x in [re.search(rf"(?i)(?:lasts?|continues?|persists?|goes on|exceeds?|is down|unavailable|offline|down)\s*(?:for )?(?:more than|longer than|over|beyond)?\s*{N}\s*(?:consecutive |continuous |straight |successive )?hours?", s)] if x and not re.search(r"(?i)in (?:any|a) (?:\w+ )?(?:month|quarter|year)", s)), None)
    if run:
        F = " ".join(s for _, s in facts); lim = float(run.group(1)); ms = [m for m in moments(t) if any(p <= m["i"] < p + len(s) for p, s in facts)]
        said = re.search(rf"(?i)(?:lasted|ran for|continued for|went on for|(?:was |were )?(?:down|offline|unavailable|out) for|outage of)\s*(?:about |a total of )?{N} hours?(?:(?: and)? {N} minutes?)?", F)
        if said: d = float(said.group(1)) + float(said.group(2) or 0) / 60
        elif len(ms) == 2 and all(m["timed"] for m in ms) and ms[1]["lo"] > ms[0]["lo"]: d = (ms[1]["lo"] - ms[0]["lo"]).total_seconds() / 3600
        else: return result("Unclear", [run.string.strip()], "This cannot be decided. Still needed: the start and end time of the outage, or how long it lasted.", 0.8, ["how long the outage lasted"])
        ok = d > lim or d == lim and bool(re.search(r"(?i)\bat least\b|\bor (?:more|longer)\b", run.string))
        return result("Non-compliant" if ok else "Compliant", [f"The outage lasted {S.fmt(d * 60)} against a limit of {lim:g} hours."], f"The right to terminate has {'' if ok else 'not '}arisen, because the outage lasted {S.fmt(d * 60)} and the limit is {lim:g} hours.")
    lasts = next((x for _, s in terms if re.search(END, s) for x in [re.search(r"(?i)(?:lasts?|continues?|persists?|goes on|(?:is|are|be|remains?|been) (?:\w+ )?(?:unusable|unavailable|inaccessible|closed|suspended|down|offline|interrupted|unfit(?: for use)?))\s*(?:for )?(?:more than|longer than|over|beyond|at least)?\s*(\d+) (day|week|month)s?", s)] if x), None)
    if lasts:
        r = roles(t, facts); a, b = r.get("event"), r.get("asof") or r.get("cure") or next((m for m in reversed(moments(t)) if r.get("event") and m["i"] > r["event"]["i"] and re.search(r"(?i)\b(?:ended|end|finished|stopped|reopened|over|lifted|until|to)\b[\w ]*$", t[r["event"]["j"]:m["i"]])), None); n, unit = int(lasts.group(1)), lasts.group(2).lower()
        if not a: return result("Unclear", [lasts.string.strip()], "This cannot be decided. Still needed: the date the event began.", 0.8, ["the date the event began"])
        end = _add(a["day"], n, unit, False); head = f"The event began on {_d(a['day'])}, so {n} {unit}s ran to {_d(end)}."
        if not b: return result("Unclear", [head], f"The right to terminate arises if the event is still going after {_d(end)}. Still needed: whether it was.", 0.8, ["whether the event was still going"])
        ok = b["day"] > end
        return result("Compliant" if not ok else "Non-compliant", [head], f"The right to terminate has {'' if ok else 'not '}arisen, because the event {'was still going' if r.get('asof') else 'ended'} on {_d(b['day'])} and the {n} {unit}s ran to {_d(end)}.")
    over = next((x for _, s in terms if re.search(END, s) for x in [re.search(r"(?i)downtime\b[^.;]{0,40}?(?:over|more than|above|exceeds?|longer than)\s*(\d+(?:\.\d+)?) (hour|minute)s?", s)] if x), None)
    if over:
        u = [c for c in S.check("The SLA is 99.9% uptime. " + " ".join(s for _, s in facts))["checks"] if c["metric"] == "uptime" and c.get("downtime_minutes") is not None]
        lim = float(over.group(1)) * (60 if over.group(2).lower() == "hour" else 1)
        if not u: return result("Unclear", [over.string.strip()], "This cannot be decided. Still needed: the downtime in the month.", 0.8, ["the downtime in the month"])
        worst = max(u, key=lambda c: c["downtime_minutes"]); d = worst["downtime_minutes"]; ok = d > lim
        return result("Non-compliant" if ok else "Compliant", [f"Downtime for {worst['period']}: {S.fmt(d)} against a limit of {S.fmt(lim)}."], f"The right to terminate has {'' if ok else 'not '}arisen, because downtime for {worst['period']} was {S.fmt(d)} and the limit is {S.fmt(lim)}.")
    TT = " ".join(s for _, s in terms)
    rule = next((s for _, s in terms if (re.search(END, s) or re.search(END, TT) and re.search(r"(?i)\d+ (?:\w+ )?days", s)) and (re.search(r"(?i)consecutive|successive|straight|months? (?:in|of|out of|within|during) (?:any|a)|(?:breaches|failures|misses) (?:\w+ ){0,3}(?:in|within|during) (?:any|a)|in any (?:\w+ )?(?:month|quarter)|cure|remed|not fixed|rectif", s))), None)
    if not rule: return convenience(t, terms, facts)
    F = " ".join(s for _, s in facts)
    c = re.search(r"(?i)(?:cur\w+|remed\w+|fixed|rectif\w+)[^.;]{0,40}?within\s+(\d+)\s*(business |working |calendar )?days?|(\d+)[ -](business |working |calendar )?days? (?:to (?:cure|remedy|fix|rectify)|cure period)", rule)
    if c:
        n = int(c.group(1) or c.group(3)); biz = (c.group(2) or c.group(4) or "").strip().lower() in ("business", "working"); r = roles(t, facts)
        start, cure, term, asof = r.get("notice"), r.get("cure"), r.get("terminate"), r.get("asof")
        not_cured = re.search(r"(?i)(?:not|never) (?:yet |been )*(?:cured|remedied|fixed|corrected|rectified)|still (?:not|un)|remains? (?:un\w+|broken)", F)
        if not start: return result("Unclear", [rule.strip()], "This cannot be decided. Still needed: the date the breach notice was given, which starts the cure period.", 0.8, ["the date of the breach notice"])
        end = _add(start["day"], n, "day", biz); head = f"Cure period: {n} {'business ' if biz else ''}days from {_d(start['day'])}, so it ended on {_d(end)}."
        if cure and not not_cured:
            ok = cure["day"] <= end
            return result("Compliant" if ok else "Non-compliant", [head, f"Cured on {_d(cure['day'])}: {'in time' if ok else 'late by ' + str((cure['day'] - end).days) + ' day(s)'}."],
                          f"There is no right to terminate on this ground, because the breach was cured on {_d(cure['day'])}, inside the cure period that ran to {_d(end)}." if ok else f"The right to terminate arose, because the breach was cured on {_d(cure['day'])}, after the cure period ended on {_d(end)}.")
        ref = term or asof
        if ref: 
            ok = ref["day"] > end
            if ok and not (not_cured or term): return result("Unclear", [head], "This cannot be decided. Still needed: whether the breach was cured.", 0.8, ["whether the breach was cured"])
            return result("Non-compliant", [head, f"{'Terminated' if term else 'Position'} on {_d(ref['day'])}: {'after' if ok else 'before'} the cure period ended."],
                          f"The right to terminate had arisen by {_d(ref['day'])}, because the cure period ended on {_d(end)} without a cure." if ok else f"It is too early to terminate on {_d(ref['day'])}, because the cure period runs to {_d(end)}.")
        return result("Unclear", [head], f"The cure period ended on {_d(end)}. Still needed: whether and when the breach was cured.", 0.8, ["whether and when the breach was cured"])
    thr = S.PCT_RE.search(rule); thr = float(thr.group(1)) if thr else None; cons = re.search(r"(?i)(\d+)\s*(?:or more )?(?:consecutive|successive|straight)\s*(?:calendar )?months?|(\d+)\s*(?:calendar )?months? (?:in a row|running)", rule)
    win = re.search(r"(?i)(\d+)\s*(?:or more )?(?:\w+ )?(?:breaches|failures|misses|missed months)\b[^.;]{0,25}? (?:in|within|during) (?:any|a)\s*(?:rolling |period of )*(\d+)", rule) or re.search(r"(?i)(\d+)\s*(?:or more )?(?:separate |calendar )*months? (?:in|of|out of|within|during) (?:any|a)\s*(?:rolling |consecutive |period of )*(\d+)", rule); anyone = re.search(r"(?i)in any (?:one |single |calendar )*month", rule)
    if not (cons or win or anyone): return None
    seen = []; under = f"below {S.pct(thr)}" if thr else "in breach"
    year = re.search(r"\b(20\d\d)\b", F); y = int(year.group(1)) if year else 2026; prev = None
    for m in re.finditer(rf"(?i)\b({E.MON})\b\.?(?:\s+(20\d\d))?\s*(?:was|at|:|=|\(|came in at|had|hit|-|uptime|of|,)*\s*{N}\s?%|{N}\s?%\s*(?:uptime |availability )?(?:in|for|during)\s+({E.MON})\b(?:\s+(20\d\d))?", F):
        mo = E.MONTHS[(m.group(1) or m.group(5)).lower()[:3]]; yy = m.group(2) or m.group(6); v = float(m.group(3) or m.group(4))
        if yy: y = int(yy)
        elif prev and mo < prev[1] and not year: y += 1
        seen.append((y * 12 + mo - 1, v)); prev = (y, mo)
    if thr is None:  # the clause counts breaches, and the facts name the months they fell in
        seen = []; mm = re.search(rf"(?i)\b(?:breach\w*|miss\w*|fail\w*)\b[^.;]*?((?:{E.MON})\b[^.;]*)", F)
        for m in re.finditer(rf"(?i)\b({E.MON})\b", mm.group(1) if mm else ""):
            mo = E.MONTHS[m.group(1).lower()[:3]]
            if seen and y * 12 + mo - 1 < seen[-1][0]: y += 1
            seen.append((y * 12 + mo - 1, None))
    if not seen: return result("Unclear", [rule.strip()], f"This cannot be decided. Still needed: {'the uptime for each month' if thr else 'the months the breaches fell in'}.", 0.8, ["the result for each month"])
    lab = lambda k: f"{calendar.month_name[k % 12 + 1]}"
    low = sorted(k for k, v in seen if v is None or v < thr); lines = [f"{lab(k)}: breach." if v is None else f"{lab(k)}: {S.pct(v)}, {'below' if v < thr else 'not below'} {S.pct(thr)}." for k, v in seen]
    if cons:
        need = int(cons.group(1) or cons.group(2)); best = run = 0; prior = None
        for k in low: run = run + 1 if prior == k - 1 else 1; best = max(best, run); prior = k
        ok, desc = best >= need, f"the longest run {under} is {best} month{'' if best == 1 else 's'} and the clause needs {need} in a row"
    elif win:
        need, span = int(win.group(1)), int(win.group(2)); best = max([sum(1 for x in low if k <= x < k + span) for k in low] or [0])
        ok, desc = best >= need, f"{best} month{'' if best == 1 else 's'} {'was' if best == 1 else 'were'} {under} within {span} months and the clause needs {need}"
    else: ok, desc = bool(low), f"{len(low)} month{'' if len(low) == 1 else 's'} {'was' if len(low) == 1 else 'were'} {under} and the clause needs one"
    return result("Non-compliant" if low else "Compliant", lines + [f"Termination test: {desc}."], f"The right to terminate has {'' if ok else 'not '}arisen, because {desc}.")

def convenience(t, terms, facts):
    """'May terminate on 60 days' notice': the day the contract ends."""
    m = next((x for _, s in terms if re.search(r"(?i)terminat\w*|\b(?:exit|end|leave|cancel)\b", s) and not re.search(r"(?i)renew|breach|cure|remed", s) for x in [re.search(r"(?i)(?:on|with|by giving|giving|gives?|upon|after|requires?|needs?|subject to)\s+(?:at least |not less than |no less than |a minimum of )?(\d+)\s*(business |working |calendar )?(day|week|month)s?'?\s*(?:prior |advance |written |of )*notice", s)] if x), None)
    if not m: return None
    r = roles(t, facts); a = r.get("notice") or r.get("terminate")
    if not a: return result("Unclear", [m.string.strip()], "The end date cannot be worked out. Still needed: the date the notice was given.", 0.8, ["the date the notice was given"])
    n, unit, biz = int(m.group(1)), m.group(3).lower(), (m.group(2) or "").strip().lower() in ("business", "working"); end = _add(a["day"], n, unit, biz)
    span = f"{n} {'business ' if biz else ''}{unit}{'' if n == 1 else 's'}"; others = [x for x in moments(t) if x["i"] != a["i"] and any(p <= x["i"] < p + len(s) for p, s in facts)]
    if others and re.search(r"(?i)\b(?:left|leave|stopped|ended|ceased|walked|end(?:ing)?|last day|effective|switched off)\b", " ".join(s for _, s in facts)):
        d = others[-1]["day"]; ok = d >= end
        return result("Compliant" if ok else "Non-compliant", [f"Notice given on {_d(a['day'])} plus {span} runs to {_d(end)}."], f"The notice was {'long enough' if ok else 'too short'}: {span} from {_d(a['day'])} runs to {_d(end)}, and the contract was ended on {_d(d)}.")
    return result("Compliant", [f"Notice given on {_d(a['day'])} plus {span} runs to {_d(end)}."], f"The agreement ends on {_d(end)}, which is {span} after the notice given on {_d(a['day'])}.")

# ------------------------------------------------------------------ liability cap
CARVE = r"gross negligence|wil?lful (?:misconduct|default)|fraud|confidentiality|data breach(?:es)?|personal injury|death|indemnit\w+|data protection"

DATA_LOSS = r"(?i)(?<!\bno )(?<!\bnot a )\bdata breach|(?<!\bno )(?<!\bno customer )\bdata (?:was|were|got) (?:stolen|leaked|exposed|exfiltrated|taken)|(?<!\bno )(?<!\bno customer )\b(?:records|personal (?:data|information|details)|customer data|files)\b[^.;]{0,30}\b(?:stolen|leaked|exposed|exfiltrated|published|taken)|\b(?:stole|leaked|exposed|exfiltrated)\b[^.;]{0,40}\b(?:records|data|details|files)"

def liability(t, terms, facts):
    out = [x for x in facts if not x[1].rstrip().endswith("?") and re.search(rf"(?i)\b(?:{CARVE})\b", x[1]) and re.search(r"(?i)\b(?:cap|limit)\b[^.;]{0,20}\b(?:not|never|no) (?:cover|apply|extend|limit)|\b(?:uncapped|unlimited|outside the (?:cap|limit)|not (?:capped|limited)|exception|except)\b", x[1])]
    terms, facts = terms + out, [x for x in facts if x not in out]  # "The cap does not cover data breaches" is a term
    rules = [s for _, s in terms if re.search(r"(?i)liab\w+", s) and re.search(r"(?i)\bcap\w*|limit\w*|exceed|maximum", s)]
    rule = next((s for s in rules if E.money(s) or re.search(r"(?i)\d|\bfees?\b", s)), rules[0] if rules else None)
    if not rule: return None
    if not E.money(rule) and not re.search(r"(?i)\bfees?|charges?|price|value|\d", rule):  # "Cap: USD 1,000,000" stated on its own
        rule += " " + " ".join(s for _, s in terms + facts if re.match(r"(?i)\s*(?:the )?(?:liability )?(?:cap|limit)\b", s) and E.money(s))
    F = " ".join(s for _, s in facts); lines, opts, miss = [], [], []
    fee = fee_of(t); rule = re.sub(r"(?i)\btwice\b", "2 times", re.sub(r"(?i)\bdouble\b", "2 times", rule))
    body = rule
    for m in re.finditer(rf"(?i){N}\s?%\s*of (?:the |its |total )?(annual|yearly|monthly|fees|charges)?[^.;,]*?(?:fees|charges|months|value|price)?|(\d+)\s*(?:times|x)\s*(?:the )?(annual|yearly|monthly) (?:fees?|charges?)|(?:fees|charges|amounts?)\s*(?:actually )?(?:paid|payable|due)[^.;]{{0,40}}?(\d+)[ -]months?|(\d+) months'?(?: of)? (?:fees|charges)|(?:the )?(annual) (?:fees?|charges?)", body):
        if not fee: miss.append("the fee the cap is based on"); break
        c, mon, yr, _ = fee; g = m.groups()
        if g[0]: months = 1 if (g[1] or "").lower() == "monthly" else int(x.group(1)) if (x := re.search(r"(\d+)[ -]months?", m.group(0) + body[m.end():m.end() + 45])) else 12; v = mon * months * float(g[0]) / 100; how = f"{float(g[0]):g}% of {months} month{'' if months == 1 else 's'} of fees"
        elif g[2]: v = (mon if g[3].lower() == "monthly" else yr) * int(g[2]); how = f"{g[2]} times the {g[3].lower()} fee"
        elif g[4] or g[5]: k = int(g[4] or g[5]); v = mon * k; how = f"{k} months of fees"
        else: v = yr; how = "the annual fee"
        opts.append((c, v, how))
    used = [m for m in E.money(rule)]
    for c, x in used: opts.append((c, x, f"the fixed amount of {E.fmt_money(c, x)}"))
    if not opts: return result("Unclear", [rule.strip()], "The liability cap cannot be worked out. Still needed: " + "; ".join(dict.fromkeys(miss or ["the fee or amount the cap is based on"])) + ".", 0.8, miss)
    if len(opts) > 1 or miss:
        w = re.search(r"(?i)\b(greater|higher|larger|lower|lesser|smaller)\b", rule)
        if not w or miss: return result("Unclear", [rule.strip()], "The liability cap cannot be worked out. Still needed: " + ("; ".join(miss) if miss else "which of the stated amounts applies") + ".", 0.8, miss or ["which cap applies"])
        cap = (max if w.group(1).lower() in ("greater", "higher", "larger") else min)(opts, key=lambda o: o[1]); pick = f", the {w.group(1).lower()} of " + " and ".join(E.fmt_money(o[0], o[1]) for o in opts)
    else: cap, pick = opts[0], ""
    c, v, how = cap; lines.append(f"Cap: {how} = {E.fmt_money(c, round(v, 2))}{pick}.")
    T = " ".join(s for _, s in terms)
    carve = [m.group(0).lower() for m in re.finditer(rf"(?i)\b(?:{CARVE})\b", T)]
    hit = [x for x in (re.sub(r"(?<=breach)es$|(?<=ty)s$", "", c0) for c0 in carve) if re.search(rf"(?i)\b{re.escape(x[:12])}", F)]
    if not hit and re.search(DATA_LOSS, F):  # a stolen-records incident, described without the clause's own words
        if any(x.startswith("data") for x in carve): hit = ["a data breach"]
        elif "confidentiality" in carve: return result("Unclear", lines, f"The cap is {E.fmt_money(c, round(v, 2))}, but it does not cover breaches of confidentiality. Still needed: whether this data breach counts as one under the contract.", 0.8, ["whether the data breach is a breach of confidentiality"])
    loss = [(m.group(1), m.start()) for m in re.finditer(rf"(?i)((?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:million|m|k)\b)?)", F) if re.search(r"(?i)loss\w*|\blost\b|damages?|claim\w*|cost\w*|suffer\w*|seek\w*|sue\w*", F[max(0, m.start() - 60):m.end() + 30]) and not re.search(r"(?i)(?:fees?|charges?|pays?|paid)\s*(?:is|are|was|were|of|:|=)?\s*$", F[:m.start()]) and not re.match(r"(?i)\s*(?:per|a|each|/)\s*(?:month|year)", F[m.end():]) and not re.search(r"(?i)\b(?:fees?|charges?)\b[^.;]{0,60}(?:months?|year|quarter)\s*(?:were|was|are|is|of|:|=|totall?ed|came to|amounted to)?\s*$", F[:m.start()])]
    if hit and not re.search(r"(?i)\b(?:no|not|without|nothing suggests)\b[^.;]{0,30}(?:" + re.escape(hit[0][:12]) + ")", F):
        if re.search(r"(?i)alleg\w+|claims? that|may have|disput\w+|suspect\w*", F): return result("Unclear", lines, f"The cap is {E.fmt_money(c, round(v, 2))}, but it does not apply to {hit[0]}. Still needed: whether {hit[0]} is established.", 0.8, [f"whether {hit[0]} is established"])
        return result("Non-compliant", lines + [f"Exception: the cap does not cover {hit[0]}."], f"The cap does not apply, because the loss came from {hit[0]}, which the clause leaves outside the cap." + (f" The full {E.fmt_money(*E.money(loss[0][0])[0])} can be claimed, if proved." if loss else ""), 0.88)
    if not loss: return result("Unclear", lines, f"The most that can be recovered is {E.fmt_money(c, round(v, 2))} ({how}{pick}). Still needed: the amount of the loss.", 0.8, ["the amount of the loss"])
    raw = loss[0][0]; k = 1e6 if re.search(r"(?i)\d\s?(?:million|m)\b", raw) else 1e3 if re.search(r"(?i)\dk\b", raw) else 1; L = E.money(raw)[0][1] * k
    if E.money(raw)[0][0] != c: return result("Unclear", lines, "The loss and the cap are in different currencies. Still needed: the exchange rate the contract uses.", 0.8, ["the exchange rate"])
    got = min(L, v); lines.append(f"Loss of {E.fmt_money(c, L)} against the cap: {E.fmt_money(c, round(got, 2))} recoverable.")
    return result("Non-compliant", lines, f"At most {E.fmt_money(c, round(got, 2))} can be recovered. " + (f"The cap is {how} ({E.fmt_money(c, round(v, 2))}{pick}), so {E.fmt_money(c, round(L - v, 2))} of the {E.fmt_money(c, L)} loss is not recoverable." if L > v else f"The loss is inside the cap of {E.fmt_money(c, round(v, 2))} ({how}{pick})."), 0.88)

def prior_notice(t, terms, facts):
    """'14 days' notice of planned maintenance': the notice must come at least that long before the event."""
    m = next((x for _, s in terms for x in [re.search(rf"(?i){N}\s*(business |working |calendar |clear )?(hour|day|week|month)s?'?\s*(?:prior |advance |written |of )*notice (?:of|before|for|prior to)\b", s)] if x and not re.search(r"(?i)renew", s)), None)
    if not m: return None
    n, unit, biz = float(m.group(1)), m.group(3).lower(), (m.group(2) or "").strip().lower() in ("business", "working"); r = roles(t, facts); nt = r.get("notice")
    ev = next((x for x in moments(t) if nt and x["i"] != nt["i"] and any(p <= x["i"] < p + len(s) for p, s in facts)), None)
    if not nt or not ev: return result("Unclear", [m.string.strip()], "This cannot be decided. Still needed: the date the notice was given and the date of the event.", 0.8, ["the notice date and the event date"])
    if unit == "hour":
        if not (nt["timed"] and ev["timed"]): return result("Unclear", [m.string.strip()], "This cannot be decided. Still needed: the exact times of the notice and the event.", 0.8, ["the exact times"])
        due = ev["lo"] - dt.timedelta(hours=n); ok, dl, gave = nt["lo"] <= due, _t(due), _t(nt["lo"])
    else:
        d = ev["day"]
        if biz:
            k = int(n)
            while k: d -= dt.timedelta(1); k -= d.weekday() < 5
        elif unit == "month": d = _add(d, -n, "month", False)
        else: d -= dt.timedelta(days=n * (7 if unit == "week" else 1))
        ok, dl, gave = nt["day"] <= d, _d(d), _d(nt["day"])
    line = f"Notice was due by {dl}, {n:g} {'business ' if biz else ''}{unit}{'' if n == 1 else 's'} before the event on {_d(ev['day'])}. It was given {'at' if unit == 'hour' else 'on'} {gave}."
    return result("Compliant" if ok else "Non-compliant", [line], f"The notice was {'in time' if ok else 'too short'}. {line}")

def triggers(text):
    """Combined result of every module whose clause is in the text, or None."""
    t = S.normalise(text)
    t = re.sub(r"(?i)\b(" + "|".join(sorted(S.WORDS, key=len, reverse=True)) + r")\b(?=\s+(?:or more )?(?:consecutive|successive|straight|separate|calendar|(?:sla |service |service level )?(?:breaches|failures|misses)|full|whole|months? out of)\b)", lambda m: str(S.WORDS[m.group(1).lower()]), t)
    t = tier_words(t)
    t = re.sub(r"(?i);\s*(?:and\s+|or\s+)?(?=(?:if )?(?:it is |uptime is )?(?:below|under|less than) \d{2}(?:\.\d+)?\s?%[,:]?\s*(?:a |the credit is |it is )?\d+(?:\.\d+)?\s?%)", ", and ", t)  # tiers listed with semicolons
    t = re.sub(r"(?i)\b(?:fix|put right|correct)(?= (?:a|any|the|such|its) (?:material |serious )?(?:breach|default)\b)", "cure", t)
    t = re.sub(rf"(?i)\b(?:maximum|max\.?|limit of|cap on)\s+(?:aggregate |total |overall )*liability\s*(?::|=|is|of)\s*(?=(?:{E.CUR})\s?\d)", "Liability is capped at ", t)
    t = re.sub(r"(?i)\b(out of|in|within) any (" + "|".join(sorted(S.WORDS, key=len, reverse=True)) + r")\b", lambda m: f"{m.group(1)} any {S.WORDS[m.group(2).lower()]}", t)
    t = re.sub(r"(?i)\b(?:the )?(?:\w+ )?(?:fee|charge|price|bill)s? (?:is|are|will be|shall be|must be) (?:reduced|cut|discounted|lowered) by (\d+(?:\.\d+)?)\s?%", r"the customer gets a \1% credit", t)
    t = re.sub(r"(?i)\bfor (each|every|per) ((?:full |whole |complete |started )?(?:\d+ )?(?:minute|hour)s?\b[^.;,]*?),? (?:the |a |our )?(?:customer|client|user|buyer|we|tenant|provider|vendor|supplier|you)?\s*(?:gets?|receives?|earns?|is (?:given|owed|due|entitled to)|are (?:given|owed|due|entitled to)|gives?|pays?|owes?|credits?)\s+(?:us |the customer )?(?:a |an )?(\d+(?:\.\d+)?\s?%(?: (?:service )?credit)?)", r"\3 credit for \1 \2", t).replace("credit credit", "credit")
    t = re.sub(r"(?i)\bin any (\w+) months (?:of|in) (?:a|any|the same|one) (?:calendar )?(quarter|year)\b", lambda m: f"in {S.WORDS.get(m.group(1).lower(), m.group(1))} months in any {3 if m.group(2).lower() == 'quarter' else 12} months", t)
    t = re.sub(r"(?i)\b(uptime|availability) (?:for |in |over )?(?:last|this|that|the) month (was|came|stood|fell|dropped)\b", r"\1 \2", t)
    t = re.sub(r"(?i)\b(claims?|requests?)\b([^.;]{0,40}?)\b(?:expires?|lapses?|(?:is|are) (?:barred|void|lost)|must be made)\s+(\d+ (?:business |working |calendar )?(?:days?|weeks?|months?)) (after|from)\b", r"\1\2 must be made within \3 \4", t)
    t = re.sub(r"(?i)\b(?:allows?|gives?|has|have) (?:the \w+ )?(\d+ (?:business |working )?(?:hours?|days?|weeks?)) (?:for (?:the )?notice|to (?:notify|give notice|claim))\b", r"must notify within \1 of the event", t)
    t = re.sub(r"(?i)\b(" + "|".join(sorted(S.WORDS, key=len, reverse=True)) + r")\b(?=\s+times\b)", lambda m: str(S.WORDS[m.group(1).lower()]), t)
    big = {"million": 1e6, "m": 1e6, "k": 1e3, "thousand": 1e3}
    t = re.sub(rf"(?i)((?:{E.CUR})\s?)(\d[\d,]*(?:\.\d+)?)\s?(million|thousand|m|k)\b", lambda m: f"{m.group(1)}{float(m.group(2).replace(',', '')) * big[m.group(3).lower()]:,.0f}", t)
    t = re.sub(rf"(?i)(\b\d{{2,3}}(?:\.\d+)?\s?% (?:monthly )?(?:uptime|availability)),? (?:with|and) (?:a |an )?(?=\d+(?:\.\d+)?\s?% (?:service )?(?:credit|refund|rebate)s?\b[^.;%]{{0,30}}\b(?:per|for each|for every)\b)", r"\1. A ", t)  # target and credit rate in one sentence
    t = re.sub(r"(?i)(\b\d{2,3}(?:\.\d+)?\s?% (?:monthly )?(?:uptime|availability)),? (?:with|and) (?:a |an )?(\d+(?:\.\d+)?\s?% (?:service )?(?:credit|refund|rebate))(?=\s*(?:[.,;]|$))", r"\1. A \2 if missed", t)
    t = exceptions(t); terms, facts = split(t)
    if not terms: return None
    got = [(f.__name__, r) for f in (credits, notices, prior_notice, termination, liability) for r in [f(t, terms, facts)] if r]
    if not got:  # a response or restoration target rather than a contract consequence
        r = S.check(t)
        if r["verdict"] not in ("Compliant", "Breached") or not re.search(r"(?i)\b(?:restor|respon|resol|uptime|availab|downtime)\w*", t) or re.search(r"(?i)\b(?:credit|refund|rebate|terminat|liab|cancel|walk away|penalt)\w*", t): return None
        return dict(result("Compliant" if r["verdict"] == "Compliant" else "Non-compliant", [c["working"] for c in r["checks"]], r["answer"]), engine="trigger_service_level")
    for _, r in got: r["summary"] = r["summary"].replace("due by between", "due between")
    if any(x["z"] for x in S.stamps(t)):  # times are compared, and so shown, in UTC
        for _, r in got:
            if "notice" in r["summary"] or "outage lasted" in r["summary"]: r["obligations"].append("Clock times are converted to UTC.")
            r["summary"] = re.sub(r"\b(\d\d:\d\d)(?= on \d)", r"\1 UTC", r["summary"])
    if len(got) == 1: r = got[0][1]; r["engine"] = "trigger_" + got[0][0]; return r
    order = ["Non-compliant", "Unclear", "Compliant"]; rs = [r for _, r in got]
    out = result(min((r["verdict"] for r in rs), key=order.index), [l for r in rs for l in r["obligations"]], " ".join(r["summary"] for r in rs), min(r["confidence"] for r in rs), [m for r in rs for m in r["missing"]])
    names = dict(got)
    if "credits" in names and "notices" in names and names["credits"]["verdict"] == "Non-compliant" and "credit claim was late" in names["notices"]["summary"]:
        out["summary"] += " So the credit was earned but the claim for it was out of time."
    out["engine"] = "trigger_" + "+".join(names); return out
