from pathlib import Path

import pytest

from agent_eval_audit.audit import run_audit
from agent_eval_audit.graders import load_grader
from agent_eval_audit.intake import load_traces

FIXTURES = Path(__file__).parent / "fixtures"


def test_quoted_shell_specs_strip_outer_quotes_and_run():
    traces = load_traces(FIXTURES / "chat.jsonl")
    command = f"python3 {FIXTURES / 'shell_grader.sh'}"
    for spec in (f"shell:{command}", f"shell:'{command}'", f'shell:"{command}"'):
        grader, loaded = load_grader(spec)
        grade = grader(traces[0])
        assert grade.passed, spec
        result = run_audit(traces, grader, loaded, "chat.jsonl")
        assert result.verdict == "PASS", spec
        assert result.overall_catch_rate == 1.0


def test_missing_shell_command_raises_instead_of_counting_as_caught():
    traces = load_traces(FIXTURES / "chat.jsonl")
    grader, spec = load_grader("shell:'agent-eval-audit-missing-command-xyz'")
    with pytest.raises(RuntimeError, match="command not found|failed to start"):
        grader(traces[0])
    with pytest.raises(RuntimeError, match="command not found|failed to start"):
        run_audit(traces, grader, spec, "chat.jsonl")
