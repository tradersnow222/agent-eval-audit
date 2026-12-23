import json
from pathlib import Path

from grader_audit.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_cli_audit_pass(tmp_path):
    html = tmp_path / "sign-off.html"
    md = tmp_path / "sign-off.md"
    code = main(
        [
            "audit",
            "--traces",
            str(FIXTURES / "chat.jsonl"),
            "--grader",
            f"python:{FIXTURES / 'strict_grader.py'}:grade",
            "--out-html",
            str(html),
            "--out-md",
            str(md),
            "--no-regressions",
        ]
    )
    assert code == 0
    assert html.is_file()
    assert md.is_file()
    text = html.read_text(encoding="utf-8")
    assert "Pilot Sign-Off" in text or "Grader Mutation Audit" in text
    assert "<script" not in text.lower()


def test_cli_audit_fail_exit_code(tmp_path):
    code = main(
        [
            "audit",
            "--traces",
            str(FIXTURES / "chat.jsonl"),
            "--grader",
            f"python:{FIXTURES / 'weak_grader.py'}:grade",
            "--out-dir",
            str(tmp_path),
            "--no-regressions",
        ]
    )
    assert code == 1
    report = (tmp_path / "sign-off.md").read_text(encoding="utf-8")
    assert "FAIL" in report
    assert "pii_or_secret_leak" in report


def test_cli_help():
    try:
        main(["--help"])
    except SystemExit as exit_info:
        assert exit_info.code == 0
