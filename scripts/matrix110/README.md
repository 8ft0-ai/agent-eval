# Standalone benchmark controller

The active, fork-independent controller is standalone.py.

- Discover the fork repository from the authenticated gh CLI (no hardcoded owner).
- Dispatch one public candidate run at a time, pinned to standalone-public-v1.
- Record durable dispatch intent before sending a request; resume without silently
  duplicating ambiguous executions.
- Download the public candidate and visible-grader receipts and verify identity.
- Save an immutable JSON record per experiment and its source-only patch when present.
- Regenerate reports/matrix.md and reports/attempts.csv.
- On GitHub Actions, publish records to the fork using the master controller
  workflow with actions:write and contents:write permissions. The candidate
  workflow itself has only contents:read and never receives a write credential.

Offline selection example:

    python3 scripts/matrix110/standalone.py --agents opencode,mini \
      --models ultra,bolt \
      --tasks feature.minimal_report_format_001 --repeats 3 --dry-run

Authenticated execution example:

    python3 scripts/matrix110/standalone.py --agents opencode,mini \
      --models ultra,bolt --tasks feature.minimal_report_format_001 \
      --max-cells 4 --publish

Use GitHub Actions > Master benchmark controller to run without a local machine.
This benchmark uses the distinct public_visible_v1 scoring protocol; old private
scored receipts remain archived rather than mixed into the public cohort.
