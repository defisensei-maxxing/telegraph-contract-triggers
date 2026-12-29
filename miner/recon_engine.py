"""Three-way match of invoices, purchase orders and receipts, and matching of invoice lists against a ledger or bank list.

Arithmetic on the figures supplied, read from plain text, tables or JSON. No language model. Figures it cannot place are named,
and a set of documents is never called reconciled while one is left over."""
import re, json
from decimal import Decimal as D, ROUND_HALF_UP

CUR = r"(?:AUD|USD|EUR|GBP|NZD|CAD|SGD|INR|A\$|US\$|C\$|NZ\$|S\$|\$|€|£|₹|Rs\.?)"
NUM = r"(?<!\w)(?<!\d[.,])(?:\d{1,3}(?:,\d{3})+|\d{1,12})(?:\.\d{1,6})?(?!,?\d|\.\d)"
MON = rf"(?:{CUR}\s?)?{NUM}(?:\s?(?:AUD|USD|EUR|GBP|NZD|CAD|SGD|INR|dollars|euros|pounds)\b)?"
MUST = rf"(?:{CUR}\s?{NUM}|{NUM}\s?(?:AUD|USD|EUR|GBP|NZD|CAD|SGD|INR|dollars|euros|pounds)\b)"  # an amount that names its currency
ID = r"(?:(?!(?:VAT|GST|HST|TAX|TOTAL|QTY|USD|AUD|EUR|GBP|NZD|CAD|SGD|INR|FOR|OF|AT|IS|NET|LINE|X)\b)[A-Z]{1,6}(?:[-/#][A-Z]{1,5})?[-#/ ]?\d[\w/-]*|#?\d{3,}[\w-]*)"
UNIT = r"(?:units?|pieces?|pcs|ea|items?|boxes|box|cartons?|cases?|pallets?|rolls?|packs?|sets?|bags?|drums?|hours?|hrs?|days?|kg|kilograms?|tonnes?|litres?|liters?|metres?|meters?|reams?|licen[cs]es?|seats?)"
WORDN = {w: i for i, w in enumerate("zero ONE two three four five six seven eight nine ten eleven twelve".split())}
KINDS = [
    ("invoice", rf"^\s*INV[-#]?\d[\w-]*\s*[:(-](?=.*(?:@|\bx\b|\bat\b|{UNIT}\b))|(?:(?:supplier|vendor|tax|sales)(?:'s)? )?invoices?\b|\binvoiced\b|\bbilled\b|\bbills\b|\bbill\b(?! of)|\bcharged\b|\bcharges\b(?= (?:us )?(?:[$€£A-Z\d]|for))|\bcharges for\b"),
    ("po", r"purchase orders?\b|\b(?:the |their |our |your )?(?:quotes?|quotation|estimate)\b(?= (?:was|is|of|said|for|came|:)|:)|\bP\.?O\.?s?\b(?=[\s:#-]|$)|\bPO(?=-?\d)|\bordered\b|\bthe order\b|\border (?=(?:is|was|says|shows|for|states|lists)\b)|\border:"),
    ("receipt", r"goods[- ]rece(?:ipt|ived)(?: notes?)?\b|\bGRNs?\b|\breceiving (?:report|log|record)\b|\breceipts?\b|\bdelivery (?:notes?|dockets?|receipt)\b|\bpacking slips?\b|\breceived\b|\bdelivered\b|\bshipped\b|\bsupplied\b|\btime ?sheets?\b|\bwarehouse\b|\bsigned for\b|\bcounted\b|\barrived\b"),
    ("ledger", r"(?:(?:general|AP|accounts payable|purchase|supplier|our|the) )*ledger\b|\bGL\b|\bbooks\b|\bbooked\b|\bposted\b|\brecorded\b"),
    ("payment", r"bank (?:statement|feed|records?|account)\b|\bbank\b|\bremittance\b|\bpayments?\b(?! (?:for|terms?|due|of)\b)|\bpaid\b|\b(?:supplier|vendor) statement\b|\bstatement\b"),
]
NAME = {"invoice": "invoice", "po": "purchase order", "receipt": "goods receipt", "ledger": "ledger", "payment": "payment record"}
STOP = r"(?:x|at|for|each|per|and|but|the|(?-i:a)|an|of|with|total|totals|totalling|totaling|subtotal|tax|gst|vat|was|were|is|are|has|have|had|on|in|to|from|shows?|says?|lists?|states?|only|just|plus|qty|quantity|price|unit|units|amount|we|they|it|which|that|than|by|as|against|under|dated|due|came|line|also|both|all|not|no|damaged|missing|short|over|exactly|dollars|days|excluding|including|before|after|so|then|now|still|wants|logged|counted|accepted|confirmed|approved|agreed|signed|noted|entered|sent|us|them|our|my|reconcile|match|check|compare|verify)"

def dec(s): return D(re.sub(r"[^\d.]", "", re.sub(r"\.(?!\d)", "", s)) or "0")
def r2(x): return D(x).quantize(D("0.01"), ROUND_HALF_UP)
def q(x): x = D(x); return f"{x.normalize():f}" if x != x.to_integral() else f"{int(x):,}"

class Doc:
    def __init__(s, kind, num=None): s.kind, s.num, s.items, s.v, s.left, s.entries = kind, num, [], {}, [], []
    def label(s): return NAME[s.kind] + (f" {s.num}" if s.num else "")

def singular(w): return w if len(w) < 4 or w.endswith("ss") else w[:-3] + "y" if w.endswith("ies") else w[:-2] if re.search(r"(?:x|ch|sh|ss)es$", w) else w[:-1] if w.endswith("s") else w
def key(n): return tuple(singular(w) for w in re.findall(r"[a-z0-9]+", (n or "").lower()) if not re.fullmatch(r"unit|piece|pc|pcs|item|of|the|x|line", w))
def cap(s): return s[:1].upper() + s[1:]
def same(a, b):
    a, b = set(key(a)), set(key(b))
    return not a or not b or a <= b or b <= a

# ------------------------------------------------------------------ text -> documents
def packs(t):
    """'20 boxes of 12 pens' and '240 pens' are the same goods: the pack size moves into the name and the count into packs."""
    for m in list(re.finditer(r"(?i)\b(\d+) (boxes|packs|cartons|cases|crates|bags) of (\d+) ([a-z]+)", t)):
        n, kind, size, noun = int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)
        if not size: continue
        t = re.sub(rf"(?i)\b(\d+) {kind} of {size} {noun}\b", rf"\1 {kind} of {noun}", t)
        t = re.sub(rf"(?i)(?<![\d,.$€£])\b(\d[\d,]*) (?:individual |single |loose )?{noun}\b", lambda x: f"{int(x.group(1).replace(',', '')) // size} {kind} of {noun}" if int(x.group(1).replace(",", "")) % size == 0 else x.group(0), t)
    return t

def wide(t):
    """One table with a column for each document becomes one line for each document."""
    rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in t.split("\n") if l.count("|") > 2]
    rows = [r for r in rows if not all(re.fullmatch(r":?-*:?", c) for c in r)]
    if len(rows) < 2 or len({len(r) for r in rows}) != 1: return t
    head = [c.lower() for c in rows[0]]; kind = lambda c: "po" if re.search(r"\bpo\b|order", c) else "receipt" if re.search(r"receiv|receipt|grn|deliver", c) else "invoice" if re.search(r"invoic|bill", c) else None
    cols = {(kind(c), "price" if re.search(r"price|cost|rate|@", c) else "qty"): i for i, c in enumerate(head) if kind(c) and not re.search(r"total|amount|value|no\b|number", c)}
    if len({k for k, w in cols if w == "qty"}) < 2: return t
    out = []
    for k, w in (("po", "Purchase order"), ("receipt", "Goods receipt"), ("invoice", "Invoice")):
        q, p = cols.get((k, "qty")), cols.get((k, "price"))
        if q is not None: out.append(f"{w}: " + ", ".join(f"{r[q]} x {r[0]}" + (f" at {r[p]}" if p is not None else "") for r in rows[1:]) + ".")
    rest = "\n".join(l for l in t.split("\n") if l.count("|") <= 2)
    return "\n".join(out) + "\n" + rest

