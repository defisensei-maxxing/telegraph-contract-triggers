"""Second readers, one per kind of question, that do not depend on the order or wording of a clause.

Each one picks out the figures in the text and gives each a part to play: a rate, a limit, a cap, a free period, a date.
It answers only when every figure has found its part, so a number it does not understand stops it. No language model.
"""
import datetime as dt, re
import engine as E, sla_engine as S
from dates import LENGTH, NUMW, add, count, found_dates, lengths, plural, say
from clause_engine import AMT, cash, dates, fmt, out

UNIT = r"(minute|hour|day|week)"
HOURS = {"minute": 1 / 60, "hour": 1, "day": 24, "week": 168, "month": 720}
NW = "|".join(sorted(NUMW, key=len, reverse=True))
N = rf"(\d+(?:\.\d+)?|{NW})"
LEN = re.compile(rf"(?i)(?<![\d.,$€£])\b(\d+(?:\.\d+)?|{NW}|an?)[ -](?:(?:full|whole|complete|consecutive|straight|calendar|solid) )?(business |working )?(minute|hour|day|week|month)s?\b(?!')")
def num(w): return float(w) if re.match(r"[\d.]", w) else count(w)
def span(h, days=False):
    if h < 1: return f"{h * 60:g} minutes"
    if h >= 48 or days and h % 24 == 0: return plural(h / 24, "day") if h % 24 == 0 or h > 240 else f"{h:g} hours"
    m = round((h - int(h)) * 60); return plural(int(h), "hour") + (f" {plural(m, 'minute')}" if m else "")
def cut(t, m): return t[:m.start()] + " # " + t[m.end():]
def left_over(t): return re.search(r"\d", re.sub(rf"(?i)\b(?:19|20)\d\d\b|\b[A-Z]+[-#]\d+\b", "", t))

EXCUSED = re.compile(r"(?i)\bforce majeure|\bexclu(?:de|si)|\bexempt|\bexcept(?: for| in)\b|\b(?:no|nor|without) (?:\w+ ){0,3}(?:credits?|penalt\w+|damages|compensation|remed\w+)\b|\bnot (?:give rise|apply|payable|count|owed)|\bdo(?:es)? not (?:give|apply|count)|\b(?:we|i) (?:lost|lose|are losing)\b|\b(?:costs?|loses?|losing) (?:us|me)\b|\bnot liable|\bwaive")
# ---- a price per unit of time, and how long it lasted
CAPS = rf"(?i)\b(?:capped at|cap(?: of| is|:)?|max(?:imum)?(?: of| is|:)?|limit(?:ed to| of| is)?|ceiling(?: of| is)?|up to|no more than|never (?:more than|over)|not (?:more than|exceeding|over)|at most|tops? out at)(?: a total of)? ?({AMT}|\d[\d,]*(?:\.\d+)?k?\b(?!\s?%| (?:minute|hour|day|week))|\d+(?:\.\d+)?\s?%(?: of (?:the |that |its )?(?:monthly )?\w+(?: \w+)?)?)"
FREE = rf"(?i)\b(?:(?:after |beyond |except |excluding |less |minus )?(?:the )?first (?:{N} )?{UNIT}s?(?: (?:is|are|being))?(?: free| excluded| excepted| not counted)?|(?:after )?(?:a |an )?{N}[- ]{UNIT}s?(?: of)? grace(?: period)?|grace (?:period )?of {N} {UNIT}s?|(?:only )?after {N} {UNIT}s?)(?: (?:late|of delay|down|offline))?"

def rate(t):
    """(currency, amount per unit, unit hours, how part units count, text without the rate, words) or None."""
    q = r"(full |complete |whole |completed |started |part |partial |commenced )?"; per = rf"(?: (?:back|off|credit|refund|penalty|charge))? ?(?:(?:for each|for every|per|a|an|each|every) |/ ?){q}(?:{N} )?{UNIT}s?\b(?: or part(?: of (?:a|it|one))?)?(?: (?:late|of delay|down|offline|of downtime|it is late|it's late|out))?"
    m = re.search(rf"(?i)({AMT}){per}", t)
    if m: c, x = cash(m.group(1)); return c, x, num(m.group(3) or "1") * HOURS[m.group(4).lower()], (m.group(2) or "").strip().lower(), cut(t, m), fmt(c, x)
    m = re.search(rf"(?i)({AMT}) (hourly|daily|weekly)\b|\b(hourly|daily|weekly) (?:rate|charge|penalty|credit|fee)s? (?:of |is )?({AMT})", t)
    if m: c, x = cash(m.group(1) or m.group(4)); return c, x, {"h": 1, "d": 24, "w": 168}[(m.group(2) or m.group(3))[0].lower()], "", cut(t, m), fmt(c, x)
    m = re.search(rf"(?i)(\d+(?:\.\d+)?)\s?%(?: (?:service )?credits?)?(?: (?:of|off|from) (?:the |a |an |its |our |that )?(?:({AMT}) )?(?:(?:total |whole )?(?:monthly |contract |order |purchase )?(?:fee|charge|bill|price|value|sum|order|contract|invoice|cost)s?(?: (?:price|value|sum))?)?(?:,? ?\(?(?:of )?({AMT})\)?)?)?{per}", t)
    if not m: return None
    rest = cut(t, m); base = m.group(2) or m.group(3)
    if not base:
        got = list(re.finditer(AMT, re.sub(CAPS, lambda k: " " * len(k.group(0)), rest), re.I))
        if len(got) != 1: return None
        base = got[0].group(0); rest = rest[:got[0].start()] + " # " + rest[got[0].end():]
    c, b = cash(base); p = float(m.group(1)); return c, b * p / 100, num(m.group(5) or "1") * HOURS[m.group(6).lower()], (m.group(4) or "").strip().lower(), rest, f"{p:g}% of {fmt(c, b)}", b

