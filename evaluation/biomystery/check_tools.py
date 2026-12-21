#!/usr/bin/env python3
"""Preflight check for Serper Search API, Jina Reader API, and NCBI connectivity."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from biomystery_runtime.harness import JINA_BASE_URL, SERPER_BASE_URL, read_url_jina, search_serper


def main() -> int:
    try:
        results = search_serper("NCBI reference genomes", topk=2)
        if not results or any("error" in item for item in results):
            raise RuntimeError(f"Serper search returned no valid results: {results}")
        if not all(item.get("link") and item.get("title") for item in results):
            raise RuntimeError("Serper search results lack titles or links")

        page = read_url_jina("https://www.ncbi.nlm.nih.gov/")
        if len(page.strip()) < 100:
            raise RuntimeError("Jina Reader returned an unexpectedly short page")

        response = requests.get("https://www.ncbi.nlm.nih.gov/", timeout=30)
        response.raise_for_status()
        if len(response.content) < 100:
            raise RuntimeError("Direct NCBI request returned an unexpectedly short page")

        print(
            json.dumps(
                {
                    "status": "TOOLS_READY",
                    "serper_base_url": SERPER_BASE_URL,
                    "jina_base_url": JINA_BASE_URL,
                    "search_results": len(results),
                    "visit_chars": len(page),
                    "direct_ncbi_status": response.status_code,
                },
                indent=2,
            ),
            flush=True,
        )
        return 0
    except Exception as exc:
        print(f"Tool preflight failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
