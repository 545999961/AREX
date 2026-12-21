#!/usr/bin/env python3
"""Download BioMysteryBench dataset CSV and 90 problem .zip archives from Hugging Face.

Note: BioMysteryBench (`Anthropic/BioMysteryBench-full`) is a gated evaluation-only
dataset on Hugging Face. Ensure you have accepted the dataset terms on Hugging Face
and exported `HF_TOKEN` before running this script.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_REPO = "Anthropic/BioMysteryBench-full"
DEFAULT_REVISION = "main"
CHUNK = 8 * 1024 * 1024
PRINT_LOCK = threading.Lock()


def request_headers(token: str) -> dict[str, str]:
    headers = {"User-Agent": "biomystery-clean-downloader/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def list_hf_files(repo: str, revision: str, token: str, subpath: str = "") -> list[dict]:
    encoded_repo = "/".join(urllib.parse.quote(part, safe="") for part in repo.split("/"))
    encoded_rev = urllib.parse.quote(revision, safe="")
    suffix = f"/{subpath.strip('/')}" if subpath.strip("/") else ""
    url = f"https://huggingface.co/api/datasets/{encoded_repo}/tree/{encoded_rev}{suffix}?recursive=true&expand=true&limit=1000"
    req = urllib.request.Request(url, headers=request_headers(token))
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        if exc.code in {401, 403}:
            raise SystemExit(
                f"Hugging Face denied access to {repo} (HTTP {exc.code}). "
                "Please accept the dataset terms on Hugging Face and export HF_TOKEN."
            ) from exc
        raise


def download_file(repo: str, revision: str, token: str, remote_path: str, dest: Path, expected_size: int = 0, verify_zip: bool = False) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and (expected_size <= 0 or dest.stat().st_size == expected_size):
        return "cached"

    part = dest.with_suffix(dest.suffix + ".part")
    offset = part.stat().st_size if part.is_file() else 0
    if expected_size > 0 and offset > expected_size:
        part.unlink()
        offset = 0

    encoded_path = "/".join(urllib.parse.quote(p, safe="") for p in remote_path.split("/"))
    url = f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{encoded_path}?download=true"
    headers = request_headers(token)
    if offset > 0:
        headers["Range"] = f"bytes={offset}-"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=600) as resp:
        status = int(getattr(resp, "status", resp.getcode()))
        mode = "ab" if (offset > 0 and status == 206) else "wb"
        with part.open(mode) as handle:
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                handle.write(chunk)

    if expected_size > 0 and part.stat().st_size != expected_size:
        raise RuntimeError(f"Size mismatch for {remote_path}: expected {expected_size}, got {part.stat().st_size}")
    if verify_zip:
        with zipfile.ZipFile(part) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimeError(f"Corrupted zip entry {bad!r} in {remote_path}")
    os.replace(part, dest)
    return "downloaded"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=DEFAULT_REPO, help="Hugging Face dataset repo ID")
    parser.add_argument("--revision", default=DEFAULT_REVISION, help="Git revision or branch")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "data",
        help="Target data directory (will populate biomysterybench_full90.csv and data_full/*.zip)",
    )
    parser.add_argument("--workers", type=int, default=4, help="Parallel download workers")
    parser.add_argument("--verify-zip", action="store_true", help="Run zipfile integrity check on downloaded archives")
    args = parser.parse_args()

    token = (os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip()
    if not token:
        raise SystemExit("Please export HF_TOKEN=<your_huggingface_read_token> before downloading.")

    out_dir = args.output_dir.expanduser().resolve()
    archives_dir = out_dir / "data_full"
    archives_dir.mkdir(parents=True, exist_ok=True)

    print(f"Listing files in {args.repo}@{args.revision}...")
    tree = list_hf_files(args.repo, args.revision, token)
    files = [row for row in tree if row.get("type") == "file"]

    csv_candidates = [row for row in files if str(row.get("path", "")).endswith(".csv")]
    zip_files = [row for row in files if str(row.get("path", "")).endswith(".zip")]

    for row in csv_candidates:
        rpath = str(row["path"])
        size = int(row.get("size") or (row.get("lfs") or {}).get("size") or 0)
        target = out_dir / Path(rpath).name
        state = download_file(args.repo, args.revision, token, rpath, target, size, verify_zip=False)
        print(f"[CSV] {rpath} -> {target} ({state})")
        default_csv = out_dir / "biomysterybench_full90.csv"
        if not default_csv.exists() and "90" in target.name or len(csv_candidates) == 1:
            if target != default_csv and not default_csv.exists():
                import shutil
                shutil.copy2(target, default_csv)
                print(f"[CSV] Copied canonical dataset CSV to {default_csv}")

    print(f"Downloading {len(zip_files)} problem zip archive(s) to {archives_dir}...")

    def fetch_zip(row: dict) -> tuple[str, str]:
        rpath = str(row["path"])
        size = int(row.get("size") or (row.get("lfs") or {}).get("size") or 0)
        dest = archives_dir / Path(rpath).name
        state = download_file(args.repo, args.revision, token, rpath, dest, size, verify_zip=args.verify_zip)
        with PRINT_LOCK:
            print(f"[ZIP] {dest.name} ({size} bytes): {state}", flush=True)
        return dest.name, state

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        results = list(pool.map(fetch_zip, zip_files))

    downloaded = sum(1 for _, s in results if s == "downloaded")
    cached = sum(1 for _, s in results if s == "cached")
    print(f"Done! {len(results)} zip archives ready in {archives_dir} (downloaded={downloaded}, cached={cached}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
