"""Run the AI reader alone on a file of questions, one a line: python3 tools/run_reader.py questions.txt out.json

Prints each answer and its time, and stops if the calls get dearer than the limit. Needs READER_KEY or READER_TOKEN.
"""
import json, os, statistics, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "miner")); import reader

IN, OUT, LIMIT = 0.30, 2.50, 1.0  # USD per million tokens for gemini-3.5-flash-lite, and the most to spend
def spent(): return sum(u.get("promptTokenCount", 0) * IN + (u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)) * OUT for u in reader.USED) / 1e6
rows = []
for i, q in enumerate(filter(None, map(str.strip, open(sys.argv[1], encoding="utf-8"))), 1):
    if spent() > LIMIT: print("stopped at the spending limit"); break
    box = {}
    def model(text):
        try: box["reply"] = reader.ask(text); return box["reply"]
        except Exception as e: box["fault"] = f"{type(e).__name__} {e}"; raise
    t = time.time(); r = reader.read(q, model=model); s = time.time() - t
    rows.append(dict(q=q, seconds=round(s, 2), answer=r, **box))
    print(i, f"{s:.1f}s", box.get("fault") or (r and f"{r['verdict']} | {r['summary'][:150]}") or "no answer, kind " + str((box.get("reply") or {}).get("kind")))
json.dump(rows, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
if rows: print(f"median {statistics.median(x['seconds'] for x in rows):.2f}s, slowest {max(x['seconds'] for x in rows):.2f}s, {len(reader.USED)} calls, USD {spent():.4f}")
