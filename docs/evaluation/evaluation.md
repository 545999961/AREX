# Evaluation and scoring

Select a track or dataset at the repository root and let `evaluate.py` dispatch
to the bundled evaluator:

```bash
python3 evaluate.py list
python3 evaluate.py doctor
python3 evaluate.py labbench2 --panel dev31 --dry-run
python3 evaluate.py biomystery all --dry-run
python3 evaluate.py BrowseComp --n 1 --dry-run
```

## Scientific research benchmarks (AREX-3)

### LABBench2 (2,540 tasks across 19 `tag/mode` splits)

1. Install dependencies and optionally prefetch the Hugging Face dataset and public GCS attachments:
   ```bash
   pip install -e '.[labbench2]'
   python3 evaluate.py download labbench2
   python3 evaluate.py labbench2 check-tools
   ```
2. Run a smoke test on `dev31` (31 tasks) or the full `full2540` evaluation (2,540 tasks):
   ```bash
   python3 evaluate.py labbench2 --panel dev31 --parallel 8 --save-path runs/labbench2/dev31
   python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540
   ```
3. Scoring uses the official `HybridEvaluator`: deterministic sequence and PCR/cloning validators for `cloning/*` and `seqqa2/*` (6 combinations), and an external LLM judge for the remaining 13 literature, patent, database, figure, and table combinations. Check `RESULT_VALIDATION.json`, `summary.json`, and `summary.md`; uncompleted cases count as `0` in `accuracy_lower_bound`.

### BioMysteryBench (90 tasks: 73 Easy + 17 Hard)

1. Install controller dependencies, build the isolated bioinformatics `agent` Conda environment (`samtools`, `bcftools`, `bedtools`, `bwa`, `bowtie2`, `blast`, `biopython`, `pysam`, `R 4.3`/Bioconductor) + `SciAgent-Skills`, and download the gated dataset after accepting terms at [`Anthropic/BioMysteryBench-full`](https://huggingface.co/datasets/Anthropic/BioMysteryBench-full):
   ```bash
   pip install -e '.[biomystery]'
   bash evaluation/biomystery/setup_agent_env.sh
   HF_TOKEN=... python3 evaluate.py download biomystery
   python3 evaluate.py biomystery check-tools
   ```
2. Run the single-pass 90-task evaluation (`max_passes=1`, `max_steps=120`) with live and final rubric judging:
   ```bash
   python3 evaluate.py biomystery all --num-workers 12 --save-path runs/biomystery
   ```
3. Inspect `judge_all.json` and `SUMMARY_ALL.md` under `<save-path>/<model>-<hash>/` for `Easy` (73), `Hard` (17), and `Full90` (`accuracy_full_lb_pct`, denominator 90) accuracy.

## Deep research datasets

Every case writes a `result.json`. Read `status`, `official_scorer`,
`judge_raw`, and error fields before aggregating `score_result.score` (or
`score_result.metrics.f1_score` × 100 for DeepSearch-QA F1).
Missing credentials or missing data are configuration errors and should not be
counted as model failures.

| Dataset | Input and scorer |
| --- | --- |
| BrowseComp | Encrypted CSV; BrowseComp official judge (`score_result.score`, %) |
| DeepSearch-QA | CSV; official Gemini-autorater style scorer (`score_result.metrics.f1_score` on 0–1 scale, reported as % F1 in papers) |
| HLE | Text-only HLE JSONL; HLE judge, with `metrics.full_credit` |
| GAIA-2023-validation-text-103 | Text-only GAIA JSONL; WebAgent-style text judge |

Prepare and evaluate:

```bash
python3 evaluate.py download BrowseComp DeepSearch-QA HLE GAIA-2023-validation-text-103
python3 evaluate.py BrowseComp --n 10 --save-path runs/browsecomp-10
```

## Frontier-CS algorithmic

Download the public problem archive and evaluate a C++17 solution:

```bash
python3 evaluate.py download algorithmic
python3 evaluate.py algorithmic 1 path/to/solution.cpp --backend docker
```

The checker reports case scores such as `scoreRatio` and
`scoreRatioUnbounded`. Keep the complete checker and Docker log with the
result.

## MLE-bench Lite

Prepare and run one competition, then use the host grader:

```bash
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification --prepare
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification
MLE_BENCH=$HOME/mle-bench \
  bash scripts/mle/grade.sh evaluation/mle/runs/<run-dir> leaf-classification
```

Use `score`, `valid_submission`, and medal/threshold fields from
`grade.log` as the final metric.

## Reproducibility

Record the Git commit, model, base URL, task range/panel, evaluator mode, and
data checksum beside each result root. Deep-research runs write
`run_metadata.json`, LABBench2 writes `DELIVERY_PLAN.json` and
`RESULT_VALIDATION.json`, and BioMysteryBench writes `protocol.json` and split manifests. Never record API key values. Component provenance and licenses are
listed in `SNAPSHOT.txt` and `THIRD_PARTY_NOTICES.md`.