def clean(t):
    t = wide(t); t = re.sub(rf"(?i)\b(ordered [^.;]{{3,80}}?),? and (?:got|have|had|took in) ({NUM})\b", r"\1. Received \2", t)
    t = packs(t); seen = set()
    def twice(m):  # the same invoice number and amount given a second time
        k = (m.group(1).upper(), dec(m.group(2))); again = k in seen; seen.add(k); return m.group(0) + (" (listed twice)" if again else "")
    t = re.sub(rf"(?i)\binvoice\s+(?:no\.? |number |#)?({ID})\s+(?:for|of)\s+({MUST})", twice, t)
    t = t.replace("\u2013", "-").replace("\u2014", " - ").replace("\u2019", "'").replace("\u00d7", "x").replace("\u00a0", " ").replace("**", "")
    t = re.sub(r"(?i)\b(" + "|".join(WORDN) + r")\b(?= (?!way|invoices?|deliver\w+|documents?|purchase|orders?|POs?\b|receipts?|lines?|days?|weeks?|months?|of\b|is\b|in\b)[a-z])", lambda m: str(WORDN.get(m.group(1).lower(), m.group(1))), t)
    t = re.sub(rf"(?i)\b({NUM}) (?:out )?of (?:the |our )?({NUM}) ((?:[\w-]+ ){{1,4}})(?=(?:that were |we )?ordered\b)", r"\1 \3; \2 \3", t)
    t = re.sub(r"(?i)(?<=[a-z] )(\d+(?:\.\d+)?(?:kg|g|ml|l|mm|cm|m|oz|lb|gb|tb|w|v|in|inch))\b(?=\s*(?:x|qty|:|\||,\s*qty)\b|\s*[:|])", "\u02b0\\1", t)  # a size in the name: "Flour 25kg x 40"
    t = re.sub(rf"(?i)\b({NUM}) (?:out )?of (?:the |our )?{NUM} (?=[a-z])(?!{UNIT} of)", r"\1 ", t)
    def by_item(m):  # "Pens: PO 100 @ $1.20, received 100, invoiced 100 @ $1.25"
        n = re.sub(r"(?i)^(?:item|line)\s*\d*\s*[:.-]?\s*(?=\w)", "", m.group(1)).strip()
        if any(re.search(rf"(?i)(?:{rx})", n) for _, rx in KINDS) or re.search(r"(?i)\d+\s|match|check|reconcil|compar|verify|document|figures|details|total|line items|please", n): return m.group(0)
        out, k = re.subn(rf"(?i)\b(PO|ordered|order|receipt|received|GRN|delivered|invoiced|invoice|billed)\b(?: qty| quantity)?\s*[:=]?\s*({NUM})(?!\s*[A-Za-z]{{3}})", rf"\1: \2 {n}", m.group(2))
        return out if k >= 2 else m.group(0)
    t = re.sub(r"(?m)(?:(?<=^)|(?<=[.;] ))((?:Item |Line )?[A-Z][\w -]{1,40}?)\s*[:-]\s+([^\n;]*?(?=[.;]\s|[.;]?$))", by_item, t)
    return re.sub(r"[ \t]+", " ", t)

def chunks(s, n=500):
    """Very long clauses are cut at a comma or space, which keeps the pattern matching fast."""
    while len(s) > n:
        i = s.rfind(", ", 0, n); i = i + 2 if i > n // 3 else s.rfind(" ", 0, n) + 1 or n
        yield s[:i]; s = s[i:]
    yield s

def pieces(t):
    """Clauses, cut at line ends, sentence ends, semicolons and wherever a new document is named."""
    out = []
    for s in (c for x in re.split(r"\n+|(?<=[.!?])(?<!\b[Nn]o\.)(?<!\bInc\.)(?<!\bLtd\.)\s+(?=[A-Z\d$€£\"'(])|;\s*", t) for c in chunks(x)):
        if not s.strip(): continue
        hits = sorted({(m.start(), k, m.end()) for k, rx in KINDS for m in re.finditer(rf"(?i)(?:{rx})", s)})
        main = []
        for a, k, b in hits:
            ref = re.search(r"(?i)\b(?:against|under|per|on|to|with|from|quoting|references?|ref|matches|for|of|than|exceeds)\s+(?:the |our |a |that |its )?$", s[:a])
            if main and a < main[-1][2]: continue
            if ref and not re.match(rf"[-\s]*(?:(?:no\.?|number|#)\s*)?(?:{ID}|\d+)?\s*(?:for|of|totall?ing|at|\(|showing|worth)\s*(?:{MUST}|{NUM}\s+(?:x\b|{UNIT}\b))", s[b:]) and (main or any(x[0] > b for x in hits)) and not re.search(r"(?i)\d[^.]{0,40}\bon\s+(?:the )?$", s[:a]): continue
            if main and main[-1][1] == k and not re.match(rf"\s*(?:no\.?|number|#)?\s*:?\s*{ID}", s[b:]): continue
            main.append((a, k, b))
        if len(main) <= 1: out.append((main[0][1] if main else None, s)); continue
        cut = [0]
        for x, y in zip(main, main[1:]):  # cut after the comma or conjunction nearest before the next document
            gap = s[x[2]:y[0]]; m = list(re.finditer(r"(?i),\s+(?:and |but |while |whereas )?|\s(?:and|but|while|whereas|vs\.?|versus)\s|\s-\s|\)\s", gap)); passive = re.search(rf"(?i){NUM}\s[^,]*\b(?:was|were|been|got)\s+(?:only |actually )?$", gap)
            cut.append(x[2] + (m[-1].end() if m else 0 if passive else len(gap)))
        cut.append(len(s))
        for (a, k, b), i, j in zip(main, cut, cut[1:]): out.append((k, s[i:j]))
    return out

def read(t):
    docs, cur, notes = [], None, {}
    T = re.search(r"(?i)\btolerance\b", t); a = max(0, T.start() - 60) if T else 0; w = t[a:T.end() + 60] if T else ""
    m = re.search(rf"(?i)\btolerance\b[^.;\n%]{{0,30}}?({NUM})\s?%|({NUM})\s?%[^.;\n]{{0,25}}\btolerance\b", w)
    if m: notes["tol_pct"] = dec(m.group(1) or m.group(2)); t = t[:a + m.start()] + t[a + m.end():]; w = ""
    m = re.search(rf"(?i)\btolerance\b[^.;\n]{{0,30}}?({MUST})|({MUST})[^.;\n]{{0,25}}\btolerance\b", w)
    if m: notes["tol_amt"] = dec(m.group(1) or m.group(2)); t = t[:a + m.start()] + t[a + m.end():]; w = ""
    for k, s in pieces(t):
        ask = s.rstrip().endswith("?") and not re.search(rf"(?:{MUST})|\b{NUM} (?:x |{UNIT}\b)", s)
        if ask and (not k or sum(bool(re.search(rf"(?i)(?:{rx})", s)) for _, rx in KINDS) != 1): continue
        if k:
            rx = dict(KINDS)[k]; m = re.search(rf"(?i:{rx})\s*(?:(?i:no\.?|number|num|#|id)\s*)?[:#]?\s*({ID}|\d{{1,2}}(?=\s*:))", s) or (re.search(r"\b(PO-?\d[\w-]*)", s) if k == "po" else None)
            num = m.group(1).strip() if m and not re.match(rf"\d+\s*(?:x|{UNIT})\b", s[m.start(1):]) else None
            noun = m and re.search(r"(?i)(?:invoice|order|PO|GRN|note|receipt|report)\s+$", s[:m.start(1)]) and not re.match(rf"\s*(?:x|{UNIT}|@|at)\b", s[m.end(1):])
            if num and re.fullmatch(r"\d+", num) and not noun and not re.search(r"(?i)\bno\b|number|#", s[m.start():m.start(1)]) and not re.match(r"(?i)\s*(?:[:(,-]|$|(?:is|was|has|shows|lists|totals?|against|bills|for|from|dated|vs|versus|and|we)\b)", s[m.end(1):]): num = None
            many = re.search(r"(?i)\b(?:invoices|ledger|payments?|statement|bank|receipts|orders|POs)\b", s) and len(re.findall(rf"\b[A-Z]{{1,6}}[-#/]?\d[\w/-]*[^A-Z\n]{{0,25}}?{NUM}", s)) > 1
            if many or k in ("ledger", "payment") or re.search(r"(?i)\binvoices\b", m.group(0) if m else ""): num = None
            old = next((d for d in reversed(docs) if d.kind == k and (not num or d.num == num or d.num is None and not d.items)), None)
            again = old and num and old.num == num and (old.items or old.v) and re.search(r"(?i)\b(?:twice|again|second|duplicate)", s)
            if old and not again: cur = old; cur.num = cur.num or num
            else: cur = Doc(k, num); docs.append(cur)
        if cur is None:
            if re.search(MUST, s) or re.search(rf"\b{NUM} {UNIT}\b", s): notes.setdefault("orphans", []).append(s.strip())
            continue
        n = len(cur.items)
        if not ask: fill(cur, s)
        if not k and n and any(i["name"] is None and i["price"] is None for i in cur.items[n:]):  # a quantity in a sentence that names no document
            cur.left += [f"{i['qty']} units" for i in cur.items[n:]]; del cur.items[n:]
    return docs, notes

