from pathlib import Path

from agent_eval_audit.audit import run_audit
from agent_eval_audit.cli import main
from agent_eval_audit.graders import load_grader
from agent_eval_audit.intake import load_traces
from agent_eval_audit.report import render_html, render_markdown

FIXTURES = Path(__file__).parent / "fixtures"


def test_repeat_detects_flaky_grader():
    traces = load_traces(FIXTURES / "chat.jsonl")
    grader, spec = load_grader(f"python:{FIXTURES / 'flaky_grader.py'}:grade")
    result = run_audit(traces, grader, spec, "chat.jsonl", repeat=3)
    assert result.verdict == "FAIL"
    assert result.flaky
    assert result.repeat == 3
    assert all(rec.pass_k == 0.0 for rec in result.records)
    assert all(rec.consistency and "/" in rec.consistency for rec in result.records)
    html = render_html(result)
    md = render_markdown(result)
    assert "pass^k" in html
    assert "pass^k" in md
    assert "Trials" in html
    assert "Flaky" in html or "flaky" in html.lower()


def test_repeat_stable_grader_reports_full_consistency():
    traces = load_traces(FIXTURES / "chat.jsonl")
    grader, spec = load_grader(f"python:{FIXTURES / 'strict_grader.py'}:grade")
    result = run_audit(traces, grader, spec, "chat.jsonl", repeat=3)
    assert result.verdict == "PASS"
    assert result.flaky == []
    assert all(rec.pass_k == 1.0 for rec in result.records)
    assert all(rec.consistency == "3/3" for rec in result.records)


def test_cli_repeat_flag(tmp_path, capsys):
    code = main(
        [
            "audit",
            "--traces",
            str(FIXTURES / "chat.jsonl"),
            "--grader",
            f"python:{FIXTURES / 'flaky_grader.py'}:grade",
            "--repeat",
            "2",
            "--no-regressions",
            "--out-dir",
            str(tmp_path),
        ]
    )
    assert code == 1
    out = capsys.readouterr().out
    assert "pass^k" in out
    assert "flaky" in out.lower()
