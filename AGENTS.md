# Project instructions

<!-- devkit:codex-workflow:start -->
## Devkit workflow for Codex

Apply this workflow in Codex. Follow the repository's own architecture, coding rules and check commands in every role.

- **Small changes.** Implement the requested change and verify the result with the project's relevant checks.
- **Regular changes.** Establish the scope and acceptance criteria, plan, implement, run the checks, then review the diff against the requirements and project rules. For a bug fix, start with a regression test that fails for the expected reason, then verify it passes after the fix. Report the reason when the failure can't be tested.
- **High-risk changes.** For architecture, auth, security, money, migrations, concurrency or public contracts, review the failure cases and alternatives before implementation. Get an independent review when subagents are available and authorized. If an implementation and re-review loop stalls twice, bring the remaining decision to the user.
- **Delegation.** When subagents are available and authorized, the main session handles user decisions and coordinates research, planning, implementation, verification and review. Pass each worker the task, project rules, working directory and completion criteria. Use read-only workers for context, planning and review. Give parallel implementers disjoint paths and review their integrated diff.
- **Verification.** Run the repository's required checks on the final diff. Record what ran, what passed and what is still unverified. Address blocking findings and rerun the affected checks after each fix. When work has been committed, make sure verification and review cover the commit you report or publish.
- **Implementation.** Keep changes within the task's scope and fix the cause of a regression. Follow the project's rules on comments and suppressions. By default, put explanations in feature documentation and reserve code comments for required directives. Give a reason for each lint or type suppression.
- **Repository actions.** Push, open a PR, edit the issue tracker or post a message only on explicit user instruction. Check the remote state before acting and before any retry. Use English imperative commit subjects, explain why in the body, stage explicit paths and omit agent attribution. Write agent instructions in English and reply in the user's language.
<!-- devkit:codex-workflow:end -->
