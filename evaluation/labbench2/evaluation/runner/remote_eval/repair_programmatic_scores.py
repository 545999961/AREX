#!/usr/bin/env python3
"""Repair missing cloning/seqqa2 scores without regenerating model answers."""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import hashlib
import json
import os
import shutil
from remote_eval.score_integrity import valid_score, ensure_usage
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROGRAMMATIC_TAGS = {"cloning", "seqqa2"}
ERROR_PREFIX = "Evaluation failed:"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary, path)


def answer_digest(report: dict[str, Any]) -> str:
    rows = [
        (str(case.get("id") or ""), str(case.get("llm_answer") or ""))
        for case in report.get("cases", [])
    ]
    return hashlib.sha256(
        json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def score_needs_repair(case: dict[str, Any]) -> bool:
    return not valid_score(case)


def recompute_report_summary(report: dict[str, Any]) -> None:
    cases = report.get("cases", [])
    failures = report.get("failures", [])
    total = len(cases) + len(failures)
    correct = 0
    scorer_failures = 0
    for case in cases:
        score = case.get("scores", {}).get("HybridEvaluator")
        if not isinstance(score, dict) or score == {}:
            scorer_failures += 1
        elif str(score.get("reason") or "").startswith(ERROR_PREFIX):
            scorer_failures += 1
        elif float(score.get("value", 0) or 0) == 1.0:
            correct += 1
    durations = [float(case.get("task_duration", 0) or 0) for case in cases]
    report["summary"] = {
        "total_questions": total,
        "total_completed": len(cases),
        "total_failures": len(failures),
        "valid_scored": len(cases) - scorer_failures,
        "scorer_failures": scorer_failures,
        "average_scores": {
            "HybridEvaluator": round(correct / total, 3) if total else 0.0
        },
        "average_duration": round(sum(durations) / len(durations), 3)
        if durations
        else 0,
    }


async def repair_output_root_async(output_root: Path, *, dry_run: bool = False) -> dict[str, Any]:
    # Imports intentionally happen after the run environment is established.
    from pydantic_evals.evaluators import EvaluatorContext

    from evals.evaluators import RewardFunctionEvaluator
    from evals.loader import create_dataset

    output_root = ensure_usage(output_root)
    reports_root = output_root.resolve() / "reports"
    targets: list[tuple[Path, str, str, str]] = []
    for report_path in sorted(reports_root.glob("*/*/report.json")):
        tag, mode = report_path.relative_to(reports_root).parts[:2]
        if tag not in PROGRAMMATIC_TAGS:
            continue
        report = json.loads(report_path.read_text())
        for case in report.get("cases", []):
            if score_needs_repair(case) and case.get("id"):
                targets.append((report_path, tag, mode, str(case["id"])))

    status: dict[str, Any] = {
        "started_at": utc_now(),
        "target_count": len(targets),
        "dry_run": dry_run,
        "state": "running",
        "answers_regenerated": 0,
    }
    if dry_run:
        status.update(state="dry_run_complete", finished_at=utc_now())
        return status

    if targets:
        status.update(state="completed_with_unresolved", applied=0, unresolved=len(targets),
                      errors=len(targets), finished_at=utc_now(),
                      reason="Automatic programmatic replay blocked: these reports do not bind original generated artifacts to the answer. Preserve the original run and reconstruct verified scoring context before repair.")
        atomic_json(output_root.resolve() / "PROGRAMMATIC_RESCORE_STATUS.json", status)
        return status

    by_report: dict[Path, list[tuple[str, str, str]]] = {}
    for report_path, tag, mode, case_id in targets:
        by_report.setdefault(report_path, []).append((tag, mode, case_id))

    evaluator = RewardFunctionEvaluator()
    records: list[dict[str, Any]] = []
    applied = 0
    for report_path, specs in by_report.items():
        tag, mode = specs[0][:2]
        ids = [case_id for _tag, _mode, case_id in specs]
        dataset = create_dataset(
            name=f"programmatic_score_repair_{tag}_{mode}",
            tag=tag,
            ids=ids,
            mode=mode,
            native=True,
        )
        dataset_cases = getattr(dataset, "cases")
        source_cases = {
            str(case.metadata.get("id")): case
            for case in dataset_cases
            if case.metadata and case.metadata.get("id")
        }
        report = json.loads(report_path.read_text())
        answers_before = answer_digest(report)
        changed = False
        for report_case in report.get("cases", []):
            case_id = str(report_case.get("id") or "")
            if case_id not in ids or not score_needs_repair(report_case):
                continue
            source = source_cases.get(case_id)
            if source is None:
                records.append(
                    {
                        "key": f"{tag}/{mode}/{case_id}",
                        "status": "error",
                        "error": "dataset case was not found",
                        "at": utc_now(),
                    }
                )
                continue
            try:
                context = EvaluatorContext(
                    name=source.name,
                    inputs=source.inputs,
                    metadata=source.metadata,
                    expected_output=source.expected_output,
                    output=str(report_case.get("llm_answer") or ""),
                    duration=float(report_case.get("task_duration", 0) or 0),
                    _span_tree=None,
                    attributes={},
                    metrics={},
                )
                result = await evaluator.evaluate(context)
                report_case.setdefault("scores", {})["HybridEvaluator"] = {
                    "value": float(result.value),
                    "reason": str(result.reason),
                    "programmatic_rescored_at": utc_now(),
                }
                records.append(
                    {
                        "key": f"{tag}/{mode}/{case_id}",
                        "status": "ok",
                        "value": float(result.value),
                        "reason": str(result.reason),
                        "at": utc_now(),
                    }
                )
                applied += 1
                changed = True
            except Exception as error:
                records.append(
                    {
                        "key": f"{tag}/{mode}/{case_id}",
                        "status": "error",
                        "error": f"{type(error).__name__}: {error}",
                        "at": utc_now(),
                    }
                )
        if changed:
            backup = report_path.with_name("report.pre_programmatic_rescore.json")
            if not backup.exists():
                shutil.copy2(report_path, backup)
            recompute_report_summary(report)
            if answer_digest(report) != answers_before:
                raise RuntimeError(f"answer content changed while repairing {report_path}")
            atomic_json(report_path, report)

    unresolved = 0
    for report_path in sorted(reports_root.glob("*/*/report.json")):
        tag = report_path.relative_to(reports_root).parts[0]
        if tag not in PROGRAMMATIC_TAGS:
            continue
        report = json.loads(report_path.read_text())
        unresolved += sum(score_needs_repair(case) for case in report.get("cases", []))

    checkpoint = output_root.resolve() / "programmatic_rescore.jsonl"
    if records:
        with checkpoint.open("a", encoding="utf-8") as stream:
            for record in records:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    status.update(
        {
            "finished_at": utc_now(),
            "applied": applied,
            "unresolved": unresolved,
            "errors": sum(record["status"] != "ok" for record in records),
            "state": "completed" if unresolved == 0 else "completed_with_unresolved",
        }
    )
    atomic_json(output_root.resolve() / "PROGRAMMATIC_RESCORE_STATUS.json", status)
    return status


def repair_output_root(output_root: Path, *, dry_run: bool = False) -> dict[str, Any]:
    return asyncio.run(repair_output_root_async(output_root, dry_run=dry_run))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_root", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    args.output_root = ensure_usage(args.output_root)
    args.output_root.mkdir(parents=True, exist_ok=True)
    with (args.output_root / "programmatic_rescore.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        status = repair_output_root(args.output_root, dry_run=args.dry_run)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0 if status["state"] in {"completed", "dry_run_complete"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
