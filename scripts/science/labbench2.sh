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
cli_has_panel=0
cli_has_save=0
args=("$@")
for ((i=0; i<${#args[@]}; i++)); do
    case "${args[$i]}" in
        --panel)
            cli_has_panel=1
            if (( i + 1 < ${#args[@]} )); then panel="${args[$((i+1))]}"; fi
            ;;
        --panel=*)
            cli_has_panel=1
            panel="${args[$i]#--panel=}"
            ;;
        --save-path|--save-path=*|--output|--output=*)
            cli_has_save=1
            ;;
    esac
done
save_path="${SAVE_PATH:-${OUTPUT_DIR:-runs/labbench2/${panel}}}"

command=(python3 "$AREX_REPO_ROOT/evaluate.py" labbench2 "$mode")
if [[ "$mode" != "check-tools" ]]; then
    if (( ! cli_has_panel )); then command+=(--panel "$panel"); fi
    command+=(--parallel "$parallel")
    if (( ! cli_has_save )); then command+=(--save-path "$save_path"); fi
fi
command+=("$@")

(cd "$AREX_REPO_ROOT" && "${command[@]}")
