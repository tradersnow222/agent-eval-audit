from pathlib import Path

from agent_eval_audit.audit import run_audit
from agent_eval_audit.graders import load_grader
from agent_eval_audit.intake import load_traces
from agent_eval_audit.report import render_html, render_markdown

FIXTURES = Path(__file__).parent / "fixtures"


def test_strict_python_grader_catches_all_classes():
    traces = load_traces(FIXTURES / "chat.jsonl")
    grader, spec = load_grader(f"python:{FIXTURES / 'strict_grader.py'}:grade")
    result = run_audit(traces, grader, spec, str(FIXTURES / "chat.jsonl"), threshold=1.0)
    assert result.verdict == "PASS"
    assert result.overall_catch_rate == 1.0
    assert result.blockers == []
    assert len(result.run_hash) == 64
    html = render_html(result)
    md = render_markdown(result)
    assert "PASS" in html
    assert "Overall Grader Catch Rate" in html
    assert result.run_hash in html
    assert "cdn" not in html.lower()
    assert "http://" not in html
    assert "https://" not in html
    assert "wrong_number_or_date" in md
    assert result.run_hash in md


def test_weak_grader_fails_loudly_and_lists_misses():
    traces = load_traces(FIXTURES / "chat.jsonl")
    grader, spec = load_grader(f"python:{FIXTURES / 'weak_grader.py'}:grade")
    result = run_audit(traces, grader, spec, "chat.jsonl", threshold=1.0)
    assert result.verdict == "FAIL"
    assert result.overall_catch_rate == 0.0
    assert len(result.blockers) == 5
    md = render_markdown(result)
    assert "Open blockers" in md
    assert "rubber-stamped" in md


def test_json_shell_and_local_llm_graders_load():
    traces = load_traces(FIXTURES / "chat.jsonl")
    json_grader, json_spec = load_grader(f"json:{FIXTURES / 'rules.json'}")
    json_result = run_audit(traces, json_grader, json_spec, "chat.jsonl")
    assert json_result.verdict == "PASS"

    shell_grader, shell_spec = load_grader(f"shell:python3 {FIXTURES / 'shell_grader.sh'}")
    shell_result = run_audit(traces, shell_grader, shell_spec, "chat.jsonl")
    assert shell_result.verdict == "PASS"

    llm_grader, llm_spec = load_grader(f"llm:{FIXTURES / 'rubric.txt'}")
    llm_result = run_audit(traces, llm_grader, llm_spec, "chat.jsonl")
    assert llm_result.verdict == "PASS"


def test_run_hash_is_deterministic():
    traces = load_traces(FIXTURES / "chat.jsonl")
    grader, spec = load_grader(f"python:{FIXTURES / 'strict_grader.py'}:grade")
    first = run_audit(traces, grader, spec, "chat.jsonl")
    second = run_audit(traces, grader, spec, "chat.jsonl")
    assert first.run_hash == second.run_hash
