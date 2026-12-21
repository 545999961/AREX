#!/usr/bin/env python3
"""Offline unit tests for the clean BioMysteryBench evaluation repository."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from biomystery_runtime import answers
from biomystery_runtime import harness
from biomystery_runtime import judge


class TestBioMysteryClean(unittest.TestCase):
    def test_no_internal_paths_or_private_tokens(self):
        forbidden = (
            "/share/project",
            "rag.ac.cn",
            "RAG_TOKEN",
            "timicc",
            "ksyun",
            "gpt-6-luna",
            "arex3-",
            "bimti",
            "10.6.212.42",
            "172.24.",
        )
        for path in HERE.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or path.name == Path(__file__).name:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for token in forbidden:
                self.assertNotIn(token, text, f"Forbidden internal string {token!r} found in {path}")

    def test_serper_search_integration(self):
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "organic": [
                {"title": "TP53 Gene - GeneCards", "link": "https://www.genecards.org/TP53", "snippet": "Tumor protein p53"},
                {"title": "NCBI TP53", "link": "https://www.ncbi.nlm.nih.gov/gene/7157", "snippet": "Human TP53"},
            ]
        }
        with patch.dict(os.environ, {"SERPER_API_KEY": "test-serper-key"}, clear=False):
            with patch("biomystery_runtime.harness.requests.post", return_value=fake_resp) as mock_post:
                res = harness.search_serper("TP53 human gene", topk=2)
                self.assertEqual(len(res), 2)
                self.assertEqual(res[0]["title"], "TP53 Gene - GeneCards")
                mock_post.assert_called_once()
                _, kwargs = mock_post.call_args
                self.assertEqual(kwargs["headers"]["X-API-KEY"], "test-serper-key")
                self.assertEqual(kwargs["json"]["q"], "TP53 human gene")
                self.assertEqual(kwargs["json"]["num"], 2)

    def test_jina_reader_integration(self):
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.text = "Title: NCBI\n\nMarkdown Content:\nReference genome GRCh38.p14 details."
        with patch.dict(os.environ, {"JINA_API_KEY": "test-jina-key"}, clear=False):
            with patch("biomystery_runtime.harness.requests.get", return_value=fake_resp) as mock_get:
                content = harness.read_url_jina("https://www.ncbi.nlm.nih.gov/assembly")
                self.assertIn("GRCh38.p14", content)
                mock_get.assert_called_once()
                args, kwargs = mock_get.call_args
                self.assertEqual(args[0], "https://r.jina.ai/https://www.ncbi.nlm.nih.gov/assembly")
                self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-jina-key")
                self.assertEqual(kwargs["headers"]["X-Return-Format"], "markdown")

    def test_python_interpreter_executes_and_strips_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            pkg = os.path.join(td, "pkg")
            work = os.path.join(td, "work")
            with patch.dict(
                os.environ,
                {
                    "SERPER_API_KEY": "secret-serper",
                    "JINA_API_KEY": "secret-jina",
                    "JUDGE_API_KEY": "secret-judge",
                    "OPENAI_API_KEY": "secret-openai",
                },
                clear=False,
            ):
                ns = harness.create_python_interpreter(pkg, work, env_prefix="/nonexistent_env")
                try:
                    out1 = harness.execute_python("x = 21 * 2\nprint(x)", ns, timeout=15)
                    self.assertEqual(out1.strip(), "42")
                    out2 = harness.execute_python(
                        "import os\nprint(x, bool(os.environ.get('SERPER_API_KEY')), bool(os.environ.get('JUDGE_API_KEY')))",
                        ns,
                        timeout=15,
                    )
                    self.assertEqual(out2.strip(), "42 False False")
                finally:
                    harness._shutdown_python_interpreter(ns)

    def test_answer_extraction_and_judge_verdict_parser(self):
        formatted = harness.format_submitted_answer("Checked coverage", "BRCA1", "90")
        self.assertEqual(answers.extract_final_answer(formatted), "BRCA1")
        score, reason = judge.parse_verdict('```json\n{"score": 1, "reason": "Exact match"}\n```')
        self.assertEqual(score, 1)
        self.assertEqual(reason, "Exact match")

    def test_evaluate_biomystery_dry_run(self):
        proc = subprocess.run(
            [sys.executable, str(HERE / "evaluate_biomystery.py"), "all", "--dry-run", "--model", "my-test-model"],
            capture_output=True,
            text=True,
            check=True,
        )
        plan = json.loads(proc.stdout)
        self.assertEqual(plan["model"], "my-test-model")
        self.assertEqual(plan["protocol"]["web_search"], "serper_api")
        self.assertEqual(plan["protocol"]["web_visit"], "jina_reader_api")
        self.assertEqual(plan["protocol"]["max_case_attempts"], 1)


if __name__ == "__main__":
    unittest.main()
