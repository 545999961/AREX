#!/usr/bin/env python3
"""Run and resume the 19 official LABBench2 paper tag/mode combinations."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import threading
import tempfile
import hashlib
import json
import os
import platform
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from remote_eval.score_integrity import ensure_usage


COMBOS = (
    ("cloning", "file"),
    ("cloning", "inject"),
    ("cloning", "retrieve"),
    ("dbqa2", "inject"),
    ("figqa2-img", "file"),
    ("figqa2-pdf", "file"),
    ("figqa2", "inject"),
    ("litqa3", "inject"),
    ("patentqa", "inject"),
    ("protocolqa2", "file"),
    ("seqqa2", "file"),
    ("seqqa2", "inject"),
    ("seqqa2", "retrieve"),
    ("sourcequality", "file"),
    ("suppqa2", "inject"),
    ("tableqa2-img", "file"),
    ("tableqa2-pdf", "file"),
    ("tableqa2", "inject"),
    ("trialqa", "inject"),
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


_WRITE_LOCK = threading.RLock()

def atomic_json(path: Path, value: Any) -> None:
    with _WRITE_LOCK:
        _atomic_json(path, value)

def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def report_item_ids(report: dict[str, Any]) -> list[str]:
    return [
        str(item["id"])
        for kind in ("cases", "failures")
        for item in report.get(kind, [])
        if item.get("id") is not None
    ]


def valid_report(
    path: Path,
    expected_limit: int | None,
    expected_ids: list[str] | None = None,
) -> bool:
    if not path.is_file():
        return False
    try:
        report = json.loads(path.read_text())
        total = int(report["summary"]["total_questions"])
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return False
    if expected_limit is not None and total != expected_limit:
        return False
    if total <= 0:
        return False
    if expected_ids is not None:
        actual_ids = report_item_ids(report)
        return (
            len(actual_ids) == len(expected_ids)
            and len(actual_ids) == len(set(actual_ids))
            and set(actual_ids) == set(expected_ids)
        )
    return True


def load_sample_manifest(path: Path) -> tuple[dict[str, Any], str]:
    raw = path.read_bytes()
    manifest = json.loads(raw)
    if manifest.get("schema_version") != "labbench2_fixed_stratified_sample_v1":
        raise ValueError("Unsupported sample manifest schema_version")
    combos = manifest.get("combos")
    if not isinstance(combos, dict):
        raise TypeError("Sample manifest combos must be an object")
    official = {f"{tag}/{mode}" for tag, mode in COMBOS}
    if set(combos) != official:
        raise ValueError(
            "Sample manifest must contain the exact official matrix; "
            f"missing={sorted(official - set(combos))}, "
            f"extra={sorted(set(combos) - official)}"
        )
    for key, value in combos.items():
        if not isinstance(value, dict) or not isinstance(value.get("ids"), list):
            raise TypeError(f"Sample manifest {key} must contain an IDs list")
        ids = [str(item_id) for item_id in value["ids"]]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError(f"Sample manifest {key} has empty or duplicate IDs")
        if int(value.get("count", -1)) != len(ids):
            raise ValueError(f"Sample manifest {key} count does not match IDs")
        value["ids"] = ids
    return manifest, hashlib.sha256(raw).hexdigest()


def report_failure_ids(path: Path) -> list[str]:
    report = json.loads(path.read_text())
    return [
        str(item["id"])
        for item in report.get("failures", [])
        if item.get("id") is not None
    ]


def retryable_failure_ids(path: Path) -> list[str]:
    # Overlong genome-injected inputs (>262144 tokens) are now truncated in
    # ToolCallingAgentRunner._user_content while preserving full QUESTION_TEXT in Python,
    # so prior context-length 400 failures are retryable.
    report = json.loads(path.read_text())
    result = []
    for case in report.get("failures", []):
        error = str(case.get("error_message", ""))
        permanent = any(
            marker in error for marker in ("FinalAnswerError", "Model produced no non-empty final answer within the turn budget", "Final turn contained a tool call or invalid protocol"))
        if case.get("id") is not None and not permanent:
            result.append(str(case["id"]))
    return result


def merge_retry_report(base_path: Path, retry_path: Path) -> None:
    """Replace retried IDs in a full report and add retry token usage."""
    base = json.loads(base_path.read_text())
    retry = json.loads(retry_path.read_text())
    retry_items: dict[str, tuple[str, dict[str, Any]]] = {}
    for kind in ("cases", "failures"):
        for item in retry.get(kind, []):
            if item.get("id") is not None:
                retry_items[str(item["id"])] = (kind, item)

    merged_cases: list[dict[str, Any]] = []
    merged_failures: list[dict[str, Any]] = []
    seen: set[str] = set()
    for original_kind in ("cases", "failures"):
        for item in base.get(original_kind, []):
            item_id = str(item.get("id"))
            kind, value = retry_items.get(item_id, (original_kind, item))
            (merged_cases if kind == "cases" else merged_failures).append(value)
            seen.add(item_id)
    for item_id, (kind, value) in retry_items.items():
        if item_id not in seen:
            (merged_cases if kind == "cases" else merged_failures).append(value)

    base["cases"] = merged_cases
    base["failures"] = merged_failures
    base_usage = base.setdefault("usage", {})
    retry_usage = retry.get("usage", {})
    for field in (
        "total_requests",
        "total_input_tokens",
        "total_output_tokens",
        "total_tokens",
    ):
        base_usage[field] = int(base_usage.get(field, 0)) + int(retry_usage.get(field, 0))

    total = len(merged_cases) + len(merged_failures)
    correct_counts: dict[str, int] = {}
    for case in merged_cases:
        for score_name, score in case.get("scores", {}).items():
            value = score.get("value", 0) if isinstance(score, dict) else score
            if value == 1.0:
                correct_counts[score_name] = correct_counts.get(score_name, 0) + 1
    durations = [float(case.get("task_duration", 0)) for case in merged_cases]
    base["summary"] = {
        "total_questions": total,
        "total_completed": len(merged_cases),
        "total_failures": len(merged_failures),
        "average_scores": {
            name: round(count / total, 3) for name, count in correct_counts.items()
        }
        if total
        else {},
        "average_duration": round(sum(durations) / len(durations), 3)
        if durations
        else 0,
    }
    base["timestamp"] = retry.get("timestamp", base.get("timestamp"))
    base.setdefault("retry_reports", []).append(str(retry_path))
    atomic_json(base_path, base)


def build_command(
    *,
    agent: str,
    tag: str,
    mode: str,
    parallel: int,
    report_path: Path,
    limit: int | None = None,
    ids_file: Path | None = None,
) -> list[str]:
    command = [
        sys.executable,
        "-m",
        "evals.run_evals",
        "--agent",
        agent,
        "--tag",
        tag,
        "--mode",
        mode,
        "--parallel",
        str(parallel),
        "--report-path",
        str(report_path),
    ]
    if ids_file is not None:
        command.extend(["--ids-file", str(ids_file)])
    elif limit is not None:
        command.extend(["--limit", str(limit)])
    return command


def run_logged(command: list[str], *, harness: Path, log_path: Path, label: str) -> int:
    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"\n[{utc_now()}] starting {label}\n")
        log.flush()
        completed = subprocess.run(
            command,
            cwd=harness,
            env={**os.environ, "LABBENCH_RUN_COMBO": label.split(" retry", 1)[0]},
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        log.write(f"[{utc_now()}] {label} exit={completed.returncode}\n")
    return completed.returncode


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--runner", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--sample-manifest",
        type=Path,
        help="Fixed per-combination IDs; mutually exclusive with --limit",
    )
    parser.add_argument("--retry-passes", type=int, default=3)
    parser.add_argument("--retry-delay-seconds", type=float, default=30.0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument(
        "--combo",
        action="append",
        help="Run only tag/mode (repeatable), for example seqqa2/inject",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.parallel < 1:
        raise ValueError("--parallel must be positive")
    if args.limit is not None and args.sample_manifest is not None:
        raise ValueError("--limit and --sample-manifest are mutually exclusive")
    harness = args.harness.resolve()
    runner = args.runner.resolve()
    output_root = ensure_usage(args.output_root)
    status_path = output_root / "status.json"
    selected = set(args.combo or [])
    combos = [item for item in COMBOS if not selected or "/".join(item) in selected]
    if selected - {"/".join(item) for item in COMBOS}:
        unknown = ", ".join(sorted(selected - {"/".join(item) for item in COMBOS}))
        raise ValueError(f"Unknown combo(s): {unknown}")

    sample_manifest: dict[str, Any] | None = None
    sample_manifest_sha256: str | None = None
    if args.sample_manifest is not None:
        sample_manifest, sample_manifest_sha256 = load_sample_manifest(
            args.sample_manifest.resolve()
        )
        # Snapshot the exact input beside the reports before any model call.
        atomic_json(output_root / "sample_manifest.json", sample_manifest)

    # The official runner needs Anthropic credentials, but an OpenAI-compatible
    # self-judge only needs the answer-model key. Keep the driver usable when
    # the judge is explicitly routed to the same endpoint.
    if not os.environ.get("LABBENCH_API_KEY"):
        os.environ["LABBENCH_API_KEY"] = os.environ.get("OPENAI_API_KEY") or "EMPTY"
    required_env = ["LABBENCH_API_KEY"]
    missing = [name for name in required_env if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Missing required environment variable(s): " + ", ".join(missing))

    official_commit = subprocess.check_output(
        ["git", "-C", str(harness), "rev-parse", "HEAD"], text=True
    ).strip() if (harness / ".git").exists() else os.environ.get("LABBENCH_OFFICIAL_COMMIT")

    status: dict[str, Any] = {
        "schema_version": 1,
        "started_at": utc_now(),
        "updated_at": utc_now(),
        "hostname": socket.gethostname(),
        "python": sys.version,
        "platform": platform.platform(),
        "official_commit": official_commit,
        "model": os.environ.get("LABBENCH_MODEL"),
        "base_url": os.environ.get("LABBENCH_BASE_URL"),
        "reasoning_effort": os.environ.get("LABBENCH_REASONING_EFFORT"),
        "judge_model": os.environ.get(
            "LABBENCH_JUDGE_MODEL", "anthropic:claude-sonnet-4-5"
        ),
        "limit": args.limit,
        "sample_manifest": str(args.sample_manifest.resolve())
        if args.sample_manifest
        else None,
        "sample_manifest_sha256": sample_manifest_sha256,
        "planned_questions": sum(
            len(sample_manifest["combos"]["/".join(item)]["ids"])
            for item in combos
        )
        if sample_manifest
        else (len(combos) * args.limit if args.limit is not None else None),
        "parallel": args.parallel,
        "retry_passes": args.retry_passes,
        "retry_delay_seconds": args.retry_delay_seconds,
        "combos": {},
    }
    if status_path.exists():
        try:
            previous = json.loads(status_path.read_text())
            status["started_at"] = previous.get("started_at", status["started_at"])
            status["combos"] = previous.get("combos", {})
        except (OSError, json.JSONDecodeError):
            pass
    atomic_json(status_path, status)

    runner_cls = os.environ.get("LABBENCH_RUNNER_CLASS", "ToolCallingAgentRunner")
    agent = f"external:{runner}:{runner_cls}"
    os.environ["LABBENCH_POOL_DIR"] = str(Path("/dev/shm" if Path("/dev/shm").is_dir() else tempfile.gettempdir()) / f"labbench2_pool_{os.getuid()}" / hashlib.sha256(str(output_root).encode()).hexdigest()[:20])
    os.environ["LABBENCH_POOL_SIZE"] = str(args.parallel)
    status["scheduling"] = "shared_question_pool"
    for tag, mode in combos:
        status["combos"].setdefault(f"{tag}/{mode}", {"state": "pending"})
    def run_combo(item):
        tag, mode = item
        failures = 0
        key = f"{tag}/{mode}"
        report_path = output_root / "reports" / tag / mode / "report.json"
        log_path = output_root / "logs" / tag / f"{mode}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)

        expected_ids: list[str] | None = None
        ids_path: Path | None = None
        expected_count = args.limit
        if sample_manifest is not None:
            expected_ids = list(sample_manifest["combos"][key]["ids"])
            expected_count = len(expected_ids)
            ids_path = output_root / "sample_ids" / tag / f"{mode}.txt"
            ids_path.parent.mkdir(parents=True, exist_ok=True)
            ids_path.write_text("\n".join(expected_ids) + "\n", encoding="utf-8")

        resumable = not args.force and valid_report(
            report_path, expected_count, expected_ids
        )
        if resumable and not retryable_failure_ids(report_path):
            terminal_failures = len(report_failure_ids(report_path))
            failures += int(terminal_failures > 0)
            status["combos"][key] = {
                "state": "completed_with_failures" if terminal_failures else "completed",
                "remaining_failures": terminal_failures,
                "report": str(report_path),
                "log": str(log_path),
                "skipped_on_resume": True,
                "updated_at": utc_now(),
            }
            status["updated_at"] = utc_now()
            atomic_json(status_path, status)
            return int(terminal_failures > 0)

        started = time.monotonic()
        status["combos"][key] = {
            "state": "retrying" if resumable else "running",
            "report": str(report_path),
            "log": str(log_path),
            "started_at": utc_now(),
        }
        status["updated_at"] = utc_now()
        atomic_json(status_path, status)

        exit_code = 0
        if not resumable:
            command = build_command(
                agent=agent,
                tag=tag,
                mode=mode,
                parallel=args.parallel,
                report_path=report_path,
                limit=args.limit if sample_manifest is None else None,
                ids_file=ids_path,
            )
            exit_code = run_logged(command, harness=harness, log_path=log_path, label=key)

        retry_count = 0
        if exit_code == 0 and valid_report(
            report_path, expected_count, expected_ids
        ):
            existing_retry_count = len(
                json.loads(report_path.read_text()).get("retry_reports", [])
            )
            for retry_offset in range(1, args.retry_passes + 1):
                retry_index = existing_retry_count + retry_offset
                failed_ids = retryable_failure_ids(report_path)
                if not failed_ids:
                    break
                retry_count = retry_index
                if args.retry_delay_seconds > 0:
                    time.sleep(args.retry_delay_seconds)
                retry_dir = report_path.parent / "retries"
                retry_dir.mkdir(parents=True, exist_ok=True)
                ids_path = retry_dir / f"retry_{retry_index}_ids.txt"
                ids_path.write_text("\n".join(failed_ids) + "\n")
                retry_path = retry_dir / f"retry_{retry_index}.json"
                retry_command = build_command(
                    agent=agent,
                    tag=tag,
                    mode=mode,
                    parallel=args.parallel,
                    report_path=retry_path,
                    ids_file=ids_path,
                )
                retry_exit = run_logged(
                    retry_command,
                    harness=harness,
                    log_path=log_path,
                    label=f"{key} retry {retry_index}",
                )
                if retry_exit != 0 or not valid_report(retry_path, len(failed_ids)):
                    exit_code = retry_exit or 1
                    break
                merge_retry_report(report_path, retry_path)

        remaining_failures = (
            len(report_failure_ids(report_path))
            if valid_report(report_path, expected_count, expected_ids)
            else None
        )
        if exit_code != 0 or remaining_failures is None:
            state = "failed"
        elif remaining_failures:
            state = "completed_with_failures"
        else:
            state = "completed"
        if state != "completed":
            failures += 1
        status["combos"][key] = {
            "state": state,
            "report": str(report_path),
            "log": str(log_path),
            "exit_code": exit_code,
            "retry_count": retry_count,
            "remaining_failures": remaining_failures,
            "duration_seconds": round(time.monotonic() - started, 3),
            "updated_at": utc_now(),
        }
        status["updated_at"] = utc_now()
        atomic_json(status_path, status)
        return failures

    # Each subprocess may schedule questions, but all compete for the same slots.
    # stop-on-error retains its sequential semantics when explicitly requested.
    if args.stop_on_error:
        failures = 0
        for item in combos:
            failed = run_combo(item)
            failures += failed
            if failed:
                break
    else:
        with ThreadPoolExecutor(max_workers=max(1, min(len(combos), args.parallel))) as pool:
            failures = sum(pool.map(run_combo, combos))

    status["finished_at"] = utc_now()
    status["updated_at"] = utc_now()
    status["state"] = "completed" if failures == 0 else "completed_with_failures"
    status["failed_combo_count"] = failures
    atomic_json(status_path, status)
    return 1 if failures else 0


if __name__ == "__main__":
    import fcntl,sys
    argv = sys.argv
    if argv.count('--combo') == 1 and '--output-root' in argv and '--sample-manifest' in argv:
        output = ensure_usage(Path(argv[argv.index('--output-root')+1])); output.mkdir(parents=True,exist_ok=True)
        guard = (output/'.exclusive_group.lock').open('a'); fcntl.flock(guard,fcntl.LOCK_EX)
        combo = argv[argv.index('--combo')+1]; tag,mode = combo.split('/')
        manifest = json.loads(Path(argv[argv.index('--sample-manifest')+1]).read_text())
        ids = manifest['combos'][combo]['ids']; report = output/'reports'/tag/mode/'report.json'
        if valid_report(report,len(ids),ids):
            print('Reusing completed group without regenerating answers', flush=True)
            raise SystemExit(0)
    raise SystemExit(main())
