"""Roles and rules that let the AI reader help the cost, invoice, returns, delivery and fare Miners.

As in reader.py, the model only copies words from the question into roles. The code here checks the words,
reads the figures out of them and works out the answer. Every figure in the question must have been used,
or no answer is given and the caller keeps the answer from the rules. Standard library only.
"""
import datetime as dt, re

from clause_engine import fmt
from dates import add, count, plural, say
from reader import MIN, Book, Unread, date, minutes, money, need, one, percent, pieces, span

ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10}
PART = {"double": 200, "twice": 200, "half": 50, "quarter": 25, "all": 100, "full": 100, "in full": 100}

# ---- reading words ----
def qty(w):
    """A plain count: "36", "1,500 bags", "both", "three shirts"."""
    d = re.findall(r"\d[\d,]*(?:\.\d+)?", w)
    if len(d) == 1: return float(d[0].replace(",", ""))
    if d: raise Unread("count")
    got = [n for x in re.findall(r"[a-z]+", w) for n in [2 if x in ("both", "couple", "pair") else _count(x)] if n]
    if len(got) != 1: raise Unread("count")
    return float(got[0])
def _count(x):
    try: return count(x)
    except KeyError: return None
def share(w):
    """A percentage, or "double", "half", "a quarter"."""
    if re.search(r"%|per ?cent", w): return percent(w)
    got = [v for k, v in PART.items() if re.search(rf"\b{k}\b", w)]
    if len(got) != 1 or re.search(r"\d", w): raise Unread("share")
    return got[0]
def plain(w): return re.sub(r"\ba fortnight\b|\bfortnight\b", "14 days", re.sub(r"\bhalf[ -]a[ -]day\b|\bhalf[ -]day\b", "12 hours", w))
def size(w): return minutes(plain(w))
def every(w):
    """The length one charge covers, in minutes: "a day", "per 6 hours", "weekly"."""
    w = plain(w)
    if re.search(r"working|business", w): raise Unread("unit")
    m = re.search(r"\b(hourly|daily|weekly)\b", w)
    if m: return {"hourly": 60, "daily": 1440, "weekly": 10080}[m.group(1)]
    m = re.search(r"\b(\d+|one|two|three|four|five|six|eight|ten|twelve|fifteen|thirty)[ -](?:full |started |complete )?(minute|min|hour|hr|day|week)s?\b", w)
    if m: return qty(m.group(1)) * MIN[m.group(2)]
    m = re.fullmatch(r"(?:for |per |a |an |each |every |the |/ ?|full |started |complete |whole |late |missed )*(minute|hour|hr|day|week)(?: \w+)?", w)
    if not m: raise Unread("unit")
    return MIN[m.group(1)]
def free_time(w, unit):
    """Time that is not charged: "the first 2 hours", "past the third one", "from day 4", "nothing for week one"."""
    w = plain(w)
    m = re.search(r"\b(?:from|starting on|starting from|starting|as of) (?:the )?(?:(\w+) (?:day|week|hour)|(?:day|week|hour) (\w+))", w)
    if m: x = m.group(1) or m.group(2); n = ORD.get(x) or qty(x); return (n - 1) * unit
    m = re.search(r"\b(?:past|after|beyond) (?:the )?(\w+)(?: (?:day|week|hour|one))?$", w)
    if m and m.group(1) in ORD: return ORD[m.group(1)] * unit
    m = re.search(r"\b(?:the )?first (day|week|hour)\b|\b(day|week|hour) one\b", w)
    if m: return MIN[m.group(1) or m.group(2)]
    if re.search("|".join(ORD), re.sub(r"\bfirst\b", " ", w)): raise Unread("free")
    return size(re.sub(r"\bfirst\b", " ", w))
def clock(w):
    """(weekday or None, date or None, minutes since midnight, was am or pm given)."""
    day = re.search(r"\b(mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?\b", w)
    if m := re.search(r"\b(noon|midday|midnight)\b", w): t, sure = (0 if m.group(1) == "midnight" else 720), True
    else:
        m = re.findall(r"(?<![\d.])(\d{1,2})(?:[:.](\d\d))? ?([ap])\.?m\b\.?|(?<![\d.])(\d{1,2}):(\d\d)(?!\d)", w)
        if len(m) != 1: raise Unread("clock")
        h, mm, ap, h2, mm2 = m[0]; sure = bool(ap); t = (int(h) % 12 + (12 if ap == "p" else 0)) * 60 + int(mm or 0) if ap else int(h2) * 60 + int(mm2)
        if t >= 1440 or ap and not 1 <= int(h) <= 12: raise Unread("clock")
    return day and ["mon", "tue", "wed", "thu", "fri", "sat", "sun"].index(day.group(1)[:3]), t, sure
