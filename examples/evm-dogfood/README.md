# EVM dogfood

This folder runs Agent Eval Audit against the real Enterprise Vendor Management grader, not a rewrite of it.

Sources inspected from `tradersnow222/enterprise-vendor-management`:

- `scripts/golden_eval.py`
- `scripts/lifecycle_check.py`
- `scripts/followup.py` (`grade_followup`)
- `scripts/sensitive.py` (`find_sensitive`)
- `data/samples/golden-cases.json`
- `data/samples/vr-*.json`

`vendor/followup_grade.py` and `vendor/sensitive.py` are copies of the real EVM functions. `convert.py` turns the four `vr-*.json` samples and captured `scripts.run` logs into chat traces.

## Run

From the repo root:

```bash
python3 examples/evm-dogfood/run.py
```

That command runs offline against the vendored samples, refreshes traces, writes the before and after reports, and exits 0 only when the fixed grader passes the gate. Pass `--refresh` only if you want an optional clone of enterprise-vendor-management.

## Blind spot

Baseline grader: `grader_before.py`, which calls the real `grade_followup` on the follow-up wording EVM already audits.

That grader passed every baseline sample, then rubber-stamped all five injected enterprise failures. Catch rate: **0%**. The genuine miss is that EVM's shipped mutation audit only checks follow-up wording. A skipped approval step on an approved record, a dropped `intake_check`, a swallowed timeout, a shifted start date, or an SSN in the close-out text still grades Pass.

Reports: [reports/before.html](reports/before.html), [reports/before.md](reports/before.md).

## Fix

`grader_after.py` still calls `grade_followup`, then applies the real EVM `find_sensitive` scan and the lifecycle checks EVM already requires: named approval recorded, required tools present, expected start date and amount unchanged, and no swallowed error.

Catch rate after the fix: **100%**.

Reports: [reports/after.html](reports/after.html), [reports/after.md](reports/after.md).
