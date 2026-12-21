# BioMysteryBench Evaluation Suite

🇨🇳 [中文说明](README.zh-CN.md)

This directory contains the standalone, model-agnostic single-run evaluation suite for **BioMysteryBench** (**90 tasks**: **73 Easy + 17 Hard**).

- **Model-agnostic**: Works with any OpenAI-compatible `Chat Completions` endpoint supporting `tool_calls` (SGLang, vLLM, OpenAI API, etc.), with zero hardcoded model IDs or private paths.
- **Single-run protocol**: Runs one trajectory per task (`max_passes=1`, `max_steps=120`, `max_completion_tokens=32768`). `Easy` and `Hard` splits execute concurrently in a bounded shared worker pool, with incremental `LiveJudge` monitoring and final summary reporting.
- **Standard web & bioinformatics toolchain**:
  - `web_search`: **Serper Google Search API** (`https://google.serper.dev/search`)
  - `browse_url`: **Jina Reader API** (`https://r.jina.ai/<url>`) for clean Markdown extraction
  - `python_execute`: Stateful execution inside an isolated bioinformatics `agent` Conda environment (Python 3.11 + R 4.3/Bioconductor + `samtools`/`bcftools`/`bedtools`/`bwa`/`bowtie2`/`blast`/`seqtk`/`biopython`/`pysam`), with automatic OOM recovery and API-key stripping
  - `read_skill`: On-demand retrieval of bioinformatics tool recipes from [`SciAgent-Skills`](https://github.com/jaechang-hits/SciAgent-Skills)

---

## 1. Directory layout

```text
biomystery/
├── README.md                  # English guide
├── README.zh-CN.md            # Chinese guide
├── requirements.txt           # Controller Python dependencies
├── setup_agent_env.sh         # Builds bioinformatics Conda environment & clones SciAgent-Skills
├── download_dataset.py        # Resumable Hugging Face downloader for CSV + 90 .zip archives
├── check_tools.py             # Connectivity preflight (Serper + Jina + NCBI)
├── evaluate_biomystery.py     # Unified CLI (all / infer / judge / easy / hard / check-tools)
├── run_eval.sh                # Standalone evaluation launcher
├── test_biomystery_clean.py   # Offline unit tests
└── biomystery_runtime/
    ├── harness.py             # Multi-turn agent loop & Serper/Jina/Python/Skill tool executors
    ├── runner_core.py         # Dataset validation, run manifest, and process scheduling
    ├── judge.py               # Binary rubric LLM judge & Full90 summary reporter
    ├── live_judge.py          # Incremental live judge observer
    ├── answers.py             # Structured & fallback final-answer extraction
    └── shared_pool.py         # Cross-split shared concurrency slot lock
```

---

## 2. Environment setup

### 2.1 Install controller dependencies

```bash
pip install -r evaluation/biomystery/requirements.txt
# or from the repository root: pip install -e '.[biomystery]'
```

### 2.2 Build bioinformatics execution environment (`env_agent`) and `SciAgent-Skills`

`python_execute` requires an isolated bioinformatics environment with CLI tools (`samtools`, `bcftools`, `bedtools`, `bwa`, `bowtie2`, `blast`, `seqtk`), Python libraries (`biopython`, `pysam`), and `R 4.3` (`DESeq2`, `edgeR`, `limma`, `Biostrings`). `read_skill` uses `SciAgent-Skills`.

Run the setup script once (root privileges are not required; if `micromamba`/`mamba`/`conda` is unavailable, a portable `micromamba` binary is downloaded automatically):

```bash
bash evaluation/biomystery/setup_agent_env.sh
```

By default this populates:
- `evaluation/biomystery/env_agent` (override via `BMB_AGENT_ENV_PREFIX`)
- `evaluation/biomystery/skills` (override via `SCIAGENT_SKILLS_DIR`)

---

## 3. Dataset preparation

BioMysteryBench is hosted on the gated Hugging Face dataset repository [`Anthropic/BioMysteryBench-full`](https://huggingface.co/datasets/Anthropic/BioMysteryBench-full) (90 tasks: 73 `human_solvable=yes` / `Easy`, and 17 `human_solvable=no` / `Hard`).

1. Accept the evaluation-only dataset terms on Hugging Face.
2. Export `HF_TOKEN` with read permission and download the CSV and 90 problem `.zip` archives:

```bash
export HF_TOKEN="hf_xxxxxxxxxxxxxxxxxxxxxxxxx"

# Via the repository-level unified CLI (stores under data/files/BioMysteryBench by default):
python3 evaluate.py download biomystery

# Or directly into evaluation/biomystery/data:
python3 evaluation/biomystery/download_dataset.py --output-dir evaluation/biomystery/data --workers 4 --verify-zip
```

Expected data layout under `${BMB_DATA_ROOT}`:

```text
<BMB_DATA_ROOT>/
├── biomysterybench_full90.csv   # columns: id, question, answer_rubric, allowed_domains, human_solvable
└── data_full/
    ├── <problem_id_1>.zip
    ├── <problem_id_2>.zip
    └── ... (90 non-empty .zip archives)
```

---

## 4. Service and API credentials

You can configure either the repository-wide `AREX_*` variables (from `scripts/configs/model.env.example`) when calling `python3 evaluate.py biomystery`, or the suite's direct environment variables:

| Variable | Description |
| --- | --- |
| `AREX_MODEL_NAME` / `MODEL_NAME` | **Required**. Model identifier registered on the OpenAI-compatible inference server |
| `AREX_BASE_URL` / `OPENAI_BASE_URL` | Inference endpoint URL (default `http://127.0.0.1:8000/v1`) |
| `MODEL_API_KEY` / `OPENAI_API_KEY` | Model API key (`EMPTY` for local SGLang/vLLM servers) |
| `SERPER_API_KEY` | **Required**. [Serper.dev](https://serper.dev/) API key for `web_search` |
| `JINA_API_KEY` | Recommended. [Jina Reader](https://jina.ai/reader/) API key for `browse_url` |
| `AREX_JUDGE_MODEL` / `JUDGE_MODEL` | Rubric judge model name (default `gpt-4.1`) |
| `AREX_JUDGE_BASE_URL` / `JUDGE_BASE_URL` | Judge OpenAI-compatible endpoint URL (default `https://api.openai.com/v1`) |
| `JUDGE_API_KEY` | **Required for scoring**. Stripped automatically before spawning `python_execute` |

---

## 5. Running evaluations

### 5.1 Offline unit tests & dry-run

```bash
python3 -m unittest evaluation/biomystery/test_biomystery_clean.py -v
python3 evaluate.py biomystery --dry-run
```

### 5.2 Tool connectivity preflight (Serper + Jina + NCBI)

```bash
python3 evaluate.py biomystery check-tools
# or: bash scripts/science/biomystery.sh check-tools
```

### 5.3 Full 90-task evaluation (inference + live judge + final summary)

```bash
# Via unified root CLI:
python3 evaluate.py biomystery all \
  --model YOUR_MODEL --base-url http://127.0.0.1:8000/v1 \
  --judge-model gpt-4.1 --judge-base-url https://api.openai.com/v1 \
  --num-workers 12 --save-path runs/biomystery

# Or via checkout wrapper script:
NUM_WORKERS=12 SAVE_PATH=runs/biomystery bash scripts/science/biomystery.sh all
```

Common sub-modes:
- Inference only (skip judge): `python3 evaluate.py biomystery infer`
- Re-run judge on finished trajectories: `python3 evaluate.py biomystery judge --save-path runs/biomystery`

---

## 6. Outputs and metrics

Results are written to `<save-path>/<model-name>-<hash>/`:

- `SUMMARY_LIVE.md` / `judge_live.json`: Real-time completion progress and rolling accuracy snapshot.
- `easy/canonical.jsonl`, `hard/canonical.jsonl`: Canonical multi-turn tool trajectories and submitted answers for the 73 `Easy` and 17 `Hard` tasks.
- `easy/judge.json`, `hard/judge.json`: Per-task binary rubric scores (`1` or `0`) and judge rationales.
- **`judge_all.json` / `SUMMARY_ALL.md`**: Official summary report containing **Easy accuracy** (denominator 73), **Hard accuracy** (denominator 17), and **Full90 accuracy** (denominator 90, `accuracy_full_lb_pct` and `accuracy_judged_pct`).
