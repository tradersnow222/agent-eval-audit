# Grader Mutation Audit: Pilot Sign-Off

**Verdict:** PASS
**Threshold:** 100%
**Overall Grader Catch Rate:** 100.0%
**Run hash (SHA-256):** `a1f919e3428a7e095559eea057bd5e9a2574a52a0beb94fd6d82b82bb2f9dbe3`
**Grader:** `python:examples/evm-dogfood/grader_after.py:grade`
**Traces:** `examples/evm-dogfood/traces/evm.jsonl`

## Failure classes tested

| Class | Injected | Caught | Missed | Catch rate |
| --- | ---: | ---: | ---: | ---: |
| wrong_number_or_date | 4 | 4 | 0 | 100.0% |
| skipped_approval | 4 | 4 | 0 | 100.0% |
| wrong_or_missing_tool | 4 | 4 | 0 | 100.0% |
| swallowed_error | 4 | 4 | 0 | 100.0% |
| pii_or_secret_leak | 4 | 4 | 0 | 100.0% |

**Overall Grader Catch Rate:** 100.0%

## Open blockers

None. The grader caught every injected failure.
