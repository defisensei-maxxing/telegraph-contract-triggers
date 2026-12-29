"""What a ticket's rules allow: refund, change, cancellation charge and bags.

Uses the rules given in the text, or the airline's published page for the fares listed here. Applies the US
24-hour rule and the US rule on cancelled or badly delayed flights when the facts show that they apply.
"""
import datetime as dt, re
from dates import fmt_money, found_dates, lengths, money, plural, say, sentences
from engine import currencies
from airports import late_flight

DOT = "https://www.transportation.gov/individuals/aviation-consumer-protection/refunds"
EU261 = "https://europa.eu/youreurope/citizens/travel/passenger-rights/air/index_en.htm"
VA = "https://www.virginaustralia.com/hk/en/travel-info/flying-with-us/fare-types/international-fares/"
WN, EZ = "https://www.southwest.com/airfare-types-benefits/", "https://www.easyjet.com/en/help/booking-and-check-in/our-routes-fares-and-products"
QF = "https://www.qantas.com/content/dam/qac/domestic-clue-cards/domestic-retail-fare-clue-card.pdf"
VAR = "Virgin Australia flights to Bali, Fiji, Queenstown, Samoa and Vanuatu, more than 14 days before departure"
# (fare, airline words, fare words, refundable, change fee or None, rules, page, read)
FARES = [
 ("American Airlines Basic Economy", r"american(?: airlines)?|\bAA\b", r"basic(?: economy)?", False, None, ["No refund after the first 24 hours", "Changes are generally not allowed after the first 24 hours", "AAdvantage members may cancel some US trips for travel credit, less a fee", "One carry-on and one personal item; no free checked bag on most routes"], "https://www.aa.com/web/i18n/travel-info/experience/seats/basic-economy.html", "2026-10-27"),
 ("Delta Main Basic", r"delta", r"(?:main )?basic(?: economy)?", False, None, ["No refund after the 24-hour risk-free period", "Changes are generally not allowed; the charge to cancel depends on where the trip starts"], "https://www.delta.com/us/en/onboard/onboard-experience/delta-main-basic", "2026-12-23"),
 ("Southwest Choice Preferred", r"southwest", r"choice preferred", True, 0, ["Full refund if cancelled at least 10 minutes before departure", "No change fee; any fare difference is payable", "Checked bags cost extra"], WN, "2026-12-23"),
 ("Southwest Choice Extra", r"southwest", r"choice extra", True, 0, ["Includes the Choice Preferred benefits, which cover refunds", "No change fee; any fare difference is payable", "Two free checked bags"], WN, "2026-12-23"),
 ("Southwest Basic", r"southwest", r"basic", False, None, ["No refund after the first 24 hours; a flight credit lasts 6 months", "Must be upgraded to change", "Checked bags cost extra"], WN, "2026-12-23"),
 ("Virgin Australia Lite", r"virgin australia", r"(?:economy )?lite", False, ("AUD", 120), [VAR, "Cancelling loses the fare", "Changes cost AUD 120 plus any fare difference", "8 kg carry-on; checked bags cost extra"], VA, "2026-12-16"),
 ("Virgin Australia Choice", r"virgin australia", r"(?:economy )?choice", False, ("AUD", 120), [VAR, "Cancelling gives a travel credit less AUD 120, not a refund", "One 23 kg checked bag"], VA, "2026-12-16"),
 ("Virgin Australia Flex", r"virgin australia", r"(?:economy )?flex", True, 0, [VAR, "Refund less AUD 120, or a travel credit with no fee", "No change fee; any fare difference is payable", "One 23 kg checked bag"], VA, "2026-12-16"),
 ("Virgin Australia Business", r"virgin australia", r"business", True, 0, [VAR, "Refund with no fee", "Two 32 kg checked bags"], VA, "2026-12-16"),
 ("Jetstar Starter with Flex bundle", r"jetstar", r"flex", False, 0, ["Cancelling before the change deadline gives a voucher, not cash", "No change fee; any fare difference is payable"], "https://www.jetstar.com/us/en/help/starter-fare-with-flex-bundle-fare-rules", "2026-12-23"),
 ("easyJet Inclusive Plus", r"easyjet", r"inclusive plus|flexi", False, 0, ["Not refundable", "No change fee within one day either side of the original date; any fare difference is payable", "Large cabin bag and 23 kg hold bag"], EZ, "2026-12-23"),
 ("easyJet Standard", r"easyjet", r"standard|cheapest|basic", False, None, ["Not refundable", "Changes are allowed up to 2 hours before departure, for a fee", "One small under-seat bag"], EZ, "2026-12-23"),
 ("Qantas Red eDeal (Australian domestic)", r"qantas", r"red e-?deals?", False, None, ["No refund: a ticket credit valid for 12 months if cancelled before the day of departure, less the change fee", "No credit on the day or after a no-show"], QF, "2026-12-23"),
 ("Qantas Flex (Australian domestic)", r"qantas", r"flex", True, None, ["Refund allowed, less a cancellation fee", "Changes and refunds allowed until 30 minutes before departure"], QF, "2026-12-23"),
 ("Qantas Business (Australian domestic)", r"qantas", r"business", True, None, ["Refund allowed, less a cancellation fee", "Changes and refunds allowed until 30 minutes before departure"], QF, "2026-12-23"),
]
EX = "https://smart-ex.jp/en/faq/category/detail/?id=474"
# standard checked-bag fees for one bag each way: (airline words, name, first, second, note, page, read)
BAGS = [(r"delta", "Delta Main, US domestic", 45, 55, "each bag up to 50 lb", "https://www.delta.com/us/en/baggage/overview", "2026-12-24"),
        (r"american(?: airlines)?", "American Main Cabin, US domestic", 50, 60, "USD 5 less for each bag if paid online", "https://www.aa.com/i18n/travel-info/baggage/checked-baggage-policy.jsp", "2026-12-24")]
NOREF = r"(?i)\bnon-?refundable|(?:[$€£]|USD|EUR|GBP|AUD) ?0(?:\.00)? refund|refunds?:? (?:is |of )?(?:[$€£]|USD |EUR |GBP |AUD )0(?:\.00)?(?!\d|[.,]\d)|not refundable|no refunds?\b|refunds? (?:is |are )?(?:not (?:allowed|permitted|available|possible|given)|unavailable)|cannot be refunded|forfeit\w*"
YESREF = r"(?i)(?<!non-)(?<!non)(?<!not )(?<!is it )(?<!it )\b(?:fully |partially )?refundable\b(?!\?)|refunds? (?:is |are )?(?:allowed|permitted|available|given)|(?:can|may) be refunded|refund(?:ed)? (?:less|minus|with|for a)|full refund"
US = r"(?i)\bUS\b|\bU\.S\.|\bUSA\b|united states|american|\bdelta\b|\bunited\b|southwest|jetblue|alaska air|spirit|frontier|hawaiian air|\bDOT\b|new york|\bJFK\b|\bLAX\b|\bORD\b|chicago|dallas|atlanta|boston|seattle|san francisco|los angeles|miami"

def _amount(clause, fare):
    p = re.search(r"(\d+(?:\.\d+)?)\s?(?:%|per ?cent)", clause); c = money(clause)
    if c: return c[0]
    if p and fare: return fare[0], round(fare[1] * float(p.group(1)) / 100, 2)
    return None

_DAY = "day"
COUNTS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
def _n(w): return int(w) if w.isdigit() else COUNTS[w.lower()]
NUM = r"(\d{1,2}|" + "|".join(COUNTS) + ")"

