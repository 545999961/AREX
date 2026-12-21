# 评测和计分

在仓库根目录通过 `evaluate.py` 选择评测方向或数据集，包装器会自动调用对应的评测器：

```bash
python3 evaluate.py list
python3 evaluate.py doctor
python3 evaluate.py labbench2 --panel dev31 --dry-run
python3 evaluate.py biomystery all --dry-run
python3 evaluate.py BrowseComp --n 1 --dry-run
```

## 科学研究基准（AREX-3 引入）

### LABBench2（全集 2,540 题 / 19 个 `tag/mode` 组合）

1. 安装依赖，并预下载缓存 Hugging Face 题库与 GCS 公开附件：
   ```bash
   pip install -e '.[labbench2]'
   python3 evaluate.py download labbench2
   python3 evaluate.py labbench2 check-tools
   ```
2. 先用 `dev31`（31 题）快速验证链路，再运行 `full2540`（2,540 题）完整评测：
   ```bash
   python3 evaluate.py labbench2 --panel dev31 --parallel 8 --save-path runs/labbench2/dev31
   python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540
   ```
3. 评分采用官方 `HybridEvaluator`：`cloning/*` 与 `seqqa2/*` 共 6 个组合调用确定性程序化验证器（含 Go PCR 与克隆组装模拟器、Primer3/Biopython 序列属性校验），其余 13 个文献、专利、数据库与多模态图表组合使用外部 LLM Judge 判分。汇总结果查看 `RESULT_VALIDATION.json`、`summary.json` 与 `summary.md`（未完成题在 `accuracy_lower_bound` 中记为 `0` 分）。

### BioMysteryBench（全集 90 题：73 Easy + 17 Hard）

1. 安装控制端依赖，一键构建隔离生信 `agent` Conda 环境（含 Python 3.11、R 4.3/Bioconductor、`samtools`/`bcftools`/`bedtools`/`bwa`/`bowtie2`/`blast` 等）与 `SciAgent-Skills`，并在 [`Anthropic/BioMysteryBench-full`](https://huggingface.co/datasets/Anthropic/BioMysteryBench-full) 同意条款后下载数据：
   ```bash
   pip install -e '.[biomystery]'
   bash evaluation/biomystery/setup_agent_env.sh
   HF_TOKEN=... python3 evaluate.py download biomystery
   python3 evaluate.py biomystery check-tools
   ```
2. 执行单次 90 题全集评测（`max_passes=1`、`max_steps=120`，含实时判分与终态汇总）：
   ```bash
   python3 evaluate.py biomystery all --num-workers 12 --save-path runs/biomystery
   ```
3. 在 `<save-path>/<model>-<hash>/` 下查看 `judge_all.json` 与 `SUMMARY_ALL.md`，获取 `Easy`（分母 73）、`Hard`（分母 17）及 `Full90`（分母 90，`accuracy_full_lb_pct`）准确率。

## 深度研究数据集

每题写出 `result.json`。汇总 `score_result.score`（DeepSearch-QA 论文汇报的 F1 请读取 `score_result.metrics.f1_score` 并乘以 100）前请先检查 `status`、`official_scorer`、`judge_raw` 和错误字段。缺少数据或凭据属于配置错误，不应统计为模型答错。

| 数据集 | 输入和计分 |
| --- | --- |
| BrowseComp | 加密 CSV；BrowseComp 官方 judge（`score_result.score`，%） |
| DeepSearch-QA | CSV；官方 Gemini-autorater 风格 scorer（`score_result.metrics.f1_score`，0–1 区间，论文汇报百分比 `F1`） |
| HLE | 纯文本 HLE JSONL；HLE judge，另有 `metrics.full_credit` |
| GAIA-2023-validation-text-103 | 纯文本 GAIA JSONL；WebAgent 风格 text judge |

准备并评测：

```bash
python3 evaluate.py download BrowseComp DeepSearch-QA HLE GAIA-2023-validation-text-103
python3 evaluate.py BrowseComp --n 10 --save-path runs/browsecomp-10
```

## Frontier-CS 算法题

```bash
python3 evaluate.py download algorithmic
python3 evaluate.py algorithmic 1 path/to/solution.cpp --backend docker
```

checker 会返回 `scoreRatio`、`scoreRatioUnbounded` 等 case 分数。

## MLE-bench Lite

```bash
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification --prepare
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification
MLE_BENCH=$HOME/mle-bench \
  bash scripts/mle/grade.sh evaluation/mle/runs/<run-dir> leaf-classification
```

最终指标看 `grade.log` 里的 `score`、`valid_submission` 和 medal/threshold 字段。

## 可复现记录

深度研究评测写出 `run_metadata.json`，LABBench2 写出 `DELIVERY_PLAN.json` 与 `RESULT_VALIDATION.json`，BioMysteryBench 写出 `protocol.json` 与各 split 清单，均记录协议、模型与代码哈希，且不落盘任何 API 密钥明文。组件来源说明与开源许可见 `SNAPSHOT.txt`、`THIRD_PARTY_NOTICES.md`。