def cost(t, today):
    m = re.search(rf"(?i)\b{N} days?'?s? (?:fee|charge|bill|subscription)s?(?: back)? (?:for|if|when) (?:any|an|a|each|every|there is an?|the) (?:outage|failure|downtime|interruption|fault|disruption)s?(?: that)?(?: of| lasts?| lasting)? (over|more than|longer than|above|of at least|at least) {N} (minute|hour|day)s?", t)
    if m:  # a flat refund of so many days' fees once an outage passes a limit
        rest = cut(t, m); f = re.search(rf"(?i)({AMT}) (?:a|per|each|every) (month|year)|(monthly|yearly|annual) (?:fee|charge|bill)s? (?:of |is )?({AMT})", rest)
        if not f: return None
        rest = cut(rest, f); ls = list(LEN.finditer(rest)); c, x = cash(f.group(1) or f.group(4)); yr = (f.group(2) or f.group(3)).lower()[0] in "ya"
        if len(ls) != 1 or left_over(LEN.sub("#", rest)): return None
        n, lim, h = num(m.group(1)), num(m.group(3)) * HOURS[m.group(4).lower()], num(ls[0].group(1)) * HOURS[ls[0].group(3).lower()]; ok = h >= lim if "least" in m.group(2) else h > lim; v = x / (365 if yr else 30) * n if ok else 0
        s = f"If the disruption lasts {span(h)}: {fmt(c, v)} owed. " + (f"That is over the limit of {span(lim)}, and {plural(n, 'day')} of a {fmt(c, x)} {'yearly' if yr else 'monthly'} fee is {fmt(c, v)}, counting {'365 days a year' if yr else '30 days a month'}." if ok else f"That is not over the limit of {span(lim)}, so nothing is due.")
        return {"verdict": "Non-compliant" if ok else "Compliant", "summary": s, "obligations": [s], "totals": [{"length": span(h), "hours": h, "owed": [{"currency": c, "amount": round(v, 2)}], "can_terminate": []}], "providers": [], "suppliers": [], "missing": [], "confidence": 0.85, "clauses": [], "engine": "frame_cost"}
    if re.search(r"(?i)\bminimum\b|\bat least\b|\bnothing\b", t): return None
    if EXCUSED.search(t) or re.search(r"(?i)\bfor (?:each|every) \w+ (?:down|late)[^?]*\bafter\b", t): return None
    if re.search(r"(?i)\buptime|availab|\bnotice|\binterest|\bterminat|\bwalk|\bleave\b|\bend (?:the|our)|\bper (?:container|unit|person|user|ticket)|\bwarranty|\brent\b|\brefund within|\bunless\b", t): return None
    if len(re.findall(rf"(?i){AMT}[^.;?]{{0,14}}(?:per|a|each|every) (?:\w+ )?{UNIT}\b", t)) > 1: return None  # several suppliers or prices
    r = rate(t)
    if not r: return None
    c, x, unit, how, rest, words = r[:6]; base = r[6] if len(r) > 6 else None; cap = None; free = 0
    m = re.search(CAPS, rest)
    if m:
        k = m.group(1); rest = cut(rest, m)
        if "%" in k:
            if base is None: return None
            cap = base * float(re.match(r"[\d.]+", k).group(0)) / 100
        elif re.match(r"\d", k): cap = float(k.rstrip("k").replace(",", "")) * (1000 if k.endswith("k") else 1)
        else: cap = cash(k)[1]
    m = re.search(FREE, rest)
    if m:
        g = [y for y in m.groups()]; n, u = next(((g[i], g[i + 1]) for i in (0, 2, 4, 6) if g[i + 1]), (None, None))
        free = num(n or "1") * HOURS[u.lower()]; rest = cut(rest, m)
    m = re.search(rf"(?i)\b(?:from|starting (?:on|from)|only from)(?: the)? (?:day {N}|{N}(?:st|nd|rd|th) day)(?: onwards?)?", rest)
    if m and not free: free = (num(m.group(1) or m.group(2)) - 1) * 24; rest = cut(rest, m)
    ds = [y for y in found_dates(rest, today)]; spans = []
    if len(ds) == 2:
        a, b = ds; was = lambda y: re.split(r"[;,.]", rest[max(0, y[0] - 45):y[0]])[-1].lower(); d1 = re.search(r"due|deadline|promised|by\b|agreed|should|target|scheduled", was(a)); d2 = re.search(r"complet|deliver|arriv|finish|came|done|handed|receiv|actual", was(b))
        if not d1 or not d2 or b[2] <= a[2]: return None
        spans = [(b[2] - a[2]).days * 24]; rest = rest[:a[0]] + " # " + rest[a[1]:b[0]] + " # " + rest[b[1]:]
    elif ds: return None
    else:
        mixed = re.search(r"(?i)\b(\d+) hours?,? (?:and )?(\d+) minutes?\b", rest)
        if mixed: spans = [int(mixed.group(1)) + int(mixed.group(2)) / 60]; rest = cut(rest, mixed)
        for m in list(LEN.finditer(rest)):
            if m.group(1).lower() in ("a", "an") and not re.search(r"(?i)\b(?:for|of|after|lasts?|lasting|lasted|takes?|took|down|out|by|about|closed|shut|offline|nearly|almost|over|is|was)\s+$", rest[:m.start()]) and not re.match(r"(?i)[ -]*(?:late\b(?! fee)|delay|outage|closure|stoppage|overdue)", rest[m.end():]): continue
            if m.group(2) or re.match(r"(?i)\s*(?:ago|of the month)", rest[m.end():]): return None
            spans.append(num(m.group(1)) * HOURS[m.group(3).lower()])
        rest = LEN.sub(" # ", rest)
    rest = re.sub(r"\b(?:Two|Three|Four|\d) (?:suppliers|vendors)\b", "", rest)
    if not spans or left_over(rest): return None
    rows, amb = [], False
    for h in sorted(set(spans)):
        q = max(0, h - free) / unit; f = q
        if abs(q - round(q)) > 1e-9:
            if how in ("full", "complete", "whole", "completed"): f = int(q)
            elif how in ("started", "part", "partial", "commenced") or re.search(r"(?i)or part\b", t): f = int(q) + 1
            else: return None
        f = round(f); v = f * x; rows.append((h, f, min(v, cap) if cap is not None else v, v))
    u = {1 / 60: "minute", 1: "hour", 24: "day", 168: "week"}.get(unit, f"{span(unit)} block"); say_free = f", after the first {span(free, unit >= 24)}".replace("first 1 ", "first ") if free else ""
    lines = [f"{span(h)}: {f} x {words} = {fmt(c, v)}" + (f", held at the {fmt(c, cap)} cap" if y < v else "") for h, f, y, v in rows]
    s = "If the disruption lasts " + "; ".join(f"{span(h)}: {fmt(c, y)} owed ({f} {u}{'' if f == 1 else 's'} at {words}{say_free}{f', held at the {fmt(c, cap)} cap' if y < v else ''})" for h, f, y, v in rows) + "."
    return {"verdict": "Non-compliant" if any(y for *_, y, _ in rows) else "Compliant", "summary": s, "obligations": lines, "totals": [{"length": span(h), "hours": h, "owed": [{"currency": c, "amount": round(y, 2)}], "can_terminate": []} for h, f, y, v in rows], "providers": [], "suppliers": [], "missing": [], "confidence": 0.86, "clauses": [], "engine": "frame_cost"}