def gap(a, b, today):
    """Minutes from one written time to another. Both need a day, or neither."""
    (d1, t1, s1), (d2, t2, s2) = clock(a), clock(b)
    if s1 != s2 and (t2 if s1 else t1) < 780: raise Unread("clock")  # 7:30 beside 4pm could be morning or evening
    dates = [x if re.search(r"\b20\d\d\b", x) else None for x in (a, b)]
    if all(dates): days = (date(b, today) - date(a, today)).days
    elif any(dates) or (d1 is None) != (d2 is None): raise Unread("day")
    else: days = (d2 - d1) % 7 if d1 is not None else 0
    return days * 1440 + t2 - t1
def hm(t): return f"{int(t) // 60:02d}:{int(t) % 60:02d}"
def ands(xs): return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]
def same(*cs):
    if len(set(cs)) != 1: raise Unread("currency")
    return cs[0]
def tell(verdict, summary, **more): return {"verdict": verdict, "summary": summary, "missing": [], "confidence": 0.85, **more}
def kilos(w):
    m = re.fullmatch(r"\D*?(\d+(?:\.\d+)?) ?(?:kg|kgs|kilos?|lb|lbs|pounds?)?\b[^\d]*", w)
    if not m: raise Unread("weight")
    return float(m.group(1))

def each_one(r, w):
    """Is this sum written as the price of one ("at $68", "$95 an hour", "£30 each"), and not as a total?"""
    t = r["_text"]; w = re.escape(w)
    return bool(re.search(rf"(?:\bat|@) {w}(?! (?:in total|altogether|in all))|{w} ?(?:each|apiece|a piece|per\b|/|an? \w)", t))

# ---- disruption cost ----
OWN = re.compile(r"\b(?:sell|sells|sold|sales|revenue|turnover|takings|earn|earns|profits?|margin|(?:do|would|will|could) (?:we|i) lose|(?:we|i|us|it) (?:lose|loses|make|makes)|costs? us)\b")
def spans(r, today):
    if r.get("lasts"):  # in "4, 10 and 26 hours" the unit is written once
        u = {m.group(1) for w in r["lasts"] for m in [re.search(r"\b(minutes?|hours?|days?|weeks?)\b", w)] if m}
        return sorted({size(f"{w} {next(iter(u))}" if len(u) == 1 and re.fullmatch(r"\d+", w) else w) for w in r["lasts"]})
    need(r, "start", "end"); n = (date(one(r, "end"), today) - date(one(r, "start"), today)).days
    if n <= 0: raise Unread("dates")
    return [n * 1440]
def priced(rows, c):
    owed = any(x for _, x, _ in rows)
    return tell("Non-compliant" if owed else "Compliant", "If the disruption lasts " + "; ".join(f"{span(m)}: {fmt(c, x)} owed ({how})" for m, x, how in rows) + ".",
                obligations=[f"{span(m)}: {fmt(c, x)}" for m, x, _ in rows], totals=[{"length": span(m), "hours": m / 60, "owed": [{"currency": c, "amount": round(x, 2)}], "can_terminate": []} for m, x, _ in rows])
def time_charge(r, choice, today):
    if OWN.search(r["_text"]): raise Unread("own loss")  # what the customer loses is not what the supplier owes
    need(r, "rate", "per"); unit = every(one(r, "per")); w = one(r, "rate"); base = money(one(r, "base")) if one(r, "base") else None
    if re.search(r"%|per ?cent|double|twice|half", w) and not re.search(r"[$£€]", w):
        if not base: raise Unread("base")
        c, each = base[0], base[1] * share(w) / 100; label = fmt(c, each)
    else: c, each = money(w); label = fmt(c, each)
    off = free_time(one(r, "free"), unit) if one(r, "free") else 0; top = None; k = one(r, "cap")
    if k:
        if re.search(r"[$£€]|\b[a-z]{3} \d", k) and "%" not in k: cc, top = money(k); same(c, cc)
        elif base: top = base[1] * share(k) / 100
        else: raise Unread("cap")
    name = f"{span(unit)}" if unit not in (60, 1440, 10080) else {60: "hour", 1440: "day", 10080: "week"}[unit]; rows = []
    for m in spans(r, today):
        n = max(0, m - off) / unit
        if n != int(n):
            if choice not in ("full", "started"): raise Unread("part unit")
            n = int(n) if choice == "full" else int(n) + 1
        x = n * each; how = f"{plural(n, name)} at {label}" if name in ("hour", "day", "week") else f"{n:g} x {label} for each {name}"
        if off: how += f", after the first {span(off)}"
        if top is not None and x > top: x = top; how += f", held at the {fmt(c, top)} cap"
        rows.append((m, x, how))
    return priced(rows, c)
