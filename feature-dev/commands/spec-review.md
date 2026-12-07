---
allowed-tools:
  - Agent
  - Read
  - Write
  - Glob
  - Edit
  - AskUserQuestion
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/herdr-pane.sh *)
  - Bash(gh auth status)
  - Bash(gh repo view --json nameWithOwner*)
  - Bash(gh issue view *)
  - Bash(git branch --show-current)
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/issue_spec.py *)
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/review_server.py snapshot *)
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/features.py *)
argument-hint: "[spec-file-path, #issue, owner/repo#issue, or issue URL — optional; auto-discovers SPEC-*.md if omitted] [--pane|--no-pane]"
description: |
  Use to validate a SPEC-*.md for gaps before planning or implementation. Outputs Blocking / Should Address / Nice to Have findings.
  Do NOT use to verify implementation (use /prd:validate).
keywords:
  - spec-review
  - spec-validation
  - gap-analysis
  - feature-dev
triggers:
  - "review the spec"
  - "validate the spec"
  - "find gaps in the spec"
  - "is the spec ready"
---

<SUBAGENT-STOP>
If you were dispatched as a subagent to execute a specific task, skip this command and proceed with your assigned task.
</SUBAGENT-STOP>

## Context
- **Repository**: !`git remote get-url origin`
- **Current branch**: !`git branch --show-current`
- **Arguments**: !`bash "${CLAUDE_PLUGIN_ROOT}/scripts/args.sh" '$ARGUMENTS'`
- **All arguments**: $ARGUMENTS
- **Feature store**: each feature lives in `.feature-dev/features/<slug>/`, managed by `${CLAUDE_PLUGIN_ROOT}/scripts/features.py` (pass `--root <repo root>`). Layout: [artifact-locations.md](../skills/spec-driven-development/references/artifact-locations.md).

## Phase 0: Resolve the Spec File

If the **Arguments** line is not a JSON object (it reads `[not run: ...]`,
`[run this first ...]` or a shell error), do not run args.sh by hand. Read
**All arguments** with the same rules: `--pane`/`--no-pane` (`--no-pane`
wins), everything else positional, in order. Tell the user that the flags were
read without args.sh, and ask when you cannot tell whether a pane flag was
given instead of running here.

The spec argument is `positional[0]` from the Arguments JSON in Context (none:
auto-discover). `pane` is the Herdr flag: `true` opens a pane, `false` or
`null` runs here. Run, once:

```bash
${CLAUDE_PLUGIN_ROOT}/scripts/features.py resolve spec <positional[0]> --root <repo root>
```

(omit the argument when there is none). It takes a `SPEC-*.md` path (a
`PLAN-*.md` path resolves to the spec beside it), `#N`, `owner/repo#N` or an
issue URL, a feature slug or title, or nothing — then every feature's spec is a
candidate, whatever its `status` (a spec with `status: implemented` is still
legitimate to re-review, e.g. for retro learning), and several are narrowed to
the current branch. It prints one JSON line: `path`, `slug`, `feature`,
`status`, `plan`, `issue`, `plan_path` and `matched` on success; `error` plus
`reason` (exit 2) or `candidates` (exit 3) on failure.

