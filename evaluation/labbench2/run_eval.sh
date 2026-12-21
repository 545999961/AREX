#!/usr/bin/env bash
# Model-agnostic evaluation launcher for LABBench2 (dev31 / test362 / full2540).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Optional .env file loading (checks current dir, labbench2/, or parent evaluation/)
for env_candidate in "${ENV_FILE:-}" "./.env" "${HERE}/.env" "${HERE}/../.env"; do
  if [[ -n "${env_candidate}" && -f "${env_candidate}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${env_candidate}"
    set +a
    break
  fi
done

MODE="eval"
if [[ $# -gt 0 ]]; then
  case "$1" in
    eval|check-tools|rescore|summarize)
      MODE="$1"
      shift
      ;;
  esac
fi

PYTHON_BIN="${PYTHON_BIN:-python3}"

PANEL="${PANEL:-test362}"
PARALLEL="${PARALLEL:-8}"
OUTPUT_DIR="${OUTPUT_DIR:-${HERE}/results/${PANEL}}"

# Evaluated model endpoint (OpenAI-compatible Chat Completions + tool_calls)
MODEL_NAME="${MODEL_NAME:-}"
OPENAI_BASE_URL="${OPENAI_BASE_URL:-http://127.0.0.1:8000/v1}"
OPENAI_API_KEY="${OPENAI_API_KEY:-EMPTY}"

# Judge configuration (OpenAI-compatible or native provider:model spec)
JUDGE_MODEL="${JUDGE_MODEL:-gpt-4.1}"
JUDGE_BASE_URL="${JUDGE_BASE_URL:-https://api.openai.com/v1}"
JUDGE_API_KEY="${JUDGE_API_KEY:-}"

# Web tools: Serper Google Search API + Jina Reader API
SERPER_API_KEY="${SERPER_API_KEY:-}"
JINA_API_KEY="${JINA_API_KEY:-}"

# Dataset & sandbox defaults
export LABBENCH2_DATASET="${LABBENCH2_DATASET:-EdisonScientific/labbench2}"
export LABBENCH2_CACHE_DIR="${LABBENCH2_CACHE_DIR:-${HOME}/.cache/labbench2}"
export LABBENCH_WEB_BACKEND="${LABBENCH_WEB_BACKEND:-serper_jina}"
export LABBENCH_TOOL_SANDBOX_BACKEND="${LABBENCH_TOOL_SANDBOX_BACKEND:-auto}"

# Standard 1207-refine protocol parameters
export LABBENCH_TOOL_MAX_TURNS="${LABBENCH_TOOL_MAX_TURNS:-60}"
export LABBENCH_MAX_WEB_SEARCHES="${LABBENCH_MAX_WEB_SEARCHES:-35}"
export LABBENCH_MAX_TOKENS="${LABBENCH_MAX_TOKENS:-32768}"
export LABBENCH_TEMPERATURE="${LABBENCH_TEMPERATURE:-0.6}"
export LABBENCH_TOP_P="${LABBENCH_TOP_P:-0.95}"
export LABBENCH_TOP_K="${LABBENCH_TOP_K:-20}"
export LABBENCH_PRESENCE_PENALTY="${LABBENCH_PRESENCE_PENALTY:-0.3}"
export LABBENCH_PDF_DPI="${LABBENCH_PDF_DPI:-150}"
export LABBENCH_TOOL_TIMEOUT="${LABBENCH_TOOL_TIMEOUT:-240}"

export MODEL_NAME OPENAI_BASE_URL OPENAI_API_KEY
export JUDGE_MODEL JUDGE_BASE_URL JUDGE_API_KEY
export SERPER_API_KEY JINA_API_KEY

if [[ "${MODE}" == "check-tools" ]]; then
  exec "${PYTHON_BIN}" -u "${HERE}/evaluate_labbench2.py" check-tools "$@"
fi

exec "${PYTHON_BIN}" -u "${HERE}/evaluate_labbench2.py" "${MODE}" \
  --panel "${PANEL}" \
  --parallel "${PARALLEL}" \
  --output "${OUTPUT_DIR}" \
  --model "${MODEL_NAME}" \
  --base-url "${OPENAI_BASE_URL}" \
  --api-key "${OPENAI_API_KEY}" \
  --judge-model "${JUDGE_MODEL}" \
  --judge-base-url "${JUDGE_BASE_URL}" \
  --judge-api-key "${JUDGE_API_KEY}" \
  "$@"