def one_off(r, choice, today):
    need(r, "credit", "over"); w = one(r, "credit"); lim = size(one(r, "over"))
    if re.search(r"[$£€]", w): c, x = money(w); why = f"a set credit of {fmt(c, x)}"
    else:
        need(r, "fee"); c, f = money(one(r, "fee"))
        if re.fullmatch(r"(?:a|one|1|the)?[ -]?(?:full |whole )?month(?:'s|’s)?(?: \w+)?", w): x = f; why = f"one month at {fmt(c, f)}"
        else: x = f * share(w) / 100; why = f"{share(w):g}% of {fmt(c, f)}"
    rows = []
    for m in spans(r, today):
        if m == lim and choice not in ("at_least", "more_than"): raise Unread("limit")
        hit = m > lim or m == lim and choice == "at_least"; rows.append((m, x if hit else 0, f"{why}, because it is over {span(lim)}" if hit else f"it is not over the {span(lim)} the clause sets"))
    return priced(rows, c)
def leave(r, choice, today):
    need(r, "limit"); lim = size(one(r, "limit")); rows = []
    for m in spans(r, today):
        if m == lim and choice not in ("at_least", "more_than"): raise Unread("limit")
        rows.append((m, m > lim or m == lim and choice == "at_least"))
    return tell("Non-compliant" if any(x for _, x in rows) else "Compliant", " ".join(f"After {span(m)} you {'can' if x else 'cannot yet'} end the contract: the limit is {span(lim)}." for m, x in rows),
                obligations=[f"{span(m)}: {'can end it' if x else 'cannot end it yet'}" for m, x in rows], totals=[{"length": span(m), "hours": m / 60, "owed": [], "can_terminate": ["the supplier"] if x else []} for m, x in rows])
SPAN = {"lasts": "each length of the outage, delay or closure asked about, one piece for each length", "start": "the date it began", "end": "the date it ended"}
COST = Book("what a supplier owes for an outage, delay or missed service", {
    "time_charge": ("money owed for each hour, day, week or block of time", {"rate": "the sum or percentage for each unit, or 'double' of the base", "per": "the unit it is charged for, e.g. 'per day' or 'each block of 6 hours'",
        "base": "the sum a percentage or 'double' is taken of", "free": "time that is not charged, with the words before it, e.g. 'after the first 2 hours' or 'nothing for week one'", "cap": "the most that can be owed, a sum, a percentage or 'a quarter'", **SPAN}, time_charge),
    "one_off": ("one single credit once an outage passes a limit", {"credit": "the credit: a sum, a percentage or 'a month free'", "fee": "the regular fee it is taken of", "over": "the length that must be passed", **SPAN}, one_off),
    "leave": ("a right to end the contract once an outage passes a limit, and no money", {"limit": "the length that must be passed", **SPAN}, leave)},
    {"full": "only complete units of time count", "started": "a started unit counts as a whole one", "at_least": "the limit itself is enough", "more_than": "the limit must be passed"},
    "If two suppliers, two rates or a credit that depends on uptime percentages are involved, choose kind other.")

# ---- invoices ----
def bill(ok, text, c=None, over=None, kind="amount"):
    e = ("The figures agree. " if ok else "The figures do not agree. ") + text
    return {"reconciled": ok, "verdict": "Reconciled" if ok else "Not reconciled", "discrepancy": "None found" if ok else text, "explanation": e, "summary": e, "discrepancies": [] if ok else [{"type": kind, "detail": text, **({"amount": round(over, 2)} if over is not None else {})}],
            "matched": [text] if ok else [], "overbilled": round(over, 2) if over is not None and over > 0 else 0.0 if ok else None, "missing": [], "confidence": 0.85}
