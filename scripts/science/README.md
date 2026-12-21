# Scientific benchmark runners

These wrappers expose the **LABBench2** and **BioMysteryBench** evaluation
lifecycles at the checkout level while delegating execution to
`evaluate.py` (`evaluation/labbench2/` and `evaluation/biomystery/`).

| Script | Purpose |
| --- | --- |
| `scripts/science/labbench2.sh [eval\|check-tools\|rescore\|summarize]` | Run LABBench2 (`dev31` / `test362` / `full2540`), verify tools, or rescore reports |
| `scripts/science/biomystery.sh [all\|infer\|judge\|easy\|hard\|check-tools\|setup-env]` | Build the bioinformatics agent environment, verify tools, or run BioMysteryBench (Full 90) |

## Shared environment variables

Both wrappers read either the repository-wide `AREX_*` variables (from
`scripts/configs/model.env.example`) or the direct `MODEL_NAME` /
`OPENAI_BASE_URL` / `JUDGE_*` variables:

| Variable | Default | Meaning |
| --- | --- | --- |
| `AREX_MODEL_NAME` / `MODEL_NAME` | required for real runs | Evaluated model identifier |
| `AREX_BASE_URL` / `OPENAI_BASE_URL` | `http://127.0.0.1:8000/v1` | OpenAI-compatible inference endpoint |
| `AREX_API_KEY_ENV` | `MODEL_API_KEY` | Environment variable holding the model key (falls back to `OPENAI_API_KEY`) |
| `AREX_JUDGE_MODEL` / `JUDGE_MODEL` | `gpt-4.1` | External LLM judge model |
| `AREX_JUDGE_BASE_URL` / `JUDGE_BASE_URL` | `https://api.openai.com/v1` | External LLM judge endpoint |
| `AREX_JUDGE_API_KEY_ENV` | `JUDGE_API_KEY` | Environment variable holding the judge key |
| `SERPER_API_KEY` | required | Serper Google Search API key |
| `JINA_API_KEY` | recommended | Jina Reader API key |
| `HF_TOKEN` | required for BioMysteryBench download | Hugging Face read token |

Track-specific variables:
- **LABBench2**: `PANEL` (`dev31` / `test362` / `full2540`, default `test362`), `PARALLEL` (default `8`), `SAVE_PATH` (default `runs/labbench2/<panel>`), `LABBENCH2_CACHE_DIR` (`~/.cache/labbench2`), `LABBENCH_TOOL_SANDBOX_BACKEND` (`auto`).
- **BioMysteryBench**: `NUM_WORKERS` (default `12`), `SAVE_PATH` (default `runs/biomystery`), `BMB_DATA_ROOT` (`data/files/BioMysteryBench`), `BMB_AGENT_ENV_PREFIX` (`evaluation/biomystery/env_agent`), `SCIAGENT_SKILLS_DIR` (`evaluation/biomystery/skills`).

## Examples

```bash
# Dry-run inspection without credentials
scripts/science/labbench2.sh --dry-run
scripts/science/biomystery.sh all --dry-run

# LABBench2: prefetch, smoke test on dev31, then full2540
python3 evaluate.py download labbench2
scripts/science/labbench2.sh check-tools
PANEL=dev31 PARALLEL=8 scripts/science/labbench2.sh
PANEL=full2540 PARALLEL=16 scripts/science/labbench2.sh

# BioMysteryBench: build bioinformatics environment, download gated data, and run Full 90
scripts/science/biomystery.sh setup-env
HF_TOKEN=... python3 evaluate.py download biomystery
scripts/science/biomystery.sh check-tools
NUM_WORKERS=12 scripts/science/biomystery.sh all
```
