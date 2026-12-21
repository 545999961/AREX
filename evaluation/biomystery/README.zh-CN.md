# BioMysteryBench 纯净评测套件

🇬🇧 [English](README.md)

本目录提供 **BioMysteryBench**（完整 90 题：**73 Easy + 17 Hard**）的独立、模型无关、单次全集评测代码与脚本。

- **模型无关**：支持任意兼容 OpenAI `Chat Completions`（含 `tool_calls`）的推理端点（如 SGLang、vLLM、OpenAI API 等），无任何硬编码模型名称或内部路径。
- **单次标准评测协议**：每个题目运行单条轨迹（`max_passes=1`、`max_steps=120`、`max_completion_tokens=32768`），Easy 与 Hard 在共享并发池中同时推进，并支持边推理边实时判分（`LiveJudge`）与终态汇总。
- **标准公网工具链**：
  - `web_search` 使用 **Serper Google Search API**（`https://google.serper.dev/search`）
  - `browse_url` 使用 **Jina Reader API**（`https://r.jina.ai/<url>`）读取网页 Markdown 并提取与目标相关的证据
  - `python_execute` 在预构建的生信 `agent` Conda 环境（Python 3.11 + R 4.3/Bioconductor + `samtools`/`bcftools`/`bwa`/`blast` 等 CLI 工具）中执行有状态代码，具备 OOM 自动重启保护与密钥隔离
  - `read_skill` 支持按需检索 `SciAgent-Skills` 生信工具使用配方

## 1. 目录结构

```text
biomystery/
├── README.md                  # 本文档
├── requirements.txt           # 评测控制端 Python 依赖
├── setup_agent_env.sh         # 一键构建生信 agent Conda 环境与克隆 SciAgent-Skills
├── download_dataset.py        # 从 Hugging Face 断点续传下载 90 题数据包与 CSV
├── check_tools.py             # Serper 搜索 + Jina 网页读取 + NCBI 连通性预检
├── evaluate_biomystery.py     # 统一评测与判分入口（支持 all / infer / judge / easy / hard）
├── run_eval.sh                # 模型无关的一键单次评测脚本
├── test_biomystery_clean.py   # 离线单元测试
└── biomystery_runtime/
    ├── harness.py             # Agent 多轮工具调用循环与 Serper/Jina/Python/Skill 执行器
    ├── runner_core.py         # 数据集校验、目录签名与进程调度
    ├── judge.py               # 二元 Rubric Judge 评分与 Full90 汇总报告生成
    ├── live_judge.py          # 增量实时评分监控
    ├── answers.py             # 结构化与文本兜底答案解析
    └── shared_pool.py         # 跨 split 共享并发槽位锁
```

## 2. 环境安装与配置

### 2.1 安装评测控制端依赖

推荐使用 Python 3.10+ 虚拟环境运行控制端脚本：

```bash
cd evaluation/biomystery
pip install -r requirements.txt
```

### 2.2 构建生信代码执行环境（`env_agent`）与 `SciAgent-Skills`

