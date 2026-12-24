"""Run: python3 miner/test_recon.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recon_engine import reconcile
from recon_cases import CASES

bad = 0
for q, want, types, over in CASES:
    r = reconcile(q); got = (r["reconciled"], sorted(d["type"] for d in r["discrepancies"]), r["overbilled"])
    if got != (want, types, over): bad += 1; print(f"FAIL want {(want, types, over)} got {got}\n  Q {q}\n  A {r['explanation']}\n")
from server import documents
W = "PO: 40 desks at $120. Receipt: 40 desks received. Invoice: 40 desks at $125, total $5,000. Does it match?"
SENT = [({"ledger": W}, W, False), ({"invoice": W}, "", False), ({"invoice": W, "ledger": W}, W, False), ({"invoice": "40 desks at $120, total $4,800", "ledger": "PO: 40 desks at $120. Receipt: 40 desks received."}, "PO: 40 desks at $120. Receipt: 40 desks received.", True)]
for body, c, want in SENT:
    r = reconcile(documents(body, c))
    if r["reconciled"] is not want: bad += 1; print("FAIL sent as", body, r["explanation"])
CASES = CASES + SENT
print(f"{len(CASES) - bad}/{len(CASES)} passed"); sys.exit(bool(bad))
