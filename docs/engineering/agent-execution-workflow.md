# Controlled Autonomous Cursor Execution Workflow

## Purpose

This workflow governs AI-assisted engineering work in the BrooderWatch repository. Cursor may execute an explicitly authorized task autonomously within its scope, but it must stop rather than infer approval, alter a locked decision, or conceal a blocker.

## Permanent constraints

The rules in [`.cursor/rules/brooderwatch-project.mdc`](../../.cursor/rules/brooderwatch-project.mdc) apply to all repository work. In summary:

- Work only on the currently authorized task and do not begin another phase without explicit approval.
- Inspect the repository and worktree before changing files.
- Modify only in-scope files; preserve unrelated user changes.
- Do not install dependencies, run destructive commands, commit, or push without approval.
- Do not silently alter approved architecture or technologies.
- Stop and report architectural conflicts, missing critical requirements, destructive-operation needs, or approval-dependent choices.
- Test implementation changes and report exact commands/results. Do not claim unrun tests passed.
- Never describe unimplemented features as complete.

## Execution sequence

### 1. Establish authorization and boundaries

Identify the named phase, step, deliverables, exclusions, and expected validation from the user request. Treat the requested scope as a boundary, not a suggestion. If the task is not explicitly authorized or a required approval is missing, stop and ask.

### 2. Inspect before modifying

Confirm the working directory. Inspect the repository structure, README, current branch and status, relevant existing files, and applicable Cursor rules. Identify existing files that would conflict with requested outputs. Never overwrite or delete an existing file without first reporting the conflict and obtaining direction.

Preserve unrelated changes. Do not use broad cleanup or reset operations to make the repository appear clean.

### 3. Check decision readiness

Compare implementation prerequisites with the approved decision register and known unresolved items. A missing critical contract or ambiguous behavior is a stop condition if the work would require guessing. Keep non-blocking proposals labeled as proposals and record decisions only when actually approved.

### 4. Make the smallest complete scoped change

Use repository conventions and existing helpers. Keep edits limited to authorized files and avoid unrelated refactors, dependency changes, generated artifacts, and feature work. For a documentation task, do not imply that planned application behavior exists.

### 5. Validate the deliverable

Run the narrowest checks that verify the actual requirement: for example, inspect changed-file scope, check required documents and links, validate Markdown structure, or run relevant tests when code changed. Do not install tooling merely to perform an optional check. Distinguish:

- **Executed and passed:** command and observed result are available.
- **Not run:** say so, with the reason.
- **Blocked/failed:** report the actual failure and do not claim success.

Review the final diff and status to ensure only authorized files changed.

### 6. Report and stop at the phase boundary

Summarize files created or changed, decisions documented, unresolved items, validation evidence, and conflicts. Recommend a specific scoped commit message after verification, but do not commit or push unless explicitly authorized. Stop after the authorized task; wait for approval before the next phase.

## Mandatory stop-and-escalate conditions

Stop without implementing dependent behavior when:

- A locked architecture or technology conflicts with a requested change.
- A critical contract, business rule, denominator, formula, reconciliation policy, or security choice is missing.
- Completing the work requires overwriting/deleting existing content, a destructive operation, dependency installation, commit, or push that has not been approved.
- Requirements permit materially different behaviors and no authorized decision selects one.

Report the specific conflict and affected work. Ask one focused question at a time; do not silently choose a fallback.

## Phase authorization

Phase completion or a roadmap entry is not authorization to begin the next phase. Only the user's explicit approval authorizes the next phase. A task may document a proposed future gate, but cannot mark a future phase as started or completed.
