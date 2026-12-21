# LABBench2 纯净评测套件

🇬🇧 [English](README.md)

本目录提供 **LABBench2**（全集 **2,540** 道模式评测用例，覆盖 **19** 个官方 `tag/mode` 组合、**1,912** 个唯一题目 ID；同时内置 `test362` 分层评测集与 `dev31` 快速验证集）的独立、模型无关、多模态与工具调用评测代码及测试脚本。

- **模型无关**：支持任意兼容 OpenAI `Chat Completions`（含 `tool_calls` 与多模态 `image_url`）的推理服务（如 SGLang、vLLM、OpenAI API 等），无任何硬编码模型名称或内网路径。
- **完整多模态与生信工具链**：
  - `web_search`：使用 **Serper Google Search API**（`https://google.serper.dev/search`，环境变量 `SERPER_API_KEY`）。
  - `browse_url`：对普通网页使用 **Jina Reader API**（`https://r.jina.ai/<url>`，环境变量 `JINA_API_KEY`）读取 Markdown；对 PDF、论文插图、补充材料表格（`.xlsx`/`.zip`）、序列/结构文件（`.fasta`/`.gb`/`.pdb`）以及 NCBI E-utilities、Europe PMC、UniProt、Ensembl、ClinicalTrials.gov v2、bioRxiv 等官方生信 REST API 自动直连下载原始文件至 Python 沙盒 `downloads/` 目录，并自动将下载的插图以多模态视觉帧回传模型。
  - `Read`：支持读取题目附件、已下载文件以及模型在 Python 沙盒中局部裁切放大的图像（如 `crop.png`），并支持按页按指定高分辨率（如 `page=N, dpi=220`）渲染并回传 PDF 页面视觉图像。
  - `python_execute`：每道题独立的有状态、断网隔离 Python 解释器（`auto` 自动优先使用 `bubblewrap` 命名空间隔离，若无 `bwrap` 或处于无特权容器内则自动无缝降级为断网隔离 `subprocess`，并剥离所有 API 密钥环境变量）。
- **官方混合评分器（`HybridEvaluator`）**：
  - `cloning/*` 与 `seqqa2/*`（共 6 个组合）：调用确定性生信程序化验证器（含 Go 编译的高通量 PCR 扩增与 Gibson / GoldenGate / 酶切组装模拟器、Primer3 / Biopython 序列属性校验），无需外部 LLM Judge。
  - 其余 13 个文献、专利、临床试验、数据库与多模态图表组合：使用独立配置的 `JUDGE_MODEL` / `JUDGE_BASE_URL` / `JUDGE_API_KEY` 进行结构化语义 / 精确匹配 / 召回率判分。

## 1. 目录结构

```text
labbench2/
├── README.md                  # 本文档
├── requirements.txt           # Python 运行与评测依赖清单
├── prefetch_dataset.py        # 预下载缓存 Hugging Face 题库、GCS 公开附件并编译 Go PCR 模拟器
├── check_tools.py             # Python 沙盒 + Serper 搜索 + Jina 网页读取 + Europe PMC 连通性预检
├── evaluate_labbench2.py      # 统一评测总入口（支持 eval / check-tools / rescore / summarize）
├── run_eval.sh                # 模型无关的一键评测脚本
├── test_labbench2_clean.py    # 离线单元测试与纯净度校验
├── manifests/
│   ├── dev31.json             # 31 题快速链路验证面板
│   ├── test362.json           # 362 题分层评测面板（覆盖全部 19 个 tag/mode 组合）
│   └── full2540.json          # 2,540 题官方全集面板（19 个 tag/mode 全部可用题目）
└── evaluation/
    ├── harness/               # LABBench2 官方题库加载器与混合评分器（含 cloning / seqqa2 验证器）
    └── runner/remote_eval/
        ├── tool_runner.py     # 多轮工具调用与多模态 Agent Runner（Serper + Jina + 沙盒）
        ├── run_matrix.py      # 19 组合并发调度、断点续跑与自动失败重试驱动
        ├── rescore_reports.py # 失败 Judge 增量补评工具（不重跑被测模型）
        └── summarize_matrix.py# 汇总生成 summary.json 与 summary.md
```

