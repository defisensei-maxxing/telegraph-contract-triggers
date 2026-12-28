"""COA miner engine: reads a plain-English contract question and returns an exact audit.

Rules first, arithmetic in code. Every date, day count and money figure is computed,
never guessed. When the text gives no performance facts the verdict is "Unclear".
Standard library only.
"""
import re, datetime as dt, calendar

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE_RE = re.compile(
    rf"(?P<iso>\d{{4}}-\d{{2}}-\d{{2}})"
    rf"|(?P<dmy>\d{{1,2}}(?:st|nd|rd|th)?\s+{MON}\.?,?\s+\d{{4}})"
    rf"|(?P<mdy>{MON}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}})", re.I)
CUR = r"(?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|JPY|CHF|\$|€|£|₹)"
MONEY_RE = re.compile(rf"(?P<c>{CUR})\s?(?P<n>\d[\d,]*(?:\.\d+)?)|(?P<n2>\d[\d,]*(?:\.\d+)?)\s?(?P<c2>USD|EUR|GBP|INR|AUD|NZD|SGD|CAD)", re.I)
MODAL = r"(?:shall|must|will|agrees? to|is to|are to|is required to|commits? to|undertakes? to|has to)"
NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30, "forty-five": 45, "sixty": 60, "ninety": 90}

def parse_date(s):
    s = s.strip().rstrip(".,")
    try:
        if re.match(r"\d{4}-\d{2}-\d{2}$", s): return dt.date.fromisoformat(s)
        t = re.sub(r"(\d)(st|nd|rd|th)", r"\1", s.replace(",", " ")).split()
        if t[0].isdigit(): d, m, y = int(t[0]), MONTHS[t[1].lower().rstrip(".")[:3] if t[1].lower()[:4] != "sept" else "sep"], int(t[2])
        else: m, d, y = MONTHS[t[0].lower().rstrip(".")[:3]], int(t[1]), int(t[2])
        return dt.date(y, m, d)
    except Exception:
        return None

def dates_in(s): return [(m.start(), m.group(0), parse_date(m.group(0))) for m in DATE_RE.finditer(s) if parse_date(m.group(0))]

def currencies(t):
    """'A$80,000' is AUD, and a bare '$' is AUD when the text is plainly Australian and names no other dollar."""
    for pre, code in (("AU?", "AUD"), ("US", "USD"), ("NZ", "NZD"), ("CA?", "CAD"), ("SG?", "SGD")): t = re.sub(rf"(?<![A-Za-z]){pre}\$\s?(?=\d)", code + " ", t)
    if re.search(r"\bAUD\b|\bAustralian?\b|\bA[EWC][DS]T\b|\bAPRA\b|\bNSW\b", t) and not re.search(r"\b(?:USD|NZD|CAD|SGD)\b", t): t = re.sub(r"(?<![A-Za-z])\$\s?(?=\d)", "AUD ", t)
    t = re.sub(r"(?i)(?<![\w.,$€£₹])(\d[\d,]*(?:\.\d+)?) euros?\b", r"EUR \1", t); t = re.sub(r"(?i)(?<![\w.,$€£₹])(\d[\d,]*(?:\.\d+)?) (?:US )?dollars?\b", r"$\1", t)  # '300 euros', '450 dollars'
    return re.sub(r"(?i)(?<![\w.,$€£₹])(?<!USD )(?<!EUR )(?<!GBP )(?<!INR )(?<!AUD )(?<!NZD )(?<!SGD )(?<!CAD )(?<!JPY )(?<!CHF )(\d[\d,]*(?:\.\d+)?(?:\s?(?:million|m|k)\b)?)\s?(USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|JPY|CHF)\b(?!\s?\d)", lambda m: f"{m.group(2).upper()} {m.group(1)}", t)  # '1,000 GBP'

def money(s):
    out = []
    for m in MONEY_RE.finditer(s):
        c = (m.group("c") or m.group("c2") or "").upper(); n = m.group("n") or m.group("n2")
        c = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR"}.get(c, c)
        out.append((c, float(n.replace(",", ""))))
    return out

def fmt_money(c, x):
    return f"{c} {x:,.0f}" if abs(x - round(x)) < 1e-9 else f"{c} {x:,.2f}"

def num(tok):
    tok = tok.lower().strip()
    if tok.isdigit(): return int(tok)
    m = re.match(r"([a-z-]+)\s*\((\d+)\)", tok)
    if m: return int(m.group(2))
    return NUMW.get(tok)

def split_sents(t):
    t = re.sub(r"\s+", " ", t.strip())
    parts = re.split(r"(?<=[.;])\s+(?=[A-Z0-9(])|(?<=:)\s+(?=Status|As of|Facts|Actual)", t)
    return [p.strip() for p in parts if p.strip()]

def split_status(text):
    m0 = re.search(rf"(?i)\bas (?:of|at)\s+(?:{DATE_RE.pattern})\s*[,:]", text)
    if m0 and not re.search(r"(?i)\b(status|facts|actual|current status)\b[^:]*:", text[:m0.start()]):
        return text[:m0.start()], text[m0.start():]
    m = re.search(r"(?i)\b(status|facts|actual|current status|as at|as of)\b[^:]*:", text)
    if m and re.search(r"(?i)as of|as at|status|facts|actual", m.group(0)):
        return text[:m.start()], text[m.start():]
    m = re.search(r"(?i)(actual (?:delivery|purchases|downtime)|observed|recorded|arrived|was (?:delivered|received|paid))", text)
    if m: return text[:m.start()], text[m.start():]
    return text, ""

def as_of(status, text):
    m = re.search(rf"(?i)as (?:of|at)\s+({DATE_RE.pattern})", text) or re.search(rf"(?i)status\s*\(({DATE_RE.pattern})\)", text)
    if m: return parse_date(m.group(1))
    ds = dates_in(status)
    return max((d for _, _, d in ds), default=None) if ds else None

