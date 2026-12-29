"""Everyday contract clauses that the outage calculator does not cover.

Late payment and interest, renewal notices, delay damages by the day, week or part week, extra-hour credits, purchase
shortfalls, support response times, price-rise limits, lapsed certificates and insurance minimums. Dates and amounts are
computed in code, every convention used is stated, and a missing fact is named. No language model.
"""
import datetime as dt, re
import engine as E, sla_engine as S
from dates import COUNT, add, add_months, business_days, count, plural, say

AMT = rf"(?:{E.CUR})\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:million|m|k)\b)?"
PCT = r"(\d+(?:\.\d+)?)\s?(?:%|per ?cent)"
UNITS = {"hour": 1 / 24, "day": 1, "week": 7}
def cash(s):
    c, x = E.money(s)[0]; return c, x * (1e6 if re.search(r"(?i)\d\s?(?:million|m)\b", s) else 1e3 if re.search(r"(?i)\d\s?k\b", s) else 1)
def fmt(c, x): return E.fmt_money(c, round(x, 2))
def out(verdict, lines, summary, conf=0.88, missing=()): return dict(verdict=verdict, obligations=[x for x in lines if x], summary=summary, confidence=conf, missing=list(missing))
def unclear(what, known="", lines=()): return out("Unclear", list(lines), (known + " " if known else "") + f"Still needed: {what}.", 0.8, [what])
def dates(t): return [(i, i + len(x), d) for i, x, d in E.dates_in(t)]
def near(t, ds, before="", after=""):
    """The date that follows one of the words in `before`, or is followed by one in `after`, inside the same sentence."""
    best = None
    for i, j, d in ds:
        pre = re.split(r"[.;?!]\s", t[:i])[-1]; pre = pre[max((m.end() for m in E.DATE_RE.finditer(pre)), default=0):]  # stop at the date before
        h = [m for m in re.finditer(rf"(?i)\b(?:{before})\b", pre)] if before else []
        if h and (best is None or len(pre) - h[-1].end() < best[0]): best = (len(pre) - h[-1].end(), d)
        if after and re.match(rf"(?i)\W*(?:{after})\b", t[j:]) and best is None: best = (99, d)
    return best[1] if best else None
def day_first(t): return t[0].upper() + t[1:]
def named(t, w): return bool(re.search(w, t, re.I))

# ---- paying late
def payment(t, ds):
    m = re.search(rf"(?i)\bnet[- ](\d+)\b|\b(?:payable|paid|pay|payment|due|settled?)\b[^.;%]{{0,50}}?\b(?:within|in|no later than)\s+{COUNT}\s*(?:\(\d+\)\s*)?(business |working |calendar )?(day|week|month)s?\b|\b{COUNT}[- ](business |working |calendar )?(day)s?'? (?:payment )?(?:terms|credit)\b|\b(?:terms (?:are|of)|due|payable)\s+{COUNT}[- ](business |working |calendar )?(day|week|month)s?\b", t)
    if not m or not named(t, r"\b(?:invoice\w*|payment|paid|pay)\b") or named(t, r"\bterminat|\bsuspen"): return None
    n = count(m.group(1) or m.group(2) or m.group(5) or m.group(8)); biz = (m.group(3) or m.group(6) or m.group(9) or "").strip().lower() in ("business", "working"); unit = (m.group(4) or m.group(10) or "day").lower()
    tail = t[m.end():m.end() + 60]; eom = named(tail, r"^[^.;]{0,20}(?:end of (?:the )?month|eom)") or named(t, r"\beom\b")
    got = near(t, ds, r"receiv\w+|receipt|arrived"); inv = near(t, ds, r"dated|issued|sent|raised|invoice date(?: is| was)?|invoice (?:of|from)|invoiced(?: on)?")
    start = got if got and (re.match(r"(?i)[^.;]{0,15}\breceipt|[^.;]{0,15}\breceiv", tail) or not inv) else inv or got
    paid = near(t, [x for x in ds if x[2] != start], r"paid|payment (?:was )?(?:made|arrived|received|came|landed)|settled|cleared|transferred|wired"); still = named(t, r"\b(?:unpaid|outstanding|not (?:yet )?(?:been )?paid|has(?:n't| not) paid|still owes)\b")
    if not paid and still: paid = near(t, [x for x in ds if x[2] != start], r"today is|as of|as at|now|on|by|at")
    if not start: return unclear("the date the payment period starts, such as the invoice date") if paid else None
    base = add_months(start.replace(day=1), 1) - dt.timedelta(1) if eom else start; due = add(base, n, unit, biz)
    line = f"{'Received' if start == got and start != inv else 'Invoice dated'} {say(start)}, {'counted from the end of that month, ' if eom else ''}plus {n} {'business ' if biz else ''}{unit}{'' if n == 1 else 's'}: due by {say(due)}."
    if not paid: return out("Unclear", [line], f"Payment is due by {say(due)}. Still needed: the date it was paid.", 0.85, ["the date it was paid"])
    late = (paid - due).days; verb = "is still unpaid on" if still else "was paid on"
    if late <= 0: return out("Compliant", [line], f"Payment {'is not overdue' if still else 'was on time'}: it was due by {say(due)} and {verb} {say(paid)}.")
    head = f"Payment {'is' if still else 'was'} {plural(late, 'day')} late: it was due by {say(due)} and {verb} {say(paid)}."
    r = re.search(rf"(?i){PCT}\s*(?:simple |of interest |interest )*(?:per|a|each|every|/)\s*(day|week|month|annum|year)|{PCT}\s*(p\.?\s?a)\b", t); lines = [line]
    if named(t, r"\binterest\b|\blate (?:fee|charge)") and r:
        if named(t, r"\bcompound"): return out("Unclear", lines, head + " Still needed: how often the interest compounds.", 0.8, ["how often the interest compounds"])
        rate = float(r.group(1) or r.group(3)); per = (r.group(2) or "year").lower().replace("annum", "year"); base = {"day": 1, "week": 7, "month": 30, "year": 365}[per]
        g = re.search(rf"(?i)\bgrace (?:period )?(?:of )?{COUNT}[ -]days?|\b{COUNT}[ -]days?'? grace", t); free = count(g.group(1) or g.group(2)) if g else 0
        sums = [m for m in re.finditer(AMT, t, re.I) if not named(t[max(0, m.start() - 30):m.start()], r"\b(?:max\w*|cap\w*|minimum|fee of)\b")]
        if not sums: return out("Non-compliant", lines, head + " Still needed: the invoice amount, to work out the interest.", 0.85, ["the invoice amount"])
        c, x = cash(sums[0].group(0)); d = late if not free or late <= free else late - free
        if free and late <= free: return out("Non-compliant", lines, head + f" No interest is due, because that is inside the {free}-day grace period.")
        i = x * rate / 100 * d / base; conv = {"month": ", counting a month as 30 days", "year": ", on a 365-day year"}.get(per, "")
        lines.append(f"{fmt(c, x)} x {rate:g}% x {d}/{base} = {fmt(c, i)}."); return out("Non-compliant", lines, head + f" Simple interest at {rate:g}% per {per} for {plural(d, 'day')} is {fmt(c, i)}{conv}{f', after the {free}-day grace period' if free else ''}.")
    return out("Non-compliant", lines, head)