def versus(c, billed, right, why):
    if abs(billed - right) < 0.005: return bill(True, f"{why}, and {fmt(c, billed)} was billed.")
    return bill(False, f"{why}, but {fmt(c, billed)} was billed: {fmt(c, abs(billed - right))} too {'much' if billed > right else 'little'}. Pay {fmt(c, right)}.", c, billed - right)
def goods(r, choice, today):
    need(r, "price", "billed_count")
    if any(re.search(rf"\b{re.escape(w)} (?:\w+ )?(?:\w+ )?(?:damaged|broken|smashed|faulty|rejected|missing|short|returned|refused)\b", r["_text"]) for w in r.get("right_count", [])): raise Unread("count of bad items")
    c, p = money(one(r, "price")); n = qty(one(r, "billed_count"))
    if not r.get("right_count") or not each_one(r, one(r, "price")): raise Unread("price or count")
    right = min(map(qty, r["right_count"]))
    if right > n: raise Unread("billed for fewer")
    return versus(c, n * p, right * p, f"{right:g} at {fmt(c, p)} is {fmt(c, right * p)}")
def rate_check(r, choice, today):
    need(r, "billed", "count", "price")
    if not each_one(r, one(r, "price")): raise Unread("price")
    c, b = money(one(r, "billed")); c2, p = money(one(r, "price")); n = qty(one(r, "count"))
    if n > 1 and b <= p: raise Unread("a price is not a total")
    more = [money(w) for w in r.get("extra", [])]; same(c, c2, *[x for x, _ in more])
    tot = n * p + sum(x for _, x in more); return versus(c, b, tot, f"{n:g} at {fmt(c, p)}" + "".join(f" plus {fmt(c, x)}" for _, x in more) + f" is {fmt(c, tot)}")
def bare(w, c):
    """A sum that may be written with no currency when the other figures have none either."""
    if re.search(r"[$£€]|\b(?:usd|gbp|eur|aud|dollars?|pounds?|euros?)\b", w): return money(w)
    m = re.fullmatch(r"\d[\d,]*(?:\.\d+)?", w)
    if not m: raise Unread("sum")
    return c, float(w.replace(",", ""))
def adds_up(r, choice, today):
    need(r, "billed"); parts = r.get("part", [])
    if len(parts) < 2: raise Unread("parts")
    c, b = bare(one(r, "billed"), ""); got = [bare(w, c) for w in parts]; same(c, *[x for x, _ in got]); s = sum(x for _, x in got); f = lambda x: fmt(c, x) if c else f"{x:,.2f}"
    if abs(s - b) < 0.005: return bill(True, f"The lines add up to {f(s)}, the same as the total.")
    return bill(False, f"The lines add up to {f(s)}, but the total is {f(b)}, a difference of {f(abs(s - b))}.", c, b - s, "total")
def paid(r, choice, today):
    need(r, "billed"); c, b = money(one(r, "billed"))
    if not r.get("paid"): raise Unread("paid")
    got = [money(w) for w in r["paid"]]; same(c, *[x for x, _ in got]); s = sum(x for _, x in got)
    if s > b: raise Unread("paid")
    if one(r, "asked"): c3, x = money(one(r, "asked")); same(c, c3); return versus(c, x, b - s, f"{fmt(c, b)} less the {fmt(c, s)} already paid leaves {fmt(c, b - s)}")
    say_ = f"{fmt(c, s)} of {fmt(c, b)} has been paid, so {fmt(c, b - s)} is left to pay." if s < b else f"The full {fmt(c, b)} has been paid."
    return {**bill(s == b, say_, c, None, "payment"), "explanation": say_, "summary": say_}
def discount(r, choice, today):
    need(r, "price", "percent"); c, p = money(one(r, "price")); k = percent(one(r, "percent")); t = one(r, "threshold")
    if t:
        c2, x = money(t); same(c, c2)
        if p == x: raise Unread("threshold")
        if p < x: k = 0
    right = p * (1 - k / 100); why = f"{fmt(c, p)} less {k:g}% is {fmt(c, right)}" if k else f"{fmt(c, p)} is not over {fmt(c, x)}, so no discount applies"
    if one(r, "billed"): c3, b = money(one(r, "billed")); same(c, c3); return versus(c, b, right, why)
    return bill(True, why + ".")