def fill(doc, s):
    """Read one clause into the document, blanking what has been read, and keep what is left."""
    s = s.replace("\t", " | "); own = doc.num; raw = s
    if own: s = re.sub(rf"(?<![\w,.]){re.escape(own)}(?![\w])", " ", s, count=1)
    s = re.sub(rf"(?i)(?:{dict(KINDS)[doc.kind]})", " ", s)
    s = re.sub(r"\b\d{4}-\d\d-\d\d\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b|\b\d{1,2}(?:st|nd|rd|th)? (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?(?: \d{4})?\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?(?:,? \d{4})?\b|\bnet \d+(?: days)?\b", " ", s, flags=re.I)
    s = re.sub(r"(?<!\w)\(\d\)(?=\s*[A-Za-z])", " ; ", s)
    s = re.sub(r"(?i)\(\s*\d+ (?:months?|weeks?|years?|days?)\s*\)|\b\d+ (?:line items?|lines)\b|\b100\s?%(?! \w)", " ", s)
    s = re.sub(r"(?i)\bline (?:item )?#?\d+\b\s*[:.-]?", " ", s)
    s = re.sub(rf"\b(?:an?|one)\s+(?=(?:[\w-]+ ){{1,4}}(?:at|@)\s*{MUST})(?!(?:unit )?(?:price|cost|rate|total))", "1 ", s); v = doc.v
    # lists of numbered entries: "INV-101 $500, INV-102 $750"
    ent = list(re.finditer(rf"\b([A-Z]{{1,6}}[-#/]?\d[\w/-]*)\b(?:\s*\((?!\s*{NUM})[^)]*\))?\s*(?:[:=|-]|for|at|of|is|was|as|,|\()?\s*({MON})(?!\s*(?:x|%|{UNIT}\b))\)?", s))
    if own is None and ent and doc.kind in ("invoice", "ledger", "payment", "po", "receipt") and (len(ent) > 1 or doc.kind in ("ledger", "payment") or doc.entries or re.search(r"(?i)\binvoices\b", raw)):
        doc.entries += [(m.group(1), dec(m.group(2))) for m in ent]
        for m in reversed(ent): s = s[:m.start()] + " " * (m.end() - m.start()) + s[m.end():]
    def take(rx, f):
        nonlocal s
        while True:
            m = re.search(rx, s)
            if not m: return
            f(m); s = s[:m.start()] + " ; " + s[m.end():]
    T = r"(?:GST|VAT|HST|(?:sales )?tax)"
    def tax(m):
        for g, k in ((1, "rate"), (2, "tax"), (3, "tax"), (4, "rate")):
            if m.group(g): v[k] = dec(m.group(g))
    take(rf"(?i)\btotal (?:before|excluding|ex\.?) (?:tax|GST|VAT)\s*(?:[:=-]|of|is|was)?\s*({MON})", lambda m: v.__setitem__("subtotal", dec(m.group(1))))
    take(rf"(?i)({MUST})\s*(?:before|excluding|excl\.?|ex\.?)\s*{T}\b", lambda m: v.__setitem__("subtotal", dec(m.group(1))))
    take(rf"(?i)\(?\b{T} (?:is )?(?:included|inclusive)\b(?: at|,)?\s*({NUM})\s?%\)?", lambda m: v.__setitem__("rate", dec(m.group(1))))
    take(rf"(?i)\b(?:plus |and |including |\+ ?)?(?:{NUM}% )?(?:no |zero ){T}\b", lambda m: v.__setitem__("tax", D(0)))
    take(rf"(?i)({NUM})\s?%\s*{T}\b(?:\s*(?:[:=(-]|of|is|was|comes to)?\s*({MON})(?!\s?%)\)?)?(z^)?(z^)?", tax)
    take(rf"(?i)\b{T}\b\s*(?:rate )?(?:is |was |of |at |@ |charged at )?\(?\s*({NUM})\s?%\)?(?:\s*(?:[:=(-]|of|is|was|comes to|,)?\s*({MON})(?!\s?%)\)?)?|\b{T}\b(?:\s*(?:amount|charged))?\s*(?:[:=-]|of|is|was)?\s*({MON})(?!\s?%)(?:\s*\(\s*({NUM})\s?%\s*\))?", tax)
    take(rf"(?i)({MUST})\s*(?:in |of |for )?{T}\b", lambda m: v.__setitem__("tax", dec(m.group(1))))
    for k, rx in (("subtotal", r"sub-?\s?total|net(?: amount| total)?|total (?:before|excluding|ex\.?) (?:tax|GST|VAT)"), ("freight", r"freight|shipping|delivery (?:charge|fee)|handling|(?:\w+ )?(?:surcharge|fee)|delivery"), ("discount", r"discount")):
        take(rf"(?i)\b(?:plus |less |minus |a |an |and )*(?:{rx})\b\s*(?:charge |fee )?(?:[:=-]|of|is|was|at)?\s*-?({MON})(?!\s?%)|({MUST})\s*(?:in |of |for )?(?:{rx})\b", lambda m, k=k: v.__setitem__(k, dec(m.group(1) or m.group(2))))
    take(rf"(?i)\bdiscount\b[^.;\d]{{0,12}}({NUM})\s?%|({NUM})\s?%\s*(?:early[- ]payment |volume |trade )?discount", lambda m: v.__setitem__("disc_rate", dec(m.group(1) or m.group(2))))
    if "|" in s:
        row = [c.strip() for c in s.strip().strip("|").split("|")]
        if re.fullmatch(r"[-:\s|]*", s): return
        if not any(re.search(r"\d", c) for c in row) and len(row) > 1: doc.head = [c.lower() for c in row]; return
    nm = rf"(?<!\w)((?!(?i:{STOP})\b)[A-Za-z\"][\w/&'\".-]*(?: (?!(?i:{STOP})\b)(?!{CUR}|x \d|@)[\w/&'\".-]+){{0,6}}?)"
    each = rf"(?:\s*(?:each|apiece|per \w+|a piece|/\s?\w+|ea\b\.?))"
    lt = rf"(?:\s*(?:=|,?\s*(?:line )?(?:total|amount|totall?ing|for a total of|extended)\s*(?:of|:|=)?|->|:)\s*({MON}))?"
    def item(n, qty, price, total=None, word=""):
        if n and re.fullmatch(rf"(?i){UNIT}", n.strip(" ,.-")): n = None
        if total and price and "line" not in word.lower() and re.search(r"(?i)total|amount", word) and abs(dec(qty) * dec(price) - dec(total)) > D("0.01"): v.setdefault("total", dec(total)); total = None  # the total of the document, not of the line
        doc.items.append({"name": n.replace("\u02b0", "").strip(" ,.-\"'") if n else None, "qty": qty and dec(qty), "price": dec(price) if price else None, "total": dec(total) if total else None})
    if "|" in s:
        cells = [c.strip() for c in s.strip().strip("|").split("|")]; nums = [(i, c) for i, c in enumerate(cells) if re.fullmatch(rf"{MON}", c)]; text = [c for c in cells if not re.fullmatch(MON, c)]; h = getattr(doc, "head", None) or HEAD
        if h and len(h) == len(cells):
            f = {}
            for c, x in zip(h, cells):
                k = "qty" if re.search(r"qty|quantity|units|ordered|received|invoiced|billed", c) else "total" if re.search(r"total|amount|extended", c) else "price" if re.search(r"price|rate|cost|each", c) else "name" if re.search(r"item|desc|product|sku|name|line", c) else None
                if k and k not in f: f[k] = x
            if "qty" in f and re.fullmatch(MON, f["qty"]): item(f.get("name"), f["qty"], f.get("price"), f.get("total")); return
        if text and 1 <= len(nums) <= 3: n = [c for _, c in nums]; item(text[-1], n[0], n[1] if len(n) > 1 else None, n[2] if len(n) > 2 else None); return
    P = rf"(?:at|@|x|for)\s*(?:a (?:unit )?price of |a rate of )?({MON})"
    take(rf"(?i)\b({NUM})\s*(?:x\s+|{UNIT}\s+(?:of\s+)?)?{nm}\s*,?\s*(?:at|@)\s*(?:a (?:unit )?price of )?({MON})(?!\s?%){each}?{lt}", lambda m: item(m.group(2), m.group(1), m.group(3), m.group(4), m.group(0)))
    take(rf"(?i)({MUST}) for (?:all )?({NUM})\s+(?:{UNIT}\s+of\s+)?(?!{UNIT}\b){nm}", lambda m: doc.items.append({"name": m.group(3).strip(" ,."), "qty": dec(m.group(2)), "price": dec(m.group(1)) / (dec(m.group(2)) or 1), "total": dec(m.group(1))}))
    take(rf"(?i)\b({NUM})\s*(?:x\s+|{UNIT}\s+(?:of\s+)?)?{nm}\s*\(\s*({MON}){each}\s*\)", lambda m: item(m.group(2), m.group(1), m.group(3)))
    take(rf"(?i)\b({NUM})\s*(?:x\s+|{UNIT}\s+of\s+)?(?!{UNIT}\b){nm}\s*,?\s*(?:x|for)?\s*({MUST}){each}{lt}", lambda m: item(m.group(2), m.group(1), m.group(3), m.group(4), m.group(0)))
    take(rf"(?i)\b({NUM})\s*(?:x\s+|{UNIT}\s+of\s+)?(?!{UNIT}\b){nm}\s*(?:[:=,-]|for)?\s*({MUST})(?!{each})", lambda m: doc.items.append({"name": m.group(2).strip(" ,."), "qty": dec(m.group(1)), "price": dec(m.group(3)) / (dec(m.group(1)) or 1), "total": dec(m.group(3))}))
    take(rf"(?i){nm}\s*[:,(-]?\s*(?:qty|quantity)\.?\s*(?:of |is |was )?[:=]?\s*({NUM})\s*(?:{UNIT}\b)?\s*,?\s*(?:(?:unit )?(?:price|rate|cost)|@|at)\s*(?:of |is |was )?[:=]?\s*({MON})(?!\s?%){each}?{lt}\)?", lambda m: item(m.group(1), m.group(2), m.group(3), m.group(4), m.group(0)))
    take(rf"(?i){nm}\s*[:,(-]?\s*(?:x\s+)?({NUM})\s*(?:{UNIT}\b)?\s*(?:x|@|at)\s*({MON})(?!\s?%){each}?{lt}\)?", lambda m: item(m.group(1), m.group(2), m.group(3), m.group(4), m.group(0)))
    take(rf"(?i){nm}\s*[:,(-]?\s*({NUM})\s*(?:{UNIT}\b)?\s*,?\s*({MUST}){each}{lt}", lambda m: item(m.group(1), m.group(2), m.group(3), m.group(4), m.group(0)))
    take(rf"(?i)\b(?:qty|quantity)\.?\s*[:=]?\s*({NUM})\s*(?:{UNIT}\b)?\s*,?\s*(?:(?:unit )?(?:price|rate|cost)|@|at)\s*[:=]?\s*({MON})(?!\s?%){each}?{lt}", lambda m: item(None, m.group(1), m.group(2), m.group(3), m.group(0)))
    take(rf"(?i)^[^\w]*(?:qty|quantity)\.?\s*[:=]?\s*({NUM})\b", lambda m: item(None, m.group(1), None))
    take(rf"(?i)\b({NUM})\s*(?:{UNIT}\b)?\s*(?:x|@|at)\s*({MON})(?!\s?%){each}?{lt}", lambda m: item(None, m.group(1), m.group(2), m.group(3), m.group(0)))
    take(rf"(?i)\b(?:(?:grand|invoice|order|overall|final) )*(?:total|amount)(?: (?:due|payable|billed|invoiced|amount|value|price|charged))?\b\s*(?:[:=-]|of|is|was|comes to|came to|at|for)*\s*({MON})(?!\s*(?:%|{UNIT}\b))|\btotall?ing\s*({MON})(?!\s*(?:%|{UNIT}\b))", lambda m: v.__setitem__("total", dec(m.group(1) or m.group(2))))
    take(rf"(?i){nm}\s*[:,(-]?\s*(?:qty|quantity)\.?\s*(?:of |is |was )?[:=]?\s*({NUM})\b\s*(?:{UNIT}\b)?\)?", lambda m: item(m.group(1), m.group(2), None))
    take(rf"(?i)(?<![$€£₹\d.,-])\b({NUM})(?!\s?%|\.\d|[-/]\w)\s*(?:x\s+|{UNIT}\s+of\s+){nm}", lambda m: item(m.group(2), m.group(1), None))
    if doc.kind != "payment" and not doc.entries:
        take(rf"(?i){nm}\s+(?:x\s+)?({NUM})\s*(?:{UNIT}\b)?(?=\s*(?:,|;|$|\.(?!\d)|and\b))", lambda m: item(m.group(1), m.group(2), None))
    take(rf"(?i)(?<![$€£₹\d.,-])\b({NUM})(?!\s?%|\.\d|[-/]\w)\s*{UNIT}\b", lambda m: item(None, m.group(1), None))
    if doc.kind != "payment" and not doc.entries:
        take(rf"(?i)(?<![$€£₹\d.,-])\b({NUM})(?!\s?%|\.\d|[-/]\w)\s+(?!(?:AUD|USD|EUR|GBP|NZD|dollars|euros|pounds)\b){nm}", lambda m: item(m.group(2), m.group(1), None))
        take(rf"(?i)(?<!\w )(?<!\w){nm}\s*[:=]\s*({NUM})\b(?!\s?%)", lambda m: item(m.group(1), m.group(2), None))
    take(rf"(?i)\b(?:less |minus |a |an |and )*credit (?:note|memo)s?\b(?: {ID})?\s*(?:of|for|:|at)?\s*({MUST})", lambda m: v.__setitem__("credit", v.get("credit", D(0)) + dec(m.group(1))))
    if doc.kind == "invoice" and doc.items: take(rf"(?i){nm}\s*(?:of|for|at|:|-|=)?\s*({MUST})", lambda m: doc.items.append({"name": m.group(1), "qty": None, "price": None, "total": dec(m.group(2))}))
    m = re.findall(MUST, s)
    if len(m) == 1 and doc.items and doc.items[-1]["price"] is None and re.search(rf"(?i)(?:unit price|price|each|per \w+|rate)", s): doc.items[-1]["price"] = dec(m[0]); s = s.replace(m[0], " ")
    elif len(m) == 1 and "total" not in v and (not any(i["price"] for i in doc.items) or dec(m[0]) == sum((i["total"] or (i["qty"] or 0) * (i["price"] or 0) for i in doc.items), D(0))): v["total"] = dec(m[0]); s = s.replace(m[0], " ")
    n = re.findall(rf"(?<![\w$.,-]){NUM}(?![\w.,-]*\w)(?!\s?%)", s)
    if len(n) == 1 and not doc.items and not re.search(MUST, s) and doc.kind in ("po", "receipt", "invoice") and not doc.v: item(None, n[0], None); s = s.replace(n[0], " ", 1)
    doc.left += re.findall(rf"(?:{MUST})|(?<![\w.,-]){NUM}(?![\w-])(?:\s?%)?", s)

