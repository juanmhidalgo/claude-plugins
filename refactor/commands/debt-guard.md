---
description: |
  Use after /refactor:debt-scan to propose the tooling that would stop the confirmed debt from
  coming back: complexity and duplication gates with a baseline, unused-code checks, rules for
  half-finished extractions and scattered literals, a deprecation register, a scheduled scan.
  Each rule is backed by a DEBT verdict from the scan and checked against the linters, hooks
  and CI the repo already has. Writes a proposal document; changes no configuration.
  Do NOT use without a triaged scan (run /refactor:debt-scan first), or to fix the debt itself
  (/refactor:plan).
argument-hint: "[path] [--scan <json>] [--triage <json>]... [--write]"
allowed-tools:
  - Bash(git -C *)
  - Bash(git rev-parse *)
  - Bash(python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/debt_guard.py *)
  - Read
  - Grep
  - Glob
  - Write
keywords:
  - tech-debt
  - prevention
  - ratchet
  - baseline
  - linting
triggers:
  - "how do we stop this debt from coming back"
  - "propose guards for the tech debt"
  - "harden the repo against tech debt"
---

# Debt guard

**Arguments**: $ARGUMENTS

A rule nobody can point to a finding for gets switched off at the first
inconvenient PR. Every rule proposed here cites a `DEBT` verdict from the scan,
freezes what already exists, and gates only new code.

## 1. Resolve

From the arguments: a path (default: the current directory), `--scan <json>`
(default: `<scratchpad>/debt-scan-<repo name>.json`), `--triage <json>`, which
can repeat (default: every `<scratchpad>/debt-scan-<repo name>.triage*.json`,
what `/refactor:debt-scan` writes with and without `--kind`), and `--write`.

Pass the triage files oldest first (by modification time): a later verdict on
the same candidate wins. The script matches verdicts to the current scan by
kind and files, so runs made on an earlier scan still count; a verdict whose
candidate is no longer in the scan is dropped, and the script says how many.

Resolve the repo root with `git -C <path> rev-parse --show-toplevel`. Not a git
repository → stop and say so.

No triage file → stop: proposals come only from triage verdicts, and a scan run
with `--detect-only` has none. Say to run `/refactor:debt-scan` and come back.

## 2. Map

```
python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/debt_guard.py --repo <root> --scan <scan json> --triage <oldest> [--triage <next> ...] --out <scratchpad>/debt-guard-<repo name>.json
```

It inventories the guard tooling the repo has (ruff and ESLint config and
version, knip, jscpd, semgrep, import-linter, pre-commit, husky/lint-staged, CI
files and which tools they run, CODEOWNERS, `DEPRECATED.md`, `.debt-scan.toml`)
and maps verdicts to rules:

| Verdict | Becomes |
|---|---|
| `DEBT` | a proposal for the rule that would have stopped it, citing the candidate |
| `INTENDED` | an exclusion of that rule, and a `[[intentional]]` entry for `.debt-scan.toml` |
| only `NOT_DEBT`/`UNSURE`, nothing left | `not_recommended` |
| candidates nobody triaged | `untriaged`: no rule until they are judged |

Each proposal has a `status`: `new` (the tool is not there), `extend` (the
tool is there without this rule) or `present` (already enforced: list it under
"already in place", do not propose it again). Its `baseline` says how many
existing findings the rule would freeze and how.

A complexity gate with `enforced: false` would gate nothing: no CI job or hook
runs that linter today. The proposal then includes the step that runs it, and
warns that the step may fail on day one if the linter is not clean now.

Show the script's lines. `stale: true` → the repo moved since the scan; say so,
since line numbers in the evidence may have shifted.

## 3. Write what the script cannot

Read the JSON, then for each proposal:

- **Place the snippet.** Open `config_file` and adapt `config` to its format
  (flat ESLint config or `.eslintrc`, `pyproject.toml` or `ruff.toml`, an
  existing `[tool.ruff.lint]` section to extend rather than duplicate). Keep
  the thresholds from `thresholds`: they are the ones the scan used, so the
  baseline counts match.
- **`needs_authoring`** (shared-module guard, literal source): open the evidence
  files and write the concrete rule. For a half-finished extraction, name the
  shared module and the functions it already exports; the rule fails when a
  module other than the shared one defines them. For a literal, name the module
  that should own it (or say none exists, which is the debt) and write the
  semgrep rule that forbids the literal elsewhere. Do not write a rule you
  could not ground in a file you read.
- **Where it runs**: `place` says whether the repo already has pre-commit,
  husky/lint-staged or only CI. Prefer the local hook when there is one: it
  fails before the push.

Do not run linters or install anything to check a rule: this command proposes,
the team decides.

## 4. The proposal

Write it in English, relative paths only, with this shape:

```
# Proposal: tooling to prevent technical debt

Status: proposal, nothing implemented. From /refactor:debt-scan of <roots> at <scan head>
(<n> of <candidates> candidates triaged).

## Principle: ratchet, not cleanup
Freeze what exists with a committed baseline, gate only new code, the baseline only shrinks.
Name the repo's existing guard tooling (from the inventory) as the place this goes.

## What the scan found
| # | Finding | Candidate | Detected by |
One row per DEBT verdict a proposal cites.

## Already in place
Rules whose status is present, one line each.

## Proposals, in order of value
### <n>. <rule>: <tool> (<new|extend>, <place>)
Snippet, baseline (how many findings it freezes and the command), exclusions from INTENDED
verdicts, which findings it prevents (#). For a threshold, the open question: the scan's value
or the tool default, and what each freezes.

## Not recommended
From not_recommended, with the verdicts behind it. Always: a global duplication or complexity
threshold (it blocks on old debt and gets switched off).

## Needs triage first
From untriaged: the rule, how many candidates, and `/refactor:debt-scan --kind <kind>` to judge them
(then run /refactor:debt-guard again: it merges the new verdicts).

## Suggested first PR
The proposals that are cheap (extend an existing tool, local hook, no CI wiring) and cite the
highest-priority findings.
```

Order proposals by the summed `priority` of the findings each cites, cheapest
first on ties. The scheduled scan goes last.

Write it to `<scratchpad>/debt-guard-<repo name>.md` and name the file. With
`--write`, write it to `PROPOSAL-tech-debt-prevention.md` at the repo root
instead (after checking the file does not exist; if it does, ask before
overwriting). Never write configuration files into the repo.

**Next step.** Name the suggested first PR's proposals; implementing them is a
normal change in the repo, reviewed like any other.