# ------------------------------------------------------------------ special calculators
def calc_ld_money(text):
    """Delay damages stated as an amount per day, hour or week, from the due date and the actual date."""
    from impact_engine import delay_damages, reword
    sents = [reword(s) for s in split_sents(text)]
    if not re.search(r"(?i)delay|late\b|liquidated", text) or re.search(r"(?i)\b(?:business|working) days?\b|force majeure|extension|extended", text): return None
    ds = [(i, d) for i, _, d in dates_in(text)]
    due = re.search(r"(?i)\b(?:due|by|no later than|on or before)\s+(?:on |for |by )?(" + DATE_RE.pattern + ")", text)
    if len(ds) != 2 or not due: return None
    dd = parse_date(due.group(1)); act = [d for i, d in ds if not due.start() <= i < due.end()]
    if not dd or len(act) != 1 or not re.search(r"(?i)deliver\w*|complet\w*|took place|arriv\w*|handed over|finish\w*", text): return None
    days = (act[0] - dd).days
    if days <= 0: return dict(verdict="Compliant", obligations=[f"Due {dd.isoformat()}, done {act[0].isoformat()}: on time."], summary=f"It was done on time ({act[0].isoformat()} against {dd.isoformat()}), so no delay damages are owed.", confidence=0.9)
    r = delay_damages([s for s in sents if not s.rstrip().endswith("?")], days * 24)
    if not r: return None
    head = f"Due {dd.isoformat()}, done {act[0].isoformat()}: {days} day{'' if days == 1 else 's'} late."
    if r.get("missing"): return dict(verdict="Unclear", obligations=[head], summary=f"It was {days} days late. The delay damages cannot be worked out. Still needed: {r['missing']}.", confidence=0.8, missing=[r["missing"]])
    amt = fmt_money(r["currency"], round(r["amount"], 2))
    return dict(verdict="Non-compliant", obligations=[head, f"Delay damages: {r['working']}."], summary=f"It was {days} day{'' if days == 1 else 's'} late, so the delay damages are {amt} ({r['working']}).", confidence=0.9)

def calc_ld(text):
    m = re.search(r"(?i)(\d+(?:\.\d+)?)\s?%\s*(?:of [^.%]*?)?per day[^.]*?(?:capped at|maximum|max(?:imum)?(?: of)?|cap(?:ped)? of|up to)\s*(\d+(?:\.\d+)?)\s?%", text)
    if not m: return None
    rate, cap = float(m.group(1)), float(m.group(2))
    ds = dates_in(text)
    mon = money(text)
    if len(ds) < 2 or not mon: return None
    due, act = ds[0][2], ds[-1][2]
    m2 = re.search(r"(?i)(?:by|no later than|due)\s+(" + DATE_RE.pattern + ")", text)
    if m2: due = parse_date(m2.group(1))
    days = (act - due).days
    if days <= 0:
        return dict(verdict="Compliant", obligations=[f"Deliver by {due.isoformat()}: delivered {act.isoformat()}, on time."],
                    summary=f"Delivered on time ({act.isoformat()} vs due {due.isoformat()}); no liquidated damages.", confidence=0.9)
    c, val = max(mon, key=lambda x: x[1])
    g = grace_days(text)
    charged = max(0, days - g)
    late = f"Deliver by {due.isoformat()}: delivered {act.isoformat()} -> {days} days late."
    if g and charged == 0:
        return dict(verdict="Compliant", obligations=[late, f"Grace period: {g} days, so no day of delay is charged."],
                    summary=f"Delivery was {days} days late, within the {g}-day grace period; no liquidated damages apply.", confidence=0.9)
    raw = round(charged * rate, 4); applied = min(raw, cap); amt = val * applied / 100
    capnote = f", capped at {cap:g}%" if raw > cap else f", within the {cap:g}% cap"
    gnote = f" ({days} days late minus the {g}-day grace period)" if g else ""
    extra = ""
    q = re.search(r"(?i)(\d+)\s+conforming\D+(\d+)\s+(?:damaged|defective|non-conforming)", text)
    if q: extra = f" Also: {q.group(2)} units damaged/non-conforming ({q.group(1)} conforming) - a separate quality breach."
    obl = [late] + ([f"Grace period: {g} days -> {charged} chargeable days."] if g else []) + \
          [f"Liquidated damages: {charged} days x {rate:g}%/day = {raw:g}%{capnote} -> {applied:g}% of {fmt_money(c, val)} = {fmt_money(c, amt)}."]
    return dict(verdict="Non-compliant", obligations=obl,
                summary=f"Delivery was {days} days late; {charged} chargeable days{gnote}, so liquidated damages are {fmt_money(c, amt)} ({applied:g}% of {fmt_money(c, val)}{capnote}).{extra}",
                confidence=0.92)

_NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30}

def grace_days(text):
    """Days of delay that are not charged: '5-day grace period', 'grace period of 5 days', 'after the first 5 days of delay'."""
    n = r"(\d+|" + "|".join(_NUMW) + r")"
    for pat in (n + r"(?:\s*\(\d+\))?[- ](?:calendar[- ])?days?[- ]grace",
                r"grace period of\s+" + n + r"(?:\s*\(\d+\))?\s+(?:calendar\s+)?days?",
                r"grace period\s*(?:\(|:)?\s*" + n + r"\s+days?",
                r"after (?:the first|an initial)\s+" + n + r"\s+(?:calendar\s+)?days?",
                r"first\s+" + n + r"\s+days? of (?:delay|lateness)[^.]*?(?:free|not (?:charged|counted)|no damages|exempt)"):
        m = re.search(r"(?i)" + pat, text)
        if m:
            v = m.group(1).lower()
            return int(v) if v.isdigit() else _NUMW[v]
    return 0

