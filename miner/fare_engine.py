"""What a ticket's rules allow: refund, change, cancellation charge and bags.

Uses the rules given in the text, or the airline's published page for the fares listed here. Applies the US
24-hour rule and the US rule on cancelled or badly delayed flights when the facts show that they apply.
"""
import datetime as dt, re
from dates import fmt_money, found_dates, lengths, money, plural, say, sentences
from engine import currencies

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

def check_fare(text, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    t = re.sub(r"[ \t]+", " ", currencies(text.replace("’", "'"))).strip(); lines, missing, rules, src = [], [], [], []
    x = claim_only(t) or booked_train(t) or advance_purchase(t) or multiplied(t) or bag_cost(t)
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
            low = re.search(r"(?i)\b(?:at least|minimum(?: of)?|min\.?|not less than|no less than)\s*(?:(?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|[$€£₹])\s?)?(\d[\d,]*(?:\.\d+)?)(?!\s?%)", c); pc = re.search(r"(\d+(?:\.\d+)?)\s?%", c)
            if low and pc and fare: x, y = round(fare[1] * float(pc.group(1)) / 100, 2), float(low.group(1).replace(",", "")); cancel = (fare[0], max(x, y)); lines.append(f"{pc.group(1)}% of {fmt_money(*fare)} is {fmt_money(fare[0], x)}, and the minimum is {fmt_money(fare[0], y)}, so the fee kept is {fmt_money(*cancel)}."); early = lines.pop()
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
    law = None
    booked = next((k for a, b, k, u, _ in lengths(t) if u == "hour" and re.match(r"(?i)\s*(?:ago|after (?:booking|purchase|buying|paying)|later)", t[b:b + 20])), None)
    ahead = next(((k, u) for a, b, k, u, _ in lengths(t) if u in ("day", "week", "month") and re.match(r"(?i)\s*(?:before (?:the )?(?:departure|flight|travel)|from now|away|out\b|ahead|later)", t[b:b + 28]) or u in ("day", "week", "month") and re.search(r"(?i)(?:flight|flies|fly|departs?|departure|travel) (?:is )?in\s*$", t[:a])), None)
    days = ahead[0] * {"day": 1, "week": 7, "month": 30}[ahead[1]] if ahead else None
    ds = found_dates(t, today); near = lambda a: t[max(0, a - 40):a]
    dep = next((d for a, _, d, _ in ds if re.search(r"(?i)\b(?:depart\w*|flight|fl(?:y|ies|ying)|travel\w*|leaves?|leaving)\b[^.;,]*$", near(a))), None)
    bk = next((d for a, _, d, _ in ds if re.search(r"(?i)\b(?:booked|bought|purchased|paid)\b[^.;,]*$", near(a))), None)
    if dep and bk: days = (dep - bk).days
    if booked is None and re.search(r"(?i)(?:booked|bought|purchased)[^.;]*\b(?:this morning|an? hour ago|minutes ago|earlier today|today)\b|within (?:the first )?24 hours of (?:booking|purchase)", t) and not re.search(r"(?i)policy", t): booked = 23
    us = bool(re.search(US, t)); agent = re.search(r"(?i)travel agen\w+|expedia|booking\.com|priceline|orbitz|kayak|online agency|third[- ]party", t)
    delay = next((k for a, b, k, u, _ in lengths(t) if u == "hour" and (re.search(r"(?i)delay\w*(?: \w+){0,3}\s*$|\b(?:late|later) by\s*$", t[max(0, a - 35):a]) or re.match(r"(?i)[ -]*(?:delay|late\b)", t[b:b + 10]))), None)
    cancelled = re.search(r"(?i)airline cancel\w+|flight (?:was|is|has been|got) cancel\w+|cancel\w+ by the (?:airline|carrier)|(?:they|delta|united|american|southwest|jetblue) cancel\w+ (?:the|my|our) flight", t)
    if us and booked is not None and booked <= 24:
        if agent: lines.append("The US 24-hour rule binds airlines, not travel agencies, so the agency's own terms decide.")
        elif days is not None and days >= 7: law = f"Booked {plural(booked, 'hour') if booked != 23 else 'less than 24 hours'} ago and at least 7 days before departure, so the US 24-hour rule applies: the airline must allow a full refund with no penalty, unless it offered a free 24-hour hold instead."
        elif days is not None: lines.append(f"The US 24-hour rule does not help: the flight was {plural(days, 'day')} away when booked and the rule needs at least 7.")
        else: missing.append("the departure date: the US 24-hour rule needs at least 7 days between booking and departure")
    if us and (cancelled or delay is not None):
        intl = re.search(r"(?i)\binternational|london|paris|tokyo|sydney|toronto|mexico|frankfurt|dublin|rome|madrid", t); need = 6 if intl else 3
        why = "The airline cancelled the flight" if cancelled else f"A delay of {delay} hours meets the {need}-hour limit for {'international' if intl else 'domestic'} flights"
        if cancelled or delay >= need: law = why + ", so under US rules a passenger who does not travel and turns down the alternatives is due a refund, even on a non-refundable ticket."
        else: lines.append(f"A {delay}-hour delay is under the US limit of {need} hours for a refund.")
    by_airline = cancelled and not re.search(r"(?i)cancel\w* by (?:the |a )?(?:passenger|customer|travell?er|me\b|us\b)", t) and (re.search(r"(?i)by the (?:airline|carrier)|(?:airline|carrier) (?:has |have )?cancel", cancelled.group(0)) or re.search(r"(?i)\bflight\b", cancelled.group(0)))
    if by_airline and not law and not us:
        law = "The airline cancelled the flight. Under US, EU and UK rules a passenger who turns down rebooking is owed the money back, even on a non-refundable ticket, and need not accept a voucher. Other countries can differ."; missing.append("the countries flown from and to, which decide whose rules apply"); src = src + [EU261]
    if law: src = src + [DOT]; lines.insert(0, "Yes, a full refund is due. " + law)
    elif not own and not row:
        rule = quoted_rule(t)
        if rule: return _out(None, None, None, None, [rule], ["the fare rules in the request"], "Rules found", " ".join(lines + [f"The rule that decides this is: \"{rule}\"."]), 0.5, ["how the rule applies to the facts given"], None)
        missing.insert(0, "the fare rules, or the airline and fare name"); return _out(None, None, None, None, [], src, "Unclear", " ".join(lines + ["The fare rules are not in the text and this fare is not one we hold."]), 0.3, missing, None)
    noshow = re.search(r"(?i)\b(?:missed|did not (?:show|turn) up|didn't (?:show|turn) up|was a no-?show|no-?showed)\b", t)
    back = None
    if own:
        if refundable is not None: lines.insert(1 if law else 0, "The ticket is refundable" + (f", less a {fmt_money(*cancel)} charge" if cancel and cancel[1] else "") + "." if refundable else "The ticket is not refundable" + (" under its own rules." if law else "."))
        if early: lines.append(early)
        if kept: lines.append(f"Cancelling costs {kept}% of the fare.")
        if change == "no": lines.append("Changes are not allowed.")
        elif change and not change[1] and re.search(r"(?i)\b(?:1|one) free change\b", t): lines.append("One change is free. The rules given do not say what a further change costs.")
        elif change: lines.append(("There is no change fee" if not change[1] else f"Changing it costs {fmt_money(*change)}") + (" plus any fare difference." if diff else "."))
        if noshow and any(re.search(r"(?i)no-?show", c) for c in said): c = next(c for c in said if re.search(r"(?i)no-?show", c)); lines.append(f"This was a no-show, so this rule decides: \"{c}\".")
        elif refundable and fare and not law and (not cancel or cancel[0] == fare[0]) and re.search(r"(?i)cancel|refund", t): back = (fare[0], max(0, round(fare[1] - (cancel[1] if cancel else 0), 2))); lines.append(f"On a {fmt_money(*fare)} fare that returns {fmt_money(*back)}.")
        new = re.search(r"(?i)\b(?:new|later|replacement|other)\b[^.;]{0,25}?\b(?:costs?|is|at|fare of|priced at)\s*((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|\$|€|£|₹)\s?\d[\d,]*(?:\.\d+)?)", t)
        if new and fare and isinstance(change, tuple):
            n = money(new.group(1))[0]
            if n[0] == fare[0] == change[0] or not change[1]: gap = max(0, n[1] - fare[1]); lines.append(f"Moving to the {fmt_money(*n)} fare costs {fmt_money(fare[0], round(change[1] + gap, 2))} in all: {fmt_money(fare[0], change[1])} fee and {fmt_money(fare[0], round(gap, 2))} fare difference.")
        bag = [c for c in said if re.search(r"(?i)\bbags?\b|baggage|carry-on", c)]
        none = re.search(r"(?i)\b(?:0|no|zero) (?:free )?(?:checked|hold) (?:bags?|baggage|luggage)", t)
        if none: lines.append("No checked bag is included.")
        elif bag and re.search(r"(?i)\bbags?\b|baggage|luggage", t): lines.append("Bags: " + "; ".join(re.sub(r"^[^:]*:\s+(?=\w)", "", b) for b in bag).rstrip(".") + ".")
        if refundable is None and not law: missing.append("whether the fare is refundable")
    if law: refundable = True
    if bare: lines = [re.sub(r" +", " ", x) for x in lines]
    v = "Refundable" if refundable else "Not refundable" if refundable is False else "Rules found"
    return _out(row[0] if row else None, refundable, change, cancel, rules, src, v, " ".join(lines), 0.85 if not missing else 0.7, missing, back)

def _out(fare, refundable, change, cancel, rules, src, verdict, answer, conf, missing, back):
    amt = lambda x: {"currency": x[0], "amount": x[1]} if isinstance(x, tuple) else None
    return {"fare": fare, "refundable": refundable, "change_fee": change[1] if isinstance(change, tuple) else None, "change_fee_currency": change[0] if isinstance(change, tuple) and change[1] else None, "changes_allowed": False if change == "no" else True if isinstance(change, tuple) else None,
            "cancellation_charge": amt(cancel), "refund": amt(back), "rules": rules, "sources": src, "verdict": verdict, "answer": answer, "confidence": conf, "missing": missing, "engine": "fare"}
