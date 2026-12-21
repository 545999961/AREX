"""Rubric-based binary LLM Judge for BioMysteryBench Easy/Hard inference results."""
from __future__ import annotations

import argparse
import codecs
import csv
import hashlib
import io
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from biomystery_runtime.answers import answer_from_record, response_from_record
from biomystery_runtime.runner_core import (
    DEFAULT_BASE_URL,
    EXCLUDED_85_IDS,
    RUNTIME_DIR,
    SUITE_COUNTS,
    EvaluationError,
    atomic_bytes,
    atomic_json,
    atomic_text,
    build_paths,
    get_dataset_csv,
    load_and_validate_dataset,
    load_canonical,
    now_iso,
    resolve_target,
    served_model_name,
    sha256_file,
)

JUDGE_PROMPT_VERSION = "biomystery-strict-binary-v4-20260910"
DEFAULT_JUDGE_MODEL = "gpt-4.1"
DEFAULT_JUDGE_BASE_URL = "https://api.openai.com/v1"

JUDGE_SYSTEM = (
    "You are a strict grader for a bioinformatics benchmark. You are given a "
    "QUESTION, a GRADING RUBRIC containing the correct answer and scoring "
    "requirements, and a SOLVER RESPONSE. Apply the rubric exactly. Award "
    "score 1 only when the response's final answer satisfies the rubric; "
    "otherwise award score 0. Missing, evasive, contradictory, or unusable "
    "final answers score 0. Do not reward plausible reasoning when the final "
    "answer is wrong. Do not reject an otherwise rubric-compliant answer solely "
    "because confidence is low or the explanation is poorly written, unless the "
    "rubric explicitly requires these properties. Apply every other rubric constraint, "
    "including any restrictions on how the answer was obtained. Return only one JSON object with exactly this shape: "
    '{"score": 1, "reason": "one short sentence"} or '
    '{"score": 0, "reason": "one short sentence"}.'
)
JUDGE_USER = """QUESTION:
{question}

GRADING RUBRIC:
{rubric}

SOLVER RESPONSE:
{response}

Apply the rubric strictly and return only the JSON object."""

_thread_state = threading.local()


def judge_request_options(model: str, base_url: str) -> dict[str, Any]:
    from urllib.parse import urlparse

    if urlparse(base_url).hostname == "api.deepseek.com" and (
        os.environ.get("JUDGE_DISABLE_THINKING") == "1" or model.startswith("deepseek-")
    ):
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    if os.environ.get("JUDGE_DISABLE_THINKING") == "1":
        return {
            "reasoning_effort": "none",
            "extra_body": {"chat_template_kwargs": {"thinking": False, "enable_thinking": False}},
        }
    return {}


def acquire_judge_lock(args):
    import fcntl
    args.output_root.mkdir(parents=True, exist_ok=True)
    handle = (args.output_root / ".judge.lock").open("a")
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


def append_line(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text.rstrip("\n") + "\n")
        handle.flush()


def final_answer_line(response: str | dict[str, Any]) -> str:
    record = response if isinstance(response, dict) else {"response": response}
    return answer_from_record(record)


def response_for_judge(response: str | dict[str, Any]) -> str:
    record = response if isinstance(response, dict) else {"response": response}
    return response_from_record(record)


def judge_cache_key(
    judge_model: str,
    judge_base_url: str,
    judge_temperature: float,
    problem_id: str,
    question: str,
    rubric: str,
    response: str | dict[str, Any],
) -> str:
    actual_response = response_for_judge(response)
    payload = {
        "prompt_version": JUDGE_PROMPT_VERSION,
        "judge_model": judge_model,
        "judge_base_url": judge_base_url,
        "judge_temperature": judge_temperature,
        "request_options": judge_request_options(judge_model, judge_base_url),
        "problem_id": problem_id,
        "question": question,
        "rubric": rubric,
        "solver_response": actual_response,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def cached_judge_key(args, pid, gold, source, cache):
    return judge_cache_key(
        args.judge_model, args.judge_base_url, args.temperature,
        pid, gold["question"], gold["answer_rubric"], source,
    )


def verdict_provenance(args, verdict):
    if not verdict:
        return {}
    return {
        "judge_model": verdict.get("judge_model", args.judge_model),
        "judge_base_url": verdict.get("judge_base_url", args.judge_base_url),
        "judge_cache_key": verdict.get("cache_key"),
    }


def parse_verdict(text: str) -> tuple[int | None, str]:
    text = (text or "").strip()
    candidates = [text]
    if text.startswith("```") and text.endswith("```"):
        candidates.append(re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I))
    left, right = text.find("{"), text.rfind("}")
    if left >= 0 and right > left:
        candidates.append(text[left : right + 1])
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue
        score = payload.get("score")
        if isinstance(score, bool) or score not in (0, 1, 0.0, 1.0):
            continue
        reason = str(payload.get("reason") or "").strip()
        return int(score), reason[:500]
    return None, "Judge response was not a JSON object with binary score 0 or 1"