def calc_sla(text):
    m = re.search(r"(?i)(\d{2}(?:\.\d+)?)\s?%\s*(?:monthly\s*)?(?:uptime|availability)|(?:uptime|availability)[^.%]*?(\d{2}(?:\.\d+)?)\s?%", text)
    dm = re.search(r"(?i)(\d+(?:\.\d+)?)\s*(?:min(?:ute)?s?)\s*(?:of\s*)?downtime", text)
    mu = re.search(r"(?i)(?:measured|actual|observed|achieved|recorded)\s+(?:monthly\s+)?(?:uptime|availability)\s+(?:was|of|=|:)?\s*(\d{2}(?:\.\d+)?)\s?%", text)
    if m and mu and not dm:
        t = float(m.group(1) or m.group(2)); o = float(mu.group(1))
        if abs(t - o) > 1e-9:
            ok = o >= t
            line = f"Uptime: target {t:g}%, measured {o:g}% -> {'MET' if ok else 'BREACH'}."
            return dict(verdict="Compliant" if ok else "Non-compliant", obligations=[line],
                        summary=("SLA met: measured uptime " if ok else "SLA breached: measured uptime ") + f"{o:g}% vs the {t:g}% commitment" + (", so no service credit applies and the full fee is payable." if ok else ", so the service credit applies."),
                        confidence=0.88)
    if not m or not dm: return None
    t = float(m.group(1) or m.group(2)); down = float(dm.group(1))
    days = 31 if re.search(r"(?i)\b31[- ]day|31d\b", text) else (28 if re.search(r"(?i)\b28[- ]day", text) else 30)
    budget = (100 - t) / 100 * days * 1440; obs = 100 * (1 - down / (days * 1440))
    lines = [f"Uptime: target {t:g}% over {days} days allows {budget:.2f} min downtime; observed {down:g} min = {obs:.4f}% -> {'MET' if down <= budget else 'BREACH'}."]
    ok = down <= budget
    p = re.search(r"(?i)(\d+(?:\.\d+)?)[- ]?(?:hours?|hr|h)\s*P1|P1[^.]*?within\s*(\d+(?:\.\d+)?)\s*(?:hours?|h)", text)
    po = re.findall(r"(?i)(\d+(?:\.\d+)?)\s*-?\s*h(?:ours?)?\b", text)
    if p and len(po) >= 2:
        tgt = float(p.group(1) or p.group(2)); actual = float(po[-1])
        lines.append(f"P1 resolution: target {tgt:g}h, actual {actual:g}h -> {'MET' if actual <= tgt else 'BREACH'}.")
        ok = ok and actual <= tgt
    return dict(verdict="Compliant" if ok else "Non-compliant", obligations=lines,
                summary=("All SLA targets met. " if ok else "SLA breached. ") + lines[0], confidence=0.9)

def calc_minimum_periods(text):
    m = re.search(r"(?i)(?:at least|minimum(?: of)?|no fewer than)\s*([\d,]+)\s*units?\s*(?:each|per|a|every)\s*(quarter|month|year|week)", text)
    if not m: return None
    mn = int(m.group(1).replace(",", "")); per = m.group(2).lower()
    pairs = re.findall(r"([\d,]+)\s*(?:units\s*)?in\s+(Q[1-4](?:\s*\d{4})?|[A-Z][a-z]+(?:\s+\d{4})?|\d{4})", text)
    if len(pairs) < 2: return None
    carry = bool(re.search(r"(?i)carr(?:y|ied)[- ]forward|roll(?:ed)? over", text)) and not re.search(r"(?i)no carr(?:y|ied)[- ]forward|without (?:a )?carr|not .*carr(?:y|ied)[- ]forward", text)
    lines, breach = [], []
    for q, lab in pairs:
        q = int(q.replace(",", ""))
        if q < mn: lines.append(f"{lab}: {q:,} units vs minimum {mn:,} -> SHORTFALL {mn-q:,} ({100*(mn-q)/mn:.0f}% short)"); breach.append((lab, mn - q))
        else: lines.append(f"{lab}: {q:,} units vs minimum {mn:,} -> met (surplus {q-mn:,})")
    asked = re.search(r"(?i)is\s+(Q[1-4]|[A-Z][a-z]+)\s+a breach", text)
    concl = ""
    if breach:
        b0 = breach[0]
        concl = (f"Yes: {b0[0]} is a breach. The minimum is measured each {per}, so the {b0[1]:,}-unit shortfall is fixed at the end of {b0[0]}; "
                 + ("a later surplus can be applied only because the contract allows carry-forward." if carry else
                    "the later surplus does not cure it because the contract has no carry-forward clause."))
    lines.append("Carry-forward: " + ("allowed" if carry else "not provided - each period stands alone"))
    v = "Non-compliant" if breach and not carry else ("Partially compliant" if breach else "Compliant")
    return dict(verdict=v, obligations=lines, summary=concl or f"Every {per} met the {mn:,}-unit minimum.", confidence=0.9)

def calc_minimum(text):
    multi = calc_minimum_periods(text)
    if multi: return multi
    m = re.search(r"(?i)(?:at least|minimum(?: of)?|no fewer than)\s*([\d,]+)\s*units?\s*(?:each|per|a|every)\s*(quarter|month|year|week)", text)
    if not m:
        m2 = re.search(r"(?i)minimum\s*(quarter|month|year|week)ly\s*(?:offtake|purchases?|volume)[^:]*:\s*([\d,]+)\s*units", text)
        if m2: m = type("M", (), {"group": lambda self, i, a=m2: {1: a.group(2), 2: a.group(1)}[i]})()
    al = list(re.finditer(r"(?i)(?:actual purchases|purchases|offtake|units taken|purchased|bought)[^:=.]*?(?:[:=]|\bwas\b)\s*([\d,]+)", text))
    a = al[-1] if al else re.search(r"(?i)(?:actual purchases|purchased|bought)\D{0,30}?([\d,]+)\s*units", text)
    if not m or not a: return None
    mn = int(m.group(1).replace(",", "")); per = m.group(2).lower(); act = int(a.group(1).replace(",", ""))
    carry = bool(re.search(r"(?i)carr(?:y|ied)[- ]forward|roll(?:ed)? over", text))
    if act >= mn:
        return dict(verdict="Compliant", obligations=[f"Buy at least {mn:,} units per {per}: bought {act:,} -> met (surplus {act-mn:,})."],
                    summary=f"Minimum met: {act:,} vs {mn:,} units.", confidence=0.9)
    sh = mn - act; pct = 100 * sh / mn
    price = re.search(rf"(?i)({CUR})\s?(\d[\d,]*(?:\.\d+)?)\s*(?:/|per|each)\s*unit|(\d[\d,]*(?:\.\d+)?)\s*({CUR}|USD|EUR|GBP|INR|AUD|SGD)\s*per unit|\(({CUR}|USD|EUR|GBP|INR|AUD|SGD)\s?(\d[\d,]*(?:\.\d+)?) each\)", text)
    val = ""
    if price:
        g = price.groups(); c = g[0] or g[3] or g[4]; p = float((g[1] or g[2] or g[5]).replace(",", ""))
        c = {"$": "USD", "€": "EUR", "£": "GBP"}.get(c.upper() if c else "USD", c.upper())
        val = f", shortfall value {fmt_money(c, sh * p)}"
    obl = [f"Buy at least {mn:,} units per {per}: bought {act:,} -> shortfall {sh:,} ({pct:.0f}% short){val}.",
           f"Carry-forward: {'allowed by the clause - the shortfall rolls into the next ' + per if carry else 'not provided in the text'}."]
    return dict(verdict="Partially compliant" if carry else "Non-compliant", obligations=obl,
                summary=(f"Shortfall of {sh:,} units ({pct:.0f}%)." + (" It may be made up next " + per + " under the carry-forward." if carry
                         else f" The minimum is measured per {per}, so this is a breach for that period.")), confidence=0.88)

