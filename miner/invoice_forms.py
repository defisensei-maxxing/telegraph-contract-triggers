"""Invoice questions written as running text: figures in brackets, postings in a ledger, SKU rows on one line, pack prices.

Each reader returns a finished answer, or None when the text is not of its kind. recon_engine asks these first.
"""
import re
from decimal import Decimal as D, ROUND_HALF_UP
CUR = r"(?:US\$|A\$|C\$|S\$|NZ\$|[$€£₹]|\b(?:USD|EUR|GBP|AUD|CAD|SGD|NZD|INR|JPY|CHF|HKD)\b)"
N = r"\d[\d,]*(?:\.\d+)?"
AMT = rf"{CUR}\s?({N})|({N})\s?(?:USD|EUR|GBP|AUD|CAD|SGD|NZD|INR|CHF|HKD)\b"
ID = r"[A-Z]{1,6}-[A-Z0-9][A-Z0-9-]*"

def num(s): return D(s.replace(",", "").rstrip("."))
def r2(x): return D(x).quantize(D("0.01"), ROUND_HALF_UP)
def qty(x): return f"{x.normalize():f}" if x != x.to_integral() else f"{int(x):,}"
def amounts(s): return [num(m.group(1) or m.group(2)) for m in re.finditer(AMT, s)]

def money(t):
    m = re.search(CUR, t); c = m.group(0) if m else ""
    return lambda x: ("-" if x < 0 else "") + (c + " " if c.isalpha() else c) + f"{abs(r2(x)):,.2f}"

def out(verdict, text, bad=(), ok=(), over=None, conf=0.9):
    bad = [{"type": k, "detail": d, **({"amount": float(r2(a))} if a is not None else {})} for k, d, a in bad]
    return {"reconciled": {"Reconciled": True, "Not reconciled": False}.get(verdict), "verdict": verdict, "discrepancy": "; ".join(b["detail"].rstrip(".") for b in bad) or "None found",
            "explanation": text, "discrepancies": bad, "matched": list(ok), "overbilled": float(r2(over)) if over is not None else 0.0 if verdict == "Reconciled" else None, "missing": [], "confidence": conf}

def pack_prices(t):
    """Quotes for different pack sizes, put on a price for one."""
    got = []
    for m in re.finditer(rf"(?i)\b((?:supplier|vendor|seller|shop|store|option|quote|offer)\s+[\w&-]+)\b[^.;:\d$€£]{{0,30}}?(?:{AMT})\s*(?:per|for|a|an|/)\s*(?:an? )?(?:(?:box|pack|carton|case|bag|tray|set|roll|bundle|packet|crate)\w* of (\d[\d,]*)|(\d[\d,]*)[- ]?pack|(?:single |individual |one )?([a-z]+))", t):
        got.append((m.group(1), num(m.group(2) or m.group(3)), int((m.group(4) or m.group(5) or "1").replace(",", ""))))
    if len(got) < 2 or len({g[2] for g in got}) < 2 or not re.search(r"(?i)unit price|per unit|cheap|compar|best (?:price|value)|normali[sz]", t): return None
    M = money(t); f = lambda x: M(x) if x == r2(x) else M(x)[: -len(f"{r2(x):,.2f}")] + f"{x.quantize(D('0.0001')):f}"
    each = sorted(((p / n, who, p, n) for who, p, n in got)); best = each[0]
    text = f"{best[1]} is cheapest at {f(best[0])} each. " + " ".join(f"{w}: {M(p)}" + (f" / {n:,} = {f(u)} each." if n > 1 else f" each.") for w, p, n in got for u in [p / n])
    text += " " + " ".join(f"{w} costs {(u / best[0] - 1) * 100:.1f}% more per unit than {best[1]}." for u, w, *_ in each[1:]) + " These are quotes to compare, not documents that should agree."
    return {**out("Compared", text), "discrepancy": f"Unit prices range from {f(best[0])} to {f(each[-1][0])}", "cheapest": best[1], "unit_prices": {w: float((p / n).quantize(D("0.0001"))) for w, p, n in got}}