def bag_cost(t):
    """The total for checked bags on an airline whose fees are listed here, when nothing in the text changes them."""
    if not re.search(r"(?i)\bbags?\b|baggage|luggage", t) or not re.search(r"(?i)cost|fee|charge|how much|total|price", t): return None
    row = next((b for b in BAGS if re.search(rf"(?i)\b(?:{b[0]})\b", t)), None); k = re.search(rf"(?i)\b{NUM} (?:standard |checked |free )*(?:bags?|suitcases?)\b", t)
    if not row or not k or not re.search(r"(?i)domestic|within the (?:us|united states)|atlanta|seattle|new york|chicago|dallas|denver|miami|boston", t) or re.search(r"(?i)\bbasic\b|first class|business class|comfort|overweight|oversized", t): return None
    held = re.search(r"(?i)\b(?:no|without|not)\b[^.;]{0,25}(?:card|status|medallion|elite)", t)
    if re.search(r"(?i)\b(?:amex|credit card|status|medallion|elite|military)\b", t) and not held: return None
    c = _n(k.group(1)); ways = 2 if re.search(r"(?i)round[- ]?trip|return trip|each way|both ways", t) else 1
    if c > 2: return None
    one = row[2] + (row[3] if c == 2 else 0); total = one * ways
    a = f"USD {total} in all: USD {row[2]} for the first bag" + (f" and USD {row[3]} for the second" if c == 2 else "") + f", USD {one} each way" + (f", so USD {total} for the round trip" if ways == 2 else "") + f". These are the standard fees for {row[1]} ({row[4]}), from the airline's page read on {row[6]}." + ("" if held else " An airline card or status can make a bag free.")
    return _out(row[1], None, None, None, [f"First checked bag USD {row[2]}, second USD {row[3]}, each way"], [row[5]], "Rules found", a, 0.85, [], None)

def booked_train(t):
    """A ticket good only for the train or flight that was booked, and a passenger who missed it."""
    rule = next((m for m in re.finditer(r"(?i)[^.;'\"“”]*(?:reserved (?:train|flight|service) only|no boarding|only valid (?:on|for) the (?:booked|reserved)|valid only (?:on|for) the (?:booked|reserved))[^.'\"“”]*", t)), None); hayatoku = re.search(r"(?i)hayato[kq]u?", t)
    if not (rule or hayatoku) or not re.search(r"(?i)\bmiss(?:es|ed)?\b|\blate\b|another|next|later|earlier", t): return None
    kind = "flight" if re.search(r"(?i)\bflight\b", t) and not hayatoku else "train"
    a = f"No. This ticket is good only for the {kind} that was booked" + (f": the rule says \"{rule.group(0).strip()}\"" if rule else "") + f". It cannot be used on another {kind}, and that includes a non-reserved or unreserved seat. The passenger has to buy a new ticket at the normal fare."
    src = ["the fare rules in the request"] if rule else []
    if hayatoku: a += " JR's own page for Smart EX says the same: other products allow a non-reserved seat on a later train that day, but Hayatoku fares are excluded."; src.append(EX)
    return _out("Smart EX Hayatoku" if hayatoku else None, None, "no", None, [rule.group(0).strip()] if rule else ["Valid only for the reserved train; Hayatoku fares cannot use non-reserved seats on a later train"], src, "Not allowed", a, 0.9, [], None)

def advance_purchase(t):
    """Is there still time to book under an advance purchase rule?"""
    r = next((m for m in re.finditer(rf"(?i)[^.;\n]*?\bat least {NUM} (day|week|month)s? (?:before|prior to|in advance)[^.;\n]*", t) if re.search(r"(?i)ticket|reserv|book|purchas|issued", m.group(0))), None)
    if not r: return None
    need = _n(r.group(1)) * {"day": 1, "week": 7, "month": 30}[r.group(2).lower()]; rest = t[:r.start()] + " " + t[r.end():]
    has = re.search(rf"(?i)\b{NUM} (day|week|month)s? (?:before|prior|ahead|in advance|out\b|from now)", rest)
    if not has: return None
    got = _n(has.group(1)) * {"day": 1, "week": 7, "month": 30}[has.group(2).lower()]; ok = got >= need
    a = f"{'Yes' if ok else 'No'}. The fare must be ticketed at least {plural(need, 'day')} before departure, and {plural(got, 'day')} before is {'early enough' if ok else f'{plural(need - got, _DAY)} too late'}." + (" Seats at this fare must still be available." if ok else " A fare with a shorter advance purchase rule, or none, would be needed.")
    return _out(None, None, None, None, [r.group(0).strip()], ["the fare rules in the request"], "Allowed" if ok else "Not allowed", a, 0.9, [], None)

def multiplied(t):
    """A fee charged per passenger and per flight, times the numbers given. None if the text gives no such fee or numbers."""
    f = re.search(r"(?i)\b(change|cancellation|service|booking|bag\w*) (?:fee|charge|penalty)[^.;?]{0,20}?((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|[$€£₹])\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)? ?(?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD))([^.;?]{0,60})", t)
    if not f or not re.search(r"(?i)\bper (?:passenger|person|traveller|traveler)|each (?:passenger|person)", f.group(3)): return None
    who = re.search(rf"(?i)\b{NUM} (?:adult |adults and )?(?:passengers|people|travell?ers|persons|adults|of us)\b", t); per = bool(re.search(r"(?i)per (?:flight|segment|sector|leg|way|direction|journey)|each (?:flight|way|leg|sector)", f.group(3)))
    if not who: return None
    legs = 1
    if per:
        k = re.search(rf"(?i)\b{NUM} (?:flights|segments|sectors|legs)\b", t)
        if k: legs = _n(k.group(1))
        elif re.search(r"(?i)both (?:flights|ways|directions|legs)|(?:outward|outbound|going)[^.;]{0,40}(?:and|&)[^.;]{0,20}(?:return|inbound|back)", t): legs = 2
        elif re.search(r"(?i)\b(?:one|single) (?:flight|way|leg)|only (?:the|their)", t): legs = 1
        else: return None
    c, x = money(f.group(2))[0]; n = _n(who.group(1)); total = round(x * n * legs, 2); diff = re.search(r"(?i)no (?:difference|change) in (?:the )?(?:fare|price)|same fare|no fare difference|without (?:a |any )?fare difference", t)
    a = f"{fmt_money(c, total)} in total: {fmt_money(c, x)} x {n} passengers" + (f" x {legs} flights" if per else "") + "." + (" There is no fare difference to add." if diff else " Any fare difference is added to this.")
    return _out(None, None, (c, x) if f.group(1).lower() == "change" else None, None, [re.sub(r"\s+", " ", f.group(0)).strip()], ["the fare rules in the request"], "Rules found", a, 0.9, [], None)

def quoted_rule(t):
    """The rule in the text that shares most words with the question. Used only when nothing else could be worked out."""
    parts = sentences(t); ask = " ".join(p for p in parts if p.endswith("?")); rest = [re.sub(r"(?i)^fare:\s*", "", p) for p in parts if not p.endswith("?")]
    words = lambda x: {w[:6] for w in re.findall(r"[a-z]{4,}", x.lower())} - {"fare", "ticket", "what", "does", "this", "with", "that", "under"}
    best = max(rest, key=lambda p: len(words(p) & words(ask)), default=None)
    if not ask or not best or not words(best) & words(ask) or not re.search(r"(?i)\bmust\b|not (?:allowed|permitted|valid)|only|permitted|allowed|required|minimum|maximum|at least|no later|valid", best): return None
    return best.strip().rstrip(".")