def agreed(r, choice, today):
    need(r, "billed", "agreed"); (c, b), (c2, a) = money(one(r, "billed")), money(one(r, "agreed")); same(c, c2); return versus(c, b, a, f"{fmt(c, a)} was agreed")
def twice(r, choice, today):
    need(r, "amount"); c, x = money(one(r, "amount"))
    if not r.get("number") or len(set(r["number"])) != 1 or r["_text"].count(r["number"][0]) < 2: raise Unread("number")
    return bill(False, f"Invoice {r['number'][0].upper()} was sent twice for {fmt(c, x)}. Pay it once, and ask the supplier to cancel the copy.", c, x, "duplicate")
INVOICE = Book("an invoice, compared with what was ordered, received, agreed or paid", {
    "goods": ("a count on the invoice that differs from what was ordered or received", {"price": "the price of one item", "billed_count": "how many were charged for", "right_count": "how many were ordered, received or agreed, one piece for each"}, goods),
    "rate_check": ("a billed total checked against a count and an agreed price", {"billed": "the total billed", "count": "the number of hours or items", "price": "the agreed price of one", "extra": "each other sum that was agreed on top"}, rate_check),
    "adds_up": ("lines of an invoice checked against its total", {"billed": "the total on the invoice", "part": "each line's sum"}, adds_up),
    "paid": ("a deposit or part payment taken off a total", {"billed": "the full total", "paid": "each sum already paid", "asked": "the sum the invoice asks for now, if it is not the full total"}, paid),
    "discount": ("a discount checked against an order", {"price": "the order before the discount", "percent": "the discount", "threshold": "the order size needed for it", "billed": "the total billed"}, discount),
    "agreed": ("a billed total compared with one agreed or quoted total", {"billed": "the total billed", "agreed": "the total agreed"}, agreed),
    "twice": ("the same invoice number sent twice", {"number": "the invoice number", "amount": "the sum on it", "day": "each date"}, twice)}, {},
    "If tax, two different items or two currencies are involved, choose kind other.")

# ---- returns ----
def back(ok, text, by=None, **more): return tell("Returnable" if ok else "Not returnable" if ok is False else "Policy found", text, returnable=ok, verified=True, sources=["the policy in the request"], **({"return_by": by.isoformat()} if by else {}), **more)
def window(r, choice, today):
    need(r, "length", "from"); p = pieces(plain(one(r, "length")))
    if len(p) != 1 or p[0][1] not in ("day", "week", "month", "year") or p[0][0] != int(p[0][0]): raise Unread("length")
    n, u, biz = p[0]; a = date(one(r, "from"), today); end = add(a, int(n), u, biz); size_ = f"{plural(int(n), ('working ' if biz else '') + u)} from {say(a)}"
    if not one(r, "done"): return back(None, f"The last day is {say(end)}: {size_}.", end)
    d = date(one(r, "done"), today)
    if d < a: raise Unread("order")
    return back(d <= end, f"The last day is {say(end)} ({size_}). {say(d)} is " + ("in time." if d <= end else f"{plural((d - end).days, 'day')} too late."), end)
def used(r, choice, today):
    need(r, "limit", "gone"); a, b = size(one(r, "limit")), size(re.sub(r"^(?:on |at |in )?(day|week) (\w+)$", r"\2 \1", one(r, "gone")))
    return back(b <= a, f"{span(b)} have passed and the limit is {span(a)}, so it is " + (f"in time, with {span(a - b)} left." if b < a else "in time, on the last day." if a == b else f"{span(b - a)} too late."))
def until(r, choice, today):
    need(r, "last", "done"); e, d = date(one(r, "last"), today), date(one(r, "done"), today); ok = d <= e; why = ""
    if one(r, "covers_from"):
        need(r, "bought"); s, b = date(one(r, "covers_from"), today), date(one(r, "bought"), today)
        if b < s: raise Unread("not covered")
        why = f"It was bought on {say(b)}, so it is covered. "
    elif one(r, "bought"): why = f"It was bought on {say(date(one(r, 'bought'), today))}. "
    return back(ok, f"{why}The last day is {say(e)}. {say(d)} is " + ("in time." if ok else f"{plural((d - e).days, 'day')} too late."), e)
