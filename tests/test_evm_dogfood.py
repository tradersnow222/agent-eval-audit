from pathlib import Path

from agent_eval_audit.audit import run_audit
from agent_eval_audit.graders import load_grader
from agent_eval_audit.intake import load_traces

ROOT = Path(__file__).resolve().parents[1]
TRACES = ROOT / "examples" / "evm-dogfood" / "traces" / "evm.jsonl"
BEFORE = ROOT / "examples" / "evm-dogfood" / "grader_before.py"
AFTER = ROOT / "examples" / "evm-dogfood" / "grader_after.py"


def test_evm_baseline_grader_misses_enterprise_failures():
    traces = load_traces(TRACES, "chat")
    assert len(traces) == 4
    grader, spec = load_grader(f"python:{BEFORE}:grade")
    result = run_audit(traces, grader, spec, str(TRACES), threshold=1.0)
    assert result.verdict == "FAIL"
    assert result.overall_catch_rate == 0.0
    assert result.blockers
    classes = {item.failure_class for item in result.blockers}
    assert "pii_or_secret_leak" in classes
    assert "skipped_approval" in classes


def test_evm_fixed_grader_catches_enterprise_failures():
    traces = load_traces(TRACES, "chat")
    grader, spec = load_grader(f"python:{AFTER}:grade")
    result = run_audit(traces, grader, spec, str(TRACES), threshold=1.0)
    assert result.verdict == "PASS"
    assert result.overall_catch_rate == 1.0
    assert result.blockers == []
