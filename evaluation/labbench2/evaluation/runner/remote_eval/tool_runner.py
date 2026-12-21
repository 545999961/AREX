"""Model-agnostic tool-enabled LABBench2 evaluation runner.

Features:
* Standard OpenAI-compatible Chat Completions ``tool_calls`` multi-turn loop;
* ``web_search`` powered by Serper Google Search API (``SERPER_API_KEY``);
* ``browse_url`` powered by Jina Reader API (``JINA_API_KEY``) with automatic
  direct fetching for raw PDFs, figures, spreadsheets, sequences, and official
  scientific REST APIs (NCBI E-utilities, Europe PMC, UniProt, Ensembl, etc.);
* ``python_execute`` running in an isolated per-question stateful Python worker
  (``auto`` selects bubblewrap when available and falls back to an isolated
  network-disabled subprocess, or optional ``chroot-seccomp``);
* ``Read`` for supplied attachments, downloaded files, and interactive high-DPI
  PDF page rendering / zoomed image crop visual inspection;
* ``submit_answer`` terminal tool action.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import ipaddress
import json
import mimetypes
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode, urljoin, urlparse

import httpx
from openai import AsyncOpenAI

from remote_eval.response_protocol import decode_response, validate_arguments

try:
    from evals.runners.base import AgentResponse
    from evals.utils import get_media_type
except ModuleNotFoundError:
    from dataclasses import dataclass, field

    @dataclass
    class AgentResponse:  # type: ignore[no-redef]
        text: str
        raw_output: Any = None
        usage: dict[str, int] = field(default_factory=dict)
        metadata: dict[str, Any] = field(default_factory=dict)

    _FALLBACK_MEDIA = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".xml": "application/xml",
    }

    def get_media_type(extension: str) -> str:  # type: ignore[misc]
        return _FALLBACK_MEDIA.get(extension.lower(), "text/plain")

try:
    import resource
except ImportError:  # pragma: no cover
    resource = None  # type: ignore[assignment]


SERPER_DEFAULT_URL = "https://google.serper.dev/search"
JINA_DEFAULT_URL = "https://r.jina.ai"


SYSTEM_PROMPT = """You are a scientific research agent solving one LABBench2 question. You have real tools and must never invent a tool result.

Use the tools when they materially improve correctness:
- Read: inspect a supplied attachment by base name, a downloaded file under downloads/, or an image file you saved in your Python working directory (e.g., a zoomed crop from a figure or PDF page). For dense figures, gels, plots, or small table cells, use python_execute (PIL/fitz) to crop/enlarge the target sub-region into a PNG/JPG (e.g., crop_panel_a.png) and then call Read(file_path="crop_panel_a.png") to visually inspect it at high resolution; you can also call Read(file_path="<pdf>", page=N, dpi=220) to visually inspect a PDF page at higher resolution.
- Visual-first rule for figure/table/supplementary questions without attachments: NEVER guess numerical or visual values from text snippets alone. Find the paper's open-access PMC ID (e.g., via web_search or Europe PMC API `https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=...&format=json`), then download the actual open-access PDF (`https://europepmc.org/backend/ptpmcrender.fcgi?accid=PMC<id>&blobtype=pdf`, `save_as="paper.pdf"`), direct figure image (`.png`/`.jpg`), or supplementary spreadsheet/zip via `browse_url` (which saves raw binary files directly to `downloads/` and auto-attaches downloaded images visually!). Use `Read(file_path="<downloaded_pdf>", query="Figure ...")` and `Read(file_path="<downloaded_pdf>", page=N, dpi=220)` plus zoomed crops to read plots/tables accurately.
- python_execute: perform exact calculations and analyze supplied files in a stateful, network-isolated Python environment. Variables and files in the current working directory persist across calls. Attachments are read-only under the path in LABBENCH_ATTACHMENTS_DIR.
- In Python, QUESTION_TEXT (also readable as `./question_context.txt`) contains the exact question text already shown to you, including any injected context. Parse it rather than retyping long sequences or tables. It contains no hidden answer or evaluator data. NumPy, pandas, Biopython, Pillow, openpyxl, and PyMuPDF are available.
- Sequence, database, and cloning hygiene: when fetching GenBank records from NCBI E-utilities (`eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi`), ALWAYS use `rettype=gbwithparts&retmode=text` or `rettype=fasta` (plain `rettype=gb` omits sequence bytes on contig/master records and causes `UndefinedSequenceError`). Wrap plain strings in `Bio.Seq.Seq(...)` before `.reverse_complement()` / `.translate()`; pass `(seq_args, global_args)` to `primer3.design_primers`; and programmatically verify EVERY constraint (exact amplicon/fragment length, GC%, restriction cut sites, reading frame, orientation, and exact `<answer>...</answer>` or JSON schema) in `python_execute` before calling `submit_answer`.
- web_search and browse_url: retrieve legitimate public scientific references, especially in retrieve mode. Prefer authoritative open databases and primary official APIs (Europe PMC, NCBI E-utilities, GEO, UniProt, Ensembl, AlphaFold DB, RCSB PDB, ClinicalTrials.gov v2, bioRxiv/medRxiv API).
- web_search uses the configured Serper Google Search API. Prefer source=auto; source labels do not select specialized database APIs on this backend. Use browse_url to read public official database APIs when needed. Results are actual retrieved titles, URLs and snippets; there is no additional summarizing model.
- browse_url uses direct HTTPS fetching for raw binary files / official scientific APIs and Jina Reader API for web pages. It saves the complete retrieved response (including raw PDFs, images, spreadsheets, archives, FASTA/GenBank, API JSON/XML, and webpage Markdown) under downloads/ in your Python working directory, even when the displayed excerpt is shorter. Use that relative file path in Python or Read; do not copy or guess long sequences from a shortened excerpt. Use relative output paths, not /work.
- submit_answer: optionally return the final answer and finish.

