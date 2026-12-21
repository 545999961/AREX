<div align="center">
  <img src="assets/arex-official.png" alt="AREX" width="340">
  <p><strong>Self-Improving Long-Horizon Agents for Research and Engineering</strong></p>
  <p>AREX Team · Beijing Academy of Artificial Intelligence (BAAI)</p>
  <p>
    <a href="https://vectorspacelab.github.io/AREX/"><img src="https://img.shields.io/badge/Website-AREX--3-0F766E" alt="AREX-3 Project Website"></a>
    <a href="https://huggingface.co/collections/BAAI/arex-3"><img src="https://img.shields.io/badge/Models-Hugging%20Face-FFD21E?logo=huggingface&logoColor=111827" alt="Models on Hugging Face"></a>
    <a href="#releases"><img src="https://img.shields.io/badge/Papers-arXiv-B31B1B?logo=arxiv&logoColor=white" alt="Papers on arXiv"></a>
    <a href="https://arex-research.com"><img src="https://img.shields.io/badge/App-arex--research.com-1E3A8A" alt="AREX Research App"></a>
  </p>
  <p><a href="README.zh-CN.md">简体中文</a></p>
</div>

AREX is a series of long-horizon language agents that improve their solutions at test time by verifying intermediate states, reflecting on feedback, and refining their trajectory over multiple rounds. Across three releases—**AREX**, **AREX-2**, and **AREX-3**—this paradigm has expanded from multi-constraint web research to verifiable coding and machine learning engineering, and further to open-ended scientific research.

This repository hosts the unified evaluation suite, dataset contracts, and project website (`assets/site/`) for all eight benchmarks reported across the AREX papers: `LABBench2`, `BioMysteryBench`, `BrowseComp`, `HLE`, `GAIA`, `DeepSearch-QA`, `Frontier-CS`, and `MLE-bench Lite`.

## Releases

