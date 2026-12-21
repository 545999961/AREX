<div align="center">
  <img src="assets/arex-official.png" alt="AREX" width="430">
  <h1>AREX 系列：面向科学研究、深度研究与工程的自进化长程智能体</h1>
  <p><strong>AREX Team · 北京智源人工智能研究院（BAAI）</strong></p>
  <p>
    <a href="https://arex-research.com"><img src="https://img.shields.io/badge/App-arex--research.com-0F766E" alt="AREX App"></a>
    <a href="https://huggingface.co/collections/BAAI/arex-3"><img src="https://img.shields.io/badge/AREX--3-Hugging%20Face-FFD21E?logo=huggingface&logoColor=111827" alt="AREX-3 模型"></a>
    <a href="https://huggingface.co/collections/BAAI/arex-2"><img src="https://img.shields.io/badge/AREX--2-Hugging%20Face-FFD21E?logo=huggingface&logoColor=111827" alt="AREX-2 模型"></a>
    <a href="https://huggingface.co/collections/BAAI/arex"><img src="https://img.shields.io/badge/AREX-Hugging%20Face-FFD21E?logo=huggingface&logoColor=111827" alt="AREX 模型"></a>
  </p>
  <p>
    <a href="https://arxiv.org/abs/2607.21461"><img src="https://img.shields.io/badge/AREX%20%E8%AE%BA%E6%96%87-arXiv%3A2607.21461-B31B1B" alt="AREX 论文"></a>
    <a href="https://arxiv.org/abs/2609.38288"><img src="https://img.shields.io/badge/AREX--2%20%E8%AE%BA%E6%96%87-arXiv%3A2609.38288-B31B1B" alt="AREX-2 论文"></a>
    <a href="README.md"><img src="https://img.shields.io/badge/Docs-English-2563EB" alt="English Documentation"></a>
  </p>
</div>

**AREX** 是北京智源人工智能研究院（BAAI）研发的自进化（Self-Improving）长程智能体系列。围绕 **AREX**、**AREX-2** 与 **AREX-3** 三代模型，我们系统探索智能体如何在长周期任务中持续验证中间状态、反思修正方向并将测试时计算转化为更优解，覆盖**开放式科学研究**、**深度网络研究**、**算法编程**与**机器学习工程**四大方向。

本仓库是 AREX 系列的统一官方代码库与可复现评测套件，涵盖三代论文涉及的八大核心评测基准（`LABBench2`、`BioMysteryBench`、`BrowseComp`、`HLE`、`GAIA`、`DeepSearch-QA`、`Frontier-CS` 与 `MLE-bench Lite`）。

- 📚 [数据集与评分协议](data/README.md) — 各评测基准的数据准备、工具链、Prompt 与判分标准。
- ⚙️ [配置说明](docs/evaluation/configuration.zh-CN.md) — 统一环境变量、默认协议参数与 CLI 选项。
- 🧪 [实验运行脚本](scripts/README.md) — 科学研究、深度研究、算法题与 MLE 评测启动脚本。
- 🇬🇧 [English](README.md) — English overview, release timeline, and evaluation guide.

---

## 发布动态与演进时间线