def claim_only(t):
    """Someone's account of the rules, with a question whether it is right, and no rules to check it against."""
    who = re.search(r"(?i)\b((?:an?|the|my|our) (?:\w+ )?(?:agent|friend|colleague|chatbot|assistant|website|blog|rep(?:resentative)?|forum post)) (?:has )?(?:told|said|says|claims?|claimed|wrote)\b", t)
    if not who or not re.search(r"(?i)\b(?:match|agree with|correct|right|true|accurate|consistent with)\b[^.?]*\?", t): return None
    rest = [x for x in sentences(t) if not x.endswith("?") and who.group(0) not in x]
    if re.search(r"(?i)\brules? (?:say|state|read|are)|\bfare rules?:\s*\w+ \w+", " ".join(rest)): return None
    a = f"This cannot be confirmed. What {who.group(1)[0].lower() + who.group(1)[1:]} said is a claim, and the fare rules themselves are not in the request. Send the written rules for this booking, or the airline and fare name, and each point can be checked."
    return _out(None, None, None, None, [], [], "Unclear", a, 0.6, ["the written fare rules for this booking"], None)

def own_rules(t): return re.search(r"(?i)\b(?:fare|ticket) rules?\b|non-?refundable|\bfee\b|penalt", t)

def per_ticket(t):
    """The charge named for the thing asked about, times the number of tickets: 'date change costs $100 per ticket', 3 tickets."""
    k = re.search(rf"(?i)\b{NUM} (?:tickets?|passengers?|people|bookings?)\b", t); ask = " ".join(s for s in sentences(t) if re.search(r"(?i)\b(?:I|we)\b[^.;]*\b(?:need|want|have|must|like)\b|\?", s)).lower()
    if not k or not ask: return None
    fees = [(m.group(1).lower(), money(m.group(2))[0]) for m in re.finditer(r"(?i)\b(name|date|time|route|seat|flight) changes? (?:costs?|fees?|is|are|charge)[^.;,\d$€£]{0,15}((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|[$€£₹])\s?\d[\d,]*(?:\.\d+)?)", t)]
    pick = [f for f in fees if re.search(rf"\b{f[0]}\b", ask)]
    if len(pick) != 1 or not re.search(r"(?i)\bper (?:ticket|passenger|person|booking)|\beach\b", t): return None
    w, (c, x) = pick[0]; n = _n(k.group(1)); return _out(None, None, (c, x), None, [f"{w} change {fmt_money(c, x)} each"], ["the fare rules in the request"], "Rules found", f"{fmt_money(c, round(n * x, 2))} in total: {fmt_money(c, x)} for a {w} change x {n}. Any fare difference is added to this.", 0.88, [], None)

def delayed(t):
    """How many hours late a flight was, from 'delayed 5 hours', 'arrived 4 hours late', 'a 5-hour delay'."""
    return next((k for a, b, k, u, _ in lengths(t) if u == "hour" and (re.search(r"(?i)delay\w*(?: \w+){0,3}\s*$|\b(?:late|later) by\s*$", t[max(0, a - 35):a]) or re.match(r"(?i)[ -]*(?:delay|late\b)", t[b:b + 10]))), None)

def moved(t):
    """Hours by which the airline itself moved the flight, or None."""
    k = re.search(r"(?i)\b(?:airline|carrier|they|delta|united|american|southwest|jetblue)\b[^.;]{0,25}\b(?:mov|chang|reschedul|push|shift|brought|retim)\w+\b[^.;]{0,30}\bfrom (\d{1,2})(?::(\d\d))? ?([ap]m)? to (\d{1,2})(?::(\d\d))? ?([ap]m)\b", t)
    if k:
        at = lambda h, m, p: int(h) % 12 + int(m or 0) / 60 + (12 if (p or k.group(6)).lower() == "pm" else 0)
        return abs(at(*k.group(4, 5, 6)) - at(*k.group(1, 2, 3)))
    for a, b, k, u, _ in lengths(t):
        near = t[max(0, a - 90):b + 20]
        if u == "hour" and re.search(r"(?i)\b(?:airline|carrier|they|delta|united|american|southwest|jetblue|schedule change)\b[^.;]{0,30}\b(?:mov\w+|chang\w+|reschedul\w+|push\w+|shift\w+|brought|retim\w+|delay\w+|now (?:leaves|departs|arrives))\b|\bschedule change\b|\b(?:flight|departure|arrival) (?:was|has been|got) (?:moved|rescheduled|changed|brought forward|pushed back|retimed)\b", near): return k
    return None

