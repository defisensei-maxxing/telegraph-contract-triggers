#!/usr/bin/env bash
# Register one of the Miners in miner/*.yaml on Telegraph testnet (Ethereum Sepolia).
# Cloud Shell: bash register.sh <commit>          checks and a free dry run
#              bash register.sh <commit> --send   the real registration
# Uses the testnet key in ~/coa-wallet.key and never prints it.
set -euo pipefail
export PATH="$HOME/.foundry/bin:$PATH"
REF="${1:?commit needed}"; SEND="${2:-}"; FILE="${3:-miner.yaml}"  # cost.yaml is the disruption-cost Miner; for its dry run pass "" as the second argument
DIAMOND=0x72a70e949362670Bf8bceAd24eFC5b8f950aa08b; USDC=0xcc194e1a843B658526D0D5C431f670028582Ae17
RPC=https://ethereum-sepolia-rpc.publicnode.com; HOST=https://34-153-169-35.sslip.io; MIN_PRICE=10000
# file: Intent, route, a test question and what the public answer must contain
case "$FILE" in
  invoice.yaml)  INTENT=INVOICE_LEDGER_RECONCILE_GENERAL ;;
  returns.yaml)  INTENT=RETURN_POLICY_VERIFY_GENERAL;   ROUTE=return-policy;   ASK='Return within 30 days of purchase. Bought 2 March 2026, returned 2 April 2026.'; WANT='Not returnable' ;;
  delivery.yaml) INTENT=DELIVERY_WINDOW_VERIFY_GENERAL; ROUTE=delivery-window; ASK='Delivery within 3 business days. Dispatched Friday 4 December 2026, delivered 10 December 2026.'; WANT='"verdict": "Late"' ;;
  fare.yaml)     INTENT=FARE_RULE_VERIFY_GENERAL;       ROUTE=fare-rules;      ASK='Change fee EUR 50 plus fare difference. My ticket cost EUR 180. The new flight costs EUR 210. Total?'; WANT='EUR 80 in all' ;;
  uptime.yaml)   INTENT=SERVER_UPTIME_MONITOR_GENERAL;  ROUTE=server-uptime;   ASK='Is https://github.com up?'; WANT='"is_up": true' ;;
  email.yaml)    INTENT=EMAIL_SECURITY_GENERAL;         ROUTE=email-security;  ASK='TXT lookup for google.com'; WANT='"lookup_ok": true' ;;
  cve.yaml)      INTENT=CVE_LOOKUP_CVSS;                ROUTE=cve-lookup;      ASK='What is the CVSS v3 base score of CVE-2021-44228?'; WANT='"cvss_score": 10' ;;
  miner.yaml|cost.yaml) INTENT=CONTRACT_OBLIGATION_AUDIT_GENERAL ;;
  *) echo "STOP: unknown file $FILE"; exit 1 ;;
esac
INTENTS="[\"$INTENT\"]"
YAML_URL="https://raw.githubusercontent.com/defisensei-maxxing/telegraph-contract-triggers/$REF/miner/$FILE"
TMP=$(mktemp); curl -fsSL "$YAML_URL" -o "$TMP"; YAML_HASH="0x$(sha256sum "$TMP" | cut -d' ' -f1)"; rm -f "$TMP"
echo "yaml $YAML_HASH"
curl -fsS -m 20 "$HOST/contract-triggers" -H 'Content-Type: application/json' -d '{"contract":"The customer earns a 2% credit for each 0.1% below 99.9%. Fee USD 10,000 per month. Uptime was 99.6% in May 2026. Credit?"}' | grep -q 'USD 600' && echo "public endpoint ok"
[ "$FILE" != cost.yaml ] || curl -fsS -m 20 "$HOST/disruption-cost" -H 'Content-Type: application/json' -d '{"question":"The carrier pays delay damages of AUD 2,000 per day, capped at AUD 12,000. What would a 7 day delay cost?"}' | grep -q 'AUD 12,000 owed' && echo "disruption-cost ok"
[ "$FILE" != invoice.yaml ] || curl -fsS -m 20 "$HOST/invoice-match" -H 'Content-Type: application/json' -d '{"ledger":"PO: 10 pens at $2. Invoice: 12 pens at $2. Receipt: 10 pens."}' | grep -q 'Not reconciled' && echo "invoice-match ok"
if [ -n "${ROUTE:-}" ]; then curl -fsS -m 30 "$HOST/$ROUTE" -G --data-urlencode "question=$ASK" | grep -qF "$WANT" && echo "$ROUTE ok"; fi
echo "canonical intent: $(cast call $DIAMOND 'isCanonicalIntent(string)(bool)' $INTENT --rpc-url $RPC)"
KEY=$(tr -d '[:space:]' < "$HOME/coa-wallet.key"); ADDR=$(cast wallet address --private-key "$KEY"); echo "wallet $ADDR"
NEED=$(cast call $DIAMOND "quoteMinerBond(uint256)(uint256,uint256)" 1 --rpc-url $RPC | sed -n 2p | awk '{print $1}')
BAL=$(cast call $USDC "balanceOf(address)(uint256)" "$ADDR" --rpc-url $RPC | awk '{print $1}')
ALLOW=$(cast call $USDC "allowance(address,address)(uint256)" "$ADDR" $DIAMOND --rpc-url $RPC | awk '{print $1}')
echo "bond $NEED  test USDC $BAL  allowance $ALLOW (6 decimals)  Sepolia ETH $(cast balance "$ADDR" --rpc-url $RPC --ether)"
[ "$NEED" -le 1500000 ] || { echo "STOP: bond is higher than expected"; exit 1; }
[ "$BAL" -ge "$NEED" ] || { echo "STOP: not enough test USDC"; exit 1; }
if [ "$ALLOW" -lt "$NEED" ]; then
  [ "$SEND" = "--send" ] || { echo "Allowance is needed before the dry run; --send sets it."; exit 0; }
  cast send $USDC "approve(address,uint256)" $DIAMOND "$NEED" --rpc-url $RPC --private-key "$KEY" | grep -E "^status"; sleep 15
fi
SIG="registerMiner(string,bytes32,address,uint256,string[])"
ID=$(cast call $DIAMOND "$SIG(uint256)" "$YAML_URL" "$YAML_HASH" "$ADDR" $MIN_PRICE "$INTENTS" --from "$ADDR" --rpc-url $RPC)
echo "dry run ok, expected id $ID"
[ "$SEND" = "--send" ] || exit 0
cast send $DIAMOND "$SIG" "$YAML_URL" "$YAML_HASH" "$ADDR" $MIN_PRICE "$INTENTS" --rpc-url $RPC --private-key "$KEY" | grep -E "^(status|transactionHash)"
echo "REGISTERED $ID"
