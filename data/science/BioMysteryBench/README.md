# BioMysteryBench

**Input**: 90 anonymized real-world bioinformatics investigations (`73 Easy` where `human_solvable=yes`, and `17 Hard` where `human_solvable=no`) from the gated Hugging Face dataset [`Anthropic/BioMysteryBench-full`](https://huggingface.co/datasets/Anthropic/BioMysteryBench-full), consisting of `biomysterybench_full90.csv` and 90 `.zip` data archives under `data_full/`.

**Workspace & protocol**: Single-pass end-to-end bioinformatics workspace (`max_passes=1`, `max_steps=120`, `max_completion_tokens=32768`, `temperature=0.2`, `top_p=0.95`, `presence_penalty=0.25`) equipped with `web_search` (Serper), `browse_url` (Jina Reader), stateful `python_execute` inside an isolated bioinformatics Conda environment (Python 3.11, R 4.3/Bioconductor, `samtools`, `bcftools`, `bedtools`, `bwa`, `bowtie2`, `blast`, `seqtk`, `biopython`, `pysam`), and `read_skill` (`SciAgent-Skills`).

**Scoring**: Binary (`0`/`1`) rubric LLM judge evaluated on `Easy` (73), `Hard` (17), and `Full90` (90, `accuracy_full_lb_pct`), with live incremental monitoring (`SUMMARY_LIVE.md`) and final summary (`SUMMARY_ALL.md` / `judge_all.json`).

**Prepare & run**:

```bash
pip install -e '.[biomystery]'
bash evaluation/biomystery/setup_agent_env.sh
HF_TOKEN=... python3 evaluate.py download biomystery
python3 evaluate.py biomystery check-tools
python3 evaluate.py biomystery all --num-workers 12 --save-path runs/biomystery
```

See [`evaluation/biomystery/README.md`](../../../evaluation/biomystery/README.md) ([中文](../../../evaluation/biomystery/README.zh-CN.md)) for environment customization and standalone sub-modes.