- **`[2026.12]` 发布 AREX-3** — *AREX-3: Advancing Long-Horizon Agents for Scientific Research*（[Hugging Face 模型](https://huggingface.co/collections/BAAI/arex-3)）
  - 推出 **AREX-3（27B）**，将智能体测试时自进化能力从具备显式环境反馈的任务拓展至测试时无正确性反馈信号的**开放式科学研究**场景。
  - 提出**内生自验证（Endogenous Self-Verification）**机制——融合程序化断言与 *in silico* 模拟验证、基于局部裁切放大的高分辨率多模态图表核查、以及跨论文/专利/生信数据库的多源交叉验证——并在包含主动核查与错误恢复的多域轨迹上采用**关键步骤监督（Key-Step Supervision）**进行后训练。
  - 在科学评测基准 **LABBench2（76.1）** 与 **BioMysteryBench（73.3）** 上以 27B 参数规模达到前沿水平，同时在全部深度研究与工程基准上追平或超越 AREX-2（**BrowseComp 85.7**、**HLE 56.6**、**GAIA 93.2**、**DeepSearchQA 94.5**、**Frontier-CS 73.9**、**MLE-Lite 81.8**）。
  - 开源模型无关的 **[`LABBench2`](evaluation/labbench2/README.zh-CN.md)** 与 **[`BioMysteryBench`](evaluation/biomystery/README.zh-CN.md)** 完整配置与自动化评测套件。
- **`[2026.09]` 发布 AREX-2** — *AREX-2: Advancing Self-Improving Agents through Long-Horizon Reflective Tasks*（[论文](https://arxiv.org/abs/2609.38288) · [Hugging Face 模型](https://huggingface.co/collections/BAAI/arex-2) · [项目主页](https://vectorspacelab.github.io/AREX-2/)）
  - 推出 **AREX-2（27B）**，从反馈明确的机器学习工程与算法编程环境中合成长程改进轨迹，在模型内部学习**长程反思（Long-Horizon Reflection = Reflection + Long-Horizon Execution）**能力。
  - 在 **MLE-bench Lite（81.8）** 与 **Frontier-CS（70.7）** 上取得领先成绩，并零样本迁移至深度研究（**BrowseComp 84.0**、**HLE 52.6**、**GAIA 92.2**、**DeepSearchQA 93.8**）。
- **`[2026.07]` 发布 AREX** — *AREX: Towards a Recursively Self-Improving Agent for Deep Research*（[论文](https://arxiv.org/abs/2607.21461) · [Hugging Face 模型](https://huggingface.co/collections/BAAI/arex) · [项目主页](https://vectorspacelab.github.io/arex-model/) · [在线应用](https://arex-research.com)）
  - 推出 **AREX-Base（122B-A10B MoE）** 与 **AREX-Turbo（4B）**，基于多约束信息检索中的“发现-验证不对称性”提出**递归自进化（Recursive Self-Improvement, RSI）**双层研究循环与自主上下文压缩更新工具（Autonomous Context Update）。

---

## AREX 系列总览与核心结果（Figure 1）

| 发布时间 | 版本 | 参数规模（基座模型） | 核心方法 | 覆盖评测场景 | 相关链接 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **2026.12** | **AREX-3** | **27B**（`Qwen3.8-27B`） | 内生自验证（Endogenous Self-Verification）+ 关键步骤监督 | 科学研究（`LABBench2`、`BioMysteryBench`）、深度研究、算法与 MLE 工程 | [HF 模型](https://huggingface.co/collections/BAAI/arex-3) |
| **2026.09** | **AREX-2** | **27B**（`Qwen3.8-27B`） | 长程反思（Reflection + Long-Horizon Execution） | 机器学习工程（`MLE-Lite`）、算法编程（`Frontier-CS`）、深度研究 | [arXiv:2609.38288](https://arxiv.org/abs/2609.38288) · [HF 模型](https://huggingface.co/collections/BAAI/arex-2) · [主页](https://vectorspacelab.github.io/AREX-2/) |
| **2026.07** | **AREX** | **122B-A10B MoE** 与 **4B**（`Qwen3.5`） | 递归自进化（RSI）双层循环 + 自主上下文更新 | 多约束深度研究（`BrowseComp`、`WideSearch`、`GAIA`、`HLE`、`DSQA`、`xbench`） | [arXiv:2607.21461](https://arxiv.org/abs/2607.21461) · [HF 模型](https://huggingface.co/collections/BAAI/arex) · [主页](https://vectorspacelab.github.io/arex-model/) |

### AREX-3（2026.12）— 科学研究、深度研究与工程综合表现

![AREX-3 benchmark results](assets/performance/arex-v3-benchmark-results.svg)

> **Figure 1（AREX-3）**：**AREX-3（27B）** 在科学研究（**LABBench2 76.1**、**BioMysteryBench 73.3**）、深度研究（**BrowseComp 85.7**、**HLE 56.6**；正文全表另含 **GAIA 93.2** 与 **DeepSearchQA 94.5**）以及编程与机器学习工程（**Frontier-CS 73.9**、**MLE-Lite 81.8**）上的评测结果。（[矢量 PDF](assets/performance/arex-v3-benchmark-results.pdf)）

### AREX-2（2026.09）— 长程反思工程与深度研究迁移表现

![AREX-2 benchmark results](assets/performance/arex-v2-benchmark-results.svg)

> **Figure 1（AREX-2）**：**AREX-2（27B）** 在六项代表性基准上的评测结果（**BrowseComp 84.0**、**HLE 52.6**、**Frontier-CS 70.7**、**DeepSearchQA 93.8**、**GAIA 92.2**、**MLE-bench Lite 81.8**）。（[矢量 PDF](assets/performance/arex-v2-benchmark-results.pdf)）

### AREX（2026.07）— 递归自进化深度研究表现

![AREX benchmark results](assets/performance/arex-v1-benchmark-results.svg)

> **Figure 1（AREX）**：**AREX-Base（122B-A10B）** 与 **AREX-Turbo（4B）** 在六项深度研究与工具调用基准上的评测结果（**BrowseComp 82.5 / 70.7**、**GAIA 85.4 / 81.6**、**xbench-2510 71.0 / 57.0**、**DeepSearchQA 89.9 / 78.5**、**WideSearch 82.0 / 68.5**、**HLE 52.4 / 40.6**）。（[矢量 PDF](assets/performance/arex-v1-benchmark-results.pdf)）

---

## 仓库目录结构

```text
AREX/
├── evaluate.py          # 统一顶层评测 CLI（覆盖科学研究、深度研究、算法题与 MLE 四大方向）
├── assets/
│   ├── performance/     # AREX、AREX-2、AREX-3 三代 Figure 1 矢量 PDF 与 SVG 结果图
│   └── site/            # 静态项目展示主页
├── data/
│   ├── science/         # LABBench2 与 BioMysteryBench 数据协议及配置清单
│   ├── research/        # BrowseComp、DeepSearch-QA、GAIA、HLE 的配置、Prompt 与 Judge 适配器
│   ├── algorithmic/     # Frontier-CS 题库组织结构与评分协议说明
│   └── catalog.json     # 内置自动下载与准备清单
├── evaluation/
│   ├── arex_eval/       # 顶层 CLI 实现、数据集校验与各方向调度后端
│   ├── labbench2/       # LABBench2 独立模型无关多模态与混合判分评测套件（全集 2,540 题）
│   ├── biomystery/      # BioMysteryBench 独立模型无关生信端到端评测套件（全集 90 题）
│   ├── research/        # 统一深度研究评测器与 HLE 专用适配器
│   ├── frontier/        # Frontier-CS 评测器、Docker/SkyPilot Judge 服务与 Harbor/Pi 配置
│   ├── mle/             # MLE-bench Lite 智能体运行框架与宿主机评分脚本
│   └── vendor/harbor/   # Frontier-CS 实验固定的 Harbor 快照
├── scripts/
│   ├── configs/         # 统一本地环境变量模板（model.env.example）
│   ├── science/         # LABBench2 与 BioMysteryBench 快捷启动脚本
│   ├── research/        # 四个深度研究数据集快捷启动脚本
│   ├── algorithmic/     # Frontier-CS 评测与并发实验脚本
│   └── mle/             # MLE-bench Lite 数据准备、运行、判分与汇总脚本
└── docs/evaluation/     # 中英文详细配置与计分文档
```

评测题库数据、生信 Conda 运行环境、API 凭据与评测输出均保留在 Git 之外（详见 `.gitignore`）。

---

## 安装与环境配置

要求 Python 3.10+（运行 `LABBench2` 推荐 Python 3.11+）。可按所需评测方向按需安装依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate

pip install -e '.[science]'     # LABBench2 + BioMysteryBench（AREX-3 引入的两个科学基准）
# pip install -e '.[labbench2]' # 仅安装 LABBench2 依赖
# pip install -e '.[biomystery]'# 仅安装 BioMysteryBench 控制端依赖
# pip install -e '.[research]'  # BrowseComp、DeepSearch-QA、GAIA、HLE
# pip install -e '.[frontier]'  # Frontier-CS
# pip install -e '.[all]'       # 安装全部 Python 依赖

python3 evaluate.py doctor
python3 evaluate.py list
```

将[环境变量模板](scripts/configs/model.env.example)复制为 `.env`，填入待测模型的 OpenAI 兼容端点、外部 Judge 端点以及工具密钥（`SERPER_API_KEY`、`JINA_API_KEY` 及受控数据集所需的 `HF_TOKEN`），加载一次即可跨各评测方向复用：

```bash
cp scripts/configs/model.env.example .env
# 编辑 .env 后加载：
set -a; source .env; set +a
```

> **安全与可复现说明**：`--api-key-env` 与 `--judge-api-key-env` 仅传递环境变量名称而非密钥明文；在启动 `python_execute` 代码沙盒时会自动剥离所有 API 密钥环境变量。所有命令均支持 `--dry-run` 离线查看展开后的完整执行计划。

---

## 1. 科学研究基准评测（`LABBench2` 与 `BioMysteryBench`）

**AREX-3** 引入的两套科学基准均为**零硬编码、模型无关**设计（支持任意兼容 OpenAI `Chat Completions` + `tool_calls` 的 SGLang、vLLM 或云端推理端点），并统一使用 **Serper Google Search API**（`web_search`）与 **Jina Reader API**（`browse_url`）。

### 1.1 LABBench2（全集 2,540 题 / 19 个 `tag/mode` 组合）

[`evaluation/labbench2/`](evaluation/labbench2/README.zh-CN.md) 覆盖全部 19 个官方 `tag/mode` 组合（1,912 个唯一题目 ID，内置 `dev31` 快速验证集、`test362` 分层子集与 `full2540` 官方全集，单题最多 60 轮交互）：

- **多模态与生信工具链**：`web_search`（Serper 搜索 + 防题库泄漏过滤）、`browse_url`（普通网页经 Jina Reader 转 Markdown；PDF、论文插图、`.xlsx`/`.zip` 补充材料、`.fasta`/`.gb`/`.pdb` 序列结构文件及 NCBI / Europe PMC / UniProt / Ensembl / ClinicalTrials.gov 官方生信 REST API 自动直连保存至沙盒 `downloads/` 并以视觉帧回传插图）、`Read`（支持高分辨率 `dpi` 渲染 PDF 页面及回传 Python 局部裁切放大图像）、以及每题独立的断网隔离有状态 `python_execute` 沙盒（`auto` 自动优先使用 `bubblewrap`，无特权容器内无缝回退至断网脱敏 `subprocess`）。
- **官方混合评分器（`HybridEvaluator`）**：`cloning/*` 与 `seqqa2/*`（共 6 个组合）调用确定性生信程序化验证器（含 Go 编译的 PCR 扩增与 Gibson / GoldenGate / 酶切组装模拟器、Primer3 / Biopython 序列属性校验，无需外部 LLM Judge）；其余 13 个文献、专利、临床试验、数据库与多模态图表组合由外部 `JUDGE_MODEL` 判分。

```bash
# 可选：预先缓存 Hugging Face 题库（EdisonScientific/labbench2）、公开 GCS 附件并校验/编译 Go PCR 模拟器
python3 evaluate.py download labbench2

# 预检本地 Python 沙盒 + Serper + Jina + Europe PMC 连通性
python3 evaluate.py labbench2 check-tools

# 离线查看执行计划（不发起任何网络请求）
python3 evaluate.py labbench2 --panel full2540 --dry-run

# 先跑 dev31（31 题）快速冒烟验证，再跑 full2540（2,540 题）完整评测
python3 evaluate.py labbench2 --panel dev31 --parallel 8 --save-path runs/labbench2/dev31
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540

# 断点续跑已完成组合 / 仅针对失败的 LLM Judge 项增量重评（不重跑被测模型）
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540 --resume
python3 evaluate.py labbench2 rescore --save-path runs/labbench2/full2540
```

最终汇总成绩单与清单完整性校验保存在输出目录下的 `summary.json`、`summary.md` 与 `RESULT_VALIDATION.json`。多模态服务部署建议、系统依赖（Go 1.21+ / `bubblewrap`）与独立脚本用法详见 **[evaluation/labbench2/README.zh-CN.md](evaluation/labbench2/README.zh-CN.md)**。

### 1.2 BioMysteryBench（全集 90 题：73 Easy + 17 Hard）

[`evaluation/biomystery/`](evaluation/biomystery/README.zh-CN.md) 针对 90 道匿名化真实生物信息学分析任务采用单次标准协议（`max_passes=1`、`max_steps=120`、`max_completion_tokens=32768`）：

- **生信执行环境与工具链**：`web_search`（Serper）、`browse_url`（Jina Reader）、在独立生信 `agent` Conda 环境中执行有状态代码的 `python_execute`（预装 Python 3.11、R 4.3/Bioconductor `DESeq2`/`edgeR`/`limma`/`Biostrings` 以及 `samtools`/`bcftools`/`bedtools`/`bwa`/`bowtie2`/`blast`/`seqtk`/`biopython`/`pysam`，支持 OOM 自动重启恢复与密钥隔离），以及按需检索 [`SciAgent-Skills`](https://github.com/jaechang-hits/SciAgent-Skills) 的 `read_skill`。
- **评分协议**：二元（`0`/`1`）Rubric LLM Judge，`Easy`（73 题）与 `Hard`（17 题）共享并发池推进，运行期间通过 `LiveJudge` 实时刷新 `SUMMARY_LIVE.md`，结束后输出包含 `Easy`、`Hard` 与 `Full90` 总正确率（`accuracy_full_lb_pct`）的 `judge_all.json` 与 `SUMMARY_ALL.md`。

```bash
# 1. 一键构建生信 agent Conda 环境（无 conda 时自动下载便携版 micromamba，无需 root）并拉取 SciAgent-Skills
bash evaluation/biomystery/setup_agent_env.sh

# 2. 在 https://huggingface.co/datasets/Anthropic/BioMysteryBench-full 同意评测使用条款后下载 90 题数据包
export HF_TOKEN="hf_..."
python3 evaluate.py download biomystery

# 3. 预检 Serper + Jina + NCBI 网络连通性
python3 evaluate.py biomystery check-tools

# 4. 执行单次 90 题完整推理与实时/终态 Judge 判分
python3 evaluate.py biomystery all --num-workers 12 --save-path runs/biomystery
```

子模式（仅推理 `infer`、单独重跑判分 `judge`、单跑 `easy`/`hard`、单题冒烟测试）及路径自定义环境变量（`BMB_DATA_ROOT`、`BMB_AGENT_ENV_PREFIX`、`SCIAGENT_SKILLS_DIR`）详见 **[evaluation/biomystery/README.zh-CN.md](evaluation/biomystery/README.zh-CN.md)**。

---

## 2. 深度研究基准评测（`BrowseComp`、`DeepSearch-QA`、`GAIA`、`HLE`）

使用内置下载配方准备四个深度研究数据集：

```bash
python3 evaluate.py download BrowseComp
python3 evaluate.py download DeepSearch-QA
python3 evaluate.py download HLE                            # 需要 HF_TOKEN 与数据集访问权限
python3 evaluate.py download GAIA-2023-validation-text-103  # 需要 HF_TOKEN 与数据集访问权限
python3 evaluate.py download --list
```

BrowseComp、GAIA、HLE 与 DeepSearch-QA 默认共享统一评测配置（`--profile auto`：1 并发、最多 10 轮外层循环、每轮最多 300 次调用、单题总计最多 1,500 次调用、启用 `95/90` 分档 confidence review；完整参数表见[配置说明](docs/evaluation/configuration.zh-CN.md#四个核心深度研究数据集的默认参数)）：

```bash
python3 evaluate.py BrowseComp --n 1 --dry-run

python3 evaluate.py BrowseComp --n 10 \
  --model YOUR_MODEL --base-url http://model.example/v1 \
  --tokenizer-path /path/to/tokenizer \
  --judge-model YOUR_JUDGE --judge-base-url http://judge.example/v1 \
  --judge-api-key-env JUDGE_API_KEY \
  --save-path runs/browsecomp-10
```

逐数据集输入字段、Prompt 与评分器定义位于 `data/research/<dataset>/`，总表见 [data/README.md](data/README.md)。

---

## 3. 算法编程与机器学习工程评测（`Frontier-CS` 与 `MLE-bench Lite`）

### 3.1 Frontier-CS 算法题评测

Judge 服务源码位于 `evaluation/frontier/judge/`，题库与运行产物位于 `data/algorithmic/`：

```bash
python3 evaluate.py download algorithmic
python3 evaluate.py algorithmic 1 path/to/solution.cpp --backend docker
```

C++17 评测协议与 `scoreRatio` / `scoreRatioUnbounded` 指标说明见 [data/algorithmic/README.md](data/algorithmic/README.md) 与 [scripts/algorithmic/README.md](scripts/algorithmic/README.md)。

### 3.2 MLE-bench Lite 评测

```bash
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification --prepare
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification
MLE_BENCH=$HOME/mle-bench bash scripts/mle/grade.sh runs/<run-dir> leaf-classification
```

最终有效提交状态与奖牌率以宿主机评分脚本输出的 `grade.log` 为准，详细说明见 [scripts/mle/README.md](scripts/mle/README.md) 与 `evaluation/mle/`。

---

## 引用（Citation）

如果 AREX 系列模型或本评测套件对你的研究有帮助，欢迎引用：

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
