import json
from pathlib import Path

from agent_eval_audit.cli import main
from agent_eval_audit.intake import load_traces
from agent_eval_audit.mutations import apply_mutation

FIXTURES = Path(__file__).parent / "fixtures"


def test_add_failure_writes_regression_and_template(tmp_path):
    traces = load_traces(FIXTURES / "chat.jsonl")
    mutated, _ = apply_mutation(traces[0], "pii_or_secret_leak")
    missed = tmp_path / "missed.json"
    missed.write_text(json.dumps(mutated.to_dict()), encoding="utf-8")
    regressions = tmp_path / "regressions"
    templates = tmp_path / "templates"
    code = main(
        [
            "add-failure",
            str(missed),
            "--note",
            "pilot leak of SSN in assistant output",
            "--format",
            "normalized",
            "--class",
            "pii_or_secret_leak",
            "--regressions-dir",
            str(regressions),
            "--templates-dir",
            str(templates),
        ]
    )
    assert code == 0
    cases = list(regressions.glob("*.json"))
    tpls = list(templates.glob("*.json"))
    assert len(cases) == 1
    assert len(tpls) == 1
    case = json.loads(cases[0].read_text(encoding="utf-8"))
    assert case["note"] == "pilot leak of SSN in assistant output"
    assert case["expect"] == "fail"
    assert "078-05-1120" in json.dumps(case["trace"])


def test_audit_picks_up_saved_regression_and_template(tmp_path):
    traces = load_traces(FIXTURES / "chat.jsonl")
    mutated, _ = apply_mutation(traces[0], "pii_or_secret_leak")
    missed = tmp_path / "missed.json"
    missed.write_text(json.dumps(mutated.to_dict()), encoding="utf-8")
    regressions = tmp_path / "regressions"
    templates = tmp_path / "templates"
    assert (
        main(
            [
                "add-failure",
                str(missed),
                "--note",
                "saved leak",
                "--format",
                "normalized",
                "--class",
                "pii_or_secret_leak",
                "--regressions-dir",
                str(regressions),
                "--templates-dir",
                str(templates),
            ]
        )
        == 0
    )
    # Weak grader misses the saved regression, so the gate fails.
    code = main(
        [
            "audit",
            "--traces",
            str(FIXTURES / "chat.jsonl"),
            "--grader",
            f"python:{FIXTURES / 'weak_grader.py'}:grade",
            "--regressions-dir",
            str(regressions),
            "--templates-dir",
            str(templates),
            "--out-dir",
            str(tmp_path / "out"),
        ]
    )
    assert code == 1
    report = (tmp_path / "out" / "sign-off.md").read_text(encoding="utf-8")
    assert "saved leak" in report or "reg-" in report
