"""Can this purchase still be returned, until when, and at what cost?

Uses the policy given in the text. If none is given and the shop is one of those in returns_data.py, it uses the
shop's published policy and says when that page was read. Dates and fees are computed in code.
"""
import datetime as dt, re
from dates import spoken_dates, add, business_days, count, day_count, fmt_money, found_dates, lengths, money, plural, say, sentences
from engine import currencies
from returns_data import SHOPS

BACK = r"return(?:s|ed|ing|able)?|refund(?:s|ed|able)?|exchang\w+|send (?:it |them )?back|sent back|bring (?:it |them )?back|money back"
NOT_WINDOW = re.compile(r"(?i)refunds? (?:\w+ ){0,3}(?:processed|issued|paid|made|take|takes|arrive)|process\w*|(?:refund|credit) (?:is|are|will be)|credited|warranty|faulty|defect")
START = [("delivery", r"deliver\w*|receipt\b|receiv\w+|arriv\w+|collect\w+"), ("shipping", r"ship\w*|dispatch\w*|sent out|posted"), ("purchase", r"purchas\w*|bought|buy|order(?:ed)?|sale date|invoice")]
BOUGHT = [("delivery", r"deliver(?:ed|y)|receiv\w+|arriv\w+|came\b|turned up|got it|collected"), ("shipping", r"shipped|dispatched"), ("purchase", r"bought|purchased|ordered|order (?:was )?placed|picked (?:it )?up|paid")]
NOW = r"today|now|currently|want(?:s|ed)? to return|return(?:s|ed|ing)?|brought (?:it |them )?back|sent (?:it |them )?back|take(?:n)? (?:it |them )?back"
OPENED = r"(?i)(?<!un)(?<!not )(?<!never )(?<!not been )(?<!if )(?<!unless )\bopened\b|seal (?:was |is |has been )?broken|out of (?:the|its) box|unboxed"
SEALED = r"(?i)\bunopened\b|never (?:been )?opened|not (?:been )?opened|still sealed|factory[- ]sealed|\bsealed\b"
WORN = r"(?i)\b(?:was|were|has been|have been|is|are|I|she|he|they|and|already)\s+(?:\w+ )?(?:worn|used|washed)\b(?! to)|\bwore\b"
RULEISH = r"(?i)\b(?:must|may|can(?:not)?|only|policy|accept\w*|allow\w*|eligible|within|returns? (?:is|are)|non-?returnable|final sale|if (?:it|the item)|items?|days? of|\d+[- ]day)\b"
FACTISH = r"(?i)\b(?:I|my|we|she|he|they|customer|buyer|shopper|this (?:item|order|product)|it) (?:\w+ )?(?:bought|purchased|ordered|received|opened|wore|used|has|have|was|want\w*|is|got|shipped|arrived|returned|tried)|\bago\b|\btoday\b|\b(?:bought|purchased|ordered|delivered|received|shipped|returned) (?:on|\d|it on)\b|\?"

def _shop(t):
    for s in SHOPS:
        if s["name"] == "Target" and not re.search(r"\bTarget\b|(?i:\b(?:retailer|store|shop|at|from)\W+target\b)", t): continue  # "target" is also an ordinary word
        if re.search(rf"(?i)\b(?:{s['names']})", t): return s
    return None

def _windows(t):
    """Return windows stated in the text: [(days or None, number, unit, business, start, kind, sentence)]."""
    out = []
    for s in sentences(t):
        for part in re.split(r"(?i);|,? (?:but|while|whereas) |, (?=(?:un)?opened|and (?:un)?opened)", s):
            if NOT_WINDOW.search(part) and not re.search(r"(?i)return\w* (?:\w+ ){0,6}within|within[^.]{0,40}\breturn", part): continue
            back = re.search(r"(?i)\b(?:allows?|gives?|offers?)\b[^.;]{0,30}\b(?:from|of|after) (?:the )?(?:delivery|receipt|purchase)", part) and re.search(rf"(?i)\b(?:{BACK}|send it back)\b", t) or re.search(rf"(?i)\b(?:{BACK}|accepts? (?:only )?(?:un)?opened|only accepts?)\b", part) or re.search(r"(?i)\bpolicy\b[^.;\d]{0,15}\d+[ -]?(?:\w+ )?days?\b", part) or (out and re.search(r"(?i)opened|sealed|\bitems\b", part))
            if not back: continue
            for a, b, n, unit, biz in lengths(part):
                tail = part[b:b + 45]; head = part[max(0, a - 40):a]
                if re.match(r"(?i)\s*(?:ago|later|old|after (?:I|she|he|they|we|the customer|buying|the purchase was)|have passed|had passed|since)", tail): continue
                if unit == "hour" and n > 96: continue
                if not (re.search(r"(?i)(?:within|up to|for|in|under|have|has|is|of|a|an|the|accepts?|offers?|allows?|gives?|window|policy|period|returns?|:)\s*(?:a |the |first |maximum of |its |our |their )*$", head) or re.match(r"(?i)[ -]*(?:return|refund|exchange|money|window|policy|period|change)", tail) or a == 0): continue
                after = part[b:]
                start = next((k for k, r in START if re.search(rf"(?i)\b(?:of|from|after|following|since)\s+(?:the |your |its )?(?:date of |day of |day you |original )?(?:\w+ )?(?:{r})", after)), None)
                kind = "opened" if re.search(r"(?i)(?<!un)\bopened\b", part) and not re.search(r"(?i)unopened", part) else "sealed" if re.search(r"(?i)unopened|sealed", part) else ""
                out.append((n, unit, biz, start, kind, s))
    return out

