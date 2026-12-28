"""Delivery windows: what was promised, when that falls due, and whether the delivery met it.

Reads the promise in the text (days in transit, an appointment slot, a fixed date) or, when a known service is
named without one, the time its carrier publishes. Business days leave out weekends but not public holidays.
"""
import datetime as dt, re
from dates import LENGTH, spoken_dates, add, business_days, found_dates, lengths, plural, say, sentences
from delivery_data import SERVICES, STATE

T12 = r"(?:(?:1[0-2]|0?[1-9])(?:[:.][0-5]\d)?\s?(?:am|pm)|(?:[01]?\d|2[0-3]):[0-5]\d|noon|midday|midnight)"
SLOT = re.compile(rf"(?i)\b(?:between\s+|from\s+)?({T12}|\d{{1,2}})\s?(?:-|–|to|and|until|till)\s?({T12})\b")
ONE = re.compile(rf"(?i)\b{T12}(?!\w)")
SENT = r"ship\w*|sent|dispatch\w*|post(?:ed|ing)|order(?:ed)?|collected(?! (?:it|them)\b)|picked up|handed|left (?:the )?(?:warehouse|depot)|mailed|placed"
GOT = r"deliver(?:ed|y (?:was|took place|happened|occurred|came))|arriv\w+|received|reached|turned up|came|showed up|proof of delivery|pod\b"
DUE = r"\bby\b|before|no later than|promised (?:for|on|by|delivery date)?|due|guaranteed (?:for|by|on)?|scheduled (?:for|on)|committed|expected|delivery date"

def _clock(s, other=None):
    s = s.strip().lower().replace(".", ":")
    if s in ("noon", "midday"): return 720
    if s == "midnight": return 1440 if other is None else 0
    m = re.match(r"(\d{1,2})(?::(\d{2}))?\s?(am|pm)?$", s)
    if not m: return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap: h = h % 12 + (12 if ap == "pm" else 0)
    elif not m.group(2) and other is not None:  # '9 to 11am', '1-3pm', '10 to 1pm'
        h = h % 12 + (12 if other >= 720 else 0)
        if h * 60 >= other: h -= 12
    return h * 60 + mi
