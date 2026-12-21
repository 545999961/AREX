"""Preserve per-response generated sequence files before sandbox cleanup.

No model calls, no gold data, no shared last-response state. Inputs win name
collisions, matching the harness's existing input/output merge convention.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import uuid

ALLOWED_SUFFIXES = {'.fa', '.fas', '.fna', '.fasta', '.gb', '.gbk', '.genbank', '.txt'}
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024


def preserve_outputs(session, attachments, trace_dir, prompt_sha256, answer_sha256):
    if trace_dir is None:
        return None
    work = session.chroot_sandbox / 'work' if session.chroot_sandbox is not None else session.work
    selected = []
    rejected = []
    total = 0
    for p in sorted(work.iterdir()):
        if p.is_symlink():
            rejected.append({'name': p.name, 'reason': 'symlink_not_exported'})
            continue
        if p.name == 'question_context.txt':
            continue
        if not p.is_file() or p.suffix.lower() not in ALLOWED_SUFFIXES:
            continue
        open_flags = os.O_RDONLY
        for flag_name in ('O_NOFOLLOW', 'O_NONBLOCK'):
            open_flags |= getattr(os, flag_name, 0)
        fd = os.open(p, open_flags)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise RuntimeError('generated output must be a regular file')
            content = stream.read(MAX_FILE_BYTES + 1)
        size = len(content)
        if size > MAX_FILE_BYTES or total + size > MAX_TOTAL_BYTES or len(selected) >= 128:
            raise RuntimeError('generated output export size/count limit exceeded')
        total += size
        selected.append((p.name, content))
    if not selected:
        return None
    root = Path(trace_dir).expanduser().resolve().parent / 'generated_outputs'
    directory = root / (prompt_sha256[:20] + '_' + uuid.uuid4().hex)
    directory.mkdir(parents=True, exist_ok=False)
    generated = []
    for name, content in selected:
        target = directory / name
        target.write_bytes(content)
        generated.append({
            'name': name,
            'bytes': target.stat().st_size,
            'sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
            'input_name_collision': name in attachments,
        })
    for name, source in attachments.items():
        if Path(name).name != name:
            raise RuntimeError('attachment must have a base name')
        shutil.copy2(source, directory / name)
    result = {
        'schema_version': 'lb2_generated_outputs_v1',
        'directory': str(directory),
        'prompt_sha256': prompt_sha256,
        'answer_sha256': answer_sha256,
        'generated_files': generated,
        'input_files_copied': sorted(attachments),
        'rejected_entries': rejected,
        'model_answer_changed': False,
        'collision_policy': 'original input files take precedence',
    }
    result['effective_files'] = [
        {
            'name': p.name,
            'bytes': p.stat().st_size,
            'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
        }
        for p in sorted(directory.iterdir()) if p.is_file()
    ]
    (directory / 'OUTPUT_ARTIFACT_MANIFEST.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    return result