## 2. 环境安装与依赖配置

### 2.1 Python 依赖（推荐 Python 3.11+）

```bash
cd evaluation/labbench2
pip install -r requirements.txt
```

### 2.2 系统级可选与专项依赖

1. **Go 1.25+（用于非 `linux/amd64` 架构下 `cloning/*` 组合的 PCR 模拟器编译）**：
   - 仓库内已附带 Linux `x86_64` 预编译二进制（`evaluation/harness/src/labbench2/cloning/_go/bin/primers-linux-amd64`）。
   - 若在 macOS、`arm64` 或其他架构运行 `cloning/*` 题目，请安装 Go 1.25+（或支持自动拉取 `go.mod` 工具链的 Go 版本），`prefetch_dataset.py` 或首次评测时会自动从 `primers.go` 本地编译对应架构二进制。
2. **`bubblewrap`（可选，用于强化 Linux 下 `python_execute` 沙盒隔离）**：
   - Ubuntu / Debian 可执行 `sudo apt install bubblewrap`。
   - 默认 `LABBENCH_TOOL_SANDBOX_BACKEND=auto` 会自动探测 `bwrap` 是否可用；若宿主机未安装 `bwrap` 或在受限 Docker 容器内无法创建 user namespace，会自动回退至拦截 Python socket 且脱敏环境变量的 `subprocess` 模式。

## 3. 数据集下载与附件缓存

