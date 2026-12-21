# 配置说明

仓库顶层包装器为所有评测方向提供一致的参数约定，各评测器的专属高级参数可通过重复的
`--extra` 传入（或直接调用对应子目录脚本）。

## 常用参数

```text
# 深度研究数据集（BrowseComp、DeepSearch-QA、GAIA-2023-validation-text-103、HLE）
python3 evaluate.py DATASET [DATASET ...]
  --n / --num-tasks N       评测行数
  --start-index I           从零开始的起始行（默认 0）
  --mode direct|refine_summary|return
  --model NAME              服务商模型标识
  --api-key-env ENV_NAME    保存模型密钥的环境变量名
  --base-url URL            OpenAI 兼容模型端点
  --data-path PATH          覆盖单个数据集的输入
  --data-root PATH          准备好的数据根目录（默认 ./data/files）
  --save-path PATH          结果根目录（默认 runs/<timestamp>）
  --concurrency N           最大并发题数（profile 默认 1；其他情况为 4）
  --profile auto|default|research
  --extra FLAG              评测器高级参数，可重复

# 科学研究基准（LABBench2 与 BioMysteryBench，AREX-3 引入）
python3 evaluate.py labbench2 [eval|check-tools|rescore|summarize]
  --panel dev31|test362|full2540
  --combo TAG/MODE          仅运行指定组合（可重复）
  --parallel N              并发题数（默认 8）
  --max-turns N             单题最大交互轮数（默认 60）
  --model NAME --base-url URL --api-key-env ENV_NAME
  --judge-model NAME --judge-base-url URL --judge-api-key-env ENV_NAME
  --save-path PATH          输出目录（默认 runs/labbench2/<panel>）
  --resume                  断点续跑，跳过已完成组合

python3 evaluate.py biomystery [all|infer|easy|hard|judge|check-tools]
  --num-workers N           Easy 与 Hard 共享并发池大小（默认 12）
  --max-steps N             单题最大步数（默认 120）
  --model NAME --base-url URL --api-key-env ENV_NAME
  --judge-model NAME --judge-base-url URL --judge-api-key-env ENV_NAME
  --data-root PATH          BioMysteryBench 数据目录
  --save-path PATH          输出目录（默认 runs/biomystery）
```

`--api-key-env` 与 `--judge-api-key-env` 的值是环境变量名而非密钥明文；适配器会将对应环境变量注入评测进程，并在 `python_execute` 工具沙盒中自动剥离所有密钥。

任意评测方向均支持 `--dry-run`，只预览完整子进程命令，不访问模型、搜索服务、网页、judge 或 Docker。

## 环境变量

| 变量 | 用途 | 何时需要 |
| --- | --- | --- |
| `MODEL_API_KEY`（或 `--api-key-env`；科学基准亦兼容 `OPENAI_API_KEY`） | 模型 SDK | 真实 research 与 science 评测 |
| `AREX_MODEL_NAME`（独立运行科学脚本亦兼容 `MODEL_NAME`） | 默认待测模型名 | 真实 research 与 science 评测 |
| `AREX_BASE_URL`（独立运行科学脚本亦兼容 `OPENAI_BASE_URL`） | 默认模型端点 | 自定义推理端点时 |
| `AREX_TOKENIZER_PATH` | 本地 token 统计 | unified deep-research 数据集 |
| `JUDGE_API_KEY`（或 `--judge-api-key-env`） | 外部 judge SDK | 深度研究、BioMysteryBench、LABBench2 |
| `AREX_JUDGE_MODEL` / `AREX_JUDGE_BASE_URL`（亦兼容 `JUDGE_MODEL` / `JUDGE_BASE_URL`） | 外部 judge 模型与端点 | 深度研究、BioMysteryBench、LABBench2 |
| `SERPER_API_KEY` | `search`、`google_scholar`、`web_search` | 深度研究与科学评测搜索工具 |
| `JINA_API_KEY` | `visit`、`browse_url` | Jina Reader 网页抓取 |
| `HF_TOKEN` | Hugging Face 下载 | HLE、GAIA 与 BioMysteryBench 数据准备 |
| `BMB_DATA_ROOT`、`BMB_AGENT_ENV_PREFIX`、`SCIAGENT_SKILLS_DIR` | BioMysteryBench | 可选路径覆盖 |
| `LABBENCH2_CACHE_DIR`、`LABBENCH_TOOL_SANDBOX_BACKEND` | LABBench2 | 可选缓存目录与沙盒后端（`auto`/`bwrap`/`subprocess`） |
| `MLE_BENCH` | MLE-bench Lite | MLE prepare/run/grade |

