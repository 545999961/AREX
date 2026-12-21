<div align="center">
  <img src="assets/arex-official.png" alt="AREX" width="340">
  <p><strong>面向科学研究、深度研究与工程的自进化长程智能体</strong></p>
  <p>AREX Team · 北京智源人工智能研究院（BAAI）</p>
  <p>
    <a href="https://vectorspacelab.github.io/AREX/"><img src="https://img.shields.io/badge/Website-AREX--3-0F766E" alt="AREX-3 项目主页"></a>
    <a href="https://huggingface.co/collections/BAAI/arex-3"><img src="https://img.shields.io/badge/Models-Hugging%20Face-FFD21E?logo=huggingface&logoColor=111827" alt="Hugging Face 模型"></a>
    <a href="#版本发布"><img src="https://img.shields.io/badge/Papers-arXiv-B31B1B?logo=arxiv&logoColor=white" alt="arXiv 论文"></a>
    <a href="https://arex-research.com"><img src="https://img.shields.io/badge/App-arex--research.com-1E3A8A" alt="AREX 在线应用"></a>
  </p>
  <p><a href="README.md">English</a></p>
</div>

AREX 是北京智源人工智能研究院研发的自进化长程智能体系列，致力于让模型在测试时通过验证中间结果、反思反馈并多轮迭代改进答案。历经 **AREX**、**AREX-2** 与 **AREX-3** 三代演进，该范式已从多约束深度网络研究拓展至可验证的算法编程与机器学习工程，并进一步延伸至开放式科学研究场景。

本仓库提供 AREX 系列论文涉及的全部八项评测基准的统一配置、可复现评测代码与项目主页（`assets/site/`）：`LABBench2`、`BioMysteryBench`、`BrowseComp`、`HLE`、`GAIA`、`DeepSearch-QA`、`Frontier-CS` 与 `MLE-bench Lite`。

## 版本发布

