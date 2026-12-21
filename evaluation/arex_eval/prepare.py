"""Fetch benchmark data from publisher sources; keep data out of Git."""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

from .data import download, sha256
from .datasets import CATALOG, ROOT, data_root, dataset_paths, path_is_ready, research_names


def convert_rows(kind: str, rows: list[dict]) -> list[dict]:
    if kind == "hle":
        # HLE in this repository evaluates the text-only subset.
        return [
            {k: v for k, v in row.items() if k not in ("image_preview", "rationale_image")}
            for row in rows
            if not row.get("image")
        ]
    if kind == "gaia":
        return [
            dict(
                task_id=row["task_id"],
                task_question=row["Question"],
                ground_truth=row["Final answer"],
                Level=row.get("Level"),
                metadata=row.get("Annotator Metadata", {}),
                file_name="",
                file_path="",
            )
            for row in rows
            if not row.get("file_name") and not row.get("file_path")
        ]
    raise ValueError(f"No converter for {kind}")


def prepare_one(name: str, root: Path, *, revision: str = "main", force: bool = False) -> Path:
    spec = CATALOG[name]
    target = root / spec["path"]
    if target.is_file() and target.stat().st_size and not force:
        print(f"READY {name}: {target}")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    # Publish only validated files, so an interrupted download is never READY.
    stage = target.with_name(target.name + ".preparing")
    try:
        if spec["kind"] == "csv":
            download(spec["url"], stage)
            with stage.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                if not set(spec["columns"]).issubset(reader.fieldnames or []):
                    raise ValueError(f"Unexpected CSV columns for {name}")
                count = sum(1 for _ in reader)
        else:
            try:
                import pyarrow.parquet as pq
                from huggingface_hub import hf_hub_download
            except ImportError as exc:
                raise ValueError("Install data dependencies: pip install -e '.[research]'") from exc
            if not os.environ.get("HF_TOKEN"):
                raise ValueError(f"Accept access conditions at {spec['source']} and set HF_TOKEN, then retry")
            try:
                source = hf_hub_download(
                    repo_id=spec["hf_repo"],
                    filename=spec["hf_file"],
                    repo_type="dataset",
                    revision=revision,
                    token=os.environ["HF_TOKEN"],
                    cache_dir=str(root / ".cache/huggingface"),
                )
            except Exception as exc:
                # Avoid logging a token, signed download URL, or request headers.
                raise ValueError(
                    f"{name} download failed ({type(exc).__name__}); check HF_TOKEN and access at {spec['source']}"
                ) from None
            rows = convert_rows(spec["kind"], pq.read_table(source).to_pylist())
            count = len(rows)
            if spec["kind"] == "gaia" and count != 103:
                raise ValueError(f"Expected 103 GAIA tasks without attachments, got {count}; check the source revision")
            with stage.open("w", encoding="utf-8") as handle:
                for row in rows:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        if count == 0:
            raise ValueError(f"{name} contains no tasks")
        stage.replace(target)
        metadata = {
            "dataset": name,
            "source": spec["source"],
            "rows": count,
            "sha256": sha256(target),
            "hf_revision": revision if "hf_repo" in spec else None,
        }
        target.with_suffix(target.suffix + ".source.json").write_text(json.dumps(metadata, indent=2) + "\n")
        print(f"READY {name}: {count} tasks -> {target}")
        return target
    finally:
        stage.unlink(missing_ok=True)


def _resolve_bmb_dir(root: Path) -> Path:
    explicit = os.environ.get("BMB_DATA_ROOT", "")
    if explicit:
        return Path(explicit).expanduser().resolve()
    shared_dir = (root / "BioMysteryBench").resolve()
    local_dir = (ROOT / "evaluation" / "biomystery" / "data").resolve()
    if (shared_dir / "biomysterybench_full90.csv").is_file():
        return shared_dir
    if (local_dir / "biomysterybench_full90.csv").is_file():
        return local_dir
    return shared_dir


def _bmb_is_ready(bmb_dir: Path) -> bool:
    csv_ok = (bmb_dir / "biomysterybench_full90.csv").is_file()
    zips_dir = bmb_dir / "data_full"
    return csv_ok and zips_dir.is_dir() and len(list(zips_dir.glob("*.zip"))) >= 90


