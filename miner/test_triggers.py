"""Run: python3 miner/test_triggers.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import audit
from trigger_engine import triggers
from trigger_cases import CASES

bad = 0
for q, verdict, want in CASES:
    triggers(q)  # audit() hides errors from this module, so run it directly too
    r = audit(q)
    if r["verdict"] != verdict or want not in r["summary"]:
        bad += 1; print(f"FAIL want {verdict} / {want}\n  Q {q}\n  A [{r['engine']}] {r['answer']}\n")
print(f"{len(CASES) - bad}/{len(CASES)} passed"); sys.exit(bool(bad))