| 模型版本 | 发布时间 | 参数规模 | 核心方向 | 论文 | 模型权重 | 项目主页 |
| :--- | :---: | :--- | :--- | :---: | :---: | :---: |
| **AREX-3** | 2026.12 | 27B | 面向开放式科学研究的内生自验证 | *即将发布* | <a href="https://huggingface.co/collections/BAAI/arex-3"><img src="https://img.shields.io/badge/HF-AREX--3-FFD21E?logo=huggingface&logoColor=111827" alt="AREX-3 Hugging Face" height="20"></a> | [Website](https://vectorspacelab.github.io/AREX/) |
| **AREX-2** | 2026.09 | 27B | 面向算法编程、MLE 与深度研究的长程反思 | <a href="https://arxiv.org/abs/2609.38288"><img src="https://img.shields.io/badge/arXiv-2609.38288-B31B1B?logo=arxiv&logoColor=white" alt="arXiv 2609.38288" height="20"></a> | <a href="https://huggingface.co/collections/BAAI/arex-2"><img src="https://img.shields.io/badge/HF-AREX--2-FFD21E?logo=huggingface&logoColor=111827" alt="AREX-2 Hugging Face" height="20"></a> | [Website](https://vectorspacelab.github.io/AREX/arex-2/) |
| **AREX** | 2026.07 | 122B-A10B / 4B | 面向多约束深度研究的递归自进化 | <a href="https://arxiv.org/abs/2607.21461"><img src="https://img.shields.io/badge/arXiv-2607.21461-B31B1B?logo=arxiv&logoColor=white" alt="arXiv 2607.21461" height="20"></a> | <a href="https://huggingface.co/collections/BAAI/arex"><img src="https://img.shields.io/badge/HF-AREX-FFD21E?logo=huggingface&logoColor=111827" alt="AREX Hugging Face" height="20"></a> | [Website](https://vectorspacelab.github.io/arex-model/) |

## 评测结果

### AREX-3 (2026.12)

2026 年 12 月发布。**AREX-3 (27B)** 将测试时自进化拓展至测试阶段缺乏外部正确性反馈信号的开放式科学研究任务。通过融合程序化与 *in silico* 验证、局部裁切高分辨率图表核查及多源交叉验证的**内生自验证（Endogenous Self-Verification）**机制，结合关键步骤监督（Key-Step Supervision）后训练，AREX-3 在 `LABBench2` 与 `BioMysteryBench` 上取得前沿水平表现，并在深度研究与工程基准上追平或超越 AREX-2。

<p align="center">
  <img src="assets/performance/arex-v3-benchmark-results.svg" alt="AREX-3 benchmark results" width="100%">
</p>

### AREX-2 (2026.09)

2026 年 9 月发布。**AREX-2 (27B)** 旨在将多轮迭代改进循环内化到模型之中，通过从机器学习工程与算法编程环境中合成长程改进轨迹，联合训练**单轮反思（Reflection）**与**长程执行（Long-Horizon Execution）**两项元能力，在 `MLE-bench Lite` 与 `Frontier-CS` 上取得领先表现，并零样本迁移至深度研究任务。

<p align="center">
  <img src="assets/performance/arex-v2-benchmark-results.svg" alt="AREX-2 benchmark results" width="100%">
</p>

### AREX (2026.07)

2026 年 7 月发布。**AREX**（包含 `AREX-Base` 122B-A10B MoE 与 `AREX-Turbo` 4B）针对多约束深度研究中的“发现-验证不对称性”提出**递归自进化（Recursive Self-Improvement, RSI）**框架，交替执行内层检索构建与外层逐约束审计，并通过模型自主调用上下文更新工具在长周期研究中维持紧凑的状态表示。

<p align="center">
  <img src="assets/performance/arex-v1-benchmark-results.svg" alt="AREX benchmark results" width="100%">
</p>

## 目录结构

```text
evaluate.py   统一顶层评测入口（覆盖科学研究、深度研究、算法题与 MLE 四大方向）
evaluation/   各方向评测器实现（labbench2、biomystery、research、frontier、mle）与 CLI 后端
data/         数据集契约、分层评测清单、Prompt 及自动下载配方
scripts/      环境变量模板（configs/model.env.example）与分方向快捷启动脚本
docs/         中英文详细评测参数配置与计分规范
assets/       三代模型矢量结果图（PDF/SVG）、Logo 与静态项目主页（AREX-3 & AREX-2）
```

评测题库文件、生信 Conda 环境、API 凭据及运行产物均保留在 Git 之外。

| 评测方向 | 包含基准 | 顶层命令 | 详细文档 |
| :--- | :--- | :--- | :---: |
| **科学研究** | `LABBench2`（2,540 题）、`BioMysteryBench`（90 题） | `python3 evaluate.py labbench2` / `biomystery` | [说明](data/science/README.md) |
| **深度研究** | `BrowseComp`、`DeepSearch-QA`、`GAIA`、`HLE` | `python3 evaluate.py <DATASET>` | [说明](data/README.md) |
| **算法编程** | `Frontier-CS`（188 道 C++17 算法题） | `python3 evaluate.py algorithmic` | [说明](data/algorithmic/README.md) |
| **机器学习工程** | `MLE-bench Lite`（22 场竞赛任务） | `python3 evaluate.py mle` | [说明](scripts/mle/README.md) |

## 快速开始

需 Python 3.10+（运行 `LABBench2` 推荐 Python 3.11+）。按需安装对应评测方向的依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate

pip install -e '.[science]'    # LABBench2 + BioMysteryBench
# pip install -e '.[research]' # BrowseComp、DeepSearch-QA、GAIA、HLE
# pip install -e '.[frontier]' # Frontier-CS
# pip install -e '.[all]'      # 全部 Python 依赖

python3 evaluate.py doctor
python3 evaluate.py list
```

将 [scripts/configs/model.env.example](scripts/configs/model.env.example) 复制为 `.env`，填入待测模型的 OpenAI 兼容接口、外部 Judge 接口以及工具密钥（`SERPER_API_KEY`、`JINA_API_KEY` 及受控数据集所需的 `HF_TOKEN`），加载后即可使用：

```bash
cp scripts/configs/model.env.example .env
set -a; source .env; set +a
```

所有命令均支持 `--dry-run` 离线查看展开后的完整执行计划；API 密钥通过私有环境变量传递，并在 `python_execute` 代码沙盒中自动剥离。

## 运行评测

### 1. 科学研究基准（`LABBench2` & `BioMysteryBench`）

两套科学评测套件均为零硬编码、模型无关实现，支持任意兼容 OpenAI `Chat Completions` + `tool_calls` 的服务端，统一采用 **Serper**（`web_search`）与 **Jina Reader**（`browse_url`）。

**LABBench2** — 覆盖 19 个官方 `tag/mode` 组合共 2,540 道多模态文献理解、图表局部裁切放大与序列/克隆设计任务（内置 `dev31`、`test362`、`full2540` 面板；单题最多 60 轮；通过 `HybridEvaluator` 结合确定性程序化验证器与外部 LLM Judge 判分）。详见 [evaluation/labbench2/README.zh-CN.md](evaluation/labbench2/README.zh-CN.md)。

```bash
python3 evaluate.py download labbench2          # 可选：预缓存 HF 题库、公开 GCS 附件并检查 Go PCR 模拟器
python3 evaluate.py labbench2 check-tools       # 预检 Python 隔离沙盒 + Serper + Jina + Europe PMC 连通性
python3 evaluate.py labbench2 --panel dev31 --parallel 8 --save-path runs/labbench2/dev31
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540
```

**BioMysteryBench** — 覆盖 90 道端到端生信分析任务（`73 Easy` + `17 Hard`；单次轨迹、最多 120 步；配备隔离 Python/R/Bioconductor 生信 Conda 环境、`SciAgent-Skills` 与实时/终态二元 Rubric Judge）。详见 [evaluation/biomystery/README.zh-CN.md](evaluation/biomystery/README.zh-CN.md)。

```bash
bash evaluation/biomystery/setup_agent_env.sh   # 一键构建隔离生信 Conda 环境并克隆 SciAgent-Skills
HF_TOKEN=... python3 evaluate.py download biomystery
python3 evaluate.py biomystery check-tools      # 预检 Serper + Jina + NCBI 连通性
python3 evaluate.py biomystery all --num-workers 12 --save-path runs/biomystery
```

### 2. 深度研究基准（`BrowseComp`、`DeepSearch-QA`、`GAIA`、`HLE`）

使用内置配方准备数据，默认采用统一评测配置（最多 10 轮外层循环、每轮 300 次调用、总计 1,500 次调用上限、分档 confidence review；详见 [docs/evaluation/configuration.zh-CN.md](docs/evaluation/configuration.zh-CN.md)）：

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

### 3. 算法编程与机器学习工程（`Frontier-CS` & `MLE-bench Lite`）

```bash
# Frontier-CS（通过本地 Docker 或 SkyPilot Judge 评测 C++17 解答）
python3 evaluate.py download algorithmic
python3 evaluate.py algorithmic 1 path/to/solution.cpp --backend docker

# MLE-bench Lite（容器内智能体运行 + 宿主机评分）
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification --prepare
MLE_BENCH=$HOME/mle-bench python3 evaluate.py mle leaf-classification
MLE_BENCH=$HOME/mle-bench bash scripts/mle/grade.sh runs/<run-dir> leaf-classification
```

## 引用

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