def run(ns) -> int:
    root = data_root(ns.data_root)
    names = list(ns.dataset) if ns.dataset else list(CATALOG)
    if ns.all:
        names = list(dict.fromkeys([*names, *CATALOG, "labbench2", "biomystery", "algorithmic"]))
    if ns.list:
        names = research_names()
        existing = dataset_paths(root, names, use_legacy=not (ns.data_root or os.environ.get("AREX_DATA_ROOT")))
        for name in names:
            path = Path(existing.get(name, "")) if existing.get(name) else None
            ready = path is not None and path_is_ready(path)
            print(f"{'READY' if ready else 'MISSING':7} {name:32} {path or '(no path in config)'}")
        bmb_dir = _resolve_bmb_dir(root)
        bmb_ready = _bmb_is_ready(bmb_dir)
        print(f"{'READY' if bmb_ready else 'MISSING':7} {'BioMysteryBench':32} {bmb_dir} (download biomystery)")
        raw_lb2 = os.environ.get("LABBENCH2_CACHE_DIR", "")
        lb2_cache = (
            (ROOT / raw_lb2).resolve()
            if raw_lb2 and not Path(raw_lb2).expanduser().is_absolute()
            else Path(raw_lb2 or (Path.home() / ".cache" / "labbench2")).expanduser().resolve()
        )
        lb2_ready = lb2_cache.is_dir() and any(
            p.name not in {".lock"} and not p.name.endswith(".lock") for p in lb2_cache.iterdir()
        )
        print(f"{'READY' if lb2_ready else 'ON-DEMAND':9} {'LABBench2':30} {lb2_cache} (download labbench2)")
        print(f"Frontier-CS: {ROOT / 'data/algorithmic/problems'} (download algorithmic)")
        return 0

    extra_sources = {
        "algorithmic": "Frontier-CS public archive",
        "labbench2": "https://huggingface.co/datasets/EdisonScientific/labbench2 + gs://labbench2-data-public",
        "biomystery": "https://huggingface.co/datasets/Anthropic/BioMysteryBench-full (gated; requires HF_TOKEN)",
    }
    failed = []
    for name in dict.fromkeys(names):
        if ns.dry_run:
            src = CATALOG[name]["source"] if name in CATALOG else extra_sources[name]
            print(f"Would prepare {name}: {src}")
            continue
        try:
            if name == "algorithmic":
                subprocess.run([sys.executable, str(ROOT / "scripts/download_algorithmic.py")], cwd=ROOT, check=True)
            elif name == "labbench2":
                panel = getattr(ns, "panel", "full2540") or "full2540"
                cmd = [sys.executable, str(ROOT / "evaluation/labbench2/prefetch_dataset.py"), "--panel", panel]
                raw_lb2 = os.environ.get("LABBENCH2_CACHE_DIR", "")
                if raw_lb2:
                    lb2_path = (
                        (ROOT / raw_lb2).resolve()
                        if not Path(raw_lb2).expanduser().is_absolute()
                        else Path(raw_lb2).expanduser().resolve()
                    )
                    cmd += ["--cache-dir", str(lb2_path)]
                subprocess.run(cmd, cwd=ROOT / "evaluation/labbench2", check=True)
            elif name == "biomystery":
                bmb_target = Path(os.environ.get("BMB_DATA_ROOT") or (root / "BioMysteryBench")).expanduser().resolve()
                cmd = [
                    sys.executable,
                    str(ROOT / "evaluation/biomystery/download_dataset.py"),
                    "--output-dir",
                    str(bmb_target),
                    "--revision",
                    ns.revision,
                    "--verify-zip",
                ]
                subprocess.run(cmd, cwd=ROOT / "evaluation/biomystery", check=True)
            else:
                prepare_one(name, root, revision=ns.revision, force=ns.force)
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            failed.append(name)
            print(f"FAILED {name}: {exc}", file=sys.stderr)
    if failed:
        print("Incomplete preparation: " + ", ".join(failed), file=sys.stderr)
    return 1 if failed else 0
