# Dataset evaluation guide

This directory defines the dataset contracts across the AREX evaluation suite
(scientific research, deep research, algorithmic programming, and machine
learning engineering).

List all registered tracks and datasets from the repository root:

```bash
python3 evaluate.py list
python3 evaluate.py download --list
```

`--dry-run` prints the exact subprocess command without requiring data, a model
key, or network calls. Missing data and credentials are setup errors, not zero
scores.

## Scientific research datasets (introduced in AREX-3)

| Dataset | Tasks & splits | Workspace & tools | Scoring protocol | Details |
| --- | --- | --- | --- | --- |
| [LABBench2](science/LABBench2/) | 2,540 tasks across 19 `tag/mode` splits (`dev31`, `test362`, `full2540`) | Multimodal literature & sequence workspace (`web_search`, `browse_url`, `Read`, isolated `python_execute`), max 60 turns | Official `HybridEvaluator`: programmatic PCR/cloning/sequence validators (`cloning/*`, `seqqa2/*`) + external LLM judge | [`data/science/LABBench2/`](science/LABBench2/), [`evaluation/labbench2/`](../evaluation/labbench2/) |
| [BioMysteryBench](science/BioMysteryBench/) | 90 end-to-end tasks (`73 Easy` + `17 Hard`) | Bioinformatics workspace (`web_search`, `browse_url`, Python/R/CLI `python_execute`, `read_skill`), single pass, max 120 steps | Binary rubric LLM judge on `Easy` (73), `Hard` (17), and `Full90` (90) | [`data/science/BioMysteryBench/`](science/BioMysteryBench/), [`evaluation/biomystery/`](../evaluation/biomystery/) |

```bash
python3 evaluate.py download labbench2
HF_TOKEN=... python3 evaluate.py download biomystery
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540
python3 evaluate.py biomystery all --num-workers 12 --save-path runs/biomystery
```

## Deep research datasets

For deep research benchmarks, the outer command is:

```bash
python3 evaluate.py DATASET --n N
```

Each dataset directory under `data/research/` is self-contained: `config.json`
names the fields and scorer, `prompt.py` contains the model-facing prompt and
tools, and `judge_local.py` / `judge_offical.py` contain judge adapters.

| Dataset | Loader | Input | Scoring protocol | Dataset files |
| --- | --- | --- | --- | --- |
| [BrowseComp](research/BrowseComp/) | `csv` | CSV encrypted question/answer rows | BrowseComp official judge after canary/decryption checks | `prompt.py, judge_local.py, judge_offical.py` |
| [DeepSearch-QA](research/DeepSearch-QA/) | `csv` | CSV question/answer rows | DeepSearchQA official Gemini-autorater style judge | `prompt.py, judge_local.py, judge_offical.py` |
| [GAIA-2023-validation-text-103](research/GAIA-2023-validation-text-103/) | `jsonl` | JSONL text-only GAIA rows | GAIA validation text rubric / WebAgent LLM judge | `prompt.py, judge_local.py, judge_offical.py` |
| [HLE](research/HLE/) | `jsonl` | JSONL text-only HLE rows (image rows excluded) | HLE judge adapter | `prompt.py, judge_local.py, judge_offical.py` |

The default data root is `data/files/`. The catalog in [catalog.json](catalog.json)
owns the four deep-research download recipes:

```bash
python3 evaluate.py download BrowseComp
python3 evaluate.py download DeepSearch-QA
python3 evaluate.py download HLE
python3 evaluate.py download GAIA-2023-validation-text-103
```

## Coding & ML engineering tracks (introduced in AREX-2)

- [Frontier-CS algorithmic](algorithmic/README.md): C++17 submissions are sent to the checker for every test case (`python3 evaluate.py download algorithmic && python3 evaluate.py algorithmic 1 path/to/solution.cpp --backend docker`). The result is the checker score (`scoreRatio`, with `scoreRatioUnbounded` retained).
- MLE-bench Lite: `python3 evaluate.py mle COMPETITION`; the host grader in `scripts/mle/grade.sh` supplies the final competition score and medal status.

The evaluator implementations live in `evaluation/` and are kept separate from
these dataset contracts so changing a runner does not obscure how a benchmark is
scored.