真实密钥请保存在被 Git 忽略的本地 `.env` 中，切勿写入命令行参数或提交记录。

## 数据路径

| 基准 | 默认输入 / 缓存位置 |
| --- | --- |
| LABBench2 | `~/.cache/labbench2`（`LABBENCH2_CACHE_DIR`，从 `EdisonScientific/labbench2` 与 `gs://labbench2-data-public` 预取） |
| BioMysteryBench | `data/files/BioMysteryBench/`（`BMB_DATA_ROOT`，从受控仓库 `Anthropic/BioMysteryBench-full` 下载） |
| BrowseComp | `data/files/BrowseComp/browse_comp_test_set.csv` |
| DeepSearch-QA | `data/files/DeepSearch-QA/DSQA-full.csv` |
| HLE | `data/files/HLE/text_items.jsonl` |
| GAIA-2023-validation-text-103 | `data/files/GAIA-2023-validation-text-103/standardized_data.jsonl` |
| Frontier-CS | `data/algorithmic/problems/` |

可通过 `python3 evaluate.py download --list` 查看所有数据集就绪状态。

## 两个科学基准默认评测协议（AREX-3）

| 参数 | LABBench2 | BioMysteryBench |
| --- | --- | --- |
| 题量与面板 | 全集 2,540 题 / 19 个 `tag/mode` 组合（内置 `dev31` / `test362` / `full2540`） | 全集 90 题（`73 Easy` + `17 Hard`，单题单轨迹） |
| 最大交互轮数 / 步数 | 60 轮（`max_web_searches=35`） | 120 步（`max_passes=1`） |
| 单步最大生成 token | 32,768 | 32,768 |
| 采样参数 | `temperature=0.6`, `top_p=0.95`, `top_k=20`, `presence_penalty=0.3` | `temperature=0.2`, `top_p=0.95`, `presence_penalty=0.25` |
| 代码与视觉工具环境 | 有状态 Python 沙盒（优先使用 `bwrap` 操作系统级网络隔离，无 `bwrap` 时回退至拦截 Python socket 且剥离密钥的 `subprocess` 模式）+ 高清 PDF 渲染与局部裁切视觉回传 `Read` | 独立生信 Conda 环境（Python 3.11 + R 4.3/Bioconductor + 生信 CLI 工具）+ `SciAgent-Skills` |
| 判分方式 | `HybridEvaluator`（`cloning/*` 与 `seqqa2/*` 共 6 组合使用确定性程序化验证器，其余 13 组合使用外部 LLM Judge） | 二元（`0`/`1`）Rubric LLM Judge（实时 `LiveJudge` + 终态 `Full90` 汇总） |

详细独立安装、预检与重评方法见 [`evaluation/labbench2/README.zh-CN.md`](../../evaluation/labbench2/README.zh-CN.md) 与 [`evaluation/biomystery/README.zh-CN.md`](../../evaluation/biomystery/README.zh-CN.md)。

## 四个核心深度研究数据集的默认参数

默认的 `--profile auto` 会为 BrowseComp、GAIA-2023-validation-text-103、HLE 和 DeepSearch-QA
采用统一的评测配置（1 并发、最多 10 轮、每轮最多 300 次调用、总计最多 1500 次调用、confidence tiered review）。judge 通过 `--judge-model`、`--judge-base-url` 和 `--judge-api-key-env` 指定；使用 `--profile default` 可关闭这组共享配置。

| 参数 | 默认值 |
| --- | --- |
| 并发 / 外层轮数 | 1 / 最多 10 |
| 每轮 / 每题模型调用上限 | 300 / 1500，含 confidence review |
| Confidence 阈值 | ≥ 95 接受；≥ 90 进入中间档 |
| Thinking / 保留 thinking / summary thinking | 均开启 |
| Temperature / top-p / top-k / min-p | 1.0 / 0.95 / 20 / 0.0 |
| Presence / repetition penalty | 1.5 / 1.0 |
| 上下文 / 响应 / review token 上限 | 240000 / 16384 / 4096 |
| Tool-call regeneration / 逻辑调用尝试 / 请求尝试 | 20 / 5 / 10 |
| 整题尝试 / 超时 | 1 / 86400 秒 |
| 上下文更新触发 / 更新次数上限 | 128000 token / 24（unified backend） |
