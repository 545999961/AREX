#!/usr/bin/env python3
"""Unified single-run BioMysteryBench evaluator (Easy 73 + Hard 17 = Full 90)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from biomystery_runtime import judge as j
from biomystery_runtime import runner_core as r
from biomystery_runtime.live_judge import LiveJudge

try:
    import fcntl
    _HAVE_FCNTL = True
except ImportError:  # pragma: no cover
    _HAVE_FCNTL = False


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run BioMysteryBench (Full 90: 73 Easy + 17 Hard) against any OpenAI-compatible model endpoint."
    )
    parser.add_argument(
        "mode",
        nargs="?",
        default="all",
        choices=("all", "infer", "easy", "hard", "judge", "check-tools"),
        help="Execution mode: 'all' runs Easy+Hard inference with live + final Judge scoring (default).",
    )
    parser.add_argument("--suite", choices=tuple(r.SUITE_COUNTS), default=os.environ.get("BMB_SUITE", "full90"))
    parser.add_argument("--model", default=os.environ.get("MODEL_NAME", ""), help="Served model ID ($MODEL_NAME)")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("OPENAI_BASE_URL", r.DEFAULT_BASE_URL),
        help="OpenAI-compatible model base URL ($OPENAI_BASE_URL)",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(os.environ.get("OUTPUT_ROOT", str(HERE / "results"))),
        help="Output directory for trajectories and judge reports ($OUTPUT_ROOT)",
    )
    parser.add_argument("--num-workers", type=int, default=int(os.environ.get("NUM_WORKERS", "12")))
    parser.add_argument("--max-steps", type=int, default=int(os.environ.get("MAX_STEPS", "120")))
    parser.add_argument("--max-passes", type=int, default=1)
    parser.add_argument("--generation-attempts", type=int, default=1)
    parser.add_argument("--format-correction-rounds", type=int, default=2)
    parser.add_argument(
        "--max-completion-tokens",
        type=int,
        default=int(os.environ.get("MAX_COMPLETION_TOKENS", "32768")),
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=float(os.environ["TEMPERATURE"]) if os.environ.get("TEMPERATURE") else 0.2,
    )
    parser.add_argument("--judge-model", default=os.environ.get("JUDGE_MODEL", j.DEFAULT_JUDGE_MODEL))
    parser.add_argument("--judge-base-url", default=os.environ.get("JUDGE_BASE_URL", j.DEFAULT_JUDGE_BASE_URL))
    parser.add_argument("--judge-workers", type=int, default=int(os.environ.get("JUDGE_WORKERS", "4")))
    parser.add_argument("--judge-temperature", type=float, default=float(os.environ.get("JUDGE_TEMPERATURE", "0.0")))
    parser.add_argument("--skip-tool-preflight", action="store_true", help="Skip Serper/Jina connectivity preflight")
    parser.add_argument("--dry-run", action="store_true", help="Validate configuration and print run plan without calling APIs")
    args = parser.parse_args(argv)

    if args.mode != "check-tools" and not args.dry_run and not args.model.strip():
        parser.error("--model (or MODEL_NAME env var) is required")
    if args.num_workers < 1 or args.max_steps < 1 or args.max_completion_tokens < 1:
        parser.error("--num-workers, --max-steps, and --max-completion-tokens must be positive")
    if args.max_passes != 1 or args.generation_attempts * (args.format_correction_rounds + 1) > 3:
        parser.error("Single-run protocol requires --max-passes=1 and at most 3 generations per step")
    args.output_root = args.output_root.expanduser().resolve()
    args.base_url = r.normalize_base_url(args.base_url)
    return args


def protocol_record(args: argparse.Namespace) -> dict:
    return {
        "revision": "biomystery_1202_refine_clean_v1",
        "web_search": "serper_api",
        "web_visit": "jina_reader_api",
        "total_workers": args.num_workers,
        "splits": "parallel_shared_pool",
        "max_case_attempts": 1,
        "generation_attempts": args.generation_attempts,
        "format_correction_rounds": args.format_correction_rounds,
        "final_answer_attempts": 3,
        "max_steps": args.max_steps,
        "max_completion_tokens": args.max_completion_tokens,
        "temperature": args.temperature,
        "top_p": float(os.environ.get("BMB_TOP_P", "0.95")),
        "presence_penalty": float(os.environ.get("BMB_PRESENCE_PENALTY", "0.25")),
        "harness_sha256": r.sha256_file(r.HARNESS),
        "shared_pool_sha256": r.sha256_file(r.RUNTIME_DIR / "shared_pool.py"),
    }


def run_inference_splits(args, paths, splits, ids, model, observer=None) -> dict[str, int]:
    """Run Easy and Hard concurrently in one bounded shared worker pool."""
    codes: dict[str, int] = {}

    def run_one(split: str) -> int:
        try:
            r.run_harness_passes(args, paths[split], split, ids[split], model)
            return 0
        except r.IncompleteEvaluation:
            return 3
        except r.EvaluationError as exc:
            print(f"{split}: {exc}", flush=True)
            return 1

    with ThreadPoolExecutor(max_workers=len(splits)) as pool:
        futures = {pool.submit(run_one, split): split for split in splits}
        while futures:
            if observer:
                observer.tick()
                observer.snapshot()
            for future in list(futures):
                if future.done():
                    split = futures.pop(future)
                    codes[split] = future.result()
                    print(f"[{r.now_iso()}] split '{split}' finished with rc={codes[split]}", flush=True)
            if futures:
                time.sleep(0.5)
    return codes


def run_judge_only(args: argparse.Namespace) -> int:
    judge_argv = [
        "all",
        "--suite", args.suite,
        "--model", args.model,
        "--base-url", args.base_url,
        "--output-root", str(args.output_root),
        "--judge-model", args.judge_model,
        "--judge-base-url", args.judge_base_url,
        "--workers", str(args.judge_workers),
        "--temperature", str(args.judge_temperature),
    ]
    parsed = j.build_parser().parse_args(judge_argv)
    j.validate_arguments(parsed)
    api_key = os.environ.get("JUDGE_API_KEY", "").strip()
    if not api_key:
        raise r.EvaluationError("JUDGE_API_KEY environment variable is required for Judge scoring")
    lock = j.acquire_judge_lock(parsed)
    try:
        target_id, target_info = r.resolve_target(parsed)
        all_rows, split_ids = r.load_and_validate_dataset(parsed.suite)
        prepared = {
            split: j.prepare_split(split, target_id, args.output_root, all_rows, split_ids)
            for split in ("easy", "hard")
        }
        payloads = {
            split: j.judge_split(parsed, api_key, target_id, target_info, all_rows, prepared[split])
            for split in ("easy", "hard")
        }
        j.write_all_summary(target_id, args.output_root, payloads)
        return int(any(p["summary"]["total"]["judge_failed"] for p in payloads.values())) * 2
    finally:
        lock.close()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.mode == "check-tools":
        if args.dry_run:
            print(json.dumps({"mode": "check-tools", "dry_run": True}, indent=2))
            return 0
        from check_tools import main as check_tools_main
        return check_tools_main()

    if args.dry_run:
        plan = {
            "mode": args.mode,
            "suite": args.suite,
            "model": args.model or "<MODEL_NAME>",
            "base_url": args.base_url,
            "output_root": str(args.output_root),
            "dataset_csv": str(r.get_dataset_csv()),
            "archives_dir": str(r.get_archives_dir()),
            "agent_env_prefix": str(r.get_agent_env()),
            "skills_dir": str(r.get_skills_dir()),
            "judge_model": args.judge_model,
            "judge_base_url": args.judge_base_url,
            "protocol": protocol_record(args),
        }
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    if args.mode == "judge":
        return run_judge_only(args)

    target_id, target_info = r.resolve_target(args)
    model_name = r.served_model_name(target_id)
    rows, ids = r.load_and_validate_dataset(args.suite)
    missing = r.missing_archives(rows)
    if missing:
        raise r.EvaluationError(f"Missing problem zip archives in {r.get_archives_dir()}: {missing}")
    r.validate_inference_dependencies()

    if not os.environ.get("SERPER_API_KEY", "").strip():
        raise r.EvaluationError("SERPER_API_KEY environment variable is required for web_search")
    if args.mode != "infer" and not os.environ.get("JUDGE_API_KEY", "").strip():
        raise r.EvaluationError("JUDGE_API_KEY environment variable is required for live/final Judge scoring")

    ready, _, srv_err = r.probe_server(args.base_url, model_name)
    if not ready:
        raise r.EvaluationError(f"Model endpoint {args.base_url} unavailable: {srv_err}")

    if not args.skip_tool_preflight and os.environ.get("BMB_SKIP_PREFLIGHT") != "1":
        attempts = int(os.environ.get("BMB_TOOL_PREFLIGHT_ATTEMPTS", "3"))
        for attempt in range(attempts):
            rc = subprocess.run(
                [str(r.get_runner_python()), str(HERE / "check_tools.py")],
                env=r.clean_solver_environment(args.base_url),
            ).returncode
            if rc == 0:
                break
            if attempt + 1 == attempts:
                raise r.EvaluationError("Serper/Jina tool preflight failed; aborting before model inference")
            time.sleep(5)

    args.output_root.mkdir(parents=True, exist_ok=True)
    lock_file = (args.output_root / "run.lock").open("w")
    if _HAVE_FCNTL:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)

    splits = ["easy", "hard"] if args.mode in ("all", "infer") else [args.mode]
    shm_base = Path("/dev/shm") if Path("/dev/shm").is_dir() else Path(tempfile.gettempdir())
    pool_hash = hashlib.sha256((str(args.output_root) + model_name).encode()).hexdigest()[:20]
    os.environ["BMB_POOL_SIZE"] = str(args.num_workers)
    os.environ["BMB_POOL_DIR"] = str(shm_base / f"bio_shared_pool_{os.getuid()}" / pool_hash)

    paths = {split: r.build_paths(args.output_root, target_id, split) for split in splits}
    for split in splits:
        paths[split]["run_dir"].mkdir(parents=True, exist_ok=True)
        r.write_or_validate_manifest(args, paths[split], split, target_info, model_name)

    checkpoint_root = next(iter(paths.values()))["checkpoint_root"]
    record_path = checkpoint_root / "protocol.json"
    current_proto = protocol_record(args)
    if record_path.exists() and json.loads(record_path.read_text()) != current_proto:
        raise r.EvaluationError("Protocol parameters differ from existing output root; choose a fresh --output-root")
    r.atomic_json(record_path, current_proto)

    judge_args = j.build_parser().parse_args([
        "all" if len(splits) == 2 else splits[0],
        "--suite", args.suite,
        "--model", model_name,
        "--base-url", args.base_url,
        "--output-root", str(args.output_root),
        "--judge-model", args.judge_model,
        "--judge-base-url", args.judge_base_url,
        "--workers", str(args.judge_workers),
        "--temperature", str(args.judge_temperature),
    ])
    judge_lock = None
    observer = None
    try:
        if args.mode != "infer":
            j.validate_arguments(judge_args)
            judge_lock = j.acquire_judge_lock(judge_args)
            observer = LiveJudge(judge_args, os.environ["JUDGE_API_KEY"], target_id, rows, ids)

        codes = run_inference_splits(args, paths, splits, ids, model_name, observer)
        if observer:
            observer.tick()
            while observer.futures:
                time.sleep(0.3)
                observer.tick()
                observer.snapshot()
            observer.snapshot(stopped=True)
            observer.close()
            observer = None

        infer_failed = any(codes.values())
        if args.mode != "infer":
            prepared = {s: j.prepare_split(s, target_id, args.output_root, rows, ids) for s in splits}
            payloads = {
                s: j.judge_split(judge_args, os.environ["JUDGE_API_KEY"], target_id, target_info, rows, prepared[s])
                for s in splits
            }
            if len(splits) == 2:
                j.write_all_summary(target_id, args.output_root, payloads)
            judge_failed = any(p["summary"]["total"]["judge_failed"] for p in payloads.values())
            return 2 if (infer_failed or judge_failed) else 0
        return 2 if infer_failed else 0
    finally:
        if observer:
            observer.close()
        if judge_lock:
            judge_lock.close()
        lock_file.close()


if __name__ == "__main__":
    raise SystemExit(main())
