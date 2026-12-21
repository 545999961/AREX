#!/usr/bin/env python3
"""Pre-download and cache the LABBench2 Hugging Face dataset, GCS attachments, and PCR binary."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
HARNESS_DIR = HERE / "evaluation" / "harness"
HARNESS_SRC = HARNESS_DIR / "src"
for p in (str(HARNESS_SRC), str(HARNESS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)


def load_panel_ids(panel_name: str) -> set[str]:
    manifest_path = HERE / "manifests" / f"{panel_name}.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    combos = data["combos"]
    active = data.get("active_combos", list(combos))
    wanted: set[str] = set()
    for key in active:
        spec = combos.get(key, {})
        if not spec.get("execute", True):
            continue
        for item_id in spec.get("ids", []):
            uid = str(item_id)
            wanted.add(uid)
            for suffix in ("-img", "-pdf"):
                if uid.endswith(suffix):
                    wanted.add(uid[: -len(suffix)])
    return wanted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--panel",
        choices=["dev31", "test362", "full2540"],
        default="full2540",
        help="Panel whose GCS question attachments should be prefetched (default: full2540)",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path(os.environ.get("LABBENCH2_CACHE_DIR", Path.home() / ".cache" / "labbench2")).expanduser(),
        help="Local directory for GCS attachments & validator files (default: ~/.cache/labbench2)",
    )
    parser.add_argument(
        "--dataset",
        default=os.environ.get("LABBENCH2_DATASET", "EdisonScientific/labbench2"),
        help="Hugging Face dataset repo or local snapshot path (default: EdisonScientific/labbench2)",
    )
    parser.add_argument("--workers", type=int, default=8, help="Concurrent GCS download threads (default: 8)")
    parser.add_argument("--skip-gcs", action="store_true", help="Only cache HF dataset and compile PCR binary")
    parser.add_argument("--skip-go", action="store_true", help="Skip Go PCR binary check/compilation")
    args = parser.parse_args()

    os.environ["LABBENCH2_CACHE_DIR"] = str(args.cache_dir.resolve())
    os.environ["LABBENCH2_DATASET"] = args.dataset

    from datasets import load_dataset
    from evals.utils import GCS_BUCKET, GCS_VALIDATOR_FILES_PREFIX, download_question_files

    print(f"[1/3] Loading Hugging Face dataset: {args.dataset}", flush=True)
    hf_token = os.environ.get("HF_TOKEN") or None
    ds = load_dataset(args.dataset, split="train", token=hf_token)
    print(f"      Loaded {len(ds)} unique LABBench2 rows.", flush=True)

    if not args.skip_gcs:
        wanted_ids = load_panel_ids(args.panel)
        prefixes: set[str] = {GCS_VALIDATOR_FILES_PREFIX}
        for row in ds:
            qid = str(row.get("id") or "")
            base_id = qid[:-4] if qid.endswith(("-img", "-pdf")) else qid
            if qid in wanted_ids or base_id in wanted_ids:
                files_prefix = str(row.get("files") or "").strip("/")
                if files_prefix:
                    prefixes.add(files_prefix)
        ordered = sorted(prefixes)
        print(
            f"[2/3] Prefetching {len(ordered)} GCS prefixes from gs://{GCS_BUCKET} into {args.cache_dir} (workers={args.workers})...",
            flush=True,
        )
        done = 0
        failures: list[str] = []
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            fut_map = {
                pool.submit(download_question_files, GCS_BUCKET, prefix): prefix
                for prefix in ordered
            }
            for fut in as_completed(fut_map):
                prefix = fut_map[fut]
                done += 1
                try:
                    fut.result()
                except Exception as exc:
                    failures.append(f"{prefix}: {exc}")
                if done % 50 == 0 or done == len(ordered):
                    print(f"      Progress: {done}/{len(ordered)} prefixes cached", flush=True)
        if failures:
            print(f"ERROR: {len(failures)} GCS prefix downloads failed (first 5): {failures[:5]}", file=sys.stderr)
            return 1
    else:
        print("[2/3] Skipping GCS attachment download (--skip-gcs).", flush=True)

    if not args.skip_go:
        print("[3/3] Checking/compiling cloning PCR simulation binary...", flush=True)
        from labbench2.cloning._go.compile import compile_binary, get_binary_path

        bin_path = get_binary_path()
        try:
            resolved = compile_binary(force=False)
            print(f"      PCR binary ready: {resolved}", flush=True)
        except Exception as exc:
            print(
                f"      WARNING: PCR simulation binary ({bin_path.name}) not ready: {exc}\n"
                "      Install Go 1.21+ (`https://go.dev/dl/`) before evaluating `cloning/*` combos.",
                file=sys.stderr,
            )
    else:
        print("[3/3] Skipping Go PCR binary check (--skip-go).", flush=True)

    print(
        json.dumps(
            {
                "status": "PREFETCH_COMPLETE",
                "dataset": args.dataset,
                "rows": len(ds),
                "panel": args.panel,
                "cache_dir": str(args.cache_dir.resolve()),
            },
            indent=2,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
