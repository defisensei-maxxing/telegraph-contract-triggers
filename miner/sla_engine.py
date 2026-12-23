"""SLA compliance engine: reads service-level terms plus measured facts in plain English.

Checks uptime, response time, resolution time, percentile latency and "x% of tickets within y"
targets. All arithmetic is done in code. When a fact that decides the answer is missing, the
engine says which one and gives no verdict. It never looks a service up or estimates downtime.
Standard library only.
"""
import re, calendar, datetime as dt

try:
    from engine import DATE_RE, MONTHS, MON, parse_date
except ImportError:  # imported as a package
    from .engine import DATE_RE, MONTHS, MON, parse_date

WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty-five": 45,
         "fifty": 50, "sixty": 60, "ninety": 90}
UNIT = {"ms": 1 / 60000, "s": 1 / 60, "m": 1.0, "h": 60.0, "d": 1440.0, "w": 10080.0}
UNIT_RE = (r"(?:(?P<biz>business|working)[ -])?(?P<u>milliseconds?|ms|seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|[smhd])\b")
DUR_RE = re.compile(r"(?<![\d.:%])(?P<n>\d[\d,]*(?:\.\d+)?)[ -]?" + UNIT_RE, re.I)
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WD = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|satur?|sun)(?:day)?"
TZ = {"utc": 0, "gmt": 0, "z": 0, "bst": 60, "cet": 60, "cest": 120, "ist": 330, "awst": 480, "acst": 570, "aest": 600,
      "acdt": 630, "aedt": 660, "nzst": 720, "nzdt": 780, "est": -300, "edt": -240, "cst": -360, "cdt": -300, "mst": -420,
      "mdt": -360, "pst": -480, "pdt": -420}
CLOCK = r"(?:(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?:\s?(?:am|pm)\b)?|(?:1[0-2]|0?[1-9])(?:[.:][0-5]\d)?\s?(?:am|pm)|\bnoon\b|\bmidnight\b)"
SHORT_DATE = rf"(?:\d{{1,2}}(?:st|nd|rd|th)?\s+{MON}(?:\s+\d{{4}})?|{MON}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?|\d{{4}}-\d{{2}}-\d{{2}})"
SHORT_DATE = rf"(?:{SHORT_DATE})(?!\d)"  # "August 2026" is a month, not 20 August
ZONES = "|".join(sorted(TZ, key=len, reverse=True))
STAMP_RE = re.compile(
    rf"(?:(?P<d1>{SHORT_DATE})(?:,|\s+at|T)?\s*|(?P<w1>\b{WD})(?:,|\s+at)?\s+)?(?<![\d.:])(?P<c>{CLOCK})(?:\s?(?P<z>{ZONES})\b)?"
    rf"(?:,?\s+(?:on\s+)?(?:(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,? )?(?P<d2>{SHORT_DATE})|(?P<w2>{WD}\b)|(?P<rel>the (?:next|following|same) (?:day|morning)|next day)))?", re.I)
PCT_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s?(?:%|per ?cent\b)", re.I)
SEV_RE = re.compile(r"\b(?:p([1-5])|sev(?:erity)?[ -]?([1-5])|s([1-4])|priority[ -]([1-5])|(critical|urgent|high|medium|low)(?=[ -](?:priority|severity|incident|ticket|issue|fault|case|outage)))\b", re.I)

KINDS = [
    ("pause", r"wait(?:ing|ed)? (?:on|for)|paus\w+|on hold|clock (?:was )?stop\w*|pending (?:the )?customer|customer (?:took|delay)\w*"),
    ("maintenance", r"maintenance|planned|scheduled|pre-?announced|upgrade window|excluded"),
    ("response", r"respon\w+|acknowledg\w+|repl(?:y|ied|ies)|answer\w*|pick\w* up|engineer (?:assigned|on site)|attend\w*|arriv\w+|notif\w+|told|informed"),
    ("resolution", r"resol\w+|restor\w+|fix\w*|repair\w*|clos(?:e|ed|ure)|recover\w*|reconnect\w*|rto"),
    ("downtime", r"down(?:time)?\b|outages?|unavailab\w+|offline|interrupt\w+|disrupt\w+|unreachable|failed for|blackout|lost (?:service|connection|access|power|supply)|(?:could|can) ?not (?:reach|access|use)|not available|went dark|(?:was|were|is|been) out|without (?:power|service|supply)"),
    ("turnaround", r"process\w*|complet\w+|dispatch\w*|shipp?\w*|refund\w*|install\w*|turnaround|issued"),
]
KIND_NAME = {"response": "Response time", "resolution": "Resolution time", "turnaround": "Turnaround time", "downtime": "Downtime", "latency": "Latency"}
LIMIT_PRE = re.compile(r"(?:within|under|below|less than|(?:no|not) (?:more|longer|later) than|(?:not|never) (?:to )?exceed|at most|max(?:imum)?(?: of)?|"
                       r"(?:target|limit|threshold|sla|goal|objective|commitment|allowance)(?: time)?(?: is| of| was| for [\w ]{1,25}(?: is)?|:)?|(?<!added )(?<!adding )(?<!adds )(?<!came )up to|<=?|≤|(?:stay|be|keep) (?:in|at))\s*(?:an?|the)?\s*$", re.I)
LIMIT_POST = re.compile(r"^\s*(?:[\w-]+\s){0,3}?(?:sla|target|commitment|limit|deadline|objective|guarantee|allowance|(?:response|resolution|restoration|repair|fix) (?:time|window|requirement|promise))\b", re.I)
PAST = re.compile(r"\b(?:was|were|got|had been|been|did|took|lasted|came|actually|only|has|have)\b[^,;]*$", re.I)
PROMISE = re.compile(r"\b(?:must|shall|will|guarantee[sd]?|promis\w+|commit\w*|requir\w+|agreed?|needs? to|has to|have to|should|sla|terms?|contract|target\w*|allow\w*|permit\w*|entitle\w*)\b", re.I)


def fmt(m):
    """Minutes as readable text."""
    if m == 0: return "0 minutes"
    if m < 1 / 60: return f"{m * 60000:g} ms"
    if m < 1: return f"{round(m * 60, 2):g} second" + ("" if round(m * 60, 2) == 1 else "s")
    if m < 60: return f"{round(m, 2):g} minute" + ("" if round(m, 2) == 1 else "s")
    h, r = divmod(round(m, 2), 60)
    return f"{int(h)} h" + (f" {round(r, 2):g} min" if r > 0.004 else "")

def ms(m): return f"{m * 60000:,.6g} ms"
def pct(x): return f"{x:.4f}".rstrip("0").rstrip(".") + "%"