LABBench2 官方题库托管于 Hugging Face 公开仓库 [`EdisonScientific/labbench2`](https://huggingface.co/datasets/EdisonScientific/labbench2)，题目附件（PDF、图表图像、序列文件）与 `cloning`/`seqqa2` 参考验证文件托管于公开 Google Cloud Storage 桶 `gs://labbench2-data-public`（无需 GCP 账号认证）。

虽然评测运行时会自动按需下载并缓存所需文件，但高并发正式评测前强烈建议先执行预热脚本一次性缓存到本地（默认路径 `~/.cache/labbench2`，可通过 `LABBENCH2_CACHE_DIR` 自定义）：

```bash
# 预下载并缓存完整 full2540 题库、全部 GCS 公开附件与验证器参考文件，并校验 Go PCR 模拟器
python3 prefetch_dataset.py --panel full2540 --workers 8

# 若仅需先跑 dev31 快速测试，可只预热 dev31 所需附件
python3 prefetch_dataset.py --panel dev31 --workers 8
```

## 4. 服务与 API 密钥配置

可在仓库根目录或本目录创建 `.env`（参考 `../../scripts/configs/model.env.example`），或直接通过环境变量传入：

| 环境变量 | 说明 |
|---|---|
| `MODEL_NAME` | **必填**。待测模型在 OpenAI 兼容服务端注册的模型名称 |
| `OPENAI_BASE_URL` | 待测模型接口地址（默认 `http://127.0.0.1:8000/v1`） |
| `OPENAI_API_KEY` | 待测模型 API Key（本地 SGLang/vLLM 可填 `EMPTY`） |
| `SERPER_API_KEY` | **必填**。[Serper.dev](https://serper.dev/) API Key，供 `web_search` 使用 |
| `JINA_API_KEY` | 推荐配置。[Jina Reader](https://jina.ai/reader/) API Key，供 `browse_url` 高并发抓取网页 Markdown |
| `JUDGE_MODEL` | LLM Judge 模型名（默认 `gpt-4.1`；也支持 `anthropic:claude-sonnet-4-5` 等规格） |
| `JUDGE_BASE_URL` | LLM Judge OpenAI 兼容接口地址（默认 `https://api.openai.com/v1`，与被测模型地址完全解耦） |
| `JUDGE_API_KEY` | **判分必填**。LLM Judge 接口密钥（不会暴露给 `python_execute` 子进程） |

> **多模态模型服务提示**：LABBench2 包含 `figqa2-img/file`、`figqa2-pdf/file`、`tableqa2-img/file`、`tableqa2-pdf/file` 等视觉图表题，并支持工具调用期间动态回传局部放大图像。若评测开源多模态模型（如通过 SGLang / vLLM 部署），请以多模态模式启动推理服务并开启对应的 `--tool-call-parser`（推荐上下文窗口 `>= 131072`）。

## 5. 如何运行测试

### 5.1 离线单元测试与 Dry-Run 计划检查

```bash
# 运行离线单元测试（校验题集清单完整性、Serper/Jina 适配、沙盒隔离及零私有配置残留）
python3 -m unittest test_labbench2_clean.py -v

# Dry-Run 检查评测计划（不发起任何网络或模型请求）
MODEL_NAME="your-model-name" PANEL=full2540 bash run_eval.sh --dry-run
```

### 5.2 工具与沙盒连通性预检

```bash
export SERPER_API_KEY="your_serper_api_key"
export JINA_API_KEY="your_jina_api_key"
bash run_eval.sh check-tools
```

输出 `"status": "TOOLS_READY"` 即表明本地 Python 隔离沙盒、Serper 搜索、Jina 网页读取及 Europe PMC 官方生信 API 均工作正常。

### 5.3 执行评测（`dev31` / `test362` / `full2540`）

```bash
export MODEL_NAME="your-served-model-name"
export OPENAI_BASE_URL="http://127.0.0.1:8000/v1"
export OPENAI_API_KEY="EMPTY"

export SERPER_API_KEY="your_serper_api_key"
export JINA_API_KEY="your_jina_api_key"

export JUDGE_MODEL="gpt-4.1"
export JUDGE_BASE_URL="https://api.openai.com/v1"
export JUDGE_API_KEY="your_judge_api_key"

# 1) 快速冒烟测试：31 题 dev31 面板
PANEL=dev31 PARALLEL=8 OUTPUT_DIR=./results/dev31 bash run_eval.sh

# 2) 标准分层子集：362 题 test362 面板（覆盖全部 19 个组合）
PANEL=test362 PARALLEL=16 OUTPUT_DIR=./results/test362 bash run_eval.sh

# 3) 官方全集评测：2,540 题 full2540 面板
PANEL=full2540 PARALLEL=16 OUTPUT_DIR=./results/full2540 bash run_eval.sh
```

**进阶用法**：
- **断点续跑**（自动跳过已完整生成的组合报告，仅补跑未完成项或失败项）：
  ```bash
  PANEL=full2540 PARALLEL=16 OUTPUT_DIR=./results/full2540 bash run_eval.sh --resume
  ```
- **仅评测指定单个或多个 `tag/mode` 组合**：
  ```bash
  PANEL=test362 OUTPUT_DIR=./results/seqqa2_only bash run_eval.sh --combo seqqa2/inject --combo cloning/file
  ```
- **单独重跑失败的 LLM Judge 评分（不重跑被测模型）**：
  ```bash
  OUTPUT_DIR=./results/full2540 bash run_eval.sh rescore
  ```

## 6. 输出文件与指标说明

评测输出目录（如 `./results/full2540/`）包含以下核心文件：

- `SUMMARY_LIVE.md`：评测运行期间每 15 秒自动刷新的实时完成数与即时正确率。
- `reports/<tag>/<mode>/report.json`（及 `.txt`）：全部 19 个 `tag/mode` 组合的详细逐题输出、耗时、Token 统计与 `HybridEvaluator` 判分理由。
- `tool_traces/*.json`：每道题完整的多轮工具调用轨迹审计日志（所有 API 密钥均自动脱敏）。
- `RESULT_VALIDATION.json`：基于冻结题集清单的完整性核验报告（检查是否有漏题、重复、任务失败或评分失败）。
- **`summary.json` / `summary.md`**：全矩阵最终汇总成绩单，包含总题数、各 `tag/mode` 分项得分、有效已评准确率（`accuracy_valid_scored`）以及全集下限准确率（`accuracy_lower_bound`）。
