# Agent Eval — repository instructions

This is the authoritative root agent entry point for `8ft0-ai/agent-eval`, a public, independently forkable engineering benchmark for AI coding agents and language models.

## Governing context

- [README.md](README.md) defines the benchmark purpose, components, scientific integrity and security boundaries.
- [docs/STANDALONE.md](docs/STANDALONE.md) documents standalone operation, independent grading, telemetry and resumable execution.
- [Issue #5](https://github.com/8ft0-ai/agent-eval/issues/5) governs the original standalone benchmark; [issue #94](https://github.com/8ft0-ai/agent-eval/issues/94) governs the separate Phase 2 design and acceptance. Read the applicable issue before work. Preserve #5 and its historical evidence when progressing #94.
- [Archived original specification](docs/legacy-issue110.md) is historical context, not current operational authority.

## Working within this repository

- Work against the applicable governing issue and exact source revision. Keep changes focused, preserve frozen task inputs, runner and grader revisions, historical receipts and cohort distinctions; version prospective scientific changes rather than rewriting evidence.
- Retain source-only collection, candidate/grader isolation, independent grading, requested/served model identity, explicit failures and missingness, deterministic resumable dispatch and no duplicate scored attempts. Do not equate public visible-test scores with historical private grades or reported tokens with billed cost.
- For owning-repository evaluations, use authorised free routes only, no paid fallback, and respect the applicable execution gates and resource limits. Phase 2 design work is not authority for live scored execution; obtain the owner authorisation specified in #94. Do not expose credentials, hidden tests or reference patches to candidates.
- Use [standalone-eval.yml](.github/workflows/standalone-eval.yml) and [matrix-controller.yml](.github/workflows/matrix-controller.yml) as the existing execution entry points, subject to their gates and the applicable cohort-specific workflows. Documentation or a workflow's availability is not execution authorisation.
- Validate offline using [check.yml](.github/workflows/check.yml) (`python3 -m unittest discover -s tests -p 'test_*.py'`) and relevant synthetic fixtures; use fresh independent review for material scientific changes as required by #94. Preserve forkability and existing security boundaries.

This entry point indexes existing authority; it does not modify benchmark methodology, grant execution or merge authority, or make Switchboard or another repository a runtime dependency.
