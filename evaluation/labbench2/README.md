# LABBench2 Evaluation Suite

🇨🇳 [中文说明](README.zh-CN.md)

This directory contains the standalone, model-agnostic multimodal and tool-augmented evaluation suite for **LABBench2** (**2,540 tasks** across **19 official `tag/mode` splits**, covering **1,912 unique question IDs**, with built-in `full2540`, `test362`, and `dev31` stratified manifests).

- **Model-agnostic**: Compatible with any OpenAI `Chat Completions` server supporting `tool_calls` and multimodal `image_url` inputs (SGLang, vLLM, OpenAI API, etc.), with zero hardcoded model IDs or private paths.
- **Multimodal & biological research toolchain**:
  - `web_search`: **Serper Google Search API** (`https://google.serper.dev/search`, `SERPER_API_KEY`) with benchmark-leakage filtering.
  - `browse_url`: **Jina Reader API** (`https://r.jina.ai/<url>`, `JINA_API_KEY`) for standard web pages; direct binary/REST download into the task's isolated `downloads/` workspace for PDFs, figures, supplementary spreadsheets/archives (`.xlsx`/`.zip`), sequence/structure files (`.fasta`/`.gb`/`.pdb`), and public biomedical APIs (NCBI E-utilities, Europe PMC, UniProt, Ensembl, ClinicalTrials.gov v2, bioRxiv), automatically attaching downloaded figures as multimodal visual frames.
  - `Read`: Reads task attachments, downloaded files, and Python-cropped sub-panel images (e.g., `crop.png`), and renders PDF pages at configurable high DPI (e.g., `page=N, dpi=220`) as visual observations.
  - `python_execute`: Per-task stateful, network-isolated Python sandbox (`auto` prefers `bubblewrap` namespace isolation when available and falls back seamlessly to network-blocked `subprocess` isolation with all API keys stripped).
- **Official `HybridEvaluator`**:
  - `cloning/*` and `seqqa2/*` (6 splits): Deterministic programmatic validators (including a Go-compiled high-throughput PCR amplification and Gibson / GoldenGate / restriction-assembly simulator, plus Primer3 / Biopython sequence validators) requiring no external LLM judge.
  - Remaining 13 literature, patent, clinical-trial, database, and multimodal figure/table splits: Structured semantic / exact-match / recall grading via an independently configured `JUDGE_MODEL` / `JUDGE_BASE_URL` / `JUDGE_API_KEY`.

---

## 1. Directory layout

```text
labbench2/
├── README.md                  # English guide
├── README.zh-CN.md            # Chinese guide
├── requirements.txt           # Python runtime & evaluation dependencies
├── prefetch_dataset.py        # Prefetches HF dataset, public GCS attachments, and checks Go PCR binary
├── check_tools.py             # Connectivity & sandbox preflight (Python sandbox + Serper + Jina + Europe PMC)
├── evaluate_labbench2.py      # Unified CLI (eval / check-tools / rescore / summarize)
├── run_eval.sh                # Standalone evaluation launcher
├── test_labbench2_clean.py    # Offline unit & cleanliness tests
├── manifests/
│   ├── dev31.json             # 31-task smoke-test panel
│   ├── test362.json           # 362-task stratified panel across all 19 tag/mode combos
│   └── full2540.json          # 2,540-task full official panel across all 19 tag/mode combos
└── evaluation/
    ├── harness/               # Official LABBench2 dataset loader & HybridEvaluator (CC BY-SA 4.0)
    └── runner/remote_eval/
        ├── tool_runner.py     # Multi-turn multimodal agent runner (Serper + Jina + sandbox)
        ├── run_matrix.py      # 19-combo concurrent scheduler, resume & retry driver
        ├── rescore_reports.py # Incremental judge rescoring without re-running model inference
        └── summarize_matrix.py# Matrix summary generator (summary.json & summary.md)
```

---

## 2. Installation and system dependencies

### 2.1 Python dependencies (Python 3.11+ recommended)

```bash
pip install -r evaluation/labbench2/requirements.txt
# or from the repository root: pip install -e '.[labbench2]'
```

### 2.2 Optional system tools

1. **Go 1.21+ (for compiling the `cloning/*` PCR simulator on non-`linux/amd64` hosts)**:
   - A prebuilt `linux-amd64` binary is bundled at `evaluation/harness/src/labbench2/cloning/_go/bin/primers-linux-amd64`.
   - On macOS or `arm64`, install Go 1.21+ (`apt install golang-go` / `brew install go`); `prefetch_dataset.py` or the first evaluation run compiles `primers.go` automatically.
