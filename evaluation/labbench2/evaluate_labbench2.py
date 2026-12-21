#!/usr/bin/env python3
"""Model-agnostic standalone evaluation CLI for LABBench2 (dev31 / test362 / full2540)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import uuid

HERE = Path(__file__).resolve().parent
RUNNER_DIR = HERE / "evaluation" / "runner"
HARNESS_DIR = HERE / "evaluation" / "harness"
HARNESS_SRC = HARNESS_DIR / "src"
for p in (str(RUNNER_DIR), str(HARNESS_DIR), str(HARNESS_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

from remote_eval.score_integrity import audit_results, valid_score


def load_panel(panel_name: str, manifest_override: Path | None = None) -> tuple[Path, dict[str, dict], set[tuple[str, str]]]:
    manifest_path = (
        manifest_override.expanduser().resolve()
        if manifest_override is not None
        else (HERE / "manifests" / f"{panel_name}.json")
    )
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    combos = data["combos"]
    active = data.get("active_combos", list(combos))
    chosen = {k: v for k, v in combos.items() if k in active and v.get("execute", True)}
    slots = [(k, str(uid)) for k, v in chosen.items() for uid in v["ids"]]
    if len(slots) != len(set(slots)):
        raise ValueError(f"Duplicate (combo, id) entries found in manifest: {manifest_path}")
    return manifest_path, chosen, set(slots)


def normalize_judge_spec(raw_model: str) -> tuple[str, str]:
    cleaned = (raw_model or "").strip() or "gpt-4.1"
    if ":" in cleaned:
        provider, model_id = cleaned.split(":", 1)
        if provider == "openai-chat":
            return f"openai:{model_id}", model_id
        return cleaned, model_id
    return f"openai:{cleaned}", cleaned


def write_live_summary(output_dir: Path, model_name: str, panel_label: str, expected_total: int) -> None:
    seen: dict[tuple[str, str], float | None] = {}
    live_dir = output_dir / "live_scores"
    if live_dir.is_dir():
        for p in sorted(live_dir.glob("*.json")):
            try:
                rec = json.loads(p.read_text(encoding="utf-8"))
                combo = str(rec.get("combo") or "")
                cid = str(rec.get("id") or "")
                val = rec.get("scores", {}).get("HybridEvaluator", {}).get("value")
                if combo and cid:
                    seen[(combo, cid)] = float(val) if valid_score(rec) and isinstance(val, (int, float)) else None
            except Exception:
                continue
    reports_dir = output_dir / "reports"
    if reports_dir.is_dir():
        for rp in sorted(reports_dir.glob("*/*/report.json")):
            try:
                combo = "/".join(rp.relative_to(reports_dir).parts[:2])
                rep = json.loads(rp.read_text(encoding="utf-8"))
                for case in rep.get("cases", []):
                    cid = str(case.get("id") or "")
                    val = case.get("scores", {}).get("HybridEvaluator", {}).get("value")
                    if cid:
                        seen[(combo, cid)] = float(val) if valid_score(case) and isinstance(val, (int, float)) else None
            except Exception:
                continue

    scored = [v for v in seen.values() if v is not None]
    correct = sum(1 for v in scored if v == 1.0)
    acc_str = f"{(100.0 * correct / len(scored)):.2f}%" if scored else "N/A"
    lines = [
        f"# LABBench2 Live Progress — `{model_name}` (`{panel_label}`)",
        "",
        f"- Updated (UTC): `{datetime.now(timezone.utc).isoformat()}`",
        f"- Judged / Planned: `{len(scored)} / {expected_total}`",
        f"- Correct (valid scored): `{correct} / {len(scored)}` (`{acc_str}`)",
    ]
    tmp = output_dir / ".SUMMARY_LIVE.md.tmp"
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(output_dir / "SUMMARY_LIVE.md")


def build_runtime_env(args: argparse.Namespace, output_dir: Path, judge_spec: str, judge_model_id: str) -> tuple[dict[str, str], list[str]]:
    env = os.environ.copy()
    existing_py = env.get("PYTHONPATH", "")
    py_parts = [str(RUNNER_DIR), str(HARNESS_DIR), str(HARNESS_SRC)]
    if existing_py:
        py_parts.append(existing_py)

    cache_dir = Path(
        args.cache_dir or env.get("LABBENCH2_CACHE_DIR") or (Path.home() / ".cache" / "labbench2")
    ).expanduser().resolve()
    web_backend = (args.web_backend or env.get("LABBENCH_WEB_BACKEND") or "serper_jina").strip().lower()
    sandbox_backend = (args.sandbox_backend or env.get("LABBENCH_TOOL_SANDBOX_BACKEND") or "auto").strip().lower()

    solver_api_key = (args.api_key or env.get("LABBENCH_API_KEY") or env.get("OPENAI_API_KEY") or "EMPTY").strip()
    judge_base_url = (args.judge_base_url or env.get("JUDGE_BASE_URL") or "").strip()
    same_endpoint = bool(judge_base_url and args.base_url and judge_base_url.rstrip("/") == args.base_url.rstrip("/"))
    raw_judge_key = (args.judge_api_key or env.get("JUDGE_API_KEY") or "").strip()
    if not raw_judge_key and same_endpoint and solver_api_key and solver_api_key != "EMPTY":
        raw_judge_key = solver_api_key
    judge_api_key = "" if (raw_judge_key == "EMPTY" and not same_endpoint) else raw_judge_key

    env.update(
        {
            "PYTHONPATH": os.pathsep.join(py_parts),
            "PYTHONDONTWRITEBYTECODE": "1",
            "LABBENCH2_DATASET": args.dataset or env.get("LABBENCH2_DATASET", "EdisonScientific/labbench2"),
            "LABBENCH2_CACHE_DIR": str(cache_dir),
            "LABBENCH_MODEL": args.model,
            "LABBENCH_BASE_URL": args.base_url,
            "LABBENCH_API_KEY": solver_api_key,
            "LABBENCH_WEB_BACKEND": web_backend,
            "LABBENCH_TOOL_SANDBOX_BACKEND": sandbox_backend,
            "LABBENCH_TOOL_TRACE_DIR": str(output_dir / "tool_traces"),
            "LABBENCH_SEARCH_CACHE_DIR": str(output_dir / "cache" / "search"),
            "LABBENCH_TOOL_MAX_TURNS": str(args.max_turns),
            "LABBENCH_MAX_WEB_SEARCHES": str(args.max_web_searches),
            "LABBENCH_MAX_TOKENS": str(args.max_tokens),
            "LABBENCH_TOOL_TIMEOUT": str(args.tool_timeout),
            "LABBENCH_REQUEST_TIMEOUT": str(args.request_timeout),
            "LABBENCH_TOOL_RESULT_MAX_CHARS": "16000",
            "LABBENCH_TEMPERATURE": str(args.temperature),
            "LABBENCH_TOP_P": str(args.top_p),
            "LABBENCH_TOP_K": str(args.top_k),
            "LABBENCH_PRESENCE_PENALTY": str(args.presence_penalty),
            "LABBENCH_PDF_DPI": str(args.pdf_dpi),
            "LABBENCH_PDF_FORMAT": "jpeg",
            "LABBENCH_PDF_JPEG_QUALITY": "90",
            "LABBENCH_MAX_ZOOM_IMAGES": str(args.max_zoom_images),
            "LABBENCH_REPORT_ANSWER_MAX_CHARS": "100000",
            "LABBENCH_JUDGE_MODEL": judge_spec,
            "CHECKPOINT_JUDGE_MODEL": judge_model_id,
            "LABBENCH_JUDGE_RUN_ID": getattr(args, "_judge_run_id", ""),
        }
    )
    if judge_base_url:
        env["JUDGE_BASE_URL"] = judge_base_url
    if judge_api_key:
        env["JUDGE_API_KEY"] = judge_api_key
    if judge_spec.startswith("openai:"):
        if judge_base_url:
            env["OPENAI_BASE_URL"] = judge_base_url
            env["OPENAI_API_BASE"] = judge_base_url
        if judge_api_key:
            env["OPENAI_API_KEY"] = judge_api_key

    required: list[str] = []
    if not args.model:
        required.append("MODEL_NAME (--model)")
    if not args.base_url:
        required.append("OPENAI_BASE_URL (--base-url)")
    if web_backend == "serper_jina" and not env.get("SERPER_API_KEY", "").strip():
        required.append("SERPER_API_KEY")
    if judge_spec.startswith("openai:") and not judge_api_key:
        required.append("JUDGE_API_KEY")
    elif judge_spec.startswith("anthropic:") and not env.get("ANTHROPIC_API_KEY", "").strip():
        required.append("ANTHROPIC_API_KEY")
    return env, required


def run_eval_mode(args: argparse.Namespace) -> tuple[dict[str, object], int]:
    output_dir = args.output.expanduser().resolve()
    manifest_path, combos, expected = load_panel(args.panel, args.sample_manifest)
    if args.combo:
        selected = set(args.combo)
        unknown = selected - set(combos)
        if unknown:
            raise ValueError(f"Unknown or inactive combo(s) for panel {args.panel}: {sorted(unknown)}")
        combos = {k: v for k, v in combos.items() if k in selected}
        expected = {item for item in expected if item[0] in selected}

    panel_label = str(manifest_path) if args.sample_manifest else args.panel
    judge_spec, judge_model_id = normalize_judge_spec(args.judge_model)

    previous = None
    plan_file = output_dir / "DELIVERY_PLAN.json"
    existing_reports = (output_dir / "reports").is_dir() and any((output_dir / "reports").glob("*/*/report.json"))
    if not args.dry_run and (plan_file.is_file() or existing_reports):
        if not args.resume:
            raise ValueError(
                f"Output directory {output_dir} already contains prior run artifacts; pass --resume or choose a fresh --output directory"
            )
        if not plan_file.is_file():
            raise ValueError(f"Cannot --resume {output_dir}: missing DELIVERY_PLAN.json provenance")
        previous = json.loads(plan_file.read_text(encoding="utf-8"))
        panel_ok = (previous.get("panel") == panel_label) or args.allow_panel_expand
        if not panel_ok or previous.get("solver") != {"model_id": args.model, "base_url": args.base_url}:
            raise ValueError("Resume mismatch: model, base_url, or panel differs from existing output directory")
    args._judge_run_id = (previous or {}).get("judge_run_id") or uuid.uuid4().hex

    env, missing = build_runtime_env(args, output_dir, judge_spec, judge_model_id)
    command = [
        sys.executable,
        "-B",
        str(RUNNER_DIR / "remote_eval" / "run_matrix.py"),
        "--harness",
        str(HARNESS_DIR),
        "--runner",
        str(RUNNER_DIR / "remote_eval" / "tool_runner.py"),
        "--output-root",
        str(output_dir),
        "--sample-manifest",
        str(manifest_path),
        "--parallel",
        str(args.parallel),
        "--retry-passes",
        str(args.retry_passes),
        "--retry-delay-seconds",
        "15",
    ]
    for combo_key in combos:
        command += ["--combo", combo_key]

    plan: dict[str, object] = {
        "schema_version": "labbench2_clean_eval_v1",
        "panel": panel_label,
        "manifest_path": str(manifest_path),
        "case_count": len(expected),
        "combo_count": len(combos),
        "output": str(output_dir),
        "parallel": args.parallel,
        "solver": {"model_id": args.model, "base_url": args.base_url},
        "judge": {
            "agent_spec": judge_spec,
            "base_url": env.get("JUDGE_BASE_URL") or env.get("OPENAI_BASE_URL") or None,
        },
        "judge_run_id": args._judge_run_id,
        "web_backend": env["LABBENCH_WEB_BACKEND"],
        "sandbox_backend": env["LABBENCH_TOOL_SANDBOX_BACKEND"],
        "protocol": {
            "max_turns": args.max_turns,
            "max_web_searches": args.max_web_searches,
            "max_tokens": args.max_tokens,
            "temperature": args.temperature,
            "top_p": args.top_p,
            "top_k": args.top_k,
            "presence_penalty": args.presence_penalty,
            "pdf_dpi": args.pdf_dpi,
            "tool_timeout": args.tool_timeout,
        },
        "missing_required_config": missing,
        "argv": command,
        "dry_run": args.dry_run,
    }
    if args.dry_run:
        return plan, 0
    if missing:
        raise ValueError("Missing required configuration/API keys: " + ", ".join(missing))

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "tool_traces").mkdir(parents=True, exist_ok=True)
    (output_dir / "cache" / "search").mkdir(parents=True, exist_ok=True)
    plan_file.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output_dir / "EXIT.json").unlink(missing_ok=True)

    stop_event = threading.Event()

    def _reporter() -> None:
        while not stop_event.wait(15.0):
            write_live_summary(output_dir, args.model, panel_label, len(expected))

    reporter_thread = threading.Thread(target=_reporter, daemon=True)
    reporter_thread.start()
    try:
        with (output_dir / "driver.log").open("a", encoding="utf-8") as log_handle:
            proc = subprocess.run(
                command,
                cwd=str(RUNNER_DIR),
                env=env,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                check=False,
            )
            rc = proc.returncode
    finally:
        stop_event.set()
        reporter_thread.join(timeout=2.0)
        write_live_summary(output_dir, args.model, panel_label, len(expected))

    subprocess.run(
        [sys.executable, "-B", str(RUNNER_DIR / "remote_eval" / "summarize_matrix.py"), str(output_dir)],
        cwd=str(RUNNER_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        check=False,
    )
    results = audit_results(output_dir, expected)
    final_rc = rc or (0 if results["is_complete"] else 2)
    (output_dir / "RESULT_VALIDATION.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output_dir / "EXIT.json").write_text(
        json.dumps({"returncode": final_rc, "complete_valid_scoring": results["is_complete"]}, indent=2) + "\n",
        encoding="utf-8",
    )
    return {"output": str(output_dir), "returncode": final_rc, "result_validation": results}, final_rc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        nargs="?",
        default="eval",
        choices=["eval", "check-tools", "rescore", "summarize"],
        help="Execution mode: eval (default), check-tools, rescore, or summarize",
    )
    parser.add_argument("--panel", choices=["dev31", "test362", "full2540"], default=os.environ.get("PANEL", "test362"))
    parser.add_argument("--sample-manifest", type=Path, default=None, help="Custom sample manifest JSON overriding --panel")
    parser.add_argument("--combo", action="append", help="Run only specific tag/mode combo(s), e.g. seqqa2/inject")
    parser.add_argument(
        "--output",
        "--output-dir",
        dest="output",
        type=Path,
        default=Path(os.environ.get("OUTPUT_DIR", "") or (HERE / "results" / os.environ.get("PANEL", "test362"))),
    )
    parser.add_argument("--model", default=os.environ.get("MODEL_NAME", "").strip())
    parser.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:8000/v1").strip())
    parser.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY", "EMPTY").strip())
    parser.add_argument("--judge-model", default=os.environ.get("JUDGE_MODEL", "gpt-4.1").strip())
    parser.add_argument("--judge-base-url", default=os.environ.get("JUDGE_BASE_URL", "").strip())
    parser.add_argument("--judge-api-key", default=os.environ.get("JUDGE_API_KEY", "").strip())
    parser.add_argument("--parallel", type=int, default=int(os.environ.get("PARALLEL", "8")))
    parser.add_argument("--max-turns", type=int, default=int(os.environ.get("LABBENCH_TOOL_MAX_TURNS", "60")))
    parser.add_argument("--max-web-searches", type=int, default=int(os.environ.get("LABBENCH_MAX_WEB_SEARCHES", "35")))
    parser.add_argument("--max-tokens", type=int, default=int(os.environ.get("LABBENCH_MAX_TOKENS", "32768")))
    parser.add_argument("--temperature", type=float, default=float(os.environ.get("LABBENCH_TEMPERATURE", "0.6")))
    parser.add_argument("--top-p", type=float, default=float(os.environ.get("LABBENCH_TOP_P", "0.95")))
    parser.add_argument("--top-k", type=int, default=int(os.environ.get("LABBENCH_TOP_K", "20")))
    parser.add_argument("--presence-penalty", type=float, default=float(os.environ.get("LABBENCH_PRESENCE_PENALTY", "0.3")))
    parser.add_argument("--pdf-dpi", type=int, default=int(os.environ.get("LABBENCH_PDF_DPI", "150")))
    parser.add_argument("--max-zoom-images", type=int, default=int(os.environ.get("LABBENCH_MAX_ZOOM_IMAGES", "16")))
    parser.add_argument("--tool-timeout", type=float, default=float(os.environ.get("LABBENCH_TOOL_TIMEOUT", "240")))
    parser.add_argument("--request-timeout", type=float, default=float(os.environ.get("LABBENCH_REQUEST_TIMEOUT", "600")))
    parser.add_argument("--web-backend", choices=["serper_jina", "public"], default=None)
    parser.add_argument("--sandbox-backend", choices=["auto", "bwrap", "subprocess", "chroot-seccomp"], default=None)
    parser.add_argument("--dataset", default=None)
    parser.add_argument("--cache-dir", type=Path, default=None)
    parser.add_argument("--retry-passes", type=int, default=2)
    parser.add_argument("--resume", action="store_true", help="Resume an existing output directory")
    parser.add_argument("--allow-panel-expand", action="store_true", help="Allow expanding from a subset panel on --resume")
    parser.add_argument("--all-semantic", action="store_true", help="In rescore mode, re-judge all semantic answers")
    parser.add_argument("--dry-run", action="store_true", help="Print execution plan without calling APIs")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.parallel < 1:
        parser.error("--parallel must be >= 1")

    if args.mode == "check-tools":
        if args.dry_run:
            print(json.dumps({"mode": "check-tools", "dry_run": True}, indent=2))
            return 0
        judge_spec, judge_id = normalize_judge_spec(args.judge_model)
        env, _ = build_runtime_env(args, args.output.expanduser().resolve(), judge_spec, judge_id)
        return subprocess.run([sys.executable, "-B", str(HERE / "check_tools.py")], env=env, check=False).returncode

    if args.mode == "summarize":
        output_dir = args.output.expanduser().resolve()
        if args.dry_run:
            print(json.dumps({"mode": "summarize", "output": str(output_dir), "dry_run": True}, indent=2))
            return 0
        judge_spec, judge_id = normalize_judge_spec(args.judge_model)
        env, _ = build_runtime_env(args, output_dir, judge_spec, judge_id)
        return subprocess.run(
            [sys.executable, "-B", str(RUNNER_DIR / "remote_eval" / "summarize_matrix.py"), str(output_dir)],
            cwd=str(RUNNER_DIR),
            env=env,
            check=False,
        ).returncode

    if args.mode == "rescore":
        output_dir = args.output.expanduser().resolve()
        judge_spec, judge_id = normalize_judge_spec(args.judge_model)
        args._judge_run_id = uuid.uuid4().hex
        env, _ = build_runtime_env(args, output_dir, judge_spec, judge_id)
        cmd = [
            sys.executable,
            "-B",
            str(RUNNER_DIR / "remote_eval" / "rescore_reports.py"),
            str(output_dir),
            "--judge-model",
            judge_spec,
            "--parallel",
            str(args.parallel),
        ]
        if args.all_semantic:
            cmd.append("--all-semantic")
        if args.dry_run:
            cmd.append("--dry-run")
        rc = subprocess.run(cmd, cwd=str(RUNNER_DIR), env=env, check=False).returncode
        if not args.dry_run:
            subprocess.run(
                [sys.executable, "-B", str(RUNNER_DIR / "remote_eval" / "summarize_matrix.py"), str(output_dir)],
                cwd=str(RUNNER_DIR),
                env=env,
                check=False,
            )
            _, _, expected = load_panel(args.panel, args.sample_manifest)
            if args.combo:
                selected = set(args.combo)
                expected = {item for item in expected if item[0] in selected}
            results = audit_results(output_dir, expected)
            final_rc = rc or (0 if results["is_complete"] else 2)
            (output_dir / "RESULT_VALIDATION.json").write_text(
                json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            (output_dir / "EXIT.json").write_text(
                json.dumps({"returncode": final_rc, "complete_valid_scoring": results["is_complete"]}, indent=2) + "\n",
                encoding="utf-8",
            )
            return final_rc
        return rc

    result, code = run_eval_mode(args)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
