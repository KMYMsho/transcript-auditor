# Security & Privacy Policy

## Local-Only Execution

- `transcript-auditor` runs **100% locally** using only the Python standard library. It makes zero outbound network calls and never sends transcripts to any third-party API.
- The `G4` privacy-hygiene gate actively flags unredacted email addresses, US phone numbers, and Social Security Numbers in transcripts, returning exit code `2` so CI pipelines can block accidental PII leaks before storage or LLM grading.
- All sample transcripts under `examples/` are synthetic and anonymized.

## Limitations of Deterministic Safety Gates

- Regex-based safety gates (`G1`–`G5`) are designed as fast, auditable, zero-latency CI guardrails—not a replacement for qualified clinical oversight, legal counsel, or semantic human review.

## Reporting Issues

To report a security bug or false-negative bypass in a safety gate, please open a GitHub Security Advisory or Issue on this repository.