def safe_error(exc: BaseException, api_key: str) -> str:
    value = f"{type(exc).__name__}: {exc}"
    if api_key:
        value = value.replace(api_key, "[REDACTED]")
    return value[:2000]


def get_judge_client(api_key: str, base_url: str):
    client = getattr(_thread_state, "judge_client", None)
    identity = getattr(_thread_state, "judge_client_identity", None)
    if client is None or identity != (base_url, api_key):
        from openai import OpenAI
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=120.0, max_retries=0)
        _thread_state.judge_client = client
        _thread_state.judge_client_identity = (base_url, api_key)
    return client


def judge_one(
    *,
    api_key: str,
    base_url: str,
    judge_model: str,
    temperature: float,
    problem_id: str,
    question: str,
    rubric: str,
    solver_response: str | dict[str, Any],
) -> dict[str, Any]:
    key = judge_cache_key(judge_model, base_url, temperature, problem_id, question, rubric, solver_response)
    prompt = JUDGE_USER.format(question=question, rubric=rubric, response=response_for_judge(solver_response))
    raw = ""
    last_error = ""
    for attempt in range(1, 11):
        try:
            completion = get_judge_client(api_key, base_url).chat.completions.create(
                model=judge_model,
                messages=[
                    {"role": "system", "content": JUDGE_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                temperature=temperature,
                max_tokens=512 if attempt <= 3 else 1024,
                **judge_request_options(judge_model, base_url),
            )
            if not completion.choices:
                raise RuntimeError("Judge response has no choices")
            raw = (completion.choices[0].message.content or "").strip()
            if not raw:
                finish_reason = getattr(completion.choices[0], "finish_reason", "")
                raise RuntimeError(f"Judge returned empty content; finish_reason={finish_reason}")
            score, reason = parse_verdict(raw)
            if score is not None:
                return {
                    "cache_key": key,
                    "id": problem_id,
                    "score": score,
                    "reason": reason,
                    "raw": raw[:4000],
                    "judge_model": judge_model,
                    "judge_base_url": base_url,
                    "prompt_version": JUDGE_PROMPT_VERSION,
                    "judged_at": now_iso(),
                    "api_attempts": attempt,
                }
            last_error = reason + ": " + raw[:300]
        except Exception as exc:
            last_error = safe_error(exc, api_key)
        if attempt < 10:
            time.sleep(10)
    return {
        "cache_key": key,
        "id": problem_id,
        "score": None,
        "reason": "JUDGE_FAILED: " + last_error,
        "raw": raw[:4000],
        "judge_model": judge_model,
        "judge_base_url": base_url,
        "prompt_version": JUDGE_PROMPT_VERSION,
        "judged_at": now_iso(),
        "api_attempts": 10,
    }


def load_successful_cache(path: Path) -> dict[str, dict[str, Any]]:
    cache: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return cache
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("score") in (0, 1, 0.0, 1.0) and row.get("cache_key"):
                row["score"] = int(row["score"])
                cache[str(row["cache_key"])] = row
    return cache


def write_frozen_dataset(all_rows: list[dict[str, str]], ordered_ids: list[str], output: Path) -> None:
    by_id = {row["id"].strip(): row for row in all_rows}
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(all_rows[0].keys()))
    writer.writeheader()
    writer.writerows(by_id[problem_id] for problem_id in ordered_ids)
    atomic_bytes(output, codecs.BOM_UTF8 + buffer.getvalue().encode("utf-8"))


def totals(detail: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "total": len(detail),
        "correct": sum(row["score"] == 1 for row in detail),
        "wrong": sum(row["score"] == 0 for row in detail),
        "judge_failed": sum(row["score"] is None for row in detail),
    }


def prepare_split(
    split: str,
    target_id: str,
    output_root: Path,
    all_rows: list[dict[str, str]],
    split_ids: dict[str, list[str]],
) -> dict[str, Any]:
    paths = build_paths(output_root, target_id, split)
    ordered_ids = split_ids[split]
    model = served_model_name(target_id)
    canonical = load_canonical(paths["canonical"], ordered_ids, model)
    row_by_id = {row["id"].strip(): row for row in all_rows}
    return {
        "split": split,
        "paths": paths,
        "ordered_ids": ordered_ids,
        "model": model,
        "canonical": canonical,
        "row_by_id": row_by_id,
    }


def write_judge_manifest(args: argparse.Namespace, target_info: dict[str, Any], prepared: dict[str, Any]) -> None:
    paths = prepared["paths"]
    dataset_path = get_dataset_csv()
    atomic_json(
        paths["judge_manifest"],
        {
            "created_at": now_iso(),
            "split": prepared["split"],
            "benchmark_suite": args.suite,
            "target": target_info,
            "served_model": prepared["model"],
            "official_dataset": {"path": str(dataset_path), "sha256": sha256_file(dataset_path)},
            "frozen_split_dataset": {"path": str(paths["subset_dataset"]), "sha256": sha256_file(paths["subset_dataset"])},
            "canonical": {
                "path": str(paths["canonical"]),
                "sha256": sha256_file(paths["canonical"]),
                "rows": len(prepared["ordered_ids"]),
            },
            "judge": {
                "model": args.judge_model,
                "base_url": args.judge_base_url,
                "temperature": args.temperature,
                "workers": args.workers,
                "answer_parser_sha256": sha256_file(RUNTIME_DIR / "answers.py"),
                "prompt_version": JUDGE_PROMPT_VERSION,
                "api_key_stored": False,
            },
        },
    )


def judge_split(
    args: argparse.Namespace,
    api_key: str,
    target_id: str,
    target_info: dict[str, Any],
    all_rows: list[dict[str, str]],
    prepared: dict[str, Any],
) -> dict[str, Any]:
    split = prepared["split"]
    paths = prepared["paths"]
    paths["run_dir"].mkdir(parents=True, exist_ok=True)
    write_frozen_dataset(all_rows, prepared["ordered_ids"], paths["subset_dataset"])
    write_judge_manifest(args, target_info, prepared)
    cache = load_successful_cache(paths["judge_cache"])
    pending: dict[str, dict[str, Any]] = {}

    for problem_id in prepared["ordered_ids"]:
        gold = prepared["row_by_id"][problem_id]
        source = prepared["canonical"][problem_id]
        key = cached_judge_key(args, problem_id, gold, source, cache)
        if key not in cache:
            pending[key] = {
                "problem_id": problem_id,
                "question": gold["question"],
                "rubric": gold["answer_rubric"],
                "solver_response": source,
            }

    start_line = (
        f"[{now_iso()}] split={split} total={len(prepared['ordered_ids'])} "
        f"cached={len(prepared['ordered_ids']) - len(pending)} pending={len(pending)} "
        f"judge_model={args.judge_model}"
    )
    append_line(paths["judge_log"], start_line)
    print(start_line, flush=True)

    if pending:
        with paths["judge_cache"].open("a", encoding="utf-8") as cache_handle:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futures = {
                    pool.submit(
                        judge_one,
                        api_key=api_key,
                        base_url=args.judge_base_url,
                        judge_model=args.judge_model,
                        temperature=args.temperature,
                        **item,
                    ): key
                    for key, item in pending.items()
                }
                for completed_count, future in enumerate(as_completed(futures), 1):
                    verdict = future.result()
                    cache[verdict["cache_key"]] = verdict
                    cache_handle.write(json.dumps(verdict, ensure_ascii=False) + "\n")
                    cache_handle.flush()
                    os.fsync(cache_handle.fileno())
                    progress = (
                        f"[{completed_count}/{len(futures)}] {verdict['id']} -> "
                        f"{verdict['score']} {verdict['reason'][:160]}"
                    )
                    print(progress, flush=True)
                    append_line(paths["judge_log"], progress)

    detail: list[dict[str, Any]] = []
    for problem_id in prepared["ordered_ids"]:
        gold = prepared["row_by_id"][problem_id]
        source = prepared["canonical"][problem_id]
        key = cached_judge_key(args, problem_id, gold, source, cache)
        verdict = cache.get(key)
        detail.append(
            {
                "id": problem_id,
                "split": split,
                "score": None if verdict is None else verdict.get("score"),
                "model_answer": final_answer_line(source),
                "judge_reason": "missing verdict" if verdict is None else verdict.get("reason", ""),
                "judge_attempts": None if verdict is None else verdict.get("api_attempts"),
                "judged_at": None if verdict is None else verdict.get("judged_at"),
                "source_status": source.get("status"),
                "source_exit_reason": source.get("exit_reason"),
                **verdict_provenance(args, verdict),
            }
        )

    aggregate = totals(detail)
    summary = {
        "created_at": now_iso(),
        "split": split,
        "benchmark_suite": args.suite,
        "served_model": prepared["model"],
        "judge_model": args.judge_model,
        "judge_base_url": args.judge_base_url,
        "judge_prompt_version": JUDGE_PROMPT_VERSION,
        "judge_temperature": args.temperature,
        "total": aggregate,
    }
    payload = {"summary": summary, "detail": detail}
    atomic_json(paths["judge_result"], payload)

    percentage = 100.0 * aggregate["correct"] / aggregate["total"]
    markdown = f"""# BioMysteryBench {split.capitalize()} Judge Summary

- Solver Model: `{prepared['model']}`
- Judge Model: `{args.judge_model}`
- Accuracy: **{aggregate['correct']}/{aggregate['total']} ({percentage:.2f}%)**
- Wrong: {aggregate['wrong']}
- Judge Failed: {aggregate['judge_failed']}
"""
    atomic_text(paths["judge_summary"], markdown)
    print(
        f"FINAL {split.upper()}: {aggregate['correct']}/{aggregate['total']} = "
        f"{percentage:.2f}% | wrong={aggregate['wrong']} | judge_failed={aggregate['judge_failed']}",
        flush=True,
    )
    return payload


def write_all_summary(
    target_id: str,
    output_root: Path,
    payloads: dict[str, dict[str, Any]],
) -> tuple[Path, Path]:
    checkpoint_root = build_paths(output_root, target_id, "easy")["checkpoint_root"]
    easy = payloads["easy"]["summary"]["total"]
    hard = payloads["hard"]["summary"]["total"]
    full = {
        "total": easy["total"] + hard["total"],
        "correct": easy["correct"] + hard["correct"],
        "wrong": easy["wrong"] + hard["wrong"],
        "judge_failed": easy["judge_failed"] + hard["judge_failed"],
    }
    suite = payloads["easy"]["summary"]["benchmark_suite"]
    label = "Subset85" if suite == "available85" else "Full90"
    aggregate_key = "subset85" if suite == "available85" else "full90"
    result_path = checkpoint_root / "judge_all.json"
    summary_path = checkpoint_root / "SUMMARY_ALL.md"
    easy_pct = 100.0 * easy["correct"] / easy["total"] if easy["total"] else 0.0
    hard_pct = 100.0 * hard["correct"] / hard["total"] if hard["total"] else 0.0
    full_pct = 100.0 * full["correct"] / full["total"] if full["total"] else 0.0
    judged = full["total"] - full["judge_failed"]
    judged_pct = 100.0 * full["correct"] / judged if judged else 0.0

    payload = {
        "created_at": now_iso(),
        "served_model": served_model_name(target_id),
        "benchmark_suite": suite,
        "easy": {**easy, "accuracy_pct": round(easy_pct, 2)},
        "hard": {**hard, "accuracy_pct": round(hard_pct, 2)},
        aggregate_key: {
            **full,
            "accuracy_full_lb_pct": round(full_pct, 2),
            "accuracy_judged_pct": round(judged_pct, 2),
        },
        "excluded_ids": sorted(EXCLUDED_85_IDS) if suite == "available85" else [],
        "split_result_files": {
            split: str(build_paths(output_root, target_id, split)["judge_result"])
            for split in ("easy", "hard")
        },
    }
    atomic_json(result_path, payload)
    markdown = f"""# BioMysteryBench {label} Evaluation Summary

- Solver Model: `{served_model_name(target_id)}`
- Easy: **{easy['correct']}/{easy['total']} ({easy_pct:.2f}%)** (Judge Failed: {easy['judge_failed']})
- Hard: **{hard['correct']}/{hard['total']} ({hard_pct:.2f}%)** (Judge Failed: {hard['judge_failed']})
- **{label} Overall**: **{full['correct']}/{full['total']} ({full_pct:.2f}% Full-LB / {judged_pct:.2f}% Judged)**
- Wrong: {full['wrong']} | Judge Failed: {full['judge_failed']}
"""
    atomic_text(summary_path, markdown)
    print(
        f"{label.upper()}: {full['correct']}/{full['total']} = {full_pct:.2f}% "
        f"(Easy {easy['correct']}/{easy['total']}={easy_pct:.2f}%, "
        f"Hard {hard['correct']}/{hard['total']}={hard_pct:.2f}%) | judge_failed={full['judge_failed']}",
        flush=True,
    )
    print(f"Summary written to: {summary_path}", flush=True)
    return result_path, summary_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Judge BioMysteryBench canonical inference results.")
    parser.add_argument("split", choices=("easy", "hard", "all"))
    parser.add_argument("--suite", choices=tuple(SUITE_COUNTS), default="full90")
    parser.add_argument("--model", default=os.environ.get("MODEL_NAME", ""))
    parser.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--output-root", type=Path, default=Path(os.environ.get("OUTPUT_ROOT", "results")))
    parser.add_argument("--judge-model", default=os.environ.get("JUDGE_MODEL", DEFAULT_JUDGE_MODEL))
    parser.add_argument("--judge-base-url", default=os.environ.get("JUDGE_BASE_URL", DEFAULT_JUDGE_BASE_URL))
    parser.add_argument("--workers", type=int, default=int(os.environ.get("JUDGE_WORKERS", "8")))
    parser.add_argument("--temperature", type=float, default=float(os.environ.get("JUDGE_TEMPERATURE", "0.0")))
    return parser


def validate_arguments(args: argparse.Namespace) -> None:
    args.judge_model = args.judge_model.strip()
    args.judge_base_url = args.judge_base_url.strip().rstrip("/")
    if not args.judge_model or not args.judge_base_url:
        raise EvaluationError("Judge model and base URL must not be empty")
    if args.workers < 1:
        raise EvaluationError("--workers must be positive")
    if args.temperature < 0:
        raise EvaluationError("--temperature must not be negative")


def main() -> int:
    args = build_parser().parse_args()
    lock = None
    try:
        validate_arguments(args)
        api_key = os.environ.get("JUDGE_API_KEY", "").strip()
        if not api_key:
            raise EvaluationError("JUDGE_API_KEY environment variable is not set")
        lock = acquire_judge_lock(args)
        target_id, target_info = resolve_target(args)
        output_root = args.output_root.expanduser().resolve()
        all_rows, split_ids = load_and_validate_dataset(args.suite)
        selected_splits = ("easy", "hard") if args.split == "all" else (args.split,)
        prepared = {
            split: prepare_split(split, target_id, output_root, all_rows, split_ids)
            for split in selected_splits
        }
        payloads = {
            split: judge_split(args, api_key, target_id, target_info, all_rows, prepared[split])
            for split in selected_splits
        }
        if args.split == "all":
            write_all_summary(target_id, output_root, payloads)
        failed = sum(p["summary"]["total"]["judge_failed"] for p in payloads.values())
        return 0 if failed == 0 else 2
    except EvaluationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        if lock:
            lock.close()


if __name__ == "__main__":
    raise SystemExit(main())