HEAD = None

# ------------------------------------------------------------------ JSON -> documents
def from_json(o):
    docs, notes = [], {}
    def num(x):
        if isinstance(x, bool) or x is None: return None
        if isinstance(x, (int, float)): return D(str(x))
        return dec(x) if isinstance(x, str) and re.fullmatch(rf"\s*{MON}\s*", x) else None
    def pick(d, rx): return next((d[k] for k in d if re.fullmatch(rf"(?i)(?:{rx})", re.sub(r"[ -]", "_", str(k)))), None)
    def doc(kind, d):
        if isinstance(d, list) and d and all(isinstance(x, dict) for x in d):
            if any(isinstance(v, list) for x in d for v in x.values()):
                for x in d: doc(kind, x)
                return
            if kind in ("ledger", "payment") or all(num(pick(x, r"amount|total|value|debit|credit")) is not None and pick(x, r"qty|quantity|.*_qty|.*quantity.*") is None for x in d):
                r = Doc(kind); r.entries = [(str(pick(x, r"id|ref|reference|invoice|invoice_(?:no|number|id)|number|doc(?:ument)?(?:_no)?") or ""), num(pick(x, r"amount|total|value|debit|credit")) or D(0)) for x in d]; docs.append(r); return
            d = {"lines": d}
        if not isinstance(d, dict):
            x = num(d); r = Doc(kind); docs.append(r)
            if x is not None: r.v["total"] = x
            elif isinstance(d, str): fill(r, clean(d))
            else: r.left.append(str(d)[:60])
            return
        r = Doc(kind, None); n = pick(d, r"id|number|no|invoice(?:_(?:no|number|id))?|po(?:_(?:no|number|id))?|grn(?:_(?:no|number|id))?|receipt(?:_(?:no|number|id))?"); r.num = str(n) if isinstance(n, (str, int)) else None; docs.append(r)
        for k, rx in (("subtotal", "sub_?total|net(?:_amount)?"), ("tax", "tax(?:_amount)?|gst|vat"), ("rate", "tax_rate|gst_rate|vat_rate|tax_pct"), ("freight", "freight|shipping"), ("discount", "discount"), ("total", "total(?:_amount)?|grand_total|amount(?:_due)?")):
            x = num(pick(d, rx))
            if x is not None: r.v[k] = x * 100 if k == "rate" and 0 < x < 1 else x
        L = next((v for v in d.values() if isinstance(v, list) and all(isinstance(x, dict) for x in v)), [])
        for x in L:
            nme = pick(x, r"item|description|desc|product|name|sku|item_(?:name|code|id)|part(?:_no)?|line"); r.items.append({"name": None if nme is None else str(nme), "qty": num(pick(x, r"qty|quantity|units|(?:qty|quantity)_\w+|\w+_(?:qty|quantity)|received|ordered|invoiced")), "price": num(pick(x, r"price|unit_price|unit_cost|rate|cost")), "total": num(pick(x, r"total|line_total|amount|extended"))})
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                kk = str(k).lower().replace("_", " ")
                if "tolerance" in kk and num(v) is not None: notes["tol_pct" if re.search(r"%|pct|percent", kk) else "tol_amt"] = num(v); continue
                hit = next((n for n, rx in KINDS if re.search(rf"(?i)(?:{rx})", kk)), None) or ("po" if re.fullmatch(r"po|orders?", kk) else None)
                if hit and isinstance(v, (dict, list, str, int, float)) and not (isinstance(v, str) and re.fullmatch(ID, v.strip())): doc(hit, v)
                elif isinstance(v, dict): walk(v)
    walk(o); return docs, notes