| Exit | Meaning | Do |
|------|---------|----|
| `0` | Resolved | Continue with `path`. When `matched` is not `path`, say: "Auto-selected spec: `<path>` (feature: <feature>, status: <status>)" |
| `2` | `reason: issue_unlinked` | No local feature is linked to `issue` (`repo` null means this repo: resolve it per [issue-store.md's Argument parsing](../skills/spec-driven-development/references/issue-store.md#argument-parsing)). Run [issue-store.md's Import algorithm](../skills/spec-driven-development/references/issue-store.md#import-ac-8-ac-9-ac-10-ac-11-ac-12) against it, start to finish; do not restate Import's steps here. A failed `gh` preflight, or a failed `gh issue view` call, stops here and names the issue that could not be read. Then re-run `resolve spec` with the `SPEC-<slug>.md` path Import produced (the reference's own step 6) |
| `2` | `reason: no_candidates` | **STOP** and ask the user to provide a path or run `/feature-dev:spec` first |
| `2` | any other `reason` (`file`, `outside_store`, `no_sibling`, `unknown_name`) | **STOP** and refuse it in one line, quoting `error`, naming `.feature-dev/features/<slug>/` as the only place specs live (a root `SPEC-*.md`, or the layout older than 2.0.0, is `outside_store`) |
| `3` | Ambiguous | AskUserQuestion over `candidates` (label = `feature`, description = `<filename> — status: <status>`), then re-run `resolve spec` with the chosen `path` |
| `4` | Malformed | **STOP** and quote `error`: the spec, or its `feature.json`, cannot be read as a spec. The validator grades a spec it can read; this is the one it cannot |

## Herdr pane

When `pane` is `true`, run Phases 1–2 in a Herdr pane in **collect** mode: follow
`${CLAUDE_PLUGIN_ROOT}/references/herdr-pane.md`. It falls back to the normal run outside
Herdr. Questions the run asks happen in the pane, and Herdr notifies the user.
Resolve the spec here first (Phase 0), so the pane receives a path and never
has to ask which spec.

- **Command string**: `/feature-dev:spec-review <resolved spec path> --no-pane`
- **Report**: `<scratchpad dir>/spec-review-<slug>.md`
- **Present**: the findings and any fixes applied, as the report lists them. The spec
  on disk already carries the applied fixes; do not apply them again.

## Phase 1: Validate

Use the Agent tool to invoke the `spec-plan-validator` subagent with:
- `artifact_type`: `spec`
- `artifact_path`: the resolved path from Phase 0
- `plugin_root`: `${CLAUDE_PLUGIN_ROOT}`
- `feature`: the Phase 0 JSON line (`slug`, `status`, `plan`, `issue`), so the agent sees the feature's state without parsing frontmatter

The agent will:
1. Read the spec file
2. Run `scripts/lint_artifact.py` on it and report its findings (`[lint]`) as they are — sections, ids, rule citations, QA groups — then the judgment checks the linter cannot make (observable ACs, an error-state AC, rules that name code, prohibitive rules without the forbidden case, contract content)
3. Check up to ~15 load-bearing claims the spec makes about the existing code (paths, symbols, field nullability and FK direction, endpoints, migrations, config keys) with Read/Grep/Glob, classifying each `CONFIRMED` / `DRIFTED` / `REFUTED` / `UNVERIFIED` with `file:line` evidence
4. Emit a categorical report (Blocking / Should Address / Nice to Have) with section references, followed by a `## Code claims` table
5. State explicitly when no blocking gaps exist

## Phase 2: Present, Offer Fixes, Stop

After the agent returns:

1. Show the report verbatim to the user, including the `## Code claims` table. Do not drop, re-grade or summarize away a claim: the table is the evidence behind any Blocking or Should Address finding that cites it.
2. **Offer the fixes once.** Sort the Blocking and Should Address findings into two kinds:
   - *Applicable* — the edit follows from the finding itself, with nothing left to choose: a missing AC id, a path or symbol name the code shows `DRIFTED`, a QA item missing for an error-state AC that already exists, a missing frontmatter field whose value is already fixed by the spec or the repo (`type: specification`, `slug:` from the filename).
   - *Needs a decision* — the right content is not known from the spec or the code: a `REFUTED` claim an AC depends on, two sections that contradict each other, a missing section whose content someone has to decide, a missing frontmatter field whose value needs a choice (`feature:`, `branch:` when the spec may predate the current branch). These are never applied; they stay in the brief for the user to rule on.

   `status:` is never applicable, and this command never touches it — a missing or invalid `status:` is a *needs a decision* item. Approval is the user's to record, and a review that flips it would mark a spec approved that nobody approved.

   If there is at least one applicable fix, ask one AskUserQuestion: **Apply the N fixes** (recommended) / **Let me pick** / **Don't apply**. On **Let me pick**, ask a second AskUserQuestion with `multiSelect: true`, one option per applicable fix (label: the section; description: the edit), at most 4 options per question — with more fixes, split them across several questions (up to 4 per call, further calls past that). A free-text reply would end the turn and leave the choice unparsed. Apply the chosen ones with Edit, keeping AC ids stable (a removed criterion retires its id). Then report one line per fix — `- <section>: <what changed> (<finding>)` — so the user sees exactly what moved in an artifact they may already have approved.
3. **End with the review brief.** Read the spec yourself — after step 2, so the brief describes the spec as it now is, not the one the validator read — and write this block instead of re-printing the spec (~15 lines, numbering continuous across groups, empty groups omitted):

   ```markdown
   ### Review brief — SPEC-<slug>.md (<line count> lines)
   **Decided** (review if you disagree)
   1. ...
   **Assumed — confirm**
   2. ...
   **Unverified claims about the code**
   3. `Booking.contact` is non-null — REFUTED: `app/bookings/models.py:88` declares `null=True` (AC-3 depends on it)
   **Out of scope**
   - ...
   Reply with the numbers you want changed, or "approved".
   Or review it in the browser: /feature-dev:review <spec path>
   ```

   - **Decided**: choices the spec makes that a reader could disagree with (scope cuts, contract shape, error behavior). A `DRIFTED` claim that one of those choices rests on goes here, with the drift stated, so the user re-confirms the decision against what the code actually says.
   - **Assumed — confirm**: assumptions the spec states, or that its ACs silently depend on, which the user has not confirmed.
   - **Unverified claims about the code**: every `REFUTED` and `UNVERIFIED` claim from the table, and any `DRIFTED` claim not already fixed in step 2 or listed under Decided — each with its status and the one-line evidence. Every *needs a decision* finding from step 2 appears in the brief too.
   - **Out of scope**: the spec's `## Non-Goals`, one line each (for a spec without that section, its Never-do items).
4. End with the next command, using the resolved spec path, then stop:

   ```
   Next: /feature-dev:explore-plan <spec path>   (or re-run /feature-dev:spec-review <spec path> after editing the spec by hand)
   ```

## Rules

- **Never fix without confirmation.** A silent edit to a reviewed artifact un-reviews it: the user approved a spec they no longer have. The question in step 2 keeps the edit visible, and a fix that needs a judgment call is never offered as applicable.
- **Never opine on technical choices.** This command checks structure, completeness, and whether the spec's factual claims about the existing code hold — not whether the chosen approach is right. That's a code-review or `/discuss:feature` concern.
- **Never gate other commands on this.** This command is opt-in by design. It surfaces findings and offers the fixes that need no judgment; the user chooses whether to act.
- **The SPEC file is a local working artifact.** Never suggest committing it and never run git commands against it. It should be listed in the project's `.gitignore` (added automatically by `/feature-dev:spec`).
