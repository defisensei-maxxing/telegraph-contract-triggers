"""What does the AI reader say on written cases the rules leave open? python3 tools/check_books.py [route]

Collects every question the test files ask, keeps those the live service would pass to the reader, and prints both answers to compare by eye.
Needs READER_KEY or READER_TOKEN; without one it only counts the cases.
"""
import concurrent.futures as cf, contextlib, io, os, re, runpy, sys
os.environ["MORE_MINERS"] = "1"
M = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "miner"); sys.path.insert(0, M)
import delivery_engine, fare_engine, impact_engine, recon_engine, returns_engine, reader, server, test_questions
from plain import tidy
seen = {r: set() for r in server.OPEN}
def watch(mod, name, route):
    f = getattr(mod, name)
    def g(text="", *a, **k):
        if isinstance(text, str): seen[route].add(text)
        return f(text, *a, **k)
    setattr(mod, name, g)
for x in ((returns_engine, "check_return", "/return-policy"), (delivery_engine, "check_delivery", "/delivery-window"), (fare_engine, "check_fare", "/fare-rules"), (recon_engine, "reconcile", "/invoice-match"), (impact_engine, "impact", "/disruption-cost")): watch(*x)
for t in ("checks", "impact", "recon", "clauses"):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.suppress(SystemExit): runpy.run_path(os.path.join(M, f"test_{t}.py"), run_name="cases")
for r, q, *_ in test_questions.CASES:
    if "/" + r in seen: seen["/" + r].add(q)
def say(a): return f"{a.get('verdict')} | {a.get('summary') or a.get('explanation') or a.get('answer')}"
jobs = []
for route, qs in seen.items():
    if len(sys.argv) > 1 and sys.argv[1] not in route: continue
    n = 0
    for q in sorted(qs):
        if "{" in q or len(q) > 1200 or not re.search(r"\d", q): continue
        a = server.ROUTES[route][1](q)
        if re.search(server.OPEN[route][1], str(a.get("summary") or a.get("explanation") or a.get("answer") or "")) or a["verdict"] != "Unclear" and server.passed_over(q, a): jobs.append((route, q, a)); n += 1
    print(route, len(qs), "questions,", n, "for the reader")
if os.environ.get("READER_KEY") or os.environ.get("READER_TOKEN"):
    with cf.ThreadPoolExecutor(6) as pool: got = list(pool.map(lambda j: reader.read(tidy(j[1]), book=server.OPEN[j[0]][0]), jobs))
    k = 0
    for (route, q, a), f in zip(jobs, got):
        if f and server.outranks(a, f): k += 1; print(f"{k}. {route} {q}\n   RULES {say(a)[:150]}\n   AI    {say(f)[:200]}")
    print(f"answered {k} of {len(jobs)}, USD {sum(map(reader.price, reader.USED)):.3f}")