def normalise(t):
    t = t.replace("\u2013", "-").replace("\u2014", " - ").replace("\u2019", "'").replace("\u00a0", " ").replace("\u2264", "<=")
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"(?i)\bhalf an hour\b", "30 minutes", t)
    t = re.sub(r"(?i),?\s*(?:of which|out of which) (\d+(?:\.\d+)?|\w+) (minutes?|hours?) (?:was|were|came from|fell in) (?:for |during |in )?(?:the |a )?((?:planned|scheduled|agreed)?\s?maintenance)", r", including \1 \2 of \3", t)
    t = re.sub(r"(?i)\ban hour and a half\b|\bone and a half hours\b", "90 minutes", t)
    t = re.sub(r"(?i)\b(?:three|3) quarters of an hour\b", "45 minutes", t)
    t = re.sub(r"(?i)\b(?:a )?quarter of an hour\b", "15 minutes", t)
    t = re.sub(r"(?i)\ban hour\b", "1 hour", t)
    unit = r"(?=[ -](?:(?:business|working)[ -])?(?:milliseconds?|seconds?|minutes?|mins?|hours?|days?|weeks?|months?|nines|outages?|incidents?|tickets?)\b)"
    t = re.sub(r"(?i)\b(" + "|".join(sorted(WORDS, key=len, reverse=True)) + r")\b" + unit, lambda m: str(WORDS[m.group(1).lower()]), t)
    def spread(m):  # "4, 9 and 13 minutes" -> "4 minutes, 9 minutes and 13 minutes"
        return re.sub(r"(\d+(?:\.\d+)?)(?=\s*(?:,|and\b))", r"\1 " + m.group(2), m.group(1)) + " " + m.group(2)
    t = re.sub(r"(?i)(?<![\d:.,])((?:\d+(?:\.\d+)?, )*\d+(?:\.\d+)?,? and \d+(?:\.\d+)?) (seconds|minutes|mins|hours|days)\b", spread, t)
    nines = {"2": "99%", "3": "99.9%", "4": "99.99%", "5": "99.999%"}
    t = re.sub(r"(?i)\b([2-5])[ -]nines\b", lambda m: nines[m.group(1)], t)
    return t

def sentences(t):
    """(start, text) for each sentence. Decimals, times and abbreviations are left whole."""
    out, a = [], 0
    for m in re.finditer(r"(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)[.;!?](?=\s|$)", t):
        out.append((a, t[a:m.end()])); a = m.end()
    if t[a:].strip(): out.append((a, t[a:]))
    return out

def clause_bounds(s, i, j):
    """Bounds of the comma/conjunction clause of sentence s that holds s[i:j]."""
    cuts = [0] + [m.end() for m in re.finditer(r",(?!\d)\s|:\s|\bbut\b|\bwhile\b|\bwhereas\b|\band\b|\bthen\b|\(|\)", s)] + [len(s)]
    a = max([c for c in cuts if c <= i] or [0]); b = min([c for c in cuts if c >= j] or [len(s)])
    return a, b

def kind_of(s, i, j, allowed=None):
    """Nearest subject keyword, in the clause first, then the whole sentence. Ties go to KINDS order."""
    for a, b in (clause_bounds(s, i, j), (0, len(s))):
        best = None
        for rank, (k, rx) in enumerate(KINDS):
            if allowed and k not in allowed: continue
            for m in re.finditer(r"(?i)\b(?:" + rx + r")", s[a:b]):
                x, y = m.start() + a, m.end() + a
                d = (i - y) if y <= i else (x - j if x >= j else 0)
                if best is None or (d, rank) < best[:2]: best = (d, rank, k)
        if best: return best[2]
    return None

def sev_of(s, i, j):
    """Severity label nearest to the span: the clause first, then the closest one before it."""
    def lab(m): return ("P" + next(g for g in m.groups()[:4] if g)) if any(m.groups()[:4]) else m.group(5).lower()
    found = [(m.start(), lab(m)) for m in SEV_RE.finditer(s)]
    a, b = clause_bounds(s, i, j)
    inside = [f for f in found if a <= f[0] < b]
    if inside: return min(inside, key=lambda f: abs(f[0] - i))[1]
    before = [f for f in found if f[0] < i]
    return before[-1][1] if before else (found[0][1] if len({f[1] for f in found}) == 1 else None)

def durations(s):
    """Durations in a sentence; '1 hour and 12 minutes' is one duration."""
    raw = []
    for m in DUR_RE.finditer(s):
        u = m.group("u").lower(); k = "ms" if u.startswith(("ms", "milli")) else u[0]
        raw.append([m.start(), m.end(), float(m.group("n").replace(",", "")) * UNIT[k], k, bool(m.group("biz"))])
    out = []
    order = "wdhms"
    for r in raw:
        if out and r[3] != "ms" and out[-1][3] != "ms" and order.index(r[3]) > order.index(out[-1][3]) \
                and re.fullmatch(r"\s*(?:,|and|,\s*and)?\s*", s[out[-1][1]:r[0]]):
            out[-1][1], out[-1][2], out[-1][3] = r[1], out[-1][2] + r[2], r[3]
        else: out.append(r)
    return out

def month_days(text):
    """[(label, days)] for periods named in the text, most specific first."""
    found = []
    for m in re.finditer(rf"(?i)\b({MON})\b\.?,?\s+(\d{{4}})\b", text):
        if re.search(r"\d{1,2}(?:st|nd|rd|th)?\s+$", text[:m.start()]): continue  # a day, not a month
        mo = MONTHS[m.group(1).lower()[:3]]; y = int(m.group(2))
        found.append((f"{calendar.month_name[mo]} {y}", calendar.monthrange(y, mo)[1]))
    return list(dict.fromkeys(found))

def period(text, hint=""):
    """(label, [possible day counts]). One count when the text fixes it, several when it does not."""
    for src in (text, hint):
        if not src: continue
        m = re.search(r"(?i)\b(?:in|over|for|during|across|a|the|last|past|previous)\s+(?:a |the )?(?:last |past |previous )?(\d+)[ -]days?(?:[ -](?:month|period|window|billing|cycle|quarter|year))?", src)
        m2 = re.search(r"(?i)\b(\d+)[ -]days?[ -](?:calendar |billing |measurement )?(?:month|period|window|cycle|quarter|year)", src) or re.search(r"(?i)(?:month|period|quarter|year)\s*\((\d+) days\)|\((\d+)[ -]days?(?: month)?\)", src)
        if m2: n = int(next(g for g in m2.groups() if g)); return f"{n} days", [n]
        q = re.search(r"(?i)\bq([1-4])\s*(?:of\s*)?(\d{4})|\b(\d{4})[ -]q([1-4])", src)
        if q:
            k, y = (int(q.group(1)), int(q.group(2))) if q.group(1) else (int(q.group(4)), int(q.group(3)))
            return f"Q{k} {y}", [sum(calendar.monthrange(y, mo)[1] for mo in range(3 * k - 2, 3 * k + 1))]
        mos = month_days(src); many = len({MONTHS[x.group(1).lower()[:3]] for x in re.finditer(rf"\b({MON})\b", src, re.I) if x.group(1) != "may"}) > 1
        if len(mos) == 1 and not many: return mos[0][0], [mos[0][1]]
        iso = re.fullmatch(r"\s*(\d{4})-(\d{2})\s*", src)
        if iso and 1 <= int(iso.group(2)) <= 12:
            y, mo = int(iso.group(1)), int(iso.group(2)); return f"{calendar.month_name[mo]} {y}", [calendar.monthrange(y, mo)[1]]
        if m and not re.search(r"(?i)within\s*$", src[:m.start()]): n = int(m.group(1)); return f"{n} days", [n]
        named = {m3.group(1).lower() for m3 in re.finditer(r"(?i)\b(january|february|march|april|june|july|august|september|october|november|december)\b|\b(?:in|during|for|throughout) (may)\b", src) if m3.group(1)}
        if re.search(r"\b(?:in|during|for|throughout) May\b", src): named.add("may")
        if len(named) == 1 and not many:
            mo = MONTHS[named.pop()[:3]]; y = re.search(r"\b(20\d\d)\b", src)
            if y or mo != 2: return calendar.month_name[mo] + (f" {y.group(1)}" if y else ""), [calendar.monthrange(int(y.group(1)) if y else 2026, mo)[1]]
            return "February", [28, 29]
        for rx, lab, n in ((r"\b(?:24 hours|one day|per day|daily|yesterday)\b", "one day", [1]), (r"\b(?:week|weekly|7 days)\b", "one week", [7]),
                           (r"\b(?:quarter|quarterly)\b", "one quarter", [90, 91, 92]), (r"\b(?:month|monthly)\b", "one month", [28, 29, 30, 31]),
                           (r"\b(?:year|yearly|annual|annually|annum)\b", "one year", [365, 366])):
            if re.search("(?i)" + rx, src): return lab, n
    return None, []

