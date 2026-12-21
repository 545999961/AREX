# Experiments and reproducibility

This directory holds checkout-level commands that prepare data and launch
evaluations across all AREX benchmark tracks. The evaluators themselves stay in
`evaluation/`; dataset contracts stay in `data/`.

```text
configs/       safe local environment template (model.env.example)
doctor.py      repository diagnostics
download_*.py  data preparation entrypoints
science/       LABBench2 and BioMysteryBench wrappers
research/      one runner per deep-research benchmark (BrowseComp, DeepSearchQA, GAIA, HLE)
algorithmic/   Frontier-CS evaluation, solution-generation, and Pi runners
mle/           MLE-bench Lite prepare, run, grade, and summary wrappers
```

- **Scientific research (`LABBench2`, `BioMysteryBench`)**: see [`science/README.md`](science/README.md).
- **Deep research (`BrowseComp`, `DeepSearch-QA`, `GAIA`, `HLE`)**: see [`research/README.md`](research/README.md).
- **Algorithmic programming (`Frontier-CS`)**: see [`algorithmic/README.md`](algorithmic/README.md).
- **ML engineering (`MLE-bench Lite`)**: see [`mle/README.md`](mle/README.md).

The unified root entrypoint dispatches every track directly:

```bash
python3 evaluate.py list
python3 evaluate.py labbench2 --panel dev31 --dry-run
python3 evaluate.py biomystery all --dry-run
python3 evaluate.py BrowseComp --n 10 --dry-run
```

API keys belong in the shell environment (or local ignored `.env`) and never in
command-line arguments or committed result files.

Compile the maintained Python entrypoints from the root:

```bash
python3 -m compileall -q evaluate.py evaluation/arex_eval evaluation/biomystery evaluation/labbench2 evaluation/research/unified_eval scripts
```
