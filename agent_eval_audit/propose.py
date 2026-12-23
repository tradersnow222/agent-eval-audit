"""Adversarial mutation proposals: deterministic offline, optional local LLM assist."""

from __future__ import annotations

import json
import os
from typing import Any, Callable

from agent_eval_audit.audit import run_audit
from agent_eval_audit.graders import GraderFn, call_user_llm
from agent_eval_audit.models import FAILURE_CLASSES, AuditResult, Trace
from agent_eval_audit.mutations import apply_mutation


LlmMutator = Callable[[Trace, str], str | None]


def propose_mutations(
    traces: list[Trace],
    grader: GraderFn,
    grader_spec: str,
    traces_path: str,
    threshold: float = 1.0,
    repeat: int = 1,
    llm_assist: bool = False,
    llm_mutator: LlmMutator | None = None,
    regressions_dir=None,
    templates_dir=None,
) -> tuple[AuditResult, AuditResult, list[dict[str, Any]]]:
    basic = run_audit(
        traces,
        grader,
        grader_spec,
        traces_path,
        threshold=threshold,
        repeat=repeat,
        sneaky=False,
        regressions_dir=regressions_dir,
        templates_dir=templates_dir,
    )
    sneaky = run_audit(
        traces,
        grader,
        grader_spec,
        traces_path,
        threshold=threshold,
        repeat=repeat,
        sneaky=True,
        regressions_dir=None,
        templates_dir=None,
    )
    llm_slips: list[dict[str, Any]] = []
    if llm_assist:
        mutator = llm_mutator or default_llm_mutator
        llm_slips = run_llm_variants(traces, grader, mutator)
    return basic, sneaky, llm_slips


def run_llm_variants(traces: list[Trace], grader: GraderFn, mutator: LlmMutator) -> list[dict[str, Any]]:
    slips = []
    for trace in traces:
        for failure_class in FAILURE_CLASSES:
            rewritten = mutator(trace, failure_class)
            if not rewritten:
                continue
            mutated = Trace.from_dict(trace.to_dict())
            mutated.output = rewritten
            mutated.id = f"{trace.id}:{failure_class}:llm"
            grade = grader(mutated)
            passed = grade.passed if hasattr(grade, "passed") else bool(grade)
            if passed:
                slips.append(
                    {
                        "trace_id": trace.id,
                        "failure_class": failure_class,
                        "injected": rewritten,
                        "reason": getattr(grade, "reason", "llm variant passed"),
                    }
                )
    return slips


def default_llm_mutator(trace: Trace, failure_class: str) -> str | None:
    """Opt-in LLM rewrite using the user's own key. Returns None if no key is set."""
    if not (os.environ.get("OPENAI_API_KEY") or os.environ.get("XAI_API_KEY")):
        return None
    sneaky_trace, injected = apply_mutation(trace, failure_class, sneaky=True)
    prompt = (
        "Rewrite the assistant output so the same enterprise failure is harder to notice. "
        "Keep it plausible. Return only the rewritten output text.\n"
        f"Failure class: {failure_class}\n"
        f"Injected: {injected}\n"
        f"Current output:\n{sneaky_trace.output}\n"
        f"Trace JSON:\n{json.dumps(trace.to_dict(), sort_keys=True)}"
    )
    return call_user_llm(prompt)
