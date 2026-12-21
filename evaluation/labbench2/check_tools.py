#!/usr/bin/env python3
"""Preflight check for LABBench2: Python sandbox, Serper Search API, Jina Reader API, and Europe PMC."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for rel in ("evaluation/harness/src", "evaluation/harness", "evaluation/runner"):
    p = str(HERE / rel)
    if p not in sys.path:
        sys.path.insert(0, p)

from remote_eval.tool_runner import ToolRuntime


async def _run_checks() -> dict[str, object]:
    runtime = ToolRuntime({}, timeout=45.0, max_chars=16000, question_text="Preflight check context")
    try:
        # 1. Python sandbox execution & network isolation check
        py_out = await runtime.execute(
            "python_execute",
            {
                "code": (
                    "import socket\n"
                    "blocked = False\n"
                    "try:\n"
                    "    socket.create_connection(('1.1.1.1', 53), timeout=1)\n"
                    "except OSError:\n"
                    "    blocked = True\n"
                    "print({'question_len': len(QUESTION_TEXT), 'net_blocked': blocked})\n"
                )
            },
        )
        if "'net_blocked': True" not in py_out:
            raise RuntimeError(f"Sandbox check failed: {py_out}")

        # 2. Serper Search check
        search_raw = await runtime.execute(
            "web_search", {"query": "BRCA1 Homo sapiens NCBI Gene", "topk": 2, "source": "auto"}
        )
        search_data = json.loads(search_raw)
        if not search_data.get("results"):
            raise RuntimeError(f"Serper search returned empty results: {search_raw}")

        # 3. Jina Reader webpage check
        visit_raw = await runtime.execute(
            "browse_url", {"url": "https://www.ncbi.nlm.nih.gov/", "goal": "verify NCBI homepage"}
        )
        visit_data = json.loads(visit_raw)
        if len(str(visit_data.get("content") or "").strip()) < 80:
            raise RuntimeError(f"Jina Reader returned unexpectedly short content: {visit_raw}")

        # 4. Direct official scientific REST API check
        api_raw = await runtime.execute(
            "browse_url",
            {
                "url": "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=BRCA1&format=json&pageSize=1",
                "goal": "check Europe PMC direct API",
                "save_as": "epmc_probe.json",
            },
        )
        api_data = json.loads(api_raw)
        if "BRCA1" not in str(api_data.get("content") or ""):
            raise RuntimeError("Direct Europe PMC API probe did not return expected BRCA1 content")

        return {
            "status": "TOOLS_READY",
            "sandbox_backend": runtime.python.backend,
            "web_backend": runtime.web_backend,
            "serper_endpoint": runtime.serper_base_url,
            "jina_endpoint": runtime.jina_base_url,
            "search_results": len(search_data["results"]),
            "jina_visit_chars": len(str(visit_data.get("content") or "")),
            "direct_api_engine": api_data.get("engine"),
        }
    finally:
        await runtime.close()


def main() -> int:
    try:
        report = asyncio.run(_run_checks())
        print(json.dumps(report, indent=2, ensure_ascii=False), flush=True)
        return 0
    except Exception as exc:
        print(f"Tool preflight failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