2. **`bubblewrap` (optional Linux namespace sandbox for `python_execute`)**:
   - Install via `apt install bubblewrap` on Ubuntu/Debian.
   - `LABBENCH_TOOL_SANDBOX_BACKEND=auto` probes `bwrap` automatically and falls back cleanly to network-blocked, secret-stripped `subprocess` execution inside unprivileged containers.

---

## 3. Dataset and attachment prefetching

LABBench2 tasks live on Hugging Face at [`EdisonScientific/labbench2`](https://huggingface.co/datasets/EdisonScientific/labbench2), while task attachments (PDFs, figures, sequence files) and validator reference files are hosted in the public Google Cloud Storage bucket `gs://labbench2-data-public` (no GCP credentials required).

Attachments are cached on demand at runtime (`~/.cache/labbench2` by default, configurable via `LABBENCH2_CACHE_DIR`), and can be prefetched ahead of high-concurrency runs:

```bash
# Via unified root CLI:
python3 evaluate.py download labbench2               # defaults to full2540
python3 evaluate.py download labbench2 --panel dev31 # prefetch dev31 only

# Or directly:
python3 evaluation/labbench2/prefetch_dataset.py --panel full2540 --workers 8
```

---

## 4. Service and API credentials

| Variable | Description |
| --- | --- |
| `AREX_MODEL_NAME` / `MODEL_NAME` | **Required**. Served model ID on the OpenAI-compatible multimodal endpoint |
| `AREX_BASE_URL` / `OPENAI_BASE_URL` | Inference endpoint URL (default `http://127.0.0.1:8000/v1`) |
| `MODEL_API_KEY` / `OPENAI_API_KEY` | Model API key (`EMPTY` for local SGLang/vLLM servers) |
| `SERPER_API_KEY` | **Required**. [Serper.dev](https://serper.dev/) API key for `web_search` |
| `JINA_API_KEY` | Recommended. [Jina Reader](https://jina.ai/reader/) API key for `browse_url` |
| `AREX_JUDGE_MODEL` / `JUDGE_MODEL` | LLM judge model spec (default `gpt-4.1`; supports `provider:model` specs) |
| `AREX_JUDGE_BASE_URL` / `JUDGE_BASE_URL` | LLM judge OpenAI-compatible endpoint URL (decoupled from the evaluated model) |
| `JUDGE_API_KEY` | **Required for LLM-judged splits**. Never exposed to `python_execute` |

> **Multimodal serving note**: Serve open-weight models in multimodal mode with tool-call parsing enabled and a context window of at least `131072` tokens so `figqa2-*`, `tableqa2-*`, and zoomed image crops can be returned during tool turns.

---

## 5. Running evaluations

### 5.1 Offline unit tests & dry-run

```bash
python3 -m unittest evaluation/labbench2/test_labbench2_clean.py -v
python3 evaluate.py labbench2 --panel full2540 --dry-run
```

### 5.2 Tool & sandbox preflight

```bash
python3 evaluate.py labbench2 check-tools
# or: bash scripts/science/labbench2.sh check-tools
```

### 5.3 Evaluate `dev31`, `test362`, or `full2540`

```bash
# 1) 31-task smoke test (dev31)
python3 evaluate.py labbench2 --panel dev31 --parallel 8 --save-path runs/labbench2/dev31

# 2) 362-task stratified subset across all 19 combos (test362)
python3 evaluate.py labbench2 --panel test362 --parallel 16 --save-path runs/labbench2/test362

# 3) Full 2,540-task official evaluation (full2540)
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540
```

Useful options:
- **Resume an interrupted run**: add `--resume`
- **Run specific `tag/mode` combos**: add `--combo seqqa2/inject --combo cloning/file`
- **Rescore failed LLM-judge items without re-running the model**:
  ```bash
  python3 evaluate.py labbench2 rescore --save-path runs/labbench2/full2540
  ```

---

## 6. Outputs and metrics

Each output directory (e.g., `runs/labbench2/full2540/`) contains:

- `SUMMARY_LIVE.md`: Live completion and accuracy snapshot refreshed every 15 seconds.
- `reports/<tag>/<mode>/report.json` (and `.txt`): Per-task outputs, latencies, token usage, and `HybridEvaluator` rationales across all 19 `tag/mode` combinations.
- `tool_traces/*.json`: Complete multi-turn tool-call audit traces with credentials redacted.
- `RESULT_VALIDATION.json`: Manifest completeness audit verifying zero missing, duplicate, or unscored tasks.
- **`summary.json` / `summary.md`**: Final matrix scorecard reporting per-split accuracy, `accuracy_valid_scored`, and `accuracy_lower_bound` (with uncompleted runs scored as zero).