def refund(r, choice, today):
    need(r, "price"); c, p = money(one(r, "price")); n = qty(one(r, "count")) if one(r, "count") else 1; x = n * p; how = f"{n:g} at {fmt(c, p)}" if n != 1 else fmt(c, p); fee = 0
    if one(r, "bought_count") and qty(one(r, "bought_count")) < n or one(r, "bought_count") and not one(r, "count"): raise Unread("count")
    if one(r, "bought_count") and (choice == "whole_order" or not each_one(r, one(r, "price"))): raise Unread("price")
    if one(r, "kept"): k = percent(one(r, "kept")); fee = x * k / 100; how += f" less {k:g}% ({fmt(c, fee)})"
    for w in r.get("off", []): c2, y = money(w); same(c, c2); fee += y; how += f" less {fmt(c, y)}"
    if not fee or fee > x: raise Unread("fee")
    return tell("Policy found", f"You would get {fmt(c, x - fee)} back: {how}.", verified=True, sources=["the policy in the request"], restocking_fee={"currency": c, "amount": round(fee, 2)})
RETURNS = Book("sending something back to a shop", {
    "window": ("a number of days or months to return, counted from a date", {"length": "the time allowed", "from": "the date the time runs from", "done": "the date of the return, or today's date if stated"}, window),
    "used": ("a time limit compared with how long ago it was bought, both given as lengths", {"limit": "the time allowed", "gone": "how long ago it was bought or received"}, used),
    "until": ("a fixed last date for returns", {"last": "the last date", "done": "the date of the return", "covers_from": "the date purchases are covered from", "bought": "the date it was bought"}, until),
    "refund": ("how much money comes back after a fee", {"price": "the price of one item", "count": "how many items go back", "bought_count": "how many were bought", "kept": "the percentage the shop keeps", "off": "each sum taken off"}, refund)},
    {"whole_order": "the price given is for the whole order, not one item"}, "If the item may be excluded, opened, faulty or a final sale, choose kind other.")

# ---- deliveries ----
def came(ok, text, by=None, **more): return tell("On time" if ok else "Late" if ok is False else "Window found", text, on_time=ok, sources=["the promise in the request"], **({"deliver_by": by.isoformat()} if by else {}), **more)
def transit(r, choice, today):
    need(r, "sent")
    if not r.get("stage"): raise Unread("stage")
    a = d = date(one(r, "sent"), today); said = []
    for w in r["stage"]:
        m = re.fullmatch(r"(.*?)\b(\w+) ?(?:to|-|–|or) ?(\w+) (.*)", plain(w)); w = f"{m.group(3)} {m.group(4)}" if m and _num(m.group(2)) and _num(m.group(3)) else plain(w); p = pieces(w)
        if len(p) != 1 or p[0][1] not in ("day", "week") or p[0][0] != int(p[0][0]): raise Unread("length")
        n, u, biz = p[0]; d = add(d, int(n), u, biz); said.append(plural(int(n), ("working " if biz else "") + u))
    why = f"The last day is {say(d)}: {' then '.join(said)} from {say(a)}."
    if one(r, "arrived") and not re.search(r"\b(?:arrived|came|delivered|landed|received|got|turned up|showed up|reached)\b", r["_text"]): raise Unread("arrival")
    if one(r, "arrived"): x = date(one(r, "arrived"), today); ok = x <= d; return came(ok, why + f" It came on {say(x)}, " + ("in time." if ok else f"{plural((x - d).days, 'day')} late."), d)
    if one(r, "now"): x = date(one(r, "now"), today); ok = x <= d; return came(None if ok else False, why + (f" On {say(x)} it is not late yet." if ok else f" On {say(x)} it is {plural((x - d).days, 'day')} late."), d)
    return came(None, why, d)
def _num(x): return x.isdigit() or bool(_count(x)) and x not in ("a", "an")
def timed(r, choice, today):
    need(r, "limit", "start", "end"); lim, took = size(one(r, "limit")), gap(one(r, "start"), one(r, "end"), today)
    if took < 0: took += 1440 if clock(one(r, "start"))[0] is None and "20" not in one(r, "start") else 0
    if took <= 0: raise Unread("order")
    return came(took <= lim, f"It took {long(took)} against {long(lim)} promised, so it was " + ("in time." if took <= lim else f"{long(took - lim)} late."))