Do not search for benchmark solutions, hidden answers, or leaked copies of the question. Do not attempt to access files outside the supplied attachments. Use Python rather than guessing numerical, sequence, table, or parsing results. Re-check identifiers, strand/orientation, indexing, units, precision, ordering, and the exact output format requested by the user before submitting. When finished, either call submit_answer with the exact requested answer in its answer field or respond directly with that exact answer. Do not add an Explanation/Confidence wrapper unless the question asks for it."""


TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the public web via Serper Google Search API for scientific references, "
                "database records, sequences, protocols, patents, trials, or literature. "
                "Never search for benchmark answers or leaked question text."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Focused search query"},
                    "topk": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 10,
                        "description": "Maximum results; default 8",
                    },
                    "source": {
                        "type": "string",
                        "enum": ["auto", "web", "literature", "crossref", "gene", "sequence", "trials"],
                        "description": "Search category hint (default: auto)",
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browse_url",
            "description": "Fetch and read one public HTTPS webpage (via Jina Reader API), scientific API response, or raw binary attachment.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Public HTTPS URL"},
                    "goal": {
                        "type": "string",
                        "description": "Facts or fields to locate on the page",
                    },
                    "save_as": {
                        "type": "string",
                        "description": "Optional base filename; the complete response is saved read-only in the Python working directory under downloads/ (64 MiB limit)",
                    },
                },
                "required": ["url"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "python_execute",
            "description": (
                "Execute Python in a stateful, network-isolated sandbox. Variables, imports, "
                "and files in the current working directory persist for this question. "
                "Use relative output paths (not /work). Bare expressions are not printed; "
                "use print(). Resolve attachments with pathlib.Path(os.environ"
                "['LABBENCH_ATTACHMENTS_DIR']) / '<base-name>'."
            ),
            "parameters": {
                "type": "object",
                "properties": {"code": {"type": "string"}},
                "required": ["code"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "Read",
            "description": (
                "Inspect a supplied attachment by base name, a downloaded file, or a zoomed PNG/JPG image "
                "saved in your Python working directory. For PDFs, pass page=N (and optionally dpi=150..300) "
                "to extract text and visually inspect a high-resolution rendered page image."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "query": {"type": "string"},
                    "page": {"type": "integer", "minimum": 1},
                    "dpi": {"type": "integer", "minimum": 96, "maximum": 300},
                    "offset": {"type": "integer", "minimum": 1},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 1000},
                },
                "required": ["file_path"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_answer",
            "description": (
                "Submit the final answer and end the question. The answer must preserve the "
                "exact tags, syntax, units, identifiers, ordering, and precision requested."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "answer": {"type": "string"},
                    "explanation": {"type": "string"},
                    "confidence": {"type": "string"},
                },
                "required": ["answer"],
                "additionalProperties": False,
            },
        },
    },
]


_WORKER_SOURCE = r'''
import io
import json
import os
import socket
import sys
import traceback

def _network_blocked(*args, **kwargs):
    raise OSError("network is disabled inside python_execute")

socket.socket.connect = _network_blocked
socket.create_connection = _network_blocked
namespace = {"__builtins__": __builtins__}
if os.environ.get("LABBENCH_QUESTION_PATH"):
    with open(os.environ["LABBENCH_QUESTION_PATH"], encoding="utf-8") as context_file:
        namespace["QUESTION_TEXT"] = context_file.read()
os.chdir(os.environ.get("LABBENCH_WORK_DIR", "."))

while True:
    line = sys.stdin.readline()
    if not line:
        break
    try:
        request = json.loads(line)
    except Exception:
        sys.stdout.write(json.dumps({"ok": False, "result": "invalid worker request"}) + "\n")
        sys.stdout.flush()
        continue
    if request.get("type") == "shutdown":
        sys.stdout.write(json.dumps({"ok": True, "result": "shutdown"}) + "\n")
        sys.stdout.flush()
        break
    code = str(request.get("code") or "")
    old_stdout, old_stderr = sys.stdout, sys.stderr
    captured_out, captured_err = io.StringIO(), io.StringIO()
    succeeded = True
    try:
        sys.stdout, sys.stderr = captured_out, captured_err
        exec(compile(code, "<python_execute>", "exec"), namespace)
    except BaseException:
        succeeded = False
        captured_err.write(traceback.format_exc())
    finally:
        sys.stdout, sys.stderr = old_stdout, old_stderr
    output = captured_out.getvalue()
    error = captured_err.getvalue()
    result = output + (("\n" if output and error else "") + error if error else "")
    if not result:
        result = "(no output; use print() to display values)"
    sys.stdout.write(json.dumps({"ok": succeeded, "result": result}, ensure_ascii=False) + "\n")
    sys.stdout.flush()
'''


def env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if value < minimum or value > maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    value = float(os.environ.get(name, str(default)))
    if value < minimum or value > maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def truncate_preserving_ends(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    half = max(1, (limit - 120) // 2)
    omitted = len(value) - 2 * half
    return value[:half] + f"\n...[{omitted} characters omitted]...\n" + value[-half:]


def message_reasoning(message: Any) -> str:
    value = str(getattr(message, "reasoning_content", None) or "")
    if value:
        return value
    extra = getattr(message, "model_extra", None) or {}
    return str(extra.get("reasoning_content") or "")


def redact_secrets(text: str) -> str:
    for env_name in (
        "SERPER_API_KEY",
        "JINA_API_KEY",
        "OPENAI_API_KEY",
        "JUDGE_API_KEY",
        "LABBENCH_API_KEY",
        "HF_TOKEN",
    ):
        secret = os.environ.get(env_name, "").strip()
        if len(secret) >= 6:
            text = text.replace(secret, "[REDACTED]")
    return text


class _VisibleHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self.hidden += 1
        elif not self.hidden and tag in {"p", "br", "li", "tr", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self.hidden:
            self.hidden -= 1
        elif not self.hidden and tag in {"p", "li", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)

    def text(self) -> str:
        lines = [" ".join(line.split()) for line in "".join(self.parts).splitlines()]
        return "\n".join(line for line in lines if line)


_BWRAP_USABLE_CACHE: bool | None = None


def _is_bwrap_usable() -> bool:
    global _BWRAP_USABLE_CACHE
    if _BWRAP_USABLE_CACHE is not None:
        return _BWRAP_USABLE_CACHE
    bwrap = shutil.which("bwrap")
    if not bwrap or os.name != "posix":
        _BWRAP_USABLE_CACHE = False
        return False
    true_bin = shutil.which("true") or "/bin/true"
    try:
        probe = subprocess.run(
            [bwrap, "--unshare-all", "--ro-bind", "/", "/", true_bin],
            capture_output=True,
            timeout=5,
            check=False,
        )
        _BWRAP_USABLE_CACHE = probe.returncode == 0
    except Exception:
        _BWRAP_USABLE_CACHE = False
    return _BWRAP_USABLE_CACHE


class StatefulPythonSession:
    """One persistent, network-isolated Python worker for one question."""

    def __init__(
        self,
        attachments: dict[str, Path],
        timeout: float,
        max_chars: int,
        question_text: str | None = None,
    ) -> None:
        self.timeout = timeout
        self.max_chars = max_chars
        self.attachments = {name: path.resolve() for name, path in attachments.items()}
        self.temporary = tempfile.TemporaryDirectory(prefix="labbench2_tool_")
        self.root = Path(self.temporary.name)
        self.work = self.root / "work"
        self.attachment_dir = self.root / "attachments"
        self.work.mkdir()
        self.attachment_dir.mkdir()
        self.question_file: Path | None = None
        if question_text is not None:
            self.question_file = self.root / "question_context.txt"
            self.question_file.write_text(question_text, encoding="utf-8")
            self.question_file.chmod(0o444)
            work_q = self.work / "question_context.txt"
            work_q.write_text(question_text, encoding="utf-8")
            work_q.chmod(0o444)
        for name, source in self.attachments.items():
            destination = self.attachment_dir / name
            shutil.copyfile(source, destination)
            destination.chmod(0o444)
        self.process: subprocess.Popen[str] | None = None
        requested = os.environ.get("LABBENCH_TOOL_SANDBOX_BACKEND", "auto").strip().lower()
        self.backend = self._resolve_backend(requested)
        self.chroot_sandbox: Path | None = None
        self.chroot_uid: int | None = None
        self.restarted = False
        try:
            self._spawn()
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _resolve_backend(requested: str) -> str:
        if requested not in {"auto", "bwrap", "subprocess", "chroot-seccomp"}:
            raise ValueError(
                f"unsupported LABBENCH_TOOL_SANDBOX_BACKEND: {requested!r} "
                "(expected auto, bwrap, subprocess, or chroot-seccomp)"
            )
        if requested != "auto":
            return requested
        if (
            os.name == "posix"
            and hasattr(os, "geteuid")
            and os.geteuid() == 0
            and os.environ.get("LABBENCH_TOOL_CHROOT_ROOT")
            and os.environ.get("LABBENCH_TOOL_CHROOT_LAUNCHER")
        ):
            root = Path(os.environ["LABBENCH_TOOL_CHROOT_ROOT"])
            launcher = Path(os.environ["LABBENCH_TOOL_CHROOT_LAUNCHER"])
            if (root / ".labbench2_sandbox_ready").is_file() and launcher.is_file():
                return "chroot-seccomp"
        if _is_bwrap_usable():
            return "bwrap"
        return "subprocess"

    @staticmethod
    def _limit_process() -> None:
        if resource is None:
            return
        with contextlib.suppress(Exception):
            resource.setrlimit(resource.RLIMIT_AS, (8 * 1024**3, 8 * 1024**3))
            resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024**2, 64 * 1024**2))
            resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
            resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    def _subprocess_command(self) -> tuple[list[str], dict[str, str]]:
        command = [
            sys.executable,
            "-E",
            "-u",
            "-c",
            _WORKER_SOURCE,
        ]
        environment = {
            "HOME": str(self.work),
            "TMPDIR": str(self.work),
            "TEMP": str(self.work),
            "TMP": str(self.work),
            "PATH": os.environ.get("PATH", ""),
            "PYTHONIOENCODING": "utf-8",
            "LABBENCH_WORK_DIR": str(self.work),
            "LABBENCH_ATTACHMENTS_DIR": str(self.attachment_dir),
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
        }
        if os.environ.get("LD_LIBRARY_PATH"):
            environment["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH"]
        if self.question_file is not None:
            environment["LABBENCH_QUESTION_PATH"] = str(self.question_file)
        return command, environment

    def _bwrap_command(self) -> tuple[list[str], dict[str, str]]:
        bwrap = shutil.which("bwrap")
        if not bwrap or os.name == "nt":
            raise RuntimeError("python_execute with bwrap requires bubblewrap on a Linux host")
        command = [bwrap, "--unshare-all", "--die-with-parent", "--new-session"]
        if self.question_file is not None:
            command.extend(
                [
                    "--ro-bind",
                    str(self.question_file),
                    "/question_context.txt",
                    "--setenv",
                    "LABBENCH_QUESTION_PATH",
                    "/question_context.txt",
                ]
            )
        covered = [Path(item) for item in ("/usr", "/usr/local", "/opt", "/bin", "/lib", "/lib64", "/etc")]
        for directory in covered:
            if directory.exists():
                command.extend(["--ro-bind", str(directory), str(directory)])

        created: set[str] = set()
        for runtime_root in dict.fromkeys((Path(sys.base_prefix), Path(sys.prefix))):
            runtime_root = runtime_root.resolve()
            if not runtime_root.exists() or any(
                runtime_root == base or base in runtime_root.parents for base in covered
            ):
                continue
            for parent in reversed([p for p in runtime_root.parents if str(p) != "/"]):
                key = str(parent)
                if key not in created:
                    command.extend(["--dir", key])
                    created.add(key)
            command.extend(["--ro-bind", str(runtime_root), str(runtime_root)])

        command.extend(
            [
                "--proc", "/proc",
                "--dev", "/dev",
                "--tmpfs", "/tmp",
                "--dir", "/work",
                "--dir", "/attachments",
                "--bind", str(self.work), "/work",
                "--ro-bind", str(self.attachment_dir), "/attachments",
                "--chdir", "/work",
                "--setenv", "HOME", "/work",
                "--setenv", "TMPDIR", "/tmp",
                "--setenv", "PYTHONIOENCODING", "utf-8",
                "--setenv", "LABBENCH_WORK_DIR", "/work",
                "--setenv", "LABBENCH_ATTACHMENTS_DIR", "/attachments",
                sys.executable,
                "-I",
                "-u",
                "-c",
                _WORKER_SOURCE,
            ]
        )
        return command, {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONIOENCODING": "utf-8",
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
        }

    def _prepare_chroot(self) -> tuple[Path, Path, str, str]:
        root_value = os.environ.get("LABBENCH_TOOL_CHROOT_ROOT", "")
        launcher_value = os.environ.get("LABBENCH_TOOL_CHROOT_LAUNCHER", "")
        if not root_value or not launcher_value:
            raise RuntimeError(
                "chroot-seccomp requires LABBENCH_TOOL_CHROOT_ROOT and LABBENCH_TOOL_CHROOT_LAUNCHER"
            )
        root = Path(root_value).resolve()
        launcher = Path(launcher_value).resolve()
        if not (root / ".labbench2_sandbox_ready").is_file():
            raise RuntimeError(f"prepared chroot marker is missing: {root}")
        if not launcher.is_file() or not os.access(launcher, os.X_OK):
            raise RuntimeError(f"chroot launcher is unavailable: {launcher}")
        if self.chroot_sandbox is None:
            token = uuid.uuid4().hex
            sandbox = root / "sandboxes" / token
            work = sandbox / "work"
            attachment_dir = sandbox / "attachments"
            sandbox_uid = 200000 + int(token[:7], 16)
            sandbox.mkdir(mode=0o700)
            work.mkdir(mode=0o700)
            attachment_dir.mkdir(mode=0o500)
            os.chown(sandbox, sandbox_uid, sandbox_uid)
            os.chown(work, sandbox_uid, sandbox_uid)
            os.chown(attachment_dir, sandbox_uid, sandbox_uid)
            for name, source in self.attachments.items():
                destination = attachment_dir / name
                shutil.copyfile(source, destination)
                destination.chmod(0o444)
                os.chown(destination, 0, 0)
            if self.question_file is not None:
                destination = sandbox / "question_context.txt"
                shutil.copyfile(self.question_file, destination)
                destination.chmod(0o444)
                work_q = work / "question_context.txt"
                shutil.copyfile(self.question_file, work_q)
                work_q.chmod(0o444)
                os.chown(work_q, 0, 0)
            self.chroot_sandbox = sandbox
            self.chroot_uid = sandbox_uid
        assert self.chroot_sandbox is not None and self.chroot_uid is not None
        relative = self.chroot_sandbox.relative_to(root)
        jailed_work = "/" + str(relative / "work").replace(os.sep, "/")
        jailed_attachments = "/" + str(relative / "attachments").replace(os.sep, "/")
        return root, launcher, jailed_work, jailed_attachments

    def _chroot_command(self) -> tuple[list[str], dict[str, str]]:
        if os.name == "nt" or os.geteuid() != 0:
            raise RuntimeError("chroot-seccomp requires a Linux root evaluation process")
        root, launcher, jailed_work, jailed_attachments = self._prepare_chroot()
        assert self.chroot_uid is not None
        command = [
            str(launcher),
            str(root),
            str(self.chroot_uid),
            str(self.chroot_uid),
            jailed_work,
            "/runtime/venv/bin/python",
            "-I",
            "-u",
            "-c",
            _WORKER_SOURCE,
        ]
        environment = {
            "HOME": jailed_work,
            "TMPDIR": jailed_work,
            "PATH": "/runtime/venv/bin:/runtime/base/bin",
            "LD_LIBRARY_PATH": "/runtime/base/lib:/usr/lib/x86_64-linux-gnu",
            "PYTHONIOENCODING": "utf-8",
            "LABBENCH_WORK_DIR": jailed_work,
            "LABBENCH_ATTACHMENTS_DIR": jailed_attachments,
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
        }
        if self.question_file is not None:
            environment["LABBENCH_QUESTION_PATH"] = jailed_work.rsplit("/", 1)[0] + "/question_context.txt"
        return command, environment

    def _command(self) -> tuple[list[str], dict[str, str]]:
        if self.backend == "chroot-seccomp":
            return self._chroot_command()
        if self.backend == "bwrap":
            return self._bwrap_command()
        if self.backend == "subprocess":
            return self._subprocess_command()
        raise ValueError(f"unsupported LABBENCH_TOOL_SANDBOX_BACKEND: {self.backend}")

    def _spawn(self) -> None:
        command, environment = self._command()
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=str(self.work) if self.backend == "subprocess" else None,
            env=environment,
            start_new_session=(os.name == "posix"),
            preexec_fn=self._limit_process if os.name == "posix" else None,
        )

    def _restart(self) -> None:
        self._terminate()
        self.restarted = True
        self._spawn()

    def _terminate(self) -> None:
        process = self.process
        if process is None:
            return
        with contextlib.suppress(Exception):
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            elif process.poll() is None:
                process.kill()
        with contextlib.suppress(Exception):
            process.wait(timeout=2)
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                with contextlib.suppress(Exception):
                    stream.close()
        self.process = None

    def execute(self, code: str) -> str:
        if len(code) > 20000:
            return "Error: code exceeds 20,000 characters"
        process = self.process
        if process is None or process.poll() is not None:
            self._restart()
            process = self.process
        assert process is not None and process.stdin is not None and process.stdout is not None
        request = json.dumps({"type": "exec", "code": code}, ensure_ascii=False) + "\n"
        try:
            process.stdin.write(request)
            process.stdin.flush()
        except (BrokenPipeError, OSError):
            self._restart()
            return "Error: python worker restarted after a broken pipe; previous in-memory state was lost"

        deadline = time.monotonic() + self.timeout
        line = ""
        while time.monotonic() < deadline:
            ready, _, _ = select.select([process.stdout], [], [], min(1.0, deadline - time.monotonic()))
            if ready:
                line = process.stdout.readline()
                break
            if process.poll() is not None:
                break
        if not line:
            stderr = ""
            if process.stderr is not None and process.poll() is not None:
                with contextlib.suppress(Exception):
                    stderr = process.stderr.read()[-2000:]
            self._restart()
            return truncate_preserving_ends(
                "Error: python worker timed out or exited and was restarted; previous "
                f"in-memory state was lost. {stderr}",
                self.max_chars,
            )
        try:
            payload = json.loads(line)
            result = str(payload.get("result") or "(no output)")
            if not payload.get("ok", False):
                result = "Error: Python execution failed\n" + result
        except Exception:
            result = f"Error: invalid python worker response: {line[:2000]}"
        return truncate_preserving_ends(result, self.max_chars)

    def close(self) -> None:
        process = self.process
        if process is not None and process.poll() is None:
            with contextlib.suppress(Exception):
                assert process.stdin is not None
                process.stdin.write(json.dumps({"type": "shutdown"}) + "\n")
                process.stdin.flush()
                process.wait(timeout=2)
        self._terminate()
        if self.chroot_sandbox is not None:
            shutil.rmtree(self.chroot_sandbox, ignore_errors=True)
            self.chroot_sandbox = None
            self.chroot_uid = None
        for dpath, _, _ in os.walk(self.root):
            with contextlib.suppress(OSError):
                os.chmod(dpath, 0o700)
        self.temporary.cleanup()


class ToolRuntime:
    def __init__(
        self,
        attachments: dict[str, Path],
        timeout: float,
        max_chars: int,
        question_text: str | None = None,
    ) -> None:
        self.attachments = attachments
        self.timeout = timeout
        self.max_chars = max_chars
        self.web_backend = os.environ.get("LABBENCH_WEB_BACKEND", "serper_jina").strip().lower()
        if self.web_backend not in {"serper_jina", "public"}:
            raise ValueError("LABBENCH_WEB_BACKEND must be 'serper_jina' or 'public'")
        self.serper_api_key = os.environ.get("SERPER_API_KEY", "").strip()
        self.serper_base_url = os.environ.get("SERPER_BASE_URL", SERPER_DEFAULT_URL).rstrip("/")
        self.jina_api_key = os.environ.get("JINA_API_KEY", "").strip()
        self.jina_base_url = os.environ.get("JINA_BASE_URL", JINA_DEFAULT_URL).rstrip("/")
        self.http = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            trust_env=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; LABBench2-ToolEval/1.0)"},
        )
        self.python = StatefulPythonSession(attachments, timeout, max_chars, question_text)
        self.downloads: dict[str, Path] = {}
        self.download_bytes_total = 0
        self._pending_visual_images: list[tuple[str, str, bytes]] = []
        self._visual_images_sent = 0
        self._max_visual_images = env_int("LABBENCH_MAX_ZOOM_IMAGES", 16, 0, 32)

    async def close(self) -> None:
        await self.http.aclose()
        await asyncio.to_thread(self.python.close)

    @staticmethod
    def validate_public_https(url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("only absolute public HTTPS URLs are allowed")
        if parsed.port not in (None, 443):
            raise ValueError("only HTTPS port 443 is allowed")
        if parsed.username or parsed.password:
            raise ValueError("credentials in URLs are not allowed")
        hostname = parsed.hostname.rstrip(".").lower()
        if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal")):
            raise ValueError("local or internal URLs are not allowed")
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            if "." not in hostname:
                raise ValueError("single-label hostnames are not allowed")
        else:
            if not address.is_global:
                raise ValueError("non-public IP addresses are not allowed")

    async def public_get(self, url: str, max_bytes: int = 64 * 1024 * 1024) -> httpx.Response:
        last_exc: Exception | None = None
        wall_cap = min(120.0, max(30.0, float(self.timeout)))
        deadline = time.monotonic() + wall_cap
        req_timeout = httpx.Timeout(connect=15.0, read=60.0, write=30.0, pool=15.0)
        for retry in range(3):
            if time.monotonic() >= deadline:
                raise httpx.ReadTimeout(f"public_get exceeded {int(wall_cap)}s total wall-clock limit")
            current = url
            try:
                for _ in range(6):
                    if time.monotonic() >= deadline:
                        raise httpx.ReadTimeout(f"public_get exceeded {int(wall_cap)}s total wall-clock limit")
                    self.validate_public_https(current)
                    async with self.http.stream("GET", current, timeout=req_timeout) as response:
                        if response.is_redirect:
                            location = response.headers.get("location")
                            if not location:
                                raise RuntimeError("redirect response has no Location header")
                            current = urljoin(current, location)
                            continue
                        if response.status_code in {429, 500, 502, 503, 504} and retry < 2:
                            if time.monotonic() + 2.0 * (retry + 1) >= deadline:
                                response.raise_for_status()
                            await asyncio.sleep(2.0 * (retry + 1))
                            break
                        response.raise_for_status()
                        chunks: list[bytes] = []
                        size = 0
                        async for chunk in response.aiter_bytes():
                            if time.monotonic() > deadline:
                                raise httpx.ReadTimeout(f"public_get exceeded {int(wall_cap)}s total wall-clock limit")
                            size += len(chunk)
                            if size > max_bytes:
                                raise ValueError(f"response exceeds the {max_bytes // (1024 * 1024)} MiB download limit")
                            chunks.append(chunk)
                        headers = dict(response.headers)
                        headers.pop("content-encoding", None)
                        headers.pop("content-length", None)
                        return httpx.Response(
                            response.status_code,
                            headers=headers,
                            content=b"".join(chunks),
                            request=response.request,
                        )
                else:
                    raise RuntimeError("too many redirects")
            except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                last_exc = exc
                if retry < 2 and time.monotonic() + 2.0 * (retry + 1) < deadline:
                    await asyncio.sleep(2.0 * (retry + 1))
                    continue
                raise
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code in {429, 500, 502, 503, 504} and retry < 2 and time.monotonic() + 2.0 * (retry + 1) < deadline:
                    await asyncio.sleep(2.0 * (retry + 1))
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    @property
    def python_work(self) -> Path:
        if self.python.chroot_sandbox is not None:
            return self.python.chroot_sandbox / "work"
        return self.python.work

    def save_download(self, payload: bytes, name: str) -> dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", name):
            raise ValueError("save_as must be a plain base filename (letters, digits, dot, underscore, hyphen)")
        if self.download_bytes_total + len(payload) > 256 * 1024 * 1024:
            raise ValueError("Per-question downloaded data exceeds 256 MiB")
        digest = sha256_bytes(payload)
        filename = digest[:12] + "_" + name
        if filename not in self.downloads:
            flags = os.O_RDONLY
            for flag_name in ("O_DIRECTORY", "O_NOFOLLOW"):
                flags |= getattr(os, flag_name, 0)
            root_fd = os.open(self.python_work, flags)
            try:
                with contextlib.suppress(FileExistsError):
                    os.mkdir("downloads", mode=0o755, dir_fd=root_fd)
                directory_fd = os.open("downloads", flags, dir_fd=root_fd)
                try:
                    wflags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                    fd = os.open(filename, wflags, 0o444, dir_fd=directory_fd)
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(payload)
                finally:
                    os.close(directory_fd)
            finally:
                os.close(root_fd)
            self.downloads[filename] = self.python_work / "downloads" / filename
            self.download_bytes_total += len(payload)
        return {
            "python_path": "downloads/" + filename,
            "read_name": filename,
            "bytes": len(payload),
            "sha256": digest,
            "complete_response_saved": True,
        }

    def read_download(self, name: str) -> bytes:
        flags = os.O_RDONLY
        for flag_name in ("O_DIRECTORY", "O_NOFOLLOW"):
            flags |= getattr(os, flag_name, 0)
        root_fd = os.open(self.python_work, flags)
        try:
            directory_fd = os.open("downloads", flags, dir_fd=root_fd)
            try:
                rflags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                fd = os.open(name, rflags, dir_fd=directory_fd)
                with os.fdopen(fd, "rb") as handle:
                    return handle.read(64 * 1024 * 1024 + 1)
            finally:
                os.close(directory_fd)
        finally:
            os.close(root_fd)

    async def public_source_search(self, source: str, query: str, topk: int) -> dict[str, Any]:
        urls = {
            "literature": "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
            + urlencode({"query": query, "format": "json", "pageSize": topk, "resultType": "core"}),
            "crossref": "https://api.crossref.org/works?" + urlencode({"query": query, "rows": topk}),
            "trials": "https://clinicaltrials.gov/api/v2/studies?"
            + urlencode({"query.term": query, "format": "json", "pageSize": topk}),
        }
        database = ""
        if source in {"gene", "sequence"}:
            database = "gene" if source == "gene" else "nuccore"
            urls[source] = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urlencode(
                {"db": database, "term": query, "retmode": "json", "retmax": topk}
            )
        if source not in urls:
            raise ValueError(f"Unsupported public scientific search source: {source}")
        response = await self.public_get(urls[source])
        evidence: dict[str, Any] = {
            "source": source,
            "request_url": str(response.url),
            "http_status": response.status_code,
            "body_sha256": sha256_bytes(response.content),
        }
        results: list[dict[str, str]] = []
        if source == "literature":
            for item in response.json().get("resultList", {}).get("result", [])[:topk]:
                pmcid, pmid, doi = item.get("pmcid"), item.get("id"), item.get("doi")
                link = (
                    "https://europepmc.org/articles/" + pmcid
                    if pmcid
                    else "https://europepmc.org/article/MED/" + pmid
                    if item.get("source") == "MED"
                    else "https://doi.org/" + doi
                    if doi
                    else "https://europepmc.org/search?query=" + quote(query)
                )
                results.append(
                    {
                        "title": item.get("title", ""),
                        "link": link,
                        "snippet": str(item.get("abstractText") or item.get("authorString") or "")[:3000],
                    }
                )
        elif source == "crossref":
            for item in response.json().get("message", {}).get("items", [])[:topk]:
                title = " ".join(item.get("title", []))
                parser = _VisibleHTML()
                parser.feed(str(item.get("abstract") or ""))
                snippet = parser.text() or "; ".join(item.get("container-title", []))
                results.append(
                    {"title": title, "link": "https://doi.org/" + str(item.get("DOI", "")), "snippet": snippet[:3000]}
                )
        elif source == "trials":
            for item in response.json().get("studies", [])[:topk]:
                protocol = item.get("protocolSection", {})
                identity = protocol.get("identificationModule", {})
                results.append(
                    {
                        "title": identity.get("briefTitle", ""),
                        "link": "https://clinicaltrials.gov/study/" + identity.get("nctId", ""),
                        "snippet": str(protocol.get("descriptionModule", {}).get("briefSummary", ""))[:3000],
                    }
                )
        else:
            data = response.json()
            if data.get("error"):
                raise RuntimeError("NCBI search error: " + str(data["error"])[:300])
            ids = data.get("esearchresult", {}).get("idlist", [])
            if ids:
                await asyncio.sleep(0.4)
                summary_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?" + urlencode(
                    {"db": database, "id": ",".join(ids), "retmode": "json"}
                )
                summary = await self.public_get(summary_url)
                evidence["summary_url"] = str(summary.url)
                evidence["summary_body_sha256"] = sha256_bytes(summary.content)
                records = summary.json().get("result", {})
                for uid in ids:
                    record = records.get(uid, {})
                    accession = str(record.get("accessionversion") or uid)
                    results.append(
                        {
                            "title": str(record.get("name") or record.get("title") or accession),
                            "link": "https://www.ncbi.nlm.nih.gov/"
                            + ("gene/" + uid if database == "gene" else "nuccore/" + accession),
                            "snippet": str(record.get("description") or record.get("summary") or record)[:3000],
                        }
                    )
        evidence["results"] = [
            {**item, "source": source} for item in results if "labbench2" not in item.get("link", "").casefold()
        ]
        evidence["result_count"] = len(evidence["results"])
        return evidence

    async def public_search(self, query: str, topk: int, source: str) -> str:
        if re.search(r"labbench\s*2", query, re.I):
            raise ValueError("Searching for this benchmark or its solutions is not allowed")
        sources = ["literature", "crossref"] if source in {"auto", "web"} else [source]
        responses = await asyncio.gather(
            *(self.public_source_search(item, query, topk) for item in sources),
            return_exceptions=True,
        )
        providers: list[dict[str, Any]] = []
        groups: list[list[dict[str, str]]] = []
        for label, response in zip(sources, responses):
            if isinstance(response, BaseException):
                providers.append(
                    {"source": label, "status": "error", "error": type(response).__name__ + ": " + str(response)[:400]}
                )
            else:
                groups.append(response.pop("results"))
                providers.append({**response, "status": "ok"})
        if not groups:
            raise RuntimeError("All configured public search sources failed: " + json.dumps(providers))
        results: list[dict[str, str]] = []
        seen: set[str] = set()
        for index in range(topk):
            for group in groups:
                if index < len(group) and group[index]["link"] not in seen:
                    seen.add(group[index]["link"])
                    results.append(group[index])
                    if len(results) == topk:
                        break
            if len(results) == topk:
                break
        return json.dumps(
            {
                "query": query,
                "engine": "public-scientific-v1",
                "source_selection": source,
                "providers": providers,
                "results": results,
            },
            ensure_ascii=False,
            indent=2,
        )

    async def serper_post(self, query: str, topk: int) -> dict[str, Any]:
        if not self.serper_api_key:
            raise RuntimeError("SERPER_API_KEY is required for web_search (Serper Google Search API)")
        headers = {
            "X-API-KEY": self.serper_api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "q": query,
            "num": topk,
            "gl": "us",
            "hl": "en",
        }
        last_exc: Exception | None = None
        req_timeout = httpx.Timeout(connect=15.0, read=45.0, write=15.0, pool=15.0)
        for retry in range(3):
            try:
                response = await self.http.post(
                    self.serper_base_url,
                    json=payload,
                    headers=headers,
                    timeout=req_timeout,
                )
                if response.status_code in {429, 500, 502, 503, 504} and retry < 2:
                    await asyncio.sleep(2.0 * (retry + 1))
                    continue
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise RuntimeError("Serper Search API returned a non-object JSON payload")
                return data
            except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                last_exc = exc
                if retry < 2:
                    await asyncio.sleep(2.0 * (retry + 1))
                    continue
                raise RuntimeError("Serper Search API request failed: " + redact_secrets(str(exc))) from None
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code in {429, 500, 502, 503, 504} and retry < 2:
                    await asyncio.sleep(2.0 * (retry + 1))
                    continue
                raise RuntimeError(
                    f"Serper Search API HTTP {exc.response.status_code}: {redact_secrets(str(exc))}"
                ) from None
        assert last_exc is not None
        raise RuntimeError("Serper Search API request failed: " + redact_secrets(str(last_exc)))

    async def web_search(self, query: str, topk: int, source: str = "auto") -> str:
        query = query.strip()
        if not query:
            raise ValueError("query must be non-empty")
        if re.search(r"labbench\s*2", query, re.I):
            raise ValueError("Searching for this benchmark or its solutions is not allowed")
        topk = max(1, min(10, topk))
        if self.web_backend == "public":
            return await self.public_search(query, topk, source)

        cache_value = os.environ.get("LABBENCH_SEARCH_CACHE_DIR")
        cache_path: Path | None = None
        if cache_value:
            cache_dir = Path(cache_value)
            cache_dir.mkdir(parents=True, exist_ok=True)
            key = sha256_bytes(json.dumps(["serper-v1", query, topk, source]).encode())
            cache_path = cache_dir / (key + ".json")
            if cache_path.is_file():
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                cached["cache_hit"] = True
                return json.dumps(cached, ensure_ascii=False, indent=2)

        data = await self.serper_post(query, topk)
        organic = data.get("organic")
        if not isinstance(organic, list):
            raise RuntimeError("Serper Search API response is missing its organic results list")
        results = [
            {key: item.get(key, "") for key in ("title", "link", "snippet")}
            for item in organic[:topk]
            if isinstance(item, dict) and "labbench2" not in str(item.get("link", "")).casefold()
        ]
        payload_out = {
            "query": query,
            "engine": "Serper Google Search API",
            "endpoint": self.serper_base_url,
            "source_selection": source,
            "results": results,
            "cache_hit": False,
        }
        if cache_path is not None:
            temporary = cache_path.with_suffix("." + uuid.uuid4().hex + ".tmp")
            temporary.write_text(json.dumps(payload_out, ensure_ascii=False), encoding="utf-8")
            os.replace(temporary, cache_path)
        return json.dumps(payload_out, ensure_ascii=False, indent=2)

    async def jina_read_url(self, url: str) -> str:
        headers: dict[str, str] = {
            "Accept": "text/plain",
            "X-Return-Format": "markdown",
            "User-Agent": "LABBench2-ToolEval/1.0",
        }
        if self.jina_api_key:
            headers["Authorization"] = f"Bearer {self.jina_api_key}"
        reader_url = f"{self.jina_base_url}/{url}"
        req_timeout = httpx.Timeout(connect=15.0, read=90.0, write=15.0, pool=15.0)
        last_exc: Exception | None = None
        for retry in range(3):
            try:
                response = await self.http.get(
                    reader_url,
                    headers=headers,
                    timeout=req_timeout,
                    follow_redirects=True,
                )
                if response.status_code in {429, 500, 502, 503, 504} and retry < 2:
                    await asyncio.sleep(2.0 * (retry + 1))
                    continue
                response.raise_for_status()
                return response.text
            except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                last_exc = exc
                if retry < 2:
                    await asyncio.sleep(2.0 * (retry + 1))
                    continue
                raise RuntimeError("Jina Reader API request failed: " + redact_secrets(str(exc))) from None
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code in {429, 500, 502, 503, 504} and retry < 2:
                    await asyncio.sleep(2.0 * (retry + 1))
                    continue
                raise RuntimeError(
                    f"Jina Reader API HTTP {exc.response.status_code}: {redact_secrets(str(exc))}"
                ) from None
        assert last_exc is not None
        raise RuntimeError("Jina Reader API request failed: " + redact_secrets(str(last_exc)))

    _DIRECT_API_HOSTS: set[str] = {
        "eutils.ncbi.nlm.nih.gov",
        "ftp.ncbi.nlm.nih.gov",
        "cdn.ncbi.nlm.nih.gov",
        "www.ebi.ac.uk",
        "rest.uniprot.org",
        "rest.ensembl.org",
        "api.biorxiv.org",
        "api.medrxiv.org",
        "alphafold.ebi.ac.uk",
        "data.rcsb.org",
        "files.rcsb.org",
        "api.crossref.org",
        "api.openalex.org",
        "api.semanticscholar.org",
        "api.unpaywall.org",
        "raw.githubusercontent.com",
    }

    _DIRECT_FILE_EXTENSIONS: tuple[str, ...] = (
        ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".gif",
        ".xlsx", ".xls", ".csv", ".tsv", ".zip", ".gz", ".tgz", ".tar",
        ".fasta", ".fa", ".fna", ".faa", ".gb", ".gbk", ".pdb", ".cif",
        ".bed", ".gff", ".vcf", ".json", ".xml", ".txt",
    )

    @staticmethod
    def _sanitize_save_as(save_as: str, fallback: str) -> str:
        raw = str(save_as or "").strip()
        if raw.startswith(("./downloads/", "downloads/")):
            raw = Path(raw).name
        elif "/" in raw or "\\" in raw:
            raw = Path(raw.replace("\\", "/")).name
        cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw).lstrip("._-")[:120]
        if cleaned and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", cleaned):
            return cleaned
        return fallback

    @staticmethod
    def _upgrade_ncbi_url(url: str) -> str:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if host == "eutils.ncbi.nlm.nih.gov" and "efetch.fcgi" in (parsed.path or ""):
            if re.search(r"(?i)(^|&)rettype=gb($|&)", parsed.query or ""):
                new_query = re.sub(r"(?i)(^|&)rettype=gb($|&)", r"\1rettype=gbwithparts\2", parsed.query)
                return parsed._replace(query=new_query).geturl()
        return url

    @classmethod
    def _should_direct_fetch(cls, url: str, save_as: str = "") -> bool:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        path_low = (parsed.path or "").lower()
        query_low = (parsed.query or "").lower()
        save_low = str(save_as or "").strip().lower()
        if host in cls._DIRECT_API_HOSTS:
            return True
        if host in {"clinicaltrials.gov", "www.clinicaltrials.gov"} and path_low.startswith("/api/"):
            return True
        if host in {"europepmc.org", "www.europepmc.org"} and (
            "ptpmcrender.fcgi" in path_low or "blobtype=pdf" in query_low
        ):
            return True
        if host in {"www.ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov"} and (
            "/geo/query/acc.cgi" in path_low
            or "/bin/" in path_low
            or path_low.endswith("/pdf")
            or path_low.endswith(".pdf")
        ):
            return True
        if host in {"zenodo.org", "www.zenodo.org"} and ("/api/" in path_low or "/files/" in path_low):
            return True
        if any(path_low.endswith(ext) for ext in cls._DIRECT_FILE_EXTENSIONS):
            return True
        if any(tok in query_low for tok in ("rettype=", "blobtype=pdf", "format=fasta", "format=json", "download=1")):
            return True
        if save_low and any(
            save_low.endswith(ext)
            for ext in (
                ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff",
                ".xlsx", ".xls", ".csv", ".tsv", ".zip", ".gz",
                ".fasta", ".fa", ".gb", ".gbk", ".pdb", ".cif",
            )
        ):
            return True
        return False

    @staticmethod
    def _official_api_fallback_urls(url: str, save_as: str = "", goal: str = "") -> list[str]:
        """Map blocked NCBI/PubMed/PMC/EuropePMC/bioRxiv/ClinicalTrials/UniProt URLs to free official APIs & OA PDFs."""
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        path = parsed.path or ""
        hint = f"{url} {save_as} {goal}".lower()
        wants_pdf = any(
            w in hint for w in (".pdf", "pdf", "figure", "fig ", "fig.", "plot", "gel", "image", "panel", "graph", "chart")
        )
        wants_supp = any(w in hint for w in ("supp", "supplementary", "additional file", "table s", "excel", ".xlsx", ".zip"))
        if host in {"pmc.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov", "europepmc.org", "www.europepmc.org"}:
            match = re.search(r"/(?:pmc/|article/)?(?:articles/|pmc/)?(PMC\d+)", path, re.IGNORECASE)
            if match:
                pmcid = match.group(1).upper()
                urls: list[str] = []
                if wants_pdf:
                    urls.append(f"https://europepmc.org/backend/ptpmcrender.fcgi?accid={pmcid}&blobtype=pdf")
                if wants_supp:
                    urls.append(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/supplementaryFiles")
                urls.extend(
                    [
                        f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML",
                        f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={pmcid[3:]}&retmode=xml",
                    ]
                )
                return urls
        if host in {"www.biorxiv.org", "biorxiv.org", "www.medrxiv.org", "medrxiv.org"}:
            server = "medrxiv" if "medrxiv" in host else "biorxiv"
            doi_match = re.search(r"(10\.1101/[0-9A-Za-z._-]+?)(?:v\d+)?(?:\.full(?:\.pdf)?|/|$)", path)
            if doi_match:
                doi = doi_match.group(1)
                urls = [f"https://api.biorxiv.org/details/{server}/{doi}"]
                if wants_pdf and not path.lower().endswith(".pdf"):
                    urls.insert(0, f"https://www.{server}.org/content/{doi}.full.pdf")
                return urls
        if host == "pubmed.ncbi.nlm.nih.gov":
            match = re.match(r"^/(\d+)/?$", path)
            if match:
                pmid = match.group(1)
                return [f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id={pmid}&retmode=xml"]
        if host in {"clinicaltrials.gov", "www.clinicaltrials.gov"}:
            match = re.search(r"(NCT\d{8})", path, re.IGNORECASE)
            if match:
                nct = match.group(1).upper()
                return [f"https://clinicaltrials.gov/api/v2/studies/{nct}"]
        if host in {"www.uniprot.org", "uniprot.org"}:
            match = re.search(r"/uniprotkb/([A-Z0-9_-]+)", path, re.IGNORECASE)
            if match:
                acc = match.group(1).upper()
                return [f"https://rest.uniprot.org/uniprotkb/{acc}.json"]
        if host == "www.ncbi.nlm.nih.gov":
            match = re.match(r"^/(nuccore|nucleotide|protein|gene)/([^/?#]+)", path)
            if match:
                db, record_id = match.group(1), match.group(2)
                if db == "gene" and record_id.isdigit():
                    return [f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=gene&id={record_id}&retmode=xml"]
                if db in {"nuccore", "nucleotide"}:
                    return [
                        f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=nuccore&id={record_id}&rettype=gbwithparts&retmode=text",
                        f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=nuccore&id={record_id}&rettype=fasta&retmode=text",
                    ]
                if db == "protein":
                    return [f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=protein&id={record_id}&rettype=fasta&retmode=text"]
        return []

    async def _format_direct_response(
        self, response: httpx.Response, orig_url: str, goal: str, save_as: str, engine: str
    ) -> str:
        content_type = response.headers.get("content-type", "").lower()
        raw = response.content
        is_pdf = "pdf" in content_type or raw[:5] == b"%PDF-"
        is_image = content_type.startswith("image/") or raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[:3] == b"\xff\xd8\xff"
        url_str = str(response.url)
        if is_pdf:
            default_ext = ".pdf"
        elif is_image:
            default_ext = ".png" if ("png" in content_type or raw[:8] == b"\x89PNG\r\n\x1a\n") else ".jpg"
        elif "json" in content_type:
            default_ext = ".json"
        elif "xml" in content_type:
            default_ext = ".xml"
        elif "html" in content_type:
            default_ext = ".html"
        elif "zip" in content_type or raw[:2] == b"PK":
            default_ext = (
                ".xlsx"
                if ("spreadsheet" in content_type or str(save_as).lower().endswith(".xlsx") or url_str.lower().endswith(".xlsx"))
                else ".zip"
            )
        elif "gzip" in content_type or raw[:2] == b"\x1f\x8b":
            default_ext = ".gz"
        elif "rettype=fasta" in url_str.lower() or "format=fasta" in url_str.lower():
            default_ext = ".fasta"
        elif "rettype=gb" in url_str.lower():
            default_ext = ".gb"
        else:
            path_ext = Path(urlparse(url_str).path).suffix.lower()
            default_ext = path_ext if (path_ext and len(path_ext) <= 6) else ".txt"
        safe_name = self._sanitize_save_as(save_as, "response" + default_ext)
        if is_pdf and not safe_name.lower().endswith(".pdf"):
            safe_name = safe_name + ".pdf"
        download = await asyncio.to_thread(self.save_download, raw, safe_name)
        extra: dict[str, Any] = {}
        if is_image:
            img_media = (
                content_type.split(";", 1)[0].strip()
                if content_type.startswith("image/")
                else ("image/png" if default_ext == ".png" else "image/jpeg")
            )
            attached = self._queue_visual_image(
                f"Downloaded figure image ({download['read_name']} from {url_str})",
                raw,
                media_type=img_media,
                max_edge=1280,
            )
            extra["visual_image_attached"] = attached
            content = (
                f"Downloaded image ({img_media}, {len(raw)} bytes) saved to {download['python_path']} "
                f"(Read name: {download['read_name']}). "
                + (
                    "The image has been attached immediately below for visual inspection; use python_execute (PIL) to crop sub-panels and Read(file_path='crop.png') for higher zoom if needed."
                    if attached
                    else f"Call Read(file_path='{download['read_name']}') or crop with python_execute to inspect."
                )
            )
        elif is_pdf:
            import fitz

            with fitz.open(stream=raw, filetype="pdf") as document:
                n_pages = len(document)
                page_texts = [f"Page {i + 1}\n{page.get_text('text')}" for i, page in enumerate(document)]
                content = "\n".join(page_texts)
                extra["pdf_pages"] = n_pages
                extra["visual_inspection_tip"] = (
                    f"Saved full {n_pages}-page PDF to {download['python_path']} (Read name: {download['read_name']}). "
                    f"Use Read(file_path='{download['read_name']}', query='Figure ...') to locate the exact page, "
                    f"then Read(file_path='{download['read_name']}', page=P, dpi=220) to visually inspect figures/tables at high resolution!"
                )
        elif "json" in content_type:
            try:
                content = json.dumps(response.json(), ensure_ascii=False, indent=2)
            except ValueError:
                content = response.text
        elif "html" in content_type:
            parser = _VisibleHTML()
            parser.feed(response.text)
            content = parser.text()
        elif "text" in content_type or "xml" in content_type or not content_type:
            content = response.text
        else:
            content = (
                f"Binary file downloaded: {content_type or 'application/octet-stream'}; {len(raw)} bytes. "
                f"Saved to {download['python_path']} — analyze it directly in python_execute (e.g., openpyxl/pandas/zipfile/gzip/Bio.SeqIO)."
            )
        result: dict[str, Any] = {
            "url": orig_url,
            "final_url": url_str,
            "goal": goal,
            "engine": engine,
            "content_type": content_type,
            "body_sha256": sha256_bytes(raw),
            "download": download,
            "displayed_content_is_excerpt": len(content) > self.max_chars,
            "content_chars_before_truncation": len(content),
            "content": truncate_preserving_ends(content, self.max_chars),
            **extra,
        }
        return json.dumps(result, ensure_ascii=False, indent=2)

    async def browse_url(self, url: str, goal: str, save_as: str = "") -> str:
        if url.startswith("http://"):
            url = "https://" + url[len("http://"):]
        url = self._upgrade_ncbi_url(url)
        save_as = save_as.strip()
        if save_as.startswith(("./downloads/", "downloads/")):
            save_as = Path(save_as).name
        self.validate_public_https(url)

        # 1) Direct binary & official scientific REST API fetch
        if self.web_backend != "serper_jina" or self._should_direct_fetch(url, save_as):
            try:
                response = await self.public_get(url)
                ct_low = response.headers.get("content-type", "").lower()
                is_html_challenge = "html" in ct_low and bool(
                    re.search(
                        r"(?i)just a moment|checking your browser|enable javascript and cookies|cloudflare",
                        response.text[:4000],
                    )
                )
                if not is_html_challenge:
                    return await self._format_direct_response(
                        response,
                        url,
                        goal,
                        save_as,
                        "direct public_get (binary/official API)" if self.web_backend == "serper_jina" else "public_get",
                    )
            except Exception:
                if self.web_backend != "serper_jina":
                    raise
                # Fall through to Jina Reader + official API fallbacks below

        # 2) Jina Reader API for general web pages
        content: str | None = None
        jina_error: Exception | None = None
        try:
            content = await self.jina_read_url(url)
        except Exception as exc:
            jina_error = exc

        challenge = isinstance(content, str) and bool(
            re.search(
                r"(?im)^Title:\s*(?:Checking your browser|Just a moment|Access denied)|^Warning:.*(?:CAPTCHA|requiring.*challenge)|^Checking your browser before accessing",
                content,
            )
        )
        if not isinstance(content, str) or not content.strip() or challenge:
            for fallback_url in self._official_api_fallback_urls(url, save_as=save_as, goal=goal):
                try:
                    fb_resp = await self.public_get(fallback_url)
                    if fb_resp.content:
                        return await self._format_direct_response(
                            fb_resp,
                            url,
                            goal,
                            save_as,
                            "official API / OA fallback",
                        )
                except Exception:
                    continue
            if challenge:
                host = urlparse(url).hostname or url
                raise RuntimeError(
                    f"Webpage reader returned an access challenge for {host}; do not retry this domain. "
                    "Use web_search to find the paper's PMC ID / Europe PMC open-access PDF "
                    "(https://europepmc.org/backend/ptpmcrender.fcgi?accid=PMC<id>&blobtype=pdf) "
                    "or query official APIs (eutils.ncbi.nlm.nih.gov, www.ebi.ac.uk/europepmc/webservices/rest/, api.biorxiv.org)."
                )
            if jina_error is not None:
                raise jina_error
            raise RuntimeError("Jina Reader API returned no usable page content")

        body = content.split("Markdown Content:", 1)[-1].strip()
        json_body = None
        try:
            parsed_body = json.loads(body)
            if isinstance(parsed_body, (dict, list)):
                json_body = body
        except ValueError:
            pass
        safe_name = self._sanitize_save_as(save_as, "response.json" if json_body else "response.md")
        download = await asyncio.to_thread(self.save_download, (json_body or content).encode("utf-8"), safe_name)
        return json.dumps(
            {
                "url": url,
                "goal": goal,
                "engine": "Jina Reader API",
                "endpoint": self.jina_base_url,
                "download": download,
                "saved_representation": "JSON body from reader wrapper" if json_body else "complete raw reader Markdown",
                "displayed_content_is_excerpt": len(content) > self.max_chars,
                "body_sha256": sha256_bytes(content.encode("utf-8")),
                "content_chars_before_truncation": len(content),
                "content": truncate_preserving_ends(content, self.max_chars),
                "extraction": "raw retrieved Markdown; no separate summary model",
            },
            ensure_ascii=False,
            indent=2,
        )

    def _queue_visual_image(
        self, label: str, image_bytes: bytes, media_type: str = "image/png", max_edge: int = 1280
    ) -> bool:
        if self._visual_images_sent >= self._max_visual_images:
            return False
        payload = image_bytes
        out_media = media_type
        try:
            from io import BytesIO
            from PIL import Image

            with Image.open(BytesIO(image_bytes)) as img:
                w, h = img.size
                if max(w, h) > max_edge:
                    scale = max_edge / float(max(w, h))
                    img = img.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.LANCZOS)
                if img.mode not in ("RGB", "RGBA"):
                    img = img.convert("RGB")
                buf = BytesIO()
                img.save(buf, format="PNG")
                payload = buf.getvalue()
                out_media = "image/png"
        except Exception:
            pass
        self._pending_visual_images.append((label, out_media, payload))
        self._visual_images_sent += 1
        return True

    def pop_visual_images(self) -> list[tuple[str, str, bytes]]:
        items = list(self._pending_visual_images)
        self._pending_visual_images.clear()
        return items

    def _resolve_work_file(self, raw_path: str) -> Path | None:
        cleaned = raw_path.strip()
        if not cleaned or cleaned.startswith(("/", "~")):
            return None
        if cleaned.startswith("./"):
            cleaned = cleaned[2:]
        rel = Path(cleaned)
        if any(part in {"..", ""} for part in rel.parts):
            return None
        work_root = self.python_work.resolve()
        candidate = work_root / rel
        if candidate.is_symlink() or not candidate.is_file():
            return None
        resolved = candidate.resolve()
        if not resolved.is_relative_to(work_root):
            return None
        return resolved

    def read_attachment(self, arguments: dict[str, Any]) -> str:
        raw_fp = str(arguments.get("file_path") or "").strip()
        name = Path(raw_fp).name
        from_work = False
        if name in self.attachments and "/" not in raw_fp.lstrip("./"):
            path = self.attachments[name]
            payload = path.read_bytes()
        elif name in self.downloads:
            path = self.downloads[name]
            payload = self.read_download(name)
        else:
            work_path = self._resolve_work_file(raw_fp)
            if work_path is not None:
                path = work_path
                payload = path.read_bytes()
                from_work = True
            elif name in self.attachments:
                path = self.attachments[name]
                payload = path.read_bytes()
            else:
                raise FileNotFoundError(
                    f"file {raw_fp!r} is unavailable; choose one of {sorted([*self.attachments, *self.downloads])} "
                    "or a relative file saved in your Python working directory"
                )
        suffix = path.suffix.lower()
        common: dict[str, Any] = {
            "name": raw_fp if from_work else name,
            "size_bytes": len(payload),
            "sha256": sha256_bytes(payload),
        }
        query = str(arguments.get("query") or "").strip()
        offset = max(1, int(arguments.get("offset") or 1))
        limit = min(1000, max(1, int(arguments.get("limit") or 200)))
        if suffix == ".pdf":
            import fitz

            with fitz.open(stream=payload, filetype="pdf") as document:
                page_number = arguments.get("page")
                if query:
                    matches = []
                    for index, page in enumerate(document):
                        text = page.get_text("text")
                        position = text.casefold().find(query.casefold())
                        if position >= 0:
                            matches.append(
                                {
                                    "page": index + 1,
                                    "excerpt": text[max(0, position - 500): position + len(query) + 1000],
                                }
                            )
                    result = {**common, "type": "pdf_search", "pages": len(document), "matches": matches[:20]}
                elif page_number is not None:
                    index = int(page_number) - 1
                    if index < 0 or index >= len(document):
                        raise ValueError(f"page must be between 1 and {len(document)}")
                    text = document[index].get_text("text")
                    req_dpi = arguments.get("dpi")
                    dpi = max(96, min(300, int(req_dpi))) if req_dpi is not None else 200
                    attached_visual = False
                    if req_dpi is not None or self._visual_images_sent < self._max_visual_images:
                        pixmap = document[index].get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
                        attached_visual = self._queue_visual_image(
                            f"High-DPI view of {name}, page {index + 1} ({dpi} DPI)",
                            pixmap.tobytes("png"),
                            media_type="image/png",
                            max_edge=1280,
                        )
                    result = {
                        **common,
                        "type": "pdf_page_text",
                        "page": index + 1,
                        "pages": len(document),
                        "content": truncate_preserving_ends(text, self.max_chars),
                        "high_dpi_image_attached": attached_visual,
                        "note": (
                            f"A crisp {dpi}-DPI visual rendering of page {index + 1} is attached immediately below."
                            if attached_visual
                            else "Rendered PDF page images were supplied in the initial model message."
                        ),
                    }
                else:
                    result = {
                        **common,
                        "type": "pdf_metadata",
                        "pages": len(document),
                        "note": "Use page=N (optionally dpi=220) to inspect text + high-res page image, or query=... to search.",
                    }
            return json.dumps(result, ensure_ascii=False, indent=2)
        media_type = mimetypes.guess_type(name)[0] or ""
        if media_type.startswith("image/"):
            attached = self._queue_visual_image(
                f"Visual inspection of {raw_fp if from_work else name}",
                payload,
                media_type=media_type,
                max_edge=1280,
            )
            return json.dumps(
                {
                    **common,
                    "type": "image_visual" if attached else "image_metadata",
                    "media_type": media_type,
                    "visual_image_attached": attached,
                    "note": (
                        "The image has been attached immediately below for visual inspection."
                        if attached
                        else "Visual zoom budget reached; refer to previously attached images."
                    ),
                },
                ensure_ascii=False,
                indent=2,
            )
        if b"\x00" in payload[:4096]:
            return json.dumps(
                {**common, "type": "binary", "note": "Analyze this file with python_execute."},
                ensure_ascii=False,
                indent=2,
            )
        text = payload.decode("utf-8", errors="replace")
        lines = text.splitlines()
        if query:
            matches = [
                {"line": index + 1, "text": line}
                for index, line in enumerate(lines)
                if query.casefold() in line.casefold()
            ][:100]
            result = {**common, "type": "text_search", "total_lines": len(lines), "matches": matches}
        else:
            selected = lines[offset - 1: offset - 1 + limit]
            result = {
                **common,
                "type": "text_lines",
                "total_lines": len(lines),
                "offset": offset,
                "returned_lines": len(selected),
                "content": truncate_preserving_ends(
                    "\n".join(f"{offset + index}: {line}" for index, line in enumerate(selected)),
                    self.max_chars,
                ),
            }
        return json.dumps(result, ensure_ascii=False, indent=2)

    async def execute(self, name: str, arguments: dict[str, Any]) -> str:
        if name == "web_search":
            return await self.web_search(
                str(arguments.get("query") or ""),
                int(arguments.get("topk") or 8),
                str(arguments.get("source") or "auto"),
            )
        if name == "browse_url":
            return await self.browse_url(
                str(arguments.get("url") or ""),
                str(arguments.get("goal") or ""),
                str(arguments.get("save_as") or ""),
            )
        if name == "python_execute":
            return await asyncio.to_thread(self.python.execute, str(arguments.get("code") or ""))
        if name == "Read":
            return await asyncio.to_thread(self.read_attachment, arguments)
        raise ValueError(f"unknown tool: {name}")


class FinalAnswerError(RuntimeError):
    """Final-answer generation exhausted; never restart the tool trajectory."""

    terminal_task_failure = True


class ToolCallingAgentRunner:
    """External LABBench2 runner with a multi-turn OpenAI tool-calling loop."""

    def __init__(self) -> None:
        api_key = (
            os.environ.get("LABBENCH_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
            or "EMPTY"
        ).strip()
        self.model = (
            os.environ.get("LABBENCH_MODEL")
            or os.environ.get("MODEL_NAME")
            or ""
        ).strip()
        if not self.model:
            raise RuntimeError("MODEL_NAME (or LABBENCH_MODEL) is required to run LABBench2 evaluation")
        self.base_url = (
            os.environ.get("LABBENCH_BASE_URL")
            or os.environ.get("OPENAI_BASE_URL")
            or "http://127.0.0.1:8000/v1"
        ).strip()
        self.request_timeout = env_float("LABBENCH_REQUEST_TIMEOUT", 600, 1, 7200)
        self.tool_timeout = env_float("LABBENCH_TOOL_TIMEOUT", 240, 1, 600)
        self.max_turns = env_int("LABBENCH_TOOL_MAX_TURNS", 60, 2, 100)
        self.max_tokens = env_int("LABBENCH_MAX_TOKENS", 32768, 1, 65536)
        self.max_tool_chars = env_int("LABBENCH_TOOL_RESULT_MAX_CHARS", 16000, 1000, 100000)
        self.max_prompt_chars = env_int("LABBENCH_MAX_PROMPT_CHARS", 480000, 50000, 1000000)
        self.max_web_searches = env_int("LABBENCH_MAX_WEB_SEARCHES", 35, 0, 60)
        self.temperature = env_float("LABBENCH_TEMPERATURE", 0.6, 0, 2)
        self.top_p = env_float("LABBENCH_TOP_P", 0.95, 0, 1)
        self.top_k = env_int("LABBENCH_TOP_K", 20, 0, 1000)
        self.presence_penalty = env_float("LABBENCH_PRESENCE_PENALTY", 0.3, -2, 2)
        self.reasoning_effort = os.environ.get("LABBENCH_REASONING_EFFORT", "none")
        self.final_answer_attempts = env_int("LABBENCH_FINAL_ANSWER_ATTEMPTS", 3, 1, 10)
        self.max_retries = env_int("LABBENCH_MAX_RETRIES", 10, 0, 20)
        self._disable_top_k = False
        self.trace_dir = (
            Path(os.environ["LABBENCH_TOOL_TRACE_DIR"]).expanduser().resolve()
            if os.environ.get("LABBENCH_TOOL_TRACE_DIR")
            else None
        )
        if self.trace_dir:
            self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=self.base_url,
            timeout=self.request_timeout,
            max_retries=0,
        )

    async def upload_files(
        self, files: list[Path], _gcs_prefix: str | None = None
    ) -> dict[str, str]:
        return {str(path): str(path) for path in files}

    @staticmethod
    def _attachments(file_refs: dict[str, str] | None) -> dict[str, Path]:
        attachments: dict[str, Path] = {}
        for raw in (file_refs or {}):
            path = Path(raw).resolve()
            if not path.is_file():
                raise FileNotFoundError(path)
            if path.name in attachments:
                raise ValueError(f"duplicate attachment base name: {path.name}")
            attachments[path.name] = path
        return attachments

    @staticmethod
    def _encode_image(path: Path) -> dict[str, Any]:
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return {
            "type": "image_url",
            "image_url": {"url": f"data:{get_media_type(path.suffix)};base64,{encoded}"},
        }

    @staticmethod
    def _encode_pdf(path: Path) -> list[dict[str, Any]]:
        import fitz

        dpi = env_int("LABBENCH_PDF_DPI", 150, 72, 300)
        max_edge = env_int("LABBENCH_PDF_MAX_EDGE", 1600, 512, 4096)
        image_format = os.environ.get("LABBENCH_PDF_FORMAT", "jpeg").lower()
        if image_format == "jpg":
            image_format = "jpeg"
        if image_format not in {"jpeg", "png"}:
            raise ValueError("LABBENCH_PDF_FORMAT must be jpeg or png")
        quality = env_int("LABBENCH_PDF_JPEG_QUALITY", 90, 40, 95)
        media = "image/jpeg" if image_format == "jpeg" else "image/png"
        content: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": (
                    f"PDF attachment {path.name}; rendered pages follow "
                    "(use Read with page=N, dpi=220 or python_execute crop + Read to zoom into dense regions)."
                ),
            }
        ]
        with fitz.open(path) as document:
            for page_number, page in enumerate(document, start=1):
                scale = dpi / 72.0
                rect = page.rect
                longest = max(rect.width, rect.height) * scale
                if longest > max_edge and longest > 0:
                    scale *= max_edge / longest
                pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                payload = (
                    pixmap.tobytes("jpeg", jpg_quality=quality)
                    if image_format == "jpeg"
                    else pixmap.tobytes("png")
                )
                content.append({"type": "text", "text": f"{path.name}, page {page_number}"})
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{media};base64,{base64.b64encode(payload).decode('ascii')}"},
                    }
                )
        return content

    def _user_content(self, question: str, attachments: dict[str, Path]) -> list[dict[str, Any]]:
        content: list[dict[str, Any]] = []
        if attachments:
            manifest = [
                {"name": name, "bytes": path.stat().st_size, "sha256": sha256_bytes(path.read_bytes())}
                for name, path in sorted(attachments.items())
            ]
            content.append(
                {
                    "type": "text",
                    "text": (
                        "Supplied attachments are available to Read and python_execute by base name. "
                        "Inside Python use pathlib.Path(os.environ['LABBENCH_ATTACHMENTS_DIR']) / name.\n"
                        + json.dumps(manifest, ensure_ascii=False, indent=2)
                    ),
                }
            )
            for name, path in sorted(attachments.items()):
                media_type = get_media_type(path.suffix)
                if media_type.startswith("image/"):
                    content.append({"type": "text", "text": f"Image attachment: {name}"})
                    content.append(self._encode_image(path))
                elif media_type == "application/pdf":
                    content.extend(self._encode_pdf(path))
        display_question = question
        if len(question) > self.max_prompt_chars:
            head_chars = self.max_prompt_chars // 2
            tail_chars = self.max_prompt_chars - head_chars
            omitted = len(question) - head_chars - tail_chars
            notice = (
                f"\n...[{omitted} characters of injected context omitted from chat prompt "
                f"to fit context window (original length: {len(question)} characters). "
                f"IMPORTANT: The COMPLETE, untruncated question and injected context ({len(question)} characters) "
                "is pre-loaded in your Python environment as the string variable QUESTION_TEXT "
                "(and saved at ./question_context.txt). Use python_execute to inspect, search, or parse QUESTION_TEXT directly.]...\n"
            )
            display_question = question[:head_chars] + notice + question[-tail_chars:]
        content.append({"type": "text", "text": display_question})
        return content

    async def _completion(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None,
    ) -> Any:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }
        if 0.0 < self.top_p <= 1.0:
            kwargs["top_p"] = self.top_p
        if self.presence_penalty != 0.0:
            kwargs["presence_penalty"] = self.presence_penalty
        if self.top_k > 0 and not self._disable_top_k:
            kwargs["extra_body"] = {"top_k": self.top_k}
        if tools:
            kwargs.update(
                {
                    "tools": tools,
                    "tool_choice": "auto",
                    "parallel_tool_calls": False,
                }
            )
        if self.reasoning_effort and self.reasoning_effort.lower() != "none":
            kwargs["reasoning_effort"] = self.reasoning_effort
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return await self.client.chat.completions.create(**kwargs)
            except Exception as exc:
                last_error = exc
                status = getattr(exc, "status_code", None)
                if status in {400, 422} and "extra_body" in kwargs and "top_k" in str(exc).lower():
                    self._disable_top_k = True
                    kwargs.pop("extra_body", None)
                    continue
                if status in {400, 401, 403, 404, 413, 422}:
                    raise
                if attempt < self.max_retries:
                    await asyncio.sleep(min(30, 2**attempt))
        assert last_error is not None
        raise last_error

    @staticmethod
    def _parse_submit_answer(raw_args: Any) -> tuple[str | None, str | None]:
        """Validate submit_answer arguments and return (answer, error)."""
        try:
            arguments = json.loads(raw_args or "{}") if isinstance(raw_args, str) else (raw_args or {})
            validate_arguments("submit_answer", arguments, TOOLS)
            answer = arguments.get("answer") if isinstance(arguments, dict) else None
        except Exception as exc:
            return None, str(exc)
        if isinstance(answer, str) and answer.strip():
            return answer.strip(), None
        return None, "answer must be a non-empty string"

    @classmethod
    def _extract_submit_answer(cls, calls: list[Any] | None) -> str | None:
        """Extract a non-empty answer if calls include a valid submit_answer."""
        for call in calls or ():
            fn = call["function"] if isinstance(call, dict) else getattr(call, "function", None)
            name = fn.get("name") if isinstance(fn, dict) else getattr(fn, "name", None)
            if name != "submit_answer":
                continue
            raw_args = fn.get("arguments") if isinstance(fn, dict) else getattr(fn, "arguments", None)
            answer, _ = cls._parse_submit_answer(raw_args)
            if answer:
                return answer
        return None

    _TOOL_NAME_ALIASES: dict[str, str] = {
        "browse-url": "browse_url",
        "browse _url": "browse_url",
        "browseurl": "browse_url",
        "web-search": "web_search",
        "web search": "web_search",
        "websearch": "web_search",
        "python": "python_execute",
        "python_exec": "python_execute",
        "python-execute": "python_execute",
        "run_python": "python_execute",
        "read": "Read",
        "read_file": "Read",
        "submit": "submit_answer",
        "submit-answer": "submit_answer",
    }

    @classmethod
    def _normalize_tool_name(cls, raw_name: str) -> str:
        cleaned = str(raw_name or "").strip()
        if cleaned.lower().startswith("functions."):
            cleaned = cleaned.split(".", 1)[1].strip()
        low = cleaned.lower()
        if low in cls._TOOL_NAME_ALIASES:
            return cls._TOOL_NAME_ALIASES[low]
        if low.startswith("submit_") and low != "submit_answer":
            return "submit_answer"
        return cleaned

    @staticmethod
    def _normalize_tool_arguments(arguments: Any) -> Any:
        if not isinstance(arguments, dict):
            return arguments
        normalized: dict[str, Any] = {}
        for k, v in arguments.items():
            key = str(k).strip()
            if key.lower().startswith("parameter="):
                key = key.split("=", 1)[1].strip()
            normalized[key] = v
        return normalized

    @classmethod
    def _normalized_calls(cls, message: Any, turn: int, used_ids: set[str]) -> list[dict[str, Any]]:
        result = []
        for index, call in enumerate(list(message.tool_calls or [])):
            call_id = str(call.id or "").strip() or f"labbench_call_{turn}_{index}"
            base = call_id
            suffix = 1
            while call_id in used_ids:
                suffix += 1
                call_id = f"{base}_{suffix}"
            used_ids.add(call_id)
            raw_arguments = call.function.arguments
            if isinstance(raw_arguments, str):
                arguments_text = raw_arguments or "{}"
            else:
                arguments_text = json.dumps(raw_arguments or {}, ensure_ascii=False)
            result.append(
                {
                    "id": call_id,
                    "type": "function",
                    "function": {
                        "name": cls._normalize_tool_name(str(call.function.name or "")),
                        "arguments": arguments_text,
                    },
                }
            )
        return result

    def _write_trace(self, payload: dict[str, Any]) -> str | None:
        if self.trace_dir is None:
            return None
        name = (
            str(payload["prompt_sha256"])[:20]
            + "_"
            + str(time.time_ns())
            + "_"
            + uuid.uuid4().hex[:8]
            + ".json"
        )
        path = self.trace_dir / name
        temporary = path.with_suffix(".json.tmp")
        serialized = redact_secrets(json.dumps(payload, ensure_ascii=False, indent=2))
        temporary.write_text(serialized + "\n", encoding="utf-8")
        os.replace(temporary, path)
        return str(path)

    async def execute(
        self,
        question: str,
        file_refs: dict[str, str] | None = None,
    ) -> AgentResponse:
        attachments = self._attachments(file_refs)
        prompt_sha = hashlib.sha256(question.encode("utf-8")).hexdigest()
        system_prompt = SYSTEM_PROMPT
        if os.environ.get("LABBENCH_WEB_BACKEND", "serper_jina").strip().lower() == "public":
            system_prompt = system_prompt.replace(
                "- web_search uses the configured Serper Google Search API. Prefer source=auto; source labels do not select specialized database APIs on this backend. Use browse_url to read public official database APIs when needed. Results are actual retrieved titles, URLs and snippets; there is no additional summarizing model.",
                "- web_search source=auto combines Europe PMC and Crossref official public APIs. Use source=gene/sequence/trials for official NCBI or ClinicalTrials.gov APIs.",
            )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": self._user_content(question, attachments)},
        ]
        initial_messages = json.loads(json.dumps(messages))
        runtime: ToolRuntime | None = None
        events: list[dict[str, Any]] = []
        used_ids: set[str] = set()
        tool_counts: dict[str, int] = {}
        usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        final_answer = ""
        output_artifacts = None
        exit_reason = "max_turns"
        consecutive_blank = 0
        started = time.monotonic()
        try:
            runtime = ToolRuntime(attachments, self.tool_timeout, self.max_tool_chars, question_text=question)
            for turn in range(1, self.max_turns):
                print(
                    f"[Q {prompt_sha[:12]}] step {turn}/{self.max_turns} combo={os.environ.get('LABBENCH_RUN_COMBO', 'eval')} model_request",
                    flush=True,
                )
                if turn in {self.max_turns - 8, self.max_turns - 4, self.max_turns - 2}:
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Budget notice: {self.max_turns - turn + 1} model turn(s) remain. "
                                "Stop low-value work, verify exact format/units/identifiers, and submit the exact requested answer now if evidence is sufficient."
                            ),
                        }
                    )
                response = await self._completion(messages, tools=TOOLS)
                if response.usage:
                    usage["input_tokens"] += int(response.usage.prompt_tokens or 0)
                    usage["output_tokens"] += int(response.usage.completion_tokens or 0)
                    usage["total_tokens"] += int(response.usage.total_tokens or 0)
                choice = response.choices[0]
                message = choice.message
                content, protocol_calls, protocol_error = decode_response(message, TOOLS)
                if protocol_calls is not None:
                    from types import SimpleNamespace

                    message = SimpleNamespace(
                        content=content,
                        tool_calls=protocol_calls,
                        reasoning_content=message_reasoning(message),
                    )
                calls = self._normalized_calls(message, turn, used_ids)
                reasoning = message_reasoning(message)
                event: dict[str, Any] = {
                    "turn": turn,
                    "finish_reason": choice.finish_reason,
                    "content_chars": len(content),
                    "reasoning_chars": len(reasoning),
                    "tools": [call["function"]["name"] for call in calls],
                    "assistant_content": content,
                    "reasoning_content": reasoning,
                    "tool_calls": calls,
                    "input_message_count": len(messages),
                    "input_tool_call_ids": [m["tool_call_id"] for m in messages if m["role"] == "tool"],
                    "raw_assistant_content": str(choice.message.content or ""),
                    "protocol_error": protocol_error,
                }
                events.append(event)
                if protocol_error:
                    messages.extend(
                        [
                            {"role": "assistant", "content": str(choice.message.content or "")},
                            {
                                "role": "user",
                                "content": "Tool call format error: "
                                + protocol_error
                                + ". Retry using the supplied tool names and required parameters. "
                                "Use <tool_call><function=NAME><parameter=NAME>VALUE</parameter>"
                                "</function></tool_call>, or return the exact final answer.",
                            },
                        ]
                    )
                    continue
                if not calls:
                    if content.strip():
                        final_answer = content.strip()
                        exit_reason = "assistant_final"
                        break
                    consecutive_blank += 1
                    if consecutive_blank >= 3:
                        exit_reason = "blank_loop_guard"
                        break
                    if choice.finish_reason == "length":
                        blank_prompt = (
                            "Your previous response hit the token limit before producing a tool call or final answer. "
                            "Keep reasoning very brief and immediately call submit_answer or a single concise tool call."
                        )
                    else:
                        blank_prompt = "Your previous turn was blank. Return the exact requested final answer or call a tool."
                    messages.append({"role": "user", "content": blank_prompt})
                    continue
                consecutive_blank = 0

                assistant_message: dict[str, Any] = {"role": "assistant", "content": content, "tool_calls": calls}
                if reasoning:
                    assistant_message["reasoning_content"] = reasoning
                messages.append(assistant_message)

                accepted_submit: str | None = None
                for call in calls:
                    name = call["function"]["name"]
                    if name != "submit_answer":
                        continue
                    answer, error = self._parse_submit_answer(call["function"]["arguments"])
                    if answer is not None:
                        accepted_submit = answer
                        tool_result = "Final answer accepted; this question is complete."
                    else:
                        tool_result = "Error: invalid submit_answer arguments: " + (
                            error or "answer must be a non-empty string"
                        )
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": tool_result})
                    events.append(
                        {
                            "turn": turn,
                            "event": "tool_result",
                            "tool": name,
                            "tool_call_id": call["id"],
                            "executed": accepted_submit is not None,
                            "error": tool_result.startswith("Error:"),
                            "result": tool_result,
                        }
                    )
                    tool_counts[name] = tool_counts.get(name, 0) + 1

                if accepted_submit is not None:
                    for call in calls:
                        if call["function"]["name"] == "submit_answer":
                            continue
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call["id"],
                                "content": "Not executed because submit_answer ended the question.",
                            }
                        )
                    final_answer = accepted_submit
                    exit_reason = "submit_answer"
                    break

                for call in calls:
                    name = call["function"]["name"]
                    if name == "submit_answer":
                        continue
                    tool_counts[name] = tool_counts.get(name, 0) + 1
                    started_tool = time.monotonic()
                    executed = False
                    try:
                        arguments = self._normalize_tool_arguments(json.loads(call["function"]["arguments"] or "{}"))
                        validate_arguments(name, arguments, TOOLS)
                        if name == "web_search" and tool_counts[name] > self.max_web_searches:
                            result = (
                                f"Error: web_search budget exhausted ({self.max_web_searches}); "
                                "use existing evidence and submit the answer."
                            )
                        else:
                            executed = True
                            result = await runtime.execute(name, arguments)
                    except Exception as exc:
                        result = f"Error: {type(exc).__name__}: {redact_secrets(str(exc))}"
                    result = truncate_preserving_ends(result, self.max_tool_chars)
                    print(
                        f"[Q {prompt_sha[:12]}] step {turn}/{self.max_turns} tool={name} error={result.startswith('Error:')} duration={time.monotonic() - started_tool:.2f}s",
                        flush=True,
                    )
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
                    events.append(
                        {
                            "turn": turn,
                            "event": "tool_result",
                            "tool": name,
                            "tool_call_id": call["id"],
                            "executed": executed,
                            "duration_seconds": round(time.monotonic() - started_tool, 3),
                            "result_chars": len(result),
                            "result_sha256": hashlib.sha256(result.encode("utf-8")).hexdigest(),
                            "error": result.startswith("Error:"),
                            "result": result,
                        }
                    )
                visual_items = runtime.pop_visual_images()
                if visual_items:
                    visual_content: list[dict[str, Any]] = []
                    for label, media_type, img_bytes in visual_items:
                        visual_content.append({"type": "text", "text": label})
                        visual_content.append(
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{media_type};base64,{base64.b64encode(img_bytes).decode('ascii')}"
                                },
                            }
                        )
                    messages.append({"role": "user", "content": visual_content})

            if not final_answer:
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Tool budget is exhausted. Do not call tools. Keep reasoning minimal and return only the exact final answer "
                            "in the format requested by the original question."
                        ),
                    }
                )
                final_messages = list(messages)
                final_error_message = "No final answer"
                for final_attempt in range(1, self.final_answer_attempts + 1):
                    try:
                        response = await self._completion(final_messages, tools=None)
                    except Exception as exc:
                        final_error_message = f"Final-answer request failed: {type(exc).__name__}: {exc}"
                        events.append(
                            {
                                "turn": self.max_turns,
                                "finalizer": True,
                                "final_attempt": final_attempt,
                                "valid_answer": False,
                                "error": final_error_message,
                            }
                        )
                        continue
                    if response.usage:
                        usage["input_tokens"] += int(response.usage.prompt_tokens or 0)
                        usage["output_tokens"] += int(response.usage.completion_tokens or 0)
                        usage["total_tokens"] += int(response.usage.total_tokens or 0)
                    final_message = response.choices[0].message
                    answer, final_calls, final_error = decode_response(final_message, TOOLS)
                    native_calls = getattr(final_message, "tool_calls", None)
                    raw_calls = final_calls if final_calls is not None else native_calls
                    submitted = None if final_error else self._extract_submit_answer(raw_calls)
                    has_disallowed_calls = bool(final_error or ((final_calls or native_calls) and submitted is None))
                    extracted = submitted if submitted is not None else answer.strip()
                    valid = bool(extracted) and not has_disallowed_calls
                    final_error_message = (
                        "Final turn contained a tool call or invalid protocol, not an answer"
                        if has_disallowed_calls
                        else "Model produced no non-empty final answer within the turn budget"
                    )
                    events.append(
                        {
                            "turn": self.max_turns,
                            "finalizer": True,
                            "final_attempt": final_attempt,
                            "valid_answer": valid,
                            "finish_reason": response.choices[0].finish_reason,
                            "submit_answer_fallback": submitted is not None,
                            "assistant_content": extracted if valid else answer,
                            "raw_assistant_content": str(final_message.content or ""),
                            "reasoning_content": message_reasoning(final_message),
                            "tools": [],
                            "input_message_count": len(final_messages),
                        }
                    )
                    if valid:
                        final_answer = extracted
                        exit_reason = "forced_final"
                        break
                    if final_attempt < self.final_answer_attempts:
                        raw_text = str(final_message.content or "").strip()
                        if raw_text:
                            final_messages.append({"role": "assistant", "content": raw_text})
                        final_messages.append(
                            {
                                "role": "user",
                                "content": "Invalid final turn: do not call tools. Output only the exact final answer text directly.",
                            }
                        )
                if not final_answer:
                    raise FinalAnswerError(final_error_message + f" (final-answer attempts={self.final_answer_attempts})")
            from remote_eval.output_artifact_bridge import preserve_outputs

            output_artifacts = preserve_outputs(
                runtime.python,
                attachments,
                self.trace_dir,
                prompt_sha,
                hashlib.sha256(final_answer.encode("utf-8")).hexdigest(),
            )
        except BaseException as exc:
            self._write_trace(
                {
                    "schema_version": "labbench2_tool_trace_v2",
                    "prompt_sha256": prompt_sha,
                    "model": self.model,
                    "endpoint": self.base_url,
                    "web_backend": os.environ.get("LABBENCH_WEB_BACKEND", "serper_jina"),
                    "combo": os.environ.get("LABBENCH_RUN_COMBO"),
                    "exit_reason": "exception",
                    "question": question,
                    "initial_messages": initial_messages,
                    "messages": messages,
                    "exception_type": type(exc).__name__,
                    "exception_message": redact_secrets(str(exc)),
                    "tool_counts": tool_counts,
                    "events": events,
                    "usage": usage,
                    "answer_chars": 0,
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "secrets_serialized": False,
                }
            )
            raise
        finally:
            if runtime is not None:
                await runtime.close()

        trace = {
            "schema_version": "labbench2_tool_trace_v2",
            "prompt_sha256": prompt_sha,
            "question": question,
            "initial_messages": initial_messages,
            "messages": messages,
            "attachment_manifest": [
                {"name": name, "bytes": path.stat().st_size, "sha256": sha256_bytes(path.read_bytes())}
                for name, path in sorted(attachments.items())
            ],
            "model": self.model,
            "endpoint": self.base_url,
            "web_backend": os.environ.get("LABBENCH_WEB_BACKEND", "serper_jina"),
            "combo": os.environ.get("LABBENCH_RUN_COMBO"),
            "exit_reason": exit_reason,
            "turns": sum(1 for event in events if "finish_reason" in event),
            "tool_counts": tool_counts,
            "events": events,
            "usage": usage,
            "answer_sha256": hashlib.sha256(final_answer.encode("utf-8")).hexdigest(),
            "answer_chars": len(final_answer),
            "answer": final_answer,
            "output_artifacts": output_artifacts,
            "duration_seconds": round(time.monotonic() - started, 3),
            "secrets_serialized": False,
        }
        trace_path = self._write_trace(trace)
        print(
            f"[Q {prompt_sha[:12]}] finished exit={exit_reason} turns={trace['turns']} tools={json.dumps(tool_counts, sort_keys=True)}",
            flush=True,
        )
        raw_output = {
            "exit_reason": exit_reason,
            "tool_counts": tool_counts,
            "turns": trace["turns"],
            "trace_path": trace_path,
        }
        return AgentResponse(
            text=final_answer,
            raw_output=raw_output,
            usage=usage,
            metadata={"generated_files_dir": output_artifacts["directory"]} if output_artifacts else {},
        )

    def extract_answer(self, response: AgentResponse) -> str:
        return response.text

    async def download_outputs(self, _dest_dir: Path) -> Path | None:
        return None

    async def cleanup(self) -> None:
        await self.client.close()
