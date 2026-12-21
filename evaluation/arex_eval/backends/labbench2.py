from __future__ import annotations

import os
import sys
from pathlib import Path


def command(
    repo_root: Path,
    mode: str = "eval",
    *,
    panel: str = "test362",
    combos: list[str] | None = None,
    model: str = "",
    api_key_env: str = "MODEL_API_KEY",
    base_url: str = "",
    save_path: str = "",
    cache_dir: str = "",
    dataset: str = "",
    parallel: int = 8,
    max_turns: int = 60,
    max_web_searches: int = 35,
    max_tokens: int = 32768,
    temperature: float = 0.6,
    judge_model: str = "",
    judge_base_url: str = "",
    judge_api_key_env: str = "JUDGE_API_KEY",
    sandbox_backend: str = "",
    web_backend: str = "",
    resume: bool = False,
    dry_run: bool = False,
    extra: list[str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    suite_dir = repo_root / "evaluation" / "labbench2"
    entry = suite_dir / "evaluate_labbench2.py"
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
    resolved_output = Path(
        save_path or env.get("OUTPUT_DIR") or (repo_root / "runs" / "labbench2" / panel)
    ).expanduser().resolve()

    if not dry_run and mode == "eval" and not resolved_model:
        raise ValueError("Specify --model (or set AREX_MODEL_NAME / MODEL_NAME)")

    for value in extra or []:
        if "api_key" in value.lower() or "api-key" in value.lower():
            raise ValueError("Pass keys through --api-key-env/--judge-api-key-env, not --extra")

    # Propagate API keys through private subprocess environment only (never via CLI args).
    if api_key_env and env.get(api_key_env):
        env["OPENAI_API_KEY"] = env[api_key_env]
        env["LABBENCH_API_KEY"] = env[api_key_env]
        if api_key_env not in ("OPENAI_API_KEY", "LABBENCH_API_KEY"):
            env.pop(api_key_env, None)
    elif not env.get("OPENAI_API_KEY"):
        env["OPENAI_API_KEY"] = "EMPTY"

    if judge_api_key_env and env.get(judge_api_key_env):
        env["JUDGE_API_KEY"] = env[judge_api_key_env]
        if judge_api_key_env != "JUDGE_API_KEY":
            env.pop(judge_api_key_env, None)

    if sandbox_backend:
        env["LABBENCH_TOOL_SANDBOX_BACKEND"] = sandbox_backend
    if web_backend:
        env["LABBENCH_WEB_BACKEND"] = web_backend

    args = [sys.executable, "-u", str(entry), mode]
    if mode == "check-tools":
        if dry_run:
            args.append("--dry-run")
        for flag in extra or []:
            args.append(flag)
        return args, env

    args += [
        "--panel",
        panel,
        "--parallel",
        str(parallel),
        "--output",
        str(resolved_output),
        "--model",
        resolved_model or ("YOUR_MODEL_NAME" if dry_run else ""),
        "--base-url",
        resolved_base_url,
        "--max-turns",
        str(max_turns),
        "--max-web-searches",
        str(max_web_searches),
        "--max-tokens",
        str(max_tokens),
        "--temperature",
        str(temperature),
        "--judge-model",
        resolved_judge_model,
        "--judge-base-url",
        resolved_judge_base_url,
    ]
    for combo in combos or []:
        args += ["--combo", combo]
    if cache_dir:
        args += ["--cache-dir", str(Path(cache_dir).expanduser().resolve())]
    if dataset:
        args += ["--dataset", dataset]
    if sandbox_backend:
        args += ["--sandbox-backend", sandbox_backend]
    if web_backend:
        args += ["--web-backend", web_backend]
    if resume:
        args.append("--resume")
    if dry_run:
        args.append("--dry-run")
    for flag in extra or []:
        args.append(flag)
    return args, env
