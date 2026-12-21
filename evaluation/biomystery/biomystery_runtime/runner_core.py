"""Core dataset validation, path management, canonicalization, and pass execution for BioMysteryBench."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from biomystery_runtime.answers import answer_from_record
from biomystery_runtime.harness import HARNESS_VERSION

RUNTIME_DIR = Path(__file__).resolve().parent
REPO_ROOT = RUNTIME_DIR.parent
HARNESS = RUNTIME_DIR / "harness.py"

EXPECTED_HARNESS_VERSION = HARNESS_VERSION
SPLIT_COUNTS = {"easy": 73, "hard": 17}
EXCLUDED_85_IDS = frozenset({
    "reccniibn7ary80hj", "reccwgc4buredxvyz", "recnayu0v8zttjlgf",
    "recnquldskiadnpq8", "recv1pkneurxhwpo9",
})
SUITE_COUNTS = {"full90": SPLIT_COUNTS, "available85": {"easy": 69, "hard": 16}}
DEFAULT_BASE_URL = "http://127.0.0.1:8000/v1"


class EvaluationError(RuntimeError):
    """A reproducibility or execution gate failed."""


class IncompleteEvaluation(EvaluationError):
    """The attempt budget is exhausted; other splits may still run."""


def get_data_root() -> Path:
    return Path(os.environ.get("BMB_DATA_ROOT", str(REPO_ROOT / "data"))).expanduser().resolve()


def get_dataset_csv() -> Path:
    explicit = os.environ.get("BMB_DATASET_CSV", "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve()
    data_root = get_data_root()
    for candidate in (
        data_root / "biomysterybench_full90.csv",
        data_root / "biomysterybench_full90_20260821.csv",
        data_root / "validation" / "biomysterybench_full90_20260821.csv",
    ):
        if candidate.is_file():
            return candidate.resolve()
    return (data_root / "biomysterybench_full90.csv").resolve()


def get_archives_dir() -> Path:
    explicit = os.environ.get("BMB_ARCHIVES_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve()
    data_root = get_data_root()
    for candidate in (
        data_root / "data_full",
        data_root / "archives",
        data_root / "validation" / "data_full",
    ):
        if candidate.is_dir():
            return candidate.resolve()
    return (data_root / "data_full").resolve()


def get_agent_env() -> Path:
    return Path(os.environ.get("BMB_AGENT_ENV_PREFIX", str(REPO_ROOT / "env_agent"))).expanduser().resolve()


def get_skills_dir() -> Path:
    return Path(os.environ.get("SCIAGENT_SKILLS_DIR", str(REPO_ROOT / "skills"))).expanduser().resolve()


def get_runner_python() -> Path:
    return Path(os.environ.get("BMB_RUNNER_PYTHON", sys.executable)).expanduser().resolve()


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp.{os.getpid()}")
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def atomic_text(path: Path, text: str) -> None:
    atomic_bytes(path, text.encode("utf-8"))


def atomic_json(path: Path, payload: Any) -> None:
    atomic_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def require_file(path: Path, label: str) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise EvaluationError(f"{label} is missing or empty: {path}")


def require_directory(path: Path, label: str) -> None:
    if not path.is_dir():
        raise EvaluationError(f"{label} directory is missing: {path}")


def normalize_base_url(value: str) -> str:
    value = value.strip().rstrip("/")
    if not value:
        raise EvaluationError("the OpenAI-compatible base URL is empty")
    return value


def target_key(target_id: str) -> str:
    name = target_id.rsplit("#", 1)[-1]
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-._") or "model"
    path_hash = hashlib.sha256(target_id.encode("utf-8")).hexdigest()[:10]
    return f"{safe_name}-{path_hash}"


def resolve_target(args: argparse.Namespace) -> tuple[str, dict[str, Any]]:
    model = (args.model or "").strip()
    if not model or "#" in model:
        raise EvaluationError("--model (or MODEL_NAME) must be non-empty and contain no '#'")
    base_url = normalize_base_url(args.base_url)
    if not base_url.startswith(("http://", "https://")) or "#" in base_url:
        raise EvaluationError("--base-url must be an HTTP(S) URL without a fragment")
    identity = f"remote:{base_url}#{model}"
    return identity, {
        "kind": "remote_endpoint",
        "path": identity,
        "model": model,
        "base_url": base_url,
        "snapshot": hashlib.sha256(identity.encode("utf-8")).hexdigest(),
    }


def served_model_name(target_id: str) -> str:
    return target_id.rsplit("#", 1)[-1]


def build_paths(output_root: Path, target_id: str, split: str) -> dict[str, Path]:
    model_root = output_root / target_key(target_id)
    run_dir = model_root / split
    return {
        "checkpoint_root": model_root,
        "run_dir": run_dir,
        "attempts": run_dir / "attempts.jsonl",
        "canonical": run_dir / "canonical.jsonl",
        "manifest": run_dir / "inference_manifest.json",
        "status": run_dir / "inference_status.json",
        "log": run_dir / "inference.log",
        "summary": run_dir / "inference_summary.json",
        "subset_dataset": run_dir / f"{split}.dataset.csv",
        "judge_manifest": run_dir / "judge_manifest.json",
        "judge_cache": run_dir / "judge.cache.jsonl",
        "judge_log": run_dir / "judge.log",
        "judge_result": run_dir / "judge.json",
        "judge_summary": run_dir / "SUMMARY.md",
    }


def load_and_validate_dataset(
    suite: str = "full90",
) -> tuple[list[dict[str, str]], dict[str, list[str]]]:
    dataset_path = get_dataset_csv()
    require_file(dataset_path, "BioMysteryBench CSV dataset")
    expected_sha = os.environ.get("BMB_EXPECTED_DATASET_SHA256", "").strip()
    if expected_sha:
        actual_sha = sha256_file(dataset_path)
        if actual_sha != expected_sha:
            raise EvaluationError(
                f"dataset SHA256 mismatch: expected {expected_sha}, got {actual_sha}"
            )
    with dataset_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise EvaluationError(f"dataset CSV is empty: {dataset_path}")
    required_cols = {"id", "question", "answer_rubric", "human_solvable"}
    missing_cols = sorted(required_cols - set(rows[0].keys()))
    if missing_cols:
        raise EvaluationError(f"dataset CSV is missing required columns: {missing_cols}")

    ids = [str(row.get("id") or "").strip() for row in rows]
    if len(rows) != 90 or len(set(ids)) != 90 or any(not item for item in ids):
        raise EvaluationError(
            f"dataset must contain 90 non-empty unique IDs; rows={len(rows)} unique={len(set(ids))}"
        )
    split_ids = {
        "easy": [
            row["id"].strip()
            for row in rows
            if row["human_solvable"].strip().lower() == "yes"
        ],
        "hard": [
            row["id"].strip()
            for row in rows
            if row["human_solvable"].strip().lower() == "no"
        ],
    }
    if (len(split_ids["easy"]), len(split_ids["hard"])) != (73, 17):
        raise EvaluationError(
            f"official split mismatch: easy={len(split_ids['easy'])}, hard={len(split_ids['hard'])}"
        )
    if set(split_ids["easy"]) & set(split_ids["hard"]):
        raise EvaluationError("Easy and Hard ID sets overlap")
    if suite not in SUITE_COUNTS:
        raise EvaluationError(f"unknown benchmark suite: {suite}")
    if suite == "available85":
        rows = [row for row in rows if row["id"].strip() not in EXCLUDED_85_IDS]
        split_ids = {
            split: [pid for pid in selected if pid not in EXCLUDED_85_IDS]
            for split, selected in split_ids.items()
        }
    return rows, split_ids


def missing_archives(rows: list[dict[str, str]]) -> list[str]:
    data_dir = get_archives_dir()
    missing = []
    for row in rows:
        problem_id = row["id"].strip()
        archive = data_dir / (row.get("data_file") or f"{problem_id}.zip")
        fallback = data_dir / f"{problem_id}.zip"
        if not any(path.is_file() and path.stat().st_size > 0 for path in (archive, fallback)):
            missing.append(problem_id)
    return missing


def validate_inference_dependencies(require_agent_env: bool = True) -> None:
    require_directory(get_archives_dir(), "problem data archives")
    if require_agent_env and os.environ.get("BMB_ALLOW_HOST_PYTHON") != "1":
        require_directory(get_agent_env(), "bioinformatics agent conda environment")
    if os.environ.get("BMB_ALLOW_NO_SKILLS") != "1":
        require_directory(get_skills_dir(), "SciAgent-Skills skills")
    require_file(HARNESS, "inference harness")
    require_file(get_runner_python(), "runner Python")


def endpoint_models(base_url: str) -> list[str]:
    url = normalize_base_url(base_url) + "/models"
    request = urllib.request.Request(
        url, headers={"Authorization": "Bearer " + os.environ.get("OPENAI_API_KEY", "EMPTY")}
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        payload = json.load(response)
    return [str(item.get("id")) for item in payload.get("data", [])]


def probe_server(base_url: str, expected_model: str) -> tuple[bool, list[str], str]:
    try:
        models = endpoint_models(base_url)
    except Exception as exc:
        return False, [], f"{type(exc).__name__}: {exc}"
    if expected_model not in models:
        return False, models, f"expected model {expected_model!r} is not listed in /models ({models})"
    return True, models, ""


def clean_solver_environment(base_url: str) -> dict[str, str]:
    environment = os.environ.copy()
    for name in list(environment):
        if name.startswith("JUDGE_"):
            environment.pop(name, None)
    environment.update(
        {
            "BMB_AGENT_ENV_PREFIX": str(get_agent_env()),
            "SCIAGENT_SKILLS_DIR": str(get_skills_dir()),
            "OPENAI_BASE_URL": normalize_base_url(base_url),
            "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY", "EMPTY"),
            "PYTHONUNBUFFERED": "1",
            "PYTHONUTF8": "1",
        }
    )
    return environment


def attempt_counts(path: Path, ordered_ids: list[str], model: str) -> dict[str, int]:
    counts = dict.fromkeys(ordered_ids, 0)
    if path.is_file():
        for line in path.read_text(encoding="utf-8").split("\n"):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise EvaluationError(f"invalid attempt JSON in {path}") from exc
            if (row.get("id") in counts and row.get("model") == model
                    and row.get("harness_version") == EXPECTED_HARNESS_VERSION):
                counts[row["id"]] += 1
    return counts


def read_latest_attempts(
    path: Path,
    expected_ids: set[str],
    served_model: str,
) -> tuple[dict[str, dict[str, Any]], int, int]:
    latest: dict[str, dict[str, Any]] = {}
    physical_rows = 0
    invalid_json_rows = 0
    if not path.is_file():
        return latest, physical_rows, invalid_json_rows
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.strip():
                continue
            physical_rows += 1
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                invalid_json_rows += 1
                continue
            problem_id = str(row.get("id") or row.get("problem_id") or "").strip()
            if problem_id in expected_ids and row.get("model") == served_model:
                latest[problem_id] = row
    return latest, physical_rows, invalid_json_rows


def is_completed_attempt(row: dict[str, Any]) -> bool:
    return (
        row.get("status") == "completed"
        and row.get("harness_version") == EXPECTED_HARNESS_VERSION
        and bool(answer_from_record(row))
    )


def canonicalize(
    attempts: Path,
    canonical: Path,
    ordered_ids: list[str],
    served_model: str,
) -> dict[str, Any]:
    latest, physical_rows, invalid_json_rows = read_latest_attempts(
        attempts, set(ordered_ids), served_model
    )
    completed = {
        problem_id: row
        for problem_id, row in latest.items()
        if is_completed_attempt(row)
    }
    missing = [problem_id for problem_id in ordered_ids if problem_id not in completed]
    payload = "".join(
        json.dumps(completed[problem_id], ensure_ascii=False) + "\n"
        for problem_id in ordered_ids
        if problem_id in completed
    )
    atomic_text(canonical, payload)
    return {
        "physical_attempt_rows": physical_rows,
        "invalid_json_rows": invalid_json_rows,
        "seen": len(latest),
        "completed": len(completed),
        "infrastructure_error_ids": [
            pid for pid in ordered_ids if latest.get(pid, {}).get("status") == "infrastructure_error"
        ],
        "infrastructure_errors": sum(
            latest.get(pid, {}).get("status") == "infrastructure_error" for pid in ordered_ids
        ),
        "expected": len(ordered_ids),
        "missing_ids": missing,
    }


def load_canonical(
    path: Path,
    ordered_ids: list[str],
    served_model: str,
) -> dict[str, dict[str, Any]]:
    require_file(path, "canonical inference result")
    rows: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise EvaluationError(f"invalid canonical JSON at {path}:{line_number}: {exc}") from exc
            problem_id = str(row.get("id") or "").strip()
            if problem_id in rows:
                raise EvaluationError(f"duplicate canonical ID: {problem_id}")
            rows[problem_id] = row
    if set(rows) != set(ordered_ids):
        missing = sorted(set(ordered_ids) - set(rows))
        extra = sorted(set(rows) - set(ordered_ids))
        raise EvaluationError(f"canonical coverage mismatch; missing={missing}, extra={extra}")
    invalid = [
        problem_id
        for problem_id, row in rows.items()
        if row.get("model") != served_model or not is_completed_attempt(row)
    ]
    if invalid:
        raise EvaluationError(f"canonical contains invalid/current-model mismatches: {invalid}")
    return rows


def write_status(paths: dict[str, Path], state: str, message: str, **extra: Any) -> None:
    atomic_json(
        paths["status"],
        {"state": state, "updated_at": now_iso(), "message": message, **extra},
    )


def write_or_validate_manifest(
    args: argparse.Namespace,
    paths: dict[str, Path],
    split: str,
    target_info: dict[str, Any],
    served_model: str,
) -> dict[str, Any]:
    dataset_path = get_dataset_csv()
    protocol = {
        "harness_version": EXPECTED_HARNESS_VERSION,
        "tool_argument_policy": "declared_properties_only_unique_json_keys",
        "submit_policy": "single_standalone_call",
        "web_search_backend": "serper_api",
        "web_visit_backend": "jina_reader_api",
        "benchmark_suite": args.suite,
        "expected_split_questions": SUITE_COUNTS[args.suite][split],
        "num_workers": args.num_workers,
        "max_steps": args.max_steps,
        "generation_attempts": args.generation_attempts,
        "format_correction_rounds": args.format_correction_rounds,
        "max_completion_tokens": args.max_completion_tokens,
        "temperature": "endpoint_default" if args.temperature is None else args.temperature,
    }
    provenance = {
        "split": split,
        "target": target_info["path"],
        "server_base_url": normalize_base_url(args.base_url),
        "dataset_sha256": sha256_file(dataset_path),
        "harness_sha256": sha256_file(HARNESS),
        "answers_sha256": sha256_file(RUNTIME_DIR / "answers.py"),
        "served_model": served_model,
        "protocol": protocol,
    }
    signature = hashlib.sha256(
        json.dumps(provenance, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    existing: dict[str, Any] = {}
    if paths["manifest"].is_file():
        try:
            existing = json.loads(paths["manifest"].read_text(encoding="utf-8"))
        except Exception as exc:
            raise EvaluationError(f"invalid existing manifest: {paths['manifest']}: {exc}") from exc
        if existing.get("inference_signature") != signature:
            raise EvaluationError(
                "model or inference protocol differs from the existing resumable run; "
                "choose a fresh --output-root"
            )
    manifest = {
        "created_at": existing.get("created_at") or now_iso(),
        "last_invoked_at": now_iso(),
        "inference_signature": signature,
        "target": target_info,
        "split": split,
        "served_model": served_model,
        "server_base_url": normalize_base_url(args.base_url),
        "dataset": {"path": str(dataset_path), "sha256": sha256_file(dataset_path)},
        "data_dir": str(get_archives_dir()),
        "harness": {
            "path": str(HARNESS),
            "sha256": sha256_file(HARNESS),
            "version": EXPECTED_HARNESS_VERSION,
        },
        "protocol": {
            **protocol,
            "max_completion_passes": args.max_passes,
            "solver_judge_credentials_removed": True,
        },
        "outputs": {name: str(path) for name, path in paths.items()},
    }
    atomic_json(paths["manifest"], manifest)
    return manifest


def run_harness_passes(
    args: argparse.Namespace,
    paths: dict[str, Path],
    split: str,
    ordered_ids: list[str],
    served_model: str,
) -> dict[str, Any]:
    expected = len(ordered_ids)
    state: dict[str, Any] = {}
    prior_passes = 0
    if paths["log"].is_file():
        prior_passes = len(
            re.findall(r"^\[[^\n]+\] harness_rc=0$", paths["log"].read_text(errors="replace"), re.MULTILINE)
        )
    for pass_number in range(prior_passes + 1, args.max_passes + 1):
        state = canonicalize(paths["attempts"], paths["canonical"], ordered_ids, served_model)
        if state["completed"] == expected and state["invalid_json_rows"] == 0:
            return state
        if state["invalid_json_rows"]:
            raise EvaluationError("invalid attempt JSON; refusing to resume")
        counts = attempt_counts(paths["attempts"], ordered_ids, served_model)
        eligible = [pid for pid in state["missing_ids"] if counts[pid] < args.max_passes]
        if not eligible:
            break
        write_status(
            paths,
            "RUNNING",
            f"pass {pass_number}/{args.max_passes}: completed {state['completed']}/{expected}",
            split=split,
            pass_number=pass_number,
            progress=state,
        )
        command = [
            str(get_runner_python()),
            str(HARNESS),
            "--dataset", str(get_dataset_csv()),
            "--data_dir", str(get_archives_dir()),
            "--env_prefix", str(get_agent_env()),
            "--skills_dir", str(get_skills_dir()),
            "--model", served_model,
            "--difficulty", split,
            "--expected_total_problems", "90",
            "--expected_split_problems", str(SPLIT_COUNTS[split]),
            "--only_id", ",".join(eligible),
            "--num_workers", str(args.num_workers),
            "--max_steps", str(args.max_steps),
            "--generation_attempts", str(args.generation_attempts),
            "--format_correction_rounds", str(args.format_correction_rounds),
            "--max_completion_tokens", str(args.max_completion_tokens),
            "--cleanup_work",
            "--output", str(paths["attempts"]),
        ]
        if args.temperature is not None:
            command.extend(["--temperature", str(args.temperature)])
        with paths["log"].open("ab") as log_handle:
            log_handle.write(
                f"\n[{now_iso()}] split={split} pass={pass_number}/{args.max_passes} expected={expected}\n".encode("utf-8")
            )
            log_handle.flush()
            completed = subprocess.run(
                command,
                env=clean_solver_environment(args.base_url),
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                check=False,
            )
            log_handle.write(f"[{now_iso()}] harness_rc={completed.returncode}\n".encode("utf-8"))
            log_handle.flush()
        if completed.returncode:
            raise EvaluationError(f"harness process exited {completed.returncode}; see {paths['log']}")
    state = canonicalize(paths["attempts"], paths["canonical"], ordered_ids, served_model)
    if state["invalid_json_rows"]:
        raise EvaluationError("invalid attempt JSON; refusing to resume")
    if state["completed"] != expected:
        write_status(paths, "INCOMPLETE", "Attempt budget exhausted", split=split, progress=state)
        raise IncompleteEvaluation(
            f"inference incomplete after {args.max_passes} pass(es): " + json.dumps(state, ensure_ascii=False)
        )
    write_status(paths, "COMPLETE", f"{split} completed {expected}/{expected}", canonical=str(paths["canonical"]))
    return state