def stamps(t):
    """Clock times with dates, resolved to minutes (UTC where a zone is given)."""
    year = next((int(m.group(0)) for m in re.finditer(r"\b20\d\d\b", t)), None)
    ms_ = list(STAMP_RE.finditer(t)); zs = {m.group("z").lower() for m in ms_ if m.group("z")}
    out, cur, prev, zone, synthetic = [], None, None, (next(iter(zs)) if len(zs) == 1 else None), True
    for m in ms_:
        c = m.group("c").lower().replace(" ", "")
        if c == "noon": h, mi = 12, 0
        elif c == "midnight": h, mi = 0, 0
        else:
            ap = c[-2:] if c[-2:] in ("am", "pm") else ""
            p = re.split(r"[.:]", c[:-2] if ap else c); h, mi = int(p[0]), int(p[1]) if len(p) > 1 else 0
            if ap: h = h % 12 + (12 if ap == "pm" else 0)
        d = m.group("d1") or m.group("d2"); w = m.group("w1") or m.group("w2")
        if not (d or w or m.group("rel")):  # "On 14 November the site was down from 10:05"
            gap = t[prev["j"] if prev else 0:m.start()]; gap = gap[max(gap.rfind(". "), gap.rfind("; ")) + 1:]
            loose = list(re.finditer(rf"(?i)\bon (?:({SHORT_DATE})|({WD})\b)", gap))
            if loose: d, w = loose[-1].group(1), loose[-1].group(2)
        explicit = bool(d or w)
        if d:
            full = d if re.search(r"\d{4}", d) else f"{d} {year or 2026}"
            day = parse_date(full)
            if not day: continue
            cur, synthetic = day, not (re.search(r"\d{4}", d) or year)
        elif w:
            k = next(i for i, x in enumerate(DAYS) if x.startswith(w.lower()[:3]))
            base = cur or dt.date(2026, 1, 5)
            cur = base + dt.timedelta((k - base.weekday()) % 7)
        elif m.group("rel") and "same" not in m.group("rel").lower() and cur is not None: cur += dt.timedelta(1); explicit = True
        elif m.group("rel") and cur is None: cur = dt.date(2026, 1, 6); explicit = True
        elif cur is None: cur = dt.date(2026, 1, 5)
        z = (m.group("z") or "").lower()
        if z: zone = z
        val = dt.datetime.combine(cur, dt.time(h, mi))
        rolled = False
        if prev is not None and not explicit and val < prev["local"] - dt.timedelta(hours=3) and not (z and prev["z"] and z != prev["z"]):
            val += dt.timedelta(1); cur = val.date(); rolled = True
        rec = dict(i=m.start(), j=m.end(), local=val, z=z or zone or "", utc=val - dt.timedelta(minutes=TZ.get(z or zone or "", 0)),
                   dated=bool(d) and not synthetic, weekday=bool(w), rolled=rolled, explicit=explicit, text=m.group(0).strip())
        out.append(rec); prev = rec
    # "14:00 to 14:25 and 14:10 to 14:50, on 6 November": the date also covers the earlier times
    k = next((n for n, x in enumerate(out) if x["explicit"]), 0)
    for n in range(k - 1, -1, -1):
        x = out[n]
        if re.search(r"[.;!?] ", t[x["j"]:out[k]["i"]]): break
        moved = dt.datetime.combine(out[n + 1]["local"].date(), x["local"].time())
        if moved > out[n + 1]["local"] + dt.timedelta(hours=3): moved -= dt.timedelta(1)
        x["utc"] += moved - x["local"]; x["local"] = moved; x["dated"], x["weekday"] = out[k]["dated"], out[k]["weekday"]
    return out

def biz_hours(t):
    """(open minute, close minute, weekdays) if the text defines support or business hours."""
    m = re.search(rf"(?i)(?:business|support|working|service|office|cover(?:age)?)\s+hours?\b[^.;]{{0,45}}?({CLOCK})\s*(?:-|to|until|and)\s*({CLOCK})([^.;]{{0,45}})", t)
    if not m: m = re.search(rf"(?i)({CLOCK})\s*(?:-|to|until)\s*({CLOCK})(,?\s*(?:on )?(?:weekdays|every day|daily|mon(?:day)?\s*(?:-|to)\s*(?:fri|sat|sun)\w*))", t)
    if not m: return None
    def mins(c):
        s = stamps(c)[0]["local"]; return s.hour * 60 + s.minute
    a, b = mins(m.group(1)), mins(m.group(2)); ctx = m.group(0).lower()
    days = range(7) if re.search(r"every day|seven days|7 days|daily|monday to sunday|mon-sun", ctx) else (range(6) if re.search(r"(?:to|-)\s*sat", ctx) else range(5))
    return (a, b, set(days), m.start(), m.end()) if b > a else None

def biz_minutes(a, b, bh):
    tot, d = 0.0, a.date()
    while d <= b.date():
        if d.weekday() in bh[2]:
            o = dt.datetime.combine(d, dt.time()) + dt.timedelta(minutes=bh[0]); c = o + dt.timedelta(minutes=bh[1] - bh[0])
            tot += max(0.0, (min(b, c) - max(a, o)).total_seconds() / 60)
        d += dt.timedelta(1)
    return tot

OPEN = r"wrote|placed|call(?: \w+)? (?:came|at)|went out|lost(?: (?:power|supply|service))?|cut (?:off|out)|emailed|phoned|rang|called|contacted|opened|open|raised|reported|logged|submitted|received|created|began|started|start(?:ed)? at|went down|failed|lodged|ticket (?:at|came)|triggered|detected|begins?"
EVENT = [("open", OPEN), ("response", r"acknowledg\w+|respon\w+|repl(?:y|ied)|answered|picked up|arrived|attended|told|notified|informed"),
         ("resolution", r"resol\w+|restor\w+|reconnected|fixed|closed|ended|recovered|came back|back (?:up|online)|repaired|cleared")]