| Model | Date | Parameters | Core Focus | Paper | Weights | Website |
| :--- | :---: | :--- | :--- | :---: | :---: | :---: |
| **AREX-3** | 2026.12 | 27B | Endogenous self-verification for scientific research | *Coming soon* | <a href="https://huggingface.co/collections/BAAI/arex-3"><img src="https://img.shields.io/badge/HF-AREX--3-FFD21E?logo=huggingface&logoColor=111827" alt="AREX-3 on Hugging Face" height="20"></a> | [Website](https://vectorspacelab.github.io/AREX/) |
| **AREX-2** | 2026.09 | 27B | Long-horizon reflection in coding, MLE, and deep research | <a href="https://arxiv.org/abs/2609.38288"><img src="https://img.shields.io/badge/arXiv-2609.38288-B31B1B?logo=arxiv&logoColor=white" alt="arXiv 2609.38288" height="20"></a> | <a href="https://huggingface.co/collections/BAAI/arex-2"><img src="https://img.shields.io/badge/HF-AREX--2-FFD21E?logo=huggingface&logoColor=111827" alt="AREX-2 on Hugging Face" height="20"></a> | [Website](https://vectorspacelab.github.io/AREX/arex-2/) |
| **AREX** | 2026.07 | 122B-A10B / 4B | Recursive self-improvement for multi-constraint deep research | <a href="https://arxiv.org/abs/2607.21461"><img src="https://img.shields.io/badge/arXiv-2607.21461-B31B1B?logo=arxiv&logoColor=white" alt="arXiv 2607.21461" height="20"></a> | <a href="https://huggingface.co/collections/BAAI/arex"><img src="https://img.shields.io/badge/HF-AREX-FFD21E?logo=huggingface&logoColor=111827" alt="AREX on Hugging Face" height="20"></a> | [Website](https://vectorspacelab.github.io/arex-model/) |

## Benchmark Results

### AREX-3 (2026.12)

Released in December 2026, **AREX-3 (27B)** extends self-improvement to open-ended scientific workflows where the environment provides no task-level correctness signal at test time. Through *endogenous self-verification*—combining programmatic and *in silico* checks, high-resolution figure cropping, and multi-source cross-validation—and post-training with key-step supervision, AREX-3 reaches frontier-level performance on `LABBench2` and `BioMysteryBench` while matching or improving upon AREX-2 across deep research and engineering.

<p align="center">
  <img src="assets/performance/arex-v3-benchmark-results.svg" alt="AREX-3 benchmark results" width="100%">
</p>

### AREX-2 (2026.09)

Released in September 2026, **AREX-2 (27B)** internalizes iterative test-time refinement inside the model through *long-horizon reflection*, pairing per-round reflection with sustained multi-round execution. Trained on long-horizon improvement trajectories synthesized from machine learning engineering and algorithmic programming, AREX-2 achieves strong results on `MLE-bench Lite` and `Frontier-CS` and transfers directly to deep research without new search training data.

<p align="center">
  <img src="assets/performance/arex-v2-benchmark-results.svg" alt="AREX-2 benchmark results" width="100%">
</p>

### AREX (2026.07)

Released in July 2026, **AREX** (`AREX-Base` 122B-A10B MoE and `AREX-Turbo` 4B) formulates multi-constraint deep research as a *Recursively Self-Improving (RSI)* process motivated by discovery–verification asymmetry. It alternates between an inner research loop and an outer constraint-wise auditing loop, using a learned context-update tool to maintain a compact research state over long horizons.

<p align="center">
  <img src="assets/performance/arex-v1-benchmark-results.svg" alt="AREX benchmark results" width="100%">
</p>

## Repository Layout

```text
evaluate.py   Unified root CLI across scientific, deep-research, algorithmic, and MLE tracks
evaluation/   Track evaluators (labbench2, biomystery, research, frontier, mle) and CLI backends
data/         Dataset contracts, stratified manifests, prompts, and download catalog
scripts/      Environment template (configs/model.env.example) and per-track launch wrappers
docs/         Detailed English and Chinese configuration and scoring specifications
assets/       Vector benchmark figures (PDF/SVG), logos, and static project sites (AREX-3 & AREX-2)
```

Benchmark files, Conda runtime environments, credentials, and evaluation outputs stay outside Git.

| Track | Benchmarks | Root CLI | Documentation |
| :--- | :--- | :--- | :---: |
| **Scientific Research** | `LABBench2` (2,540 tasks), `BioMysteryBench` (90 tasks) | `python3 evaluate.py labbench2` / `biomystery` | [Guide](data/science/README.md) |
| **Deep Research** | `BrowseComp`, `DeepSearch-QA`, `GAIA`, `HLE` | `python3 evaluate.py <DATASET>` | [Guide](data/README.md) |
| **Algorithmic Coding** | `Frontier-CS` (188 C++17 problems) | `python3 evaluate.py algorithmic` | [Guide](data/algorithmic/README.md) |
| **ML Engineering** | `MLE-bench Lite` (22 competitions) | `python3 evaluate.py mle` | [Guide](scripts/mle/README.md) |

## Quick Start

Python 3.10+ is required (Python 3.11+ recommended for `LABBench2`). Install only the extras needed for your target track:

```bash
python3 -m venv .venv
source .venv/bin/activate

pip install -e '.[science]'    # LABBench2 + BioMysteryBench
# pip install -e '.[research]' # BrowseComp, DeepSearch-QA, GAIA, HLE
# pip install -e '.[frontier]' # Frontier-CS
# pip install -e '.[all]'      # All Python dependencies

python3 evaluate.py doctor
python3 evaluate.py list
```

Copy [scripts/configs/model.env.example](scripts/configs/model.env.example) to `.env`, configure your OpenAI-compatible model endpoint, external judge endpoint, and tool keys (`SERPER_API_KEY`, `JINA_API_KEY`, and `HF_TOKEN` for gated datasets), then load it:

```bash
cp scripts/configs/model.env.example .env
set -a; source .env; set +a
```

Every command supports `--dry-run` to preview the exact execution plan without credentials or network calls. API keys are passed via private environment variables and stripped from `python_execute` sandboxes.

## Running Evaluations

### 1. Scientific Research (`LABBench2` & `BioMysteryBench`)

Both suites evaluate any OpenAI-compatible `Chat Completions` + `tool_calls` endpoint using **Serper** (`web_search`) and **Jina Reader** (`browse_url`).

**LABBench2** — 2,540 multimodal literature, figure-cropping, and sequence/cloning tasks across 19 splits (`dev31`, `test362`, `full2540`; max 60 turns; programmatic sequence/cloning validators + LLM judge via `HybridEvaluator`). Full details: [evaluation/labbench2/README.md](evaluation/labbench2/README.md).

```bash
python3 evaluate.py download labbench2          # optional: prefetch HF dataset, public GCS files & Go PCR binary
python3 evaluate.py labbench2 check-tools       # verify Python sandbox + Serper + Jina + Europe PMC
python3 evaluate.py labbench2 --panel dev31 --parallel 8 --save-path runs/labbench2/dev31
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540
```

**BioMysteryBench** — 90 end-to-end bioinformatics investigations (`73 Easy` + `17 Hard`; single pass, max 120 steps; isolated Python/R/Bioconductor Conda sandbox + `SciAgent-Skills` + binary rubric judge). Full details: [evaluation/biomystery/README.md](evaluation/biomystery/README.md).

```bash
bash evaluation/biomystery/setup_agent_env.sh   # build isolated bioinformatics Conda env & clone SciAgent-Skills
HF_TOKEN=... python3 evaluate.py download biomystery
python3 evaluate.py biomystery check-tools      # verify Serper + Jina + NCBI connectivity
python3 evaluate.py biomystery all --num-workers 12 --save-path runs/biomystery
```

### 2. Deep Research (`BrowseComp`, `DeepSearch-QA`, `GAIA`, `HLE`)

Prepare datasets via the built-in download recipes and evaluate under the shared deep-research profile (10 outer rounds, 300 calls/round, 1,500 total call cap, confidence-tiered review; see [docs/evaluation/configuration.md](docs/evaluation/configuration.md)):

```bash
python3 evaluate.py download BrowseComp DeepSearch-QA
HF_TOKEN=... python3 evaluate.py download HLE GAIA-2023-validation-text-103

python3 evaluate.py BrowseComp --n 10 \
  --model YOUR_MODEL --base-url http://model.example/v1 \
  --tokenizer-path /path/to/tokenizer \
  --judge-model YOUR_JUDGE --judge-base-url http://judge.example/v1 \
  --judge-api-key-env JUDGE_API_KEY \
  --save-path runs/browsecomp-10
```

### 3. Algorithmic Coding & ML Engineering (`Frontier-CS` & `MLE-bench Lite`)

```bash
# Frontier-CS (C++17 checker via local Docker or SkyPilot judge)
python3 evaluate.py download algorithmic
python3 evaluate.py algorithmic 1 path/to/solution.cpp --backend docker

# MLE-bench Lite (containerized agent run + host grading)
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification --prepare
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification
MLE_BENCH=$HOME/mle-bench bash scripts/mle/grade.sh runs/<run-dir> leaf-classification
```

## Citation

```bibtex
@techreport{arex2026arex3,
  title       = {AREX-3: Advancing Long-Horizon Agents for Scientific Research},
  author      = {{AREX Team}},
  institution = {Beijing Academy of Artificial Intelligence (BAAI)},
  year        = {2026},
  url         = {https://vectorspacelab.github.io/AREX/}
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