def long(m): h, x = divmod(int(m), 60); return span(m) if m % 1440 == 0 else " ".join(([plural(h, "hour")] if h else []) + ([plural(x, "minute")] if x else []))
def due(r, choice, today):
    need(r, "due", "arrived"); a, b = one(r, "due"), one(r, "arrived"); g = one(r, "grace")
    if re.search(r"\b20\d\d\b", a) and not re.search(r"\d ?[ap]m\b|\d:\d\d", a + b): late = (date(b, today) - date(a, today)).days * 1440
    else: late = gap(a, b, today)
    if one(r, "opens") and gap(one(r, "opens"), b, today) < 0: raise Unread("early")
    pay = one(r, "back"); lim = size(g) if g else 0
    if pay and late == lim and g: raise Unread("grace")
    tail = f" {fmt(*money(pay))} comes back" + (f", because that is over {span(lim)}." if g else ".") if pay and late > lim else f" No money comes back, because that is not over {span(lim)}." if pay and g else ""
    return came(late <= 0, "It came in time." if late <= 0 else f"It was {long(late)} late.{tail}")
DELIVERY = Book("a parcel, order or delivery and when it should have come", {
    "transit": ("a number of days counted from the date of sending or ordering", {"stage": "each length of time allowed, in order, e.g. '3 to 5 working days'", "sent": "the date the time runs from", "arrived": "the date it came", "now": "today's date, if it has not come"}, transit),
    "timed": ("a number of hours or minutes counted between two times of day", {"limit": "the time allowed", "start": "when the time began, with its day or date", "end": "when it came, with its day or date"}, timed),
    "due": ("a fixed date or time it was due", {"due": "the date or time it was due; for a slot, the end of it", "opens": "for a slot, the start of it", "arrived": "the date or time it came", "back": "the figure for what is paid back if late, e.g. '£6'", "grace": "how late it must be before money comes back"}, due)}, {},
    "If the time runs only on some days, or an order cut-off time matters, choose kind other.")

# ---- fares ----
def fares(verdict, text, **more): return tell(verdict, text, sources=["the fare rules in the request"], rules=[], **more)
def ticket(r, choice, today):
    need(r, "paid"); c, p = money(one(r, "paid")); n = qty(one(r, "people")) if one(r, "people") else 1
    if n != 1 and re.search(re.escape(one(r, "paid")) + r" (?:in total|in all|altogether|for (?:both|all|the|us)\b)", r["_text"]): raise Unread("price of all")
    if n != 1 and choice != "each": raise Unread("people")
    if not one(r, "tax") and re.search(r"\bnon[- ]?refundable\b|\b(?:not|isn't|aren't|never) refundable\b|\bno refunds?\b|\bcan(?:'t|not| not) be refunded\b", r["_text"]): raise Unread("not refundable")
    if one(r, "tax"):
        if r.get("returned"): raise Unread("tax")
        c2, y = money(one(r, "tax")); same(c, c2); how = fmt(c, y)
        for w in r.get("charge", []): c2, z = money(w); same(c, c2); y -= z; how += f" less {fmt(c, z)}"
        y = max(0, y); return fares("Not refundable", f"The {fmt(c, p)} fare does not come back, but {fmt(c, y * n)} does: {how}" + (f", for each of {n:g} people." if n != 1 else "."), refundable=False, refund={"currency": c, "amount": round(y * n, 2)})
    if bool(one(r, "returned")) == bool(r.get("charge")): raise Unread("charge")
    if one(r, "returned"): k = share(one(r, "returned")); x = p * k / 100; how = f"{k:g}% of {fmt(c, p)}"
    else:
        x, how = p, fmt(c, p)
        for w in r["charge"]:
            if "%" in w: y = p * percent(w) / 100
            else: c2, y = money(w); same(c, c2)
            x -= y; how += f" less {fmt(c, y)}"
    x = max(0, x); return fares("Refundable" if x else "Not refundable", f"{fmt(c, x * n)} comes back: {how}" + (f", for each of {n:g} people." if n != 1 else "."), refundable=x > 0, refund={"currency": c, "amount": round(x * n, 2)})