def parse_events(t, sents, bh):
    """Split clock times into outage windows, maintenance windows and ticket timelines."""
    windows, tickets, used = [], [], set()
    st = [x for x in stamps(t) if not (bh and bh[3] <= x["i"] < bh[4])]
    for a, b in zip(st, st[1:]):
        gap = t[a["j"]:b["i"]]
        if re.fullmatch(r"(?i)\s*(?:-|to|until|till|through|and)\s*(?:on\s*)?", gap) and (not re.search("and", gap, re.I) or re.search(r"(?i)between\s*$", t[max(0, a["i"] - 14):a["i"]])) and a["i"] not in used:
            s0, s = next((p, x) for p, x in sents if p <= a["i"] < p + len(x))
            k = kind_of(s, a["i"] - s0, b["j"] - s0) or "downtime"
            if re.match(r"(?i)[^.;,]{0,25}\bfor (?:[\w-]+ ){0,3}maintenance", s[b["j"] - s0:]): k = "maintenance"
            windows.append((k, a, b)); used |= {a["i"], b["i"]}
    cur = None
    for x in st:
        if x["i"] in used: continue
        s0, s = next((p, y) for p, y in sents if p <= x["i"] < p + len(y))
        i, j = x["i"] - s0, x["j"] - s0; best = None
        a, b = clause_bounds(s, i, j)
        for k, rx in EVENT:
            for m in re.finditer(rf"(?i)\b(?:{rx})\b", s):
                d = (i - m.end()) if m.end() <= i else (m.start() - j + 12 if m.start() >= j else 0)
                if not (a <= m.start() < b): d += 40
                if best is None or d < best[0]: best = (d, k)
        if not best: continue
        if best[1] == "open" or cur is None:
            cur = dict(open=None, outage=bool(re.search(r"(?i)outage|went down|down\b|offline|unavailable", s)), sev=sev_of(s, i, j)); tickets.append(cur)
        cur.setdefault(best[1], None)
        if cur.get(best[1]) is None: cur[best[1]] = x
        cur["sev"] = cur["sev"] or sev_of(s, i, j)
    return windows, tickets

def merge(ws):
    out = []
    for a, b in sorted(ws):
        if out and a <= out[-1][1]: out[-1][1] = max(out[-1][1], b)
        else: out.append([a, b])
    return out

def span(ws): return sum((b - a).total_seconds() / 60 for a, b in merge(ws))

def service_name(t, given):
    if given and len(given) <= 80: return given.strip()
    m = re.search(r"\b((?:[A-Z][\w&.-]*|[A-Z]{2,})(?:\s+(?:[A-Z][\w&-]*|API|CRM))*)(?:'s)?\s+(?:guarantees?|promis\w+|commits?|offers?|must|shall|was (?:down|unavailable)|had|has|sla|SLA)\b", t)
    if m and m.group(1).lower() not in ("the", "our", "a", "an", "we", "it", "this", "sla", "p1", "p2", "support", "provider", "contract", "vendor"):
        return re.sub(r"^(?:The|Our|A|An)\s+", "", m.group(1))
    m = re.search(r"(?i)\b(?:our|the|a|an)\s+((?:[\w-]+\s){0,2}?(?:api|service|platform|portal|website|gateway|system|network|provider|link|host|cloud|database|app))\b", t)
    return m.group(1) if m else "the service"

# ------------------------------------------------------------------------------ main
EXIT = re.compile(r"(?i)\bterminat\w*|\b(?:exit|end|leave|cancel|quit) (?:the |this |our |its )?(?:contract|agreement|service)|walk away|\b(?:may|can|could) (?:leave|cancel|exit)\b")
EXIT_LEN = re.compile(r"(?i)\b((?:longer than|more than|exceed(?:s|ing)?|over|beyond|past|at least|after|lasts?(?: for)?|(?:outage|downtime|disruption|interruption) of|for)\s+(?:an? (?:outage|disruption|interruption) of\s+|a period of\s+)?)\d+(?:\.\d+)?(?:[ -](?:consecutive|continuous|straight))?[ -]?(?:hours?|hrs?|h|days?|weeks?|minutes?|mins?)\b(?: or (?:more|longer))?")
WAS = re.compile(r"(?i)\b(?:was|were|had been|has been|lasted|ran|went|continued)\b[^,;]*$")

def without_exit_limits(t):
    """'May terminate if an outage lasts longer than 72 hours' states a limit, so its 72 hours must not be added to the measured downtime."""
    def fix(m):
        s = m.group(0)
        return EXIT_LEN.sub(lambda x: x.group(0) if WAS.search(s[:x.start()]) else x.group(1) + "the exit limit", s) if EXIT.search(s) else s
    return re.sub(r"(?:[^.;\n?!]|\.(?=\d))+", fix, t)

