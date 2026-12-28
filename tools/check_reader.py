"""Does the AI reader change contract answers that are already right? python3 tools/check_reader.py [all]

Runs it on the written contract cases, which today's rules all get right, and prints each case where the reader's
verdict differs or a figure the case asks for is missing. Needs READER_KEY or READER_TOKEN.
"""
import ast, concurrent.futures as cf, os, re, sys
M = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "miner"); sys.path.insert(0, M)
import reader, server, test_questions, trigger_cases
from plain import tidy

N, C, P, U = "Non-compliant", "Compliant", "Partially compliant", "Unclear"
with open(os.path.join(M, "test_clauses.py"), encoding="utf-8") as f: tree = ast.parse(f.read())  # importing it would run it
clauses = next(eval(compile(ast.Expression(x.value), "cases", "eval")) for x in tree.body if isinstance(x, ast.Assign) and getattr(x.targets[0], "id", "") == "CASES")
cases = [(q, v, [w]) for q, v, w in trigger_cases.CASES + clauses] + [(q, v, k) for r, q, v, k in test_questions.CASES if r == "contract-triggers"]
rules = server.ROUTES["/contract-triggers"][1]
cases = [c for c in cases if "all" in sys.argv or server.UNREAD.search(rules(c[0])["summary"])]  # the ones the live service would ask about

def run(c):
    if sum(map(reader.price, reader.USED)) > 0.5: return "over the limit"
    return reader.read(tidy(c[0]))
with cf.ThreadPoolExecutor(6) as pool: got = list(pool.map(run, cases))
n = d = 0
for (q, v, keys), f in zip(cases, got):
    if not f: continue
    if isinstance(f, str): print(f); break
    n += 1; figures = [x for k in keys for x in re.findall(r"\d[\d,.]*\d|\d", k or "")]
    if f["verdict"] != v or any(x not in f["summary"] for x in figures): d += 1; print(f"{d}. {q}\n   WANT {v} {keys}\n   GOT  {f['verdict']} | {f['summary'][:170]}")
print(f"{len(cases)} cases, reader answered {n}, differs on {d}, USD {sum(map(reader.price, reader.USED)):.3f}")
