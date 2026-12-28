#!/usr/bin/env bash
# Files our Season II Part 2 entries with the signed API (https://anjoman.ai/docs/using/hackathon-submission-api).
# Signs with the testnet wallet that registered the Miners (~/coa-wallet.key). Shows everything and needs SUBMIT typed.
# Usage: ACCOUNT=<Anjoman account wallet> EMAIL=<contact email> bash submit_entries.sh MINER <6830|6893|7040|7044|7069-7074>
#        ACCOUNT=... EMAIL=... bash submit_entries.sh EVAL <coa|sla>      one entry per row hash uploaded on DAY
#        bash submit_entries.sh LIST
# Options: DRY=1 signs and checks but sends nothing. EDIT_ID=<id> replaces a filed Miner entry.
#          ONLY1=1 sends one evaluation row. SKIP=<n> leaves out the first n.
set -euo pipefail
export PATH="$HOME/.foundry/bin:$PATH"
TRACK=${1:?track}; ITEM=${2:-}; DAY=${DAY:-2026-12-21}
API=${API:-https://backend.telegraphprotocol.com}; NODE=${NODE:-https://devnode.telegraphprotocol.com}
ENTRIES=${ENTRIES:-$(cd "$(dirname "$0")/../docs/entries" && pwd)}
KEY=$(tr -d '[:space:]' < "${KEY_FILE:-$HOME/coa-wallet.key}"); ADDR=$(cast wallet address --private-key "$KEY")
stamp(){ date -u +%Y-%m-%dT%H:%M:%SZ; }
sign(){ cast wallet sign --private-key "$KEY" "$1"; }
echo "Signing wallet: $ADDR"

if [ "$TRACK" = LIST ]; then
  M=$(printf 'Telegraph Hackathon S2P2\nAction: list\nIssued: %s' "$(stamp)")
  python3 -c 'import json,sys; print(json.dumps({"message":sys.argv[1],"signature":sys.argv[2]}))' "$M" "$(sign "$M")" |
    curl -sS -X POST "$API/hackathon/signed/submissions/list" -H 'Content-Type: application/json' -d @-
  echo; exit 0
fi

: "${ACCOUNT:?Set ACCOUNT to the Anjoman account wallet}" "${EMAIL:?Set EMAIL to the contact email}"
ACCOUNT=$(echo "$ACCOUNT" | tr 'A-F' 'a-f')
[[ $ACCOUNT =~ ^0x[0-9a-f]{40}$ ]] || { echo "ACCOUNT is not a full wallet address."; exit 1; }
case "$TRACK $ITEM" in
  "MINER 6830"|"MINER 6893"|"MINER 7040"|"MINER 7044"|"MINER 7069"|"MINER 707"[0-4]) F=$ENTRIES/miner_$ITEM.json; ITEMS=$ITEM; EP=$API/hackathon/signed/submissions;;
  "EVAL coa") F=$ENTRIES/eval_coa.json; INTENT=CONTRACT_OBLIGATION_AUDIT; WANT=77;;
  "EVAL sla") F=$ENTRIES/eval_sla.json; INTENT=SLA_COMPLIANCE; WANT=30;;
  *) echo "Unknown entry: $TRACK $ITEM"; exit 1;;
esac
if [ "$TRACK" = EVAL ]; then
  [ -z "${EDIT_ID:-}" ] || { echo "Evaluation entries cannot be edited, only withdrawn."; exit 1; }
  EP=$API/hackathon/signed/eval-submissions
  ITEMS=$(curl -fsSL "$NODE/api/evalpool/submissions/mine?submitter=$ADDR&intent_id=$INTENT" | DAY=$DAY python3 -c '
import json, os, sys
for r in json.load(sys.stdin)["rows"]:
    if r["created_at"].startswith(os.environ["DAY"]) and r["status"] in ("admitted", "eligible"):
        h = r["row_hash"]; print(h if h.startswith("0x") else "0x" + h)')
  N=$(echo "$ITEMS" | grep -c . || true); echo "$N rows from $DAY for $INTENT (expected $WANT)"
  [ "$N" = "$WANT" ] || { echo "The row count is not what the entry says. Stopping."; exit 1; }
  if [ -n "${ONLY1:-}" ]; then ITEMS=$(echo "$ITEMS" | sed -n 1p); fi
  if [ -n "${SKIP:-}" ]; then ITEMS=$(echo "$ITEMS" | tail -n +$((SKIP + 1))); fi
fi

# Limits from the API docs: 4,000 characters an answer, 500 a link, 20,000 for details.
python3 - "$F" "${DRY:-}" <<'PY'
import json, re, sys
d = json.load(open(sys.argv[1])); print(json.dumps(d, indent=2, ensure_ascii=False)); bad = []
flat = {**d, **{"details." + k: v for k, v in d["details"].items()}}
for k, v in flat.items():
    if isinstance(v, str) and len(v) > (500 if k.endswith("Url") else 4000): bad.append(f"{k} is too long")
if len(json.dumps(d["details"])) > 20000: bad.append("details is too long")
todo = sorted(set(re.findall(r"\{\{(\w+)\}\}", json.dumps(d))))
if todo: print("Still to fill in:", ", ".join(todo))
if bad or (todo and not sys.argv[2]): sys.exit("Not ready to send. " + "; ".join(bad))
PY

ACT=submit; METHOD=POST
if [ -n "${EDIT_ID:-}" ]; then ACT=edit; METHOD=PATCH; EP=$EP/$EDIT_ID; fi
msg(){ printf 'Telegraph Hackathon S2P2\nAction: %s\nTrack: %s\nItem: %s\nAccount: %s\nIssued: %s' "$ACT" "$TRACK" "$1" "$ACCOUNT" "$(stamp)"; }
echo "--- first signed message ---"; msg "$(echo "$ITEMS" | sed -n 1p)"; echo
echo "$(echo "$ITEMS" | grep -c .) to send with $METHOD $EP"
if [ -z "${DRY:-}" ]; then read -rp "Type SUBMIT to send: " OK; [ "$OK" = SUBMIT ] || { echo "Cancelled. Nothing sent."; exit 0; }; fi
n=0
for I in $ITEMS; do
  M=$(msg "$I"); S=$(sign "$M"); n=$((n + 1))
  B=$(python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
d.update(contactName="SENSEI", contactEmail=sys.argv[2], discordUsername="defisensei7", message=sys.argv[3], signature=sys.argv[4])
print(json.dumps(d))' "$F" "$EMAIL" "$M" "$S")
  if [ -n "${DRY:-}" ]; then echo "[$n] $I signed, ${#B} bytes, not sent"; continue; fi
  R=$(printf '%s' "$B" | curl -sS -w ' HTTP%{http_code}' -X "$METHOD" "$EP" -H 'Content-Type: application/json' -d @-) || R="no answer"
  echo "[$n] $I: ${R:0:200} ${R: -7}"
  [[ $R =~ HTTP2[0-9][0-9]$ ]] || { echo "Stopped at entry $n. Fix it, then use SKIP to carry on."; exit 1; }
  sleep 2.5  # the API allows 30 a minute
done
unset KEY
