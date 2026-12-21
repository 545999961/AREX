"""Shared answer parsing for inference, resume checks, and grading."""
from __future__ import annotations

import re
from typing import Any


_HEADER = re.compile(r"(?im)^[ \t]*(Answer|Confidence|Explanation)[ \t]*:[ \t]*")


def extract_final_answer(text: str) -> str:
    """Read the last Answer block, including an intentionally empty last block."""
    if not isinstance(text, str):
        return ""
    headers = list(_HEADER.finditer(text))
    for index in range(len(headers) - 1, -1, -1):
        header = headers[index]
        if header.group(1).lower() == "answer":
            end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
            return text[header.end():end].strip()
    return ""


def answer_from_record(record: dict[str, Any]) -> str:
    """An explicit structured field is authoritative, even when invalid/empty."""
    if "final_answer" in record:
        value = record["final_answer"]
        return value.strip() if isinstance(value, str) else ""
    return extract_final_answer(record.get("response", ""))


def response_from_record(record: dict[str, Any]) -> str:
    """Keep the complete response and independently identify the final answer."""
    answer = answer_from_record(record)
    response = str(record.get("response") or "")
    return (
        f"[Final answer, from structured submission or final Answer block:]\n{answer}\n"
        "[End final answer]\n\n[Complete solver response:]\n" + response
    )
