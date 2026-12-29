"""Casual writing turned into the plain wording the engines read: missing apostrophes, short forms, typos, lower-case sentence starts."""
import re

SHORT = {"whats": "what's", "thats": "that's", "itd": "it would", "it'd": "it would", "itll": "it will", "theyre": "they're", "theyll": "they will", "they'll": "they will", "im": "I'm", "ive": "I've", "dont": "don't", "cant": "can't", "didnt": "didn't",
         "doesnt": "doesn't", "isnt": "isn't", "wasnt": "wasn't", "havent": "haven't", "hasnt": "hasn't", "wont": "won't", "wouldnt": "wouldn't", "hrs": "hours", "hr": "hour", "mins": "minutes", "wks": "weeks", "wk": "week", "yrs": "years",
         "yr": "year", "mths": "months", "rn": "right now", "em": "them", "gonna": "going to", "wanna": "want to", "pls": "please", "plz": "please", "thru": "through", "recieved": "received", "recieve": "receive", "tmrw": "tomorrow", "nonrefundable": "non-refundable"}
VOCAB = """return returned returns refund refunded refundable delivery delivered deliver invoice invoices receipt contract agreement supplier customer cancel cancelled cancellation
 warranty penalty payment outage downtime credit policy ticket flight airline compensation business working parcel package shipping arrived arrive waiting received purchase ordered
 deposit quantity notice terminate termination monthly deadline restocking exchange security vulnerability certificate delayed interest discount duplicate statement overdue unopened""".split()
NEAR = {}
for _w in VOCAB:  # every spelling that is one dropped letter, doubled letter or swapped pair away
    if len(_w) < 6: continue
    for _i in range(1, len(_w)):
        for _x in (_w[:_i] + _w[_i + 1:], _w[:_i] + _w[_i] + _w[_i:], _w[:_i] + _w[_i + 1:_i + 2] + _w[_i] + _w[_i + 2:] if _i + 1 < len(_w) else _w):
            if _x not in VOCAB: NEAR[_x] = _w
for _x in ("contact", "contacts", "retuned", "reture", "return", "reurn", "polic", "parcels", "package", "packages", "ticke", "credi", "cedit", "contracts", "deposi", "monthy", "arrive", "arrived", "arrives", "canceled", "canceling", "cancell", "ordere", "refunds", "refunde", "deliver", "delivere",
           "supplie", "invoic", "airlin", "pament", "statment", "returne", "retur", "custome", "orderd"): NEAR.pop(_x, None)
NEAR.update(statment="statement", orderd="ordered", monthy="monthly", reciept="receipt", invioce="invoice", cancle="cancel", adn="and")
ABBR = r"(?:\b(?:no|nos|inc|ltd|co|corp|vs|e\.g|i\.e|approx|est|st|mr|mrs|ms|dr|p\.m|a\.m|max|min|ref|inv|qty|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec|\d))$"
NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}

def tidy(t):
    if not isinstance(t, str) or not t.strip() or t.lstrip()[:1] in "{[" or len(t) > 6000: return t
    t = t.replace("’", "'").replace("‘", "'")
    def word(m):
        w = m.group(0); k = w.lower(); x = SHORT.get(k) or NEAR.get(k)
        return w if not x or w.isupper() and len(w) < 5 else x[0].upper() + x[1:] if w[0].isupper() else x
    t = re.sub(r"(?<![\w@/.:'-])[A-Za-z][a-z']*[a-z](?![\w@/]|[.-]\w|')", word, t)
    t = re.sub(r"(?i)\bonce (?:the )?(?:first )?(a|an|\d+|" + "|".join(NUM) + r") (hour|day|week)s? (?:has|have|is|are) (?:gone by|passed|gone|elapsed|over|up)\b",
               lambda m: f"after the first {({'a': 1, 'an': 1, **NUM}).get(m.group(1).lower(), m.group(1))} {m.group(2)}s", t)  # "once a week has gone by" is a free first week
    t = re.sub(r"\b(\d{1,3}) ?h ?(\d{1,2}) ?m(?:in)?\b", r"\1 hours \2 minutes", t); t = re.sub(r"(?<![\d.,:$€£])\b(\d{1,3})h\b", r"\1 hours", t)
    t = re.sub(r"(?i)\b(\d{1,3})((?:, ?\d{1,3})*),? (or|and) (\d{1,3}) (day|week|hour|month)s\b(?! of\b)", lambda m: ", ".join(f"{x} {m.group(5)}s" for x in [m.group(1), *re.findall(r"\d+", m.group(2))]) + f" {m.group(3)} {m.group(4)} {m.group(5)}s", t)  # 5, 15 or 45 days
    t = re.sub(r"(\d)\s?hrs?\b", r"\1 hours", t); t = re.sub(r"(\d)\s?mins?\b", r"\1 minutes", t); t = re.sub(r"\bper ?cent\b", "%", t)
    t = re.sub(r"(?i)\b(one|two|three|four|five|six|a)? ?fortnights?\b", lambda m: f"{'' if not m.group(0).startswith(' ') else ' '}{14 * NUM.get((m.group(1) or 'a').lower(), 1)} days", t)
    t = re.sub(r"(?i)\b(?:an? )?half[- ](?:a )?day(?! off)(?='s|\b)", "12 hour" , t); t = re.sub(r"(?i)\b(?:a|one) week and a half\b", "11 days", t)
    t = re.sub(r"(?i)\bcve[ _-]+(\d{4})[ _-]+(\d{4,7})\b", r"CVE-\1-\2", t)
    t = re.sub(r"(?i)\b(\d{1,2})(st|nd|rd|th) of (?=(?:january|february|march|april|may|june|july|august|september|october|november|december)\b(?! \w+ (?:month|year)))", r"\1\2 ", t)
    t = re.sub(r"(?i)(?<=\d)(?:st|nd|rd|th)? (january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec)(?= \d{4}\b)", lambda m: " " + m.group(1).capitalize(), t)
    def start(m): return m.group(0) if re.search(ABBR, t[:m.start()], re.I) and not re.search(r"\d$", t[:m.start()]) else m.group(1) + m.group(2) + m.group(3).upper()
    t = re.sub(r"([.?!])(\s+)([a-z])(?![.)])", start, t)
    return t[0].upper() + t[1:] if re.match(r"[a-z]+ ", t) else t