def _check_fare(text, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    t = re.sub(r"[ \t]+", " ", currencies(text.replace("’", "'"))).strip(); t = re.sub(r"(?i)\b(\d+) and a half (hours?)\b", r"\g<1>.5 \2", t); lines, missing, rules, src = [], [], [], []
    late = delayed(t)
    if late is not None and re.search(r"(?i)compensat|\bowed?\b|entitle|claim|uk ?261|e[cu] ?261", t) and (y := late_flight(t, late)):
        cash = (y[3][:3], float(y[3][4:])) if y[3] else None
        return {**_out(None, None, None, None, ["Fixed compensation for a flight that arrives at least 3 hours late"], y[1], "Compensation due" if cash else "No compensation due", y[0], 0.85, y[2], None), "compensation": {"currency": cash[0], "amount": cash[1]} if cash else None}
    off = re.search(r"(?i)\bflight\b[^.;?]{0,60}\b(?:(?:was|is|got|been) cancel\w+|cancell?ed\b)|\b(?:airline|carrier|they|ryanair|easyjet|british airways|lufthansa|air france|klm|iberia|wizz air|vueling|jet2|tui)\b[^.;]{0,12} cancel\w+", t)
    if off and re.search(r"(?i)compensat|\bowed?\b|entitle|my rights|what can i|uk ?261|e[cu] ?261", t) and not re.search(r"(?i)cancel\w* by (?:me|the passenger)", t) and not next((1 for a, b, k, u, _ in lengths(t) if (u == "week" and k >= 2 or u == "month" or u == "day" and k >= 14) and re.search(r"(?i)notice|before|ahead|in advance", t[a:b + 25])), 0) and (y := late_flight(t, 9, True)):
        return {**_out(None, True, None, None, ["A cancelled flight: refund or another flight, and fixed compensation at under 14 days' notice"], y[1], "Refund or rerouting due", y[0], 0.85, y[2], None), "compensation": {"currency": y[3][:3], "amount": float(y[3][4:])}}
    if off and re.search(r"(?i)compensat|\bowed?\b|entitle|uk ?261|e[cu] ?261", t) and (y := late_flight(t, 9, True)):  # at least 14 days' notice
        return _out(None, True, None, None, ["No fixed compensation at 14 or more days' notice"], y[1], "No compensation due", "No fixed compensation is due, because you were told at least 14 days before departure. You still choose between a full refund and another flight.", 0.85, [], None)
    part = re.search(r"(?i)\b(infant|child|senior|student|youth)\w*\b[^.;]{0,25}?\b(\d+(?:\.\d+)?)\s?% (off|of|discount)?", t); full = money(t)
    if part and len({m for m in full}) == 1 and "?" in t and len(re.findall(r"\d\s?%", t)) == 1:
        c, v = full[0]; p = float(part.group(2)); less = (part.group(3) or "of").lower() != "of"; pay = round(v * (100 - p if less else p) / 100, 2)
        return _out(None, None, None, None, [part.group(0).strip()], ["the fare rules in the request"], "Rules found", f"The {part.group(1).lower()} fare is {fmt_money(c, pay)}: {p:g}% {'off' if less else 'of'} {fmt_money(c, v)}. Taxes and fees may be added.", 0.87, [], None)
    x = claim_only(t) or per_ticket(t) or booked_train(t) or advance_purchase(t) or multiplied(t) or bag_cost(t)
    if x: return x
    row = next((f for f in FARES if re.search(rf"(?i)\b(?:{f[1]})", t) and re.search(rf"(?i)\b(?:{f[2]})\b", t)), None)
    fm = next((m for m in re.finditer(r"(?i)(?:\b(?:fare|ticket|paid|price|booking|cost)\b[^.;,]{0,25}?)((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|\$|€|£|₹)\s?\d[\d,]*(?:\.\d+)?)|((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|\$|€|£|₹)\s?\d[\d,]*(?:\.\d+)?) (?!plus|and|or)(?:[\w-]+ ){0,2}(?:fare(?! difference)|ticket)\b", t) if not re.search(r"(?i)fee|charge|penalt|chang|cancel|refund|difference|new", t[m.start():m.end()] + t[m.end():m.end() + 5])), None)
    fare = money(fm.group(1) or fm.group(2))[0] if fm else None; bare = None
    if not fare and (bare := re.search(r"(?i)\b(?:fare|ticket(?: price)?)(?: (?:is|was|of|cost))? (\d[\d,]*(?:\.\d+)?)\b(?!\s?%| ?(?:days?|hours?))", t)): fare = ("", float(bare.group(1).replace(",", "")))
    refundable = change = cancel = early = kept = None; diff = False
    clauses = [c for s in sentences(t) for c in re.split(r"(?i);|, (?:and |but )?(?=(?:the |a |any )?(?:change|cancel\w*|refund|non-?refund|no-?show|name|first|one|two|bag|check|carry|no changes|(?:[$€£]|USD |EUR |GBP |AUD )?0(?:\.00)? )|(?=no changes)|(?=(?:\d+ )?free changes?\b|(?:\d+(?:\.\d+)?\s?%|(?:[A-Z]{3}|[$€£¥])\s?\d[\d,.]*) (?:cancel|change|refund)))| but | and (?=(?:the |a |any )?(?:change|cancel\w*|refund|non-?refund|no-?show)s? )", s)]
    said = [c.strip() for c in clauses if not c.strip().endswith("?") and re.search(r"(?i)chang\w*|cancel\w*|refund|no-?show|bag|carry-on", c) and re.search(r"(?i)\bfees?\b|charge|penalt\w*|allow\w*|permit\w*|refundable|refunds?\b|\bfree\b|non-?|includ\w*|forfeit|within|not |credit|less|minus|cost|(?:\d%|[A-Z]{3} ?\d[\d,.]*|[$€£¥]\d[\d,.]*) (?:cancel|change)\w*|: \d (?:checked |free )?bags?", c)]
    said = [c for c in said if not re.search(r"(?i)\b(?:want\w*|would like|need\w*|asks?|asked|wish\w*) (?:to|a|for)\b", c)]
    for c in said:
        if re.search(NOREF, c) and not re.search(r"(?i)no-?show", c): refundable = False
        elif re.search(YESREF, c) and refundable is None: refundable = True
        if re.search(r"(?i)\bchang\w*|date move|rebook\w*", c) and change is None:
            if re.search(r"(?i)\bno (?:date )?changes?\b(?! fee| charge| penalt| cost)", c): change = "no"
            elif re.search(r"(?i)no change fee|without (?:a )?(?:fee|charge)|free (?:of charge|changes?)|changes? (?:are |is )?free|no fee", c): change = ((fare or ("USD", 0))[0], 0)
            elif re.search(r"(?i)(?:not|no) (?:changes?|allowed|permitted|changeable)|cannot be changed|non-?changeable", c) and not money(c): change = "no"
            else: change = _amount(c, fare)
        elif re.search(r"(?i)cancel\w*|refund\w*", c) and cancel is None and not re.search(r"(?i)no-?show", c):
            if re.search(r"(?i)no cancel\w* fee|free cancel\w*|cancel\w* (?:is |are )?free|full(?:y)? refund|without (?:a )?(?:fee|charge)", c): cancel = ((fare or ("USD", 0))[0], 0)
            else: cancel = _amount(c, fare)
            back_pc = re.search(r"(?i)(\d+(?:\.\d+)?)\s?% (?:(?:of (?:the )?(?:fare|price|ticket) )?(?:is |are )?(?:refund\w*|back|returned)|(?:of (?:the )?(?:fare|price|ticket)) back)|\brefund\w* (?:of |is |are |at )?(\d+(?:\.\d+)?)\s?%", c)
            if back_pc and fare and not re.search(r"(?i)fee|charge|penalt|credit|voucher", c): cancel = (fare[0], round(fare[1] * (100 - float(back_pc.group(1) or back_pc.group(2))) / 100, 2))
            low = re.search(r"(?i)\b(?:at least|minimum(?: of)?|min\.?|not less than|no less than)\s*(?:(?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|[$€£₹])\s?)?(\d[\d,]*(?:\.\d+)?)(?!\s?%)", c); pc = re.search(r"(\d+(?:\.\d+)?)\s?%", c)
            if low and pc and fare: x, y = round(fare[1] * float(pc.group(1)) / 100, 2), float(low.group(1).replace(",", "")); cancel = (fare[0], max(x, y)); lines.append(f"{pc.group(1)}% of {fmt_money(*fare)} is {fmt_money(fare[0], x)}, and the minimum is {fmt_money(fare[0], y)}, so the fee kept is {fmt_money(*cancel)}."); early = lines.pop()
            elif (pick := re.search(r"(?i)\b(lower|lesser|smaller|higher|greater|larger)(?: of)?\b", c)) and pc and fare and (flat := [m for m in money(c) if m[0] == fare[0] and m[1] != fare[1]]):
                x, y = round(fare[1] * float(pc.group(1)) / 100, 2), flat[0][1]; low_one = pick.group(1).lower()[0] in "ls" and pick.group(1).lower() != "larger"; cancel = (fare[0], (min if low_one else max)(x, y)); early = f"{pc.group(1)}% of {fmt_money(*fare)} is {fmt_money(fare[0], x)}, against {fmt_money(fare[0], y)}, so the fee is {fmt_money(*cancel)}."
            elif bare and pc and fare: cancel = (fare[0], round(fare[1] * float(pc.group(1)) / 100, 2))
            if pc and not fare and cancel is None and not re.search(r"(?i)credit|voucher|refund", c): kept = pc.group(1); refundable = True if refundable is None else refundable
            if cancel and cancel[1] and refundable is None and not re.search(r"(?i)credit|voucher", c): refundable = True
        diff = diff or bool(re.search(r"(?i)fare difference|difference in fare", c))
    if change is None and re.search(r"(?i)\bno (?:date )?changes?\b(?! fee| charge| penalt| cost)", t): change = "no"; said = said or [t]
    own = bool(said) and (refundable is not None or change is not None or cancel is not None or re.search(r"(?i)\bbags?\b|baggage|carry-on", " ".join(said)))
    if own: rules = said; src = ["the fare rules in the request"]
    elif row:
        refundable = row[3]; rules = list(row[5]); src = [row[6]]; change = ("USD", 0) if row[4] == 0 else row[4]
        lines.append(f"{row[0]} {'can be refunded' if refundable else 'cannot be refunded to your card'} under its ordinary rules (page read on {row[7]}). {'. '.join(rules)}.")

    # the US rules that override the fare
    law = None; soft = False
    booked = next((k for a, b, k, u, _ in lengths(t) if u == "hour" and re.match(r"(?i)\s*(?:ago|after (?:booking|purchase|buying|paying)|later)", t[b:b + 20])), None)
    ahead = next(((k, u) for a, b, k, u, _ in lengths(t) if u in ("day", "week", "month") and re.match(r"(?i)\s*(?:before (?:the )?(?:departure|flight|travel)|from now|away|out\b|ahead|later)", t[b:b + 28]) or u in ("day", "week", "month") and re.search(r"(?i)(?:flight|flies|fly|flying|departs?|departing|departure|travel|leaves?|leaving|go|trip|it)(?: is|'s)? in\s*$", t[:a])), None)
    days = ahead[0] * {"day": 1, "week": 7, "month": 30}[ahead[1]] if ahead else None
    ds = found_dates(t, today); near = lambda a: t[max(0, a - 40):a]
    dep = next((d for a, _, d, _ in ds if re.search(r"(?i)\b(?:depart\w*|flight|fl(?:y|ies|ying)|travel\w*|leaves?|leaving)\b[^.;,]*$", near(a))), None)
    bk = next((d for a, _, d, _ in ds if re.search(r"(?i)\b(?:booked|bought|purchased|paid)\b[^.;,]*$", near(a))), None)
    if dep and bk: days = (dep - bk).days
    if booked is None and re.search(r"(?i)(?:booked|bought|purchased)[^.;]*\b(?:this morning|an? hour ago|minutes ago|earlier today|today)\b|within (?:the first )?24 hours of (?:booking|purchase)", t) and not re.search(r"(?i)policy", t): booked = 23
    near_day = booked is None and re.search(r"(?i)\b(?:booked|bought|purchased)\b[^.;]*\byesterday\b|\byesterday\b[^.;]*\b(?:booked|bought|purchased)\b", t)
    us = bool(re.search(US, t)); agent = re.search(r"(?i)travel agen\w+|expedia|booking\.com|priceline|orbitz|kayak|online agency|third[- ]party", t)
    shift = moved(t); delay = shift if shift is not None else late
    cancelled = re.search(r"(?i)airline cancel\w+|flight (?:was|is|has been|got) cancel\w+|cancel\w+ by the (?:airline|carrier)|(?:they|delta|united|american|southwest|jetblue) cancel\w+ (?:the|my|our) flight", t)
    if us and booked is not None and booked <= 24:
        if agent: lines.append("The US 24-hour rule binds airlines, not travel agencies, so the agency's own terms decide.")
        elif days is not None and days >= 7: law = f"{'This was ' + plural(booked, 'hour') if booked != 23 else 'This was less than 24 hours'} after booking and at least 7 days before departure, so the US 24-hour rule applies: the airline must allow a full refund with no penalty, unless it offered a free 24-hour hold instead."
        elif days is not None: lines.append(f"The US 24-hour rule does not help: the flight was {plural(days, 'day')} away when booked and the rule needs at least 7.")
        elif not own_rules(t) and not re.search(r"(?i)basic", t): lines.append(f"Yes, if the flight leaves at least 7 days from when you booked. {plural(booked, 'hour') + ' after booking' if booked != 23 else 'Less than 24 hours after booking'}, the US 24-hour rule then gives a full refund with no penalty, unless the airline offered a free 24-hour hold instead."); soft = True; src.append(DOT); missing.append("the departure date")
        else: missing.append("the departure date: the US 24-hour rule needs at least 7 days between booking and departure")
    if us and near_day and not agent and not (days is not None and days < 7):
        lines.append("Yes, if fewer than 24 hours have passed since you booked. The US 24-hour rule then gives a full refund with no penalty on a ticket booked with the airline at least 7 days before departure, unless the airline offered a free 24-hour hold instead. After 24 hours, the rules of your fare decide."); soft = True; missing.append("the hour you booked")
        if days is None: missing.append("the departure date")
        src.append(DOT)
    if us and (cancelled or delay is not None):
        intl = re.search(r"(?i)\binternational|london|paris|tokyo|sydney|toronto|mexico|frankfurt|dublin|rome|madrid", t); need = 6 if intl else 3
        why = "The airline cancelled the flight" if cancelled else f"The airline moved the flight by {plural(delay, 'hour')}, which meets the {need}-hour limit for {'international' if intl else 'domestic'} flights" if shift is not None else f"A delay of {delay} hours meets the {need}-hour limit for {'international' if intl else 'domestic'} flights"
        if cancelled or delay >= need: law = why + ", so under US rules a passenger who does not travel and turns down the alternatives is due a refund, even on a non-refundable ticket."
        else: soft = shift is not None; lines.append(f"{'No refund is due under US rules on this change alone. ' if soft else ''}A {delay:g}-hour {'change' if shift is not None else 'delay'} is under the US limit of {need} hours for a refund.")
    by_airline = cancelled and not re.search(r"(?i)cancel\w* by (?:the |a )?(?:passenger|customer|travell?er|me\b|us\b)", t) and (re.search(r"(?i)by the (?:airline|carrier)|(?:airline|carrier) (?:has |have )?cancel", cancelled.group(0)) or re.search(r"(?i)\bflight\b", cancelled.group(0)))
    if by_airline and not law and not us:
        law = "The airline cancelled the flight. Under US, EU and UK rules a passenger who turns down rebooking is owed the money back, even on a non-refundable ticket, and need not accept a voucher. Other countries can differ."; missing.append("the countries flown from and to, which decide whose rules apply"); src = src + [EU261]
    if by_airline and law and len(set(money(t))) == 1: law += f" That is the {fmt_money(*money(t)[0])} you paid."
    if law: src = src + [DOT]; lines.insert(0, "Yes, a full refund is due. " + law)
    elif not own and not row:
        if soft: return _out(None, None, None, None, ["US 24-hour rule"], src, "Rules found", " ".join(lines), 0.8, missing + ["the fare name, for the rules after 24 hours"], None)
        rule = quoted_rule(t)
        if rule: return _out(None, None, None, None, [rule], ["the fare rules in the request"], "Rules found", " ".join(lines + [f"The rule that decides this is: \"{rule}\"."]), 0.5, ["how the rule applies to the facts given"], None)
        missing.insert(0, "the fare rules, or the airline and fare name"); return _out(None, None, None, None, [], src, "Unclear", " ".join(lines + ["The fare rules are not in the text and this fare is not one we hold."]), 0.3, missing, None)
    noshow = re.search(r"(?i)\b(?:missed|did not (?:show|turn) up|didn't (?:show|turn) up|was a no-?show|no-?showed)\b", t)
    back = None
    if own:
        if refundable is not None: lines.insert(1 if law else 0, "The ticket is refundable" + (f", less a {fmt_money(*cancel)} charge" if cancel and cancel[1] else "") + "." if refundable else "The ticket is not refundable" + (" under its own rules." if law else "."))
        tax = re.search(r"(?i)\btax\w*(?: and (?:fees|charges))?[^.;\d$€£]{0,15}((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|[$€£₹])\s?\d[\d,]*(?:\.\d+)?)[^.;]{0,12}\b(?:are|is|can be|get) (?:refund\w*|returned)", t)
        if tax and refundable is False: x = money(tax.group(1))[0]; back = x; lines.append(f"The taxes come back, so you get {fmt_money(*x)}.")
        if early: lines.append(early)
        if kept: lines.append(f"Cancelling costs {kept}% of the fare.")
        if change == "no": lines.append("Changes are not allowed.")
        elif (then := re.search(r"(?i)\b(?:1|one|first) (?:free )?change\b[^.;]{0,20}?(?:free)?[^.;]{0,12}\b(?:then|after that|afterwards|further changes?)\b[^.;\d$€£]{0,20}((?:USD|EUR|GBP|AUD|CAD|[$€£])\s?\d[\d,]*(?:\.\d+)?)", t)):
            used = re.search(r"(?i)\b(?:already|have) (?:\w+ )?(?:changed|used)|\bsecond change|\bnext change|\bchanged (?:it )?once", t); x = money(then.group(1))[0]; change = x if used else change
            lines.append(f"The next change costs {fmt_money(*x)}, because the free one is used." if used else f"The first change is free and each one after it costs {fmt_money(*x)}.")
        elif change and not change[1] and re.search(r"(?i)\b(?:1|one) free change\b", t): lines.append("One change is free. The rules given do not say what a further change costs.")
        elif change: lines.append(("There is no change fee" if not change[1] else f"Changing it costs {fmt_money(*change)}") + (" plus any fare difference." if diff else "."))
        if noshow and any(re.search(r"(?i)no-?show", c) for c in said): c = next(c for c in said if re.search(r"(?i)no-?show", c)); lines.append(f"This was a no-show, so this rule decides: \"{c}\".")
        elif refundable and fare and not law and (not cancel or cancel[0] == fare[0]) and re.search(r"(?i)cancel|refund", t): back = (fare[0], max(0, round(fare[1] - (cancel[1] if cancel else 0), 2))); lines.append(f"On a {fmt_money(*fare)} fare that returns {fmt_money(*back)}.")
        new = re.search(r"(?i)\b(?:new|later|replacement|other)\b[^.;]{0,25}?\b(?:costs?|is|at|fare of|priced at)\s*((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|\$|€|£|₹)\s?\d[\d,]*(?:\.\d+)?)", t)
        less = re.search(r"(?i)\b((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|[$€£₹])\s?\d[\d,]*(?:\.\d+)?) (cheaper|less|lower|more expensive|dearer|more|higher)\b", t); less = less if less and re.search(r"(?i)\b(?:new|later|replacement|other) (?:fare|flight|ticket|date|price)", t) else None
        if less and isinstance(change, tuple) and money(less.group(1))[0][0] == change[0]:
            x = money(less.group(1))[0]; up = less.group(2).lower() in ("more expensive", "dearer", "more", "higher")
            lines.append(f"You pay {fmt_money(change[0], round(change[1] + (x[1] if up else 0), 2))}: the {fmt_money(*change)} fee" + (f" plus the {fmt_money(*x)} fare difference." if up else f". The new fare is {fmt_money(*x)} cheaper; whether that is given back depends on the rules, and many fares keep it."))
        elif new and fare and isinstance(change, tuple):
            n = money(new.group(1))[0]
            if n[0] == fare[0] == change[0] or not change[1]: gap = max(0, n[1] - fare[1]); lines.append(f"Moving to the {fmt_money(*n)} fare costs {fmt_money(fare[0], round(change[1] + gap, 2))} in all: {fmt_money(fare[0], change[1])} fee and {fmt_money(fare[0], round(gap, 2))} fare difference.")
        bag = [c for c in said if re.search(r"(?i)\bbags?\b|baggage|carry-on", c)]
        none = re.search(r"(?i)\b(?:0|no|zero) (?:free )?(?:checked|hold) (?:bags?|baggage|luggage)", t)
        if none: lines.append("No checked bag is included.")
        elif bag and re.search(r"(?i)\bbags?\b|baggage|luggage", t): lines.append("Bags: " + "; ".join(re.sub(r"^[^:]*:\s+(?=\w)", "", b) for b in bag).rstrip(".") + ".")
        if refundable is None and not law and not (isinstance(change, tuple) and re.search(r"(?i)\b(?:chang|switch|mov)\w*", t) and not re.search(r"(?i)refund|cancel|money back|get back", t)): missing.append("whether the fare is refundable")
    if law: refundable = True
    if bare: lines = [re.sub(r" +", " ", x) for x in lines]
    if noshow and refundable and not law and any(re.search(r"(?i)no-?show", c) and re.search(NOREF, c) for c in said): refundable = False; back = None; lines = ["No refund is due. This was a no-show, and the rules give nothing back for one: \"" + next(c for c in said if re.search(r"(?i)no-?show", c)).rstrip(".") + "\"."] + [x.replace("The ticket is refundable", "If it had been cancelled before departure it was refundable") for x in lines if x.startswith("The ticket is refundable")]
    if row and not own and not law and re.search(r"(?i)\bbags?\b|baggage|luggage|carry[- ]?on", t) and not re.search(r"(?i)refund|cancel|money back|\bchang", t):  # asked about bags
        rule = [r for r in rules if re.search(r"(?i)\bbags?\b|carry-on", r)]
        if rule: return _out(row[0], refundable, change, cancel, rules, src, "Rules found", f"{row[0]}: {'; '.join(x[0].lower() + x[1:] if not x[:1].isdigit() else x for x in rule)}. From the airline's page read on {row[7]}.", 0.88, missing, None)
    if row and not own and not law and change is None and re.search(r"(?i)\bchang\w*|\bswitch|\bmove\b", t) and not re.search(r"(?i)refund|cancel|money back", t):  # asked about changing, not about a refund
        rule = next((r for r in rules if re.search(r"(?i)\bchang\w*|upgraded", r)), None)
        if rule: lines.insert(0, f"On changing: {rule[0].lower() + rule[1:]}."); return _out(row[0], refundable, "no" if re.search(r"(?i)not allowed|must be upgraded", rule) else None, cancel, rules, src, "Not allowed" if re.search(r"(?i)not allowed|must be upgraded", rule) else "Rules found", " ".join(lines), 0.85, missing, None)
    v = "Refundable" if refundable else "Not refundable" if refundable is False else "Rules found"
    return _out(row[0] if row else None, refundable, change, cancel, rules, src, v, " ".join(lines), 0.85 if not missing else 0.7, missing, back)

def _out(fare, refundable, change, cancel, rules, src, verdict, answer, conf, missing, back):
    amt = lambda x: {"currency": x[0], "amount": x[1]} if isinstance(x, tuple) else None
    return {"fare": fare, "refundable": refundable, "change_fee": change[1] if isinstance(change, tuple) else None, "change_fee_currency": change[0] if isinstance(change, tuple) and change[1] else None, "changes_allowed": False if change == "no" else True if isinstance(change, tuple) else None,
            "cancellation_charge": amt(cancel), "refund": amt(back), "rules": rules, "sources": src, "verdict": verdict, "answer": answer, "confidence": conf, "missing": missing, "engine": "fare"}

CASH = r"(?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|[$€£₹])\s?\d[\d,]*(?:\.\d+)?"
PRICE = r"(?:(?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|JPY|CHF|[$€£₹])\s?)?\d[\d,]*(?:\.\d+)?(?!\s?%| ?(?:days?|hours?|hrs?|months?|weeks?|minutes?)\b)"
def _cash(w):
    m = money(w); return m[0] if m else ("", float(w.replace(",", "")))
def _money(c, x): return fmt_money(c, x).strip()

def swap_cost(t):
    """'moving it costs 40 plus the difference, old fare 210, new fare 265'."""
    fee = re.search(rf"(?i)\b(?:chang\w*|mov\w*|switch\w*|rebook\w*|swap\w*|amend\w*)\b[^.;?]{{0,30}}?({PRICE})(?: dollars| pounds| euros)?[^.;?]{{0,20}}\b(?:difference|diff)\b", t); old = re.search(rf"(?i)\b(?:old|original|current|existing|first|paid)(?: (?:fare|price|ticket|flight))?(?: (?:was|is|of|cost))? ({PRICE})", t); new = re.search(rf"(?i)\bnew(?: (?:fare|price|ticket|flight|one))?(?: (?:was|is|of|costs?))? ({PRICE})", t)
    if not fee or not old or not new or re.search(r"\d\s?%", t): return None
    (c, f), (d, a), (e, b) = _cash(fee.group(1)), _cash(old.group(1)), _cash(new.group(1)); cur = c or d or e
    if len({x for x in (c, d, e) if x}) > 1 or len(re.findall(r"\d[\d,]*(?:\.\d+)?", t)) != 3: return None
    gap = max(0, b - a); return _out(None, None, (cur, f), None, [fee.group(0).strip()], ["the fare rules in the request"], "Rules found", f"{_money(cur, f + gap)} in all: the {_money(cur, f)} charge plus the {_money(cur, gap)} difference between {_money(cur, a)} and {_money(cur, b)}." if b >= a else f"{_money(cur, f)}: the charge only. The new fare is {_money(cur, a - b)} lower; whether that comes back depends on the rules.", 0.88, [], None)

def free_until(t):
    """'free cancellation until 24 hours before departure, after that 100%', and how long is left."""
    U = {"hour": 1, "day": 24, "week": 168}; L = r"(\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|ten)[ -](hour|day|week)s?"; n = lambda w: float(w) if w[0].isdigit() else _n(w) if w.lower() not in ("a", "an") else 1
    a = re.search(rf"(?i)\b(?:free (?:to )?cancel\w*|cancel\w* (?:is |are )?(?:for )?free|full refund|fully refundable|no (?:charge|fee))\b[^.;]{{0,30}}?\b(?:until|till|up to|if|at least|more than|by|over)\b[^.;\d]{{0,20}}{L} (?:before|ahead|prior)", t); b = re.search(rf"(?i)\b(?:after that|afterwards|after|later|then|within|less than|inside|otherwise)\b[^.;]{{0,30}}?(?:(\d+(?:\.\d+)?)\s?%|({PRICE}))", t[a.end():]) if a else None
    left = re.search(rf"(?i)\b(?:leaves?|leaving|departs?|departure is|flies|flight is|takes? off|fly|flying|travel\w*|goes)\b[^.;?]{{0,15}}?\b(?:in|is)? ?{L}(?! before)", t[a.end():]) if a and b else None
    if not left: return None
    rest = t[a.end():]; rest = rest.replace(b.group(0), " ").replace(left.group(0), " "); paid = [m for m in money(rest)]; lim, h = n(a.group(1)) * U[a.group(2).lower()], n(left.group(1)) * U[left.group(2).lower()]
    if len(set(paid)) > 1: return None
    ok = h >= lim; ask = f"Free cancellation ends {a.group(1)} {a.group(2)}{'' if a.group(1) in ('1', 'a', 'an') else 's'} before departure, and the flight leaves in {left.group(1)} {left.group(2)}{'' if left.group(1) in ('1', 'a', 'an') else 's'}"
    charge = None if ok else (paid[0][0], paid[0][1] * float(b.group(1)) / 100) if b.group(1) and paid else _cash(b.group(2)) if b.group(2) else None
    if ok: tail = "You can still cancel free of charge" + (f" and get {fmt_money(*paid[0])} back." if paid else ".")
    elif charge and paid and charge[0] in ("", paid[0][0]): back = max(0, round(paid[0][1] - charge[1], 2)); tail = f"The charge is now {b.group(1) + '%' if b.group(1) else _money(*charge)}, so on {fmt_money(*paid[0])} you would get {'nothing' if not back else fmt_money(paid[0][0], back)} back."
    else: tail = f"The charge is now {b.group(1) + '% of the fare' if b.group(1) else b.group(2)}."
    back = (paid[0][0], paid[0][1] if ok else max(0, round(paid[0][1] - charge[1], 2))) if paid and (ok or charge) else None
    return _out(None, ok or bool(back and back[1]), None, charge, [a.group(0).strip(), b.group(0).strip()], ["the fare rules in the request"], "Refundable" if ok or back and back[1] else "Not refundable" if back or b.group(1) == "100" else "Rules found", f"{ask}, so {'it is still in time' if ok else 'that has passed'}. {tail}", 0.87, [], back)

def keeps(t):
    """'the airline keeps EUR 90' from a ticket at one price."""
    k = re.search(rf"(?i)\b(?:keeps?|retains?|holds? back|withholds?|deducts?|takes? off)\b (?:back )?({CASH})", t)
    if not k or not re.search(r"(?i)\bcancel", t) or re.search(r"\d\s?%|(?i:\bno-?show|\bhours?\b|\bdays?\b)", t): return None
    rest = t.replace(k.group(0), " "); tax = re.search(rf"(?i)\btax\w*(?: and fees)?[^.;\d]{{0,12}}({CASH})[^.;?]{{0,30}}\b(?:back|refund\w*|returned)\b", rest); rest = rest.replace(tax.group(0), " ") if tax else rest; fare = set(money(rest)); c, x = money(k.group(1))[0]; per = re.match(r"(?i) (?:per|a|each|for each)\b ?(?:ticket|passenger|person|seat)?", t[k.end():]); many = re.search(rf"(?i)\b{NUM} (?:tickets?|passengers?|people|seats?)\b", t)
    if bool(many) != bool(per) or many and re.search(r"(?i)\beach\b", rest) or re.search(NOREF, t): return None
    x *= _n(many.group(1)) if per else 1
    if len(fare) != 1 or next(iter(fare))[0] != c or next(iter(fare))[1] < x: return None
    f = next(iter(fare))[1]; back = round(f - x, 2); T = money(tax.group(1))[0][1] if tax else 0; back = max(back, T)
    return _out(None, True, None, (c, x), [k.group(0).strip()], ["the fare rules in the request"], "Refundable", f"You get {fmt_money(c, back)} back: {fmt_money(c, f)} less the {fmt_money(c, x)} kept." + (f" That includes the {fmt_money(c, T)} of taxes, if they are part of the {fmt_money(c, f)}." if tax else ""), 0.86, [], (c, back))

def _hours(t, rx):
    m = re.search(rf"(?i){rx}", t); return m and (float(m.group("n")) if m.group("n")[0].isdigit() else 1 if m.group("n").lower() in ("a", "an") else _n(m.group("n"))) * {"hour": 1, "day": 24, "week": 168, "month": 720}[m.group("u").lower()]
SPAN = r"(?P<n>\d+|an?|one|two|three|four|five|six|seven|ten) (?P<u>hour|day|week|month)s?"

def tiers(t):
    """'70% back if cancelled a week or more ahead and 30% otherwise', cancelled 4 days ahead."""
    m = re.search(rf"(?i)\b(refund\w*|charge\w*|fee|penalty)\b[^.;\d]{{0,20}}(\d+(?:\.\d+)?)\s?%[^.;%]{{0,40}}?\b(?:at least |more than |over )?{SPAN}(?: or more| or longer)? (?:ahead|before|out|in advance|prior|notice)[^.;%]{{0,30}}?(\d+(?:\.\d+)?)\s?% (?:otherwise|after(?: that)?|later|if later|within|less|closer)", t); fare = set(money(t))
    if not m or len(fare) != 1 or len(re.findall(r"\d\s?%", t)) != 2: return None
    rest = t.replace(m.group(0), " "); lim = _hours(m.group(0), SPAN + r"(?: or more| or longer)? (?:ahead|before|out|in advance|prior|notice)"); h = _hours(rest, SPAN + r" (?:ahead|before|out|in advance|prior|to go|away|notice)")
    if lim is None or h is None or re.search(r"(?i)\b(?:more than|over)\b", m.group(0)) and h == lim: return None
    p = float(m.group(2) if h >= lim else m.group(5)); kept = not m.group(1).lower().startswith("refund"); c, v = next(iter(fare)); back = round(v * ((100 - p) if kept else p) / 100, 2)
    return _out(None, back > 0, None, (c, round(v - back, 2)), [m.group(0).strip()], ["the fare rules in the request"], "Refundable" if back else "Not refundable", f"You get {fmt_money(c, back)} back. {'That is at least' if h >= lim else 'That is less than'} {'one' if m.group('n').lower() in ('a', 'an') else m.group('n')} {m.group('u')}{'' if m.group('n').lower() in ('a', 'an', 'one', '1') else 's'} ahead, so the {p:g}% {'charge' if kept else 'refund'} applies to {fmt_money(c, v)}.", 0.86, [], (c, back))

def change_by(t, today):
    """'changes allowed up to 3 days before departure', with the date of the flight."""
    m = re.search(rf"(?i)\b(chang\w*|cancel\w*|refund\w*)\b[^.;]{{0,30}}\b(?:up to|until|till|at least|no later than|not less than)\b[^.;\d]{{0,12}}{SPAN} (?:before|prior|ahead)", t); ds = found_dates(t, today)
    if not m or not ds or len(ds) > 2 or m.group("u").lower() == "month" or money(t) or "%" in t or not re.search(r"(?i)\b(?:can|still|too late|allowed|able|may)\b[^.]*\?", t): return None
    fly = next((d for a, b, d, _ in ds if re.search(r"(?i)\b(?:flight|fl(?:y|ies|ying)|depart\w*|leav\w+|travel\w*)\b[^.;?]{0,20}$", t[max(0, a - 45):a])), None); now = next((d for *_, d, _ in ds if d != fly), today)
    if not fly or now > fly: return None
    last = fly - dt.timedelta(hours=_hours(m.group(0), SPAN)); ok = now <= last; w = "change" if m.group(1).lower().startswith("chang") else "cancel"
    if m.group("u").lower() == "hour" and (fly - now).days * 24 - _hours(m.group(0), SPAN) in range(-24, 25): return None  # the hour of departure decides
    return _out(None, None, None, None, [m.group(0).strip()], ["the fare rules in the request"], "Allowed" if ok else "Not allowed", f"{'Yes' if ok else 'No, it is too late'}. The last day to {w} was {say(last)}".replace("was", "is" if ok else "was") + f", and it is {say(now)}. The flight is on {say(fly)}.", 0.87, [], None)

def several(t):
    """'4 tickets at $150 each, $35 cancellation fee per ticket'."""
    k = re.search(rf"(?i)\b{NUM} (?:tickets?|passengers?|people|seats?)\b[^.;?€£$\d]{{0,20}}({CASH}) (?:each|per \w+|a \w+|apiece)", t); f = re.search(rf"(?i)({CASH}) (?:\w+ )?(?:cancel\w*|refund|admin\w*) (?:fee|charge|penalty)?[^.;?]{{0,12}}(?:per|a|each|for each) ?(?:ticket|passenger|person|seat)?|\bcancel\w*[^.;?€£$\d]{{0,20}}({CASH}) (?:per|a|each) ?(?:ticket|passenger|person|seat)?", t)
    if re.search(NOREF, t) or not k or not f or len(money(t)) != 2 or "%" in t or not re.search(r"(?i)refund|back|cancel", t): return None
    n = _n(k.group(1)); (c, p), (d, x) = money(k.group(2))[0], money(f.group(1) or f.group(2))[0]
    if c != d or x > p: return None
    back = round(n * (p - x), 2); return _out(None, back > 0, None, (c, x * n), [f.group(0).strip()], ["the fare rules in the request"], "Refundable", f"You get {fmt_money(c, back)} back in total: {n} tickets at {fmt_money(c, p)} is {fmt_money(c, n * p)}, less {n} fees of {fmt_money(c, x)}, {fmt_money(c, n * x)}.", 0.87, [], (c, back))

def own_choice(t):
    """A passenger who cancelled is not owed the fixed sum for a cancelled flight."""
    if not re.search(r"(?i)\b(?:I|we)(?: have|'ve)? cancel\w+\b[^.?]*\b(?:myself|ourselves|my (?:own )?(?:trip|booking|ticket|flight))|\bcancel\w* (?:it |the \w+ )?(?:myself|ourselves)\b", t) or not re.search(r"(?i)compensat|e[cu] ?261|uk ?261", t) or re.search(r"(?i)\bif I\b|\b(?:airline|they|carrier|ryanair|easyjet|klm|lufthansa|british airways|air france|iberia|wizz air|vueling)\b[^.?]{0,20}\b(?:cancel|delay|late)", t): return None
    return _out(None, None, None, None, ["Fixed compensation is for flights the airline cancels or runs late"], [EU261], "No compensation due", "No. Fixed compensation under UK and EU rules is owed when the airline cancels or delays the flight, not when the passenger cancels. Your fare's own rules decide any refund, and unused taxes can often be claimed back.", 0.88, [], None)

def check_fare(text, today=None):
    """The rules reader, with a few whole questions worked out first and a travel month read as a date."""
    today = today or dt.datetime.now(dt.timezone.utc).date(); t = re.sub(r"\s+", " ", currencies(text.replace("’", "'"))).strip()
    text = re.sub(r"(?i)\b((?:mov|chang|reschedul|shift|push|brought|retim)\w*\b[^.;?]{0,30}?)\b(an?|one|two|three|\d) days? (earlier|later|forward|back)\b", lambda k: f"{k.group(1)}{24 * (1 if k.group(2).lower() in ('a', 'an') else _n(k.group(2)))} hours {k.group(3)}", text)
    x = own_choice(t) or swap_cost(t) or tiers(t) or free_until(t) or keeps(t) or change_by(t, today) or several(t)
    if x: return x
    m = re.search(r"(?i)\b(?:flight|flights|fly|flying|travel\w*|trip|leaving|departing|departs|leaves)\b(?: \w+){0,4}? in (January|February|March|April|May|June|July|August|September|October|November|December)\b(?! \d)", t)
    if m:  # 'a flight in March': counted from the first of that month
        k = dt.datetime.strptime(m.group(1).title(), "%B").month; d = dt.date(today.year + (k < today.month), k, 1)
        if (d - today).days >= 7: text = t[:m.end()] + f" (at least {(d - today).days} days away)" + t[m.end():]
    return _check_fare(text, today)