def calc_notice(text):
    m = re.search(r"(?i)(\d+)\s*days'?\s*(?:prior\s*)?(?:written\s*)?notice", text)
    if not m or not re.search(r"(?i)renew", text): return None
    n = int(m.group(1)); ds = dates_in(text)
    if len(ds) < 2: return None
    rm = re.search(r"(?i)renew\w*[^.]*?(?:on|date of)\s+(" + DATE_RE.pattern + ")", text)
    ren = parse_date(rm.group(1)) if rm else ds[0][2]
    sent = [d for _, _, d in ds if d != ren][-1]
    dl = ren - dt.timedelta(days=n); ok = sent <= dl
    return dict(verdict="Compliant" if ok else "Non-compliant",
                obligations=[f"Give {n} days' notice before renewal on {ren.isoformat()}: deadline {dl.isoformat()}; notice given {sent.isoformat()} ({(ren-sent).days} days before) -> {'VALID' if ok else 'LATE'}."],
                summary=f"Notice was {'on time; the agreement ends on ' + ren.isoformat() if ok else 'late; the agreement renews on ' + ren.isoformat()}.", confidence=0.9)

def calc_interest(text):
    """Simple interest on a late invoice, from a stated number of days or from the due date and the payment (or as-of) date."""
    m = re.search(r"(?i)(\d+(?:\.\d+)?)\s?%\s*(?:simple |interest )*(?:per|a|each|/)\s*(month|annum|year)", text) or re.search(r"(?i)(\d+(?:\.\d+)?)\s?%\s*(p\.?a\b)", text)
    o = re.search(r"(?i)(\d+)\s*days\s*(?:past|overdue|late|beyond)", text); mon = money(text)
    ago = None if o else re.search(r"(?i)\b(\d+|" + "|".join(NUMW) + r"|an?) (week|month)s? (?:past due|overdue|late)\b|\b(?:late|overdue|unpaid) (?:by|for) (\d+|" + "|".join(NUMW) + r"|an?) (week|month)s?\b", text)
    if not m or not mon or not re.search(r"(?i)interest|late|overdue|unpaid", text) or re.search(r"(?i)\bcompound", text): return None
    note = ""
    if o: days = int(o.group(1))
    elif ago:  # whole months at a monthly rate need no day count
        w, u = (ago.group(1) or ago.group(3)).lower(), (ago.group(2) or ago.group(4)).lower(); k = 1 if w in ("a", "an") else int(w) if w.isdigit() else NUMW[w]
        if u == "month" and m.group(2).lower() == "month":
            c, amt = mon[0]; rate = float(m.group(1)); it = round(amt * rate / 100 * k, 2); what = "late fee" if re.search(r"(?i)\bfee\b", text) and not re.search(r"(?i)\binterest\b", text) else "interest"
            line = f"{rate:g}% x {k} month{'' if k == 1 else 's'} x {fmt_money(c, amt)} = {fmt_money(c, it)}"
            return dict(verdict="Non-compliant", obligations=[line + ", not compounded."], summary=f"The {what} is {fmt_money(c, it)}: {line}. That is on top of the {fmt_money(c, amt)} and assumes the charge does not compound.", confidence=0.88)
        days = k * (7 if u == "week" else 30)
    else:
        due = re.search(r"(?i)\b(?:due|payable|to be paid)\s+(?:on |by )?(" + DATE_RE.pattern + ")", text); ds = dates_in(text); n = len({(x, y) for x, y in mon})
        if not due or len(ds) != 2 or n != 1 or not re.search(r"(?i)\binterest\b", text): return None
        act = [d for i, _, d in ds if not due.start() <= i < due.end()]; dd = parse_date(due.group(1))
        if len(act) != 1: return None
        days = (act[0] - dd).days; note = f" (due {dd.isoformat()}, counted to {act[0].isoformat()})"
        if days <= 0: return dict(verdict="Compliant", obligations=[f"Due {dd.isoformat()}, paid {act[0].isoformat()}."], summary="It was paid on time, so no late interest is owed.", confidence=0.9)
    rate = float(m.group(1)); c, amt = mon[0]; monthly = m.group(2).lower() == "month"; base, per = (30, "month") if monthly else (365, "year")
    payer = re.search(r"(?i)from\s+(\w+)\s+to\s+(\w+)", text) if o else None; who = payer.group(2) if payer else "The payer"
    if monthly and note and dd.day == act[0].day:  # whole calendar months at a monthly rate
        k = (act[0].year - dd.year) * 12 + act[0].month - dd.month; it = round(amt * rate / 100 * k, 2); line = f"{rate:g}% x {k} month{'' if k == 1 else 's'} x {fmt_money(c, amt)} = {fmt_money(c, it)}"
        return dict(verdict="Non-compliant", obligations=[f"{line}{note}, not compounded."], summary=f"It is {k} month{'' if k == 1 else 's'} late, so the interest owed is {fmt_money(c, it)}: {line}, as simple interest.", confidence=0.87)
    it = round(amt * rate / 100 * days / base, 2)
    return dict(verdict="Non-compliant", obligations=[f"{who}: pay {fmt_money(c, amt)}; {days} days overdue{note}.",
                f"Late interest owed by {who}: {rate:g}%/{per} x {days}/{base} = {fmt_money(c, it)}, as simple interest."],
                summary=f"{who} is {days} days late; interest owed is {fmt_money(c, it)}, as simple interest at {rate:g}% per {per}.", confidence=0.85)

