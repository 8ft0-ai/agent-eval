# Fork and run Agent Eval

This public repository includes the 11 agent adapters, eight frozen agent-visible
tasks, five fixed NVIDIA inference profiles, and an independently runnable public
visible-test grader. Neither agent-runner nor opencode-eval is required to run a cell.

## One-cell GitHub Actions evaluation

1. Fork this repository and enable GitHub Actions.
2. Configure a repository Actions secret named NVIDIA_API_KEY with your own authorised free NVIDIA key.
3. Select Actions > Standalone public evaluation > Run workflow.
4. Choose the agent, model and task. Inspect the candidate and public-grade artifacts.

The candidate runs with a read-only repository token, and the grading container
has no network, capabilities or credentials. Do not configure paid fallback.

## Regrade locally

Install Python 3.13 and Docker, then run:

    python3 scripts/grading/public_grade.py \
      --task feature.minimal_report_format_001 \
      --patch /path/to/result.patch

The patch is validated and applied inside a networkless, unprivileged Docker
container; candidate code never executes in the host grader process.

## Public protocol versus historical private grades

public_visible_v1 measures passing tests from the published visible test suite.
Its score is the percentage of visible tests passed; it does NOT implement the
historical private 90-point rubric and cannot be pooled with those results.
There are no hidden tests or reference solutions in this repository. A public
model may overfit published tests, so use this as reproducible regression
evidence, not as a blind leaderboard.

Historical results and source revisions are retained separately.
\n## Selective benchmark runs\n\nUse Actions > Master benchmark controller with comma-separated agents, models\nand task IDs and selected repetitions. The controller runs up to 8 missing\ncells by default (up to 32 selectable), commits one JSON receipt per attempt\nand generates reports/matrix.md and reports/attempts.csv. Repeat the same\nworkflow selection to continue the remaining cells. Source revisions are\nfrozen to the public standalone-public-v1 tag, not changing report commits.\n\nThe master workflow has GitHub actions and contents write permission, but\nnever executes untrusted candidate code. The independently dispatched candidate\nworkflow has only read access and cannot read results-publishing credentials.\n\nFor unattended completion, select auto_continue=true. Each master job processes
a bounded batch and schedules another only while selected cells remain.
Missing credentials, persistent provider throttling and unverified served-model
identities stop the chain. Use a new configuration ID to distinguish a changed
provider environment while preserving earlier failed receipts.
