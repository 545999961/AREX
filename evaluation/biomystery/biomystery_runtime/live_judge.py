"""Incremental live Judge grader while BioMysteryBench inference is running."""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor

from biomystery_runtime import judge as j
from biomystery_runtime.runner_core import EXPECTED_HARNESS_VERSION, is_completed_attempt


class AttemptTail:
    """Read only appended bytes; never consume an unfinished JSONL record."""

    def __init__(self, path, ordered_ids, model):
        self.path = path
        self.ids = set(ordered_ids)
        self.model = model
        self.offset = 0
        self.pending = b""
        self.identity = None
        self.latest = {}
        self.invalid_lines = 0

    def poll(self):
        if not self.path.exists():
            return False
        stat = self.path.stat()
        identity = (stat.st_dev, stat.st_ino)
        changed = False
        if identity != self.identity or stat.st_size < self.offset:
            self.offset = 0
            self.pending = b""
            self.latest = {}
            self.invalid_lines = 0
            self.identity = identity
            changed = True
        with self.path.open("rb") as handle:
            handle.seek(self.offset)
            while chunk := handle.read(1024 * 1024):
                self.offset += len(chunk)
                lines = (self.pending + chunk).split(b"\n")
                self.pending = lines.pop()
                for line in lines:
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                        if not isinstance(row, dict):
                            raise ValueError("attempt must be an object")
                    except (ValueError, UnicodeError):
                        self.invalid_lines += 1
                        changed = True
                        continue
                    pid = str(row.get("id") or row.get("problem_id") or "").strip()
                    if pid in self.ids and row.get("model") == self.model:
                        self.latest[pid] = {
                            key: row[key]
                            for key in (
                                "id", "model", "status", "harness_version", "response",
                                "final_answer", "explanation", "confidence", "exit_reason",
                            )
                            if key in row
                        }
                        changed = True
        return changed


