# Grader Mutation Audit: Pilot Sign-Off

**Verdict:** PASS
**Threshold:** 100%
**Overall Grader Catch Rate:** 100.0%
**Run hash (SHA-256):** `2c4607dc343aea9cf53f0e397742b6ee59487d3a8ef1aebc390f2709f27ddcb4`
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
