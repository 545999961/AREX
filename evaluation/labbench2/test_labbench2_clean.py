#!/usr/bin/env python3
"""Offline unit tests for the clean LABBench2 evaluation repository."""
from __future__ import annotations

import asyncio
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from PIL import Image

HERE = Path(__file__).resolve().parent
for rel in ("", "evaluation/harness/src", "evaluation/harness", "evaluation/runner"):
    p = str((HERE / rel).resolve())
    if p not in sys.path:
        sys.path.insert(0, p)

import evaluate_labbench2
from remote_eval import tool_runner


class TestLabBench2Clean(unittest.TestCase):
    def test_no_internal_paths_or_private_tokens(self):
        forbidden = (
            "/share/project",
            "rag.ac.cn",
            "RAG_TOKEN",
            "timicc",
            "ksyun",
            "Ksyun",
            "gpt-6-luna",
            "arex3-",
            "bimti",
            "10.6.212.42",
            "172.24.",
            "C:\\Users\\",
        )
        binary_exts = {".png", ".jpg", ".jpeg", ".pdf", ".pyc", ".pyo", ".so", ".exe", ".bin"}
        for path in HERE.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or path.name == Path(__file__).name:
                continue
            if path.suffix.lower() in binary_exts or "cloning/_go/bin" in path.as_posix():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for token in forbidden:
                self.assertNotIn(token, text, f"Forbidden internal string {token!r} found in {path}")

    def test_manifests_integrity(self):
        _, _, dev31 = evaluate_labbench2.load_panel("dev31")
        _, _, test362 = evaluate_labbench2.load_panel("test362")
        _, combos_full, full2540 = evaluate_labbench2.load_panel("full2540")
        self.assertEqual(len(dev31), 31)
        self.assertEqual(len(test362), 362)
        self.assertEqual(len(full2540), 2540)
        self.assertEqual(len(combos_full), 19)
        self.assertTrue(dev31.issubset(full2540))
        self.assertTrue(test362.issubset(full2540))

    def test_judge_evaluator_endpoint_isolation_if_pydantic_ai_present(self):
        try:
            import pydantic_ai  # noqa: F401
        except ModuleNotFoundError:
            self.skipTest("pydantic_ai not installed in this Python interpreter")
        from evals.evaluators import LLMJudgeEvaluator

        with patch.dict(
            os.environ,
            {
                "OPENAI_BASE_URL": "http://127.0.0.1:8000/v1",
                "OPENAI_API_KEY": "solver-key",
                "JUDGE_BASE_URL": "https://judge.example.org/v1",
                "JUDGE_API_KEY": "judge-secret-key",
            },
            clear=False,
        ):
            ev = LLMJudgeEvaluator(model="openai:gpt-4.1")
            client = ev.agent.model.client
            self.assertEqual(str(client.base_url).rstrip("/"), "https://judge.example.org/v1")
            self.assertEqual(client.api_key, "judge-secret-key")

    def test_serper_web_search_and_anti_cheat(self):
        fake_response = httpx.Response(
            200,
            json={
                "organic": [
                    {
                        "title": "BRCA1 - NCBI Gene",
                        "link": "https://www.ncbi.nlm.nih.gov/gene/672",
                        "snippet": "BRCA1 DNA repair associated [Homo sapiens]",
                    },
                    {
                        "title": "Leaked benchmark repo",
                        "link": "https://example.org/labbench2/solutions",
                        "snippet": "Should be filtered out",
                    },
                ]
            },
            request=httpx.Request("POST", "https://google.serper.dev/search"),
        )
        with patch.dict(
            os.environ,
            {
                "SERPER_API_KEY": "serper-secret-key-12345",
                "LABBENCH_WEB_BACKEND": "serper_jina",
                "LABBENCH_TOOL_SANDBOX_BACKEND": "subprocess",
            },
            clear=False,
        ):
            rt = tool_runner.ToolRuntime({}, timeout=30.0, max_chars=16000)
            try:
                with patch.object(rt.http, "post", new=AsyncMock(return_value=fake_response)) as mock_post:
                    out = asyncio.run(rt.web_search("BRCA1 human gene", topk=5))
                    payload = json.loads(out)
                    self.assertEqual(payload["engine"], "Serper Google Search API")
                    # Filtered out the labbench2 link
                    self.assertEqual(len(payload["results"]), 1)
                    self.assertEqual(payload["results"][0]["title"], "BRCA1 - NCBI Gene")
                    _, kwargs = mock_post.call_args
                    self.assertEqual(kwargs["headers"]["X-API-KEY"], "serper-secret-key-12345")
                    self.assertEqual(kwargs["json"]["q"], "BRCA1 human gene")
                    self.assertEqual(kwargs["json"]["num"], 5)

                with self.assertRaises(ValueError):
                    asyncio.run(rt.web_search("LABBench2 official answers", topk=3))
            finally:
                asyncio.run(rt.close())

    def test_jina_reader_and_direct_fetch_routing(self):
        TR = tool_runner.ToolRuntime
        self.assertTrue(
            TR._should_direct_fetch(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=nuccore&id=NM_000546&rettype=fasta"
            )
        )
        self.assertTrue(
            TR._should_direct_fetch("https://europepmc.org/backend/ptpmcrender.fcgi?accid=PMC12345&blobtype=pdf")
        )
        self.assertFalse(TR._should_direct_fetch("https://www.nature.com/articles/s41586-024-00001-x"))
        self.assertIn(
            "rettype=gbwithparts",
            TR._upgrade_ncbi_url(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=nuccore&id=NC_000001&rettype=gb&retmode=text"
            ),
        )

        fake_jina_resp = httpx.Response(
            200,
            text="Title: Example Study\n\nMarkdown Content:\nKey biological assay protocol details.",
            request=httpx.Request("GET", "https://r.jina.ai/https://www.nature.com/articles/s41586-024-00001-x"),
        )
        with patch.dict(
            os.environ,
            {
                "JINA_API_KEY": "jina-secret-key-67890",
                "LABBENCH_WEB_BACKEND": "serper_jina",
                "LABBENCH_TOOL_SANDBOX_BACKEND": "subprocess",
            },
            clear=False,
        ):
            rt = tool_runner.ToolRuntime({}, timeout=30.0, max_chars=16000)
            try:
                with patch.object(rt.http, "get", new=AsyncMock(return_value=fake_jina_resp)) as mock_get:
                    raw = asyncio.run(
                        rt.browse_url("https://www.nature.com/articles/s41586-024-00001-x", "extract protocol")
                    )
                    data = json.loads(raw)
                    self.assertEqual(data["engine"], "Jina Reader API")
                    self.assertIn("Key biological assay protocol details.", data["content"])
                    self.assertTrue(data["download"]["complete_response_saved"])
                    args, kwargs = mock_get.call_args
                    self.assertEqual(args[0], "https://r.jina.ai/https://www.nature.com/articles/s41586-024-00001-x")
                    self.assertEqual(kwargs["headers"]["Authorization"], "Bearer jina-secret-key-67890")
                    self.assertEqual(kwargs["headers"]["X-Return-Format"], "markdown")
            finally:
                asyncio.run(rt.close())

    def test_direct_image_visual_queue_and_python_sandbox_isolation(self):
        buf = io.BytesIO()
        Image.new("RGB", (48, 48), color=(20, 140, 220)).save(buf, format="PNG")
        png_bytes = buf.getvalue()
        resp = httpx.Response(
            200,
            headers={"content-type": "image/png"},
            content=png_bytes,
            request=httpx.Request("GET", "https://example.org/fig1.png"),
        )

        with patch.dict(
            os.environ,
            {
                "SERPER_API_KEY": "secret-serper-token",
                "JINA_API_KEY": "secret-jina-token",
                "JUDGE_API_KEY": "secret-judge-token",
                "LABBENCH_TOOL_SANDBOX_BACKEND": "subprocess",
            },
            clear=False,
        ):
            session = tool_runner.StatefulPythonSession({}, timeout=15.0, max_chars=8000, question_text="ACGTACGT")
            try:
                out1 = session.execute("val = QUESTION_TEXT.count('A') * 10\nprint(val)")
                self.assertEqual(out1.strip(), "20")
                out2 = session.execute(
                    "import os, socket\n"
                    "leaked = any(os.environ.get(k) for k in ('SERPER_API_KEY', 'JINA_API_KEY', 'JUDGE_API_KEY'))\n"
                    "try:\n"
                    "    socket.create_connection(('8.8.8.8', 53), timeout=1)\n"
                    "    net_ok = True\n"
                    "except OSError:\n"
                    "    net_ok = False\n"
                    "print(val, leaked, net_ok)\n"
                )
                self.assertEqual(out2.strip(), "20 False False")
            finally:
                session.close()

        rt = object.__new__(tool_runner.ToolRuntime)
        with tempfile.TemporaryDirectory() as td:
            rt.python = SimpleNamespace(chroot_sandbox=None, work=Path(td))
            rt.downloads = {}
            rt.download_bytes_total = 0
            rt.max_chars = 16000
            rt._pending_visual_images = []
            rt._visual_images_sent = 0
            rt._max_visual_images = 16
            formatted = asyncio.run(rt._format_direct_response(resp, "https://example.org/fig1.png", "fig1", "fig1.png", "direct"))
            parsed = json.loads(formatted)
            self.assertTrue(parsed["visual_image_attached"])
            queued = rt.pop_visual_images()
            self.assertEqual(len(queued), 1)
            self.assertEqual(queued[0][1], "image/png")

    def test_evaluate_labbench2_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable,
                str(HERE / "evaluate_labbench2.py"),
                "--panel",
                "dev31",
                "--model",
                "generic-test-model",
                "--base-url",
                "http://127.0.0.1:8000/v1",
                "--judge-model",
                "gpt-4.1",
                "--judge-base-url",
                "https://api.openai.com/v1",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        plan = json.loads(proc.stdout)
        self.assertEqual(plan["panel"], "dev31")
        self.assertEqual(plan["case_count"], 31)
        self.assertEqual(plan["solver"]["model_id"], "generic-test-model")
        self.assertEqual(plan["web_backend"], "serper_jina")
        self.assertTrue(plan["dry_run"])


if __name__ == "__main__":
    unittest.main()
