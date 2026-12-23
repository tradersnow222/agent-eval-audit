"""Command line interface for agent-eval-audit."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from agent_eval_audit.audit import run_audit
from agent_eval_audit.graders import load_grader
from agent_eval_audit.intake import load_traces
from agent_eval_audit.propose import propose_mutations
from agent_eval_audit.report import write_reports
from agent_eval_audit.store import DEFAULT_REGRESSIONS, DEFAULT_TEMPLATES, save_failure


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-eval-audit",
        description="Local grader mutation audit and 1-page pilot sign-off gate.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    audit = sub.add_parser("audit", help="Inject enterprise failures and score the grader")
    _add_common_audit_args(audit)
    audit.add_argument("--sneaky", action="store_true", help="use subtler adversarial mutations")

    propose = sub.add_parser("propose-mutations", help="Run basic mutations, then sneakier variants")
    _add_common_audit_args(propose)
    propose.add_argument(
        "--llm-assist",
        action="store_true",
        help="opt-in LLM adversarial mutator using OPENAI_API_KEY or XAI_API_KEY",
    )

    add = sub.add_parser("add-failure", help="Save a missed trace as a regression and mutation template")
    add.add_argument("trace", help="path to a trace file")
    add.add_argument("--note", required=True, help="short failure note")
    add.add_argument("--trace-id", help="trace id inside a multi-trace file")
    add.add_argument("--format", choices=["chat", "mcp", "promptfoo", "normalized"])
    add.add_argument("--class", dest="failure_class", help="failure class if known")
    add.add_argument("--regressions-dir", default=str(DEFAULT_REGRESSIONS))
    add.add_argument("--templates-dir", default=str(DEFAULT_TEMPLATES))

    args = parser.parse_args(argv)
    if args.command == "audit":
        return _cmd_audit(args, sneaky=args.sneaky)
    if args.command == "propose-mutations":
        return _cmd_propose(args)
    if args.command == "add-failure":
        return _cmd_add_failure(args)
    parser.error("unknown command")
    return 2


def _add_common_audit_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--traces", required=True, help="trace file or directory")
    parser.add_argument("--grader", required=True, help="python:, shell:, json:, or llm: spec")
    parser.add_argument("--format", choices=["chat", "mcp", "promptfoo", "normalized"])
    parser.add_argument("--threshold", type=float, default=1.0)
    parser.add_argument("--repeat", type=int, default=1, help="run each check N times (pass^k)")
    parser.add_argument("--out-html", help="HTML sign-off report path")
    parser.add_argument("--out-md", help="Markdown sign-off report path")
    parser.add_argument("--out-dir", help="directory for sign-off.html and sign-off.md")
    parser.add_argument("--regressions-dir", default=str(DEFAULT_REGRESSIONS))
    parser.add_argument("--templates-dir", default=str(DEFAULT_TEMPLATES))
    parser.add_argument("--no-regressions", action="store_true", help="ignore saved regressions and templates")


def _outputs(args: argparse.Namespace) -> tuple[Path | None, Path | None]:
    html_path = Path(args.out_html) if args.out_html else None
    md_path = Path(args.out_md) if args.out_md else None
    if args.out_dir:
        out_dir = Path(args.out_dir)
        html_path = html_path or (out_dir / "sign-off.html")
        md_path = md_path or (out_dir / "sign-off.md")
    return html_path, md_path


def _cmd_audit(args: argparse.Namespace, sneaky: bool) -> int:
    traces = load_traces(args.traces, args.format)
    grader, spec = load_grader(args.grader)
    regressions = None if args.no_regressions else Path(args.regressions_dir)
    templates = None if args.no_regressions else Path(args.templates_dir)
    result = run_audit(
        traces,
        grader,
        spec,
        args.traces,
        threshold=args.threshold,
        repeat=args.repeat,
        sneaky=sneaky,
        regressions_dir=regressions,
        templates_dir=templates,
    )
    html_path, md_path = _outputs(args)
    write_reports(result, html_path, md_path)
    _print_result(result)
    if html_path:
        print(f"wrote {html_path}")
    if md_path:
        print(f"wrote {md_path}")
    return 0 if result.verdict == "PASS" else 1


def _cmd_propose(args: argparse.Namespace) -> int:
    traces = load_traces(args.traces, args.format)
    grader, spec = load_grader(args.grader)
    regressions = None if args.no_regressions else Path(args.regressions_dir)
    templates = None if args.no_regressions else Path(args.templates_dir)
    basic, sneaky, llm_slips = propose_mutations(
        traces,
        grader,
        spec,
        args.traces,
        threshold=args.threshold,
        repeat=args.repeat,
        llm_assist=args.llm_assist,
        regressions_dir=regressions,
        templates_dir=templates,
    )
    print("basic mutations:")
    _print_result(basic)
    print("sneaky mutations:")
    _print_result(sneaky)
    html_path, md_path = _outputs(args)
    report = sneaky if basic.verdict == "PASS" else basic
    if llm_slips:
        print(f"llm slips: {len(llm_slips)}")
        for slip in llm_slips:
            print(f"  MISS {slip['trace_id']} {slip['failure_class']}: {slip['reason']}")
    write_reports(report, html_path, md_path)
    if html_path:
        print(f"wrote {html_path}")
    if md_path:
        print(f"wrote {md_path}")
    failed = basic.verdict != "PASS" or sneaky.verdict != "PASS" or bool(llm_slips)
    return 1 if failed else 0


def _cmd_add_failure(args: argparse.Namespace) -> int:
    traces = load_traces(args.trace, args.format)
    if not traces:
        print("no traces found", file=sys.stderr)
        return 2
    chosen = traces[0]
    if args.trace_id:
        matches = [item for item in traces if item.id == args.trace_id]
        if not matches:
            print(f"trace id {args.trace_id} not found", file=sys.stderr)
            return 2
        chosen = matches[0]
    elif len(traces) > 1:
        print("multiple traces found; pass --trace-id", file=sys.stderr)
        return 2
    case_path, template_path = save_failure(
        chosen,
        args.note,
        Path(args.regressions_dir),
        Path(args.templates_dir),
        failure_class=args.failure_class,
    )
    print(f"saved regression {case_path}")
    print(f"saved template {template_path}")
    return 0


def _print_result(result) -> None:
    print(f"verdict: {result.verdict}")
    print(f"threshold: {result.threshold:.0%}")
    print(f"overall catch rate: {result.overall_catch_rate:.1%}")
    print(f"run hash: {result.run_hash}")
    for item in result.class_stats:
        print(
            f"  {item.failure_class}: injected {item.injected} caught {item.caught} "
            f"missed {item.missed} rate {item.catch_rate:.1%}"
        )
    if result.repeat > 1:
        print(f"repeat: {result.repeat}")
        if result.flaky:
            print("flaky checks:")
            for row in result.flaky:
                print(
                    f"  {row.get('id')} {row.get('kind')} pass^k {row.get('pass_k')} "
                    f"({row.get('consistency')})"
                )
        else:
            print("flaky checks: none")
        for rec in result.records:
            print(f"  pass^k {rec.trace_id} {rec.failure_class}: {rec.pass_k} ({rec.consistency})")
    if result.baseline_failures:
        print("baseline failures:")
        for row in result.baseline_failures:
            print(f"  {row['id']}: {row['reason']}")
    if result.blockers:
        print("missed mutations:")
        for rec in result.blockers:
            print(f"  {rec.trace_id} {rec.failure_class}: {rec.injected} ({rec.grader_reason})")
    else:
        print("missed mutations: none")


if __name__ == "__main__":
    raise SystemExit(main())
