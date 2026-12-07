---
description: |
  Use to audit a whole repository (or a monorepo's stacks) for technical debt: duplicated and
  versioned copies, extractions that left their copy behind, complex functions in code that
  changes often, unused files and dependencies, model ids and URLs scattered across files.
  Tools find the candidates, a reviewer judges each one, and the result is a backlog ordered
  by priority. Python/Django and Vue in this version; React gets duplication and literals only.
  Do NOT use to review a diff or a branch (/code-review:tech-debt), or to plan one refactor
  (/refactor:analyze, /refactor:plan).
argument-hint: "[path] [--top N] [--kind K[,K...]] [--detect-only] [--no-npx]"
allowed-tools:
  - Bash(git -C *)
  - Bash(git rev-parse *)
  - Bash(python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/debt_scan.py *)
  - Workflow
  - Read
  - Write
keywords:
  - tech-debt
  - technical-debt
  - duplication
  - dead-code
  - audit
triggers:
  - "scan this repo for tech debt"
  - "audit the technical debt"
  - "find duplicated code in the repo"
---

# Debt scan

**Arguments**: $ARGUMENTS

Deterministic tools find the candidates; a reviewer decides which are debt.
Never present a tool's candidate as debt before the triage has judged it.

## 1. Resolve

From the arguments: a path (default: the current directory), `--top N`
(default 25: how many candidates go to triage), `--kind` (triage only these
kinds: `clone`, `complexity`, `unused`, `literal`, or a `kind/subkind` such as
`clone/half-extraction`; comma-separated), `--detect-only` (stop after the
scan) and `--no-npx` (skip the detectors that download a package). An unknown
kind → stop and list the kinds and subkinds the scan's `counts` has.

Resolve the repo root with `git -C <path> rev-parse --show-toplevel`. Not a git
repository → stop and say so.

## 2. Scan

```
python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/debt_scan.py --repo <root> --out <scratchpad>/debt-scan-<repo name>.json [--no-npx]
```

It detects the stacks per directory (repo root and first-level directories),
runs the detectors for each and prints one status line per detector. Show
those lines. For every detector that is `unavailable` or `failed`, say what it
would have found and why it did not run:

- `jscpd` / `knip` unavailable: `npx` is missing or `--no-npx` was passed. They
  download `jscpd@5` and `knip@5` on first use, so a sandbox without network
  access fails them too.
- `eslint` unavailable: the frontend's dependencies are not installed.
- `ruff` unavailable: not on the PATH.
- `stack unsupported` (React): only duplication and literals ran.

A scan where the duplication detector did not run is not a clean scan for
duplication: say so next to the results.

Read the JSON. If `config` is null the repo has no `.debt-scan.toml`; step 5
proposes one.

## 3. Choose what to triage

Take candidates in score order up to `--top`, with two caps so one kind cannot
fill the batch: at most 10 `complexity` and at most 5 `unused`. Skip past the
capped ones and keep filling with the next candidates of other kinds.
Candidates are ranked by size times churn: an ordering, not a verdict.

`--kind` → keep only the candidates of those kinds first, then take them in
score order up to `--top`. The caps do not apply to a kind you named: asking
for `unused` means wanting more than five of them.

`--detect-only` → present the selection grouped by kind (id, title, score,
churn) and the counts for the rest, then stop. Nothing has been judged; say so.

## 4. Triage

**Requires the `Workflow` tool.** Without it, stop after step 3 and say that
triage needs it (under `claude -p` or the SDK, a `Workflow(refactor:debt-triage)`
allow rule).

**Interrupted is not failed.** A run that stopped before returning (paused at a usage limit,
killed, the session restarted) is resumed before it is relaunched:
`Workflow({ scriptPath: <the script path its tool result gave>, resumeFromRunId: <its runId>, args: <the same args> })`.
With the same script and args, every agent that finished returns its cached result and only
the rest run live, so finished agents are not paid for twice. Relaunch from scratch only
when the runId or script path is gone.

```
Workflow({ name: "refactor:debt-triage", args: {
  repo: "<absolute repo root>", candidates: [<the selected candidates, as in the JSON>] } })
```

Each `debt-triager` reads its batch and returns a verdict per candidate:
`DEBT`, `INTENDED`, `NOT_DEBT` or `UNSURE`, with evidence and, for `DEBT`, an
impact/risk/effort score. The workflow orders the backlog by
`(impact + risk) × (6 − effort)`.

Save the workflow's result (the JSON as returned, no edits) as
`<scratchpad>/debt-scan-<repo name>.triage.json`, or with `--kind` as
`<scratchpad>/debt-scan-<repo name>.triage-<kinds>.json` (`/` and `,` replaced
by `-`), so a run for one kind does not overwrite the verdicts of an earlier
run. `/refactor:debt-guard` reads and merges them all.

Before presenting, two cheap checks:

1. **Citations**: open two `[read]` evidence lines from the backlog and confirm
   they say what the triager claims.
2. **Execution claims**: the triagers are read-only. A result that claims a
   test ran, a runtime check or an exit code is fabricated: strike the claim,
   keep the verdict only if it stands on what was read, and say so.

## 5. Present

```
## Debt scan — <repo>@<head>
Stacks: <root:stack, ...> · Detectors: <ran> ran, <unavailable/failed by name>
Triaged: <n> of <candidates> · DEBT <n> · INTENDED <n> · NOT_DEBT <n> · UNSURE <n> · untriaged <n>

### Backlog (priority order)
| # | Priority | Action | Debt | Where | Churn |
For each: one line of consequence and one line of counter-case under the table, by #.

### Intended (n)       what makes each deliberate, one line
### Not debt (n)       one line each: why
### Unsure (n)         what the triager could not read: questions, not tasks
### Not triaged        counts by kind of the candidates below the cut
```

Write the same report to `<scratchpad>/debt-scan-<repo name>.md` and name the
file.

**Config.** When `config` was null, print a proposed `.debt-scan.toml` and do
not write it into the repo: `exclude` for directories the scan should skip
(generated code, prompts, fixtures the user names) and one `[[intentional]]`
entry per `INTENDED` verdict, with its `paths` and `reason`. Explain that the
next scan drops those candidates before triage.

```toml
exclude = ["prompts/**"]

[[intentional]]
paths = ["src/widget/**", "src/components/**"]
reason = "the widget bundle must not import the app"

[thresholds]          # optional; defaults shown
complexity = 15
function_lines = 80
```

**Next step.** Name the top backlog item and its action: `delete-copy` and
`remove-unused` are usually a single PR; `split`, `extract-shared` and
`decide-version` go through `/refactor:plan <file>` first.
To keep the debt from coming back, `/refactor:debt-guard` turns the `DEBT`
verdicts into a proposal of lint rules, gates and baselines.