`python_execute` 工具需要包含 `samtools`、`bcftools`、`bedtools`、`bwa`、`bowtie2`、`blast`、`seqtk`、`biopython`、`pysam` 以及 `R 4.3 + DESeq2/edgeR/limma/Biostrings` 等生信软件包的独立环境；`read_skill` 工具需要 [SciAgent-Skills](https://github.com/jaechang-hits/SciAgent-Skills) 技能库。

直接运行一键构建脚本（无需 root 权限，若机器未装 `micromamba`/`mamba`/`conda` 会自动下载便携版 `micromamba`）：

```bash
bash setup_agent_env.sh
```

构建完成后默认生成：
- `./env_agent`（可通过环境变量 `BMB_AGENT_ENV_PREFIX` 指定已有路径）
- `./skills`（可通过环境变量 `SCIAGENT_SKILLS_DIR` 指定已有路径）

## 3. 数据集下载与放置

BioMysteryBench 官方全集位于 Hugging Face 受控评测仓库 [`Anthropic/BioMysteryBench-full`](https://huggingface.co/datasets/Anthropic/BioMysteryBench-full)（共 90 题：73 道 `human_solvable=yes` 即 Easy，17 道 `human_solvable=no` 即 Hard）。

1. 登录 Hugging Face 并在上述数据集主页同意仅限评测使用条款（Gated Dataset Terms）。
2. 导出具有读取权限的 `HF_TOKEN`，运行下载脚本：

```bash
export HF_TOKEN="hf_xxxxxxxxxxxxxxxxxxxxxxxxx"
python3 download_dataset.py --output-dir ./data --workers 4 --verify-zip
```

下载完成后（或手动放置已有数据时），`./data` 目录结构如下：

```text
data/
├── biomysterybench_full90.csv   # 含列: id, question, answer_rubric, allowed_domains, human_solvable
└── data_full/
    ├── <problem_id_1>.zip
    ├── <problem_id_2>.zip
    └── ... (共 90 个非空 .zip 数据包)
```

> 若数据集存放在其他位置，只需设置 `export BMB_DATA_ROOT=/path/to/data`（或分别设置 `BMB_DATASET_CSV` 与 `BMB_ARCHIVES_DIR`）。

## 4. 服务与 API 密钥配置

运行评测前请准备以下环境变量（也可写入仓库根目录的 `.env` 文件中，详见 `../../scripts/configs/model.env.example`；注：推理服务端需同时提供 `/models` 列表接口并返回待测 `MODEL_NAME`）：

| 环境变量 | 说明 |
|---|---|
| `MODEL_NAME` | **必填**。待测模型在推理服务端注册的模型名（无需硬编码在脚本中） |
| `OPENAI_BASE_URL` | 待测模型 OpenAI 兼容接口地址（如 `http://127.0.0.1:8000/v1`） |
| `OPENAI_API_KEY` | 待测模型 API Key（本地 SGLang/vLLM 可填 `EMPTY`） |
| `SERPER_API_KEY` | **必填**。[Serper.dev](https://serper.dev/) API Key，供 `web_search` 调用 |
| `JINA_API_KEY` | 推荐配置。[Jina Reader](https://jina.ai/reader/) API Key，供 `browse_url` 高并发读取网页 Markdown |
| `JUDGE_MODEL` | Judge 判分模型名称（默认 `gpt-4.1`，也可设为 `deepseek-chat` 等任意兼容模型） |
| `JUDGE_BASE_URL` | Judge OpenAI 兼容接口地址（默认 `https://api.openai.com/v1`） |
| `JUDGE_API_KEY` | **判分必填**。Judge 接口密钥（在传给被测模型子进程前会自动剥离，防止泄漏） |

> **本地推理服务启动参考（以 SGLang 为例）**：
> 若评测支持原生思考与工具调用的开源模型，建议开启对应的 `--reasoning-parser` 与 `--tool-call-parser`（例如 `--context-length 262144`）。

## 5. 如何运行测试

### 5.1 离线代码自检与 Dry-Run

```bash
# 运行离线单元测试（验证 Serper/Jina 接口适配、Python 解释器隔离及无内部路径残留）
python3 -m unittest test_biomystery_clean.py -v

# 查看评测配置计划（不发起任何网络请求）
MODEL_NAME="your-model-name" bash run_eval.sh all --dry-run
```

### 5.2 工具连通性预检（Serper + Jina + NCBI）

```bash
export SERPER_API_KEY="your_serper_api_key"
export JINA_API_KEY="your_jina_api_key"
bash run_eval.sh check-tools
```

输出 `"status": "TOOLS_READY"` 即表示搜索、网页访问及生信公开数据库网络连通正常。

### 5.3 执行单次完整 90 题评测（推理 + 实时判分 + 终态汇总）

```bash
export MODEL_NAME="your-served-model-name"
export OPENAI_BASE_URL="http://127.0.0.1:8000/v1"
export OPENAI_API_KEY="EMPTY"

export SERPER_API_KEY="your_serper_api_key"
export JINA_API_KEY="your_jina_api_key"

export JUDGE_MODEL="gpt-4.1"
export JUDGE_BASE_URL="https://api.openai.com/v1"
export JUDGE_API_KEY="your_judge_api_key"

# 并发数可通过 NUM_WORKERS 调整（默认 12），结果输出至 OUTPUT_ROOT（默认 ./results）
NUM_WORKERS=12 OUTPUT_ROOT=./results bash run_eval.sh all
```

**常用子模式**：
- **仅运行模型推理（暂不调用 Judge）**：
  ```bash
  bash run_eval.sh infer
  ```
- **对已完成的推理结果单独运行/重跑 Judge 评分**：
  ```bash
  bash run_eval.sh judge
  ```
- **单题快速冒烟测试（跑 1 道题验证端到端推理链路）**：
  ```bash
  python3 biomystery_runtime/harness.py \
    --model "${MODEL_NAME}" \
    --dataset ./data/biomysterybench_full90.csv \
    --data_dir ./data/data_full \
    --env_prefix ./env_agent \
    --skills_dir ./skills \
    --smoke_test
  ```

## 6. 输出文件与评测指标说明

评测结果保存在 `${OUTPUT_ROOT}/<model-name>-<hash>/` 下：

- `SUMMARY_LIVE.md` / `judge_live.json`：运行期间实时刷新的完成进度与即时得分快照。
- `easy/canonical.jsonl`、`hard/canonical.jsonl`：规整后的 73 道 Easy 与 17 道 Hard 完整多轮工具调用轨迹与最终提交答案。
- `easy/judge.json`、`hard/judge.json`：各 split 逐题判分明细（`score` 为 `1` 或 `0` 及判分理由）。
- **`judge_all.json` / `SUMMARY_ALL.md`**：最终官方汇总成绩单，包含：
  - **Easy 正确率**（分母 73）
  - **Hard 正确率**（分母 17）
  - **Full90 总正确率**（分母 90，`accuracy_full_lb_pct` 与已评口径 `accuracy_judged_pct`）