def calc_payment_terms(text):
    """'Payable within 30 days of invoice', with the invoice date and the payment date."""
    m = re.search(r"(?i)\b(?:payable|paid|pay\w*|due)\b[^.;%]{0,40}?\bwithin (\d+) (?:calendar )?days (?:of|from|after) (?:the |receipt of the |receiving the )?(?:date of (?:the )?)?invoice", text)
    ds = dates_in(text); inv = re.search(r"(?i)\binvoice\b[^.;]{0,30}?\b(?:dated|issued|sent|received)\s+(?:on )?(" + DATE_RE.pattern + ")", text)
    if not m or not inv or len(ds) != 2 or re.search(r"(?i)\binterest\b|\bterminat|\bsuspen", text) or not re.search(r"(?i)\bpa(?:id|yment)\b", text[inv.end():]): return None
    a = parse_date(inv.group(1)); b = [d for i, _, d in ds if not inv.start() <= i < inv.end()]
    if len(b) != 1 or b[0] < a: return None
    due = a + dt.timedelta(days=int(m.group(1))); late = (b[0] - due).days
    if re.search(r"(?i)\b(?:not been|not|un)\s?paid\b|outstanding", text): return None
    return dict(verdict="Non-compliant" if late > 0 else "Compliant", obligations=[f"Invoice {a.isoformat()} plus {m.group(1)} days: due {due.isoformat()}. Paid {b[0].isoformat()}."],
                summary=f"Payment was {f'{late} day' + ('' if late == 1 else 's') + ' late' if late > 0 else 'on time'}: it was due by {due.isoformat()} and was made on {b[0].isoformat()}.", confidence=0.9)

def calc_overdue(text):
    o = re.search(r"(?i)(?:unpaid|outstanding|not paid)[^.]*?(\d+)\s*days\s*(?:overdue|late|past due)|(\d+)\s*days\s*overdue", text)
    if not o: return None
    days = int(o.group(1) or o.group(2)); mon = money(text)
    amt = f" of {fmt_money(*mon[0])}" if mon else ""
    lines = [f"Buyer: pay the invoice{amt} within the agreed credit period -> unpaid, {days} days overdue."]
    summ = f"Non-compliant: the invoice{amt} is {days} days overdue."
    if re.search(r"(?i)MSMED", text):
        lines.append("MSMED Act s.15: the buyer must pay within the agreed period, capped at 45 days from acceptance.")
        lines.append("MSMED Act s.16: the BUYER owes the supplier compound interest with monthly rests at three times the RBI bank rate.")
        summ += " Under MSMED Act s.16 the buyer owes compound interest (monthly rests, 3x the RBI bank rate) to the supplier."
    return dict(verdict="Non-compliant", obligations=lines, summary=summ, confidence=0.8)

# ------------------------------------------------------------------ general obligation audit
def obligations_of(terms):
    out = []; last_who = None
    for m in re.finditer(rf"(?i)((?:{CUR})\s?[\d,]+(?:\.\d+)?)\s+(?:is\s+)?payable\s+by\s+(?:the\s+)?([A-Z][\w ]{{0,30}}?)(?:\s+to\s+(?:the\s+)?[A-Z][\w ]{{0,30}}?)?\s+(within[^.;]*|by[^.;]*|on[^.;]*)", terms):
        out.append({"who": m.group(2).strip(), "text": f"pay {m.group(1)} {m.group(3).strip()}", "raw": f"{m.group(2).strip()} shall pay {m.group(1)} {m.group(3).strip()}"})
    for s in split_sents(terms):
        s = re.sub(rf"(?i)\s+and\s+({MODAL})\s+", r"; SUBJ \1 ", s)
        for part in re.split(rf"(?i)\s+and\s+(?=(?:the\s+)?[A-Z][\w ]{{0,30}}\s+{MODAL}\b)|;\s+(?=SUBJ)", s):
            m = re.search(rf"(?i)(?:^|[:,]\s*)((?:the\s+)?[A-Z][A-Za-z&.' ]{{0,40}}?)\s+{MODAL}\s+(.*)", part)
            if not m: continue
            who = re.sub(r"(?i)^the\s+", "", m.group(1)).strip(); body = m.group(2).strip().rstrip(".")
            if who == "SUBJ": who = last_who
            last_who = who
            pieces = re.split(r"\s+and\s+(?=[a-z][\w ]{0,60}?\s+(?:by|no later than|within|before)\b)", body)
            verb = body.split()[0] if body else ""
            for k, pc in enumerate(pieces):
                pc = pc.strip()
                if k and not re.match(r"(?i)(deliver|pay|provide|submit|send|give|complete|return|maintain|keep|release|notify|make)\b", pc):
                    pc = f"{verb} {pc}"
                out.append({"who": who, "text": pc.strip(), "raw": f"{who} shall {pc.strip()}"})
    return out

def due_of(ob, status, eff):
    t = ob["text"]
    m = re.search(r"(?i)(?:by|no later than|before|on or before|due)\s+(" + DATE_RE.pattern + ")", t)
    if m: return parse_date(m.group(1)), "stated date"
    m = re.search(r"(?i)within\s+([a-z-]+(?:\s*\(\d+\))?|\d+)\s+(business\s+)?days?\s+(?:of|after|from|following)\s+(?:the\s+)?([a-z ]+?)(?:[,.;]|$)", t)
    if m:
        n = num(m.group(1)); trig = m.group(3).strip()
        if n is None: return None, None
        key = trig.split()[0].lower()
        # find the trigger date in the status facts
        for sent in re.split(r";|\.\s", facts(status)):
            if re.search(rf"(?i)\b{re.escape(key[:6])}", sent) or (key.startswith("receiv") and re.search(r"(?i)deliver|submit|receiv", sent)):
                ds = dates_in(sent)
                if ds: return ds[0][2] + dt.timedelta(days=n), f"{n} days after {trig} ({ds[0][2].isoformat()})"
        if key in ("signing", "effective", "execution") and eff: return eff + dt.timedelta(days=n), f"{n} days after {trig}"
        return None, f"{n} days after {trig} (anchor date not stated)"
    return None, None

