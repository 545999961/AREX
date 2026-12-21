# Configuration

The repository wrapper keeps common options uniform across tracks while leaving
track-specific flags accessible via `--extra` (or each track's standalone CLI).

## Common commands

```text
# Deep research datasets (BrowseComp, DeepSearch-QA, GAIA-2023-validation-text-103, HLE)
python3 evaluate.py DATASET [DATASET ...]
  --n / --num-tasks N       number of rows
  --start-index I           zero-based first row (default 0)
  --mode direct|refine_summary|return
  --model NAME              provider model identifier
  --api-key-env ENV_NAME    environment variable containing the key
  --base-url URL            OpenAI-compatible model endpoint
  --data-path PATH          override one selected dataset's input
  --data-root PATH          prepared data root (default: ./data/files)
  --save-path PATH          result root (default: runs/<timestamp>)
  --concurrency N           maximum concurrent cases (profile default: 1; otherwise 4)
  --profile auto|default|research
  --extra FLAG              evaluator-specific flag; repeat it

# Scientific research benchmarks (LABBench2 & BioMysteryBench)
python3 evaluate.py labbench2 [eval|check-tools|rescore|summarize]
  --panel dev31|test362|full2540
  --combo TAG/MODE          restrict to specific split(s), repeatable
  --parallel N              concurrent tasks (default: 8)
  --max-turns N             turn budget per task (default: 60)
  --model NAME --base-url URL --api-key-env ENV_NAME
  --judge-model NAME --judge-base-url URL --judge-api-key-env ENV_NAME
  --save-path PATH          output directory (default: runs/labbench2/<panel>)
  --resume                  skip completed combo reports

python3 evaluate.py biomystery [all|infer|easy|hard|judge|check-tools]
  --num-workers N           shared worker pool across Easy & Hard (default: 12)
  --max-steps N             step budget per task (default: 120)
  --model NAME --base-url URL --api-key-env ENV_NAME
  --judge-model NAME --judge-base-url URL --judge-api-key-env ENV_NAME
  --data-root PATH          BioMysteryBench data directory
  --save-path PATH          output directory (default: runs/biomystery)
```

`--api-key-env` and `--judge-api-key-env` take environment variable names, never
raw secrets. The adapter copies those variables into the evaluator's private
environment and strips them from tool-execution sandboxes (`python_execute`).

Use `--dry-run` on any track to inspect the exact subprocess command without
calling a model, search service, page reader, judge, or Docker.

## Environment variables

| Variable | Used by | Required |
| --- | --- | --- |
| `MODEL_API_KEY` (or `--api-key-env`; `OPENAI_API_KEY` also accepted for science tracks) | model SDK | real research & science runs |
| `AREX_MODEL_NAME` (or `MODEL_NAME` in standalone science scripts) | default model | real research & science runs |
| `AREX_BASE_URL` (or `OPENAI_BASE_URL` in standalone science scripts) | default model endpoint | when using a custom endpoint |
| `AREX_TOKENIZER_PATH` | local token counting | unified deep-research datasets |
| `JUDGE_API_KEY` (or `--judge-api-key-env`) | external judge SDK | deep research, BioMysteryBench, LABBench2 |
| `AREX_JUDGE_MODEL` / `AREX_JUDGE_BASE_URL` (or `JUDGE_MODEL` / `JUDGE_BASE_URL`) | external judge endpoint | deep research, BioMysteryBench, LABBench2 |
| `SERPER_API_KEY` | `search`, `google_scholar`, `web_search` | deep research & science tools |
| `JINA_API_KEY` | `visit`, `browse_url` | Jina Reader page extraction |
| `HF_TOKEN` | Hugging Face downloader | HLE, GAIA, and BioMysteryBench preparation |
| `BMB_DATA_ROOT`, `BMB_AGENT_ENV_PREFIX`, `SCIAGENT_SKILLS_DIR` | BioMysteryBench | optional path overrides |
| `LABBENCH2_CACHE_DIR`, `LABBENCH_TOOL_SANDBOX_BACKEND` | LABBench2 | optional cache / sandbox (`auto`/`bwrap`/`subprocess`) |
| `MLE_BENCH` | MLE-bench Lite | MLE prepare/run/grade |

Optional endpoint variables are `SERPER_API_URL`, `SERPER_SCHOLAR_API_URL`, and
`JINA_API_URL` for deep research, and `SERPER_BASE_URL` / `JINA_BASE_URL` for
scientific benchmarks. Keep real values in the local ignored `.env` or a secret manager.

## Data paths

| Benchmark | Default prepared input / cache |
| --- | --- |
| LABBench2 | `~/.cache/labbench2` (`LABBENCH2_CACHE_DIR`, prefetched from `EdisonScientific/labbench2` + `gs://labbench2-data-public`) |
| BioMysteryBench | `data/files/BioMysteryBench/` (`BMB_DATA_ROOT`, downloaded from gated `Anthropic/BioMysteryBench-full`) |
| BrowseComp | `data/files/BrowseComp/browse_comp_test_set.csv` |
| DeepSearch-QA | `data/files/DeepSearch-QA/DSQA-full.csv` |
| HLE | `data/files/HLE/text_items.jsonl` |
| GAIA-2023-validation-text-103 | `data/files/GAIA-2023-validation-text-103/standardized_data.jsonl` |
| Frontier-CS | `data/algorithmic/problems/` |

Inspect data readiness across tracks with `python3 evaluate.py download --list`.

## Scientific research protocols (AREX-3)

| Setting | LABBench2 | BioMysteryBench |
| --- | --- | --- |
| Tasks | 2,540 tasks across 19 `tag/mode` splits (`dev31` / `test362` / `full2540`) | 90 tasks (`73 Easy` + `17 Hard`, single trajectory per task) |
| Max turns / steps | 60 turns (`max_web_searches=35`) | 120 steps (`max_passes=1`) |
| Max completion tokens | 32,768 | 32,768 |
| Sampling | `temperature=0.6`, `top_p=0.95`, `top_k=20`, `presence_penalty=0.3` | `temperature=0.2`, `top_p=0.95`, `presence_penalty=0.25` |
| Execution sandbox | Stateful Python sandbox (`bwrap` OS network isolation when available, or Python socket-blocked `subprocess` fallback) + high-DPI PDF/crop visual `Read` | Isolated Conda bioinformatics env (Python 3.11 + R 4.3/Bioconductor + CLI tools) + `SciAgent-Skills` |
| Evaluator | `HybridEvaluator` (programmatic validators on `cloning/*` & `seqqa2/*`; LLM judge on remaining 13 splits) | Binary (`0`/`1`) rubric LLM judge (`LiveJudge` + final `Full90` summary) |

See [`evaluation/labbench2/README.md`](../../evaluation/labbench2/README.md) and
[`evaluation/biomystery/README.md`](../../evaluation/biomystery/README.md) for
complete standalone options.

## Shared deep-research profile

The default `--profile auto` applies shared evaluation settings to BrowseComp,
GAIA-2023-validation-text-103, HLE, and DeepSearch-QA. Use `--profile research`
to select this configuration explicitly. It uses one concurrent case, ten outer
rounds, 300 calls per round, a 1,500-call total cap, confidence-tiered review,
shared thinking/sampling/token/retry settings, and an external judge. Supply the
judge explicitly with `--judge-model`, `--judge-base-url`, and
`--judge-api-key-env`; use `--profile default` to opt out.

| Setting | Default |
| --- | --- |
| Concurrent cases / outer rounds | 1 / at most 10 |
| Model-call budget per round / per case | 300 / 1,500, including confidence review |
| Confidence thresholds | accept ≥ 95; middle tier ≥ 90 |
| Thinking / preserve thinking / summary thinking | enabled |
| Temperature / top-p / top-k / min-p | 1.0 / 0.95 / 20 / 0.0 |
| Presence / repetition penalty | 1.5 / 1.0 |
| Context / response / review tokens | 240,000 / 16,384 / 4,096 |
| Tool-call regeneration / logical-call attempts / request attempts | 20 / 5 / 10 |
| Whole-case attempts / timeout | 1 / 86,400 seconds |
| Context refresh trigger / maximum updates | 128,000 tokens / 24 (unified backend) |

## Advanced options and reruns

Pass underlying flags with repeated `--extra` arguments, for example:

```bash
python3 evaluate.py HLE --n 20 \
  --extra=--hle-max-completion-tokens=32768 \
  --extra=--case_timeout_seconds=43200
```

Set a unique `--save-path` for each model, mode, and task range.
