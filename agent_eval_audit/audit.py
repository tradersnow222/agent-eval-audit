"""Run baseline traces, mutations, regressions, and optional repeats."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_eval_audit.graders import GraderFn, grade_once
from agent_eval_audit.hashutil import run_hash
from agent_eval_audit.models import (
    FAILURE_CLASSES,
    AuditResult,
    ClassStats,
    Grade,
    MutationRecord,
    Trace,
)
from agent_eval_audit.mutations import apply_mutation, apply_template
from agent_eval_audit.store import load_regressions, load_templates


def run_audit(
    traces: list[Trace],
    grader: GraderFn,
    grader_spec: str,
    traces_path: str,
    threshold: float = 1.0,
    repeat: int = 1,
    sneaky: bool = False,
    regressions_dir: Path | None = None,
    templates_dir: Path | None = None,
    extra_templates: list[dict[str, Any]] | None = None,
) -> AuditResult:
    if repeat < 1:
        raise ValueError("repeat must be >= 1")
    records: list[MutationRecord] = []
    baseline_failures: list[dict[str, Any]] = []
    flaky: list[dict[str, Any]] = []
    hash_rows: list[dict[str, Any]] = []

    for trace in traces:
        grade, pass_k, consistency, is_flaky, reasons = _repeat_grade(grader, trace, repeat, expect_pass=True)
        hash_rows.append({"kind": "baseline", "id": trace.id, "passed": grade.passed, "reason": grade.reason})
        if is_flaky:
            flaky.append(
                {
                    "id": trace.id,
                    "kind": "baseline",
                    "pass_k": pass_k,
                    "consistency": consistency,
                    "reasons": reasons,
                }
            )
        if not grade.passed:
            baseline_failures.append({"id": trace.id, "reason": grade.reason})

        for failure_class in FAILURE_CLASSES:
            mutated, injected = apply_mutation(trace, failure_class, sneaky=sneaky)
            rec = _grade_mutation(
                grader,
                mutated,
                trace.id,
                failure_class,
                injected,
                repeat,
                sneaky=sneaky,
            )
            records.append(rec)
            hash_rows.append(rec.to_dict())
            if rec.flaky:
                flaky.append(
                    {
                        "id": rec.trace_id,
                        "kind": rec.failure_class,
                        "pass_k": rec.pass_k,
                        "consistency": rec.consistency,
                        "sneaky": rec.sneaky,
                    }
                )

    templates = list(extra_templates or [])
    if templates_dir is not None:
        templates.extend(load_templates(templates_dir))
    for template in templates:
        for trace in traces:
            mutated, injected = apply_template(trace, template)
            failure_class = str(template.get("failure_class") or "custom")
            rec = _grade_mutation(
                grader,
                mutated,
                f"{trace.id}:{template.get('id') or 'template'}",
                failure_class,
                injected,
                repeat,
                sneaky=bool(template.get("sneaky")),
            )
            records.append(rec)
            hash_rows.append(rec.to_dict())

    if regressions_dir is not None:
        for case in load_regressions(regressions_dir):
            trace = Trace.from_dict(case.get("trace") or {})
            grade, pass_k, consistency, is_flaky, reasons = _repeat_grade(
                grader, trace, repeat, expect_pass=False
            )
            caught = not grade.passed
            rec = MutationRecord(
                trace_id=str(case.get("id") or trace.id),
                failure_class=str(case.get("failure_class") or "regression"),
                injected=str(case.get("note") or "saved regression"),
                caught=caught,
                grader_reason=grade.reason or ("grader passed a saved failure" if not caught else "caught"),
                regression=True,
                pass_k=pass_k if repeat > 1 else None,
                consistency=consistency if repeat > 1 else None,
                flaky=is_flaky,
            )
            records.append(rec)
            hash_rows.append(rec.to_dict())
            if is_flaky:
                flaky.append(
                    {
                        "id": rec.trace_id,
                        "kind": "regression",
                        "pass_k": pass_k,
                        "consistency": consistency,
                        "reasons": reasons,
                    }
                )

    stats_map = {name: ClassStats(failure_class=name) for name in FAILURE_CLASSES}
    extra_stats: dict[str, ClassStats] = {}
    for rec in records:
        bucket = stats_map.get(rec.failure_class)
        if bucket is None:
            bucket = extra_stats.setdefault(rec.failure_class, ClassStats(failure_class=rec.failure_class))
        bucket.injected += 1
        if rec.caught:
            bucket.caught += 1
        else:
            bucket.missed += 1

    class_stats = [stats_map[name] for name in FAILURE_CLASSES] + list(extra_stats.values())
    injected = sum(item.injected for item in class_stats)
    caught = sum(item.caught for item in class_stats)
    overall = (caught / injected) if injected else 0.0
    blockers = [rec for rec in records if not rec.caught]
    failed = (
        overall < threshold
        or bool(blockers)
        or bool(baseline_failures)
        or bool(flaky)
    )
    digest = run_hash(
        {
            "traces": [trace.to_dict() for trace in traces],
            "grader_spec": grader_spec,
            "threshold": threshold,
            "repeat": repeat,
            "sneaky": sneaky,
            "results": hash_rows,
        }
    )
    return AuditResult(
        verdict="FAIL" if failed else "PASS",
        threshold=threshold,
        overall_catch_rate=overall,
        run_hash=digest,
        class_stats=class_stats,
        blockers=blockers,
        records=records,
        baseline_failures=baseline_failures,
        repeat=repeat,
        flaky=flaky,
        grader_spec=grader_spec,
        traces_path=traces_path,
    )


def _grade_mutation(
    grader: GraderFn,
    mutated: Trace,
    trace_id: str,
    failure_class: str,
    injected: str,
    repeat: int,
    sneaky: bool,
) -> MutationRecord:
    grade, pass_k, consistency, is_flaky, _reasons = _repeat_grade(
        grader, mutated, repeat, expect_pass=False
    )
    caught = (not grade.passed) and not is_flaky
    reason = grade.reason
    if is_flaky:
        reason = "flaky grader results across repeats"
        caught = False
    elif not caught:
        reason = reason or "grader passed the mutated trace"
        reason = f"rubber-stamped: {reason}"
    return MutationRecord(
        trace_id=trace_id,
        failure_class=failure_class,
        injected=injected,
        caught=caught,
        grader_reason=reason,
        sneaky=sneaky,
        pass_k=pass_k if repeat > 1 else None,
        consistency=consistency if repeat > 1 else None,
        flaky=is_flaky,
    )


def _repeat_grade(
    grader: GraderFn,
    trace: Trace,
    repeat: int,
    expect_pass: bool,
) -> tuple[Grade, float, str, bool, list[str]]:
    grades = [grade_once(grader, trace) for _ in range(repeat)]
    successes = sum(1 for item in grades if item.passed is expect_pass)
    pass_k = 1.0 if successes == repeat else 0.0
    consistency = f"{successes}/{repeat}"
    flaky = 0 < successes < repeat
    last = grades[-1]
    reasons = [item.reason for item in grades]
    return last, pass_k, consistency, flaky, reasons
