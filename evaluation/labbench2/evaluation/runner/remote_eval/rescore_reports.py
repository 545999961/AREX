#!/usr/bin/env python3
"""Re-run only failed LLM-judge calls in persisted LABBench2 reports.

The answer model is never called by this program.  Successful judgments are
checkpointed as JSONL and can be resumed after an interrupted run.  Reports
are updated only with successful judge results, and the original JSON is kept
next to each report as ``report.pre_rescore.json``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import hashlib
from remote_eval.score_integrity import valid_score, case_input_sha256, legacy_truncated, ensure_usage
from dataclasses import dataclass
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


def score_reason(case: dict[str, Any]) -> str:
    score = case.get("scores", {}).get("HybridEvaluator", {})
    return str(score.get("reason") or "") if isinstance(score, dict) else ""


def is_truncated_answer(answer: str) -> bool:
    # evals/report.py truncates JSON answers to exactly 2,000 characters.
    return len(answer) == 2000 and answer.endswith("...")


@dataclass(frozen=True)
class Target:
    key: str
    report_path: Path
    case_index: int
    tag: str
    mode: str
    case_id: str
    question: str
    expected_output: str
    answer: str
    answer_source: str
    report_input_sha256: str = ""


def _normalized(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def recover_answers_from_text_report(report_path: Path) -> dict[str, str]:
    """Recover the less-truncated Model Output column from the Rich text report."""
    text_path = report_path.with_suffix(".txt")
    if not text_path.is_file():
        return {}
    answers: dict[str, str] = {}
    current_id: str | None = None
    output_lines: list[str] = []
    for line in text_path.read_text().splitlines():
        if not line.startswith("│"):
            continue
        cells = line.split("│")
        if len(cells) < 8:
            continue
        case_id = cells[1].strip()
        if case_id:
            if current_id is not None:
                answers[current_id] = "\n".join(output_lines).rstrip()
            current_id = case_id
            output_lines = []
        if current_id is not None:
            output_lines.append(cells[4].strip())
    if current_id is not None:
        answers[current_id] = "\n".join(output_lines).rstrip()
    return answers


def collect_targets(
    reports_root: Path, *, all_semantic: bool = False
) -> tuple[list[Target], list[str]]:
    targets: list[Target] = []
    truncated: list[str] = []
    for report_path in sorted(reports_root.glob("*/*/report.json")):
        report = json.loads(report_path.read_text())
        text_answers = recover_answers_from_text_report(report_path)
        relative = report_path.relative_to(reports_root)
        tag, mode = relative.parts[:2]
        if tag in PROGRAMMATIC_TAGS:
            continue
        for index, case in enumerate(report.get("cases", [])):
            answer = str(case.get("llm_answer") or "")
            if not answer.strip():
                continue
            if not all_semantic and valid_score(case):
                continue
            case_id = str(case.get("id") or "")
            key = f"{tag}/{mode}/{case_id}"
            answer_source = "report.json"
            if legacy_truncated(str(case.get("question") or ""), 2000):
                truncated.append(key)
                continue
            if legacy_truncated(answer, 100000):
                truncated.append(key)
                continue
            if is_truncated_answer(answer):
                recovered = text_answers.get(case_id, "")
                json_prefix = _normalized(answer[:-3])[:200]
                recovered_normalized = _normalized(recovered)
                text_still_truncated = len(recovered) >= 4997 and recovered.endswith("...")
                if (
                    not recovered
                    or not recovered_normalized.startswith(json_prefix)
                    or text_still_truncated
                ):
                    truncated.append(key)
                    continue
                answer = recovered
                answer_source = "report.txt"
            targets.append(
                Target(
                    key=key,
                    report_path=report_path,
                    case_index=index,
                    tag=tag,
                    mode=mode,
                    case_id=case_id,
                    question=str(case.get("question") or ""),
                    expected_output=str(case.get("expected_output") or ""),
                    answer=answer,
                    answer_source=answer_source,
                    report_input_sha256=case_input_sha256(case, tag, mode),
                )
            )
    return targets, truncated


def prompt_for(target: Target) -> str:
    from evals.prompts import (
        STRUCTURED_EVALUATION_PROMPT,
        STRUCTURED_EVALUATION_PROMPT_DATA_ACCESS_BENCH_RECALL,
        STRUCTURED_EVALUATION_PROMPT_EXACT_MATCH,
    )

    if target.tag == "dbqa2":
        template = STRUCTURED_EVALUATION_PROMPT_DATA_ACCESS_BENCH_RECALL
    elif target.tag.startswith(("figqa2", "tableqa2", "suppqa2")):
        template = STRUCTURED_EVALUATION_PROMPT_EXACT_MATCH
    else:
        template = STRUCTURED_EVALUATION_PROMPT
    return template.format(
        question=target.question,
        correct_answer=target.expected_output,
        answer=target.answer,
    )


def load_successes(path: Path) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return records
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("status") == "ok" and record.get("key"):
            records[str(record["key"])] = record
    return records


def usage_dict(result: Any) -> dict[str, int]:
    usage = result.usage()
    return {
        "input_tokens": int(getattr(usage, "input_tokens", 0) or 0),
        "output_tokens": int(getattr(usage, "output_tokens", 0) or 0),
        "total_tokens": int(getattr(usage, "total_tokens", 0) or 0),
    }


async def judge_target(
    target: Target, agent: Any, *, attempts: int, semaphore: asyncio.Semaphore
) -> dict[str, Any]:
    async with semaphore:
        last_error = ""
        for attempt in range(1, attempts + 1):
            try:
                result = await agent.run(prompt_for(target))
                evaluation = result.output
                label = str(evaluation.result).lower().strip()
                if label not in {"correct", "incorrect", "unsure"}:
                    raise ValueError(f"unexpected judge result: {label}")
                return {
                    "key": target.key,
                    "status": "ok",
                    "value": 1.0 if label == "correct" else 0.0,
                    "result": label,
                    "reason": str(evaluation.rationale),
                    "attempt": attempt,
                    "answer_source": target.answer_source,
                    "usage": usage_dict(result),
                    "judged_at": utc_now(),
                }
            except Exception as exc:  # provider errors must remain resumable
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < attempts:
                    await asyncio.sleep(min(30, 2 ** (attempt - 1)))
        return {
            "key": target.key,
            "status": "error",
            "error": last_error,
            "attempt": attempts,
            "judged_at": utc_now(),
        }


def recompute_report_summary(report: dict[str, Any]) -> None:
    cases = report.get("cases", [])
    failures = report.get("failures", [])
    total = len(cases) + len(failures)
    correct = 0
    scorer_failures = 0
    for case in cases:
        if not valid_score(case):
            scorer_failures += 1
        elif case["scores"]["HybridEvaluator"]["value"] == 1.0:
            correct += 1
    valid_scored = len(cases) - scorer_failures
    durations = [float(case.get("task_duration", 0) or 0) for case in cases]
    report["summary"] = {
        "total_questions": total,
        "total_completed": len(cases),
        "total_failures": len(failures),
        "valid_scored": valid_scored,
        "scorer_failures": scorer_failures,
        "average_scores": {
            "HybridEvaluator": round(correct / total, 3) if total else 0.0
        },
        "average_duration": round(sum(durations) / len(durations), 3) if durations else 0,
    }


def apply_successes(
    reports_root: Path, successes: dict[str, dict[str, Any]], judge_model: str
) -> int:
    applied = 0
    for report_path in sorted(reports_root.glob("*/*/report.json")):
        report = json.loads(report_path.read_text())
        relative = report_path.relative_to(reports_root)
        tag, mode = relative.parts[:2]
        changed = False
        for case in report.get("cases", []):
            key = f"{tag}/{mode}/{case.get('id') or ''}"
            result = successes.get(key)
            if not result:
                continue
            if result.get("judge_model") != judge_model or result.get("report_input_sha256") != case_input_sha256(case, tag, mode):
                continue
            if not isinstance(case.get("scores"), dict):case["scores"] = {}
            case["scores"]["HybridEvaluator"] = {
                "value": float(result["value"]),
                "reason": result["reason"],
                "judge_model": judge_model,
                "judge_run_id": os.environ.get("LABBENCH_JUDGE_RUN_ID"),
                "rescored_at": result["judged_at"],
            }
            changed = True
            applied += 1
        if changed:
            backup = report_path.with_name("report.pre_rescore.json")
            if not backup.exists():
                shutil.copy2(report_path, backup)
            recompute_report_summary(report)
            atomic_json(report_path, report)
    return applied


async def async_main(args: argparse.Namespace) -> int:
    # Import provider-heavy dependencies only for an actual judge run; this
    # keeps --dry-run usable in lightweight test environments.
    from pydantic_ai import Agent
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider
    from pydantic_ai.settings import ModelSettings

    from evals.models import EvaluationResult

    args.output_root = ensure_usage(args.output_root)
    reports_root = args.output_root.resolve() / "reports"
    checkpoint = args.output_root.resolve() / "judge_rescore.jsonl"
    status_path = args.output_root.resolve() / "judge_rescore_status.json"
    targets, truncated = collect_targets(reports_root, all_semantic=args.all_semantic)
    candidates = load_successes(checkpoint)
    def signature(target):
        judge_url = os.environ.get("JUDGE_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or ""
        payload = [args.judge_model, judge_url, prompt_for(target)]
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()
    by_key = {target.key: target for target in targets}
    successes = {key: rec for key, rec in candidates.items() if key in by_key
                 and rec.get("judge_model") == args.judge_model
                 and rec.get("report_input_sha256") == by_key[key].report_input_sha256
                 and rec.get("judge_input_sha256") == signature(by_key[key])}
    pending = [target for target in targets if target.key not in successes]

    status: dict[str, Any] = {
        "started_at": utc_now(),
        "judge_model": args.judge_model,
        "target_count": len(targets),
        "already_completed": len(targets) - len(pending),
        "pending": len(pending),
        "answers_recovered_from_text_report": sum(
            target.answer_source == "report.txt" for target in targets
        ),
        "truncated_answers_requiring_regeneration": len(truncated),
        "truncated_keys": truncated,
        "state": "running",
    }
    atomic_json(status_path, status)

    judge_model: Any = args.judge_model
    if args.judge_model.startswith(("openai:", "openai-chat:")):
        model_name = args.judge_model.split(":", 1)[1]
        judge_model = OpenAIChatModel(
            model_name,
            provider=OpenAIProvider(
                base_url=os.environ.get("JUDGE_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or None,
                api_key=os.environ.get("JUDGE_API_KEY") or os.environ.get("OPENAI_API_KEY") or None,
            ),
        )

    agent = Agent(
        model=judge_model,
        output_type=EvaluationResult,
        model_settings=ModelSettings(temperature=0.0, timeout=args.timeout),
    )
    semaphore = asyncio.Semaphore(args.parallel)
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    errors = 0
    with checkpoint.open("a", encoding="utf-8", buffering=1) as stream:
        tasks = [
            asyncio.create_task(
                judge_target(target, agent, attempts=args.attempts, semaphore=semaphore)
            )
            for target in pending
        ]
        for completed in asyncio.as_completed(tasks):
            record = await completed
            record["judge_model"] = args.judge_model
            record["report_input_sha256"] = by_key[record["key"]].report_input_sha256
            record["judge_input_sha256"] = signature(by_key[record["key"]])
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            if record["status"] == "ok":
                successes[record["key"]] = record
                apply_successes(reports_root, {record["key"]: record}, args.judge_model)
            else:
                errors += 1

    applied = apply_successes(reports_root, successes, args.judge_model)
    unresolved = sum(not valid_score(case)
                     for report_path in reports_root.glob("*/*/report.json")
                     if report_path.relative_to(reports_root).parts[0] not in PROGRAMMATIC_TAGS
                     for case in json.loads(report_path.read_text()).get("cases", []))
    status.update(
        {
            "finished_at": utc_now(),
            "successful_judgments": len(successes),
            "new_errors": errors,
            "unresolved": unresolved,
            "applied": applied,
            "state": "completed"
            if unresolved == 0 and not truncated
            else "completed_with_unresolved",
        }
    )
    atomic_json(status_path, status)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0 if status["state"] == "completed" else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Re-score persisted LABBench2 answers without re-running the answer model"
    )
    parser.add_argument("output_root", type=Path)
    parser.add_argument(
        "--judge-model",
        default=os.environ.get("LABBENCH_JUDGE_MODEL", "anthropic:claude-sonnet-4-5"),
    )
    parser.add_argument("--parallel", type=int, default=4)
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument(
        "--all-semantic",
        action="store_true",
        help="Rejudge every non-programmatic nonempty answer, not only evaluator errors",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.parallel < 1 or args.attempts < 1 or args.timeout <= 0:
        parser.error("parallel, attempts, and timeout must be positive")

    # Programmatic cloning/seqqa2 evaluators do not use the external judge.
    # Repair their missing scores first, using persisted answers only.  This
    # also catches evaluator plumbing failures that semantic judge repair must
    # not silently skip.
    from remote_eval.repair_programmatic_scores import repair_output_root

    programmatic_status = repair_output_root(args.output_root, dry_run=args.dry_run)

    args.output_root = ensure_usage(args.output_root)
    reports_root = args.output_root.resolve() / "reports"
    targets, truncated = collect_targets(reports_root, all_semantic=args.all_semantic)
    if args.dry_run:
        result = {
            "judge_model": args.judge_model,
            "programmatic_rescore": programmatic_status,
            "judge_targets": len(targets),
            "answers_recovered_from_text_report": sum(
                target.answer_source == "report.txt" for target in targets
            ),
            "truncated_answers_requiring_regeneration": len(truncated),
            "truncated_keys": truncated,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    judge_exit = asyncio.run(async_main(args))
    if programmatic_status.get("state") != "completed":
        return 1
    return judge_exit


if __name__ == "__main__":
    import fcntl, sys
    output = Path(sys.argv[1]); output.mkdir(parents=True, exist_ok=True)
    _lock = (output/"judge_rescore.lock").open("a")
    fcntl.flock(_lock, fcntl.LOCK_EX)
    raise SystemExit(main())
