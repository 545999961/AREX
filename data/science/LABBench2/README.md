# LABBench2

**Input**: 2,540 tasks across 19 `tag/mode` combinations (1,912 unique question IDs) from [`EdisonScientific/labbench2`](https://huggingface.co/datasets/EdisonScientific/labbench2), paired with PDF, figure, table, and sequence attachments in the public bucket `gs://labbench2-data-public`. Stratified manifests are checked into `evaluation/labbench2/manifests/` (`dev31.json`, `test362.json`, `full2540.json`).

**Workspace & protocol**: Multimodal literature and sequence analysis workspace with `web_search` (Serper), `browse_url` (Jina Reader + direct biomedical REST/file download), `Read` (high-DPI PDF page rendering and Python-cropped sub-panel image inspection), and stateful `python_execute` (`bwrap` OS network isolation when available, or Python socket-blocked `subprocess` fallback with secrets stripped; `max_turns=60`, `max_web_searches=35`, `max_tokens=32768`, `temperature=0.6`, `top_p=0.95`, `top_k=20`, `presence_penalty=0.3`).

**Scoring**: Official `HybridEvaluator` — deterministic programmatic validators (including the Go PCR & Gibson/GoldenGate/restriction cloning simulator and Primer3/Biopython checks) for the 6 `cloning/*` and `seqqa2/*` combinations, and external LLM-as-a-judge grading for the remaining 13 combinations. Uncompleted runs are scored as `0`.

**Prepare & run**:

```bash
pip install -e '.[labbench2]'
python3 evaluate.py download labbench2
python3 evaluate.py labbench2 check-tools
python3 evaluate.py labbench2 --panel dev31 --parallel 8 --save-path runs/labbench2/dev31
python3 evaluate.py labbench2 --panel full2540 --parallel 16 --save-path runs/labbench2/full2540
```

See [`evaluation/labbench2/README.md`](../../../evaluation/labbench2/README.md) ([中文](../../../evaluation/labbench2/README.zh-CN.md)) for full setup and rescoring options.
