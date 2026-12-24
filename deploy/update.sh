#!/usr/bin/env bash
# Point a Miner at the YAML of a newer commit. The node then checks it again. No new bond.
# A live Miner goes offline until that check passes, so use this on a rejected one.
# Cloud Shell: bash update.sh <commit> <id> <yaml> <intent>          free dry run
#              bash update.sh <commit> <id> <yaml> <intent> --send   the real update (Sepolia gas only)
# Example:     bash update.sh abc1234 7069 returns.yaml RETURN_POLICY_VERIFY_GENERAL
# Uses the testnet key in ~/coa-wallet.key and never prints it.
set -euo pipefail
export PATH="$HOME/.foundry/bin:$PATH"
REF="${1:?commit needed}"; ID="${2:?Miner id needed}"; FILE="${3:?yaml file needed}"; INTENT="${4:?intent needed}"; SEND="${5:-}"; MIN_PRICE=10000
DIAMOND=0x72a70e949362670Bf8bceAd24eFC5b8f950aa08b; RPC=https://ethereum-sepolia-rpc.publicnode.com
INTENTS="[\"$INTENT\"]"
YAML_URL="https://raw.githubusercontent.com/defisensei-maxxing/telegraph-contract-triggers/$REF/miner/$FILE"
TMP=$(mktemp); curl -fsSL "$YAML_URL" -o "$TMP"; YAML_HASH="0x$(sha256sum "$TMP" | cut -d' ' -f1)"; rm -f "$TMP"
echo "yaml $YAML_HASH"
KEY=$(tr -d '[:space:]' < "$HOME/coa-wallet.key"); ADDR=$(cast wallet address --private-key "$KEY")
SIG="updateMiner(uint256,string,bytes32,address,uint256,string[])"
cast call $DIAMOND "$SIG" $ID "$YAML_URL" "$YAML_HASH" "$ADDR" $MIN_PRICE "$INTENTS" --from "$ADDR" --rpc-url $RPC >/dev/null && echo "dry run ok"
[ "$SEND" = "--send" ] || exit 0
cast send $DIAMOND "$SIG" $ID "$YAML_URL" "$YAML_HASH" "$ADDR" $MIN_PRICE "$INTENTS" --rpc-url $RPC --private-key "$KEY" | grep -E "^(status|transactionHash)"
echo "UPDATED $ID"
