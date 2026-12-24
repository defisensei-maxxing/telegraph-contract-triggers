"""What a ticket's rules allow: refund, change, cancellation charge and bags.

Uses the rules given in the text, or the airline's published page for the fares listed here. Applies the US
24-hour rule and the US rule on cancelled or badly delayed flights when the facts show that they apply.
"""
import datetime as dt, re
from dates import fmt_money, found_dates, lengths, money, plural, say, sentences
from engine import currencies

DOT = "https://www.transportation.gov/individuals/aviation-consumer-protection/refunds"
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
NOREF = r"(?i)\bnon-?refundable|(?:[$€£]|USD|EUR|GBP|AUD) ?0(?:\.00)? refund|refunds?:? (?:is |of )?(?:[$€£]|USD |EUR |GBP |AUD )0(?:\.00)?(?!\d|[.,]\d)|not refundable|no refunds?\b|refunds? (?:is |are )?(?:not (?:allowed|permitted|available|possible|given)|unavailable)|cannot be refunded|forfeit\w*"
YESREF = r"(?i)(?<!non-)(?<!non)(?<!not )(?<!is it )(?<!it )\b(?:fully |partially )?refundable\b(?!\?)|refunds? (?:is |are )?(?:allowed|permitted|available|given)|(?:can|may) be refunded|refund(?:ed)? (?:less|minus|with|for a)|full refund"
US = r"(?i)\bUS\b|\bU\.S\.|\bUSA\b|united states|american|\bdelta\b|\bunited\b|southwest|jetblue|alaska air|spirit|frontier|hawaiian air|\bDOT\b|new york|\bJFK\b|\bLAX\b|\bORD\b|chicago|dallas|atlanta|boston|seattle|san francisco|los angeles|miami"

def _amount(clause, fare):
    p = re.search(r"(\d+(?:\.\d+)?)\s?(?:%|per ?cent)", clause); c = money(clause)
    if c: return c[0]
    if p and fare: return fare[0], round(fare[1] * float(p.group(1)) / 100, 2)
    return None

def check_fare(text, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    t = re.sub(r"[ \t]+", " ", currencies(text.replace("’", "'"))).strip(); lines, missing, rules, src = [], [], [], []
    row = next((f for f in FARES if re.search(rf"(?i)\b(?:{f[1]})", t) and re.search(rf"(?i)\b(?:{f[2]})\b", t)), None)
    fm = next((m for m in re.finditer(r"(?i)(?:\b(?:fare|ticket|paid|price|booking|cost)\b[^.;,]{0,25}?)((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|\$|€|£|₹)\s?\d[\d,]*(?:\.\d+)?)|((?:USD|EUR|GBP|INR|AUD|NZD|SGD|CAD|\$|€|£|₹)\s?\d[\d,]*(?:\.\d+)?) (?!plus|and|or)(?:[\w-]+ ){0,2}(?:fare(?! difference)|ticket)\b", t) if not re.search(r"(?i)fee|charge|penalt|chang|cancel|refund|difference|new", t[m.start():m.end()] + t[m.end():m.end() + 5])), None)
    fare = money(fm.group(1) or fm.group(2))[0] if fm else None; bare = None
    if not fare and (bare := re.search(r"(?i)\b(?:fare|ticket(?: price)?)(?: (?:is|was|of|cost))? (\d[\d,]*(?:\.\d+)?)\b(?!\s?%| ?(?:days?|hours?))", t)): fare = ("", float(bare.group(1).replace(",", "")))
    refundable = change = cancel = early = None; diff = False
    clauses = [c for s in sentences(t) for c in re.split(r"(?i);|, (?:and |but )?(?=(?:the |a |any )?(?:change|cancel\w*|refund|non-?refund|no-?show|name|first|one|two|bag|check|carry|no changes|(?:[$€£]|USD |EUR |GBP |AUD )?0(?:\.00)? )|(?=no changes))| but | and (?=(?:the |a |any )?(?:change|cancel\w*|refund|non-?refund|no-?show)s? )", s)]
    said = [c.strip() for c in clauses if not c.strip().endswith("?") and re.search(r"(?i)chang\w*|cancel\w*|refund|no-?show|bag|carry-on", c) and re.search(r"(?i)\bfees?\b|charge|penalt\w*|allow\w*|permit\w*|refundable|refunds?\b|\bfree\b|non-?|includ\w*|forfeit|within|not |credit|less|minus|cost", c)]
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
    cancelled = re.search(r"(?i)airline cancel\w+|flight (?:was|is|has been|got) cancel\w+|cancel\w+ by the airline|(?:they|delta|united|american|southwest|jetblue) cancel\w+ (?:the|my|our) flight", t)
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
    if law: src = src + [DOT]; lines.append(law) if own or row else lines.insert(0, law)
    elif not own and not row:
        missing.insert(0, "the fare rules, or the airline and fare name"); return _out(None, None, None, None, [], src, "Unclear", " ".join(lines + ["The fare rules are not in the text and this fare is not one we hold."]), 0.3, missing, None)
    noshow = re.search(r"(?i)\b(?:missed|did not (?:show|turn) up|didn't (?:show|turn) up|was a no-?show|no-?showed)\b", t)
    back = None
    if own:
        if refundable is not None: lines.insert(0, "The ticket is refundable" + (f", less a {fmt_money(*cancel)} charge" if cancel and cancel[1] else "") + "." if refundable else "The ticket is not refundable" + (" under its own rules." if law else "."))
        if early: lines.append(early)
        if change == "no": lines.append("Changes are not allowed.")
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
        elif bag and re.search(r"(?i)\bbags?\b|baggage|luggage", t): lines.append("Bags: " + "; ".join(bag).rstrip(".") + ".")
        if refundable is None and not law: missing.append("whether the fare is refundable")
    if law: refundable = True
    if bare: lines = [re.sub(r" +", " ", x) for x in lines]
    v = "Refundable" if refundable else "Not refundable" if refundable is False else "Rules found"
    return _out(row[0] if row else None, refundable, change, cancel, rules, src, v, " ".join(lines), 0.85 if not missing else 0.7, missing, back)

def _out(fare, refundable, change, cancel, rules, src, verdict, answer, conf, missing, back):
    amt = lambda x: {"currency": x[0], "amount": x[1]} if isinstance(x, tuple) else None
    return {"fare": fare, "refundable": refundable, "change_fee": change[1] if isinstance(change, tuple) else None, "change_fee_currency": change[0] if isinstance(change, tuple) and change[1] else None, "changes_allowed": False if change == "no" else True if isinstance(change, tuple) else None,
            "cancellation_charge": amt(cancel), "refund": amt(back), "rules": rules, "sources": src, "verdict": verdict, "answer": answer, "confidence": conf, "missing": missing, "engine": "fare"}
