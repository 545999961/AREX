<div align="center">
  <img src="assets/arex-official.png" alt="AREX" width="430">
  <h1>AREX: Self-Improving Long-Horizon Agents for Scientific Research, Deep Research, and Engineering</h1>
  <p><strong>AREX Team · Beijing Academy of Artificial Intelligence (BAAI)</strong></p>
  <p>
    <a href="https://arex-research.com"><img src="https://img.shields.io/badge/App-arex--research.com-0F766E" alt="AREX App"></a>
    <a href="https://huggingface.co/collections/BAAI/arex-3"><img src="https://img.shields.io/badge/AREX--3-Hugging%20Face-FFD21E?logo=huggingface&logoColor=111827" alt="AREX-3 Models"></a>
    <a href="https://huggingface.co/collections/BAAI/arex-2"><img src="https://img.shields.io/badge/AREX--2-Hugging%20Face-FFD21E?logo=huggingface&logoColor=111827" alt="AREX-2 Models"></a>
    <a href="https://huggingface.co/collections/BAAI/arex"><img src="https://img.shields.io/badge/AREX-Hugging%20Face-FFD21E?logo=huggingface&logoColor=111827" alt="AREX Models"></a>
  </p>
  <p>
    <a href="https://arxiv.org/abs/2607.21461"><img src="https://img.shields.io/badge/AREX%20Paper-arXiv%3A2607.21461-B31B1B" alt="AREX Paper"></a>
    <a href="https://arxiv.org/abs/2609.38288"><img src="https://img.shields.io/badge/AREX--2%20Paper-arXiv%3A2609.38288-B31B1B" alt="AREX-2 Paper"></a>
    <a href="README.zh-CN.md"><img src="https://img.shields.io/badge/Docs-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-2563EB" alt="中文说明"></a>
  </p>
</div>

**AREX** is a family of self-improving long-horizon language agents developed at BAAI. Across three generations—**AREX**, **AREX-2**, and **AREX-3**—the project investigates how agents can systematically verify, reflect on, and refine their own intermediate progress over extended horizons across **scientific research**, **deep web research**, **algorithmic programming**, and **machine learning engineering**.

This repository serves as the unified official hub and reproducible evaluation suite for the AREX series, covering all eight reported benchmarks (`LABBench2`, `BioMysteryBench`, `BrowseComp`, `HLE`, `GAIA`, `DeepSearch-QA`, `Frontier-CS`, and `MLE-bench Lite`).

- 📚 [Dataset & Scoring Contracts](data/README.md) — Input schemas, toolchains, prompts, and scoring protocols across all tracks.
- ⚙️ [Configuration Guide](docs/evaluation/configuration.md) — Shared environment variables, protocols, and CLI options.
- 🧪 [Experiment Runners](scripts/README.md) — Checkout-level launchers for scientific, deep-research, algorithmic, and MLE evaluations.
- 🇨🇳 [中文说明](README.zh-CN.md) — 中文演进介绍、安装与完整评测指南。

---

## News & Release Timeline

