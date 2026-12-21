#!/usr/bin/env bash
# Single-run model-agnostic evaluation launcher for BioMysteryBench (Full 90: 73 Easy + 17 Hard).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Optional .env file loading (checks current dir, biomystery/, or parent evaluation/)
for env_candidate in "${ENV_FILE:-}" "./.env" "${HERE}/.env" "${HERE}/../.env"; do
  if [[ -n "${env_candidate}" && -f "${env_candidate}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${env_candidate}"
    set +a
    break
  fi
done

MODE="${1:-all}"
if [[ $# -gt 0 ]]; then
  shift
fi

PYTHON_BIN="${PYTHON_BIN:-python3}"

# Required for actual evaluation runs (not required for --dry-run or check-tools)
MODEL_NAME="${MODEL_NAME:-}"
OPENAI_BASE_URL="${OPENAI_BASE_URL:-http://127.0.0.1:8000/v1}"
OPENAI_API_KEY="${OPENAI_API_KEY:-EMPTY}"

# Judge configuration (any OpenAI-compatible judge endpoint)
JUDGE_MODEL="${JUDGE_MODEL:-gpt-4.1}"
JUDGE_BASE_URL="${JUDGE_BASE_URL:-https://api.openai.com/v1}"
JUDGE_WORKERS="${JUDGE_WORKERS:-4}"
JUDGE_TEMPERATURE="${JUDGE_TEMPERATURE:-0.0}"

# Web tools: Serper Search API + Jina Reader API
SERPER_API_KEY="${SERPER_API_KEY:-}"
JINA_API_KEY="${JINA_API_KEY:-}"

# Dataset & runtime directories
export BMB_DATA_ROOT="${BMB_DATA_ROOT:-${HERE}/data}"
export BMB_AGENT_ENV_PREFIX="${BMB_AGENT_ENV_PREFIX:-${HERE}/env_agent}"
export SCIAGENT_SKILLS_DIR="${SCIAGENT_SKILLS_DIR:-${HERE}/skills}"

# Protocol parameters (1202-refine standard single-trajectory settings)
OUTPUT_ROOT="${OUTPUT_ROOT:-${HERE}/results}"
NUM_WORKERS="${NUM_WORKERS:-12}"
MAX_STEPS="${MAX_STEPS:-120}"
MAX_COMPLETION_TOKENS="${MAX_COMPLETION_TOKENS:-32768}"
TEMPERATURE="${TEMPERATURE:-0.2}"

export BMB_MAX_REQUEST_CHARS="${BMB_MAX_REQUEST_CHARS:-260000}"
export BMB_COMPACTED_EVIDENCE_CHARS="${BMB_COMPACTED_EVIDENCE_CHARS:-100000}"
export BMB_COMPACTED_MAX_TOKENS="${BMB_COMPACTED_MAX_TOKENS:-16384}"
export BMB_TOP_P="${BMB_TOP_P:-0.95}"
export BMB_PRESENCE_PENALTY="${BMB_PRESENCE_PENALTY:-0.25}"
export BMB_TOOL_TIMEOUT="${BMB_TOOL_TIMEOUT:-900}"

export MODEL_NAME OPENAI_BASE_URL OPENAI_API_KEY
export JUDGE_MODEL JUDGE_BASE_URL JUDGE_WORKERS JUDGE_TEMPERATURE
export SERPER_API_KEY JINA_API_KEY

exec "${PYTHON_BIN}" -u "${HERE}/evaluate_biomystery.py" "${MODE}" \
  --model "${MODEL_NAME}" \
  --base-url "${OPENAI_BASE_URL}" \
  --output-root "${OUTPUT_ROOT}" \
  --num-workers "${NUM_WORKERS}" \
  --max-steps "${MAX_STEPS}" \
  --max-completion-tokens "${MAX_COMPLETION_TOKENS}" \
  --temperature "${TEMPERATURE}" \
  --judge-model "${JUDGE_MODEL}" \
  --judge-base-url "${JUDGE_BASE_URL}" \
  --judge-workers "${JUDGE_WORKERS}" \
  --judge-temperature "${JUDGE_TEMPERATURE}" \
  "$@"