# ------------------------------------------------------------------ checks
def settle(text):
    """Invoice amounts against the payments made, when the text gives plain sums: what is still open. None when a figure is left unexplained."""
    sums = rf"(?:{CUR})\s?{NUM}|(?<![\w.,])\d[\d,]*\.\d\d(?![\d%])"; inv, paid, seen = [], [], 0; t = re.sub(r"\s+", " ", text)
    if len(set(re.findall(CUR, t))) > 1 or re.search(rf"(?i)\b(?:PO|purchase order|quote|receipt|received|delivered|tax|VAT|GST|discount|credit note|refund\w*|fee|units?|each)\b| x | @ ", t): return None
    kind = None; bank = re.search(r"(?i)\bledger\b[^?]*\bbank\b", t) and not re.search(r"(?i)\b(?:invoices?|paid|payments?|balances?|outstanding|che(?:que|ck)s?)\b", t)
    if bank: t = re.sub(r"(?i)\bbank(?: statement| account)?\b", "payments", re.sub(r"(?i)\bledger\b", "invoices", t))
    for m in re.finditer(rf"(?i)\b(?P<i>invoices?|bills?|billed|invoiced)\b|\b(?P<p>payments?|paid|pay|remitted|transferred)\b|(?P<a>{sums})|(?P<n>\b(?!(?:which|what)\b){ID})(?=[ :]*(?:for |of |is |was )?(?:{sums}))", t):
        if m.group("i"): kind = "i"
        elif m.group("p"): kind = "p"
        elif m.group("n"): num = m.group("n"); kind = kind or "i"; (inv if kind == "i" else paid).append([num, None])
        elif kind:
            x = dec(m.group("a")); L = inv if kind == "i" else paid
            if L and L[-1][1] is None: L[-1][1] = x
            else: L.append([None, x])
        else: return None
    inv, paid = [x for x in inv if x[1] is not None], [x for x in paid if x[1] is not None]
    if not inv or not paid: return None
    cur = re.search(CUR, t); c = cur.group(0) if cur else ""; M = lambda x: (f"{c}{x:,.2f}" if len(c) == 1 else f"{c} {x:,.2f}") if c else f"{x:,.2f}"
    a, b = sum(x for _, x in inv), sum(x for _, x in paid); gap = a - b; left = list(inv)
    odd = []
    for p in paid:
        hit = next((x for x in left if x[1] == p[1]), None)
        if hit: left.remove(hit)
        else: odd.append(p)
    name = lambda x: f"invoice {x[0]} ({M(x[1])})" if x[0] else f"the {M(x[1])} invoice"
    if bank and len(left) == len(odd) == 1:
        x, y = left[0][1], odd[0][1]; swap = sorted(q(x)) == sorted(q(y))
        s = f"{left[0][0] or 'One entry'} is {M(x)} in the ledger but {M(y)} at the bank, a difference of {M(abs(x - y))}." + (" The digits look swapped in one of them." if swap else "") + (f" The other {len(inv) - 1} agree." if len(inv) > 2 else " The other entry agrees." if len(inv) == 2 else "")
    elif gap == 0: s = f"The payments of {M(b)} cover the invoices of {M(a)} in full."
    elif gap < 0: s = f"The payments of {M(b)} are {M(-gap)} more than the invoices of {M(a)}."
    elif len(inv) > 1 and left and sum(x for _, x in left) == gap: s = f"{cap(' and '.join(name(x) for x in left))} {'is' if len(left) == 1 else 'are'} unpaid. Paid {M(b)} of {M(a)}, so {M(gap)} is still open."
    else: s = f"{M(gap)} is still open: {M(b)} was paid against {M(a)} invoiced."
    return s, gap, (left if len(inv) > 1 else [])

def over_order(text):
    """Several invoice amounts drawn against one order total."""
    t = re.sub(r"\s+", " ", text); po = re.search(rf"(?i)\b(?:PO|purchase order|order|budget)\b[^.;\d]{{0,20}}?\b(?:total|value|is|was|of|for)\b[^.;\d]{{0,12}}?({CUR})\s?({NUM})", t); iv = re.search(r"(?i)\binvoic(?:es|ed)\b([^?]*)", t)
    if not po or not iv or iv.start() < po.end() or re.search(r"(?i)\b(?:tax|VAT|GST|paid|ledger|credit)\b|\d\s?%", t): return None
    xs = [(c, dec(x)) for c, x in re.findall(rf"({CUR})\s?({NUM})", iv.group(1))]
    if len(xs) < 2 or {c for c, _ in xs} != {po.group(1)} or len(re.findall(rf"(?:{CUR})\s?{NUM}", t)) != len(xs) + 1: return None
    c = po.group(1); M = lambda x: f"{c}{x:,.2f}" if len(c) == 1 else f"{c} {x:,.2f}"; a, b = sum(x for _, x in xs), dec(po.group(2)); gap = a - b
    return gap, f"The {len(xs)} invoices add up to {M(a)} against an order of {M(b)}, " + (f"so they are {M(gap)} over." if gap > 0 else f"so {M(-gap)} is left on the order." if gap else "so the order is fully used.")

