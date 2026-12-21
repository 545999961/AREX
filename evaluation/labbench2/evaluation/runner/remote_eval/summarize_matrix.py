#!/usr/bin/env python3
"""Aggregate official LABBench2 reports produced by run_matrix.py."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from remote_eval.score_integrity import valid_score, audit_results, ensure_usage


def score_value(case: dict[str, Any]) -> float:
    return float(case['scores']['HybridEvaluator']['value']) if valid_score(case) else 0.0


def score_reason(case: dict[str, Any]) -> str:
    score = case.get("scores", {}).get("HybridEvaluator", {})
    if isinstance(score, dict):
        return str(score.get("reason") or "")
    return ""


def is_scorer_failure(case: dict[str, Any]) -> bool:
    """Upstream catches judge exceptions and serializes them as score zero."""
    return not valid_score(case)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_root", type=Path)
    args = parser.parse_args()
    root = ensure_usage(args.output_root)
    reports = sorted((root / "reports").glob("*/*/report.json"))
    rows: list[dict[str, Any]] = []
    total = completed = failures = correct = scorer_failures = valid_scored = 0
    input_tokens = output_tokens = requests = 0

    for path in reports:
        report = json.loads(path.read_text())
        summary = report.get("summary", {})
        cases = report.get("cases", [])
        row_total = int(summary.get("total_questions", 0))
        row_completed = int(summary.get("total_completed", len(cases)))
        row_failures = int(summary.get("total_failures", 0))
        row_correct = sum(score_value(case) == 1.0 for case in cases)
        row_scorer_failures = sum(is_scorer_failure(case) for case in cases)
        row_valid_scored = row_completed - row_scorer_failures
        usage = report.get("usage", {})
        relative = path.relative_to(root / "reports")
        tag, mode = relative.parts[:2]
        rows.append(
            {
                "tag": tag,
                "mode": mode,
                "total": row_total,
                "completed": row_completed,
                "failures": row_failures,
                "valid_scored": row_valid_scored,
                "scorer_failures": row_scorer_failures,
                "correct": row_correct,
                "accuracy_overall": row_correct / row_total if row_total else 0.0,
                "accuracy_completed": row_correct / row_completed if row_completed else 0.0,
                "accuracy_valid_scored": row_correct / row_valid_scored
                if row_valid_scored
                else None,
                "report": str(path),
            }
        )
        total += row_total
        completed += row_completed
        failures += row_failures
        scorer_failures += row_scorer_failures
        valid_scored += row_valid_scored
        correct += row_correct
        requests += int(usage.get("total_requests", 0))
        input_tokens += int(usage.get("total_input_tokens", 0))
        output_tokens += int(usage.get("total_output_tokens", 0))

    result = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "report_count": len(reports),
        "total_questions": total,
        "total_completed": completed,
        "total_failures": failures,
        "valid_scored": valid_scored,
        "scorer_failures": scorer_failures,
        "correct": correct,
        # This lower bound retains the old field for machine compatibility,
        # but must not be presented as a final benchmark score while scorer
        # failures remain.
        "accuracy_overall": correct / total if total else 0.0,
        "accuracy_completed": correct / completed if completed else 0.0,
        "accuracy_lower_bound": correct / total if total else 0.0,
        "accuracy_valid_scored": correct / valid_scored if valid_scored else None,
        "is_complete": failures == 0 and scorer_failures == 0,
        "usage": {
            "total_requests": requests,
            "total_input_tokens": input_tokens,
            "total_output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
        },
        "combinations": rows,
    }
    manifest_path = root / "sample_manifest.json"
    expected = set()
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text())
        active = manifest.get("active_combos", list(manifest["combos"]))
        expected = {(combo, str(uid)) for combo, spec in manifest["combos"].items()
                    if combo in active and spec.get("execute", True) for uid in spec["ids"]}
    coverage = audit_results(root, expected)
    result["coverage_audit"] = coverage
    result["is_complete"] = coverage["is_complete"]
    result["manifest_available"] = manifest_path.is_file()
    (root / "summary.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )

    lines = [
        "# LABBench2 evaluation summary",
        "",
        f"- Reports: {len(reports)}",
        f"- Questions: {total}",
        f"- Completed: {completed}",
        f"- Task failures: {failures}",
        f"- Scorer failures: {scorer_failures}",
        f"- Valid scored cases: {valid_scored}",
        f"- Correct: {correct}",
        f"- Accuracy (valid scored): {result['accuracy_valid_scored']:.3%}" if result["accuracy_valid_scored"] is not None else "- Accuracy (valid scored): N/A",
        f"- Accuracy lower bound: {result['accuracy_lower_bound']:.3%}",
        "- Final score valid: " + ("yes" if result["is_complete"] else "no"),
        "",
        "| Tag | Mode | Correct | Total | Task failures | Scorer failures | Valid scored |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['tag']} | {row['mode']} | {row['correct']} | {row['total']} | "
            f"{row['failures']} | {row['scorer_failures']} | {row['valid_scored']} |"
        )
    (root / "summary.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