def _fee(t, price):
    """The restocking fee clause: (rate, (currency, amount), only if opened, words)."""
    m = re.search(r"(?i)(?:[^.;]|\.(?=\d))*\b(?:re-?stocking|handling|return) (?:fee|charge)(?:[^.;]|\.(?=\d))*", t)
    if not m or re.search(r"(?i)\bno (?:re-?stocking|handling|return) (?:fee|charge)|without a (?:re-?stocking|return)", m.group(0)): return None
    clause = m.group(0).strip()
    opened = bool(re.search(r"(?i)(?<!un)\bopened\b", clause)) and not re.search(r"(?i)unopened", clause)
    p = re.search(r"(\d+(?:\.\d+)?)\s?(?:%|per ?cent)", clause)
    if p: return float(p.group(1)), None, opened
    c = money(clause)
    return (None, c[0], opened) if c and "?" not in clause else None

def damage_claim(t, today):
    """A policy with a separate, usually shorter, window for goods that arrive damaged. None if there is none, or nothing arrived damaged."""
    ss = [p for s in sentences(t) for p in re.split(r";\s*", s)]
    rule = next((s for s in ss if re.search(r"(?i)\b(?:damage|damaged|breakages?|broken|faulty|defects?|defective|missing)\b", s) and re.search(r"(?i)\b(?:report|claim|notify|tell|contact)\w*\b", s) and re.search(r"(?i)\b(?:within|in|have)\b", s) and lengths(s)), None)
    if not rule or not re.search(r"(?i)\b(?:arrived|came|was delivered|turned up|received(?: it)?)\b[^.;]{0,25}\b(?:cracked|broken|damaged|smashed|chipped|dented|torn|faulty|shattered|scratched)|\b(?:cracked|broken|damaged|smashed|chipped|dented|shattered) (?:on arrival|when it arrived)", t.replace(rule, " ")): return None
    _, _, n, unit, biz = lengths(rule)[0]; ds = [(a, d) for a, _, d, _ in found_dates(t, today)]
    got = next((d for a, d in ds if re.search(r"(?i)\b(?:deliver\w*|arriv\w*|receiv\w*)[^.;,]{0,20}$", t[max(0, a - 40):a])), None)
    told = next((d for a, d in ds if d != got and re.search(r"(?i)\b(?:report\w*|claim\w*|told|contact\w*|notif\w*|today is|it is(?: now)?|emailed|wrote)[^.;,]{0,25}$", t[max(0, a - 45):a])), None)
    if not got or unit == "hour": return None
    known = told is not None; told = told or today; last = add(got, n, unit, biz); late = (told - last).days; remedy = re.search(r"(?i)\bfor (?:a |an )?((?:free |full )?(?:replacement|refund|repair|exchange)[^.;,]*)", rule); remedy = remedy.group(1).strip() if remedy else "the damage remedy"
    lines = [f"It was delivered on {say(got)}, so damage had to be reported by {say(last)}."]; missing = []
    if late <= 0: return _out(None, day_count(n, unit), [rule], True, ["the policy in the request"], "Returnable", " ".join(lines + [f"{'Reported' if known else 'Today,'} {say(told)} {'is' if known else 'that is'} in time, so the damage terms apply: {remedy}."]).replace("Reported ", "A report on "), 0.9, [], last)
    lines.append(f"A report on {say(told)} is {plural(late, 'day')} late, so the policy no longer gives {'the ' if not remedy.startswith('the') else ''}{remedy}.")
    rest = next((s for s in ss if s != rule and re.search(rf"(?i)\b(?:{BACK})\b", s) and lengths(s) and not s.endswith("?")), None); end = None; ok = False
    if rest:
        _, _, k, u, bz = lengths(rest)[0]
        if u != "hour":
            end = add(got, k, u, bz); ok = told <= end; pays = re.search(r"(?i)\b(?:buyer|customer|you|shopper)s? pays?[^.;,]*", rest)
            lines.append(f"The ordinary return is {'still open' if ok else 'closed too'}: {plural(k, u)} ran to {say(end)}" + (f", and {pays.group(0).strip()}." if ok and pays else "."))
            if ok: missing.append("whether the shop accepts a damaged item as an ordinary return")
    lines.append("Your legal rights on goods that arrive damaged may still apply whatever the shop's own window says.")
    return _out(None, day_count(k, u) if end else day_count(n, unit), [rule] + ([rest] if rest else []), True, ["the policy in the request"], "Returnable" if ok else "Not returnable", " ".join(lines), 0.88, missing, end or last)