def postings(t):
    """An invoice against what was posted to it in a ledger or received for it."""
    ask = re.search(rf"(?i)\binvoice\s+({ID})", t) or re.search(rf"\b(INV-[A-Z0-9-]+)\b", t)
    if not ask: return None
    i = ask.group(1); M = money(t); s = re.escape(i); total = how = None
    m = re.search(rf"\b{s}\b(?:(?!\beach\b)[^.;]){{0,60}}?\b(?:is|was|totals?|total|for|of)\s+(?:{AMT})", t) or re.search(rf"(?i)\b{s}\b[^;]*?\btotal(?: of)?\s+(?:{AMT})", t)
    if m: total = num(m.group(1) or m.group(2))
    m = re.search(rf"(?i)({N})\s+(?:\w+ )?(?:at|@)\s*(?:{AMT})(?:\s+each)?(?:,? (?:plus|with|\+) ({N})\s?% (?:tax|VAT|GST))?", t)
    if total is None and m and re.search(rf"\b{s}\b", t[:m.start()]):
        base = num(m.group(1)) * num(m.group(2) or m.group(3)); rate = num(m.group(4)) if m.group(4) else D(0); total = base + r2(base * rate / 100); how = f"{qty(num(m.group(1)))} x {M(num(m.group(2) or m.group(3)))} is {M(base)}" + (f", and {rate.normalize():f}% tax of {M(r2(base * rate / 100))} makes {M(total)}" if rate else "")
    if total is None: return None
    posted, left_out = [], []
    m = re.search(rf"(?i)\b(two|three|four|\d) (?:receipts|payments|credits|postings|entries)\b[^.]*?\beach (?:of |for )?(?:{AMT})", t)
    if m: k = {"two": 2, "three": 3, "four": 4}.get(m.group(1).lower()) or int(m.group(1)); posted = [(f"receipt {j + 1}", num(m.group(2) or m.group(3)), "") for j in range(k)]
    else:
        body = t[ask.end():]
        for m in re.finditer(rf"\b((?i:posted|draft|unposted|pending|reversed|void(?:ed)?))\s+([A-Z]+\d+)\s+(?i:for|of)\s+(?:{CUR}\s?)?({N})", body):
            (posted if m.group(1).lower() == "posted" else left_out).append((m.group(2), num(m.group(3)), m.group(1).lower()))
        for m in re.finditer(rf"\b([A-Z]+\d+)\s+(credit|debit)\s+(?:of |for )?(?:{CUR}\s?)?({N})\s+(?:to|against|on|for)\s+({ID})", body):
            (posted if m.group(4) == i and m.group(2) == "credit" else left_out).append((m.group(1), num(m.group(3)), f"{m.group(2)} to {m.group(4)}"))
        if not posted and not left_out:
            m = re.search(rf"(?i)\b(?:ledger|bank|remittance)\s*(?:payment|entry|posting|receipt)?\s*(?:of |shows |is |was |:)?\s*(?:{AMT})|\bpayment (?:of )?(?:{AMT})", t)
            if m and how: posted = [("the payment", num(next(g for g in m.groups() if g)), "")]
    if not posted: return None
    got = sum((x[1] for x in posted), D(0)); diff = got - total; names = " and ".join(x[0] for x in posted); ok = [f"{names[0].upper() + names[1:]}: {M(got)} counted for {i}."]
    side = "".join(f" {n} ({w}, {M(a)}) " + ("is not counted because it is not posted." if w in ("draft", "unposted", "pending") else "is not counted because it belongs to another invoice." if " to " in w and i not in w else "is not counted.") for n, a, w in left_out)
    lead = f"Invoice {i} is {M(total)}" + (f" ({how})" if how else "")
    if abs(diff) <= D("0.01"): return out("Reconciled", f"Yes, {i} reconciles. {lead} and {names} come{'s' if len(posted) == 1 else ''} to {M(got)}, so the net difference is {M(D(0))}.{side}", ok=ok)
    if len(posted) > 1 and got == total * len(posted) and all(x[1] == total for x in posted): why = f"the same amount is recorded {len(posted)} times, so {M(diff)} is a duplicate or an overpayment to reverse, refund or hold as credit"; kind = "duplicate_payment"
    elif diff < 0: why = f"{M(-diff)} is still open"; kind = "short"
    else: why = f"{M(diff)} too much is recorded"; kind = "over"
    return out("Not reconciled", f"No, {i} does not reconcile. {lead}, but {names} come{'s' if len(posted) == 1 else ''} to {M(got)}: {why}.{side}", [(kind, f"{i}: {M(total)} invoiced against {M(got)} recorded, a difference of {M(abs(diff))}.", diff)], ok if diff else ())

