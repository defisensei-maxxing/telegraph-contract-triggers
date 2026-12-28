"""Ask the contract service each question in a file, as the live server would: python3 tools/run_route.py questions.txt"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "miner")); import reader, server
run = server.ROUTES["/contract-triggers"][1]
for i, q in enumerate(filter(None, map(str.strip, open(sys.argv[1], encoding="utf-8"))), 1):
    t = time.time(); r = run(q)
    print(i, f"{time.time() - t:.1f}s", "AI" if r.get("read_by") else "--", f"{r['verdict']} | {r['summary'][:170]}")
if server.GUARD: print(f"spent today USD {server.GUARD.spent:.4f}")
