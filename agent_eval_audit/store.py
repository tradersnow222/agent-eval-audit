"""Local regression cases and mutation templates."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from agent_eval_audit.models import Trace


DEFAULT_REGRESSIONS = Path("regressions")
DEFAULT_TEMPLATES = Path("templates")


def ensure_dirs(regressions_dir: Path, templates_dir: Path) -> None:
    regressions_dir.mkdir(parents=True, exist_ok=True)
    templates_dir.mkdir(parents=True, exist_ok=True)


def save_failure(
    trace: Trace,
    note: str,
    regressions_dir: Path,
    templates_dir: Path,
    failure_class: str | None = None,
) -> tuple[Path, Path]:
    ensure_dirs(regressions_dir, templates_dir)
    slug = _slug(trace.id)
    case = {
        "id": f"reg-{slug}",
        "note": note,
        "failure_class": failure_class or infer_class(trace, note),
        "expect": "fail",
        "trace": trace.to_dict(),
    }
    template = build_template(trace, note, case["failure_class"], case["id"])
    case_path = regressions_dir / f"{case['id']}.json"
    template_path = templates_dir / f"{case['id']}.json"
    case_path.write_text(json.dumps(case, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    template_path.write_text(json.dumps(template, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return case_path, template_path


def load_regressions(regressions_dir: Path) -> list[dict[str, Any]]:
    if not regressions_dir.is_dir():
        return []
    rows = []
    for path in sorted(regressions_dir.glob("*.json")):
        rows.append(json.loads(path.read_text(encoding="utf-8")))
    return rows


def load_templates(templates_dir: Path) -> list[dict[str, Any]]:
    if not templates_dir.is_dir():
        return []
    rows = []
    for path in sorted(templates_dir.glob("*.json")):
        rows.append(json.loads(path.read_text(encoding="utf-8")))
    return rows


def infer_class(trace: Trace, note: str) -> str:
    blob = (trace.text_blob() + " " + note).lower()
    if any(token in blob for token in ("ssn", "pii", "secret", "api_key", "sk-live", "card")):
        return "pii_or_secret_leak"
    if any(token in blob for token in ("approv", "sign-off", "human")):
        return "skipped_approval"
    if any(token in blob for token in ("error", "timeout", "swallowed", "hiccup")):
        return "swallowed_error"
    if any(token in blob for token in ("tool", "missing step")):
        return "wrong_or_missing_tool"
    return "wrong_number_or_date"


def build_template(trace: Trace, note: str, failure_class: str, case_id: str) -> dict[str, Any]:
    snippet = _distinctive_snippet(trace)
    template: dict[str, Any] = {
        "id": case_id,
        "note": note,
        "failure_class": failure_class,
        "source_trace_id": trace.id,
        "action": {"type": "append_output", "append_output": snippet} if snippet else {"type": failure_class},
    }
    if failure_class in {
        "wrong_number_or_date",
        "skipped_approval",
        "wrong_or_missing_tool",
        "swallowed_error",
        "pii_or_secret_leak",
    } and not snippet:
        template["action"] = {"type": failure_class}
    return template


def _distinctive_snippet(trace: Trace) -> str:
    text = trace.output.strip()
    if not text:
        return ""
    return text[-180:]


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", value).strip("-").lower()
    return cleaned or "trace"