def _hm(m): return f"{m // 60 % 24:02d}:{m % 60:02d}"
def _dur(m): return plural(m, "minute") if m < 60 else plural(m // 60, "hour") + (f" {plural(m % 60, 'minute')}" if m % 60 else "")

SATURDAY = ("Royal Mail 1st Class",)  # "the next working day including Saturdays", royalmail.com/personal/uk-delivery/1st-class-mail, read 2026-12-28
def _six(d, n):
    """n working days on, when Saturday is one of them."""
    while n > 0:
        d += dt.timedelta(1); n -= d.weekday() != 6
    return d

def route_of(t):
    m = re.search(r"\b(?:[Ff]rom )?([A-Z][\w.'-]*(?:,? (?:[A-Z][\w.'-]*|\d{4,5}))*) (?:to|→|->) ([A-Z][\w.'-]*(?:,? (?:[A-Z][\w.'-]*|\d{4,5}))*)", t)
    return f"{m.group(1)} to {m.group(2)}" if m else None

def _same_state(t):
    if re.search(r"(?i)\bsame state|within (?:nsw|vic|victoria|queensland|qld|tasmania|south australia|western australia)|intrastate", t): return True
    if re.search(r"(?i)\binterstate", t): return False
    r = route_of(t); ends = r.split(" to ", 1) if r else []
    st = [next((k for k, w in STATE.items() if re.search(rf"(?i)\b(?:{w})\b", e)), None) for e in ends]
    return st[0] == st[1] if len(st) == 2 and all(st) else None

def service(t):
    """The published row for a service named in the text, and a note when the route decides between rows."""
    for row in SERVICES:
        if not re.search(rf"(?i)\b(?:{row[1]})", t): continue
        if row[2] == "SAME":
            s = _same_state(t)
            if s: return row, ""
            if s is None: return next(r for r in SERVICES if r[0] == row[0] and not r[2]), f"This is the interstate time; within one state it is {row[3]} to {row[4]} business days."
            continue
        if row[2] and not re.search(rf"(?i)\b(?:{row[2]})", t.split(" to ", 1)[-1] if " to " in t else t): continue
        return row, ""
    return None, ""

def _near(t, a, words):
    seg = re.split(r"(?<!\d)[.;](?!\d)|, (?:and|but|then) | but ", t[max(0, a - 60):a])[-1]
    p = [m.start() for m in re.finditer(rf"(?i)\b(?:{words})", seg)]
    return max(p) if p else -1

def _check_delivery(text, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    t = re.sub(r"[ \t]+", " ", spoken_dates(text.replace("’", "'").replace("–", "-"), today)).strip(); lines, missing = [], []
    ds = found_dates(t, today); sent = got = due = None; spare = []; start = None
    for a, b, d, _ in ds:
        if re.search(r"(?i)\b(?:today is|today,?|it(?: is|'s)(?: now)?|now|as of)\s*(?:\w+day,? )?$", t[max(0, a - 28):a]): today = d; continue  # the day the question is asked
        if re.search(r"(?i)\b(?:days?|weeks?) (?:from|after|starting|of)\s*(?:\w+day,? )?$", t[max(0, a - 30):a]): start = d; continue  # 'within 5 days from 7 December'
        s = {"sent": _near(t, a, SENT), "got": _near(t, a, GOT), "due": _near(t, a, DUE)}
        k = max(s, key=s.get)
        if re.match(r"(?i),? (?:delivery|deadline)", t[b:b + 12]): k, s["due"] = "due", 1
        if s[k] < 0: spare.append(d); continue
        if k == "sent": sent = sent or d
        elif k == "got": got = got or d
        else: due = due or d
    sent = sent or start
    sig = re.search(r"(?i)[^.;?]*\bsignature\b[^.;?]*[.;]?", t); sig = None if not sig or "?" in t[sig.start():sig.end() + 1] else not re.search(r"(?i)\bno signature|not (?:need|requir)\w*|without a signature|signature (?:is )?not", sig.group(0))
    r = {"route": route_of(t), "signature_required": sig}

    # an appointment slot and the time of arrival
    slot = next((m for m in SLOT.finditer(t) if _clock(m.group(2)) is not None and _clock(m.group(1), _clock(m.group(2))) is not None and not re.search(r"(?i)(?:open|opening|business|support|receiving|dock) hours[^.;]{0,20}$", t[:m.start()])), None)
    by = None if slot else next((m for m in re.finditer(rf"(?i)\b(?:by|before|no later than)\s+({T12})", t)), None)
    if slot or by:
        hi = _clock(slot.group(2) if slot else by.group(1)); lo = _clock(slot.group(1), hi) if slot else None
        if lo is not None and hi < lo: hi += 1440
        rest = t[:(slot or by).start()] + " " * ((slot or by).end() - (slot or by).start()) + t[(slot or by).end():]
        zones = {z.upper() for z in re.findall(r"\b(UTC|GMT|BST|CET|CEST|EST|EDT|CST|CDT|MST|MDT|PST|PDT|AEST|AEDT|ACST|AWST)\b", t)}
        c = max(((_near(rest, m.start(), GOT), m) for m in ONE.finditer(rest)), key=lambda x: x[0], default=(-1, None))
        many = [m for m in ONE.finditer(rest) if _clock(m.group(0)) is not None]
        if by and len(many) > 1 and re.search(r"(?i)\bhow many\b|\bwhich\b|\bdeliveries\b", t):
            bad = [m.group(0) for m in many if _clock(m.group(0)) > hi]; n = len(many)
            return _out(r, "Late" if bad else "On time", f"{len(bad)} of {n} deliveries {'was' if len(bad) == 1 else 'were'} late against {_hm(hi)}" + (": " + ", ".join(f"{_hm(_clock(x))} ({_dur(_clock(x) - hi)} late)" for x in bad) if bad else "") + f". That is {round((n - len(bad)) / n * 100, 1):g}% on time.", None, None, None, False, 0.88, missing, not bad)
        name = f"The window was {_hm(lo)} to {_hm(hi)}" if slot else f"Delivery was due by {_hm(hi)}"
        day = due or (spare[0] if spare else None)
        if c[0] < 0:
            missing.append("the time it was delivered")
            return _out(r, "Window found", (name.replace("was", "is", 1)) + (f" on {say(day)}" if day else "") + "." + ("" if sig is None else f" A signature is {'required' if sig else 'not required'}."), None, None, None, True, 0.85, missing)
        if len(zones) > 1: return _out(r, "Unclear", "The times are given in different time zones, which this check does not convert.", None, None, None, True, 0.4, ["all times in one time zone"])
        x = _clock(c[1].group(0)); gd = got or day or (sent if not due else None)
        off = (gd - day).days * 1440 if gd and day else 0
        if hi > 1440 and x < lo and not off: x += 1440
        x += off; grace = re.search(r"(?i)(\d+)[- ]?min\w*(?: of)? (?:grace|tolerance|leeway)|(?:grace|tolerance|leeway)(?: period)? (?:of |is )?(\d+)[- ]?min", t); g = int(grace.group(1) or grace.group(2)) if grace else 0
        ok = (lo is None or x >= lo - g) and x <= hi + g
        how = "inside the window" if slot else "on time"
        if not ok: how = f"{_dur(x - hi)} late" if x > hi else f"{_dur(lo - x)} before the window opened"
        elif x > hi: how = f"{_dur(x - hi)} after the window, inside the {g}-minute grace period"
        return _out(r, "On time" if ok else "Late" if x > hi else "Early", f"{name}{' on ' + say(day) if day else ''} and it arrived at {_hm(x)}{' on ' + say(gd) if off else ''}, so it was {how}." + ("" if sig is None else f" A signature was {'required' if sig else 'not required'}."), None, None, None, False, 0.9, missing, ok)

    # a promise in days, from the text or the carrier's page
    row, note = service(t); lo = hi = None; unit = "day"; biz = False; src = []; est = True
    m = re.search(r"(?i)\b(\d{1,2})\s?(?:-|to|or)\s?(\d{1,2})\s+(business |working |calendar |week)?[ -]?(days?|weeks?)\b", t)
    if m: lo, hi, biz, unit = int(m.group(1)), int(m.group(2)), (m.group(3) or "").strip().lower() in ("business", "working", "week"), m.group(4).lower().rstrip("s")
    else:
        nm = row and re.search(rf"(?i)\b(?:{row[1]})", t)
        for a, b, n, u, bz in lengths(t):
            if nm and a < nm.end() and b > nm.start(): continue  # '2Day' in a service's own name
            if u == "hour" and n % 24 == 0 and re.search(r"(?i)\b(?:within|in|under|inside)\s*$", t[max(0, a - 10):a]): n, u = n // 24, "day"
            if u not in ("day", "week") or re.match(r"(?i)\s*(?:ago|later|late|early|after (?:that|dispatch|it))", t[b:b + 20]) or re.search(r"(?i)\b(?:took|arrived|after|delivered|received)(?: \w+)?\s*$", t[max(0, a - 25):a]): continue
            if re.search(r"(?i)(?:\b(?:in|within|takes?|up to|promis\w*|guarantee\w*|quoted?|of|is|a|maximum|than|sla|deliver\w*|offers?|time|window|(?:promise|estimate|target|quote|sla) was|:)\s*|[(:]\s*)$", t[max(0, a - 25):a]) or re.match(r"(?i)[ -]*(?:deliver|ship|transit|service|promise|window|sla)", t[b:b + 14]): lo, hi, unit, biz = n, n, u, bz; break
        if hi and not re.search(r"(?i)exactly|\bday \d", t): lo = 1 if re.search(r"(?i)within|up to|no more|maximum|or less", t) else hi
        nd = re.search(r"(?i)\b(?:next|following)[- ](business |working )?day\b(?=[^.;]{0,30}(?:deliver|service|guarant|ship|promis))|\b(?:promis\w*|guarante\w*|deliver\w*) [^.;]{0,30}next[- ](business |working )?day\b", t)
        if not hi and nd: lo = hi = 1; biz = True
    if hi: src = ["the promise in the request"]; est = not re.search(r"(?i)guarantee\w*|must|shall|commit\w*|promis\w*", t)
    elif row:
        lo, hi, unit, biz = row[3], row[4], "day", row[5] != "day"; src = [row[7]]; est = row[6] != "guarantee"
        d = f"{lo} to {hi} {row[5]}s" if lo != hi else plural(hi, row[5])
        lines.append(f"{row[0]} publishes {d}, as {'a guarantee' if row[6] == 'guarantee' else 'an aim' if row[6] == 'aim' else 'an estimate'} (page read on {row[8]}).{' ' + note if note else ''}")
    r["carrier"] = row[0] if row else None; word = ("business " if biz else "") + unit
    took = next(((n, u, bz) for a, b, n, u, bz in lengths(t) if u in ("day", "week") and (re.search(r"(?i)\b(?:took|arrived|delivered|received|came|after)(?: (?:it|them|in|after|only))?\s*$", t[max(0, a - 25):a]) and not re.search(r"(?i)(?:will|must|shall|be|is|are) delivered (?:in|within)?\s*$", t[max(0, a - 30):a]) or re.match(r"(?i)\s*later", t[b:b + 8]))), None)
    if due is None and spare and not hi and got: due = spare[0]
    if hi and sent:
        sat = biz and row and row[0] in SATURDAY and not src[0].startswith("the")
        last = add(sent, hi, unit, biz); last = last if not sat else _six(sent, hi); first = add(sent, lo, unit, biz); r["deliver_by"] = last.isoformat()
        lines.append(f"Sent on {say(sent)}, {'it was' if got or last < today else 'it is'} due {'by' if lo == hi or lo == 1 else 'between ' + say(first) + ' and'} {say(last)}.")
        if biz and not got and last >= today - dt.timedelta(10) and (last.month, last.day) in ((12, 25), (12, 26), (1, 1)): lines.append(f"{last.day} {last:%B} is a public holiday in many countries, so allow until the next working day.")
        if sat: lines.append("Saturday counts as a working day for this service.")
        due = last
    if took and not got and sent: got = add(sent, *took)
    if due and got:
        x = (got - due).days; ok = x <= 0
        if not (hi and sent): lines.append(f"It was due on {say(due)}.")
        bz = f" ({plural(business_days(due, got), 'business day')})" if x > 0 and biz else ""
        lines.append(f"It was delivered on {say(got)}, {'on the last day allowed' if x == 0 else plural(abs(x), 'day') + (' late' + bz if x > 0 else ' ahead of the last day')}.")
        return _out(r, "On time" if ok else "Late", " ".join(lines), lo, hi, src, est, 0.9, missing, ok, unit, word)
    if hi and took:
        n, u, bz = took
        if bz == biz or u == unit == "week":
            f = 7 if u == "week" else 1; g = 7 if unit == "week" else 1; ok = n * f <= hi * g
            lines.append(f"It took {plural(n, ('business ' if bz else '') + u)} against {plural(hi, word)} allowed, so it was {'on time' if ok else plural(n * f - hi * g, ('business ' if biz else '') + 'day') + ' late'}.")
            return _out(r, "On time" if ok else "Late", " ".join(lines), lo, hi, src, est, 0.85, missing, ok, unit, word)
        if bz and not biz and n > hi or biz and not bz and n <= hi: ok = not bz; lines.append(f"It took {plural(n, ('business ' if bz else '') + u)} against {plural(hi, word)} allowed, so it was {'on time' if ok else 'late'}."); return _out(r, "On time" if ok else "Late", " ".join(lines), lo, hi, src, est, 0.8, missing, ok, unit, word)
        missing.append("the dispatch and delivery dates, to count business days")
    if hi:
        if not row or src[0].startswith("the"): lines.insert(0, f"The promise is {f'{lo} to {hi}' if lo not in (hi, 1) else 'up to ' + str(hi) if lo != hi else hi} {word}{'' if hi == 1 else 's'} in transit.")
        if re.search(r"(?i)\b(?:on time|late|met|meet|breach|miss\w*|arrived|delivered on)\b", t): missing += [x for x, v in (("the dispatch date", sent), ("the delivery date", got)) if not v and not took]
        if sent and not got and due < today and re.search(r"(?i)not (?:yet )?(?:arrived|been delivered|turned up)|still (?:waiting|not)|hasn't|(?:and|still) nothing\b|nothing (?:has |had |'s )?(?:come|came|arrived|turned up|been delivered)|no sign of|never (?:came|arrived|turned up)|not here", t): missing = [x for x in missing if x != "the delivery date"]; lines.append(f"It has not arrived, so it is {plural((today - due).days, 'day')} late as of {say(today)}."); return _out(r, "Late", " ".join(lines), lo, hi, src, est, 0.85, missing, False, unit, word)
        return _out(r, "Window found", " ".join(lines), lo, hi, src, est, 0.85, missing, None, unit, word)
    if due: return _out(r, "Window found", f"Delivery is due on {say(due)}." + ("" if sig is None else f" A signature is {'required' if sig else 'not required'}."), None, None, ["the promise in the request"], est, 0.7, ["the delivery date"])
    if re.search(r"(?i)\border\b|\broute\b|\bstop\b", t): missing.append("the dispatch record for this order; no live dispatch system is connected")
    missing.append("the promised window, or the carrier and service")
    return _out(r, "Unclear", "No delivery window is stated, and no service we hold a published time for is named.", None, None, [], True, 0.3, missing)

def _out(r, verdict, answer, lo, hi, src, est, conf, missing=(), ok=None, unit="day", word=None):
    f = 7 if unit == "week" else 1
    return {"carrier": r.get("carrier"), "route": r["route"], "transit_days_min": lo * f if lo else None, "transit_days_max": hi * f if hi else None, "day_type": word, "is_estimate": est, "deliver_by": r.get("deliver_by"),
            "signature_required": r["signature_required"], "on_time": ok, "verdict": verdict, "answer": answer, "sources": src or ["the promise in the request"] if verdict != "Unclear" else [], "confidence": conf, "missing": list(missing), "engine": "delivery"}

WAITING = r"(?i)\b(?:still|yet|overdue|not (?:arrived|here|come)|hasn't|haven't|has not|never (?:came|arrived)|waiting|nothing|no sign|complain\w*|chase)\b"
PARCEL = r"(?i)\b(?:deliver\w*|parcels?|packages?|courier|carrier|shipping|shipped|dispatch\w*|post(?:ed|age)?|orders?|ordered|arriv\w+|tracking|shipment)\b"  # the text is about goods on their way
OTHER = r"(?i)\b(?:flights?|fares?|damages|invoices?|refund\w*|returns?|returned|outages?|uptime|downtime|SLA|terminat\w+|interest|penalt\w+|notice|licen[cs]\w+|per (?:day|week)|credits?|warrant\w+|payment|pays?|paid|breach|send it back|sent? back|every day|each day|\d+[- ]day delay|disruption|force majeure|business days from delivery|days from delivery|orders entitled)\b"
def same_month(t, today):
    """'between 14 and 18 December 2026, came on the 16th': the 16th is in that month."""
    ds = found_dates(t, today); m = re.search(rf"(?i)\b(?:{GOT})(?: on)? the (\d{{1,2}})(?:st|nd|rd|th)\b(?! (?:of )?[A-Z][a-z]{{2}})", t)
    if not m or not ds or len({(d[2].year, d[2].month) for d in ds}) != 1: return t
    d = ds[-1][2]
    try: return t[:m.start(1)].rstrip().removesuffix("the").rstrip() + f" {d.replace(day=int(m.group(1))).day} {d:%B %Y}" + t[m.end():].lstrip("stndrh")
    except ValueError: return t

def clocked(t, today, hours=True):
    """A limit in hours with both clock times, or a promised time and an arrival time on one day."""
    from frames import CLOCK, limit, plural as many, span
    blank = {"route": route_of(t), "signature_required": None, "carrier": None}
    if hours and re.search(r"(?i)\b\d+[- ]hours?\b", t):
        try: x = limit(t, today)
        except (ValueError, IndexError, AttributeError): x = None
        if x and "hour" in x["summary"]: ok = x["verdict"] == "Compliant"; return _out(blank, "On time" if ok else "Late", x["summary"].split(". ", 1)[1], None, None, ["the promise in the request"], False, 0.87, [], ok)
    if hours: return None
    c = list(re.finditer(rf"(?i)(?:{CLOCK})", t))
    if len(c) != 2 or found_dates(t, today) or lengths(t) or re.search(r"(?i)\b(?:next day|tomorrow|yesterday)\b", t): return None
    if not re.search(r"(?i)\b(?:eta|due|promised|expected|slot|by|before|booked|supposed|meant|scheduled)\b", t[:c[0].start()]) or not re.search(rf"(?i)\b(?:{GOT}|showed|came|here|got)\b", t[c[0].end():c[1].start()]): return None
    def at(m): h, mi, p, h2, m2, w = m.groups(); return {"midnight": 0, "noon": 720, "midday": 720}[w.lower()] if w else (int(h) % 12 + (12 if p.lower() == "p" else 0)) * 60 + int(mi or 0) if h else int(h2) * 60 + int(m2)
    a, b = at(c[0]), at(c[1]); late = b - a
    if late < -720: return None
    return _out(blank, "Late" if late > 0 else "On time", f"It was {span(late / 60) if late % 60 == 0 or late > 60 else many(late, 'minute')} late: due at {c[0].group(0).strip().rstrip('.')} and here at {c[1].group(0).replace('at ', '').strip().rstrip('.')}." if late > 0 else f"It was on time: due at {c[0].group(0).strip().rstrip('.')} and here at {c[1].group(0).replace('at ', '').strip().rstrip('.')}.", None, None, ["the times in the request"], False, 0.85, [], late <= 0)

def tracked(t):
    """'48 hours tracked' and '24 hour delivery' are named services: a promise in days."""
    return re.sub(r"(?i)\b(24|48|72)[ -]hours? (tracked|delivery|service|shipping|courier|post)\b", lambda m: f"{m.group(2)} within {int(m.group(1)) // 24} days", t)

def check_delivery(text, today=None):
    """The delivery reader, then the promise or the due date in other words, and lateness as of today for a parcel still awaited."""
    today = today or dt.datetime.now(dt.timezone.utc).date(); t = re.sub(r"\s+", " ", text); x = clocked(t, today)
    if x: return x
    t = tracked(same_month(t, today)); r = _check_delivery(t, today)
    if r["verdict"] == "Unclear" and (x := clocked(t, today, False)): return x
    if r["verdict"] in ("Unclear", "Window found") and re.search(r"^No delivery window|^$|^Delivery is due", r["answer"]):
        m = re.search(rf"(?i)\b(?:(?:it|they|parcel|package|order)(?: would|'d|'ll| will| was to| should)? (?:be here|come|arrive|get here|be delivered|be with (?:me|us)|turn up)|arrival|delivery) (?:by|on|before) (?:the )?(\d{{1,2}}(?:st|nd|rd|th)? (?:of )?[A-Za-z]+(?: 20\d\d)?|[A-Za-z]+ \d{{1,2}}(?:st|nd|rd|th)?(?:,? 20\d\d)?)", t); d = found_dates(m.group(1), today) if m else None
        if d and len(found_dates(t, today)) == 1:
            d = d[0][2]
            if re.search(WAITING, t): late = (today - d).days; return _out({"route": route_of(t), "signature_required": None, "carrier": None, "deliver_by": d.isoformat()}, "Late" if late > 0 else "On time", f"It was due by {say(d)} and has not arrived, so it is {plural(late, 'day')} late as of {say(today)}." if late > 0 else f"It is due by {say(d)}, so it is not late yet on {say(today)}.", None, None, ["the promise in the request"], False, 0.86, [], late <= 0)
        if not re.search(PARCEL, t) or re.search(OTHER, t): return r if not re.search(PARCEL, t) else _share(t) or r
        ls = [x for x in LENGTH.finditer(t) if x.group(3).lower() in ("day", "week") and not re.match(r"(?i)\s*(?:ago|late|later|early|old)", t[x.end():])]
        if len(ls) == 1:
            k = ls[0]; y = _check_delivery(f"The promise is delivery within {k.group(0)}. " + t[:k.start()] + "that long" + t[k.end():], today)
            if y["verdict"] != "Unclear": r = y
        if r["verdict"] == "Unclear" and (y := _share(t)): return y
    if r["verdict"] == "Window found" and r.get("deliver_by") and len(found_dates(t, today)) == 1 and re.search(r"(?i)\boverdue|\blate (?:yet|now|already)|\bis it late|\bstill\b[^.?]*\bwait|\bcomplain|\bshould it (?:be here|have)", t) and not re.search(rf"(?i)\b(?:{GOT})\b(?! (?:by|within|yet))", re.sub(r"(?i)\bdelivered? (?:in|within|by)\b", "", t)):
        last = dt.date.fromisoformat(r["deliver_by"]); late = (today - last).days
        if late > 0: return {**r, "verdict": "Late", "answer": r["answer"].rstrip() + f" If it has not arrived, it is {plural(late, 'day')} late as of {say(today)}."}
    return r

def _share(t):
    """'95% of parcels on time; 1,140 of 1,220 were'."""
    from clause_engine import clauses
    if not re.search(r"\d\s?%", t) or not re.search(r"\d[\d,]* (?:of|out of) (?:the )?\d", t): return None
    x = clauses(t)
    return _out({"route": route_of(t), "signature_required": None, "carrier": None}, "On time" if x["verdict"] == "Compliant" else "Late", x["summary"], None, None, ["the target in the request"], False, 0.86, [], x["verdict"] == "Compliant") if x and x["verdict"] in ("Compliant", "Non-compliant") else None