def brackets(t):
    """INV-1 (10 x widgets @ $5 = $50 + $4 freight = $54) against PO-1 (...) and GRN-1 (...)."""
    docs = {}
    for m in re.finditer(rf"\b(({ID}))\s*\(([^()]*\d[^()]*)\)", t):
        i, s = m.group(1), m.group(3); k = "invoice" if i.startswith("INV") else "po" if i.startswith("PO") else "receipt" if re.match(r"GRN|GR-|RCV|REC", i) else "ledger" if re.match(r"GL|AP|AR|JE|LED", i) else None
        if not k or k in docs: return None
        d = {"id": i}; q = re.search(rf"(?i)({N})\s*(?:x|units?|pcs|pieces)?\s*([a-z][a-z -]*?)?\s*(?:@|at)\s*(?:{AMT})", s)
        if q: d.update(qty=num(q.group(1)), name=(q.group(2) or "").strip(), price=num(q.group(3) or q.group(4))); d["name"] = "" if d["name"].lower() in ("units", "unit", "x") else re.sub(r"^x\s+", "", d["name"])
        r = re.search(rf"({N})\s?%\s*(?:VAT|GST|tax|sales tax)", s, re.I); d["rate"] = num(r.group(1)) if r else None; d["incl"] = bool(re.search(r"(?i)\bincl", s))
        e = re.findall(rf"=\s*(?:{AMT})", s); a = amounts(s)
        if k != "receipt" and not a: return None
        if a: d["total"] = a[-1]
        d["other"] = [(num(x or y), w.strip()) for x, y, w in re.findall(rf"\+\s*(?:{AMT})\s+([a-z][a-z ]*[a-z])", s)]
        if k == "receipt":
            g = re.search(rf"(?i)({N})\s*(?:x |units? )?(?:[a-z ]*?)(?:intact|accepted|received|good|ok)\b", s) or re.search(rf"({N})", s); d["qty"] = num(g.group(1)); b = re.search(rf"(?i)({N})[^;,.]*\b(rejected|damaged|returned|short)\b", s); d["rejected"] = num(b.group(1)) if b and b.start() != g.start() else None
        docs[k] = d
    if len(docs) < 2 or "invoice" not in docs: return None
    M = money(t); inv, po, rec, led = (docs.get(k) for k in ("invoice", "po", "receipt", "ledger")); bad, ok = [], []; pay = None
    for d in (inv, po):
        if d and "qty" in d and "price" in d:
            x = d["qty"] * d["price"]; y = x + sum((o[0] for o in d["other"]), D(0)); y += r2(y * d["rate"] / 100) if d["rate"] else 0
            if abs(y - d["total"]) > D("0.01"): bad.append(("total", f"{d['id']}: the parts add up to {M(y)}, but it says {M(d['total'])}.", d["total"] - y))
    if po and "qty" in inv and "qty" in po and "price" in po:
        what = inv["name"] or po["name"] or "units"; limit = min([po["qty"]] + ([rec["qty"]] if rec else []))
        dq = inv["qty"] - po["qty"]; dp = inv["price"] - po["price"]
        if dq: bad.append(("quantity_vs_order", f"Quantity: {qty(inv['qty'])} {what} invoiced against {qty(po['qty'])} ordered, {qty(abs(dq))} {'over' if dq > 0 else 'under'}.", dq * inv["price"]))
        else: ok.append(f"Quantity {qty(inv['qty'])} matches {po['id']}.")
        if dp: bad.append(("unit_price", f"Price: {M(inv['price'])} invoiced against {M(po['price'])} ordered, {M(abs(dp))} a unit {'over' if dp > 0 else 'under'}.", dp * min(inv["qty"], limit)))
        else: ok.append(f"The price of {M(inv['price'])} matches {po['id']}.")
        if rec:
            if inv["qty"] != rec["qty"]: bad.append(("quantity_vs_receipt", f"Receipt: {qty(inv['qty'])} invoiced against {qty(rec['qty'])} accepted on {rec['id']}" + (f"; the {qty(rec['rejected'])} rejected are not payable." if rec.get("rejected") else "."), (inv["qty"] - rec["qty"]) * inv["price"]))
            else: ok.append(f"Quantity {qty(rec['qty'])} matches {rec['id']}.")
        fi, fp = sum((o[0] for o in inv["other"]), D(0)), sum((o[0] for o in po["other"]), D(0))
        if fi != fp: bad.append(("charge", f"Other charges: {M(fi)} invoiced against {M(fp)} ordered.", fi - fp))
        elif fi: ok.append(f"The {inv['other'][0][1]} of {M(fi)} matches.")
        good = min(inv["qty"], limit) * min(inv["price"], po["price"]) + min(fi, fp); good += r2(good * inv["rate"] / 100) if inv["rate"] else 0; pay = good
    elif po:
        if abs(inv["total"] - po["total"]) <= D("0.01"): ok.append(f"{inv['id']} and {po['id']} both come to {M(po['total'])}.")
        else: bad.append(("total_vs_order", f"{inv['id']} is {M(inv['total'])} against {M(po['total'])} on {po['id']}, a difference of {M(abs(inv['total'] - po['total']))}.", inv["total"] - po["total"]))
    if led:
        x = inv["total"] - led["total"]; rate = inv["rate"] or (po or {}).get("rate"); net = r2(inv["total"] / (1 + rate / 100)) if rate else None
        if abs(x) <= D("0.01"): ok.append(f"{led['id']} shows the same {M(led['total'])}.")
        else: bad.append(("ledger_amount", f"{led['id']} shows {M(led['total'])} against {M(inv['total'])} on {inv['id']}, a difference of {M(abs(x))}." + (f" The ledger holds the amount before tax: the {rate.normalize():f}% tax of {M(x)} was not posted." if net == led["total"] else ""), led["total"] - inv["total"]))
    over = inv["total"] - pay if pay is not None and bad else None
    text = ("The documents do not reconcile. " + " ".join(b[1] for b in bad) if bad else "The documents reconcile.") + (" " + " ".join(ok) if ok else "")
    if over is not None and over > 0: text += f" The payable amount is {M(pay)}, so {M(over)} of the {M(inv['total'])} is overbilled and should be disputed."
    return out("Not reconciled" if bad else "Reconciled", text, bad, ok, over if over and over > 0 else None)

