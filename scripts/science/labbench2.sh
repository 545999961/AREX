#!/usr/bin/env bash
# Checkout-level launcher for LABBench2 (dev31 / test362 / full2540).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AREX_REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

mode="eval"
if [[ $# -gt 0 ]]; then
    case "$1" in
        eval|check-tools|rescore|summarize)
            mode="$1"
            shift
            ;;
    esac
fi

panel="${PANEL:-test362}"
parallel="${PARALLEL:-8}"
save_path="${SAVE_PATH:-${OUTPUT_DIR:-runs/labbench2/${panel}}}"

command=(python3 "$AREX_REPO_ROOT/evaluate.py" labbench2 "$mode")
if [[ "$mode" != "check-tools" ]]; then
    command+=(--panel "$panel" --parallel "$parallel" --save-path "$save_path")
fi
command+=("$@")

(cd "$AREX_REPO_ROOT" && "${command[@]}")