def credit_after(t, today):
    """'Full refund for 14 days, store credit after that': which one applies now."""
    m = re.search(r"(?i)\b(?:store credit|credit note|exchange|voucher|gift card)s?\b[^.;,]{0,25}\b(after|beyond)\b", t)
    if not re.search(r"(?i)\brefund\b", t): return None
    two = re.search(r"(?i)[^.;]*\brefund\b[^.;]*\bexchange\b[^.;]*", t)
    if not m and two and len(w := [x for x in lengths(t) if two.start() <= x[0] < two.end() and x[3] != "hour"]) == 2:  # '14 days for a refund and 30 days for an exchange'
        got = next((d for a, _, d, _ in found_dates(t, today) if re.search(r"(?i)\b(?:bought|purchased|delivered|received|arrived|ordered)[^.;]{0,20}$", t[max(0, a - 40):a])), None); ago = next((x for x in lengths(t) if re.match(r"(?i)\s*ago", t[x[1]:x[1] + 6])), None)
        if ago: got = add(today, -ago[2], ago[3], ago[4])
        if not got: return None
        ref, exc = add(got, w[0][2], w[0][3], w[0][4]), add(got, w[1][2], w[1][3], w[1][4]); rule = [two.group(0).strip()]
        if today <= ref: return _out(None, day_count(w[0][2], w[0][3]), rule, True, ["the policy in the request"], "Returnable", f"Yes, for a refund until {say(ref)}" + (f", and for an exchange until {say(exc)}." if exc > ref else "."), 0.87, [], ref)
        if today <= exc: return _out(None, day_count(w[1][2], w[1][3]), rule, True, ["the policy in the request"], "Returnable", f"An exchange, not a refund. The refund window closed on {say(ref)}, and an exchange is open until {say(exc)}.", 0.87, [], exc)
        return _out(None, day_count(w[1][2], w[1][3]), rule, True, ["the policy in the request"], "Not returnable", f"Neither. The refund window closed on {say(ref)} and the exchange window on {say(exc)}.", 0.87, [], exc)
    if not m: return None
    L = [x for x in lengths(t) if x[0] >= m.start() and x[0] - m.end() < 6] or [x for x in lengths(t) if x[0] < m.start()][:1]; since = next((x for x in lengths(t) if re.match(r"(?i)\s*ago", t[x[1]:x[1] + 6])), None)
    if not L or L[0][3] == "hour" or L[0] == since: return None
    _, b, n, u, biz = L[0]; got = next((d for a, _, d, _ in found_dates(t, today) if re.search(r"(?i)\b(?:bought|purchased|delivered|received|arrived|ordered)[^.;]{0,20}$", t[max(0, a - 40):a])), None)
    if since: got = add(today, -since[2], since[3], since[4])
    if not got or len([x for x in lengths(t) if x != since and x[3] != "hour"]) != 1: return None
    last = add(got, n, u, biz); word = re.sub(r"s$", "", re.match(r"(?i)(?:store credit|credit note|exchange|voucher|gift card)", m.group(0)).group(0).lower()); ok = today <= last; rule = next(s for s in sentences(t) if m.group(0) in s)
    return _out(None, day_count(n, u), [rule], True, ["the policy in the request"], "Returnable", (f"Yes, for a full refund until {say(last)}. After that it is {word} only." if ok else f"Yes, but for {word}, not a refund. The full refund ran for {plural(n, u)}, to {say(last)}, and today is {say(today)}."), 0.85, [], last if ok else None)

def until_date(t, today):
    """A shop that takes returns until a named date."""
    m = re.search(r"(?i)\b(?:returns?|refunds?|bring (?:it|them) back)\b[^.;?]{0,30}\b(?:until|by|up to|no later than|before)\s+(?:the )?", t)
    if not m: return None
    full = found_dates(t, today); end = next((d for a, _, d, _ in full if a == m.end()), None)
    if not end or lengths(t): return None
    seg = next(((a, y) for a, _, _, y in full if a == m.end())); others = [d for a, _, d, _ in full if a != m.end()]
    if not seg[1] and others and end < max(others) and (max(others) - end).days > 200: end = end.replace(year=end.year + 1)
    when = next((d for a, _, d, _ in full if a != m.end() and re.search(rf"(?i)\b(?:{NOW}|return(?: it| them)?(?: on)?|on)\s*$", t[max(0, a - 25):a]) and not re.search(r"(?i)(?:arrived|delivered|bought|purchased|received|ordered) (?:\w+ )?on\s*$", t[max(0, a - 30):a])), today); ok = when <= end
    return _out(None, None, [next(s for s in sentences(t) if m.group(0).strip() in s)], True, ["the policy in the request"], "Returnable" if ok else "Not returnable", f"{'Yes' if ok else 'No'}. Returns are taken until {say(end)}, and {say(when)} is " + ("in time." if ok else f"{plural((when - end).days, 'day')} too late."), 0.87, [], end)