def facts(status):
    status = re.sub(rf"(?i)(status\s+)?(as (?:of|at)\s+(?:{DATE_RE.pattern}))\s*\(?[^:;]*?\)?:?", " ", status)
    status = re.sub(rf"(?i)status\s*\((?:{DATE_RE.pattern})\)\s*:", " ", status)
    return status

def status_of(ob, status):
    status = facts(status)
    if re.match(r"(?i)pay\b", ob["text"]):
        for sent in re.split(r";|\.\s", status):
            if re.search(r"(?i)\bpaid\b|payment|unpaid|outstanding", sent): return sent
        return None
    words = [w for w in re.findall(r"[a-z]{4,}", ob["text"].lower()) if w not in
             ("shall", "deliver", "provide", "within", "after", "days", "each", "with", "from", "that", "this", "their", "will", "must")]
    best, score = None, 0
    for sent in re.split(r";|\.\s|,\s(?=[a-z ]+(?:delivered|paid|submitted|provided|not))", status):
        sc = sum(1 for w in words if w in sent.lower())
        if sc > score: best, score = sent, sc
    if not best:
        if "pay" in ob["text"].lower():
            for sent in re.split(r";|\.\s", status):
                if re.search(r"(?i)pa(id|yment)", sent): best = sent; break
    return best