def change(r, choice, today):
    if not r.get("fee"): raise Unread("fee")
    n = qty(one(r, "people")) if one(r, "people") else 1; k = qty(one(r, "flights")) if one(r, "flights") else 1
    if n != 1 and choice != "each" or n != 1 and k != 1: raise Unread("people")
    fs = [money(w) for w in r["fee"]]; ds = [money(w) for w in r.get("difference", [])]; c = same(*[x for x, _ in fs + ds]); f, d = sum(x for _, x in fs), sum(x for _, x in ds)
    x = (f * k + d) * n; how = (f"{k:g} x {fmt(c, f)}" if k != 1 else f"a {fmt(c, f)} fee") + (f" plus {fmt(c, d)} in fare" if d else "") + (f", for each of {n:g} people" if n != 1 else "")
    return fares("Rules found", f"It costs {fmt(c, x)}: {how}.", change_fee=f, change_fee_currency=c)
def cutoff(r, choice, today):
    need(r, "limit", "departs", "done"); a, b = one(r, "done"), one(r, "departs"); w = plain(one(r, "limit"))
    if re.search(r"\d ?[ap]\.?m\b|\d:\d\d|noon|midnight", a + b): left = gap(a, b, today); lim = size(w)
    else:
        p = pieces(w); left = (date(b, today) - date(a, today)).days * 1440
        if len(p) != 1 or p[0][1] not in ("day", "week"): raise Unread("length")
        lim = size(w)
    if left < 0 or left == lim: raise Unread("order")
    ok = left > lim; fee, paid_, k = one(r, "late_fee"), one(r, "paid"), one(r, "returned"); s = f"That is {long(left)} before departure and the limit is {long(lim)}, so it is " + ("in time." if ok else "too late.")
    if k:
        need(r, "paid"); c, p = money(paid_); x = p * share(k) / 100
        if not ok: raise Unread("late refund")  # what comes back after the limit is not stated
        return fares("Refundable", f"{fmt(c, x)} comes back: {share(k):g}% of {fmt(c, p)}. {s}", refundable=True, refund={"currency": c, "amount": round(x, 2)})
    if paid_: raise Unread("paid")
    if fee: s += f" It costs {fmt(*money(fee))}." if not ok else f" The {fmt(*money(fee))} fee does not apply."
    return fares("Rules found", s, changes_allowed=ok if not fee else True)
def since(r, choice, today):
    need(r, "limit", "booked", "done"); lim, g = size(one(r, "limit")), gap(one(r, "booked"), one(r, "done"), today)
    if g < 0 or g == lim: raise Unread("order")
    return fares("Refundable" if g < lim else "Rules found", f"{long(g)} have passed since booking and the limit is {long(lim)}, so it is " + (f"in time, with {long(lim - g)} left." if g < lim else f"{long(g - lim)} too late."), **({"refundable": True} if g < lim else {}))
def excess(r, choice, today):
    need(r, "allowed", "actual", "rate"); a, b = kilos(one(r, "allowed")), kilos(one(r, "actual")); c, x = money(one(r, "rate")); n = max(0, b - a)
    return fares("Rules found", f"The bag is {n:g} over the limit, so the charge is {fmt(c, n * x)}: {n:g} at {fmt(c, x)}." if n else "The bag is within the limit, so nothing extra is owed.")
FARES = Book("a ticket for a flight, train, bus or ferry", {
    "ticket": ("how much comes back when a ticket is cancelled, with no time limit involved", {"paid": "the price of the ticket, or the part that can come back", "tax": "the tax or other part that comes back when the fare itself does not", "charge": "each fee or percentage taken off", "returned": "the percentage that comes back", "people": "how many people"}, ticket),
    "change": ("what a change costs", {"fee": "the change fee, once", "difference": "the extra fare", "people": "how many people", "flights": "how many flights or directions the fee is paid for"}, change),
    "cutoff": ("a limit counted back from departure", {"limit": "the time before departure", "departs": "the time or date of departure", "done": "the time or date of the change or cancellation", "late_fee": "the fee once the limit has passed", "paid": "the ticket price", "returned": "the percentage that comes back if in time"}, cutoff),
    "since": ("a limit counted from the time of booking", {"limit": "the time allowed", "booked": "when it was booked, date and time", "done": "when it is cancelled or changed, date and time"}, since),
    "excess": ("an overweight bag charged by weight", {"allowed": "the weight allowed", "actual": "the weight of the bag", "rate": "the charge for each extra kilo or pound"}, excess)},
    {"each": "every sum given is for one person"}, "If the airline cancelled or delayed the trip, or two different fares apply, choose kind other.")
