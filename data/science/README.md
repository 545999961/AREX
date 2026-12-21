# Scientific research benchmarks

AREX-3 extends the evaluation suite with two open-ended scientific research
benchmarks that execute inside domain-specific workspaces:

| Benchmark | Tasks | Workspace & tools | Scoring protocol | Implementation |
| --- | --- | --- | --- | --- |
| [LABBench2](LABBench2/) | 2,540 tasks across 19 `tag/mode` splits (`dev31`, `test362`, `full2540`) | Multimodal literature & sequence workspace (`web_search`, `browse_url`, `Read` with high-DPI PDF/crop visual return, isolated `python_execute`), max 60 turns | Official `HybridEvaluator`: programmatic sequence/PCR/cloning validators for `cloning/*` & `seqqa2/*` (6 splits) + external LLM judge (13 splits) | [`evaluation/labbench2/`](../../evaluation/labbench2/) |
| [BioMysteryBench](BioMysteryBench/) | 90 end-to-end tasks (`73 Easy` + `17 Hard`) | Bioinformatics workspace (`web_search`, `browse_url`, stateful `python_execute` with Python 3.11, R 4.3/Bioconductor & CLI tools, `read_skill` over `SciAgent-Skills`), single pass, max 120 steps | Binary rubric LLM judge on `Easy` (73), `Hard` (17), and `Full90` (90); uncompleted runs scored as zero | [`evaluation/biomystery/`](../../evaluation/biomystery/) |

Both benchmarks use **Serper Google Search API** (`SERPER_API_KEY`) for web
search, **Jina Reader API** (`JINA_API_KEY`) for web page reading, and any
OpenAI-compatible endpoint for the evaluated model and external judge.

## Quick commands

```bash
# Prefetch / download benchmark data
python3 evaluate.py download labbench2
HF_TOKEN=... python3 evaluate.py download biomystery

# Dry-run inspection (no network or credentials needed)
python3 evaluate.py labbench2 --panel full2540 --dry-run
python3 evaluate.py biomystery all --dry-run

# Verify tool & sandbox connectivity
python3 evaluate.py labbench2 check-tools
python3 evaluate.py biomystery check-tools

# Launch evaluations
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540
python3 evaluate.py biomystery all --num-workers 12 --save-path runs/biomystery
```