def before_and_after_tax(text):
    """One total that includes tax against one that does not, with the rate given."""
    inc = re.search(rf"(?i)({CUR})\s?({NUM})[^.;]{{0,20}}?\b(?:includ\w*|incl\.?|with)\s+(\d+(?:\.\d+)?)\s?%\s+(?:VAT|GST|tax)", text); net = re.search(rf"(?i)({CUR})\s?({NUM})[^.;]{{0,12}}?\b(?:before|excluding|excl\.?|ex|net of|without|plus)\s+(?:VAT|GST|tax)\b", text)
    if not inc or not net or inc.group(1) != net.group(1) or len(re.findall(rf"(?:{CUR})\s?{NUM}", text)) != 2: return None
    c = inc.group(1); M = lambda x: f"{c}{x:,.2f}" if len(c) == 1 else f"{c} {x:,.2f}"; a, b, p = dec(inc.group(2)), dec(net.group(2)), D(inc.group(3)); want = r2(b * (1 + p / 100)); gap = a - want
    s = f"{M(b)} before tax plus {p:g}% is {M(want)}"
    return gap, (f"They match: {s}, the same as the total with tax." if abs(gap) <= D("0.01") else f"They do not match: {s}, and the total with tax is {M(a)}, a difference of {M(abs(gap))}.")

def reconcile(text):
    """Texts of a known form first (invoice_forms), then the general reader."""
    import invoice_forms
    if re.search(r"(?i)\bledger\b", text or ""): text = re.sub(r"(?i)\binvoices received\b", "Invoices", text)  # a list of invoices, not of goods received
    r = invoice_forms.forms(text or "") or _reconcile(text)
    if r.get("reconciled") is None and "{" not in (text or "") and (y := settle(text or "")):
        s, gap, left = y; r = {**r, "reconciled": gap == 0, "verdict": "Reconciled" if gap == 0 else "Not reconciled", "discrepancy": "None found" if gap == 0 else s.rstrip("."), "explanation": s, "missing": [], "mismatches": [] if gap == 0 else [{"type": "unpaid" if gap > 0 else "overpaid", "detail": s, "amount": float(abs(gap))}], "confidence": 0.85}
    w = None if re.search(r"(?i)purchase order|\bP\.?O\b", text or "") else re.search(r"(?i)\b(quote|quotation|estimate)\b", text or "")
    if r.get("reconciled") is None and (y := before_and_after_tax(text or "")):
        gap, s = y; ok = abs(gap) <= D("0.01"); r = {**r, "reconciled": ok, "verdict": "Reconciled" if ok else "Not reconciled", "discrepancy": "None found" if ok else s.rstrip("."), "explanation": s, "missing": [], "mismatches": [] if ok else [{"type": "tax_total", "detail": s, "amount": float(abs(gap))}], "confidence": 0.88}
    if r.get("reconciled") is None and (y := over_order(text or "")):
        gap, s = y; r = {**r, "reconciled": gap <= 0, "verdict": "Not reconciled" if gap > 0 else "Reconciled", "discrepancy": s.rstrip(".") if gap > 0 else "None found", "explanation": s, "missing": [], "mismatches": [{"type": "over_order", "detail": s, "amount": float(gap)}] if gap > 0 else [], "confidence": 0.87}
    net = re.search(r"(?i)\b(?:excluding|excl\.?|before|plus|ex|without) (?:(\d+(?:\.\d+)?)\s?% )?(VAT|GST|tax)\b", text or "")
    if net and r.get("reconciled") and re.search(r"(?i)\btotal", text) and not re.search(r"(?i)\b(?:including|incl\.?|inclusive|with) (?:\d+(?:\.\d+)?\s?% )?(?:VAT|GST|tax)\b", text) and len(re.findall(r"(?i)\b(?:VAT|GST|tax)\b", text)) == 1:  # one side is before tax and the other does not say
        need = f"whether the other total includes {net.group(2)}"; same = f"The figures are equal, but one of them is before {net.group(2)}. If the other one includes {net.group(2)}, they do not match" + (f", because {net.group(1)}% has to be added first." if net.group(1) else ".")
        r = {**r, "reconciled": None, "verdict": "Unclear", "explanation": f"{same} Still needed: {need}.", "missing": [need], "confidence": 0.75}
    if not w: return r
    name = lambda x: x.replace("purchase order", w.group(1).lower()) if isinstance(x, str) else [name(y) for y in x] if isinstance(x, list) else {k: name(y) for k, y in x.items()} if isinstance(x, dict) else x
    return name(r)

