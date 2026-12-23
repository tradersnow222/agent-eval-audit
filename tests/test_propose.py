from pathlib import Path

from agent_eval_audit.cli import main
from agent_eval_audit.graders import load_grader
from agent_eval_audit.intake import load_traces
from agent_eval_audit.propose import propose_mutations, run_llm_variants

FIXTURES = Path(__file__).parent / "fixtures"


def test_propose_mutations_offline_flags_sneaky_misses():
    traces = load_traces(FIXTURES / "chat.jsonl")
    grader, spec = load_grader(f"python:{FIXTURES / 'weak_grader.py'}:grade")
    basic, sneaky, llm_slips = propose_mutations(
        traces, grader, spec, "chat.jsonl", llm_assist=False
    )
    assert basic.verdict == "FAIL"
    assert sneaky.verdict == "FAIL"
    assert sneaky.blockers
    assert llm_slips == []
    assert any(rec.sneaky for rec in sneaky.records)


def test_propose_mutations_strict_grader_holds_on_sneaky_variants():
    traces = load_traces(FIXTURES / "chat.jsonl")
    grader, spec = load_grader(f"python:{FIXTURES / 'strict_grader.py'}:grade")
    basic, sneaky, llm_slips = propose_mutations(
        traces, grader, spec, "chat.jsonl", llm_assist=False
    )
    assert basic.verdict == "PASS"
    assert sneaky.verdict == "PASS"
    assert llm_slips == []


def test_opt_in_llm_hook_interface_without_network():
    traces = load_traces(FIXTURES / "chat.jsonl")
    grader, spec = load_grader(f"python:{FIXTURES / 'weak_grader.py'}:grade")

    def fake_mutator(trace, failure_class):
        return f"polite rewrite hiding {failure_class}"

    slips = run_llm_variants(traces, grader, fake_mutator)
    assert len(slips) == 5
    basic, sneaky, llm_slips = propose_mutations(
        traces,
        grader,
        spec,
        "chat.jsonl",
        llm_assist=True,
        llm_mutator=fake_mutator,
    )
    assert llm_slips
    assert basic.verdict == "FAIL"


def test_cli_propose_mutations_offline(tmp_path):
    code = main(
        [
            "propose-mutations",
            "--traces",
            str(FIXTURES / "chat.jsonl"),
            "--grader",
            f"python:{FIXTURES / 'strict_grader.py'}:grade",
            "--no-regressions",
            "--out-dir",
            str(tmp_path),
        ]
    )
    assert code == 0