class LiveJudge:
    def __init__(self, args, api_key, target_id, all_rows, split_ids, grade=None):
        self.args = args
        self.api_key = api_key
        self.target_id = target_id
        self.grade = grade or j.judge_one
        self.gold = {row["id"]: row for row in all_rows}
        self.ids = split_ids
        self.splits = ("easy", "hard") if args.split == "all" else (args.split,)
        self.paths = {s: j.build_paths(args.output_root, target_id, s) for s in self.splits}
        for paths in self.paths.values():
            if paths["manifest"].is_file():
                manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
                version = manifest.get("harness", {}).get("version")
                if version != EXPECTED_HARNESS_VERSION:
                    raise j.EvaluationError(
                        "existing run uses a different harness version; choose a fresh --output-root"
                    )
        self.tails = {}
        self.cache = {}
        self.scheduled = set()
        self.futures = {}
        for split in self.splits:
            paths = self.paths[split]
            paths["run_dir"].mkdir(parents=True, exist_ok=True)
            self.tails[split] = AttemptTail(paths["attempts"], split_ids[split], j.served_model_name(target_id))
            self.cache[split] = j.load_successful_cache(paths["judge_cache"])
        self.pool = ThreadPoolExecutor(max_workers=args.workers)

    def key(self, pid, source):
        gold = self.gold[pid]
        split = next(s for s in self.splits if pid in self.ids[s])
        return j.cached_judge_key(self.args, pid, gold, source, self.cache[split])

    def tick(self):
        changed = False
        for split, tail in self.tails.items():
            changed = tail.poll() or changed
            for pid, source in tail.latest.items():
                if not is_completed_attempt(source):
                    continue
                key = self.key(pid, source)
                if key in self.cache[split] or (split, key) in self.scheduled:
                    continue
                gold = self.gold[pid]
                future = self.pool.submit(
                    self.grade,
                    api_key=self.api_key,
                    base_url=self.args.judge_base_url,
                    judge_model=self.args.judge_model,
                    temperature=self.args.temperature,
                    problem_id=pid,
                    question=gold["question"],
                    rubric=gold["answer_rubric"],
                    solver_response=source,
                )
                self.futures[future] = (split, pid, key)
                self.scheduled.add((split, key))
                changed = True
        for future in list(self.futures):
            if not future.done():
                continue
            split, pid, key = self.futures.pop(future)
            try:
                verdict = future.result()
                if verdict.get("cache_key") != key:
                    raise ValueError("Judge returned a mismatched cache key")
            except Exception as exc:
                verdict = {
                    "cache_key": key,
                    "id": pid,
                    "score": None,
                    "reason": "JUDGE_FAILED: " + j.safe_error(exc, self.api_key),
                    "judged_at": j.now_iso(),
                }
            with self.paths[split]["judge_cache"].open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(verdict, ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            self.cache[split][key] = verdict
            line = f"[{j.now_iso()}] LIVE {split} {pid} -> {verdict['score']} {verdict.get('reason', '')[:160]}"
            j.append_line(self.paths[split]["judge_log"], line)
            print(line, flush=True)
            changed = True
        return changed

    def snapshot(self, stopped=False):
        summaries = {}
        for split, tail in self.tails.items():
            detail = []
            for pid in self.ids[split]:
                source = tail.latest.get(pid, {})
                completed = is_completed_attempt(source)
                verdict = self.cache[split].get(self.key(pid, source)) if completed else None
                state = (
                    "judged" if verdict and verdict.get("score") in (0, 1)
                    else "judge_failed" if verdict
                    else "judge_pending" if completed
                    else "infrastructure_error" if source.get("status") == "infrastructure_error"
                    else "inference_pending"
                )
                detail.append({
                    "id": pid,
                    "state": state,
                    "score": verdict.get("score") if verdict else None,
                    "model_answer": j.final_answer_line(source) if completed else "",
                    "judge_reason": verdict.get("reason", "") if verdict else "",
                    "source_status": source.get("status"),
                    "source_exit_reason": source.get("exit_reason"),
                })
            summary = {
                "expected": len(detail),
                "inference_completed": sum(d["state"] in ("judged", "judge_failed", "judge_pending") for d in detail),
                "judged": sum(d["state"] == "judged" for d in detail),
                "correct": sum(d["score"] == 1 for d in detail),
                "wrong": sum(d["score"] == 0 for d in detail),
                "judge_failed": sum(d["state"] == "judge_failed" for d in detail),
                "judge_pending": sum(d["state"] == "judge_pending" for d in detail),
                "infrastructure_errors": sum(d["state"] == "infrastructure_error" for d in detail),
                "inference_pending": sum(d["state"] in ("infrastructure_error", "inference_pending") for d in detail),
                "invalid_attempt_lines": tail.invalid_lines,
                "unfinished_attempt_record": int(bool(tail.pending.strip())),
            }
            summaries[split] = summary
            j.atomic_json(
                self.paths[split]["run_dir"] / "judge_live.json",
                {"updated_at": j.now_iso(), "summary": summary, "detail": detail},
            )
        total = {key: sum(s[key] for s in summaries.values()) for key in next(iter(summaries.values()))}
        complete = (
            total["judged"] == total["expected"]
            and not total["invalid_attempt_lines"]
            and not total["unfinished_attempt_record"]
        )
        state = "COMPLETE" if complete else "STOPPED_INCOMPLETE" if stopped else "RUNNING"
        root = next(iter(self.paths.values()))["checkpoint_root"]
        payload = {
            "updated_at": j.now_iso(),
            "state": state,
            "benchmark_suite": self.args.suite,
            "selected_splits": list(self.splits),
            "solver_model": j.served_model_name(self.target_id),
            "judge_model": self.args.judge_model,
            "judge_base_url": self.args.judge_base_url,
            "splits": summaries,
            "total": total,
        }
        suffix = "" if self.args.split == "all" else "_" + self.args.split
        j.atomic_json(root / f"judge_live{suffix}.json", payload)
        j.atomic_text(
            root / f"SUMMARY_LIVE{suffix}.md",
            (
                f"# BioMysteryBench Live Progress\n\nState: `{state}` | Suite: `{self.args.suite}`\n\n"
                f"- Inference Completed: {total['inference_completed']}/{total['expected']}\n"
                f"- Judged: {total['judged']}/{total['expected']}\n"
                f"- Correct: **{total['correct']}/{total['expected']}** | Wrong: {total['wrong']}\n"
                f"- Judge Pending: {total['judge_pending']} | Judge Failed: {total['judge_failed']}\n"
                f"- Inference Pending: {total['inference_pending']} (Infra Errors: {total['infrastructure_errors']})\n"
            ),
        )
        return payload

    def close(self):
        self.pool.shutdown(wait=True)