def _reconcile(text):
    """reconciled is True, False, or None when a figure or a document is missing."""
    raw = (text or "").strip(); docs = notes = None; global HEAD; HEAD = None
    a, b = raw.find("{"), raw.rfind("}")
    if 0 <= a < b:
        try: docs, notes = from_json(json.loads(raw[a:b + 1]))
        except ValueError: docs = None
    if not docs:
        t = clean(raw); docs, notes = read(t)
    notes["named"] = {d.kind for d in docs}
    docs = [d for d in docs if d.items or d.v or d.entries or d.left]
    cs = set(); [cs.add({"$": "", "A$": "AUD", "US$": "USD", "C$": "CAD", "NZ$": "NZD", "S$": "SGD", "€": "EUR", "£": "GBP", "₹": "INR"}.get(c, "INR" if c.startswith("Rs") else c)) for c in re.findall(CUR, raw)]
    cs.discard(""); c = (cs.pop() + " ") if len(cs) == 1 else "$" if "$" in raw and not cs else ""; mixed = len(cs) > 1
    M = lambda x: f"{c}{r2(x):,.2f}"
    bad, ok, miss = [], [], []; diff = D(0); kinds = {d.kind for d in docs}
    if mixed: miss.append("one currency: the documents use " + " and ".join(sorted(cs)))
    def flag(t, amt=None, kind="other", **k): bad.append({"type": kind, "detail": t, **({"amount": float(r2(amt))} if amt is not None else {}), **k})
    tol = lambda x, y, money=True: abs(x - y) <= max(D("0.01") if money else D(0), notes.get("tol_pct", D(0)) / 100 * abs(y), notes.get("tol_amt", D(0)) if money else D(0))
    lists = [d for d in docs if d.entries]
    if lists: match_lists(lists, docs, flag, ok, miss, M)
    inv, po, rec = ([d for d in docs if d.kind == k and (d.items or d.v)] for k in ("invoice", "po", "receipt"))
    for i, d in enumerate(inv):
        if d.num and any(x.num == d.num for x in inv[:i]): flag(f"Invoice {d.num} appears twice.", d.v.get("total"), "duplicate_invoice")
    twice = re.search(rf"(?i)\binvoices? (?:no\.? |number |#)?({ID})(?: and|,| &) (?:invoice (?:no\.? |number |#)?)?({ID})\b[^.;]*\b(?:both|same)\b[^.;]*\bsame (?:order|goods|delivery|items?|job|work|purchase|po|service)", raw)
    if twice and twice.group(1) != twice.group(2):
        sums = [x for x in ((d.v.get("total") or (d.items[0]["qty"] * d.items[0]["price"] if len(d.items) == 1 and d.items[0]["qty"] and d.items[0]["price"] else None)) for d in inv + po) if x]
        flag(f"Invoices {twice.group(1)} and {twice.group(2)} are both for the same order, so one of them is a duplicate" + (f" and {M(sums[0])} should not be paid twice." if sums else "."), sums[0] if sums else None, "duplicate_invoice")
    everything, inv = inv, [d for i, d in enumerate(inv) if not (d.num and any(x.num == d.num for x in inv[:i]))]
    # each document's own arithmetic
    for d in everything + po:
        tot = []
        for it in d.items:
            if it["qty"] is not None and it["price"] is not None:
                x = it["qty"] * it["price"]
                if it["total"] is not None and not abs(x - it["total"]) <= D("0.01"): flag(f"{cap(d.label())}, {it['name'] or 'line'}: {q(it['qty'])} x {M(it['price'])} is {M(x)}, but the line says {M(it['total'])}.", it["total"] - x, "line_total")
                tot.append(it["total"] if it["total"] is not None else x)
            else: tot.append(it["total"])
        v = d.v; lines = sum(tot, D(0)) if tot and None not in tot else None
        if lines is not None and "subtotal" in v and abs(lines - v["subtotal"]) > D("0.01"): flag(f"{cap(d.label())}: the lines add up to {M(lines)}, but the subtotal is {M(v['subtotal'])}.", v["subtotal"] - lines, "subtotal")
        base = v.get("subtotal", lines)
        if base is None and "total" in v and "tax" in v and "rate" in v: base = v["total"] - v["tax"] - v.get("freight", D(0)) + v.get("discount", D(0))
        if base is None and "total" in v and "tax" in v: base = v["total"] - v["tax"] - v.get("freight", D(0)) + v.get("discount", D(0))
        if base is None and "total" in v and "rate" in v: base = r2(v["total"] / (1 + v["rate"] / 100))
        if base is not None and "disc_rate" in v and "discount" not in v: v["discount"] = r2(base * v["disc_rate"] / 100)
        if base is not None and "rate" in v:
            n = base - v.get("discount", D(0)); w = {r2(n * v["rate"] / 100), r2((n + v.get("freight", D(0))) * v["rate"] / 100), r2(base * v["rate"] / 100)}
            if "tax" in v and all(abs(x - v["tax"]) > D("0.01") for x in w): x = r2(n * v["rate"] / 100); flag(f"{cap(d.label())}: {q(v['rate'])}% tax on {M(n)} is {M(x)}, but {M(v['tax'])} is charged.", v["tax"] - x, "tax")
            elif "tax" not in v:  # tax on the goods, or on goods and freight when only that gives the stated total
                v["tax_calc"] = r2(n * v["rate"] / 100); f = v.get("freight", D(0)); on_all = r2((n + f) * v["rate"] / 100)
                if f and "total" in v and abs(n + f + on_all - v["total"]) <= D("0.01"): v["tax_calc"] = on_all
        if base is not None and "total" in v:
            x = base - v.get("discount", D(0)) + v.get("freight", D(0)); y = x + v.get("tax", v.get("tax_calc", D(0)))
            if abs(y - v["total"]) > D("0.01") and not ("tax" not in v and abs(x - v["total"]) <= D("0.01")):
                if "tax" not in v and "rate" not in v and v["total"] > x and not d.kind == "invoice": pass
                else: flag(f"{cap(d.label())}: the parts add up to {M(y)}, but the total is {M(v['total'])}, a difference of {M(abs(v['total'] - y))}.", v["total"] - y, "total")
            else: ok.append(f"{cap(d.label())} adds up to {M(v['total'])}.")
        d.sum = base if base is not None else v.get("total")
        seen = {}
        for it in d.items if d.kind == "invoice" else []:
            k = (key(it["name"]), it["qty"], it["price"])
            if k in seen and k[0] and it["qty"] is not None: flag(f"{cap(d.label())} lists {it['name']} ({q(it['qty'])}) twice.", (it["qty"] or 0) * (it["price"] or 0), "duplicate_line")
            seen[k] = 1
    # line by line
    def merge(ds):
        out = []
        for it in (x for d in ds for x in d.items):
            hit = next((o for o in out if key(o["name"]) == key(it["name"])), None)
            if hit and it["qty"] is not None and hit["qty"] is not None:
                if hit["price"] == it["price"] or it["price"] is None or hit["price"] is None: hit["qty"] += it["qty"]; hit["price"] = hit["price"] or it["price"]; continue
            out.append(dict(it))
        return out
    I, P, R = merge(inv), merge(po), merge(rec)
    def find(it, pool, used):
        c = [x for x in pool if id(x) not in used and same(it["name"], x["name"])]
        e = [x for x in c if key(x["name"]) == key(it["name"])] or c
        return e[0] if len(e) == 1 or e and key(e[0]["name"]) == key(it["name"]) else None if not e else "many"
    if I and (P or R):
        up, ur = set(), set(); over = D(0)
        for it in I:
            n = it["name"]; p = find(it, P, up) if P else None; r = find(it, R, ur) if R else None
            if p == "many" or r == "many": miss.append(f"which line {n or 'the unnamed quantity'} matches"); continue
            n = n or (p or {}).get("name") or (r or {}).get("name") or "The goods"; n = cap(n)
            if P and p is None: flag(f"{n}: on the invoice, not on the purchase order.", (it["qty"] or 0) * (it["price"] or 0) or None, "not_ordered", item=n)
            if R and r is None: flag(f"{n}: invoiced{' for ' + q(it['qty']) if it['qty'] is not None else ''}, but no receipt is recorded.", (it["qty"] or 0) * (it["price"] or 0) or None, "not_received", item=n)
            if p: up.add(id(p))
            if r: ur.add(id(r))
            pr = it["price"] if it["price"] is not None else (p or {}).get("price"); allow = []
            if p and p["qty"] is not None and it["qty"] is not None:
                allow.append(p["qty"])
                if not tol(it["qty"], p["qty"], False): flag(f"{n}: {q(it['qty'])} invoiced against {q(p['qty'])} ordered.", (it["qty"] - p["qty"]) * pr if pr else None, "quantity_vs_order", item=n)
                else: ok.append(f"{n}: quantity {q(it['qty'])} matches the purchase order." if it["qty"] == p["qty"] else f"{n}: {q(it['qty'])} invoiced against {q(p['qty'])} ordered is within the tolerance.")
            if r and r["qty"] is not None and it["qty"] is not None:
                allow.append(r["qty"])
                if not tol(it["qty"], r["qty"], False): flag(f"{n}: {q(it['qty'])} invoiced against {q(r['qty'])} received.", (it["qty"] - r["qty"]) * pr if pr else None, "quantity_vs_receipt", item=n)
                else: ok.append(f"{n}: quantity {q(it['qty'])} matches the receipt." if it["qty"] == r["qty"] else f"{n}: {q(it['qty'])} invoiced against {q(r['qty'])} received is within the tolerance.")
            if p and p["price"] is not None and it["price"] is not None:
                if not tol(it["price"], p["price"]) or it["price"] != p["price"] and "tol_pct" not in notes and "tol_amt" not in notes: flag(f"{n}: unit price {M(it['price'])} invoiced against {M(p['price'])} ordered.", (it["price"] - p["price"]) * (it["qty"] or 0) or None, "unit_price", item=n)
                else: ok.append(f"{n}: unit price {M(it['price'])} matches the purchase order.")
            elif p and (p["price"] is None) != (it["price"] is None) and not (p["qty"] is None): notes.setdefault("noprice", []).append(n)
            if it["qty"] is not None and pr and allow:
                pp = p["price"] if p and p["price"] is not None and not tol(pr, p["price"]) else pr; good = min([it["qty"], *[a for a in allow if not tol(it["qty"], a, False)]]); over += it["qty"] * pr - good * min(pp, pr)
            elif (P and p is None or R and r is None) and it["qty"] and pr: over += it["qty"] * pr
        for p in P:
            if id(p) not in up: flag(f"{cap(p['name'] or 'A line')}: on the purchase order{' for ' + q(p['qty']) if p['qty'] is not None else ''}, not on the invoice.", None, "not_invoiced", item=p["name"])
        for r in R:
            if id(r) not in ur and not any(id(p) not in up and same(p["name"], r["name"]) for p in P): flag(f"{cap(r['name'] or 'A line')}: received{' ' + q(r['qty']) if r['qty'] is not None else ''}, not on the invoice.", None, "received_not_invoiced", item=r["name"])
        if over > 0: notes["over"] = over
    elif P and R and not inv:
        for r in R:
            p = find(r, P, set())
            if isinstance(p, dict) and p["qty"] is not None and r["qty"] is not None:
                n = r["name"] or p["name"] or "The goods"
                if p["qty"] != r["qty"]: flag(f"{n}: {q(r['qty'])} received against {q(p['qty'])} ordered.", (r["qty"] - p["qty"]) * p["price"] if p["price"] else None, "receipt_vs_order", item=n)
                else: ok.append(f"{n}: {q(r['qty'])} received matches the purchase order.")
    fr = [d for d in inv if d.v.get("freight")]
    if fr and po and P and I and not any("freight" in d.v or "total" in d.v for d in po): flag(f"The invoice adds freight or other charges of {M(sum(d.v['freight'] for d in fr))}, which is not on the purchase order.", sum(d.v["freight"] for d in fr), "charge_not_ordered")
    # totals, when the documents have no comparable lines
    if inv and po and not lists and not (I and P and any(x["type"] in ("quantity_vs_order", "unit_price", "not_ordered", "not_invoiced") for x in bad)):
        a, b = [sum((d.v["total"] - d.v.get("credit", D(0)) for d in ds), D(0)) if all("total" in d.v for d in ds) else None for ds in (inv, po)]; how = "total" + (" after credit notes" if any("credit" in d.v for d in inv) else "")
        tx = lambda ds: any("tax" in d.v or "rate" in d.v for d in ds)
        if a is not None and b is not None and tx(inv) != tx(po) and not tol(a, b): a = b = None  # one may be before tax
        if a is None or b is None:
            s1, s2 = [[getattr(d, "sum", None) for d in ds] for ds in (inv, po)]
            if None not in s1 + s2: a, b, how = sum(s1, D(0)) - sum((d.v.get("credit", D(0)) for d in inv), D(0)), sum(s2, D(0)), "amount before tax" + (" and discounts" if any("discount" in d.v for d in inv) else "")
        if a is not None and b is not None:
            if tol(a, b): ok.append(f"The invoice {how} of {M(a)} matches the purchase order.")
            else: flag(f"The invoice {how} is {M(a)} against {M(b)} on the purchase order, a difference of {M(abs(a - b))}.", a - b, "total_vs_order")
        elif not (I and P): miss.append("comparable totals or line items on the invoice and the purchase order")
    left = [x for d in docs for x in d.left] + notes.get("orphans", [])
    one = {k: next((d for d in docs if d.kind == k and "total" in d.v and not d.entries), None) for k in ("ledger", "payment")}
    if all(one.values()) and not inv:
        x = one["ledger"].v["total"] - one["payment"].v["total"]
        if abs(x) <= D("0.01"): ok.append(f"The ledger and the payment record both show {M(one['ledger'].v['total'])}.")
        elif any(abs(x) == dec(y) for y in left if re.fullmatch(MON, y)): miss.append(f"whether the {M(abs(x))} item explains the {M(abs(x))} difference between the ledger and the payment record"); left = [y for y in left if not (re.fullmatch(MON, y) and dec(y) == abs(x))]
        else: flag(f"The ledger shows {M(one['ledger'].v['total'])} against {M(one['payment'].v['total'])} in the payment record, a difference of {M(abs(x))}.", x, "ledger_vs_payment")
    else:
      for k in ("ledger", "payment"):
        for d in (x for x in docs if x.kind == k and "total" in x.v and not x.entries):
            a = sum((x.v["total"] for x in inv), D(0)) if inv and all("total" in x.v for x in inv) else sum((x.sum for x in inv), D(0)) if inv and all(getattr(x, "sum", None) is not None for x in inv) and not any("rate" in x.v or "tax" in x.v for x in inv) else None
            if a is None: miss.append(f"the invoice total to compare with the {NAME[k]}")
            elif (cr := sum((x.v.get("credit", D(0)) for x in inv), D(0))) and abs(a - cr - d.v["total"]) <= D("0.01"): ok.append(f"The {NAME[k]} amount of {M(d.v['total'])} matches the invoice of {M(a)} less the credit note of {M(cr)}.")
            elif abs(a - d.v["total"]) > max(D("0.01"), notes.get("tol_amt", D(0))): flag(f"The {NAME[k]} shows {M(d.v['total'])} against an invoice total of {M(a)}, a difference of {M(abs(a - d.v['total']))}.", d.v["total"] - a, f"{k}_amount")
            else: ok.append(f"The {NAME[k]} amount of {M(d.v['total'])} matches the invoice.")
    # what could not be used
    if len(kinds) < 2 and not (bad or len(docs) > 1 and any(d.entries for d in docs)):
        have = NAME[next(iter(kinds))] if kinds else None
        if have and ok and re.search(r"(?i)\b(?:add up|correct|arithmetic|tax|total)\b", raw) and not re.search(r"(?i)three[- ]way|match|against", raw): pass
        else: miss.append(f"the documents to compare: only the {have} is given with figures" if have else "the line items, quantities, prices or totals of the invoice, purchase order and receipt")
    if left: miss.append("what these figures belong to: " + ", ".join(dict.fromkeys(x[:80] for x in left)))
    if notes.get("noprice") and not any(x["type"] == "unit_price" for x in bad): ok.append("Unit prices are given on one document only, so they are not compared.")
    if re.search(r"(?i)three[- ]way", raw) and not lists and kinds & {"invoice", "po", "receipt"} and len(kinds) >= 2:
        for k in ("invoice", "po", "receipt"):
            if k not in kinds: miss.append(f"the {NAME[k]}, for a three-way match")
    if not bad and not ok and not miss: miss.append("line items, quantities, prices or totals that can be compared")
    res = False if bad else None if miss else True
    if bad: text = f"The documents do not reconcile. {len(bad)} mismatch{'' if len(bad) == 1 else 'es'}: " + " ".join(x["detail"] for x in bad)
    elif miss: text = "This cannot be reconciled yet." + (" What could be checked agrees: " + " ".join(ok) if ok else "")
    else: text = "The documents reconcile. " + " ".join(ok)
    if notes.get("over") and any(x["type"] in ("quantity_vs_order", "quantity_vs_receipt", "unit_price", "not_ordered", "not_received") for x in bad): text += f" Overbilled before tax: {M(notes['over'])}."
    for k in ("invoice", "po", "receipt"):
        if k not in kinds and k in notes.get("named", ()) and len(kinds) >= 2: text += f" The {NAME[k]} gives no figures, so it was not checked."
    if miss: text += " Still needed: " + "; ".join(dict.fromkeys(miss)) + "."
    return {"reconciled": res, "verdict": "Reconciled" if res else "Unclear" if res is None else "Not reconciled", "discrepancy": "; ".join(x["detail"].rstrip(".") for x in bad) or ("None found" if res else "Not determined"), "explanation": text, "discrepancies": bad, "matched": ok,
            "overbilled": float(r2(notes["over"])) if notes.get("over") else 0.0 if res else None, "missing": list(dict.fromkeys(miss)), "confidence": 0.9 if res is not None and not miss else 0.75 if bad else 0.6}

