"""One-command EVM dogfood: convert real samples, audit before and after."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
RUNS = HERE / "runs"
SAMPLES_VENDOR = HERE / "vendor" / "samples"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the offline EVM dogfood audit.")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="optionally clone or refresh enterprise-vendor-management; default is offline vendored samples",
    )
    args = parser.parse_args(argv)
    if args.refresh:
        evm_root = _ensure_evm()
        _refresh_runs(evm_root)
    subprocess.check_call([sys.executable, str(HERE / "convert.py")], cwd=REPO)
    traces = Path("examples/evm-dogfood/traces/evm.jsonl")
    reports = HERE / "reports"
    reports.mkdir(parents=True, exist_ok=True)

    before = _audit(
        traces,
        Path("examples/evm-dogfood/grader_before.py"),
        Path("examples/evm-dogfood/reports/before.html"),
        Path("examples/evm-dogfood/reports/before.md"),
    )
    after = _audit(
        traces,
        Path("examples/evm-dogfood/grader_after.py"),
        Path("examples/evm-dogfood/reports/after.html"),
        Path("examples/evm-dogfood/reports/after.md"),
    )
    print(f"before exit {before}")
    print(f"after exit {after}")
    return 0 if after == 0 else 1


def _audit(traces: Path, grader: Path, html: Path, md: Path) -> int:
    cmd = [
        sys.executable,
        "-m",
        "agent_eval_audit",
        "audit",
        "--traces",
        str(traces),
        "--format",
        "chat",
        "--grader",
        f"python:{grader}:grade",
        "--out-html",
        str(html),
        "--out-md",
        str(md),
        "--no-regressions",
        "--threshold",
        "1.0",
    ]
    print(" ".join(cmd))
    result = subprocess.run(cmd, cwd=REPO)
    return result.returncode


def _ensure_evm() -> Path | None:
    env = os.environ.get("EVM_ROOT")
    if env and Path(env).is_dir():
        return Path(env)
    cached = HERE / ".evm"
    if cached.is_dir():
        return cached
    try:
        subprocess.check_call(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "https://github.com/tradersnow222/enterprise-vendor-management.git",
                str(cached),
            ]
        )
        return cached
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("EVM clone unavailable; using vendored samples and committed run logs")
        return None


def _refresh_runs(evm_root: Path | None) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    if evm_root is None:
        return
    for short in ("figma", "zendesk", "asana", "otter"):
        result = subprocess.run(
            [sys.executable, "-m", "scripts.run", short],
            cwd=evm_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            (RUNS / f"{short}.txt").write_text(result.stdout, encoding="utf-8")
    src_samples = evm_root / "data" / "samples"
    if src_samples.is_dir():
        SAMPLES_VENDOR.mkdir(parents=True, exist_ok=True)
        for name in (
            "vr-0001-zendesk.json",
            "vr-0002-figma.json",
            "vr-0003-asana.json",
            "vr-0004-otter.json",
            "golden-cases.json",
        ):
            src = src_samples / name
            if src.is_file():
                text = src.read_text(encoding="utf-8").replace("\u2014", "-").replace("\u2013", "-")
                (SAMPLES_VENDOR / name).write_text(text, encoding="utf-8")
        followup = evm_root / "scripts" / "followup.py"
        sensitive = evm_root / "scripts" / "sensitive.py"
        if sensitive.is_file():
            shutil.copy(sensitive, HERE / "vendor" / "sensitive.py")
        if followup.is_file():
            _refresh_followup(followup)


def _refresh_followup(path: Path) -> None:
    src = path.read_text(encoding="utf-8")
    start = src.index("DATE_WORDS")
    end = src.index("def usage_error")
    header = (
        '"""Vendored from tradersnow222/enterprise-vendor-management scripts/followup.py.\n\n'
        "Only the real wording grader is copied. Do not rewrite the rules.\n"
        '"""\n'
        "import re\n\n"
    )
    (HERE / "vendor" / "followup_grade.py").write_text(header + src[start:end], encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