# ---- uptime levels, credits and downtime
def uptime(t, today):
    ps = [(m.start(), m.end(), float(m.group(1))) for m in re.finditer(r"(\d+(?:\.\d+)?)\s?%", t)]; lv = [p for p in ps if 90 <= p[2] < 100]; cr = [p for p in ps if p[2] < 90 or p[2] == 100]
    if EXCUSED.search(t) or not lv or len(lv) != len(cr) or len(lv) > 3 or re.search(r"(?i)\bmaintenance|\bexclud|\bcap|\bmax|\bterminat|\bquarter|\bannual|\bper year|\ba year|\bpenalt|\bper (?:hour|day)|\bincident|\bon time", t): return None
    pairs = list(zip(sorted(lv), sorted(cr))); gap = [b[0] - a[0] for a, b in pairs]
    if not (all(g > 0 for g in gap) or all(g < 0 for g in gap)): return None
    rest = re.sub(r"\d+(?:\.\d+)?\s?%", "#", t); am = list(re.finditer(AMT, rest, re.I))
    if len(am) > 1: return None
    fee = cash(am[0].group(0)) if am else None; rest = re.sub(AMT, "#", rest, flags=re.I)
    m = re.search(r"(?i)\b(January|February|March|April|May|June|July|August|September|October|November|December)\b(?: (20\d\d))?", rest); days, name = 30, "a 30-day month"
    if m: y = int(m.group(2) or today.year); mo = dt.datetime.strptime(m.group(1).title(), "%B").month; days = (dt.date(y + mo // 12, mo % 12 + 1, 1) - dt.date(y, mo, 1)).days; name = f"{m.group(1).title()} {y}"; rest = cut(rest, m)
    downs = []
    def mix(k): downs.append(int(k.group(1)) + int(k.group(2)) / 60); return "#"
    rest = re.sub(r"(?i)\b(\d+) hours?,? (?:and )?(\d+) minutes?\b", mix, rest)
    for k in LEN.finditer(rest):
        if k.group(3).lower() == "month": continue
        downs.append(num(k.group(1)) * HOURS[k.group(3).lower()])
    rest = LEN.sub("#", rest)
    rest = re.sub(rf"(?i)\b{N}(?: hour)? ones?\b", "#", rest) if downs else rest
    if not downs or left_over(rest): return None
    apart = len(downs) > 1 and re.search(r"(?i)\bcompar|\beach of|\bversus|\bvs\b|\brespectively|\bwhat if|\bor an?\b|\bor \d", t); total = downs if apart else [sum(downs)]
    if len(downs) > 1 and not apart and not re.search(r"(?i)\boutages\b|\btotal|\btwice|\btimes\b", t): return None
    levels = sorted((a[2], b[2]) for a, b in pairs); parts, rows = [], []
    for h in total:
        up = 100 * (1 - h / (days * 24)); hit = next((x for x in levels if up < x[0]), None); amt = None
        if hit and fee: amt = fee[1] * hit[1] / 100
        rows.append((h, up, hit, amt))
        parts.append(f"{span(h)} down in {name} is {up:.4g}% uptime. " .replace("%.", "%") + (f"That is below {hit[0]:g}%, so a {hit[1]:g}% credit is due" + (f": {fmt(fee[0], amt)}" + f" on a {fmt(*fee)} fee" if fee else "") + "." if hit else f"That is not below {levels[-1][0]:g}%, so no credit is due."))
    for i, (h, up, hit, amt) in enumerate(rows): parts[i] = parts[i].replace(f"{up:.4g}%", f"{up:.3f}%", 1)
    miss = [] if fee or not any(r[2] for r in rows) else ["the monthly fee, to turn the credit into money"]
    s = " ".join(parts)
    return {"verdict": "Non-compliant" if any(r[2] for r in rows) else "Compliant", "summary": s, "obligations": parts, "totals": [{"length": span(h), "hours": h, "owed": [{"currency": fee[0], "amount": round(a or 0, 2)}] if fee else [], "can_terminate": []} for h, up, hit, a in rows], "providers": [], "suppliers": [], "missing": miss, "confidence": 0.87, "clauses": [], "engine": "frame_uptime"}

# ---- one time limit and two moments
CLOCK = r"(?:at )?(\d{1,2})(?:[:.](\d\d))? ?([ap])\.?m\b\.?|\b(?:at )?(\d{1,2}):(\d\d)\b|\b(?:at )?(midnight|noon|midday)\b"
def moments(t, today):
    """[(start, end, datetime, has a clock time)], each date with the clock time beside it."""
    res = []; fd = found_dates(t, today)
    for i, (a, b, d, _) in enumerate(fd):
        lo = fd[i - 1][1] if i else 0; before = re.search(rf"(?i)(?:{CLOCK})\W*(?:on )?(?:\w+day,? )?(?:the )?$", t[max(lo, a - 34):a]); after = None if before else re.match(rf"(?i)\W*(?:{CLOCK})", t[b:b + 20]); x = before or after
        if not x: res.append((a, b, dt.datetime(d.year, d.month, d.day), False)); continue
        h, mi, p, h2, m2, w = x.groups(); hh = {"midnight": 0, "noon": 12, "midday": 12}[w.lower()] if w else int(h) % 12 + (12 if p.lower() == "p" else 0) if h else int(h2)
        A = max(lo, a - 34) + before.start() if before else a; B = b if before else b + after.end(); res.append((A, B, dt.datetime(d.year, d.month, d.day, hh, int(mi or m2 or 0)), True))
    return res

def limit(t, today):
    """'fix within 8 hours', 'send it back within 4 days of the event': was the limit kept?"""
    if EXCUSED.search(t) or re.search(r"(?i)\bcompet(?:e|itor)|\brestrict|\bsolicit|\block-?up|\bprobation|\bembargo|\brenew|\bnotice\b|\binterest|\bterminat|\bquit\b|\buptime|\bnet \d|\bcredit|\bgrace|\bper (?:day|week|hour)|\ba (?:day|week)\b|\bwarranty|\bconfidential|\bend of (?:the )?month|\breplace|\bbusiness hours|\bescalat|\bmaintenance|\bsoftware licen", t): return None
    ms = moments(t, today)
    if len(ms) != 2 or ms[0][2] >= ms[1][2] or ms[0][3] != ms[1][3]: return None
    rest = t[:ms[0][0]] + " # " + t[ms[0][1]:ms[1][0]] + " # " + t[ms[1][1]:]; ls = list(LEN.finditer(rest))
    if len(ls) != 1 or not re.search(rf"(?i)\b(?:within|in|inside|under|no (?:more|later) than|not more than|max(?:imum)?(?: of)?|has|have|gets?|limit(?: is| of)?)(?: \w+)? $|\b(?:in|within) $", rest[max(0, ls[0].start() - 25):ls[0].start()]) and not re.match(r"(?i) (?:to|limit|of|after|max|deadline)\b", rest[ls[0].end():]): return None
    m = ls[0]; n, biz, u = num(m.group(1)), bool(m.group(2)), m.group(3).lower(); rest = cut(rest, m)
    fee = re.search(rf"(?i)(\d+(?:\.\d+)?\s?%|{AMT})(?: late)?(?: fee| charge| penalty)?", rest); fee = fee if fee and re.search(r"(?i)\bfee|\bcharge|\bpenalt", rest) else None
    if fee: rest = cut(rest, fee)
    if left_over(re.sub(r"(?i)\bsev(?:erity)?[- ]?\d|\bpriority[- ]?\d|\bP\d\b", "", rest)): return None
    a, b = ms[0][2], ms[1][2]
    if ms[0][3] and u in ("hour", "minute"):
        if biz: return None
        got = (b - a).total_seconds() / 3600; lim = n * HOURS[u]; ok = got <= lim; H = (lambda h: plural(int(h), "hour")) if got == int(got) and lim == int(lim) else span; s = f"It took {H(got)} against a limit of {H(lim)}" + (", so it was in time." if ok else f", so it was {span(got - lim)} late.")
    else:
        if u in ("hour", "minute"):
            if n % 24: return None
            n, u = n / 24, "day"
        last = add(a.date(), int(n), u, biz); late = (b.date() - last).days; ok = late <= 0; s = f"The limit ran to {say(last)}: {plural(n, ('business ' if biz else '') + u)} from {say(a.date())}. It was done on {say(b.date())}, " + ("in time." if ok else f"{plural(late, 'day')} late.")
    if fee: s += f" The late charge of {fee.group(1)} {'does not apply' if ok else 'applies'}."
    return {**out("Compliant" if ok else "Non-compliant", [s], ("Yes, the limit was kept. " if ok else "No, the limit was missed. ") + s, 0.86), "engine": "frame_limit"}

# ---- rules that come round every month or year
def yearly(t, today):
    """'renews each 1 April unless notice is given three months before'."""
    if not re.search(r"(?i)\brenew|\brolls? over", t): return None
    m = re.search(rf"(?i)\b(?:each|every)(?: year on)? (?:the )?(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({E.MON})\b|\b({E.MON}) (\d{{1,2}})(?:st|nd|rd|th)? (?:each|every) year", t); k = re.search(rf"(?i)\b{N}[ -](?:calendar )?(day|week|month)s?'?(?: (?:prior|written|advance))*(?: notice)?(?: \w+)? ?(?:beforehand|before|ahead|earlier|prior|in advance|notice|out)\b", t)
    if not m or not k: return None
    y = re.search(r"\b(20\d\d) renewal|renewal (?:in|of) (20\d\d)|\b(20\d\d)\b", t); mon = dt.datetime.strptime((m.group(2) or m.group(3))[:3].title(), "%b").month; day = int(m.group(1) or m.group(4)); rest = cut(t, m); k2 = re.search(re.escape(k.group(0)), rest); rest = cut(rest, k2) if k2 else rest
    if left_over(rest): return None
    r = dt.date(int(next(g for g in y.groups() if g)), mon, day) if y else dt.date(today.year, mon, day)
    if not y and r <= today: r = r.replace(year=r.year + 1)
    n, u = num(k.group(1)), k.group(2).lower(); last = add(r, -int(n), u) if u != "day" else r - dt.timedelta(int(n))
    return {**out("Obligation found", [f"Renewal on {say(r)}, less {plural(n, u)}."], f"The last day to give notice is {say(last)}: {plural(n, u)} before the renewal on {say(r)}. To be safe, send it a day or two earlier.", 0.86), "engine": "frame_yearly"}

def grace(t, today):
    """'due on the 1st, late fee after a 5 day grace period, paid on 9 December'."""
    m = re.search(r"(?i)\bdue (?:on |by )?(?:the )?(\d{1,2})(?:st|nd|rd|th)\b(?! (?:of )?(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec))(?: of (?:each|every|the) month)?", t); g = re.search(rf"(?i)\b(?:{N}[ -]day(?:s'?)? grace(?: period)?|grace (?:period )?of {N} days?)", t); ds = found_dates(t, today)
    if not m or not g or len(ds) != 1: return None
    fee = re.search(AMT, t); pct = re.search(r"\d\s?%", t)
    if pct or len(re.findall(AMT, t)) > 1: return None
    d = ds[0][2]; due = d.replace(day=int(m.group(1))); n = int(num(g.group(1) or g.group(2))); end = due + dt.timedelta(n); late = d > end
    if d < due and (due - d).days > 20: return None
    f = f" of {fmt(*cash(fee.group(0)))}" if fee else ""
    return {**out("Non-compliant" if late else "Compliant", [f"Due {say(due)}, grace to {say(end)}, paid {say(d)}."], f"{'Yes' if late else 'No'}, the late fee{f} {'applies' if late else 'does not apply'}: payment was due on {say(due)}, the {n}-day grace period ended on {say(end)} and it was paid on {say(d)}.", 0.86), "engine": "frame_grace"}

def greater_of(t, today):
    """'the greater of $1m or fees paid in the last 12 months'."""
    m = re.search(r"(?i)\b(greater|higher|larger|lower|lesser|smaller) of (.+)", t)
    if not m or not re.search(r"(?i)\bcap|\blimit|\bliab|\bindemni|\bmaximum", t) or re.search(r"(?i)\bloss|\bclaim|\bdamage", t): return None
    a = re.search(AMT, m.group(2), re.I); k = re.search(rf"(?i)\b{N}[ -]months?\b", t); fee = re.search(rf"(?i)({AMT})(?: in fees)? (?:a|per|each|every) month|monthly (?:fee|charge)s? (?:of|is|are|was) ({AMT})", t)
    if not a or not k or not fee or len(re.findall(AMT, t, re.I)) != 2: return None
    c, x = cash(a.group(0)); c2, y = cash(fee.group(1) or fee.group(2)); n = num(k.group(1)); z = y * n
    if c != c2: return None
    big = m.group(1).lower() in ("greater", "higher", "larger"); v = (max if big else min)(x, z)
    return {**out("Obligation found", [f"{n:g} months x {fmt(c, y)} = {fmt(c, z)}."], f"The cap is {fmt(c, v)}. {n:g} months of fees at {fmt(c, y)} is {fmt(c, z)}, and the {m.group(1).lower()} of that and {fmt(c, x)} applies.", 0.87), "engine": "frame_greater"}

def insolvent(t, today):
    """'if either party goes insolvent the other can end the contract', and an administrator was appointed."""
    IN = r"(?:insolven\w*|bankrupt\w*|administrat(?:or|ion)|liquidat\w+|receivership|winding[- ]up|chapter (?:7|11))"; S1 = re.split(r"(?<=[.?!])\s+", t)
    rule = next((s for s in S1 if re.search(rf"(?i)\bif\b|\bwhere\b|\bwhen\b|\bon\b|\bupon\b", s) and re.search(rf"(?i)\b{IN}", s) and re.search(r"(?i)\b(?:may|can|could|entitled|right)\b[^.]*\b(?:end|terminat\w+|cancel|leave|exit)", s) and "?" not in s), None)
    fact = next((s for s in S1 if s != rule and "?" not in s and re.search(rf"(?i)\b{IN}", s) and re.search(r"(?i)\b(?:was|were|is|has|have|entered|went|filed|appointed|gone)\b", s) and not re.search(r"(?i)\b(?:not|rumou?rs?|might|may|could|threat\w*)\b|n't", s)), None)
    if not rule or not fact or re.search(r"\d", t) or re.search(r"(?i)\bours?\b|\bwe (?:are|went|filed)\b", fact): return None
    return {**out("Non-compliant", [rule], f"Yes, on these facts the right to end the contract has arisen. The clause allows it when a party becomes insolvent, and you say: \"{fact.strip()}\" Check two things first: that the clause's own definition of insolvency covers this step, and that local insolvency law does not block ending the contract.", 0.78), "engine": "frame_insolvent"}

def share(t, today):
    """'90% of calls within 60 seconds. 1,710 of 2,000 made it.'"""
    m = re.search(r"\b(\d[\d,]*) (?:of|out of) (?:the |our |its )?(\d[\d,]*)\b(?!\s?%)", t); p = re.findall(r"(\d+(?:\.\d+)?)\s?%", t)
    if not m or len(p) != 1 or re.search(rf"(?i){AMT}|\b(?:credit|fee|split|share of|entitl\w+|no more than|at most|under|below|fewer|maximum|fail(?:ed|ure)?s?|miss(?:ed|es)|defect\w*|late)\b", re.sub(r"(?i)pass or fail|below target", "", t)): return None
    if len(re.findall(r"\b\d[\d,]* (?:of|out of) (?:the |our |its )?\d", t)) != 1: return None
    a, b = Q(m.group(1)), Q(m.group(2)); need = float(p[0])
    if not b or a > b: return None
    got = 100 * a / b; ok = got >= need - 1e-9; w = f"{m.group(1)} of {m.group(2)} is {got:.2f}%"
    return {**out("Compliant" if ok else "Non-compliant", [w], f"{'Pass: the target was met' if ok else 'Fail: the target was missed'}. {w} against {need:g}%.", 0.87), "engine": "frame_share"}

def target(t, today):
    """An uptime target with no credit: '99.5% per month, two outages in October 2026, 2 hours 10 minutes and 1 hour 50 minutes'."""
    ps = re.findall(r"(\d+(?:\.\d+)?)\s?%", t)
    if len(ps) != 1 or not 90 <= float(ps[0]) < 100 or not re.search(r"(?i)\buptime|\bavailab", t) or EXCUSED.search(t) or re.search(rf"(?i){AMT}|\bcredit|\bmaintenance|\bquarter|\ba year|\bper year|\bannual|\bplanned|\bterminat", t): return None
    M = "January|February|March|April|May|June|July|August|September|October|November|December"; ms = list(re.finditer(rf"\b({M})\b(?: (20\d\d))?", t))
    if len(ms) != 1: return None
    y = int(ms[0].group(2) or today.year); mo = dt.datetime.strptime(ms[0].group(1), "%B").month; days = (dt.date(y + mo // 12, mo % 12 + 1, 1) - dt.date(y, mo, 1)).days
    rest = re.sub(r"\d+(?:\.\d+)?\s?%", "#", cut(t, ms[0])); rest = re.sub(r"(?i)(?:each|per|a|every|any) (?:calendar )?month", "#", rest); hs = []
    def mix(k): hs.append(int(k.group(1)) + int(k.group(2)) / 60); return "#"
    rest = re.sub(r"(?i)\b(\d+) hours?,? (?:and )?(\d+) minutes?\b", mix, rest)
    for k in LEN.finditer(rest):
        if k.group(3).lower() in ("month", "week"): return None
        hs.append(num(k.group(1)) * HOURS[k.group(3).lower()])
    if not hs or left_over(LEN.sub("#", rest)): return None
    h = sum(hs); up = 100 * (1 - h / (days * 24)); need = float(ps[0]); ok = up >= need; n = f"{ms[0].group(1)} {y}"
    return {**out("Compliant" if ok else "Non-compliant", [f"{span(h)} down in {n}"], f"{'Yes, the target was met' if ok else 'No, the target was missed'}. {span(h)} down in {n} ({days * 24} hours) is {up:.3f}% uptime against {need:g}%.", 0.87), "engine": "frame_target"}

def ahead(t, today):
    """The last day for something that must happen a set time before a dated event."""
    k = re.search(rf"(?i)\b(\d+|{NW}|an?)[ -](day|week|month)s?'?(?: (?:written )?notice)? (?:before|prior to|ahead of|in advance of|ahead|beforehand|in advance)\b", t); ds = found_dates(t, today)
    if not k or len(ds) != 1 or not re.search(r"(?i)\b(?:last|latest|final|cut-?off|deadline|by when|when)\b[^.]*\?", t) or re.search(r"(?i)\bbusiness|\bworking", t): return None
    if left_over(re.sub(re.escape(k.group(0)), "", t[:ds[0][0]] + t[ds[0][1]:]).replace(k.group(0), "")): return None
    d = ds[0][2]; year = re.search(r"(?i)\b(?:for (?:a|one|1) year|12[- ]month|one[- ]year|annual)\b", t) and re.search(r"(?i)\b(?:signed|start\w*|began|joined|took out)\b", t)
    if re.search(r"(?i)\b(?:signed|start\w*|began|joined)\b", t) and not year: return None
    e = add(d, 1, "year") if year else d; n, u = num(k.group(1)), k.group(2).lower(); last = add(e, -int(n), u) if u != "day" else e - dt.timedelta(int(n))
    return {**out("Obligation found", [f"{plural(n, u)} before {say(e)}"], f"The last day is {say(last)}: {plural(n, u)} before {say(e)}" + (f", when the year that began on {say(d)} ends" if year else "") + ". To be safe, do it a day or two earlier.", 0.85), "engine": "frame_ahead"}

def quits(t, today):
    """'may end it after 5 consecutive days of unavailability', and how long it has lasted."""
    m = re.search(rf"(?i)\b(?:terminat\w*|end(?:ing)? (?:the|this|our) (?:contract|agreement|deal)|walk away|cancel|leave|quit)\b[^.?]{{0,50}}\b(after|if|once|when|for)\b[^.?]{{0,60}}?\b(more than |over |at least |longer than |exceeds? )?{N} (?:consecutive |straight |full )?(hour|day|week)s?", t)
    if not m or EXCUSED.search(t) or re.search(rf"(?i){AMT}|%|\bnotice|\bcure|\bremed|\bbusiness", t): return None
    m = next((k for x in re.split(r"(?<=[.?!])\s+", t) if not x.endswith("?") for k in [re.search(m.re, x)] if k), None)  # the clause, not the question
    if not m: return None
    s = next(x for x in re.split(r"(?<=[.?!])\s+", t) if m.group(0) in x); rest = t.replace(s, " "); ls = list(LEN.finditer(rest))
    if len(ls) != 1 or len(list(LEN.finditer(s))) != 1 or left_over(LEN.sub("#", rest)): return None
    lim, h = num(m.group(3)) * HOURS[m.group(4).lower()], num(ls[0].group(1)) * HOURS[ls[0].group(3).lower()]; strict = (m.group(2) or "").strip().lower() in ("more than", "over", "longer than", "exceed", "exceeds"); ok = h > lim if strict else h >= lim
    return {**out("Non-compliant" if ok else "Compliant", [s.strip()], (f"Yes, the right to end the contract has arisen: {span(h)} {'is past' if h > lim else 'reaches'} the {span(lim)} the clause sets." if ok else f"No, not yet: {span(h)} has not passed the {span(lim)} the clause sets.") + (" Check that the time ran without a break." if re.search(r"(?i)consecutive|straight", s) else ""), 0.83), "engine": "frame_quits"}

def excuse(t, today):
    """'$100 a day for lateness, but nothing if a storm causes it', and a storm did."""
    m = re.search(r"(?i)\b(?:nothing|no (?:\w+ )?(?:penalty|credit|payment|damages|compensation|fee)s?(?: is| are)?(?: due| owed| payable)?)\b[^.;?]{0,20}?\b(?:if|when|where|for)\b (?:it is |it's |delays? |lateness )?(?:caused by |due to |because of )?(?:an? |the )?(\w+?)s?\b(?: (?:causes?|is to blame|is the cause|is responsible)\b)", t)
    if not m or re.search(r"(?i)\bunless\b", t): return None
    w = m.group(1).lower(); fact = next((s for s in re.split(r"(?<=[.?!])\s+", t.replace(m.group(0), " ")) if re.search(rf"(?i)\b{w}s?\b", s) and "?" not in s and re.search(r"(?i)\b(?:made|caused|stopped|delayed|shut|closed|hit|was|were|held)\b", s) and not re.search(r"(?i)\bnot\b|n't\b", s)), None)
    if not fact: return None
    s = f"Nothing is owed: the agreement pays nothing when a {w} causes the delay, and you say \"{fact.strip()}\" If the {w} caused only part of the delay, the rest may still count."
    return {**out("Compliant", [m.group(0).strip()], s, 0.84), "providers": [], "suppliers": [], "totals": [], "engine": "frame_excuse"}

def pair(t, today):
    """Two suppliers with their own daily sums, late for the same time."""
    if EXCUSED.search(t) or re.search(r"(?i)\bcap|\bmax|\blimit|\bup to\b|\bfirst\b|\bafter\b|\bminimum|\bor\b|%|\bnothing\b", t) or not re.search(r"(?i)\b(?:both|altogether|total|combined|together|in all)\b", t): return None
    rs = list(re.finditer(rf"(?i)({AMT}) ?(?:per|a|an|each|every|/) ?(hour|day|week)\b", t)); rest = t
    for m in reversed(rs): rest = cut(rest, m)
    flat = list(re.finditer(rf"(?i)({AMT}) (?:flat|fixed|one-off|lump sum)", rest))
    for m in reversed(flat): rest = cut(rest, m)
    ls = list(LEN.finditer(rest))
    if not rs or len(rs) + len(flat) != 2 or len(ls) != 1 or left_over(LEN.sub("#", rest)) or not re.search(r"(?i)\b(?:two|both|one|other|[AB])\b", t): return None
    h = num(ls[0].group(1)) * HOURS[ls[0].group(3).lower()]; got = []
    for m in rs:
        n = h / HOURS[m.group(2).lower()]
        if n != int(n): return None
        c, x = cash(m.group(1)); got.append((c, x * n, f"{plural(int(n), m.group(2).lower())} at {fmt(c, x)} is {fmt(c, x * n)}"))
    for m in flat: c, x = cash(m.group(1)); got.append((c, x, f"a flat {fmt(c, x)}"))
    if len({g[0] for g in got}) != 1: return None
    c, T = got[0][0], sum(g[1] for g in got); s = f"{fmt(c, T)} in total for {span(h)}: {' and '.join(g[2] for g in got)}."
    return {"verdict": "Non-compliant", "summary": s, "obligations": [g[2] for g in got], "totals": [{"length": span(h), "hours": h, "owed": [{"currency": c, "amount": round(T, 2)}], "can_terminate": []}], "providers": [], "suppliers": [], "missing": [], "confidence": 0.85, "clauses": [], "engine": "frame_pair"}

# ---- invoices: one kind of item
def Q(w): return float(w.replace(",", ""))
def result(ok, s, kind, gap, engine):
    return dict(reconciled=ok, verdict="Reconciled" if ok else "Not reconciled", discrepancy="None found" if ok else s, explanation=s, missing=[], mismatches=[] if ok else [{"type": kind, "detail": s, "amount": round(gap, 2)}], confidence=0.86, engine=engine)

def coins(t, today):
    """An invoice in one currency and an order in another."""
    a = re.search(rf"(?i)\binvoice\b[^.;?€£$]{{0,30}}({AMT})", t); b = re.search(rf"(?i)\b(?:PO|purchase order|order|quote)\b[^.;?€£$]{{0,30}}({AMT})", t)
    if not a or not b or len(re.findall(AMT, t)) != 2: return None
    (c, x), (d, y) = cash(a.group(1)), cash(b.group(1))
    return None if c == d else result(False, f"They do not match: the invoice is {fmt(c, x)} and the order is {fmt(d, y)}, which are different currencies" + (", even though the number is the same." if x == y else "."), "currency", 0, "frame_coins")

def twice(t, today):
    """The same charge billed two times."""
    am = [cash(x) for x in re.findall(AMT, t)]
    if not re.search(r"(?i)\b(?:twice|two times|double[- ]?(?:billed|charged))\b", t) or len(set(am)) != 1 or not 2 <= len(am) <= 3 or re.search(r"%|(?i:\bcredit)", t) or not re.search(r"(?i)\b(?:another|again|separate|second|both|also)\b", t): return None
    c, x = am[0]; return result(False, f"{fmt(c, x)} was charged twice, {fmt(c, 2 * x)} in all, and is owed once. {fmt(c, x)} is a duplicate to take off.", "duplicate", x, "frame_twice")

def credit(t, today):
    """A credit note against one invoice, and the full sum still asked for."""
    k = re.search(rf"(?i)\bcredit(?: note)?\b[^.;?€£$]{{0,24}}({AMT})|({AMT}) credit(?: note)?\b", t); n = re.search(rf"(?i)\binvoice(?: (?:no\.? ?|#)?[\w-]*\d[\w-]*)?(?: (?:for|of|was|is))+ ({AMT})", t)
    if not k or not n or "%" in t or re.search(r"(?i)\btax|\bVAT|\border|\bpaid\b|\bline", t): return None
    (c, x), (d, y) = cash(k.group(1) or k.group(2)), cash(n.group(1)); am = [cash(a) for a in re.findall(AMT, t)]
    if c != d or x >= y or not set(am) <= {(c, x), (c, y)}: return None
    asked = am.count((c, y)) > 1; s = f"{fmt(c, y - x)} is owed: the {fmt(c, y)} invoice less the {fmt(c, x)} credit note." + (f" Asking for {fmt(c, y)} leaves the credit out." if asked else ""); return result(not asked, s, "credit", x, "frame_credit")

def lines(t, today):
    """'2 x $75 labour, 1 x $40 parts, 10% tax. Total $209': does it add up?"""
    ls = re.findall(rf"(?i)\b(\d+(?:\.\d+)?) ?(?:x|@|×) ?({AMT})", t); tot = re.search(rf"(?i)\b(?:grand )?total(?: \w+)?(?: (?:is|of|was))? ?:? ?({AMT})", t); p = re.findall(r"(\d+(?:\.\d+)?)\s?%", t)
    if not ls or not tot or len(p) > 1 or len(re.findall(AMT, t)) != len(ls) + 1 or re.search(r"(?i)\bdiscount|\border|\breceived|\bPO\b|\bdeposit|\bcredit", t) or p and not re.search(r"(?i)\b(?:tax|VAT|GST)\b", t): return None
    c, T = cash(tot.group(1)); it = [(float(q), *cash(a)) for q, a in ls]
    if any(x[1] != c for x in it): return None
    net = sum(q * a for q, _, a in it); tax = round(net * float(p[0]) / 100, 2) if p else 0; due = round(net + tax, 2); gap = T - due; ok = abs(gap) < 0.01
    return result(ok, f"The lines come to {fmt(c, net)}" + (f", {p[0]}% tax is {fmt(c, tax)}" if p else "") + f", so the total should be {fmt(c, due)}. It says {fmt(c, T)}, " + ("which is right." if ok else f"which is {fmt(c, abs(gap))} too {'much' if gap > 0 else 'little'}."), "total", abs(gap), "frame_lines")

def rows(t, today):
    """'Bank paid out 640, 275 and 90. Invoices were 640, 257, 90.'"""
    ONE = rf"(?:{AMT}|\d+(?:,\d{{3}})*(?:\.\d+)?)"; L = rf"({ONE}(?:, {ONE})*,? (?:and )?{ONE})"; ss = [x for x in re.split(r"(?<=[.?!;])\s+", t) if re.search(r"\d", x)]
    if len(ss) != 2 or "%" in t: return None
    g = [re.search(L, x) for x in ss]
    if not all(g): return None
    v = [[Q(re.sub(r"[^\d.,]", "", y).strip(".,")) for y in re.findall(ONE, x.group(1))] for x in g]
    if len(v[0]) < 2 or any(left_over(x.replace(m.group(1), "")) for x, m in zip(ss, g)): return None
    a, b = list(v[0]), list(v[1])
    for x in v[0]:
        if x in b: a.remove(x); b.remove(x)
    if not a and not b: return result(True, "Every figure in one list is in the other.", "", 0, "frame_rows")
    if len(a) != 1 or len(b) != 1: return None
    x, y = a[0], b[0]; gap = abs(x - y); s = f"{x:g} in the first list does not match {y:g} in the second, a difference of {gap:g}. The rest agree."
    if sorted(f"{x:g}") == sorted(f"{y:g}") and gap % 9 == 0: s += " It looks like two digits were swapped."
    return result(False, s, "amount", gap, "frame_rows")

def quoted(t, today):
    """'billed 1,150 for 10 chairs, the quote said 105 each'."""
    P = rf"((?:{AMT}|\d+(?:,\d{{3}})*(?:\.\d+)?))"; m = re.search(rf"(?i)\b(?:billed|charged|invoiced|invoice (?:is|was)|paid|asked(?: for)?)(?: me| us)? {P} for (\d+) ([a-z]+)", t); k = re.search(rf"(?i)\b(?:quot\w*|price|agreed|order|PO|rate|deal)\b[^.;?\d€£$]{{0,24}}{P} (?:each|apiece|a piece|per \w+|a \w+)", t)
    if not m or not k or left_over(t.replace(m.group(0), " ").replace(k.group(0), " ")) or "%" in t: return None
    f = lambda w: cash(w) if re.match(AMT, w, re.I) else ("", Q(w)); (c, T), (d, p), n = f(m.group(1)), f(k.group(1)), int(m.group(2))
    if c and d and c != d: return None
    c = c or d; M = lambda v: fmt(c, v) if c else f"{v:,.2f}".replace(".00", ""); due = n * p; gap = T - due; ok = abs(gap) < 0.005
    return result(ok, f"{n} {m.group(3)} at {M(p)} comes to {M(due)}. The bill is {M(T)}, " + ("which is right." if ok else f"which is {M(abs(gap))} too {'much' if gap > 0 else 'little'}."), "total", abs(gap), "frame_quoted")

def bill(t, today):
    """One item: how many were ordered, how many came, the price and the total asked for."""
    if re.search(r"(?i)\b(?:tax|VAT|GST|discount|credit note|deposit|ledger|statement|twice)\b|%|\bINV[-#]?\d", t): return None
    A = rf"(?:{AMT})"; q = r"(\d[\d,]*(?:\.\d+)?)"; stop = r"(?!\d|[\d,.]*\s?%)"; txt = t; got = {}
    def take(rx, k, g=1):
        nonlocal txt
        m = re.search(rx, txt)
        if m and k not in got: got[k] = next(x for x in m.groups() if x) if g is None else m.group(g); txt = txt[:m.start()] + " # " + txt[m.end():]; return m
    take(rf"(?i)\b(?:plus|and|with|\+) ({A}) (?:for )?(?:delivery|shipping|freight|postage|carriage|haulage)\b", "extra") or take(rf"(?i)\b(?:delivery|shipping|freight|postage|carriage) (?:of |is |was |costs? )?({A})", "extra")
    m = re.search(rf"(?i)\b(?:asked for|order(?:ed)?(?: says| is| was)?(?: for)?|PO(?: \w+)?(?: says| is| was| for|:)*|bought|wanted|requested|purchase order(?: \w+)?(?: says| is| was| for|:)*)\s+{q}\s+(?:x )?((?:[a-z]+ ?){{1,4}}?)\s*(?:@|at|for)\s+({A})(?: (?:each|a piece|apiece|per \w+|a \w+)\b)?", txt)
    if not m: return None
    unit = re.search(r"(?i)@|\bat\b|each|apiece|a piece|per \w+$|\ba \w+$", m.group(0)[m.end(2) - m.start():]); no = Q(m.group(1)); noun = m.group(2).strip(); c, x = cash(m.group(3)); price = x if unit else x / no; txt = txt[:m.start()] + " # " + txt[m.end():]
    if not noun or noun.split()[0].lower() in ("days", "hours", "weeks", "months", "hour", "day"): return None
    take(rf"(?i)\b(?:got|received|receiv\w+|delivered|sent(?: us)?|shipped|came with)\s+(?:only |just )?{q}(?![\d,.]*\s*(?:{E.CUR}))\b", "in") or take(rf"(?i)\b{q}(?: \w+)? (?:arrived|came|turned up|were delivered|were received)\b", "in")
    qb = take(rf"(?i)\b(?:billed|invoiced|charged|invoice is|invoice)(?: us)?(?: for)? {q}(?: \w+)?(?=[ ,.])(?! ?(?:{E.CUR}))", "billed")
    tot = take(rf"(?i)({A})(?: (?:total|in all|altogether))?", "total")
    added = re.search(rf"(?i){AMT} (?:plus|and|with|\+) {AMT} (?:for )?(?:delivery|shipping|freight|postage|carriage|haulage)", t); extra_no = re.search(r"(?i)\b(?:never|not|wasn't|weren't|without being) (?:been )?(?:agreed|quoted|on the (?:order|PO|quote)|ordered|mentioned)\b", t)
    if not tot or left_over(re.sub(r"(?i)\b(?:invoice|PO|order|no\.?) ?#? ?\d+\b|#\d+", "", txt)): return None
    c2, T = cash(got["total"]); ex = cash(got["extra"])[1] if "extra" in got else 0
    if c2 != c: return None
    all_in = re.search(rf"(?i)\b(?:received|got|have|delivered) (?:them |it )?(?:all|in full|everything)", t); came = Q(got["in"]) if "in" in got else no if all_in else None; n = min(no, came) if came is not None else no
    if added and re.search(r"(?i)\b(?:invoice|bill|billed|charged)\b[^.;?]*$", t[:added.start()]):  # the delivery is on the bill, on top of its total
        T += ex
        if extra_no: ex = 0
    elif extra_no: return None
    fair = round(n * price + ex, 2); gap = round(T - fair, 2); M = lambda v: fmt(c, v); w = noun if noun.endswith("s") or n == 1 else noun
    sum_ = f"{n:g} {w} at {M(price)}" + (f" plus {M(ex)} delivery" if ex else "") + f" comes to {M(fair)}"
    why = f"{no:g} were ordered" + (f" and {came:g} came" if came is not None and came != no else ""); bad = []
    if came is not None and came != no: bad.append({"type": "quantity", "detail": f"{no:g} ordered, {came:g} received"})
    if abs(gap) > 0.005: bad.append({"type": "total", "detail": f"billed {M(T)} against {M(fair)}", "amount": abs(gap)})
    s = f"{sum_}. The bill is {M(T)}, " + ("which is right." if abs(gap) < 0.005 else f"which is {M(abs(gap))} too {'much' if gap > 0 else 'little'}.") + (f" {why}." if came is not None and came != no else "")
    ok = not bad; return dict(reconciled=ok, verdict="Reconciled" if ok else "Not reconciled", discrepancy="None found" if ok else "; ".join(b["detail"] for b in bad), explanation=s, missing=[], mismatches=bad, confidence=0.87, engine="frame_bill")

def balance(t, today):
    """A deposit already paid, the price of the job and the final invoice."""
    m = re.search(rf"(?i)({AMT}) (?:deposit|up ?front|advance|down ?payment|retainer)|\b(?:deposit|advance|down ?payment|retainer)(?: \w+)? (?:of |was |is )?({AMT})", t)
    if not m or re.search(r"%|(?i:\b(?:tax|VAT|GST)\b)", t): return None
    rest = cut(t, m); j = re.search(rf"(?i)({AMT}) (?:job|project|order|contract|total|quote|price)|\b(?:job|project|order|contract|total|quote|price|agreed)(?: \w+)?(?: (?:of|was|is|at|for|costs?))? ({AMT})", rest)
    if not j: return None
    rest = cut(rest, j); more = [m for m in re.finditer(rf"(?i)\b(?:another|a further|then|plus) ({AMT})", rest)]
    for m in reversed(more): rest = cut(rest, m)
    f = re.search(AMT, rest, re.I)
    if not f or not re.search(r"(?i)\binvoice|\bbill|\bask|\bcharg", rest): return None
    if left_over(cut(rest, f)): return None
    (c, d), (_, p), (_, b) = cash(m.group(1) or m.group(2)), cash(j.group(1) or j.group(2)), cash(f.group(0)); d += sum(cash(m.group(1))[1] for m in more); due = p - d; gap = b - due; ok = abs(gap) < 0.005
    s = f"{fmt(c, p)} less the {fmt(c, d)} already paid leaves {fmt(c, due)}. The final invoice is {fmt(c, b)}, " + ("which is right." if ok else f"which is {fmt(c, abs(gap))} too {'much' if gap > 0 else 'little'}.")
    return dict(reconciled=ok, verdict="Reconciled" if ok else "Not reconciled", discrepancy="None found" if ok else f"billed {fmt(c, b)} against {fmt(c, due)}", explanation=s, missing=[], mismatches=[] if ok else [{"type": "total", "detail": s, "amount": abs(gap)}], confidence=0.88, engine="frame_balance")

def two_lists(t, today):
    """The same invoice numbers in two people's records."""
    if re.search(r"(?i)\b(?:tax|VAT|GST|ordered|received \d)\b|%", t): return None
    HEAD = r"(?i)\b((?:supplier|vendor|customer|bank|their|our|my|the)?(?: ?(?:supplier|vendor|bank))?(?:'s)? ?(?:statement|records?|books|ledger|accounts?|system|list))\b"; hs = [m for m in re.finditer(HEAD, t)]
    if len(hs) != 2: return None
    seg = [t[hs[0].end():hs[1].start()], t[hs[1].end():]]; got = [{k.upper(): cash(v) for k, v in re.findall(rf"\b([A-Za-z]+[-#]?\d+)\b[ :]*(?:for |of |at |is )?({AMT})", s)} for s in seg]
    if not all(got) or any(len(re.findall(AMT, s, re.I)) != len(g) for s, g in zip(seg, got)): return None
    a, b = got; na, nb = (h.group(1).strip().lower() for h in hs); nm = lambda w: w if re.match(r"(?:our|my|their|the)\b", w) else "the " + w; bits, bad = [], []
    for k in {**a, **b}:
        if k not in b or k not in a: x = a.get(k) or b.get(k); bits.append(f"{k} ({fmt(*x)}) is on {nm(na if k in a else nb)} but not on {nm(nb if k in a else na)}"); bad.append({"type": "missing", "detail": bits[-1], "amount": x[1]})
        elif a[k] != b[k]: bits.append(f"{k} is {fmt(*a[k])} on {nm(na)} and {fmt(*b[k])} on {nm(nb)}, a difference of {fmt(a[k][0], abs(a[k][1] - b[k][1]))}"); bad.append({"type": "amount", "detail": bits[-1], "amount": abs(a[k][1] - b[k][1])})
    s = ". ".join(bits) + "." if bits else f"All {len(a)} entries are the same on both."; ok = not bits
    return dict(reconciled=ok, verdict="Reconciled" if ok else "Not reconciled", discrepancy="; ".join(bits) or "None found", explanation=s, missing=[], mismatches=bad, confidence=0.87, engine="frame_lists")

# ---- returns and deliveries: put the one window that was named into the wording the engine reads
AGO = r"(?i)^\s*(?:ago|have passed|has passed|later|old|in\b(?! (?:store|total)))"
HAD = r"(?i)\b(?:it's been|it has been|has been|been|had (?:it|them|this)(?: for)?|have had (?:it|them)(?: for)?|owned (?:it|them) for|after|for about|died|broke)(?: (?:about|over|around|nearly|almost))?\s*$"
def window_text(t):
    """(the text with its window written as a rule, windows found) for a return question."""
    ls = [m for m in LEN.finditer(t) if m.group(3).lower() in ("day", "week", "month")]; win = [m for m in ls if not re.match(AGO, t[m.end():]) and not re.search(HAD, t[max(0, m.start() - 34):m.start()])]
    if len(win) != 1: return None
    m = win[0]; n = num(m.group(1)); u = m.group(3).lower(); rest = t[:m.start()] + "that time" + t[m.end():]; el = [x for x in ls if x is not m]; rest = re.sub(r"(?i)\b(?:it's|it has) been (?=\S+ (?:day|week|month))", "I bought it ", rest) if el else rest
    if el: rest = re.sub(rf"(?i)(I bought it {re.escape(el[0].group(0))})(?! ago)", r"\1 ago", rest)
    return f"Returns are accepted within {n:g} {(m.group(2) or '').strip() + ' ' if m.group(2) else ''}{u}s. {rest}"

def refund_or_credit(t, today):
    """'30 days for a refund, 90 days for store credit. It has been 47 days.'"""
    a = re.search(rf"(?i)\b{N} (day|week|month)s? (?:for|to get) (?:a |your )?(?:full )?(?:refund|money back|cash)|(?:refund|money back)s? (?:within|for|up to|in) {N} (day|week|month)s?", t); b = re.search(rf"(?i)\b{N} (day|week|month)s? (?:for|to get) (?:a |an )?(store credit|exchange|voucher|gift card)|(store credit|exchange|voucher|gift card)s? (?:within|for|up to|in) {N} (day|week|month)s?", t)
    if not a or not b: return None
    rest = LEN.sub(lambda m: m.group(0) if m.start() not in range(a.start(), a.end()) and m.start() not in range(b.start(), b.end()) else "#", t); el = list(LEN.finditer(rest)); ds = found_dates(t, today); D = lambda n, u: num(n) * {"day": 1, "week": 7, "month": 30}[u.lower()]
    if len(el) == 1 and not ds: gone = D(el[0].group(1), el[0].group(3))
    elif len(ds) == 1 and not el: gone = (today - ds[0][2]).days
    else: return None
    r = D(a.group(1) or a.group(3), a.group(2) or a.group(4)); k = b.group(3) or b.group(4); c = D(b.group(1) or b.group(5), b.group(2) or b.group(6))
    if gone < 0: return None
    if gone <= r: v, s = "Returnable", f"Yes, for a refund. It has been {gone:g} days and refunds run for {r:g}."
    elif gone <= c: v, s = "Returnable", f"Yes, but for {'an' if k.lower()[0] == 'e' else 'a' if k.lower() != 'store credit' else ''} {k.lower()}, not a refund. ".replace("for  ", "for ") + f"It has been {gone:g} days: refunds stopped after {r:g} and {k.lower()} runs to {c:g}."
    else: v, s = "Not returnable", f"No. It has been {gone:g} days, past both the {r:g} days for a refund and the {c:g} for {k.lower()}."
    return v, s

def unopened(t):
    """'only if unopened' and it was opened."""
    rule = re.search(r"(?i)[^.?!]*\b(?:only|must be|if|has to be|have to be|needs? to be)\b[^.?!]{0,30}\b(?:unopened|sealed|unused|unworn)\b[^.?!]*", t)
    if not rule: return None
    rest = t.replace(rule.group(0), " "); w = re.search(r"(?i)\b(?:unopened|sealed|unused|unworn)\b", rule.group(0)).group(0).lower(); did = re.search(r"(?i)\b(?:I|we|I've|we've|already|have|was|is|it's|been)(?: \w+)? ?\b(opened|unsealed|unboxed)\b" if w in ("unopened", "sealed") else r"(?i)\b(?:I|we|I've|already|have|was|been)(?: \w+)? ?\b(used|wore|worn|washed)\b", rest)
    return (rule.group(0).strip(), did.group(1)) if did and not re.search(r"(?i)\b(?:not|never|haven't|didn't)\s*$", rest[max(0, did.start(1) - 12):did.start(1)]) else None

CONTRACT = (excuse, pair, grace, yearly, greater_of, insolvent, uptime, target, share, ahead, quits, limit, cost)
COST = (excuse, pair, uptime, quits, cost)
INVOICE = (coins, twice, credit, balance, two_lists, rows, lines, quoted, bill)
def first(fs, t, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date(); t = re.sub(r"\s+", " ", t).strip()
    for f in fs:
        try: r = f(t, today)
        except (ValueError, IndexError, AttributeError, KeyError, TypeError, ZeroDivisionError, StopIteration): r = None
        if r: return r
    return None