def check(question, service="", period_hint=""):
    t = without_exit_limits(normalise(str(question))); S = sentences(t); bh = biz_hours(t)
    checks, missing, notes = [], [], []
    svc = service_name(t, service); plabel, pdays = period(t, period_hint)

    # --- percentages: uptime targets, uptime measurements, share-of-tickets targets
    up_t, up_m, share_t, share_m, up_span = [], [], [], [], (0, 0)
    for s0, s in S:
        for m in PCT_RE.finditer(s):
            v = float(m.group(1)); pre, post = s[:m.start()], s[m.end():]
            if v > 100 or re.search(r"(?i)credit|refund|fee|penalt|discount", s[max(0, m.start() - 5):m.end() + 35]): continue
            if re.match(r"(?i)\s*on[ -]time\b|\s*(?:of\s+(?:all\s+|the\s+)?(?:[\w-]+\s+){0,3}?(?:tickets?|incidents?|calls?|requests?|orders?|deliver\w+|cases?|queries|chats?|them|faults?|jobs?|invoices?|claims?|applications?|parcels?|payments?|refunds?|alerts?|shipments?|messages?|emails?|repairs?|bookings?))\b", post):
                measured = PAST.search(pre) or re.search(r"(?i)\b(?:was|were|met|answered in fact|achieved)\b", post[:60]) and not re.search(r"(?i)\b(?:must|shall|should|to be)\b", post[:60])
                (share_m if measured else share_t).append((v, s, s0 + m.start())); continue
            if re.search(r"(?i)(?:unavailable|down|offline)\s+(?:for\s+)?(?:about )?$", pre) or re.match(r"(?i)\s*(?:of )?(?:downtime|unavailab)", post): up_m.append((round(100 - v, 6), None, s0 + m.start())); continue
            if v < 50: continue
            a, b = clause_bounds(s, m.start(), m.end()); near = s[max(a, m.start() - 60):m.start()]
            measured = re.search(r"(?i)\b(?:measured|actual\w*|achieved|recorded|observed|was|were|came in at|delivered|logged|averaged|hit|reached|reported|ran at|had|showed?|shows)\b", near) \
                or re.match(r"(?i)\s*(?:uptime |availability )?(?:was |were )?(?:actual(?:ly)?|measured|achieved|recorded|observed|delivered)", post)
            if re.search(r"(?i)\b(?:target|sla|guarantee[sd]?|commitment|promised|threshold|agreed|minimum|at least)\s*(?:\w+\s){0,3}$", near) or re.match(r"(?i)\s*(?:monthly |annual |quarterly )?(?:uptime |availability )?(?:sla|target|guarantee|commitment|threshold)", post): measured = None
            uptime_ctx = re.search(r"(?i)uptime|availab|sla|up\b|service level", s) or up_t or re.search(r"(?i)uptime|availab|\bsla\b|service level", t)
            if not uptime_ctx: continue
            mo = re.search(rf"(?i)\b({MON})\b", s[a:b]); (up_m if measured else up_t).append((v, mo and MONTHS[mo.group(1).lower()[:3]], s0 + m.start()))
    if len(up_t) == 2 and not up_m:  # "Uptime: 99.93%. SLA: 99.95%."
        plain = [x for x in up_t if re.search(r"(?i)\b(?:uptime|availability)\s*(?:is|:|=)?\s*$", t[:x[2]]) and not PROMISE.search(next(y for p, y in S if p <= x[2] < p + len(y)))]
        if len(plain) == 1: up_t.remove(plain[0]); up_m.append(plain[0])
    m = re.search(r"(?i)\b(?:up|available|online|operational|reachable)\s+(?:for\s+)?(\d[\d,]*(?:\.\d+)?)\s*(hours?|minutes?)?\s*(?:out )?of (?:the |a |a possible |its )?(\d[\d,]*(?:\.\d+)?)\s*(hours?|minutes?)", t)
    if m and not up_m:
        a, b = (float(m.group(i).replace(",", "")) for i in (1, 3)); ua, ub = (m.group(2) or m.group(4))[0].lower(), m.group(4)[0].lower()
        if b and a * UNIT[ua] <= b * UNIT[ub]: up_m.append((round(100 * a * UNIT[ua] / (b * UNIT[ub]), 6), None, m.start())); up_span = m.span()
    # "99.95% in January and 99.80% in February" after one measured value are measured too
    if up_m:
        first = up_m[0][2]; sent_end = next(p + len(x) for p, x in S if p <= first < p + len(x))
        for x in [x for x in up_t if first < x[2] < sent_end and not re.search(r"(?i)(?:target|sla|against|versus|vs\.?|guarantee[sd]?|commitment|promised|required|below|above|than)[\w ]{0,20}$", t[:x[2]])]: up_t.remove(x); up_m.append(x)
        up_m.sort(key=lambda x: x[2])
    monthly = bool(re.search(r"(?i)\b(?:monthly|per month|each month|every month|calendar month|a month)\b", t))

    # --- durations: limits and measurements by kind
    limits, facts = [], []
    last_sev = None
    for s0, s in S:
        for i, j, v, u, biz in durations(s):
            if bh and bh[3] <= s0 + i < bh[4]: continue
            post, pre = s[j:], s[:i]
            if up_span[0] <= s0 + i < up_span[1] or re.match(r"(?i)\s*(?:ahead|before|in advance|(?:of |prior )?notice|beforehand|earlier)\b", post): continue
            if u in "dw" and (re.match(r"(?i)[ -]*(?:calendar |billing |measurement )?(?:month|period|window|cycle|quarter|year)\b|\)", post) or re.search(r"(?i)(?:last|past|previous|over|has|had|with|\()\s*(?:the |a )?$", pre)): continue
            if re.search(r"(?i)\b(?:every|each|per|24x|24/)\s*$", pre): continue
            pq = [m for m in re.finditer(r"(?i)\bp(50|90|95|99(?:\.9)?)\b|\b(50|90|95|99)(?:th)?[ -]percentile|\b(median)\b|\b(average|mean)\b", s)]
            lat = u == "ms" or (u == "s" and re.search(r"(?i)latency|response time|page load|percentile|\bp9\d\b", s))
            k = "latency" if lat else kind_of(s, i, j)
            a, b = clause_bounds(s, i, j)
            if not lat and re.search(r"(?i)within\s*(?:an?|the)?\s*$", pre): k = kind_of(s[a:i], i - a, i - a, ("response", "resolution", "turnaround")) or k
            if k == "downtime" and re.match(r"(?i)[^.;,]{0,25}\bfor (?:[\w-]+ ){0,3}maintenance", post): k = "maintenance"
            passed = re.search(r"(?i)\b(?:was|were|got|had been|been)\s+(?:\w+\s){0,2}(?:with)?in\s*$", pre) and not re.search(r"(?i)\b(?:must|shall|should|will|to) (?:be|have been)\s+(?:\w+\s){0,2}(?:with)?in\s*$", pre)
            is_limit = bool(LIMIT_PRE.search(pre) or LIMIT_POST.match(post)) and not passed
            if not is_limit and PROMISE.search(s[a:i]) and not PAST.search(s[a:i]): is_limit = True
            if not is_limit and k in ("response", "resolution", "latency") and re.search(r"(?i)\b(?:targets?|slas?|limits?|commitments?|terms?|agreement|contract)\b", s) and not s.rstrip().endswith("?") \
                    and not re.search(r"(?i)\b(?:was|were|took|lasted|got|had|came|actual|measured|observed)\b", s): is_limit = True
            if is_limit and s.rstrip().endswith("?") and re.search(r"(?i)\b(?:allow|permit|cover|survive)s?\s*$", pre) and PCT_RE.search(pre): is_limit = False
            if not is_limit and re.match(r"(?i)\s*to (?:respond|reply|answer|acknowledge|resolve|fix|restore|repair|close)\b", post) and not re.search(r"(?i)\b(?:took|taken|needed|spent|was|were)\s+(?:\w+\s)?$", pre): is_limit = True
            if is_limit and not LIMIT_PRE.search(pre) and re.match(r"(?i)\s*(?:outage|interruption|disruption|blackout|of downtime (?:was|were|occurred))", post): is_limit = False
            if not is_limit and k in ("response", "resolution") and re.match(r"(?i)\s*(?:response|resolution|restoration|repair|fix)\s*(?:[.,;)]|and\b|for\b|$)", post) and not PAST.search(pre): is_limit = True
            if re.search(r"(?i)\b(?:over|above|beyond|past|missed (?:it |the \w+ )?by|late by|exceed\w* (?:\w+ ){0,3}by)\s*$", pre): continue
            sev = sev_of(s, i, j)
            if not is_limit: sev = sev or last_sev; last_sev = sev or last_sev
            q = None
            if k == "latency":
                if pq:
                    c = [m for m in pq if m.end() <= i]; g = (c[-1] if c else pq[0]).groups(); q = "p" + (g[0] or g[1]) if (g[0] or g[1]) else ("p50" if g[2] else "average")
                    after = re.match(r"(?i)[\w ]{0,20}?\b(?:at|for|in) (?:the )?(?:p(50|90|95|99)\b|(50|90|95|99)th\b)", post)
                    if after: q = "p" + (after.group(1) or after.group(2))
            if k is None and is_limit: continue
            if k == "downtime" and not is_limit and re.match(r"(?i)[^.;,]{0,40}\b(?:our own|caused by (?:us|you|our|the customer)|customer[- ]caused|force majeure)", post): k = "maintenance"
            n = re.search(r"(?i)\b(\d+) (?:separate |unplanned )?(?:outages?|incidents?|interruptions?|times?)\s+(?:of|lasting|for|each)\s*$", pre)
            mult = int(n.group(1)) if n and re.match(r"(?i)\s*each|\s*apiece", post) else 1
            mo = re.search(rf"(?i)\b({MON})\b", s[a:b]) or ([None] + list(re.finditer(rf"(?i)\b({MON})\b", pre)))[-1]
            rec = dict(kind=k, v=v, biz=biz, sev=sev, q=q, pos=s0 + i, end=s0 + j, s=s, n=mult, mo=mo and MONTHS[mo.group(1).lower()[:3]], total=bool(re.search(r"(?i)\b(?:total(?:led|ling)?(?: of)?|in all|altogether|combined|overall)\s*(?:\w+\s){0,2}$", pre) or re.match(r"(?i)\s*(?:of (?:downtime|outage)s? )?(?:in total|altogether|combined|overall)", post)),
                       sub=bool(re.search(r"(?i)(?:of which|including|of those|of that|of it)[^.;]*$", pre) or re.match(r"(?i)\s*of (?:which|that|those|it|this)\b", post)), biz_txt=t[s0 + i:s0 + j])
            (limits if is_limit else facts).append(rec)
    # a duration with no subject word takes the only subject the SLA has
    subj = {l["kind"] for l in limits if l["kind"] != "latency"} | ({"downtime"} if up_t else set())
    for f in facts:
        if f["kind"] is None and len(subj) == 1: f["kind"] = next(iter(subj))
        elif f["kind"] is None: notes.append(f"Not used, because it is unclear what it measures: {f['biz_txt']}.")
    windows, tickets = parse_events(t, S, bh)

    # --- maintenance and pauses
    excl_term = re.search(r"(?i)(?:maintenance|planned|scheduled)[^.;]{0,60}(?:exclud\w+|not count\w*|does(?:n't| not) count|exempt|carved out)|(?:exclud\w+|not counting|except|other than|exempt\w*)[^.;]{0,50}(?:maintenance|planned|scheduled)", t)
    incl_term = re.search(r"(?i)(?:maintenance|planned|scheduled)[^.;]{0,60}(?:is included|(?<!not )(?<!n't )counts? (?:as|towards?)|also counts?|not excluded|not exempt|no exclusion)|no exclusions?|including (?:planned|scheduled)? ?maintenance", t)
    maint_w = [(a["utc"], b["utc"]) for k, a, b in windows if k == "maintenance"]
    down_w = [(a["utc"], b["utc"]) for k, a, b in windows if k in ("downtime", "resolution", "response")]
    for tk in tickets:
        if tk["outage"] and tk.get("open") and tk.get("resolution"): down_w.append((tk["open"]["utc"], tk["resolution"]["utc"]))
    maint_f = [f for f in facts if f["kind"] == "maintenance"]
    down_f = [f for f in facts if f["kind"] == "downtime"]
    tot = [f for f in down_f if f["total"]]
    if tot and len(down_f) > 1: down_f = tot[:1]
    if down_w and down_f:  # "from 02:00 to 03:10 (70 minutes)" states one outage twice
        w = span(down_w); down_f = [f for f in down_f if abs(f["v"] - w) > 1 and not any(abs(f["v"] - (b - a).total_seconds() / 60) < 1 for a, b in down_w)]
    have_down = bool(down_w or down_f)
    zero_down = not have_down and re.search(r"(?i)\b(?:no|zero|without(?: any)?) (?:unplanned )?(?:downtime|outages?)\b", t)

    if any(b <= a for a, b in down_w + maint_w):
        missing.append("consistent outage times (one ends before it starts)"); down_w = [x for x in down_w if x[1] > x[0]]; maint_w = [x for x in maint_w if x[1] > x[0]]
    own = re.search(r"(?i)\b(?:our own|caused by (?:us|you|our|the customer)|customer[- ]caused|misconfigur\w+|force majeure)\b", t)
    what = "time caused by the customer or an outside event" if own and not re.search(r"(?i)maintenance", t) else "maintenance"
    if own and re.search(r"(?i)exclud\w+|not count|exempt", t): excl_term = excl_term or own
    small = re.search(r"(?i)(?:shorter|less|under|briefer|below)(?: than)?\s+(\d+(?:\.\d+)?)[ -](second|minute|hour)s?[^.;]{0,30}(?:not count\w*|exclud\w+|ignored|disregarded)", t)
    if small:
        lim_small = float(small.group(1)) * UNIT[small.group(2)[0].lower()]
        down_f = [f for f in down_f if not small.start() <= f["pos"] < small.end()]; n0 = len(down_f)
        down_f = [f for f in down_f if f["v"] >= lim_small]; down_w = [x for x in merge(down_w) if span([x]) >= lim_small]
        notes.append(f"Outages shorter than {fmt(lim_small)} were left out, as the terms say ({n0 - len(down_f)} left out).")
        limits = [l for l in limits if not small.start() <= l["pos"] < small.end()]
        if not (down_f or down_w): zero_down = True
        have_down = bool(down_w or down_f)
    if have_down and re.search(r"(?i)\bdegrad\w+|\bslow(?:er|ly|ness)?\b|\bpartial(?:ly)?\b|\bintermittent\w*", " ".join(f["s"] for f in down_f)) and up_t:
        missing.append("whether slow, partial or degraded service counts as downtime under the SLA"); have_down = zero_down = False; down_f, down_w, degraded = [], [], True
    else: degraded = False
    if bh and up_t and (have_down or down_w) and not any(l["biz"] for l in limits):
        missing.append("how much of the downtime fell in the covered hours, because this SLA does not run around the clock"); degraded = True
    if len({x[0] for x in up_t}) > 1:  # different targets for different services
        lab = [(x, re.match(r"(?i)[^.;,]{0,30}?\bfor (?:the |our |its |your )?([\w -]+?)(?=\s+and\b|\s+but\b|[.,;?]|$)", re.sub(r"^\d[\d.]*\s?(?:%|per ?cent)", "", t[x[2]:]))) for x in up_t]
        last = max(x[2] for x in up_t); rest = t[last:]; rest = rest[rest.find(". ") + 1:] if ". " in rest else ""
        hit = [x for x, m in lab if m and re.search(r"(?i)\b" + re.escape(m.group(1).split()[-1]) + r"\b", rest)]
        if len(hit) == 1: up_t = hit; notes.append(f"The {pct(hit[0][0])} target was used, because it is the one that names this service.")
        else: missing.append("which uptime target applies (" + " or ".join(pct(v) for v in sorted({x[0] for x in up_t})) + ")"); degraded = True; up_t = []
    if len(up_m) > 1 and up_t and len({x[1] for x in up_m}) < len(up_m) and len({x[0] >= up_t[0][0] for x in up_m}) > 1 \
            and not re.search(r"(?i)\b(?:first|second|third|week (?:one|two|three|four|\d)|month (?:one|two|\d)|last (?:week|month)|this (?:week|month)|q[1-4])\b", t):
        missing.append("which uptime measurement the SLA relies on (" + " and ".join(pct(x[0]) for x in up_m) + " are both given)"); degraded = True

    # --- uptime
    if degraded: pass
    elif up_t or [l for l in limits if l["kind"] == "downtime"]:
        cap = next((l for l in limits if l["kind"] == "downtime"), None)
        target = up_t[0][0] if up_t else None
        if up_m and target is not None:
            for v, mo, _ in up_m:
                lab = calendar.month_name[mo] if mo and len(up_m) > 1 else (plabel or "the period")
                checks.append(dict(metric="uptime", period=lab, target_pct=target, measured_pct=v, met=v >= target - 1e-12,
                                   working=f"Uptime for {lab}: measured {pct(v)} against {pct(target)}, {'met' if v >= target else 'missed'} by {pct(abs(round(v - target, 6)))[:-1]} percentage points."))
            if len(up_m) > 1 and monthly: notes.append("The target is monthly, so each month is tested on its own and months are not averaged.")
        elif have_down or zero_down:
            groups = [(plabel, pdays, down_f)]
            mos = {f["mo"] for f in down_f}
            if monthly and len(mos) > 1 and None not in mos and not down_w:
                y = re.search(r"\b20\d\d\b", t)
                groups = [(calendar.month_name[m] + (f" {y.group(0)}" if y else ""), ([calendar.monthrange(int(y.group(0)), m)[1]] if y else ([28, 29] if m == 2 else [calendar.monthrange(2026, m)[1]])), [f for f in down_f if f["mo"] == m]) for m in sorted(mos)]
                notes.append("The target is monthly, so each month is tested on its own and downtime is not averaged across months.")
            for lab, days, fs in groups:
                gross = sum(f["v"] * f["n"] for f in fs) + span(down_w)
                bits = [fmt(f["v"]) + (f" x {f['n']}" if f["n"] > 1 else "") for f in fs] + [f"{fmt((b - a).total_seconds() / 60)} ({a:%H:%M}-{b:%H:%M})" for a, b in merge(down_w)]
                if len(merge(down_w)) < len(down_w): notes.append("Overlapping outage times were counted once.")
                inside = sum(f["v"] * f["n"] for f in maint_f if f["sub"])
                if maint_w and down_w:
                    inside += sum(max(0.0, (min(b, d) - max(a, c)).total_seconds() / 60) for a, b in merge(down_w) for c, d in merge(maint_w))
                alone = sum(f["v"] * f["n"] for f in maint_f if not f["sub"]) + (span(maint_w) - (inside if down_w else 0) if maint_w else 0)
                net, how = gross, " + ".join(bits) if len(bits) > 1 else ""
                if incl_term and (inside or alone):
                    net = gross + alone; how = f"{fmt(gross)} of outage plus {fmt(alone)} of {what}, which the terms count" if alone else how
                elif excl_term and inside:
                    net = max(0.0, gross - inside); how = f"{fmt(gross)} down less {fmt(inside)} of excluded time"
                elif excl_term and alone: how = (how + "; " if how else "") + f"{fmt(alone)} of excluded time is left out"
                elif inside or alone:
                    lo, hi = gross - inside, gross + alone
                    verdicts = {(100 * (1 - x / (d * 1440)) >= target) for x in (lo, hi) for d in days} if target is not None and days else set()
                    if len(verdicts) == 1:
                        net = gross - inside; notes.append(f"The terms do not say whether {what} counts. The result is the same either way ({fmt(lo)} or {fmt(hi)} of downtime).")
                    else:
                        missing.append(f"whether {what} counts as downtime (it is {fmt(lo)} if excluded and {fmt(hi)} if included, and that changes the result)"); continue
                lab = lab or "the period"
                if cap and target is None:
                    checks.append(dict(metric="downtime", period=lab, limit_minutes=cap["v"], measured_minutes=round(net, 4), met=net <= cap["v"] + 1e-9,
                                       working=f"Downtime for {lab}: {fmt(net)}{' (' + how + ')' if how else ''} against a limit of {fmt(cap['v'])}, {fmt(abs(cap['v'] - net))} {'to spare' if net <= cap['v'] else 'over'}.")); continue
                if not days:
                    missing.append(f"the measurement period ({fmt(net)} of downtime needs a period such as a month or a quarter to become a percentage)"); continue
                if net > days[-1] * 1440: missing.append(f"consistent figures ({fmt(net)} of downtime is longer than the period)"); continue
                res = [(d, 100 * (1 - net / (d * 1440)), (1 - target / 100) * d * 1440) for d in days]
                met = {r[1] >= target - 1e-9 for r in res}
                if len(met) > 1:
                    missing.append(f"the exact length of the period (at {days[0]} days the limit is {fmt(res[0][2])}, at {days[-1]} days it is {fmt(res[-1][2])}, and {fmt(net)} of downtime falls between them)"); continue
                r = res[days.index(30)] if 30 in days else res[0]; ok = met.pop()
                if len(days) > 1: notes.append(f"The exact length of the period is not given. {r[0]} days is used for the figures, and the result is the same for {days[0]} to {days[-1]} days.")
                checks.append(dict(metric="uptime", period=lab, days=r[0], target_pct=target, measured_pct=round(r[1], 6), downtime_minutes=round(net, 4), allowed_minutes=round(r[2], 4), met=ok,
                                   working=f"Uptime for {lab} ({r[0]} days = {r[0] * 1440:,} minutes): {fmt(net)} down{' (' + how + ')' if how else ''} gives {pct(r[1])} against {pct(target)}. The limit is {fmt(r[2])} of downtime, so it is {fmt(abs(r[2] - net))} {'inside' if ok else 'over'}."))
        else:
            allow = f"; {pct(target)} over {plabel} allows {fmt((1 - target / 100) * pdays[0] * 1440)}" + (f" to {fmt((1 - target / 100) * pdays[-1] * 1440)}" if len(pdays) > 1 else "") + " of downtime" if target is not None and pdays else ""
            missing.append(f"the measured uptime or the minutes of downtime{allow}")
    elif up_m or (have_down and not [l for l in limits if l["kind"] in ("response", "resolution", "turnaround")]): missing.append("the uptime target in the SLA")

    # --- response and resolution times
    pause = sum(f["v"] for f in facts if f["kind"] == "pause")
    pause_ok = re.search(r"(?i)clock (?:is |was )?(?:paus|stop)|paus\w+ (?:while|when|during)|(?:exclud\w+|not count\w*|does(?:n't| not) count)[^.;]{0,50}(?:wait|customer|hold)|(?:wait|customer|hold)[^.;]{0,50}(?:exclud\w+|not count\w*|does(?:n't| not) count)", t)
    share_ctx = share_t
    for k in ("response", "resolution", "turnaround"):
        lim = [l for l in limits if l["kind"] == k]
        if not lim: continue
        if share_ctx and any(l["s"] in [x[1] for x in share_ctx] for l in lim): continue
        meas = [(f["v"], f["sev"], f["biz"], None) for f in facts if f["kind"] == k and not f["biz_txt"] == ""]
        for tk in tickets:
            if tk.get("open") and tk.get(k): meas.append((None, tk["sev"], False, (tk["open"], tk[k])))
        if k == "resolution" and not meas and any(l["sev"] is None for l in lim):
            meas = [(f["v"], f["sev"], False, None) for f in down_f if not f["total"]] + [((b - a).total_seconds() / 60, None, False, None) for a, b in merge(down_w)]
            if meas: notes.append("The outage length was used as the time to restore service.")
        if not meas:
            missing.append(f"the actual {k} time (or the times it was reported and {'answered' if k == 'response' else 'completed' if k == 'turnaround' else 'resolved'})"); continue
        avg = next((f for f in facts if f["kind"] == k and re.search(r"(?i)\b(?:average|mean|median|typical\w*)\b", f["s"])), None)
        if avg and not re.search(r"(?i)\b(?:average|mean|median)\b", lim[0]["s"]):
            missing.append(f"the {k} time of each ticket (an average of {fmt(avg['v'])} does not show that every one was inside the target)"); continue
        for v, sev, vb, pair in meas:
            c = [l for l in lim if l["sev"] == sev and sev] or [l for l in lim if l["sev"] is None]
            if not c and len(lim) == 1 and sev is None: c = lim
            if not c:
                missing.append(f"the severity of the incident, because the {k} target depends on it" if sev is None else f"a {k} target for {sev}"); continue
            L = c[0]; T = L["v"]; how = ""; name = KIND_NAME[k] + (f" ({sev})" if sev else "")
            use_biz = L["biz"]
            if use_biz and L["biz_txt"].lower().rstrip("s").endswith("day"):
                if not bh: missing.append(f"the business hours that a {L['biz_txt']} target is measured in"); continue
                T = T / 1440 * (bh[1] - bh[0])
            if pair:
                a, b = pair
                if a["z"] != b["z"] and (a["z"] and b["z"]): how = f"{a['text']} to {b['text']}, compared in UTC"
                else: how = f"{a['text']} to {b['text']}"
                v = (b["utc"] - a["utc"]).total_seconds() / 60
                if v < 0: missing.append(f"consistent times ({a['text']} is after {b['text']})"); continue
                if b["rolled"]: notes.append(f"{b['text']} is earlier than {a['text']} on the clock, so it was read as the next day.")
                if use_biz:
                    if not bh: missing.append("the business hours the target is measured in"); continue
                    if not (a["dated"] or a["weekday"]) and v > 0 and a["local"].date() != b["local"].date(): missing.append("the days of the week, because weekends do not count"); continue
                    v = biz_minutes(a["local"], b["local"] if a["z"] == b["z"] else a["local"] + dt.timedelta(minutes=v), bh); how += ", business hours only"
            elif use_biz and not vb:
                if v > T: missing.append(f"whether the {fmt(v)} was business hours or elapsed time"); continue
                notes.append(f"The {k} time is not marked as business hours, but it is inside the target even as elapsed time.")
            if pause and k == "resolution":
                if pause_ok: v -= pause; how = (how + ", " if how else "") + f"less {fmt(pause)} waiting on the customer"
                elif (v <= T) != (v - pause <= T): missing.append(f"whether the clock stops while waiting on the customer ({fmt(v)} if it does not, {fmt(v - pause)} if it does)"); continue
                else: notes.append("The terms do not say whether waiting time counts. The result is the same either way.")
            ok = v <= T + 1e-9; bz = " business time" if use_biz else ""
            checks.append(dict(metric=k, severity=sev, limit_minutes=round(T, 4), measured_minutes=round(v, 4), met=ok,
                               working=f"{name}: {fmt(v)}{bz}{' (' + how + ')' if how else ''} against {fmt(T)}{bz}, {('exactly on the limit' if abs(v - T) < 1e-9 else fmt(abs(T - v)) + (' inside' if ok else ' over'))}."))

    # --- latency
    lim = [l for l in limits if l["kind"] == "latency"]; mea = [f for f in facts if f["kind"] == "latency"]
    for L in lim:
        c = [f for f in mea if f["q"] == L["q"]] or ([f for f in mea if f["q"] is None or L["q"] is None])
        if not c:
            missing.append(f"the measured {L['q'] or 'latency'} figure" + (f" ({', '.join(sorted({f['q'] for f in mea if f['q']}))} does not prove {L['q']})" if mea else "")); continue
        for f in c:
            ok = f["v"] <= L["v"] + 1e-12
            checks.append(dict(metric="latency", percentile=L["q"], limit_ms=round(L["v"] * 60000, 4), measured_ms=round(f["v"] * 60000, 4), met=ok,
                               working=f"{(L['q'] + ' latency') if L['q'] else 'Latency'}: {ms(f['v'])} against {ms(L['v'])}, " + ("exactly on the limit." if abs(f["v"] - L["v"]) < 1e-12 else f"{ms(abs(L['v'] - f['v']))} {'inside' if ok else 'over'}.")))

    # --- share of tickets within a time
    for v, s, pos in share_t:
        rest = t.replace(s, " ") if len(S) > 1 else t[pos + 4:]
        k = "response" if re.search(r"(?i)respon|acknowledg|answer", s) else "resolution" if re.search(r"(?i)resol|fix|clos", s) else "on time"
        got = None
        OBJ = r"(?:[\w-]+\s+){0,3}?(?:tickets?|incidents?|calls?|requests?|orders?|deliver\w+|cases?|queries|chats?|faults?|jobs?|invoices?|claims?|applications?|parcels?|payments?|refunds?|alerts?|shipments?|messages?|emails?|repairs?|bookings?)"
        m = re.search(rf"(?i)\b(\d[\d,]*) (?:out )?of (?:the |all |its )?(\d[\d,]*)\b([^.;]*)", rest)
        n = re.search(rf"(?i)\b(\d[\d,]*) {OBJ}\b", rest)
        BAD = r"(?i)\b(?:late|miss\w*|breach\w*|fail\w*|over|exceed\w*|outside|longer|not)\b"
        if m:
            a, b = (int(x.replace(",", "")) for x in m.groups()[:2])
            got = (b - a if re.search(BAD, m.group(3)) else a, b)
        elif n:
            b = int(n.group(1).replace(",", "")); r2 = rest[n.end():]
            x = re.search(r"(?i)\b(\d[\d,]*)\b(?![.:]?\d)(?!\s*-?(?:minute|hour|day|min|%))([^.;,]*)", r2)
            if x:
                a = int(x.group(1).replace(",", ""))
                if a <= b: got = (b - a if re.search(BAD, x.group(2)) else a, b)
        if got and got[1]:
            p = 100 * got[0] / got[1]; ok = p >= v - 1e-9
            import math
            need = math.ceil(v / 100 * got[1] - 1e-9)
            checks.append(dict(metric=f"{k} share", target_pct=v, measured_pct=round(p, 4), met=ok, working=f"Share {k if k == 'on time' else 'inside the ' + k + ' limit'}: {got[0]:,} of {got[1]:,} is {pct(round(p, 4))} against {pct(v)}. At least {need:,} were needed, so it is {abs(got[0] - need):,} {'above' if ok else 'short'}."))
        elif share_m:
            p = share_m[0][0]; checks.append(dict(metric=f"{k} share", target_pct=v, measured_pct=p, met=p >= v, working=f"Share {'on time' if k == 'on time' else 'inside the ' + k + ' limit'}: {pct(p)} against {pct(v)}."))
        else: missing.append(f"how many were {'on time' if k == 'on time' else 'inside the ' + k + ' limit'} and how many there were in total")

    # --- verdict: one proven breach decides it; a pass needs every check
    if not checks and not missing:
        missing.append("a stated target (such as 99.9% uptime or a 4-hour resolution time)" if not (up_t or limits) else "the measured result")
        if not facts and not up_m and not windows and not tickets: missing.append("what was measured (downtime, response time or resolution time)")
    missing, notes = list(dict.fromkeys(missing)), list(dict.fromkeys(notes))
    bad = [c for c in checks if not c["met"]]
    if bad: verdict, ok = "Breached", False
    elif missing: verdict, ok = "Cannot decide", None
    else: verdict, ok = "Compliant", True
    up = [c for c in checks if c["metric"] == "uptime"]; worst = min(up, key=lambda c: c["measured_pct"] - c["target_pct"]) if up else None
    lead = {"Breached": "The SLA was not met.", "Compliant": "The SLA was met.", "Cannot decide": "This cannot be decided from what was given."}[verdict]
    body = " ".join(c["working"] for c in (bad + [c for c in checks if c["met"]]))
    ans = " ".join(x for x in [lead, body, ("Still needed: " if verdict == "Cannot decide" else "Not checked, because it was not given: ") + "; ".join(missing) + "." if missing else "", " ".join(notes)] if x)
    return dict(service=svc, period=plabel or (period_hint or None), uptime_pct=worst["measured_pct"] if worst else None,
                sla_target_pct=worst["target_pct"] if worst else (up_t[0][0] if up_t else None), compliant=ok, verdict=verdict, answer=ans,
                checks=checks, missing=missing, notes=notes, confidence=0.95 if ok is not None and not notes else 0.85 if ok is not None else 0.8,
                basis="Computed only from the terms and figures in the request. Nothing was looked up.", engine="sla-rules/1.0")
