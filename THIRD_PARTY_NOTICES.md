# Third-party source notices

- **Frontier-CS**: The Frontier-CS evaluator and judge in `evaluation/frontier/` are based on [FrontierCS/Frontier-CS](https://github.com/FrontierCS/Frontier-CS). See `evaluation/frontier/source/LICENSE` for the MIT license.
- **Harbor**: `evaluation/vendor/harbor/` contains a pinned snapshot of Harbor; see `evaluation/vendor/harbor/LICENSE`.
- **MLE-bench Lite harness**: `evaluation/mle/` originates from [qhjqhj00/mle-lite-pi-harness](https://github.com/qhjqhj00/mle-lite-pi-harness) for evaluating [openai/mle-bench](https://github.com/openai/mle-bench).
- **LABBench2**: `evaluation/labbench2/evaluation/harness/` adapts the official LABBench2 evaluation harness and validators for [`EdisonScientific/labbench2`](https://huggingface.co/datasets/EdisonScientific/labbench2), licensed under Creative Commons Attribution-ShareAlike 4.0 International (`evaluation/labbench2/evaluation/harness/LICENSE`).
- **BioMysteryBench & SciAgent-Skills**: `evaluation/biomystery/` evaluates the gated [`Anthropic/BioMysteryBench-full`](https://huggingface.co/datasets/Anthropic/BioMysteryBench-full) benchmark under its evaluation-only terms, and `setup_agent_env.sh` clones [`jaechang-hits/SciAgent-Skills`](https://github.com/jaechang-hits/SciAgent-Skills) at runtime.

AREX evaluation-suite glue code and runners in `evaluation/arex_eval/`, `evaluation/biomystery/`, `evaluation/labbench2/`, and `scripts/` are released under the repository's Apache-2.0 `LICENSE` unless an upstream directory carries its own license file.

The official AREX logo and favicon in `assets/` are sourced from the [AREX research site](https://arex-research.com/) and its linked [AREX model homepage](https://vectorspacelab.github.io/arex-model/).