# ---- stopping a renewal
def renewal(t, ds):
    if not named(t, r"\brenew\w*|\bextend\w* automatically|\bautomatic(?:ally)? exten"): return None
    m = re.search(rf"(?i)\b{COUNT}\s*(?:\(\d+\)\s*)?(business |working |calendar )?(day|week|month)s?'?\s*(?:prior |advance |written |of )*(?:notice\b|(?:before|prior to|ahead of|in advance of)\b)", t)
    if not m: return None
    end = near(t, ds, r"(?:term|contract|agreement|it|lease|subscription|period)?\s*(?:ends?|expir\w+|runs? (?:until|to|through)|finish\w*)(?: on)?|renew\w*(?: on)?|renewal date(?: is| of)?|expiry(?: date)?(?: is| of)?|until")
    if not end:
        s = near(t, ds, r"start\w*|began|begins|commenc\w*|effective|signed"); k = re.search(rf"(?i)\b(?:initial )?(?:term|period) (?:of|is) {COUNT}[ -](month|year)s?|\b{COUNT}[ -](month|year) (?:initial )?(?:term|contract|agreement)", t)
        if s and k: end = add(s, count(k.group(1) or k.group(3)), (k.group(2) or k.group(4)).lower()) - dt.timedelta(1)
    sent = near(t, [x for x in ds if x[2] != end], r"notice(?: of \w+(?:-\w+)?)?(?: was| is)?(?: \w+)?(?: on)?|sent|gave|given|served|notified|informed|told|emailed|wrote|cancel\w*|received")
    n, unit, biz = count(m.group(1)), m.group(3).lower(), (m.group(2) or "").strip().lower() in ("business", "working")
    if not end: return unclear("the date the current term ends")
    if biz:
        last = end
        while business_days(last, end) < n: last -= dt.timedelta(1)
    else: last = add(end, -n, unit)
    line = f"The term ends on {say(end)}. {plural(n, ('business ' if biz else '') + unit)} before that is {say(last)}, the last day for notice."
    if not sent and re.search(E.ASKS_DEADLINE, t): return out("Obligation found", [line], f"The last day to give notice is {say(last)}. Without notice by then the agreement renews.", 0.9)
    if not sent: return out("Unclear", [line], f"Notice must be given by {say(last)} to stop the renewal. Still needed: whether and when notice was given.", 0.85, ["the date notice was given"])
    late = (sent - last).days
    return out("Compliant", [line], f"Notice was in time, so the agreement does not renew: it was given on {say(sent)} and the last day was {say(last)}. It ends on {say(end)}.") if late <= 0 else out("Non-compliant", [line], f"Notice was {plural(late, 'day')} too late, so the agreement renews: it was given on {say(sent)} and the last day was {say(last)}.")

