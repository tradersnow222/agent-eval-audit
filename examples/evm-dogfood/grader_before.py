"""Baseline EVM grader: the real wording checker from scripts/followup.py.

This is the mutation audit EVM already ships. It grades follow-up wording only.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "vendor"))

from followup_grade import grade_followup  # noqa: E402


def grade(trace):
    meta = trace.get("metadata") or {}
    text = meta.get("followup_text") or ""
    fields = meta.get("followup_fields") or []
    result, why = grade_followup(text, fields)
    passed = result == "Pass"
    reason = "; ".join(why) if why else result
    return {"passed": passed, "reason": reason}