def audit_general(text):
    terms, status = split_status(text)
    eff = None
    me = re.search(rf"(?i)(?:dated|signed|effective|executed)\s+(?:on\s+)?({DATE_RE.pattern})", terms)
    if me: eff = parse_date(me.group(1))
    obs = obligations_of(terms)
    if not obs:
        return None
    asof = as_of(status, text) if status else None
    if not status or not asof and not re.search(r"(?i)delivered|paid|submitted|provided|outstanding|not yet", status):
        return clause_audit(terms, obs, eff)
    lines, counts, over = [], {"met": 0, "met late": 0, "overdue": 0, "pending": 0, "not met": 0}, []; tardy = []
    for i, ob in enumerate(obs, 1):
        due, basis = due_of(ob, status, eff)
        if due is None and basis and "anchor date not stated" in basis:
            due, basis = due_of(ob, status + ". " + terms, eff)
        st = status_of(ob, status) or ""
        done = None; neg = re.search(r"(?i)not\s+(yet\s+)?(been\s+)?(delivered|provided|paid|submitted|received|arrived)|\bno\b[^.;]{0,40}\b(?:has|have|was|were)\s+(?:been\s+)?(?:submitted|delivered|paid|received|provided)|outstanding|missing|unpaid", st)
        qn = re.search(r"(?i)\b(\d[\d,]*)\s+([a-z]{3,})", DATE_RE.sub(" ", ob["text"]))
        if qn and (qn.group(2).lower()[:3] in ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec") or qn.group(2).lower() in ("days", "day", "business", "hours", "weeks", "months", "years", "calendar", "working")): qn = None
        if qn and st and not neg:
            need = int(qn.group(1).replace(",", "")); noun = qn.group(2).lower()[:5]
            got = re.search(rf"(?i)\b(\d[\d,]*)\s+{noun}", st)
            if got and 0 < int(got.group(1).replace(",", "")) < need and not money(ob["text"]):
                have = int(got.group(1).replace(",", ""))
                tagq = f"SHORT ({have:,} of {need:,} delivered, {need - have:,} missing)"
                if due and asof and asof > due:
                    counts["overdue"] += 1; over.append((i, ob, due, (asof - due).days)); tagq += f", deadline passed {(asof - due).days}d ago"
                else:
                    counts["not met"] += 1
                amt = money(ob["text"]); amt_s = f" [{fmt_money(*amt[0])}]" if amt else ""
                dtxt = f" due {due.isoformat()}" if due else ""
                lines.append(f"OB-{i}: {ob['raw']}{amt_s}{dtxt} -> {tagq}")
                continue
        if st and not neg:
            ds = dates_in(st); done = ds[0][2] if ds else None
            if not done and re.search(r"(?i)delivered|paid|provided|submitted", st): done = "undated"
        amt = money(ob["text"]); amt_s = f" [{fmt_money(*amt[0])}]" if amt else ""
        if done and done != "undated" and due:
            late = (done - due).days
            if late > 0: tardy.append(f"\"{ob['raw'].strip().rstrip('.')}\" was done {late} day{'' if late == 1 else 's'} late, on {done.isoformat()} against {due.isoformat()}")
            tag = "MET" if late <= 0 else f"MET LATE ({late}d)"; counts["met" if late <= 0 else "met late"] += 1
        elif done:
            tag = "MET"; counts["met"] += 1
        elif due and asof:
            if asof > due: tag = f"OVERDUE ({(asof-due).days}d)"; counts["overdue"] += 1; over.append((i, ob, due, (asof - due).days))
            else: tag = f"PENDING ({(due-asof).days}d left)"; counts["pending"] += 1
        elif neg:
            tag = "NOT MET (no fixed deadline)"; counts["not met"] += 1
        else:
            tag = "UNVERIFIED (no status given)"
        dtxt = f" due {due.isoformat()}" if due else (f" due {basis}" if basis else "")
        lines.append(f"OB-{i}: {ob['raw']}{amt_s}{dtxt} -> {tag}")
    if counts["overdue"]: v = "Non-compliant"
    elif counts["not met"] or counts["met late"]: v = "Partially compliant"
    else: v = "Compliant"
    if over:
        s = f"{len(over)} of {len(obs)} obligations OVERDUE as of {asof.isoformat()}: " + "; ".join(f"OB-{i} ({ob['raw']}, due {due.isoformat()}, {d} days late)" for i, ob, due, d in over) + "."
    else:
        s = f"No overdue obligations as of {asof.isoformat() if asof else 'the status date'} ({counts['met']} met, {counts['met late']} met late, {counts['pending']} pending, {counts['not met']} not met)."
        if tardy: s = "; ".join(tardy) + ". " + s
    pays = [money(ob["text"])[0] for ob in obs if money(ob["text"])]
    if pays and len({c for c, _ in pays}) == 1: s += f" Payment total: {fmt_money(pays[0][0], sum(x for _, x in pays))}."
    return dict(verdict=v, obligations=lines, summary=s, confidence=0.85)

COND = re.compile(r"(?i)\b(unless|provided that|except|subject to|if |in the event|only if|notwithstanding|save that)\b")
RIGHT = re.compile(r"(?i)\b(may|is entitled to|has the right to|can|grants?|entitles)\b")
PROHIB = re.compile(r"(?i)\b(shall not|must not|will not|may not|is not permitted to|cannot)\b")
DEADLINE = re.compile(rf"(?i)(within\s+[\w\-() ]+?\s+(?:business\s+)?(?:days?|hours?|weeks?|months?)(?:\s+(?:of|after|from|following|before)\s+[^,.;]+)?|no later than\s+[^,.;]+|by\s+(?:{DATE_RE.pattern})|before\s+[^,.;]+|on or before\s+[^,.;]+|each\s+(?:month|quarter|year|week)|annually|monthly|quarterly)")

def clause_audit(terms, obs, eff):
    """No performance facts: give a complete, plain statement of every duty, right, prohibition,
    deadline and condition, then Unclear (compliance cannot be decided without facts)."""
    lines, n = [], 0
    for s_ in split_sents(terms):
        s_ = s_.strip().rstrip(".;")
        if not s_: continue
        dl = DEADLINE.search(s_); cond = COND.search(s_)
        kind = "prohibition" if PROHIB.search(s_) else ("right" if RIGHT.search(s_) and not re.search(rf"(?i){MODAL}", s_) else
               ("obligation" if re.search(rf"(?i){MODAL}|required|responsible for|liable|payable|is due|are due|to be paid|must be", s_) else ("condition" if cond else "term")))
        m = re.match(r"(?i)^(?:the\s+)?([A-Z][A-Za-z&.' ]{0,40}?)\s+(shall|must|will|may|agrees|is|are|has|undertakes|commits|cannot)\b", s_)
        who = m.group(1).strip() if m else None
        n += 1
        item = f"{n}. {who + ' (' + kind + ')' if who else kind.capitalize()}: {s_}"
        extra = []
        if dl: extra.append(f"deadline: {dl.group(0).strip()}")
        if cond: extra.append(f"condition/exception: {s_[cond.start():].strip()}")
        mon = money(s_)
        if mon: extra.append("amount: " + ", ".join(fmt_money(c, x) for c, x in mon))
        pc = re.findall(r"\d+(?:\.\d+)?\s?%", s_)
        if pc: extra.append("percentage: " + ", ".join(pc))
        if extra: item += " [" + "; ".join(extra) + "]"
        lines.append(item)
    duties = [l for l in lines if "bligation" in l.split(":")[0] or "rohibition" in l.split(":")[0]]
    summ = (f"{len(duties)} obligation(s) and {len(lines) - len(duties)} other term(s) identified" +
            (": " + "; ".join(re.sub(r"^\d+\. ", "", l).split(" [")[0] for l in lines[:6]) if lines else "") +
            ". Verdict is Unclear: the text states the obligations but gives no performance facts (what was delivered or paid, and when) to decide compliance.")
    return dict(verdict="Unclear", obligations=lines, summary=summ, confidence=0.75)

def clauses_of(text):
    terms, _ = split_status(text)
    return [c for c in split_sents(terms) if re.search(rf"(?i){MODAL}|guarantee|capped|minimum|notice|per day|uptime", c)][:6]

TOPICS = [
 (r"confidential|nda|non-disclosure|trade secret",
  ["Use the Confidential Information only for the permitted purpose of the partnership.",
   "Do not disclose it to third parties; share only with employees, advisers or affiliates who need to know and are bound by equivalent confidentiality duties.",
   "Protect it with at least reasonable care (no less than the care used for one's own confidential information).",
   "Return or destroy it on termination or on request, and certify destruction if asked.",
   "Notify the other party promptly of any unauthorised use or disclosure.",
   "Exceptions: information that is public through no fault of the recipient, already known to it, independently developed, or lawfully received from a third party; disclosure required by law is allowed with prompt prior notice and only to the extent required.",
   "Duration: the duty usually survives termination for a fixed period (often 2-5 years) and indefinitely for trade secrets."],
  "Each partner must keep the other's confidential information secret, use it only for the partnership's purpose, limit access to need-to-know people bound by the same duty, and return or destroy it at the end; the standard exceptions are public, already-known, independently developed or legally compelled information (with notice). Breach usually entitles the discloser to an injunction and damages."),
 (r"conflicting deadline|conflict(?:ing)? (?:dates|terms)|inconsistent deadline|two deadlines",
  ["Identify both deadlines and the clauses that set them.",
   "Apply the order-of-precedence clause if the contract has one (e.g. special conditions over general conditions, schedules over the main body or the reverse, as stated).",
   "Otherwise, a specific term prevails over a general one, and a later signed amendment or change order prevails over the earlier document.",
   "Binding duty: perform by the deadline that governs under those rules; where genuinely ambiguous, meet the EARLIER deadline, which complies with both readings.",
   "Exception: an agreed extension, a force majeure event, or the other party's own delay (prevention principle) can move the deadline, usually only if notice is given within the contractual notice period.",
   "Breach outcome: missing the governing deadline is a breach that triggers the stated remedy (liquidated damages, cure notice, or termination right); missing only the non-governing date is not."],
  "The governing deadline is the one chosen by the precedence clause, otherwise the more specific or later-agreed term; the safe course is to perform by the earlier date. Missing the governing deadline without a valid extension, force majeure notice or employer-caused delay is a breach that triggers the contract's remedy (damages, cure period or termination)."),
 (r"rollback|roll back|revers(?:e|al)|refund",
  ["Enforceable duty: restore the prior state (reverse the transaction or refund the amount) when the contractual trigger occurs, e.g. a failed, duplicate or unauthorised transaction.",
   "Deadline: within the period the contract states (commonly a set number of business days from notice or detection); if none is stated, within a reasonable time.",
   "Exception: no duty where the transaction was valid and authorised, or where the claim was raised after the notice window closed.",
   "Breach risk: failing to roll back within the deadline leaves the counterparty exposed to the loss and makes the party liable for that amount plus any interest or service credits."],
  "Conclusion: the provider must reverse the faulty transaction and restore balances within the contractual window after notice; the smallest safe action is to freeze the affected transaction, notify the counterparty in writing, and complete the rollback before the deadline while keeping an audit log."),
 (r"payment|invoice|pay\b|fee",
  ["Payer must pay the invoiced amount within the stated payment term from the invoice or delivery date.",
   "Disputed amounts usually must be notified in writing within a set period; undisputed amounts remain payable.",
   "Late payment typically accrues interest and may allow suspension after notice and a cure period."],
  "The payer owes the undisputed amount by the payment deadline; late payment is a breach that can trigger interest and, after notice and any cure period, suspension or termination."),
 (r"terminat|notice|renew",
  ["A party may terminate only on the stated grounds (convenience, material breach, insolvency) and by giving the required written notice.",
   "Material breach usually requires a cure notice and the cure period to expire before termination.",
   "Notice must be given in the form and to the address the contract specifies, counted back from the effective date."],
  "Termination is valid only if a contractual ground exists and the notice is given in the required form and time; otherwise the purported termination is itself a breach."),
 (r"deliver|milestone|schedule|construction|deadline",
  ["The contractor/supplier must complete each deliverable or milestone by its stated date.",
   "Delay excused only by agreed extension, force majeure (with timely notice) or the other party's delay.",
   "Unexcused delay triggers liquidated damages (subject to any cap) or other stated remedies."],
  "Each milestone is due on its stated date; an unexcused miss is a breach triggering liquidated damages up to the cap or the stated remedy, while a properly notified excusable delay extends the date."),
]

def general_answer(text):
    """The question names no contract text: answer the legal question itself, with the duty,
    deadline, exceptions and breach outcome a reviewer needs, rather than a bare 'Unclear'."""
    t = text.lower()
    hits = [tp for tp in TOPICS if re.search(tp[0], t)]
    if not hits: hits = [TOPICS[-1]]
    pts, summ = [], []
    for _, points, conclusion in hits[:2]:
        pts += points; summ.append(conclusion)
    obligations = [f"{i}. {p}" for i, p in enumerate(pts, 1)]
    given = len(re.findall(r"\d", text)) >= 3  # the clause and facts are there, but no rule could apply them
    summary = ("The figures and dates in the text could not be matched to a clause, so no result is given for them. State the clause, what happened and when in separate sentences. In general: " + " ".join(summ) if given else " ".join(summ) + " No specific contract text or performance facts were supplied, so this states the governing duties and the test for breach; apply it to the actual clause and dates to reach a final verdict.")
    return dict(verdict="Unclear", obligations=obligations, summary=summary, confidence=0.6)

ASKS_DEADLINE = r"(?i)\b(?:last (?:day|date|moment)|latest|deadline|by when|by what|when (?:must|do|does|should|is)|how long (?:do|does|have))\b[^.?]*\?"

def audit(contract: str) -> dict:
    """The audit, with the everyday clauses in clause_engine tried before the generic answers."""
    r = _audit(contract); due = r.get("engine") == "trigger_notices" and len(r.get("missing", [])) == 1 and re.search(r"the date the (.+) was given \(the deadline is (.+)\)$", r["missing"][0])
    if due and re.search(ASKS_DEADLINE, contract):  # the question is the deadline itself
        say = f"The last day for the {due.group(1)} is {due.group(2)}." if ":" not in due.group(2) else f"The {due.group(1)} must be given by {due.group(2)}."
        return {**r, "verdict": "Obligation found", "summary": say, "reason": say, "answer": say + " " + " ".join(r["obligations"]), "missing": [], "confidence": 0.9}
    if r.get("engine") in ("general_answer", "audit_general", "calc_notice", "needs_terms") or r["verdict"] == "Unclear" and re.search(r"(?i)\bwithin (?:\w+ ){1,3}(?:of|after) (?:\w+ )?notice\b|\bhours?'? (?:\w+ )?notice\b", contract or ""):  # the generic readers: a clause read exactly wins
        from clause_engine import clauses
        text = currencies((contract or "").strip()); x = clauses(text)
        if x and (x["verdict"] != "Unclear" or r["verdict"] == "Unclear"): return {**x, "clauses": r["clauses"], "reason": x["summary"], "answer": f"{x['verdict']}: {x['summary']}"}
    return r

def _audit(contract):
    text = currencies((contract or "").strip())
    if not text:
        return {"verdict": "Unclear", "obligations": [], "clauses": [], "summary": "No contract text supplied.", "confidence": 0.0, "reason": "empty input"}
    try:  # outage consequences: credits, notices, termination, liability caps
        from trigger_engine import triggers
        r = triggers(text)
    except Exception:
        r = None
    if r:
        r.update(clauses=clauses_of(text), reason=r["summary"], answer=f"{r['verdict']}: {r['summary']}")
        return r
    for f in (calc_ld_money, calc_ld, calc_sla, calc_minimum, calc_notice, calc_interest, calc_payment_terms, calc_overdue, audit_general):
        try:
            r = f(text)
        except Exception as e:  # never fail the call on a parsing edge case
            r = None
        if r:
            r["clauses"] = clauses_of(text)
            r["reason"] = r["summary"]
            r["answer"] = f"{r['verdict']}: {r['summary']}"
            r["engine"] = f.__name__
            return r
    if re.search(r"(?i)\b(?:I|we|my|our|me|us)\b", text) and not re.search(r"(?i)\b(?:contracts?|clauses?|agreements?|terms|credits?|damages|sla|warranty|milestones?|shall|must|applies|penalt\w+)\b|\d\s?%", text):
        need = "the clause that covers this, and what happened and when"  # someone describing their own situation, with no terms to work from
        say = f"This depends on the agreement, and none was given. Still needed: {need}. Paste that part of the agreement and add the dates."
        return {"verdict": "Unclear", "obligations": [], "clauses": [], "summary": say, "reason": say, "answer": f"Unclear: {say}", "missing": [need], "confidence": 0.8, "engine": "needs_terms"}
    r = general_answer(text)
    r.update(clauses=clauses_of(text), reason=r["summary"], answer=f"{r['verdict']}: {r['summary']}", engine="general_answer")
    return r
