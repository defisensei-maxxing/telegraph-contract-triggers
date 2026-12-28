"""Dates, lengths of time and money as people write them, shared by the return, delivery and fare Miners."""
import datetime as dt, re
from engine import DATE_RE, MON, MONTHS, NUMW, fmt_money, money, parse_date

NUMWORD = "|".join(sorted(NUMW, key=len, reverse=True))
COUNT = rf"(\d{{1,4}}|{NUMWORD}|an?)"
LENGTH = re.compile(rf"(?i)(?<![\d.])\b(\d{{1,4}}(?:\.\d{{1,2}}(?=[ -]?hour))?|{NUMWORD}|an?)[ -]?(?:\(\d+\) )?(?:full |clear |more )?(calendar |business |working |week)?[ -]?(day|week|month|year|hour)s?\b")
SHORT = re.compile(rf"(?i)\b(?:(\d{{1,2}})(?:st|nd|rd|th)?\s+({MON})|({MON})\s+(\d{{1,2}})(?:st|nd|rd|th)?)\b(?!,?\s*\d{{4}})")

def count(w):
    w = w.lower()
    return 1 if w in ("a", "an") else int(w) if w.isdigit() else NUMW[w]

def lengths(t):
    """[(start, end, number, unit, business)] for each length of time in the text."""
    return [(m.start(), m.end(), float(m.group(1)) if "." in m.group(1) else count(m.group(1)), m.group(3).lower(), (m.group(2) or "").strip().lower() in ("business", "working", "week")) for m in LENGTH.finditer(t)]

def day_count(n, unit): return n * {"day": 1, "week": 7, "year": 365}[unit] if unit in ("day", "week", "year") else None

def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12); y += d.year; m += 1
    last = (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(1)).day
    return dt.date(y, m, min(d.day, last))

def add(d, n, unit, business=False):
    if unit in ("month", "year"): return add_months(d, n * (12 if unit == "year" else 1))
    if unit == "week": return d + dt.timedelta(7 * n)
    if not business: return d + dt.timedelta(n)
    while n > 0:
        d += dt.timedelta(1)
        if d.weekday() < 5: n -= 1
    return d

def business_days(a, b):
    """Business days after a, up to and including b."""
    n = 0
    while a < b:
        a += dt.timedelta(1); n += a.weekday() < 5
    return n

def spoken_dates(t, today):
    """'before Christmas' and the like, written as dates. The year is the one named nearby, or the nearest Christmas to today."""
    m = re.search(r"(?i)\b(?:it's|it is|today is|now)(?: now)? the (\d{1,2})(?:st|nd|rd|th)\b(?! of)(?: today)?", t); full = [parse_date(x.group(0)) for x in DATE_RE.finditer(t)]
    if m and full and full[-1]:  # 'it's the 16th today', in the month of the date before it
        d = full[-1]; d = d if not isinstance(d, dt.datetime) else d.date(); k = int(m.group(1)); d = add_months(d.replace(day=1), 1) if k < d.day else d.replace(day=1)
        try: t = t[:m.start()] + f"today is {d.replace(day=k).day} {d:%B %Y}" + t[m.end():]
        except ValueError: pass
    if not re.search(r"(?i)\bchristmas\b", t): return t
    y = re.search(r"\b(20\d\d)\b", t); y = int(y.group(1)) if y else today.year if today.month > 2 else today.year - 1
    t = re.sub(r"(?i)\bbefore christmas(?: day)?\b(?! eve)", f"by 24 December {y}", t); t = re.sub(r"(?i)\bchristmas eve\b", f"24 December {y}", t)
    return re.sub(r"(?i)\b(by|on|for) christmas(?: day)?\b", rf"\1 25 December {y}", t)

def found_dates(t, today):
    """[(start, end, date, year_was_given)]. A date with no year takes the year given nearby, or else the latest one not far ahead."""
    out = []
    for m in DATE_RE.finditer(t):
        d = parse_date(m.group(0))
        if d: out.append((m.start(), m.end(), d if isinstance(d, dt.date) and not isinstance(d, dt.datetime) else d.date(), True))
    years = [x[2].year for x in out]
    for m in SHORT.finditer(t):
        if any(a <= m.start() < b for a, b, *_ in out): continue
        day = int(m.group(1) or m.group(4)); mon = MONTHS_SHORT[(m.group(2) or m.group(3)).lower()[:3]]
        y = years[0] if years else today.year
        try: d = dt.date(y, mon, day)
        except ValueError: continue
        if not years and d > today + dt.timedelta(60): d = d.replace(year=y - 1) if (mon, day) != (2, 29) else d
        out.append((m.start(), m.end(), d, False))
    return sorted(out)

MONTHS_SHORT = {k[:3]: v for k, v in MONTHS.items()}
def say(d): return f"{d.day} {d:%B %Y}"
def plural(n, w): return f"{n:g} {w}{'' if n == 1 else 's'}"
def sentences(t): return [s.strip() for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z\"'(0-9])|\n+", t) if s.strip()]
