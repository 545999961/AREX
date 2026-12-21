"""Pure-stdlib score and replay identity checks for LABBench2 evaluation."""
import hashlib
import json
import math
from pathlib import Path

ERROR_PREFIX = 'Evaluation failed:'


def valid_score(case):
    scores = case.get('scores')
    score = scores.get('HybridEvaluator') if isinstance(scores, dict) else None
    if not isinstance(score, dict):
        return False
    value = score.get('value')
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and 0 <= value <= 1
            and not str(score.get('reason') or '').startswith(ERROR_PREFIX))


def case_input_sha256(case, tag, mode):
    fields = [tag, mode, str(case.get('id') or ''),
              str(case.get('question') or ''), str(case.get('expected_output') or ''),
              str(case.get('llm_answer') or '')]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def legacy_truncated(text, limit):
    return len(text) == limit and text.endswith('...')


def audit_results(root, expected):
    """Expected is the exact set of (tag/mode, id), not a claimed report count."""
    root = Path(root)
    seen = set()
    duplicates = []
    unexpected = []
    malformed = []
    completed = task_failures = scorer_failures = correct = 0
    for p in sorted((root / 'reports').glob('*/*/report.json')):
        combo = '/'.join(p.relative_to(root / 'reports').parts[:2])
        report = json.loads(p.read_text(encoding='utf-8'))
        cases = report.get('cases', [])
        failures = report.get('failures', [])
        if not isinstance(cases, list) or not isinstance(failures, list):
            malformed.append(str(p))
            continue
        for kind, rows in [('cases', cases), ('failures', failures)]:
            for case in rows:
                if not isinstance(case, dict) or not case.get('id'):
                    malformed.append(str(p))
                    continue
                key = (combo, str(case['id']))
                if key in seen:
                    duplicates.append(key)
                    continue
                seen.add(key)
                if key not in expected:
                    unexpected.append(key)
                    continue
                if kind == 'failures':
                    task_failures += 1
                else:
                    completed += 1
                    if not valid_score(case):
                        scorer_failures += 1
                    elif case['scores']['HybridEvaluator']['value'] == 1:
                        correct += 1
    missing = expected - seen
    valid_scored = completed - scorer_failures
    complete = bool(expected) and not (missing or duplicates or unexpected or malformed or task_failures or scorer_failures)
    return {
        'planned_cases': len(expected),
        'unique_seen': len(seen & expected),
        'completed_answers': completed,
        'task_failures': task_failures,
        'scorer_failures': scorer_failures,
        'valid_scored': valid_scored,
        'correct': correct,
        'missing_cases': len(missing),
        'missing_keys': sorted(missing),
        'duplicate_keys': duplicates,
        'unexpected_keys': unexpected,
        'malformed_reports': malformed,
        'accuracy_valid_scored': (correct / valid_scored) if valid_scored else None,
        'accuracy_lower_bound': (correct / len(expected)) if expected else None,
        'final_accuracy': (correct / len(expected)) if complete else None,
        'is_complete': complete,
    }


def ensure_output_path(path):
    return Path(path).expanduser().resolve()


# Backwards-compatible alias
ensure_usage = ensure_output_path