def sku_rows(t):
    """CSV rows that lost their line breaks: 'SKU,Description,Qty ordered,Unit price AB-1,apron,10,€2.00 AB-2,...'"""
    if not re.search(r"\bSKU,", t): return None
    parts = re.split(r"(?i)\b(?=(?:purchase order|goods receipt|invoice)\s+[A-Z]+-[\w-]+ dated)", t); docs = {}
    for p in parts:
        k = re.match(r"(?i)(purchase order|goods receipt|invoice)\s+([\w-]+)", p)
        if not k: continue
        rows = {}
        for m in re.finditer(r"\b([A-Z]{2,6}-\d+),(.*?)(?=\s+[A-Z]{2,6}-\d+,|\s+(?:Tax|Freight|Discount|Subtotal|Stated|Goods|Invoice|Purchase|Total|Net)\b|\s*$)", p, re.S):
            f = m.group(2); a = [num(x or y) for x, y in re.findall(AMT.replace(N, r"\d{1,3}(?:,\d{3})*(?:\.\d+)?"), f)]; f0 = re.split(CUR, f)[0]; q = re.search(r"(?:^|,)\s*(\d+)\s*,?\s*$", f0)
            if q: rows[m.group(1)] = (num(q.group(1)), a, re.sub(r",?\s*\d+\s*,?\s*$", "", f0).strip(", "))
        docs[k.group(1).lower()] = (k.group(2), rows, p)
    if "invoice" not in docs or "purchase order" not in docs or not docs["invoice"][1]: return None
    M = money(t); (iid, I, body), (pid, P, _), R = docs["invoice"], docs["purchase order"], docs.get("goods receipt"); bad, ok, notes = [], [], []; over = D(0); net = D(0)
    m = re.search(rf"(?i)price tolerance[^.\d]*?(?:{AMT})", t); tol = num(m.group(1) or m.group(2)) if m else D(0); m2 = re.search(rf"(?i)price tolerance[^.\d]*?({N})\s?%", t); pct = num(m2.group(1)) if m2 and not m else D(0)
    for n, (s, (q, a, _)) in enumerate(I.items(), 1):
        net += a[1] if len(a) > 1 else q * a[0] if a else 0
        if len(a) > 1 and abs(q * a[0] - a[1]) > D("0.01"): bad.append(("line_total", f"Line {n} ({s}): {qty(q)} x {M(a[0])} is {M(q * a[0])}, but the line says {M(a[1])}.", a[1] - q * a[0]))
        if s not in P: bad.append(("not_ordered", f"Line {n} ({s}) is not on {pid}.", a[1] if len(a) > 1 else None)); continue
        pq, pa, name = P[s]; name = f"line {n} ({s}{', ' + name if name else ''})"
        if q != pq: bad.append(("quantity_vs_order", f"{name[0].upper() + name[1:]}: {qty(q)} invoiced against {qty(pq)} ordered.", (q - pq) * a[0] if a else None))
        if R and s in R[1] and R[1][s][0] != q: bad.append(("quantity_vs_receipt", f"{name[0].upper() + name[1:]}: {qty(q)} invoiced against {qty(R[1][s][0])} received.", (q - R[1][s][0]) * a[0] if a else None))
        if a and pa and a[0] != pa[0]:
            d = a[0] - pa[0]; lim = max(tol, pa[0] * pct / 100); fine = abs(d) <= lim
            x = f"{name[0].upper() + name[1:]}: {M(a[0])} invoiced against {M(pa[0])} ordered, a variance of {M(d)} a unit. That is {'within' if fine else 'outside'} the tolerance of {M(lim)}." + f" Over {qty(q)} units it comes to {M(d * q)}."
            if fine: notes.append(x); over += d * q
            else: bad.append(("unit_price", x, d * q))
    r = re.search(rf"(?i)\btax \(({N})\s?%\):?\s*(?:{AMT})", body); g = re.search(rf"(?i)(?:grand )?total:?\s*(?:{AMT})", body); tax = num(r.group(2) or r.group(3)) if r else D(0)
    fr = re.search(rf"(?i)\bfreight:?\s*(?:{AMT})", body); fr = num(fr.group(1) or fr.group(2)) if fr else D(0)
    if r:
        w = r2((net + fr) * num(r.group(1)) / 100)
        (ok.append(f"Tax of {M(tax)} is right.") if abs(w - tax) <= D("0.01") else bad.append(("tax", f"{r.group(1)}% tax on {M(net + fr)} is {M(w)}, but {M(tax)} is charged.", tax - w)))
    if g:
        x = num(g.group(1) or g.group(2)); (ok.append(f"The lines, tax and total of {M(x)} add up.") if abs(net + fr + tax - x) <= D("0.01") else bad.append(("total", f"The parts add up to {M(net + fr + tax)}, but the total is {M(x)}.", x - net - fr - tax)))
    if not bad: ok.insert(0, "All quantities match the order" + (" and the receipt." if R else "."))
    text = " ".join(notes + ([b[1] for b in bad] if bad else [])); text = (text + " " if text else "") + (f"{iid} does not reconcile with {pid}." if bad else f"{iid} can be matched to {pid}" + (" within the tolerance policy." if notes else ".")) + " " + " ".join(ok)
    return {**out("Not reconciled" if bad else "Reconciled", text, bad, ok + notes), **({"within_tolerance": float(r2(over))} if notes else {})}