# ---- delay damages
def delay(t, ds):
    if not named(t, r"\bdelay\w*|\blate\b|liquidated|\blds?\b|\bdamages\b|\bpenalt\w*"): return None
    q = r"(?:per|for each|for every|a|each|every|for any)\s+"; per = rf"{q}(full |complete |started |commenced |part )?(calendar |business |working )?(hour|day|week)\b"
    m = re.search(rf"(?i)({AMT}|{PCT})(?!\s*(?:discount))[^.;]{{0,60}}?\b{per}", t)
    if not m or named(m.group(0), r"\binterest\b|\bcredit"): return None
    what, how, kind, unit = m.group(1), (m.group(3) or "").strip().lower(), (m.group(4) or "").strip().lower(), m.group(5).lower(); biz = kind in ("business", "working")
    if re.search(rf"(?i)\bor (?:any )?part (?:of a |of )?(?:thereof|{unit})|\bpart thereof|\bor part\b", t[m.end():m.end() + 40]): how = "part"
    due = near(t, ds, r"due(?: on| by)?|deadline(?: was| is)?|no later than|by|scheduled for|agreed for|on or before"); done = near(t, [x for x in ds if x[2] != due], r"deliver\w*(?: on)?|happened(?: on)?|complet\w*(?: on)?|arrived(?: on)?|took place(?: on)?|handed over(?: on)?|finish\w*(?: on)?|came(?: on)?|until|was(?: on)?"); lines, days = [], None
    if due and done:
        days = (done - due).days; k = business_days(due, done) if biz else days; lines.append(f"Due {say(due)}, done {say(done)}: {plural(k, ('business ' if biz else '') + 'day')} late.")
        if days <= 0: return out("Compliant", lines, f"It was done on time ({say(done)} against {say(due)}), so no delay damages are owed.")
    else:
        x = None
        for z in re.finditer(rf"(?i)\b(\d+(?:\.\d+)?|{COUNT[1:-1]})[ -](calendar |business |working )?(hour|day|week)s?\b", t):
            a, b = t[max(0, z.start() - 45):z.start()], t[z.end():z.end() + 25]
            if named(a, r"\b(?:first|after|exceeds?|more than|over|within|grace(?: period)?(?: of)?|beyond)\s*(?:the |a )?$") or m.start() <= z.start() < m.end(): continue
            if re.search(r"(?i)\b(?:delay\w*|late|for|by|was|is|lasts?|lasted|closed|slips?|slipped)\b[^.;]*$", a) or re.match(r"(?i)\s*(?:late|delay|behind|overdue)", b): x = z; break
        if not x: return None
        g = x.group(1); v = float(g) if re.match(r"\d", g) else count(g); u = x.group(3).lower(); said = (x.group(2) or "").strip().lower() in ("business", "working")
        days = v * UNITS[u]; k = days
        if biz and not said:
            if days % 7: return unclear("the start and end dates of the delay, to count its working days", f"The delay is {plural(v, u)} and damages run per working day.")
            k = days / 7 * 5
        lines.append(f"Delay: {plural(v, u)}" + (f", which is {k:g} working days" if biz and not said else "") + ".")
    g = re.search(rf"(?i)\b(?:after|excluding|except for|beyond|from|(?:nothing(?: is)?(?: due| owed)?|no charge|free|not|except) (?:for|in|on|during) (?=(?:the )?first )) ?(?:the |an? )?(?:first |initial |grace period of )?{COUNT}(?:st|nd|rd|th)?[ -](hour|day|week)s?\b|\bafter the (first|second|third|fourth|fifth|sixth|seventh|tenth) (day|week|hour)\b|\bgrace (?:period )?(?:of )?{COUNT}[ -](hour|day|week)s?|\b{COUNT}[ -](day|week|hour)s?'? grace", t); free = 0
    if g:
        w = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "tenth": 10}; g = [y for y in g.groups() if y]; free = (w.get(g[0].lower()) or count(g[0])) * UNITS[g[1].lower()]; k = max(0, k - free); lines.append(f"The first {plural(count(g[0]) if g[0].lower() not in w else w[g[0].lower()], g[1].lower())} are free, leaving {k:g} days.")
    qty = round(k / (UNITS[unit] if not (biz and unit == "week") else 5), 6); whole = int(qty); used = float(whole if how in ("full", "complete") else -int(-qty // 1)) if how else qty; split = not how and qty != whole
    price = next((x.group(1) for x in re.finditer(rf"(?i)\b(?:contract |order |purchase |total )*(?:price|value|sum|order)\b[^.;\d]{{0,25}}?({AMT})", t)), None) or next((x.group(1) for x in re.finditer(rf"(?i)({AMT})\s+(?:contract|order|project|price|purchase)\b", t)), None)
    if what[-1] == "%" or named(what, "cent"):
        if not price: return unclear("the contract price", "", lines)
        c, p = cash(price); each = p * float(re.match(r"[\d.]+", what).group(0)) / 100; lines.append(f"{what} of {fmt(c, p)} is {fmt(c, each)} per {unit}.")
    else: c, each = cash(what); p = cash(price)[1] if price and price != what else None
    cap = None; z = re.search(rf"(?i)\b(?:cap\w*|max\w*|not (?:to )?exceed|up to|limit\w*|no more than)\b[^.;\d%]{{0,30}}?(?:{PCT}|({AMT}))", t)
    if z:
        if z.group(1) and p is None: return unclear("the contract price the cap is based on", "", lines)
        cap = p * float(z.group(1)) / 100 if z.group(1) else cash(z.group(2))[1]
    def total(q): raw = q * each; return (min(raw, cap) if cap is not None else raw), raw
    def words(q):
        got, raw = total(q); return f"{q:g} x {fmt(c, each)} = {fmt(c, raw)}" + (f", held at the {fmt(c, cap)} cap" if cap is not None and raw > cap else "")
    late = f"It {'was' if done else 'is'} {plural(days, 'day')} late" if days == int(days) else "The delay counts"
    if split and total(whole)[0] != total(whole + 1)[0]:
        lines += [words(whole), words(whole + 1)]; ask = f"whether a part {unit} counts"
        return out("Unclear", lines, f"{late}. Delay damages are {fmt(c, total(whole)[0])} if only full {unit}s count and {fmt(c, total(whole + 1)[0])} if a started {unit} counts. Still needed: {ask}.", 0.82, [ask])
    q = whole if split else used; got = total(q)[0]; lines.append(f"Delay damages: {words(q)}.")
    if not got: return out("Compliant", lines, f"{late}, but no delay damages are owed, because that is inside the free period.")
    fm = " This assumes the cause does not excuse the delay under the contract." if named(t, r"\b(?:strike|storm|flood|cyber|war|pandemic|fire|earthquake)\b") else ""
    return out("Non-compliant", lines, f"{late}, so the delay damages are {fmt(c, got)} ({words(q)}).{fm}")

# ---- a credit for each hour past a limit
def extra_hours(t, ds):
    m = re.search(rf"(?i)\b(?:exceeds?|longer than|more than|beyond|over|after)\s+(?:the first )?{COUNT}[ -](hour|minute|day)s?\b[^.]*?\b(?:{PCT}|({AMT}))[^.;]*?\bper (additional |extra |further |started |full )*(hour|day|minute)\b", t); n = {"minute": 1 / 60, "hour": 1, "day": 24}
    if not m or not named(t, r"\bcredit|\brebate"): return None
    h = [x for x in re.finditer(r"(?i)\b(?:lasted|for|was|of|down)\s+(?:a total of |about )?(\d+(?:\.\d+)?)[ -](hour|minute|day)s?\b", t) if not m.start() <= x.start() < m.end()]
    if len(h) != 1: return unclear("how long the outage lasted")
    long, free = float(h[0].group(1)) * n[h[0].group(2).lower()], count(m.group(1)) * n[m.group(2).lower()]; q = max(0, long - free) / n[m.group(6).lower()]
    if not q: return out("Compliant", [], f"No credit is due: the outage lasted {long:g} hours and credits start after {free:g} hours.")
    if q != int(q):
        if named(m.group(0), r"\bfull\b"): q = int(q)
        elif named(m.group(0), r"\bstarted\b"): q = int(q) + 1
        else: return unclear(f"whether a part {m.group(6).lower()} counts")
    cap = re.search(rf"(?i)\b(?:cap\w*|max\w*|exceed|up to|limit\w*)\b[^.;\d]{{0,20}}?{PCT}", t[m.end():])
    if m.group(4): c, x = cash(m.group(4)); got = x * q; return out("Non-compliant", [], f"The outage lasted {long:g} hours, {q:g} past the limit, so the credit is {fmt(c, got)} ({q:g} x {fmt(c, x)}).")
    raw = float(m.group(3)) * q; pc = min(raw, float(cap.group(1))) if cap else raw; f = next(iter(re.finditer(AMT, t, re.I)), None); f = cash(f.group(0)) if f else None
    return out("Non-compliant", [f"{q:g} x {float(m.group(3)):g}% = {raw:g}%" + (f", held at the {pc:g}% cap" if raw > pc else "") + "."], f"The outage lasted {long:g} hours, {q:g} past the {free:g}-hour limit, so a {pc:g}% credit is due" + (f", which is {fmt(f[0], f[1] * pc / 100)} on a fee of {fmt(*f)}." if f else ". The fee is not stated, so the amount cannot be given."), 0.88, [] if f else ["the fee"])

# ---- minimum purchase
def shortfall(t, ds):
    m = re.search(r"(?i)\b(?:minimum|at least|no fewer than|no less than)\b[^.;\d]{0,40}?(\d[\d,]*)\s+([a-z]+)", t) or re.search(r"(?i)\b(\d[\d,]*)\s+([a-z]+)[^.;]{0,30}\bminimum\b", t)
    if not m or not named(t, r"\b(?:shortfall|short|minimum|commit\w*|take[- ]or[- ]pay|offtake)\b") or m.group(2).lower() in ("days", "months", "years", "hours", "weeks", "day", "month"): return None
    need = int(m.group(1).replace(",", "")); w = m.group(2).lower()
    a = [x for x in re.finditer(rf"(?i)\b(?:took|bought|purchased|ordered|used|accepted|collected|shipped|delivered)\s+(?:only |just )?(\d[\d,]*)\s*(?:{re.escape(w.rstrip('s'))}\w*)?", t) if not m.start() <= x.start() < m.end()]
    if len(a) != 1: return unclear(f"how many {w} were actually bought")
    got = int(a[0].group(1).replace(",", "")); sh = need - got
    if sh <= 0: return out("Compliant", [], f"The minimum was met: {got:,} {w} against {need:,}.")
    fee = re.search(rf"(?i)\bshortfall (?:charge|fee|payment|penalty)[^.;%\d]{{0,20}}?({AMT})\s*(?:each|per|a|for each|for every)\b|({AMT})\s*(?:each|per \w+|for each \w+|for every \w+)[^.;]{{0,25}}\b(?:short|shortfall|missed|under)\b", t)
    if fee: c, x = cash(fee.group(1) or fee.group(2)); return out("Non-compliant", [f"{sh:,} x {fmt(c, x)} = {fmt(c, sh * x)}."], f"The buyer is {sh:,} {w} short: {got:,} against a minimum of {need:,}. The shortfall charge is {fmt(c, sh * x)} ({sh:,} x {fmt(c, x)}).")
    p = re.search(rf"(?i)({AMT})\s*(?:each|per \w+|a \w+|apiece)", t); r = re.search(rf"(?i)\bshort\w*[^.;]{{0,60}}?{PCT}", t); full = named(t, r"take[- ]or[- ]pay|shortfall[^.;]{0,40}\b(?:at|for) (?:the )?(?:full )?(?:unit |contract )?price")
    s = f"The buyer is {sh:,} {w} short: {got:,} against a minimum of {need:,}."
    if p and (r or full): c, x = cash(p.group(1)); k = float(r.group(1)) / 100 if r else 1; return out("Non-compliant", [f"{sh:,} x {fmt(c, x)}" + (f" x {k * 100:g}%" if r else "") + f" = {fmt(c, sh * x * k)}."], f"{s} The shortfall payment is {fmt(c, sh * x * k)} ({sh:,} x {fmt(c, x)}{f' x {k * 100:g}%' if r else ''}).")
    return out("Non-compliant", [], s + " Still needed for an amount: the unit price and what the contract charges for a shortfall.", 0.85, ["the unit price and the shortfall charge"])

# ---- support times
def support(t, ds):
    t = re.sub(r"(?i)\b(?:priority|severity|level|p|sev)[ -]?\d\b", "priority", t)
    if not named(t, r"\brespon\w+|\bresol\w+|\bfix\w*|\banswered\b") or not named(t, r"\b\d{1,2}[:.]\d\d\b|\b\d{1,2}\s?[ap]m\b"): return None
    clock = lambda s: (lambda m: (int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0) if m.group(3) else int(m.group(1))) * 60 + int(m.group(2) or 0))(re.match(r"(?i)(\d{1,2})(?:[:.](\d\d))?\s?(am|pm)?", s))
    T = r"(\d{1,2}[:.]\d\d(?:\s?[ap]m)?|\d{1,2}\s?[ap]m)"; when = lambda rx: re.search(rf"(?i)\b(?:{rx})\b[^.;,\d]{{0,25}}?{T}", t)
    a, r, f = when(r"raised|opened|logged|reported|submitted|created"), when(r"answered|responded|replied|acknowledged|first response|response (?:came|was)"), when(r"resolved|fixed|closed|restored")
    if not a or not (r or f) or len(ds) > 1: return None
    lim = lambda rx: re.search(rf"(?i)\b(?:{rx})\b[^.;\d]{{0,40}}?{COUNT}[ -]?(minute|min|hour|hr)s?\b", t) or re.search(rf"(?i)\b{COUNT}[ -]?(minute|min|hour|hr)s?\b\s*(?:{rx})\b", t); mins = lambda m: count(m.group(1)) * (1 if m.group(2).lower()[0] == "m" else 60)
    rows, bad = [], 0
    for name, at, rx in (("first response", r, r"respon\w+|repl\w+|acknowledg\w+"), ("fix", f, r"resol(?:ution|ve|ved)|fix(?: time)?|restor\w+")):
        l = lim(rx)
        if not at or not l: continue
        took = clock(at.group(1)) - clock(a.group(1)); took += 1440 if took < 0 else 0; late = took - mins(l); bad += late > 0
        show = lambda x: plural(x, "minute") if x < 60 else plural(x // 60, "hour") + (f" {plural(x % 60, 'minute')}" if x % 60 else "")
        rows.append(f"The {name} took {show(took)} against {show(mins(l))}, so it was {'in time' if late <= 0 else show(late) + ' late'}")
    if not rows: return None
    return out("Non-compliant" if bad == len(rows) else "Partially compliant" if bad else "Compliant", rows, ("The support times were met. " if not bad else "The support times were missed. " if bad == len(rows) else "One support time was missed. ") + ". ".join(rows) + ". All hours are counted, not only business hours.")

# ---- limits on price rises
def price_rise(t, ds):
    if not named(t, r"\bincreas\w*|\brais\w+|\bprice rise|\buplift"): return None
    m = re.search(rf"(?i)\bfrom ({AMT})[^.;]{{0,20}}?\bto ({AMT})", t); cpi = re.search(rf"(?i)\b(?:CPI|RPI|inflation|index)\b\s*(?:was|is|of|at|=|:|stood at)\s*{PCT}", t)
    lim = re.search(rf"(?i)\b(?:limited to|capped at|cap of|not exceed|no more than|at most|maximum of|up to|by more than)\b[^.;]{{0,60}}", t)
    if not lim or not (m or re.search(rf"(?i)\b(?:raised|increased|rose|went up|uplift)[^.;]{{0,40}}?\bby {PCT}", t)): return None
    s = lim.group(0); p = re.search(PCT, s); idx = named(s, r"\bCPI|RPI|inflation|index"); plus = re.search(rf"(?i)(?:CPI|RPI|inflation|index)\s*(?:plus|\+)\s*{PCT}", s)
    if idx and not cpi: return unclear("the inflation figure the limit refers to")
    i = float(cpi.group(1)) if cpi else None; x = float(p.group(1)) if p else None
    top = i + float(plus.group(1)) if plus else (max(i, x) if named(s, r"\b(?:higher|greater)\b") else min(i, x)) if idx and p else i if idx else x
    if top is None: return None
    if m: c, a = cash(m.group(1)); b = cash(m.group(2))[1]; up = (b - a) / a * 100; most = a * (1 + top / 100); over = b - most
    else: up = float(re.search(rf"(?i)\b(?:raised|increased|rose|went up|uplift)[^.;]{{0,40}}?\bby {PCT}", t).group(1)); over = up - top
    ok = over <= 0.005; s = f"The rise is {up:.2f}".rstrip("0").rstrip(".") + f"% and the limit is {top:g}%"
    return out("Compliant" if ok else "Non-compliant", [s + "."], ("The increase is allowed. " if ok else "The increase is too high. ") + s + (f", so the most the new price can be is {fmt(c, most)}" + ("." if ok else f". It is {fmt(c, over)} over.") if m else "."))

# ---- certificates and insurance
def standing(t, ds):
    if named(t, r"\b(?:insur\w+|cover(?:age)?)\b"):
        m = re.search(rf"(?i)\b(?:at least|minimum(?: of)?|not less than|must (?:keep|hold|maintain|carry|have)|shall (?:keep|hold|maintain|carry|have)|requires?)\b[^.;\d]{{0,40}}?({AMT})", t)
        b = m and next((x for x in re.finditer(AMT, t, re.I) if x.start() > m.end() and not named(t[max(0, x.start() - 30):x.start()], r"\b(?:excess|deductible|premium)\b")), None)
        if m and b:
            (c, x), (e, y) = cash(m.group(1)), cash(b.group(0))
            if c != e: return unclear(f"the {c} to {e} exchange rate the contract uses", f"The contract asks for {fmt(c, x)} and the cover shown is {fmt(e, y)}.")
            return out("Compliant" if y >= x else "Non-compliant", [], f"The cover is enough: {fmt(e, y)} against {fmt(c, x)}." if y >= x else f"The cover is {fmt(c, x - y)} too low: {fmt(e, y)} against {fmt(c, x)}.")
    if named(t, r"\bcertifi\w+|\blicen[cs]e|\baccredit\w+|\bpermit|\binsur\w+|\bpolicy\b") and named(t, r"\bat all times|\bthroughout|\bcontinuous\w*|\bmaintain|\bmust hold|\bshall hold|\bkeep\b"):
        a = near(t, ds, r"expired(?: on)?|lapsed(?: on)?|ended(?: on)?|ran out(?: on)?"); b = near(t, ds, r"renewed(?: on)?|reinstated(?: on)?|reissued(?: on)?|replaced(?: on)?|new (?:certificate|policy|licen[cs]e)[^.;]{0,20}(?:on|from)")
        if a and b:
            gap = (b - a).days - 1
            return out("Non-compliant", [f"Lapsed after {say(a)}, renewed on {say(b)}."], f"It was not held at all times: it expired on {say(a)} and was renewed on {say(b)}, leaving {plural(gap, 'full day')} without it. That breaches the duty for that period, even though it has since been put right.") if gap > 0 else out("Compliant", [], f"There was no gap: it expired on {say(a)} and was renewed on {say(b)}.")
        if a and named(t, r"\bnot (?:been )?renewed|\bno renewal|\bnever renewed"): return out("Non-compliant", [], f"It is not held: it expired on {say(a)} and has not been renewed.")
    return None

# ---- parts of a delivery, several milestones, a share of a sum, and any other 'within N days of X'
def part_delivery(t, ds):
    m = re.search(rf"(?i)\b(\d[\d,]*) ([a-z]+)\s+(?:by|on or before|no later than) ({E.DATE_RE.pattern})", t)
    if not m or not named(t[:m.start()], r"\b(?:must|shall|will|to|agreed)\b") or not named(t[m.end():], r"\bdeliver\w*|\barrived|\bsupplied|\bshipped|\breceived"): return None
    need, w, due = int(m.group(1).replace(",", "")), m.group(2), E.parse_date(m.group(3)); got = []
    for i, j, d in ds:
        if i < m.end(): continue
        q = [x for x in re.finditer(r"(?i)(?<![\d,-])(\d[\d,]*)(?! ?(?:%|january|february|march|april|may|june|july|august|september|october|november|december|\d))", E.DATE_RE.sub(lambda x: " " * len(x.group(0)), t[m.end():i]))]
        if not q: return None
        got.append((int(q[-1].group(1).replace(",", "")), d))
    if len(got) < 2: return None
    ontime = sum(q for q, d in got if d <= due); late = [(q, d) for q, d in got if d > due]; tot = sum(q for q, _ in got); lines = [f"{q:,} {w} on {say(d)}: {'in time' if d <= due else plural((d - due).days, 'day') + ' late'}." for q, d in got]
    if not late and tot >= need: return out("Compliant", lines, f"All {need:,} {w} were delivered by {say(due)}.")
    s = f"{ontime:,} of {need:,} {w} were delivered by {say(due)}." + "".join(f" {q:,} came {plural((d - due).days, 'day')} late, on {say(d)}." for q, d in late) + (f" {need - tot:,} are still missing." if tot < need else "")
    return out("Partially compliant" if ontime else "Non-compliant", lines, s)

DULL = set("a an and the is are was were be been due by on at it its of for from to in which late milestone phase stage delivered completed done finished handed over came arrived launched went live milestones deadline deadlines date dates then happened took place only".split())
def milestones(t, ds):
    from dates import found_dates
    due, act = [], []
    for s in re.split(r"(?<=[.;?!])\s+(?=[A-Z])", t):
        at = 0; fd = found_dates(s, dt.date(ds[0][2].year, 12, 31)) if ds else []
        side = due if named(s, r"\bdue\b|\bdeadlines?\b|\bmust\b|\bshall\b") else act
        for a, b, d, given in fd:
            if not given and ds: d = d.replace(year=ds[0][2].year)
            side.append(({w for w in re.findall(r"[a-z]{3,}|\b\d\b", s[at:a].lower()) if w not in DULL}, d)); at = b
    if len(due) < 2 or len(act) < 2: return None
    rows, used = [], set()
    for w, d in due:
        k = [i for i, (v, _) in enumerate(act) if i not in used and v & w]
        if len(k) != 1: return None
        used.add(k[0]); name = " ".join(sorted(act[k[0]][0] & w, key=lambda x: t.lower().find(x))); rows.append((day_first(name) if not name.isdigit() else f"Number {name}", d, act[k[0]][1]))
    late = [(n, (b - a).days) for n, a, b in rows if b > a]; lines = [f"{n}: due {say(a)}, done {say(b)}, {'in time' if b <= a else plural((b - a).days, 'day') + ' late'}." for n, a, b in rows]
    return out("Compliant" if not late else "Non-compliant" if len(late) == len(rows) else "Partially compliant", lines, (f"All {len(rows)} dates were met." if not late else f"{len(late)} of {len(rows)} {'was' if len(late) == 1 else 'were'} late. ") + ("" if not late else " ".join(lines)))

def share(t, ds):
    m = re.search(rf"(?i)\b(?:pay\w*|royalt\w+|commission|retain\w*|retention|withh\w+|deposit|fee)\b[^.;%\d]{{0,40}}?{PCT}\s*(?:of|on)\s+([^.;,]{{3,60}})", t)
    if not m or named(t, r"\binterest|\bcredit|\bcap\w*\b|\bliab|\bdelay|\blate\b|\btier|\bbelow|\bup to") or len(re.findall(PCT, t)) != 1: return None
    sums = [x for x in re.finditer(AMT, t, re.I) if x.start() > m.end()]
    if not 1 <= len(sums) <= 2: return None
    (c, x), rate = cash(sums[0].group(0)), float(m.group(1)); owe = round(x * rate / 100, 2); line = f"{rate:g}% of {fmt(c, x)} is {fmt(c, owe)}."
    if len(sums) == 1: return out("Unclear" if named(t, r"\bcompliant\b") else "Compliant", [line], line, 0.85, ["the amount actually paid"] if named(t, r"\bcompliant\b") else [])
    if not named(t[sums[0].end():sums[1].start()], r"\b(?:paid|pays?|sent|transferred|received|remitted|withheld|retained|kept)\b"): return None
    e, y = cash(sums[1].group(0)); gap = round(owe - y, 2)
    if e != c: return unclear(f"the {c} to {e} exchange rate", line)
    return out("Non-compliant" if gap > 0 else "Compliant", [line], line + (f" {fmt(c, y)} was paid, so {fmt(c, gap)} is still owed." if gap > 0 else f" {fmt(c, y)} was paid, " + ("which is right." if not gap else f"which is {fmt(c, -gap)} more than owed.")))

def escalation(t, ds):
    """A price that goes up by a fixed share every year, worked forward from a year whose price is given."""
    m = re.search(rf"(?i)\b(?:goes up|go up|increas\w*|ris\w*|rais\w*|uplift\w*|escalat\w*)\b[^.;%]{{0,30}}?\b(?:by |of )?{PCT}[^.;]{{0,20}}?\b(?:every|each|per|a) (?:year|january|february|march|april|may|june|july|august|september|october|november|december|anniversary)|{PCT} (?:annual|yearly) (?:increase|rise|uplift)", t)
    if not m or named(t, r"\bCPI|\bRPI|inflation|index\w*|\bcap\w*|\bup to\b|\bnot exceed"): return None
    sums = list(re.finditer(AMT, t, re.I)); ys = [(y.start(), int(y.group(0))) for y in re.finditer(r"\b20\d\d\b", t)]
    if len(sums) != 1 or len({y for _, y in ys}) != 2: return None
    base = min(ys, key=lambda y: abs(y[0] - sums[0].start()))[1]; goal = next(y for _, y in ys if y != base); n = goal - base
    if not 0 < n <= 30: return None
    p = float(m.group(1) or m.group(2)); c, x = cash(sums[0].group(0)); vals = [x * (1 + p / 100) ** k for k in range(n + 1)]
    return out("Obligation found", [f"{base + k}: {fmt(c, v)}" for k, v in enumerate(vals)], f"It is {fmt(c, vals[-1])} in {goal}: {fmt(c, x)} in {base}, raised by {p:g}% {plural(n, 'time')}, each rise on top of the last." + ("" if n == 1 else f" If each rise is on the {base} price only, it is {fmt(c, x * (1 + n * p / 100))}."), 0.85)

def deposit(t, ds):
    """A share paid up front, and what is left."""
    m = re.search(rf"(?i){PCT}\s+(?:up[- ]?front |advance )?(deposit|down ?payment|advance|retainer|retention)\b[^.;%]{{0,30}}?({AMT})", t) or None; sums = list(re.finditer(AMT, t, re.I))
    if not m or len(sums) != 1 or named(t, r"\binterest|\brefund|\blate\b"): return None
    c, x = cash(m.group(3)); p = float(m.group(1)); a = round(x * p / 100, 2); w = m.group(2).lower()
    return out("Obligation found", [f"{p:g}% of {fmt(c, x)} is {fmt(c, a)}."], f"The {w} is {fmt(c, a)}, which is {p:g}% of {fmt(c, x)}. That leaves {fmt(c, x - a)}.", 0.88)

def notice_run(t, ds):
    """A notice period, the day notice was given and the day the person left: was the notice long enough?"""
    m = re.search(rf"(?i)\b{COUNT}\s*(?:\(\d+\)\s*)?(day|week|month)s?'?\s+(?:prior |advance |written )*notice\b", t)
    if not m or len(ds) != 2 or named(t, r"\brenew|\bcure|\bbreach|\bpric|\bfix"): return None
    gave = near(t, ds, r"(?:gave|given|giving|served|sent|handed in|submitted)(?: \w+){0,3}(?: notice)?(?: on)?|notice(?: was| is)?(?: \w+)?(?: on)?"); left = near(t, [d for d in ds if d[2] != gave], r"left|leaves?|leaving|moved out|moves? out|vacated?|ended|ends|stopped|quit|last day(?: was| is)?|terminat\w*|cancell?ed")
    if not gave or not left: return None
    n, u = count(m.group(1)), m.group(2).lower(); end = add(gave, n, u); short = (end - left).days; line = f"{say(gave)} plus {plural(n, u)} is {say(end)}."
    return out("Compliant" if short <= 0 else "Non-compliant", [line], "The notice was long enough. " + line if short <= 0 else f"The notice was {plural(short, 'day')} too short. It was given on {say(gave)}, so it ran to {say(end)}, but the end was on {say(left)}. Payment is normally due to the end of the notice period.", 0.86)

CLOCK = r"(\d{1,2})(?::(\d\d))? ?([ap])\.?m\b\.?|\b(\d{1,2}):(\d\d)\b"
def hours_notice(t, ds):
    """'24 hours' notice' where the text gives a clock time and a date for the notice and for the visit or change."""
    m = re.search(rf"(?i)\b{COUNT}\s*hours?'?\s+(?:prior |advance |written )*notice\b", t)
    if not m or len(ds) != 2 or ds[0][2] > ds[1][2]: return None
    at = []
    for i, j, d in ds:
        x = re.search(rf"(?i)({CLOCK})\W*(?:on )?(?:\w+day,? )?(?:the )?$", t[max(0, i - 34):i]) or re.match(rf"(?i)\W*(?:at )?({CLOCK})", t[j:j + 14])
        if not x: return None
        h, mi, p, h2, m2 = x.groups()[1:]; at.append(dt.datetime(d.year, d.month, d.day, int(h) % 12 + (12 if p.lower() == "p" else 0) if h else int(h2), int(mi or m2 or 0)))
    n = count(m.group(1)); got = (at[1] - at[0]).total_seconds() / 3600; ok = got >= n
    return out("Compliant" if ok else "Non-compliant", [f"{got:g} hours passed between the two times."], f"{'Yes, enough' if ok else 'Not enough'} notice was given: {got:g} hours against the {n:g} required" + ("." if ok else f", {n - got:g} hours short."), 0.88)

def monthly_day(t, ds):
    """Something due by the same day of every month, and the day it came."""
    m = re.search(r"(?i)\b(?:by|before|no later than|on or before) the (\d{1,2})(?:st|nd|rd|th)(?: day)? of (?:each|every|the following|the next) (?:calendar )?month\b", t)
    if not m or len(ds) != 1 or not re.search(r"(?i)\b(?:arriv\w+|came|deliver\w+|received|sent|submitted|paid|made|filed|provided)(?: \w+)?(?: on)?\s*$", t[max(0, ds[0][0] - 30):ds[0][0]]): return None
    d = ds[0][2]; due = d.replace(day=int(m.group(1))); late = (d - due).days
    if late > 20: return None  # it may belong to the month after
    return out("Compliant" if late <= 0 else "Non-compliant", [f"Due by {say(due)}, came on {say(d)}."], f"It was {'on time' if late <= 0 else plural(late, 'day') + ' late'}: due by {say(due)}, and it came on {say(d)}.", 0.86)

def cured(t, ds):
    """A breach that had to be put right within so many days of notice."""
    m = re.search(rf"(?i)\b(?:fix\w*|cur\w+|remed\w+|correct\w*|put right|resolv\w+)\b[^.;]{{0,30}}?\bwithin {COUNT} (business |calendar |working )?(day|week|month)s?\b[^.;]{{0,25}}?\bnotice", t)
    if not m or len(ds) != 2: return None
    told = near(t, ds, r"notice(?: of \w+)?(?: was| is)?(?: \w+)?(?: on)?|notified|told|wrote|informed"); done = near(t, [d for d in ds if d[2] != told], r"fixed|cured|remedied|corrected|resolved|put right|repaired|today is|it is(?: now)?|as of")
    if not told or not done: return None
    n, biz, u = count(m.group(1)), (m.group(2) or "").strip().lower() in ("business", "working"), m.group(3).lower(); last = add(told, n, u, biz); late = (done - last).days; line = f"{say(told)} plus {plural(n, ('business ' if biz else '') + u)} is {say(last)}."
    return out("Compliant" if late <= 0 else "Non-compliant", [line], f"{'No, there is no right to terminate for this' if late <= 0 else 'Yes, the right to terminate has arisen'}: the breach had to be fixed by {say(last)} and it was {'fixed' if not named(t, r'not (?:been )?fixed|still') else 'open'} on {say(done)}" + ("." if late <= 0 else f", {plural(late, 'day')} late."), 0.87)

def ratio(t, ds):
    """A target share, such as 98% on time, against a count such as 470 of 490."""
    k = [x for x in re.finditer(r"(?i)(?<![\d.,])(\d[\d,]*) (?:out )?of (?:the |its |our |their )?(\d[\d,]*)\b(?!\s?%)", t)]; ps = [x for x in re.finditer(PCT, t)]
    if len(k) != 1 or len(ps) != 1 or re.search(AMT, t, re.I) or not named(t, r"\btarget|\bmust|\bat least|\bpromis\w+|\bguarant\w+|\bcommit\w*|\bminimum|\bshall|\brequire\w*|\bmeet\b|\bmet\b"): return None
    a, b = (int(x.replace(",", "")) for x in k[0].groups())
    if not 0 < b or a > b: return None
    want = float(ps[0].group(1)); bad = named(t[k[0].end():k[0].end() + 40], r"\b(?:late|failed|missed|wrong|defective|faulty|rejected|damaged)\b") or named(t[max(0, k[0].start() - 30):k[0].start()], r"\b(?:late|failed|missed|lost|damaged)\b[^.;]*$")
    if bad: a = b - a
    got = a / b * 100; ok = got >= want; need = -int(-b * want // 100)
    return out("Compliant" if ok else "Non-compliant", [f"{a:,} of {b:,} is {got:.2f}%."], f"The target was {'met' if ok else 'missed'}: {a:,} of {b:,} is {got:.2f}% against {want:g}%." + ("" if ok else f" It needed {need:,}, so it was {need - a:,} short."), 0.9)

def overage(t, ds):
    """So many units included, a price for each, and a different price for the extra ones."""
    inc = re.search(rf"(?i)\b(?:allows?|includes?|covers?|up to|first|for)\s+(?:up to |the first )?(\d[\d,]*)\s+(\w+)", t); ex = re.search(rf"(?i)\b(?:extra|additional|further|over(?:age)?|beyond)\b[^.;\d]{{0,30}}?({AMT})(?: each| per| a\b)?|({AMT})(?: each)? (?:for each|per|for every) (?:extra|additional|further)", t)
    if not inc or not ex or inc.group(2).lower() in ("days", "months", "years", "hours", "weeks", "minutes"): return None
    n = int(inc.group(1).replace(",", "")); w = inc.group(2).lower(); rest = t[inc.end():]
    used = [x for x in re.finditer(rf"(?i)\b(?:have|has|had|used|use|sent|made|reached|with|are|were)\s+(?:now |only |about )?(\d[\d,]*)\b(?!\s?%)", rest)]
    if len(used) != 1: return None
    got = int(used[0].group(1).replace(",", "")); c, x = cash(ex.group(1) or ex.group(2)); more = max(0, got - n)
    sums = [m for m in re.finditer(AMT, t, re.I) if not ex.start() <= m.start() < ex.end()]
    if len(sums) > 1: return None
    each = sums and re.match(rf"(?i)\s*(?:per|each|a|for each)\s*(?:{re.escape(w.rstrip('s'))}|each)?", t[sums[0].end():]) and named(t[sums[0].end():sums[0].end() + 20], rf"^\s*(?:each|per {re.escape(w.rstrip('s'))}|a {re.escape(w.rstrip('s'))})"); base = 0; lines = []
    if sums: b = cash(sums[0].group(0)); base = b[1] * (min(n, got) if each else 1); lines.append(f"{min(n, got):,} x {fmt(c, b[1])} = {fmt(c, base)}." if each else f"Base charge {fmt(c, base)}.")
    lines.append(f"{more:,} extra x {fmt(c, x)} = {fmt(c, more * x)}.")
    return out("Obligation found", lines, f"The extra charge is {fmt(c, more * x)} for {more:,} {w} over the {n:,} included" + (f", so the total is {fmt(c, base + more * x)}: {fmt(c, base)} plus {fmt(c, more * x)}." if sums else "."), 0.87)

def early_discount(t, ds):
    """A discount for paying within so many days."""
    m = re.search(rf"(?i){PCT}\s*(?:early[- ]payment |prompt[- ]payment |cash )?(?:discount|off|reduction)\b[^.;]{{0,40}}?\b(?:within|in)\s+{COUNT}\s+(?:calendar )?days?|\b{PCT}\s*/\s*(\d+)\b[^.;]{{0,12}}\bnet\b", t); sums = list(re.finditer(AMT, t, re.I))
    if not m or len(sums) != 1: return None
    p, n = float(m.group(1) or m.group(3)), count(m.group(2) or m.group(4)); c, x = cash(sums[0].group(0)); inv = near(t, ds, r"dated|issued|sent|raised|invoice(?: date)?(?: is| was| of)?|invoiced(?: on)?|received", r"") ; paid = near(t, [d for d in ds if d[2] != inv], r"paid|pay|payment(?: was)?(?: made)?|settled")
    cut = round(x * p / 100, 2)
    if not inv or not paid: return unclear("the invoice date and the payment date", f"Paid within {n} days, {fmt(c, x)} becomes {fmt(c, x - cut)}.")
    last = inv + dt.timedelta(n); ok = paid <= last; line = f"The discount ran to {say(last)}: {plural(n, 'day')} from {say(inv)}."
    return out("Compliant" if ok else "Obligation found", [line], f"The {'discounted' if ok else 'full'} amount is due, {fmt(c, x - cut if ok else x)}. {line} Payment on {say(paid)} was {'in time' if ok else plural((paid - last).days, 'day') + ' too late'}" + (f", which takes {p:g}% ({fmt(c, cut)}) off {fmt(c, x)}." if ok else f", so the {fmt(c, cut)} discount is lost."), 0.88)

def warranty(t, ds):
    """Cover for so many months from a date, and the day the fault appeared."""
    m = re.search(rf"(?i)\b(?:warrant\w*|guarantee\w*|cover\w*|insur\w*)\b[^.;]{{0,50}}?\b{COUNT}[- ](day|week|month|year)s?\b|\b{COUNT}[- ](day|week|month|year)s?[' ]+(?:warranty|guarantee)", t)
    if not m or len(ds) != 2 or named(t, r"\bterminat|\brenew|\bnotice\b"): return None
    a, b = sorted(d for *_, d in ds); n, u = count(m.group(1) or m.group(3)), (m.group(2) or m.group(4)).lower(); end = add(a, n, u); ok = b <= end; line = f"{say(a)} plus {plural(n, u)} is {say(end)}."
    return out("Compliant" if ok else "Non-compliant", [line], f"{'It is covered' if ok else 'It is not covered'}: cover ran to {say(end)} and this was on {say(b)}" + ("." if ok else f", {plural((b - end).days, 'day')} too late."), 0.87)

def per_unit_day(t, ds):
    """So much for each container (or pallet, truck, person) for each day, after some free days."""
    m = re.search(rf"(?i)({AMT})\s*(?:per|each|a|for each|/)\s*(\w+)\s*(?:per|each|a|for each|/)\s*(day|week|hour)\b", t)
    if not m or named(t, r"\bcap\w*|\bmax\w*|\bup to\b"): return None
    w, u = re.sub(r"s$", "", m.group(2).lower()), m.group(3).lower(); rest = t[m.end():]
    k = re.search(rf"(?i)\b{COUNT} (?:\w+ )?{re.escape(w)}s?\b", t[:m.start()] + " " * (m.end() - m.start()) + rest); free = re.search(rf"(?i)\b{COUNT} free {u}s?\b|\b(?:after|first) (?:the )?(?:first )?{COUNT} {u}s?(?: free| are free)?", t)
    q = [x for x in re.finditer(rf"(?i)\b{COUNT} {u}s?\b", t) if not (free and x.start() < free.end() and x.end() > free.start())]
    if not k or len(q) != 1: return None
    c, x = cash(m.group(1)); n, d, f = count(k.group(1)), count(q[0].group(1)), count(free.group(1) or free.group(2)) if free else 0; pay = max(0, d - f)
    return out("Non-compliant" if pay else "Compliant", [f"{n} x {pay} x {fmt(c, x)} = {fmt(c, n * pay * x)}."], f"The charge is {fmt(c, n * pay * x)}: {plural(n, w)} x {plural(pay, u)} x {fmt(c, x)}" + (f", after {plural(f, 'free ' + u)}." if f else "."), 0.87)

def each_time(t, ds):
    """A flat charge for each missed, late or repeated thing, and how many there were."""
    m = re.search(rf"(?i)({AMT})\s+(?:\w+ ){{0,3}}?(?:for each|for every|per|each|every)\s+((?:missed|late|failed|bounced|broken|cancelled|lost|extra|additional|returned|unreturned) )(\w+)", t)
    if not m or named(t, r"\bcap\w*|\bmax\w*|\bup to\b|\bnot exceed"): return None
    how, what = m.group(2).strip().lower(), re.sub(r"s$", "", m.group(3).lower()); rest = t[:m.start()] + " " + t[m.end():]
    k = [x for x in re.finditer(rf"(?i)\b{how}\s+{COUNT}\b(?!\s*(?:days?|weeks?|hours?|months?))|\b{COUNT}\s+(?:\w+ )?{re.escape(what)}s?\b", rest)]
    if len(k) != 1: return None
    n = count(k[0].group(1) or k[0].group(2)); c, x = cash(m.group(1)); return out("Non-compliant", [f"{n} x {fmt(c, x)} = {fmt(c, n * x)}."], f"The charge is {fmt(c, n * x)}: {plural(n, how + ' ' + what)} at {fmt(c, x)} each.", 0.88)

def within(t, ds):
    """One period, one starting date and one later date. The sentence with the period says what the period is for."""
    P = rf"\b{COUNT}\s*(?:\(\d+\)\s*)?[- ]?(full |clear )?(business |working |calendar )?(day|week|month|year)s?\b"
    for s in re.split(r"(?<=[.;?!])\s+(?=[A-Z])", t):
        m = re.search(rf"(?i)(?:\bwithin|\bno later than|\bfor(?: a period of)?|\blasts?|\bup to|\binside)\s+(?:the first )?{P}\s*(?:of|from|after|following)\s+([^.;,]+)|\bwithin {P}", s)
        if m and not E.dates_in(s): break
    else: return None
    if len(ds) != 2 or ds[0][2] == ds[1][2] or len(re.findall(rf"(?i){P}", t)) != 1 or named(t, r"\bterminat\w* (?:if|for|the)|\bcure\b|\bextend|\bextension|\bunless|\bexcept"): return None
    g = m.groups(); g = g[:4] if g[0] else g[5:9]; n, biz, unit = count(g[0]), (g[2] or "").strip().lower() in ("business", "working"), g[3].lower()
    a, b = sorted(d for *_, d in ds); end = add(a, n, unit, biz); late = (b - end).days; line = f"{say(a)} plus {plural(n, ('business ' if biz else '') + unit)} is {say(end)}."
    if named(s, r"\bwarrant\w*|\bguarantee\w*|\bcover\w*"): return out("Compliant" if late <= 0 else "Non-compliant", [line], f"{'It is covered' if late <= 0 else 'It is not covered'}: the period ran to {say(end)} and this was on {say(b)}" + ("." if late <= 0 else f", {plural(late, 'day')} after it ended."))
    if named(s, r"\bnon-?(?:compete|solicit\w*)|\bmay not\b|\b(?:must|shall) not\b|\brestrict\w*|\bprohibit\w*"): return out("Non-compliant" if late <= 0 else "Compliant", [line], f"{'This falls inside the restricted period' if late <= 0 else 'The restriction had ended'}: it ran to {say(end)} and this was on {say(b)}." + (" Whether the restriction can be enforced is a separate legal question." if late <= 0 else ""))
    if named(s, r"\bconfidential\w*|\bsecret\w*"): return out("Non-compliant" if late <= 0 else "Compliant", [line], f"{'It was still confidential' if late <= 0 else 'It was no longer confidential'}: the duty ran to {say(end)} and this was on {say(b)}" + ("." if late <= 0 else f", {plural(late, 'day')} after it ended."))
    if not named(s, r"\bmust\b|\bshall\b|\bwill\b|\bhas to\b|\bhave to\b|\brequire\w*|\bagree\w*|\bcan\b|\bmay\b"): return None
    if re.search(r"(?i)\b(?:not|never|hasn't|has not|still)\b", t[ds[0][1]:]): return None
    return out("Compliant" if late <= 0 else "Non-compliant", [line], f"It was {'in time' if late <= 0 else plural(late, 'day') + ' late'}: it was due by {say(end)} and was done on {say(b)}." + (" Business days leave out weekends but not public holidays." if biz else ""))

def owed_by(t, ds):
    """'Which input must the customer provide, and by when?' answered from the clause that binds that party."""
    q = next((s for s in re.split(r"(?<=[.?!:])\s+", t) if re.search(r"(?i)\b(?:which|what|who)\b", s) and re.search(r"(?i)\b(?:must|obliged|obligated|required|bound|have to|has to|owe\w*|duty)\b", s)), None)
    m = q and re.search(r"(?i)\b(?:is|are|must|does|do|can|has|have) (?:the |a )?(customer|client|buyer|provider|supplier|vendor|contractor|licensee|licensor|tenant|landlord)\b", q)
    if not m: return None
    who = m.group(1); found = [x for x in re.finditer(rf"(?i)\b(?:the )?{who} (shall|must|will|agrees to|is required to) ((?!not\b)(?:provide|supply|furnish|deliver|give|submit|make available|send|return)\b[^.;]*?)(?:,? (?:by|no later than|on or before|before) ([^.;]+?))?(?=[.;]|$)", t.replace(q, " "))]
    if len(found) != 1: return None
    f = found[0]; due = E.parse_date(f.group(3)) if f.group(3) else None; what = f.group(2).strip()
    if f.group(3) and not due: return None
    asof = next((d for a, _, d in ds if re.search(r"(?i)(?:as of|as at|today is|audit date(?: is)?)\s*$", t[max(0, a - 25):a])), None); day = lambda d: f"{d.day} {d:%B %Y}"
    text = f"The {who} must {what}" + (f" by {day(due)}." if due else ". The clause sets no date.") + f" The party bound is the {who}, under this clause: \"{f.group(0).strip()}\"."
    if due and asof: text += f" As of {day(asof)} that date {'passed ' + str((asof - due).days) + ' days ago' if asof > due else 'has not passed'}." + (" The text does not say whether it was provided, so a breach is not shown." if asof > due and not re.search(r"(?i)\b(?:provided|supplied|received|handed over) (?:on|the|it)\b", t.replace(f.group(0), "")) else "")
    return out("Obligation found", [f"The {who}: {what}" + (f", due {day(due)}" if due else "")], text, 0.92)

def pembayaran(t, ds):
    """Indonesian clauses of the form 'X wajib membayar dalam N hari setelah Y'."""
    m = re.search(r"(?i)\b(\w+) wajib membayar(?: \w+){0,4}? dalam (?:waktu |jangka waktu )?(\d+)(?: \([^)]*\))? hari( kerja)? (?:setelah|sejak|terhitung sejak) ([^.;'\"]+)", t)
    if not m: return None
    who, n, kerja, start = m.group(1), int(m.group(2)), m.group(3) or "", m.group(4).strip(); other = next((x.group(1) for x in re.finditer(r"(?i)\b(\w+) wajib (?!membayar)", t) if x.group(1).lower() != who.lower()), None)
    text = f"{who} yang wajib membayar. Batas waktunya {n} hari{kerja}, dan hitungannya dimulai setelah {start}, bukan sejak tanggal kontrak atau tanggal faktur." + (f" Kewajiban {other} adalah kewajiban terpisah dan harus dipenuhi lebih dulu agar hitungan berjalan." if other and re.search(r"(?i)laporan|barang|pekerjaan|dokumen", start) else "")
    text += f" (In English: {dict(klien="the client", pembeli="the buyer", penyewa="the tenant", pelanggan="the customer").get(who.lower(), who)} must pay within {n} {'working ' if kerja else ''}days, counted from the event \"{start}\", not from the contract or invoice date.)"
    return out("Obligation found", [f"{who}: membayar dalam {n} hari{kerja} setelah {start}"], text, 0.9)

def clauses(text):
    """The first clause that applies, or None."""
    t = re.sub(r"\s+", " ", text).strip(); ds = dates(t)
    for f in (deposit, hours_notice, monthly_day, notice_run, cured, escalation, ratio, early_discount, owed_by, pembayaran, renewal, extra_hours, delay, price_rise, shortfall, standing, support, part_delivery, milestones, payment, share, overage, per_unit_day, each_time, within, warranty):
        try: r = f(t, ds)
        except (ValueError, IndexError, AttributeError, KeyError, TypeError, ZeroDivisionError): r = None
        if r: r["engine"] = "clause_" + f.__name__; return r
    return None
