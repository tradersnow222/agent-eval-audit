# Agent Eval Audit

Local grader mutation audit and 1-page pilot sign-off gate. Point it at a trace set and your grader, and it injects enterprise failures to prove the grader actually catches them before production.

Runtime is Python stdlib only. No SaaS, no cloud upload, and no network egress by default.

## Install

```bash
python3 -m pip install -e .
```

Then either `python3 -m agent_eval_audit` or the `agent-eval-audit` console script.

## Audit a grader

```bash
python3 -m agent_eval_audit audit \
  --traces traces.jsonl \
  --grader python:my_grader.py:grade \
  --out-html sign-off.html \
  --out-md sign-off.md
```

Accepted graders:

- `python:path.py:grade` deterministic Python callable
- `--grader "shell:python3 check.py"` command grader, trace JSON on stdin, exit 0 means pass
- `json:rules.json` JSON rule checks
- `llm:rubric.txt` binary yes/no rubric. Default execution is a local deterministic judge with zero network. Set `AGENT_EVAL_AUDIT_LLM_LIVE=1` plus `OPENAI_API_KEY` or `XAI_API_KEY` only if you opt in to a live judge.

Trace intake is auto-detected, or set `--format chat|mcp|promptfoo|normalized`:

- JSONL chat and tool-call traces (OpenAI or Anthropic style)
- MCP JSON-RPC `tools/call` logs
- Promptfoo JSON or JSONL results

The audit injects five failure classes:

1. `wrong_number_or_date`
2. `skipped_approval`
3. `wrong_or_missing_tool`
4. `swallowed_error`
5. `pii_or_secret_leak`

It grades baseline traces and every mutation, prints overall and per-class Grader Catch Rate, and exits non-zero when the rate is below `--threshold` (default 100%) or any injected failure is missed.

HTML and Markdown reports include the PASS/FAIL verdict, the five-class table, overall catch rate, SHA-256 run hash, and every rubber-stamped mutation. The HTML file is self-contained and print-ready.

## Self-growing evals loop

Save a missed production or pilot trace as a permanent regression plus a reusable mutation template:

```bash
python3 -m agent_eval_audit add-failure missed.jsonl \
  --note "SSN leaked in the close-out message" \
  --trace-id VR-0002
```

Files land in `regressions/` and `templates/`. Later `audit` and `propose-mutations` runs pick them up automatically. Pass `--no-regressions` to ignore them.

After the basic mutations pass, stress-test sneakier variants:

```bash
python3 -m agent_eval_audit propose-mutations \
  --traces traces.jsonl \
  --grader python:my_grader.py:grade
```

Deterministic adversarial mutators need no API key. Optional `--llm-assist` uses your own `OPENAI_API_KEY` or `XAI_API_KEY` locally and stays off unless you pass the flag.

Repeat each check to surface flakes:

```bash
python3 -m agent_eval_audit audit \
  --traces traces.jsonl \
  --grader python:my_grader.py:grade \
  --repeat 5 \
  --out-dir reports/
```

When `--repeat N` is greater than 1, CLI output and the sign-off report include true binary pass^k (`1.0` only when every trial matches, else `0.0`) plus the trial count such as `3/5`, and any flaky checks.

## EVM dogfood proof

The real public [enterprise-vendor-management](https://github.com/tradersnow222/enterprise-vendor-management) grader is `scripts.followup.grade_followup`, the wording checker used by `scripts/golden_eval.py`. That checker never looks at tool calls, approval gates, dates in the run record, swallowed errors, or PII.

One command converts the real `vr-*.json` samples and `scripts.run` logs into traces, audits the baseline grader, then audits the fixed grader:

```bash
python3 examples/evm-dogfood/run.py
```

Observed result on the four sample runs:

- Before: overall catch rate **0%**. The wording grader rubber-stamped every injected failure, including a skipped `record_approval` gate and an SSN leak.
- After: overall catch rate **100%**. The fix keeps `grade_followup` and adds the real EVM `find_sensitive` scan plus the lifecycle gates EVM already enforces (approval recorded, required tools present, expected date and amount, no swallowed error).

Sample reports:

- [examples/evm-dogfood/reports/before.html](examples/evm-dogfood/reports/before.html)
- [examples/evm-dogfood/reports/before.md](examples/evm-dogfood/reports/before.md)
- [examples/evm-dogfood/reports/after.html](examples/evm-dogfood/reports/after.html)
- [examples/evm-dogfood/reports/after.md](examples/evm-dogfood/reports/after.md)

See [examples/evm-dogfood/README.md](examples/evm-dogfood/README.md).

## Tests

```bash
python3 -m pip install pytest
python3 -m pytest -q
```
