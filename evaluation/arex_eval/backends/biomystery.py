from __future__ import annotations

import os
import sys
from pathlib import Path


def _resolve_data_root(repo_root: Path, data_root: str = "") -> Path:
    explicit = data_root or os.environ.get("BMB_DATA_ROOT", "")
    if explicit:
        return Path(explicit).expanduser().resolve()
    shared_base = Path(os.environ.get("AREX_DATA_ROOT") or (repo_root / "data" / "files")).expanduser().resolve()
    shared_dir = shared_base / "BioMysteryBench"
    local_dir = (repo_root / "evaluation" / "biomystery" / "data").resolve()
    if (shared_dir / "biomysterybench_full90.csv").is_file():
        return shared_dir
    if (local_dir / "biomysterybench_full90.csv").is_file():
        return local_dir
    return shared_dir


def command(
    repo_root: Path,
    mode: str = "all",
    *,
    suite: str = "full90",
    model: str = "",
    api_key_env: str = "MODEL_API_KEY",
    base_url: str = "",
    save_path: str = "",
    data_root: str = "",
    agent_env_prefix: str = "",
    skills_dir: str = "",
    num_workers: int = 12,
    max_steps: int = 120,
    max_completion_tokens: int = 32768,
    temperature: float = 0.2,
    judge_model: str = "",
    judge_base_url: str = "",
    judge_api_key_env: str = "JUDGE_API_KEY",
    judge_workers: int = 4,
    skip_tool_preflight: bool = False,
    dry_run: bool = False,
    extra: list[str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    suite_dir = repo_root / "evaluation" / "biomystery"
    entry = suite_dir / "evaluate_biomystery.py"
    if not entry.is_file():
        raise FileNotFoundError(entry)

    env = os.environ.copy()
    resolved_model = (model or env.get("AREX_MODEL_NAME") or env.get("MODEL_NAME") or "").strip()
    resolved_base_url = (
        base_url or env.get("AREX_BASE_URL") or env.get("OPENAI_BASE_URL") or "http://127.0.0.1:8000/v1"
    ).strip()
    resolved_judge_model = (judge_model or env.get("AREX_JUDGE_MODEL") or env.get("JUDGE_MODEL") or "gpt-4.1").strip()
    resolved_judge_base_url = (
        judge_base_url or env.get("AREX_JUDGE_BASE_URL") or env.get("JUDGE_BASE_URL") or "https://api.openai.com/v1"
    ).strip()
    resolved_output = Path(save_path or env.get("OUTPUT_ROOT") or (repo_root / "runs" / "biomystery")).expanduser().resolve()

    if not dry_run and mode != "check-tools" and not resolved_model:
        raise ValueError("Specify --model (or set AREX_MODEL_NAME / MODEL_NAME)")

    for value in extra or []:
        if "api_key" in value.lower() or "api-key" in value.lower():
            raise ValueError("Pass keys through --api-key-env/--judge-api-key-env, not --extra")

    # Propagate API keys through private subprocess environment only (never via CLI args).
    if api_key_env and env.get(api_key_env):
        env["OPENAI_API_KEY"] = env[api_key_env]
        if api_key_env != "OPENAI_API_KEY":
            env.pop(api_key_env, None)
    elif not env.get("OPENAI_API_KEY"):
        env["OPENAI_API_KEY"] = "EMPTY"

    if judge_api_key_env and env.get(judge_api_key_env):
        env["JUDGE_API_KEY"] = env[judge_api_key_env]
        if judge_api_key_env != "JUDGE_API_KEY":
            env.pop(judge_api_key_env, None)

    env["BMB_DATA_ROOT"] = str(_resolve_data_root(repo_root, data_root))
    if agent_env_prefix:
        env["BMB_AGENT_ENV_PREFIX"] = str(Path(agent_env_prefix).expanduser().resolve())
    if skills_dir:
        env["SCIAGENT_SKILLS_DIR"] = str(Path(skills_dir).expanduser().resolve())

    args = [sys.executable, "-u", str(entry), mode, "--suite", suite]
    if resolved_model:
        args += ["--model", resolved_model]
    elif dry_run:
        args += ["--model", "YOUR_MODEL_NAME"]
    args += [
        "--base-url",
        resolved_base_url,
        "--output-root",
        str(resolved_output),
        "--num-workers",
        str(num_workers),
        "--max-steps",
        str(max_steps),
        "--max-completion-tokens",
        str(max_completion_tokens),
        "--temperature",
        str(temperature),
        "--judge-model",
        resolved_judge_model,
        "--judge-base-url",
        resolved_judge_base_url,
        "--judge-workers",
        str(judge_workers),
    ]
    if skip_tool_preflight:
        args.append("--skip-tool-preflight")
    if dry_run:
        args.append("--dry-run")
    for flag in extra or []:
        args.append(flag)
    return args, env
