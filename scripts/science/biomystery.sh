#!/usr/bin/env bash
# Checkout-level launcher for BioMysteryBench (Full 90: 73 Easy + 17 Hard).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AREX_REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

mode="all"
if [[ $# -gt 0 ]]; then
    case "$1" in
        setup-env)
            shift
            exec bash "$AREX_REPO_ROOT/evaluation/biomystery/setup_agent_env.sh" "$@"
            ;;
        all|infer|easy|hard|judge|check-tools)
            mode="$1"
            shift
            ;;
    esac
fi

num_workers="${NUM_WORKERS:-12}"
save_path="${SAVE_PATH:-${OUTPUT_ROOT:-runs/biomystery}}"

command=(python3 "$AREX_REPO_ROOT/evaluate.py" biomystery "$mode")
if [[ "$mode" != "check-tools" ]]; then
    command+=(--num-workers "$num_workers" --save-path "$save_path")
fi
command+=("$@")

(cd "$AREX_REPO_ROOT" && "${command[@]}")