def listed(t):
    """'Order placed ... for 60 x gloves, box of 100 at 8.06; 75 x labels, roll at 3.88, due ...' and the same for the invoice."""
    row = rf"({N}) x ([^;.]+?) at (?:{CUR}\s?)?({N})(?=\s*[;,.]|\s+and\b|\s*$)"; docs = {}
    for s in re.split(r"(?<=[.?!])\s+(?=[A-Z])", t):
        r = [(num(a), b.strip(), num(c)) for a, b, c in re.findall(row, s)]
        if not r: continue
        k = "invoice" if re.search(r"(?i)\binvoice\b[^.]*\b(?:issued|billed|for|lists)\b", s) and not re.match(r"(?i)\W*(?:purchase )?order\b|po\b", s) else "po" if re.search(r"(?i)\border(?:ed)?\b|\bPO\b", s) else "receipt" if re.search(r"(?i)\breceived|receipt|delivered|arrived\b", s) else None
        if not k or k in docs: return None
        docs[k] = (r, s)
    if "invoice" not in docs or "po" not in docs or not re.search(r";", docs["po"][1] + docs["invoice"][1]): return None
    I, P = docs["invoice"][0], docs["po"][0]; M = money(t); bad, ok = [], []; over = D(0); m = re.search(rf"(?i)price tolerance (?:of |is )?({N})\s?%", t); pct = num(m.group(1)) if m else D(0)
    R = {n.lower(): q for q, n, _ in docs.get("receipt", ([], ""))[0]}; left = {n.lower(): (q, p) for q, n, p in P}
    for q, n, p in I:
        if n.lower() not in left: bad.append(("not_ordered", f"{n}: on the invoice, not on the order.", q * p)); continue
        pq, pp = left.pop(n.lower())
        if q != pq: bad.append(("quantity_vs_order", f"{n}: {qty(q)} invoiced against {qty(pq)} ordered.", (q - pq) * p)); over += max(D(0), (q - pq) * p)
        if abs(p - pp) > pp * pct / 100: bad.append(("unit_price", f"{n}: {M(p)} invoiced against {M(pp)} ordered, {abs(p / pp - 1) * 100:.1f}% {'over' if p > pp else 'under'}" + (f" with a {pct.normalize():f}% tolerance." if pct else "."), (p - pp) * min(q, pq))); over += max(D(0), (p - pp) * min(q, pq))
        elif q == pq: ok.append(f"{n}: {qty(q)} at {M(p)} matches the order.")
        if n.lower() in R and R[n.lower()] != q: bad.append(("quantity_vs_receipt", f"{n}: {qty(q)} invoiced against {qty(R[n.lower()])} received.", (q - R[n.lower()]) * p))
    bad += [("not_invoiced", f"{n}: ordered, not on the invoice.", None) for n in left]
    s = sum((q * p for q, _, p in I), D(0)); m = re.search(rf"(?i)\btotal (?:of )?(?:{AMT}|({N}))", docs["invoice"][1]); tot = num(next(g for g in m.groups() if g)) if m else None; notes = []
    if tot is not None: (ok.append(f"The lines add up to the booked total of {M(tot)}.") if abs(tot - s) <= D("0.01") else bad.append(("total", f"The lines add up to {M(s)}, but {M(tot)} is booked, a difference of {M(abs(tot - s))}.", tot - s)))
    m = re.search(rf"(?i)(?:nothing |amounts? |invoices? )?(?:above|over|more than) (?:{AMT}|({N}))[^.]*?\b(?:signature|approv\w+)", t)
    if m: lim = num(next(g for g in m.groups() if g)); notes.append(f"At {M(tot or s)} it {'needs' if (tot or s) > lim else 'does not need'} the extra approval required above {M(lim)}.")
    from dates import found_dates, say
    import datetime as dt
    ds = found_dates(t, dt.date.today()); due = next((d for a, _, d, _ in ds if re.search(r"(?i)\bdue(?: by| on)?\s*$", t[:a])), None); arr = next((d for a, _, d, _ in ds if re.search(r"(?i)\b(?:arrived|received|delivered)(?: on)?\s*$", t[:a])), None)
    if arr: notes.append(f"The goods arrived on {say(arr)}" + (f", {'on time for' if arr <= due else 'after'} the due date of {say(due)}" if due else "") + (". No received quantities are given, so a full receipt is assumed." if not R else "."))
    return out("Not reconciled" if bad else "Reconciled", ("The documents do not reconcile. " + " ".join(b[1] for b in bad) if bad else "The documents reconcile.") + " " + " ".join(ok + notes), bad, ok, over or None, 0.9 if R or not arr else 0.8)

def forms(text):
    t = text.replace("**", "").replace("×", "x").replace("–", "-").replace("\u00a0", " ")
    if t.lstrip().startswith("{") or len(t) > 8000: return None
    for f in (pack_prices, sku_rows, brackets, listed, postings):
        try: r = f(t)
        except (ValueError, ArithmeticError, StopIteration, KeyError, IndexError): r = None
        if r: return r
    return None