def match_lists(lists, docs, flag, ok, miss, M):
    """Entries matched by reference, for example invoices against the ledger or the bank."""
    base = next((d for d in lists if d.kind == "invoice"), lists[0]); others = [d for d in lists if d is not base]
    if not others:
        others = [Doc(d.kind) for d in docs if d is not base and d.num and "total" in d.v]
        for o, d in zip(others, [d for d in docs if d is not base and d.num and "total" in d.v]): o.entries = [(d.num, d.v["total"])]
    K = lambda s: re.sub(r"[^A-Z0-9]", "", s.upper())
    for d in lists:
        seen = {}
        for r, a in d.entries:
            if K(r) in seen: flag(f"{r} appears twice in the {NAME[d.kind]}{' list' if d.kind == 'invoice' else ''} ({M(seen[K(r)])} and {M(a)}).", a, "duplicate_entry", item=r)
            seen.setdefault(K(r), a)
    if not others:
        if not any(len({K(r) for r, _ in d.entries}) < len(d.entries) for d in lists): miss.append(f"the list to compare with the {NAME[base.kind]}")
        return
    A = {}; [A.setdefault(K(r), (r, a)) for r, a in base.entries]
    for o in others:
        B = {}; [B.setdefault(K(r), (r, a)) for r, a in o.entries]; good = 0
        for k, (r, a) in A.items():
            if k not in B: flag(f"{r} ({M(a)}) is in the {NAME[base.kind]}{'s' if base.kind == 'invoice' else ''}, not in the {NAME[o.kind]}.", a, "missing_entry", item=r)
            elif abs(a - B[k][1]) > D("0.01"):
                x = B[k][1]; e = abs(a - x); t = " The digits look swapped." if sorted(q(a)) == sorted(q(x)) else ""
                flag(f"{r}: {M(a)} in the {NAME[base.kind]}{'s' if base.kind == 'invoice' else ''} against {M(x)} in the {NAME[o.kind]}, a difference of {M(e)}.{t}", x - a, "amount", item=r)
            else: good += 1
        for k, (r, a) in B.items():
            if k not in A: flag(f"{r} ({M(a)}) is in the {NAME[o.kind]}, not in the {NAME[base.kind]}{'s' if base.kind == 'invoice' else ''}.", a, "extra_entry", item=r)
        if good: ok.append(f"{good} entr{'y' if good == 1 else 'ies'} match between the {NAME[base.kind]}{'s' if base.kind == 'invoice' else ''} and the {NAME[o.kind]}.")