- **`[2026.12]` AREX-3 Released** — *AREX-3: Advancing Long-Horizon Agents for Scientific Research* ([Models](https://huggingface.co/collections/BAAI/arex-3))
  - Introduces **AREX-3 (27B)**, extending iterative self-improvement to open-ended scientific research where external task-level correctness signals are unavailable at test time.
  - Proposes **endogenous self-verification**—combining programmatic sanity checks & *in silico* validation, fine-grained visual inspection via dynamic figure cropping, and multi-source cross-validation—post-trained on clean and error-recovery trajectories with **key-step supervision**.
  - Achieves frontier performance on **LABBench2 (76.1)** and **BioMysteryBench (73.3)** while advancing or matching AREX-2 across deep research and engineering (**BrowseComp 85.7**, **HLE 56.6**, **GAIA 93.2**, **DeepSearchQA 94.5**, **Frontier-CS 73.9**, **MLE-Lite 81.8**).
  - Released standalone, model-agnostic evaluation suites for **[`LABBench2`](evaluation/labbench2/README.md)** and **[`BioMysteryBench`](evaluation/biomystery/README.md)**.
- **`[2026.09]` AREX-2 Released** — *AREX-2: Advancing Self-Improving Agents through Long-Horizon Reflective Tasks* ([Paper](https://arxiv.org/abs/2609.38288) · [Models](https://huggingface.co/collections/BAAI/arex-2) · [Project Site](https://vectorspacelab.github.io/AREX-2/))
  - Introduces **AREX-2 (27B)**, moving the iterative improvement loop inside the model through **long-horizon reflection** (*reflection* + *long-horizon execution*) learned from verifiable ML engineering and algorithmic programming trajectories.
  - Reaches **81.8** on **MLE-bench Lite** and **70.7** on **Frontier-CS**, and transfers zero-shot to deep research (**BrowseComp 84.0**, **HLE 52.6**, **GAIA 92.2**, **DeepSearchQA 93.8**).
- **`[2026.07]` AREX Released** — *AREX: Towards a Recursively Self-Improving Agent for Deep Research* ([Paper](https://arxiv.org/abs/2607.21461) · [Models](https://huggingface.co/collections/BAAI/arex) · [Project Site](https://vectorspacelab.github.io/arex-model/) · [App](https://arex-research.com))
  - Introduces **AREX-Base (122B-A10B MoE)** and **AREX-Turbo (4B)**, formulating multi-constraint deep research as a **Recursively Self-Improving (RSI)** process motivated by discovery–verification asymmetry, pairing a constraint-wise outer verification loop with an autonomous context-update tool.

---

## AREX Series Overview & Benchmark Results

| Release | Generation | Model Scale (Backbone) | Core Mechanism | Primary Domains | Resources |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **2026.12** | **AREX-3** | **27B** (`Qwen3.8-27B`) | Endogenous Self-Verification & Key-Step Supervision | Scientific Research (`LABBench2`, `BioMysteryBench`), Deep Research, Coding & MLE | [HF Models](https://huggingface.co/collections/BAAI/arex-3) |
| **2026.09** | **AREX-2** | **27B** (`Qwen3.8-27B`) | Long-Horizon Reflection (Reflection + Long-Horizon Execution) | ML Engineering (`MLE-Lite`), Algorithmic Coding (`Frontier-CS`), Deep Research | [arXiv:2609.38288](https://arxiv.org/abs/2609.38288) · [HF Models](https://huggingface.co/collections/BAAI/arex-2) · [Site](https://vectorspacelab.github.io/AREX-2/) |
| **2026.07** | **AREX** | **122B-A10B MoE** & **4B** (`Qwen3.5`) | Recursive Self-Improvement (RSI) & Autonomous Context Update | Multi-Constraint Deep Research (`BrowseComp`, `WideSearch`, `GAIA`, `HLE`, `DSQA`, `xbench`) | [arXiv:2607.21461](https://arxiv.org/abs/2607.21461) · [HF Models](https://huggingface.co/collections/BAAI/arex) · [Site](https://vectorspacelab.github.io/arex-model/) |

### AREX-3 (2026.12) — Scientific Research, Deep Research & Engineering

![AREX-3 benchmark results](assets/performance/arex-v3-benchmark-results.svg)

> **Figure 1 (AREX-3)**: Benchmark performance of **AREX-3 (27B)** across scientific research (**LABBench2 76.1**, **BioMysteryBench 73.3**), deep research (**BrowseComp 85.7**, **HLE 56.6**; plus **GAIA 93.2** and **DeepSearchQA 94.5** in full paper tables), and coding/ML engineering (**Frontier-CS 73.9**, **MLE-Lite 81.8**). ([Vector PDF](assets/performance/arex-v3-benchmark-results.pdf))

### AREX-2 (2026.09) — Long-Horizon Reflective Coding & Deep Research

![AREX-2 benchmark results](assets/performance/arex-v2-benchmark-results.svg)

> **Figure 1 (AREX-2)**: Benchmark performance of **AREX-2 (27B)** across six benchmarks (**BrowseComp 84.0**, **HLE 52.6**, **Frontier-CS 70.7**, **DeepSearchQA 93.8**, **GAIA 92.2**, and **MLE-bench Lite 81.8**). ([Vector PDF](assets/performance/arex-v2-benchmark-results.pdf))

### AREX (2026.07) — Recursively Self-Improving Deep Research

![AREX benchmark results](assets/performance/arex-v1-benchmark-results.svg)

> **Figure 1 (AREX)**: Benchmark performance of **AREX-Base (122B-A10B)** and **AREX-Turbo (4B)** across six deep-research and tool-use benchmarks (**BrowseComp 82.5 / 70.7**, **GAIA 85.4 / 81.6**, **xbench-2510 71.0 / 57.0**, **DeepSearchQA 89.9 / 78.5**, **WideSearch 82.0 / 68.5**, and **HLE 52.4 / 40.6**). ([Vector PDF](assets/performance/arex-v1-benchmark-results.pdf))

---

## Repository Layout

```text
AREX/
├── evaluate.py          # Unified root CLI across research, science, algorithmic, and MLE tracks
├── assets/
│   ├── performance/     # Vector PDF & SVG Figure 1 benchmark results for AREX, AREX-2, and AREX-3
│   └── site/            # Static project overview site
├── data/
│   ├── science/         # Dataset contracts & configs for LABBench2 and BioMysteryBench
│   ├── research/        # Prompts, configs, and judge adapters for BrowseComp, DeepSearch-QA, GAIA, HLE
│   ├── algorithmic/     # Frontier-CS problem archive layout and checker protocol
│   └── catalog.json     # Built-in dataset preparation recipes
├── evaluation/
│   ├── arex_eval/       # Root CLI implementation, catalog preflight, and track dispatchers
│   ├── labbench2/       # Standalone model-agnostic LABBench2 multimodal & hybrid-judge suite (2,540 tasks)
│   ├── biomystery/      # Standalone model-agnostic BioMysteryBench bioinformatics suite (90 tasks)
│   ├── research/        # Unified deep-research agent runner and HLE adapter
│   ├── frontier/        # Frontier-CS evaluator, Docker/SkyPilot judge, and Harbor/Pi profiles
│   ├── mle/             # MLE-bench Lite agent harness and host grading scripts
│   └── vendor/harbor/   # Pinned Harbor snapshot for Frontier-CS agent experiments
├── scripts/
│   ├── configs/         # Unified local .env template (model.env.example)
│   ├── science/         # Checkout-level launchers for LABBench2 and BioMysteryBench
│   ├── research/        # Checkout-level launchers for BrowseComp, DeepSearch-QA, GAIA, and HLE
│   ├── algorithmic/     # Frontier-CS runners and experiments
│   └── mle/             # MLE-bench Lite prepare, run, grade, and summarize wrappers
└── docs/evaluation/     # Detailed English & Chinese configuration and scoring documentation
```

Benchmark datasets, bioinformatics Conda environments, credentials, and run outputs are kept outside Git (`.gitignore`).

---

## Installation & Configuration

Python 3.10+ is required (Python 3.11+ recommended for `LABBench2`). Install only the dependencies for the track(s) you plan to run:

```bash
python3 -m venv .venv
source .venv/bin/activate

pip install -e '.[science]'     # LABBench2 + BioMysteryBench (AREX-3 science benchmarks)
# pip install -e '.[labbench2]' # LABBench2 only
# pip install -e '.[biomystery]'# BioMysteryBench controller only
# pip install -e '.[research]'  # BrowseComp, DeepSearch-QA, GAIA, HLE
# pip install -e '.[frontier]'  # Frontier-CS
# pip install -e '.[all]'       # All Python dependencies across tracks

python3 evaluate.py doctor
python3 evaluate.py list
```

Copy [the environment template](scripts/configs/model.env.example) to `.env`, fill in your OpenAI-compatible model endpoint, external judge endpoint, and web tool keys (`SERPER_API_KEY`, `JINA_API_KEY`, and `HF_TOKEN` for gated datasets), then load it:

```bash
cp scripts/configs/model.env.example .env
# Edit .env before sourcing:
set -a; source .env; set +a
```

> **Security & reproducibility**: `--api-key-env` and `--judge-api-key-env` pass environment variable *names* rather than raw secret strings, and all API keys are automatically stripped before spawning `python_execute` tool sandboxes. Use `--dry-run` on any command to preview the exact execution plan offline.

---

## 1. Scientific Research Evaluation (`LABBench2` & `BioMysteryBench`)

Introduced in **AREX-3**, both scientific benchmarks are completely model-agnostic (compatible with any OpenAI `Chat Completions` + `tool_calls` endpoint such as SGLang or vLLM) and share **Serper** (`web_search`) and **Jina Reader** (`browse_url`).

### 1.1 LABBench2 (2,540 tasks across 19 `tag/mode` splits)

[`evaluation/labbench2/`](evaluation/labbench2/README.md) evaluates multimodal literature comprehension, figure zooming/cropping, supplementary file analysis, and sequence/cloning design across 19 splits (`dev31` smoke panel, `test362` stratified panel, and `full2540` full benchmark, max 60 turns per task):

- **Tools**: `web_search` (Serper with anti-leak filtering), `browse_url` (Jina Reader for web pages; direct download + automatic visual attachment for PDFs, figures, `.xlsx`/`.zip`, `.fasta`/`.gb`/`.pdb`, and NCBI / Europe PMC / UniProt / Ensembl / ClinicalTrials.gov REST APIs), `Read` (high-DPI PDF page rendering and Python-cropped sub-panel inspection), and network-isolated stateful `python_execute` (`bubblewrap` or isolated `subprocess`).
- **Scoring (`HybridEvaluator`)**: Deterministic programmatic validators (including a Go-compiled PCR & Gibson/GoldenGate/restriction cloning simulator and Primer3/Biopython validators) on `cloning/*` and `seqqa2/*` (6 splits), and external LLM-as-a-judge grading on the remaining 13 splits.

```bash
# Optional: prefetch Hugging Face dataset (EdisonScientific/labbench2), public GCS attachments, and verify Go PCR binary
python3 evaluate.py download labbench2

# Verify Python sandbox + Serper + Jina + Europe PMC connectivity
python3 evaluate.py labbench2 check-tools

# Dry-run inspection
python3 evaluate.py labbench2 --panel full2540 --dry-run

# Run 31-task smoke test (dev31), 362-task stratified subset (test362), or full 2,540-task evaluation (full2540)
python3 evaluate.py labbench2 --panel dev31 --parallel 8 --save-path runs/labbench2/dev31
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540

# Resume an interrupted run or rescore failed LLM-judge items without re-running model inference
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540 --resume
python3 evaluate.py labbench2 rescore --save-path runs/labbench2/full2540
```

Final metrics (`accuracy_valid_scored` and `accuracy_lower_bound`) and completeness checks are written to `summary.json`, `summary.md`, and `RESULT_VALIDATION.json`. Full standalone options are documented in **[evaluation/labbench2/README.md](evaluation/labbench2/README.md)** ([中文](evaluation/labbench2/README.zh-CN.md)).

### 1.2 BioMysteryBench (90 tasks: 73 Easy + 17 Hard)

[`evaluation/biomystery/`](evaluation/biomystery/README.md) evaluates end-to-end bioinformatics investigations over anonymized real-world datasets under a single-trajectory protocol (`max_passes=1`, `max_steps=120`, `max_completion_tokens=32768`):

- **Tools**: `web_search` (Serper), `browse_url` (Jina Reader), stateful `python_execute` inside an isolated bioinformatics `agent` Conda environment (Python 3.11 + R 4.3/Bioconductor `DESeq2`/`edgeR`/`limma`/`Biostrings` + `samtools`/`bcftools`/`bedtools`/`bwa`/`bowtie2`/`blast`/`seqtk`/`biopython`/`pysam`), and `read_skill` ([`SciAgent-Skills`](https://github.com/jaechang-hits/SciAgent-Skills)).
- **Scoring**: Binary (`0`/`1`) rubric LLM judge running incrementally during inference (`LiveJudge`) and producing final `Easy` (73), `Hard` (17), and `Full90` (90) accuracy reports (`judge_all.json` / `SUMMARY_ALL.md`).

```bash
# 1. Build the isolated bioinformatics Conda environment (auto-installs portable micromamba if needed) & SciAgent-Skills
bash evaluation/biomystery/setup_agent_env.sh

# 2. Accept gated dataset terms at https://huggingface.co/datasets/Anthropic/BioMysteryBench-full and download 90 archives
export HF_TOKEN="hf_..."
python3 evaluate.py download biomystery

# 3. Verify Serper + Jina + NCBI connectivity
python3 evaluate.py biomystery check-tools

# 4. Run full 90-task evaluation (Easy + Hard shared worker pool + live & final rubric judge)
python3 evaluate.py biomystery all --num-workers 12 --save-path runs/biomystery
```

Sub-modes (`infer`, `judge`, `easy`, `hard`) and environment overrides (`BMB_DATA_ROOT`, `BMB_AGENT_ENV_PREFIX`, `SCIAGENT_SKILLS_DIR`) are detailed in **[evaluation/biomystery/README.md](evaluation/biomystery/README.md)** ([中文](evaluation/biomystery/README.zh-CN.md)).

---

## 2. Deep Research Evaluation (`BrowseComp`, `DeepSearch-QA`, `GAIA`, `HLE`)

Prepare the four deep-research datasets via the built-in catalog:

```bash
python3 evaluate.py download BrowseComp
python3 evaluate.py download DeepSearch-QA
python3 evaluate.py download HLE                            # requires HF_TOKEN and dataset access
python3 evaluate.py download GAIA-2023-validation-text-103  # requires HF_TOKEN and dataset access
python3 evaluate.py download --list
```

BrowseComp, GAIA, HLE, and DeepSearch-QA share a unified evaluation profile (`--profile auto`: 1 concurrent case, up to 10 outer rounds, 300 calls/round, 1,500 total calls cap, confidence-tiered review `95/90`, and unified sampling/retry parameters; see [Configuration Guide](docs/evaluation/configuration.md#shared-deep-research-profile)):

```bash
# Preview the expanded command offline
python3 evaluate.py BrowseComp --n 1 --dry-run

# Evaluate a slice or full dataset with an explicit external judge
python3 evaluate.py BrowseComp --n 10 \
  --model YOUR_MODEL --base-url http://model.example/v1 \
  --tokenizer-path /path/to/tokenizer \
  --judge-model YOUR_JUDGE --judge-base-url http://judge.example/v1 \
  --judge-api-key-env JUDGE_API_KEY \
  --save-path runs/browsecomp-10
```

Per-dataset contracts live in `data/research/<dataset>/` and are summarized in [data/README.md](data/README.md).

---

## 3. Coding & ML Engineering Evaluation (`Frontier-CS` & `MLE-bench Lite`)

### 3.1 Frontier-CS Algorithmic Track

The local judge service lives in `evaluation/frontier/judge/` and problem archives download into `data/algorithmic/`:

```bash
python3 evaluate.py download algorithmic
python3 evaluate.py algorithmic 1 path/to/solution.cpp --backend docker
```

See [data/algorithmic/README.md](data/algorithmic/README.md) and [scripts/algorithmic/README.md](scripts/algorithmic/README.md) for C++17 checker scoring (`scoreRatio` / `scoreRatioUnbounded`) and multi-round Harbor/Pi agent profiles.

### 3.2 MLE-bench Lite

```bash
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification --prepare
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification
MLE_BENCH=$HOME/mle-bench bash scripts/mle/grade.sh runs/<run-dir> leaf-classification
```

Final medal and validity metrics come from the host grader (`grade.log`). See [scripts/mle/README.md](scripts/mle/README.md) and `evaluation/mle/` for container setup and multi-seed aggregation.

---

## Citation

If the AREX models or evaluation suite are useful in your research, please cite:

```bibtex
@techreport{arex2026arex3,
  title       = {AREX-3: Advancing Long-Horizon Agents for Scientific Research},
  author      = {{AREX Team}},
  institution = {Beijing Academy of Artificial Intelligence (BAAI)},
  year        = {2026},
  url         = {https://huggingface.co/collections/BAAI/arex-3}
}

@article{qian2026arex2,
  title   = {AREX-2: Advancing Self-Improving Agents through Long-Horizon Reflective Tasks},
  author  = {Qian, Hongjin and Li, Chaofan and Luo, Kun and Wei, Wenqing and Chen, Jianlyu and Lu, Shuqi and Hu, Yuyang and Xiao, Hongwang and Wang, Hui and Li, Chaozhuo and Ye, Qiwei and Dou, Zhicheng and Lian, Defu and Liu, Zheng},
  journal = {arXiv preprint arXiv:2609.38288},
  year    = {2026},
  url     = {https://arxiv.org/abs/2609.38288}
}

@article{lu2026arex,
  title   = {AREX: Towards a Recursively Self-Improving Agent for Deep Research},
  author  = {Lu, Shuqi and Li, Chaofan and Luo, Kun and Zhang, Zhang and Wang, Hui and Xiao, Hongwang and Xiong, Lei and Wang, Jiahao and Wang, Sen and Jiang, Xiyan and Li, Wanli and Hu, Yuyang and Qian, Hongjin and Yan, Bingyu and Chen, Jianlyu and Xia, Ziyi and Shao, Yingxia and Liu, Kang and Dou, Zhicheng and He, Di and Li, Chaozhuo and Ye, Qiwei and Wang, Zhongyuan and Liu, Zheng},
  journal = {arXiv preprint arXiv:2607.21461},
  year    = {2026},
  url     = {https://arxiv.org/abs/2607.21461}
}
```
