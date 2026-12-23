"""Run: python3 miner/test_recon.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recon_engine import reconcile
from recon_cases import CASES

bad = 0
for q, want, types, over in CASES:
    r = reconcile(q); got = (r["reconciled"], sorted(d["type"] for d in r["discrepancies"]), r["overbilled"])
    if got != (want, types, over): bad += 1; print(f"FAIL want {(want, types, over)} got {got}\n  Q {q}\n  A {r['explanation']}\n")
print(f"{len(CASES) - bad}/{len(CASES)} passed"); sys.exit(bool(bad))