CASH = r"(?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|[$€£₹])\s?\d[\d,]*(?:\.\d+)?"
GOT = r"(?i)\b(?:got|picked (?:it |them )?up|collected|came|turned up|landed)\b(?! (?:back|rid))"  # everyday words for buying or receiving
def _check_return(text, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    t = re.sub(r"[ \t]+", " ", spoken_dates(currencies(text.replace("’", "'")), today)).strip(); shop = _shop(t); x = damage_claim(t, today) or credit_after(t, today) or (None if shop else until_date(t, today))
    if x: return x
    facts = " ".join(s for s in sentences(t) if re.search(FACTISH, s) or len(s.split()) < 4) or t
    wins = _windows(t); lines = []; missing = []; src = []; verified = False
    opened = bool(re.search(OPENED, facts)) and not re.search(SEALED, re.sub(r"(?i)[^.;]*\b(?:must|only|if)\b[^.;]*", "", facts))
    prices = [m for s in sentences(t) for m in money(re.sub(r"(?i)[^,.;]*\b(?:fee|charge)\b[^,;]*", "", s))]
    price = prices[0] if prices else None
    n = unit = biz = start = deadline = None; conditions = []; fee = None; inclusive = False

    if wins:
        kind = "opened" if opened else "sealed"
        pick = [w for w in wins if w[4] == kind] or [w for w in wins if not w[4]] or (wins if not opened else [])
        if pick: n, unit, biz, start, _, clause = pick[0]; conditions = [clause]
        elif opened: return _out(shop, None, conditions + [wins[0][5]], True, ["the text"], "Not returnable", f"The policy only gives a window for unopened items, and this one was opened. {wins[0][5]}", 0.8)
        src = ["the policy in the request"]; verified = True; fee = _fee(t, price)
    elif shop:
        src = [shop["url"]]; verified = True; conditions = list(shop["conditions"]); n, unit, biz, start = shop["days"], "day", False, None
        rest = re.sub(rf"(?i)\b(?:{shop['names']})\b(?: store)?", " ", t)
        for words, d, label in shop["exceptions"]:
            if re.search(rf"(?i)\b(?:{words})\b", rest): n = d; lines.append(f"{shop['name']} gives {plural(d, 'day')} for {label}."); break
        if opened and shop.get("opened_days"): n = shop["opened_days"]
        mem = shop.get("members")
        if mem and re.search(rf"(?i){mem[0]}", t): n = n + 30 if mem[1] == "+30" else max(n, mem[1]) if not lines else n; lines.append(f"{mem[2]} get {'30 extra days' if mem[1] == '+30' else plural(mem[1], 'day')}.")
        for words, amt, label in shop.get("fee", []):
            if re.search(rf"(?i)\b(?:{words})\b", rest): fee = (amt if isinstance(amt, (int, float)) else None, amt if isinstance(amt, tuple) else None, True); conditions.append(f"Restocking fee of {f'{amt}%' if fee[0] else fmt_money(*amt)} for {label}"); break
        inclusive = shop.get("inclusive", False)
        nv = shop.get("never") and re.search(rf"(?i)\b(?:{shop['never']})\b", rest)
        if nv: return _out(shop, 0, conditions, True, src, "Not returnable", f"{shop['name']} does not take back {nv.group(0).lower()} for a change of mind, going by the policy page read on {shop['read']}. Faulty goods are different.", 0.8)
    else:
        f = re.search(r"(?i)[^.;]*\b(?:final[- ]sale|all sales (?:are )?final|(?:sale|clearance|discounted|reduced)(?: items?| goods| purchases)? (?:is|are) (?:all )?(?:final|non-?returnable|not returnable)|non-?returnable|no returns?|no refunds?)\b[^.;?]*(?=[.;]|$)", t)
        if f and (re.search(r"(?i)\ball sales\b|\bno (?:returns?|refunds?)\b(?! on)", f.group(0)) or re.search(r"(?i)\b(?:sale|clearance|discounted|reduced|final)\b", " ".join(s for s in sentences(facts) if f.group(0).strip() not in s))):
            return _out(None, None, [f.group(0).strip()], True, ["the policy in the request"], "Not returnable", f"No, not for a change of mind: the shop's rule is \"{f.group(0).strip()}\". A faulty or misdescribed item is different, and in the UK and EU most online orders can be cancelled within 14 days of delivery whatever the shop says.", 0.8, ["whether it was bought online, and in which country"])
        bar = re.search(r"(?i)\b(?:no returns?|no refunds?|(?:do not|don't|cannot|can't) (?:accept returns?|take back|return))(?: or exchanges?)? (?:on|for|of) ([^.;:]+?)(?=,? (?:everything|all other|other|anything)\b|[.;:]|$)", t)
        if bar:
            stem = {w[:4] for w in re.findall(r"[a-z]{4,}", bar.group(1).lower())} - {"item", "good", "prod", "sale"}; mine = " ".join(s for s in sentences(t) if bar.group(0) not in s).lower()
            hit = next((w for w in re.findall(r"[a-z]{4,}", mine) if w[:4] in stem), None)
            if hit: return _out(None, None, [bar.group(0).strip()], True, ["the policy in the request"], "Not returnable", f"No, not for a change of mind: the policy says \"{bar.group(0).strip()}\", and that covers this {hit}. A faulty item is different.", 0.85)
        return _out(None, None, [], False, [], "Unclear", "No return window is stated and the shop's policy is not one we hold.", 0.3, ["the shop's return policy, or its name if it is a large US, UK or Australian shop"])

    final = re.search(r"(?i)[^.;]*\b(?:final[- ]sale|all sales (?:are )?final|non-?returnable|not returnable|(?:cannot|can't|can not|may not) be returned|no returns?)\b[^.;]*", t)
    if final and wins:
        goods = {w for w in re.findall(r"[a-z]{4,}", final.group(0).lower())} - {"final", "sale", "sales", "items", "item", "cannot", "returned", "return", "returns", "returnable", "that", "have", "been", "marked", "goods", "products", "unless", "with", "after", "purchased", "purchase", "days", "within", "will", "when", "which", "they", "from", "were", "their", "only"}
        others = " ".join(s for s in sentences(facts) if final.group(0).strip() not in s).lower()
        if re.search(r"\bfinal[- ]sale|clearance", others) and re.search(r"(?i)final|clearance", final.group(0)) or any(re.search(rf"\b{re.escape(w.rstrip('s'))}s?\b", others) for w in goods):
            return _out(shop, day_count(n, unit) if n else None, conditions + [final.group(0).strip()], True, src, "Not returnable", f"The policy rules this item out: \"{final.group(0).strip()}\".", 0.85)

    # what happened, and when
    ds = found_dates(t, today); ago = None; bought = {}; back = None
    for a, b, d, _ in ds:
        if re.match(r"(?i)\s*(?:(?:return |refund )?policy|terms|capture|version|snapshot|page|copy)\b", t[b:b + 30]): continue  # the date of the policy, not of the purchase
        near = t[max(0, a - 45):a]; near = re.split(r"[.;]|, (?:and|then) | and ", near)[-1]
        ev = next((k for k, r in sorted(BOUGHT, key=lambda x: -max([m.start() for m in re.finditer(rf"(?i)\b(?:{x[1]})", near)] or [-1])) if re.search(rf"(?i)\b(?:{r})", near)), None)
        r = re.search(rf"(?i)\b(?:{NOW})\b[^.;]*$", near)
        if r and (not ev or r.start() > max(m.start() for k, x in BOUGHT if k == ev for m in re.finditer(rf"(?i)\b(?:{x})", near))): back = d
        elif re.search(r"(?i)\b(?:today is|it is(?: now)?|as of|on)\s*$", near) and not ev and not re.search(GOT, near): back = d
        elif ev: bought.setdefault(ev, d)
        else: bought.setdefault("purchase", d) if not bought else None
    for a, b, k, u, bz in lengths(t):
        tail, head = t[b:b + 60], t[max(0, a - 60):a]; head = re.split(r"[.;,]", head)[-1]
        if re.match(r"(?i)\s*(?:ago|have passed|had passed|later|after|since)", tail) and u != "hour" and not re.match(r"(?i)\s*(?:after|since) (?:the )?(?:purchase|delivery|receipt|date|shipping|shipment|buying the)", tail) or re.match(r"(?i)\s*(?:after|since) (?:the )?(?:purchase|delivery|receipt|buying)", tail) and re.search(r"(?i)returned|return(?:ing)? (?:it|them)|is it|brought", head) or shop and not wins and u != "hour" and re.search(r"(?i)\breturn\w*\b[^.;]{0,50}\bafter\s*$", head) and re.match(r"(?i)\s*(?:[.?!,]|$)", tail):
            ev = next((e for e, r in BOUGHT if re.search(rf"(?i)\b(?:{r})", head) or re.match(rf"(?i)\s*(?:after|since) (?:the )?(?:{r})", tail)), "purchase"); ago = (k, u, bz, ev); break
    pretty = {"delivery": "it was delivered", "shipping": "it was shipped", "purchase": "it was bought"}
    window_from = start or ("delivery" if shop and re.search(r"deliver|receive", shop["start"]) and "delivery" in bought else None)
    ev = window_from if window_from in bought else next((e for e in ("delivery", "purchase", "shipping") if e in bought), None)
    days = day_count(n, unit) if n else None
    if ev:
        base = bought[ev]; back_known = back is not None; back = back or today
        if ago and not back_known: back = add(base, *ago[:3])
        hol = shop and not wins and shop.get("holiday")
        if n:
            deadline = add(base, n - (1 if inclusive else 0), unit, biz)
        if hol and hol[0] <= base <= hol[1]:
            exc = hol[3] and re.search(rf"(?i)\b(?:{hol[3]})\b", re.sub(rf"(?i)\b(?:{shop['names']})\b", " ", t))
            end = hol[2] if not exc else shop["holiday_except"][1] if shop.get("holiday_except") else None
            if end and (deadline is None or end > deadline): deadline = end; lines.append(f"{shop['name']}'s holiday policy covers this purchase: returns are taken until {say(end)}.")
        if deadline:
            left = (deadline - back).days; ok = left >= 0
            lines.insert(0, f"{pretty[ev][0].upper() + pretty[ev][1:]} on {say(base)}, so the last day to return it {'is' if deadline >= today else 'was'} {say(deadline)}.")
            lines.append(f"{'Returned on' if back_known else 'On'} {say(back)} it is {'in time, with ' + plural(left, 'day') + ' to spare' if left > 0 else 'in time, on the last day' if ok else plural(-left, 'day') + ' late'}.")
        else: ok = None
        if window_from and ev != window_from: missing.append(f"the {window_from} date, because the window runs from {window_from}")
    elif ago:
        k, u, bz, e = ago
        if n and unit == u and biz == bz: ok, over = k <= n, k - n; more = plural(abs(over), ("business " if biz else "") + u)
        elif n and not (biz or bz):
            x = day_count(k, u) or k * 30.4; y = day_count(n, unit) or n * 30.4; ok, over = x <= y, x - y; more = f"about {plural(round(abs(over)), 'day')}"
        else: ok = None
        if ok is None and n: missing.append("the exact dates")
        elif n:
            lines.insert(0, f"{pretty[e][0].upper() + pretty[e][1:]} {plural(k, ('business ' if bz else '') + u)} ago and the window is {plural(n, ('business ' if biz else '') + unit)}, so it is {'in time, with ' + more + ' to spare' if ok and over else 'in time, on the last day' if ok else more + ' too late'}.")
            if start and e != start: missing.append(f"the {start} date, because the window runs from {start}")
            if e == "shipping" and not start: missing.append("the delivery date, if the window runs from delivery")
            if shop and not wins and shop.get("holiday"):
                h = shop["holiday"]; base = add(today, -k, u) if u != "month" else add(today, -k, "month")
                exc = h[3] and re.search(rf"(?i)\b(?:{h[3]})\b", re.sub(rf"(?i)\b(?:{shop['names']})\b", " ", t))
                if not ok and h[0] <= base <= h[1] and today <= h[2] and not exc: ok = True; lines = [f"The ordinary {plural(n, unit)} have passed, but {shop['name']}'s holiday policy covers this purchase: returns are taken until {say(h[2])}."]
    else: ok = None

    worn = re.search(WORN, facts); rule = re.search(r"(?i)\b(?:unworn|unused|unwashed|not (?:been )?(?:worn|used)|original condition|new condition)\b", " ".join(conditions) + " " + t)
    needs_sealed = wins and re.search(r"(?i)\b(?:must (?:be|remain) (?:\w+ ){0,3}(?:unopened|sealed)|unopened (?:items|products) only|only (?:accept\w* )?(?:unopened|sealed)|opened (?:\w+ )?(?:cannot|can't|are not|may not))", t)
    tags = re.search(r"(?i)\b(?:cut|removed|took|taken|ripped|tore|lost|threw)\b[^.;?]{0,25}\btags?\b(?: off| away)?|\bwithout (?:the |its )?tags?\b|\bno tags?\b|\btags? (?:are|is|have been|were|was) (?:off|gone|removed|missing|cut)", facts)
    if ok and tags and re.search(r"(?i)\btags? (?:still )?(?:on|attached|in place|intact)|\bwith (?:the |all |its |original )*tags?\b", " ".join(conditions) + " " + t.replace(tags.group(0), "")): return _out(shop, days, conditions, verified, src, "Not returnable", " ".join(lines) + " But the policy needs the tags on, and they are off.", 0.85, missing, deadline)
    box = re.search(r"(?i)\b(?:threw|thrown|lost|binned|recycled|no longer have|don't have|without|do not have)\b[^.;?]{0,20}\b(?:box|packaging|package)\b", t)
    if ok and box and re.search(r"(?i)\boriginal (?:box|pack\w*)|\bin (?:its|the) (?:box|packaging)", " ".join(conditions) + " " + t.replace(box.group(0), "")): return _out(shop, days, conditions, verified, src, "Not returnable", " ".join(lines) + " But the policy needs the original packaging, and it is gone. The shop may still agree if you ask.", 0.83, missing, deadline)
    slip = re.search(r"(?i)\b(?:threw away|lost|binned|no longer have|don't have|without|do not have)\b[^.;?]{0,14}\b(?:receipt|proof of purchase)\b", t); asks = t.replace(slip.group(0), "") if slip else ""
    if ok and slip and re.search(r"(?i)\b(?:with|need\w*|requir\w*|must (?:have|show|bring)|original|valid|show(?:ing)?|keep)\b[^.;?]{0,14}\b(?:receipt|proof of purchase)\b", asks): return _out(shop, days, conditions, verified, src, "Not returnable", " ".join(lines) + " But the policy asks for the receipt. Without one the shop can refuse, so ask whether a bank statement or order email will do.", 0.8, missing, deadline)
    if ok and worn and rule: return _out(shop, days, conditions, verified, src, "Not returnable", " ".join(lines) + " But the policy needs it unused, and it has been used or worn.", 0.8, missing, deadline)
    if ok and opened and needs_sealed: return _out(shop, days, conditions, verified, src, "Not returnable", " ".join(lines) + " But the policy needs it unopened, and it was opened.", 0.85, missing, deadline)
    cost = None
    if fee and ok is not False and (opened or not fee[2]):
        rate, flat, _ = fee
        if flat: cost = flat; lines.append(f"A fee of {fmt_money(*flat)} applies.")
        elif price: cost = (price[0], round(price[1] * rate / 100, 2)); lines.append(f"The fee is {rate:g}% of {fmt_money(*price)}, which is {fmt_money(*cost)}, leaving a refund of {fmt_money(price[0], price[1] - cost[1])}.")
        else: lines.append(f"A fee of {rate:g}% of the price applies."); missing.append("the price, to work out the fee")
        if opened and fee[2] and wins: lines.append("The fee applies because it was opened.")
    elif fee and not re.search(SEALED, facts) and ok is not False: lines.append("A restocking fee applies if it was opened."); missing.append("whether it was opened")
    post = re.search(r"(?i)\b(?:buyer|customer|you|shopper|I)s? (?:must |have to |has to )?pays?\b[^.;?]{0,20}\b(?:return (?:postage|shipping)|postage|shipping)[^.;?]*", t)
    if post and wins and ok and not cost:
        z = money(post.group(0)); paid = [m for m in prices if m not in z]
        if z and paid and z[0][0] == paid[0][0]: lines.append(f"You pay the return postage of {fmt_money(*z[0])}, so of the {fmt_money(*paid[0])} you keep {fmt_money(z[0][0], round(paid[0][1] - z[0][1], 2))}.")
        elif z: lines.append(f"You pay the return postage of {fmt_money(*z[0])}.")
    ship = re.search(r"(?i)[^.;]*\bshipping\b[^.;]*\b(?:not refund\w*|non-?refund\w*|not returned)|[^.;]*\b(?:not|no) refund[^.;]*\bshipping\b[^.;]*", t)
    if ship and wins and ok:
        z = next((m for m in re.finditer(r"(?i)((?:USD|EUR|GBP|AUD|CAD|INR|SGD|NZD|[$€£₹])\s?\d[\d,]*(?:\.\d+)?) (?:for )?(?:shipping|postage|delivery)", t)), None)
        lines.append(f"The original shipping{' of ' + fmt_money(*money(z.group(1))[0]) if z else ''} is not refunded.")
    if wins and ok is False and re.search(r"(?i)(?:box|parcel|label|sticker|slip|packaging) (?:also )?says", t): lines.append("The wording on the box does not extend the window.")
    name = shop["name"] if shop else "The shop"
    if n and not wins:
        lines.insert(0, f"{name}{' (' + shop['region'] + ')'} allows {plural(*shop['span']) if shop.get('span') and n == shop['days'] else plural(n, unit)} from {shop['start']}, going by its page read on {shop['read']}.")
    hol = shop and not wins and shop.get("holiday")
    if hol and ok is None and (re.search(r"(?i)holiday|christmas|festive|extend|extension", t)): lines.append(f"Holiday extension: purchases from {say(hol[0])} to {say(hol[1])} can be returned until {say(hol[2])}" + ("" if not hol[3] else ", with some goods left out") + ".")
    if shop and not wins and shop.get("holiday_note") and (hol and re.search(r"(?i)holiday|christmas|festive|exten", t) or any("holiday policy" in x for x in lines)): lines.append(shop["holiday_note"] + "."); verified = False if any("holiday policy" in x for x in lines) else verified
    if shop and not wins and ok is None and shop["conditions"] and n: lines.append("Conditions: " + "; ".join(shop["conditions"]) + ".")
    if ok is None:
        if n and not (ago or ev): lines = ([f"The policy allows {plural(n, ('business ' if biz else '') + unit)}{' from ' + start if start else ''}."] if wins else lines)
        if not n and not deadline: missing.append("the return window, which is shown on the item's page")
        if not n: lines.append(f"{name}'s ordinary window was not on the page we read." + (f" Most items bought from {say(shop['holiday'][0])} to {say(shop['holiday'][1])} can be returned until {say(shop['holiday'][2])}." if shop.get("holiday") else ""))
        if not (ago or ev): missing.append("the purchase or delivery date, to say whether it is still in time") if re.search(r"(?i)\b(?:still|this|my|I|it|can)\b", facts) else None
        return _out(shop, days, conditions, verified and n is not None, src, "Policy found" if n else "Unclear", " ".join(lines), 0.85 if n else 0.4, missing, None, cost)
    return _out(shop, days, conditions, verified, src, "Returnable" if ok else "Not returnable", " ".join(lines), 0.9 if not missing else 0.75, missing, deadline, cost)

def _out(shop, days, conditions, verified, sources, verdict, answer, conf, missing=(), deadline=None, cost=None):
    return {"retailer": shop["name"] if shop else None, "region": shop["region"] if shop else None, "return_window_days": days, "conditions": conditions, "verified": verified, "sources": sources,
            "verdict": verdict, "returnable": {"Returnable": True, "Not returnable": False}.get(verdict), "return_by": deadline.isoformat() if deadline else None,
            "restocking_fee": {"currency": cost[0], "amount": cost[1]} if cost else None, "answer": answer, "confidence": conf, "missing": list(missing), "engine": "returns"}

SENDBACK = r"(?i)\breturn\w*|\brefund\w*|\b(?:send|sent|sending|take|bring|post\w*|give|giv\w+)\b[^.?]{0,20}\bback\b|\bmoney back\b|\bexchange\b|\bstore credit\b"  # the text is about taking goods back
OTHER = r"(?i)\b(?:flights?|airline|fares?|contracts?|suppliers?|invoices?|outages?|downtime|uptime|SLA|terminat\w+|courier|carrier|interest|damages|liabilit\w+|service credits?|breach|licen[cs]\w+|ledger|tenan\w+|landlord|deposit|warrant\w+)\b"
def send_by(t, today):
    """'It must reach the warehouse by 5 January and post takes 4 days': the last day to send it."""
    a = re.search(r"(?i)\b(?:reach|arrive|be (?:back|received|there)|get (?:there|back)|received)\b[^.?;]{0,30}\b(?:by|before|on)\b", t); b = [x for x in lengths(t) if re.search(r"(?i)\b(?:post\w*|shipping|delivery|mail|courier|transit|takes?)\b[^.?;]{0,24}$", t[max(0, x[0] - 45):x[0]])]; ds = found_dates(t, today)
    if not a or len(b) != 1 or len(lengths(t)) != 1 or len(ds) != 1 or not re.search(r"(?i)\b(?:latest|last|when|deadline)\b[^.]*\?", t) or b[0][3] not in ("day", "week"): return None
    _, _, n, u, biz = b[0]; end = ds[0][2]; d = end - dt.timedelta(n * (7 if u == "week" else 1))
    if biz:
        d = end
        while business_days(d, end) < n: d -= dt.timedelta(1)
    return _out(None, None, [], True, ["the policy in the request"], "Policy found", f"Send it by {say(d)}: it has to arrive by {say(end)} and the post takes {plural(n, ('business ' if biz else '') + u)}. Allow a day or two more, because post can run late.", 0.86, deadline=d)

def personal(t):
    """'No refunds on personalised items', and the item was engraved."""
    P = r"(?i)\b(?:personali[sz]ed|custom(?:i[sz]ed|[- ]made)?|made[- ]to[- ]order|bespoke|engraved|monogrammed)\b"; r = next((s for s in sentences(t) if re.search(P, s) and re.search(r"(?i)\bno (?:returns?|refunds?)|\b(?:not|cannot|can't|non-?)\W?(?:be )?(?:return|refund)", s) and "?" not in s), None)
    fact = next((k for s in sentences(t) if s != r and (k := re.search(P[:-2] + r"|\b(?:printed|embroidered) with\b", s))), None) if r else None
    return _out(None, None, [r.strip()], True, ["the policy in the request"], "Not returnable", f"No, not for a change of mind. The rule is \"{r.strip().rstrip('.')}\", and this one is {fact.group(0).lower()}. A faulty item is different.", 0.85) if fact else None

def check_return(text, today=None):
    """The policy reader, with other ways of naming the window, the credit period and the condition tried when it finds no rule."""
    from frames import limit, refund_or_credit, unopened, window_text
    from engine import currencies
    # "I'm on day 75" and "9 days into a 14 day window" say how long ago it was bought
    if not re.search(r"(?i)\bcredit\b|\bexchange|\bvoucher", text):  # a second window needs the policy read in full
        text = re.sub(r"(?i)\b(?:I am|I'm|I’m|we are|we're|this is|it is|it's|today is|now) (?:now )?(?:on |at )?day (\d{1,3})\b", r"I bought it \1 days ago", text)
        text = re.sub(r"(?i)\b(?:I am|I'm|I’m|we are|we're) (?:now )?(\d{1,3}) days into (?:a|the|my|our) (\d{1,3})[- ]day (?:return )?(?:window|period|policy|limit)\b", r"I bought it \1 days ago. Returns are allowed within \2 days", text)
    today = today or dt.datetime.now(dt.timezone.utc).date(); r = _check_return(text, today); flat = re.sub(r"\s+", " ", currencies(text))
    if re.search(r"(?i)\brent\w*|\bhir(?:e|ed|ing)\b", flat):  # a hired item, due back by a date
        try: x = limit(flat, today)
        except (ValueError, IndexError, AttributeError): x = None
        if x: return _out(None, None, [], True, ["the hire terms in the request"], "Returned in time" if x["verdict"] == "Compliant" else "Returned late", x["summary"].split(". ", 1)[1], 0.86)
    less = re.search(rf"(?i)\b(?:minus|less|deduct\w*|after|subtract\w*)(?: of)? (?:an? |the )?({CASH}) (?:for (?:a |the )?)?((?:return |prepaid |shipping |restocking |handling |admin )*(?:label|postage|shipping|fee|charge))\b", flat)
    def net(r):
        got = [m for m in money(flat.replace(less.group(0), " "))] if less and r["verdict"] == "Returnable" and not r["restocking_fee"] else []
        if len(got) != 1 or got[0][0] != money(less.group(1))[0][0]: return r
        (c, x), (_, y) = got[0], money(less.group(1))[0]
        return {**r, "answer": r["answer"] + f" You would get back {fmt_money(c, round(x - y, 2))}: {fmt_money(c, x)} less the {fmt_money(c, y)} {less.group(2).lower()}."}
    r = net(r)
    if x := send_by(flat, today): return x
    each = re.search(rf"(?i)({CASH}) (?:\w+ ){{0,3}}(?:fee|charge)s? (?:per|for each|for every|on each) (?:item|product|garment|piece)", flat); many = re.search(r"(?i)\b(\d+|two|three|four|five|six) (?:items|products|garments|pieces|things)\b", flat); inside = re.search(r"(?i)\b(?:inside|within|still in|in) (?:the|its|their) (?:\S+ (?:day|week|month)s?|return (?:window|period)|time limit)", flat)
    if each and many and inside and len(money(flat.replace(each.group(0), " "))) == 1:
        (c, f), (d, v), k = money(each.group(1))[0], money(flat.replace(each.group(0), " "))[0], count(many.group(1))
        if c == d and v >= f * k: return _out(None, None, [each.group(0).strip()], True, ["the policy in the request"], "Returnable", f"You would get back {fmt_money(c, round(v - f * k, 2))}: {fmt_money(c, v)} less {k} fees of {fmt_money(c, f)}, which is {fmt_money(c, f * k)}.", 0.85, cost=(c, f * k))
    if r["verdict"] in ("Unclear", "Policy found") and (x := personal(flat)): return x
    if r["verdict"] == "Policy found" and not r["retailer"] and re.search(SENDBACK, flat) and not re.search(OTHER, flat):  # one window, and how long ago it happened in other words
        w = window_text(re.sub(r"(?i)\b(\S+ (?:day|week|month)s?) in\b(?=[ .,?!]*(?:$|[.?!,]))", r"\1 ago", flat)); w = w and re.sub(r"(?i)\b(?:had (?:it|them|this)(?: for)?|owned (?:it|them) for) (\S+ (?:day|week|month)s?)(?! ago)", r"bought it \1 ago", w); y = _check_return(w, today) if w else None
        if y and y["verdict"] in ("Returnable", "Not returnable"): return net(y)
    if r["verdict"] == "Returnable" and r["engine"] == "returns" and not r["retailer"] and re.search(r"(?i)\b(?:unopened|sealed)\b(?: \w+)? only|\bonly (?:if |when )?(?:it is |it's )?(?:unopened|sealed)", flat) and re.search(r"(?i)\b(?:I|we)(?:'ve| have)? opened\b", flat):
        if re.search(r"(?i)\b(?:faulty|broken|defective|does(?:n't| not) work|damaged)\b", flat): return {**r, "answer": r["answer"] + " The unopened rule is for a change of mind. A fault is different: you had to open it to find it, and in the UK, EU and Australia the law covers faulty goods whatever the policy says."}
        return {**r, "verdict": "Not returnable", "returnable": False, "answer": r["answer"] + " But the policy takes back unopened items only, and it was opened."}
    if r["verdict"] != "Unclear" or not re.search(r"^No return window", r["answer"]) or not re.search(SENDBACK, flat) or re.search(OTHER, flat): return r
    t = flat; src = ["the policy in the request"]; x = refund_or_credit(t, today)
    if x: return _out(None, None, [], True, src, x[0], x[1], 0.85)
    w = window_text(t); y = _check_return(w, today) if w else None
    if y and y["verdict"] not in ("Unclear", "Policy found") or y and y["verdict"] == "Policy found" and not unopened(t): return net(y)
    x = unopened(t)
    if x: return _out(None, None, [x[0]], True, src, "Not returnable", f"No, not for a change of mind. The rule is \"{x[0]}\", and it has been {x[1]}. A faulty or misdescribed item is different.", 0.84)
    return r
