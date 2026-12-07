# github-issues

Work GitHub Issues from Claude Code — bugs, tech debt, refactors, and follow-ups left by a
review. Both skills check the issue against the current code first: issues (especially
AI-written ones) describe the code at the time they were written, and their line numbers,
flags, and suggested fixes go stale.

## Skills

| Skill | Purpose |
|-------|---------|
| `/github-issues:verify <#N>... \| --label <label>` | Check issues against HEAD without implementing — triage a backlog, or find out whether an issue is still true |
| `/github-issues:work <#N> [--part N]` | Verify one issue, plan the work, and implement it |
| `/github-issues:fix` | Deprecated alias of `work`, removed in 2.0 |

## Usage

```bash
# Triage the open tech-debt backlog (one read-only agent per issue, in parallel)
/github-issues:verify --label tech-debt --limit 10

# Check specific issues
/github-issues:verify #123 #124

# Work one issue; only items 1 and 3 of an issue that bundles several
/github-issues:work https://github.com/org/repo/issues/123
/github-issues:work #123 --part 1,3
```

Issue numbers without a URL resolve against the current repo.

## The verification ledger

Every claim the work depends on — locations, behavior, "nothing calls X", measurements,
flags, comments, the suggested fix, and how consumers in sibling repos read the thing — is
recorded with a status (CONFIRMED / DRIFTED / REFUTED / ALREADY FIXED / UNVERIFIED) and how
it was checked (`ran` / `read` / `not checked`). The verdict decides what happens next:
actionable issues go to planning; issues that are already fixed, rest on a wrong premise, or
need a decision stop there, with an offer to post the corrections to the issue.

`verify` agents are read-only and can't run anything, so their rows are `read` at most; the
probes they propose can be run afterwards from the main session. `work` starts from a
`verify` ledger produced earlier in the same conversation.

Both run the verification as the **`verify-issues` workflow** (`workflows/verify-issues.js`):
one `issue-verifier` per issue in parallel, each ledger audited in code (a `ran` row is
downgraded, a verdict without evidence becomes UNVERIFIED, contradictions are flagged), most
urgent first. Under `claude -p` or the SDK, allow it with `Workflow(github-issues:verify-issues)`.
Since 2.1.337 a `claude -p` run ends with `is_error: true` and exit 1 when auto mode could
not check an action (`CLAUDE_CODE_DISABLE_UNCHECKED_ACTIONS_ERROR=1` opts out). From `/loop` or
a scheduled task, `verify` and `work` ask before running because they declare `allowed-tools`
(2.1.325); `Skill(github-issues:verify *)` in `permissions.allow` skips that prompt.

**Sibling repos.** The verifier reads consumers in the repos next to the checkout. Outside
auto mode, Read and `grep` reach a sibling only when the session names it with
`--add-dir <sibling>` (the `additionalDirectories` setting does not count), and its git
history only under a `Bash(git -C *)` allow rule. Inside a workflow nobody answers the
prompt, so a refused read is not retried: the claims that depended on it come back
UNVERIFIED, with the `--add-dir` to use in their evidence. Measured with Claude Code 2.1.337
in default mode under `claude -p`.

## `work` workflow

1. **Fetch** — issue, comments, and any PR that already references it
2. **Classify** — bug, performance, tech debt, refactor, test defect, follow-up, needs-decision, or epic, from the body as well as the labels
3. **Verify** — build the ledger; stop unless the verdict is actionable
4. **Plan** — presented for your approval, with the ledger, deviations from the issue's suggested fix, and an explicit out-of-scope list
5. **Branch and implement** — `fix/`, `perf/`, `chore/`, `refactor/`, or `test/` by type; tests by type (a failing-first test for bugs, green-before-and-after for refactors)
6. **Review** — code-review's `review` workflow (under `claude -p`, allow `Workflow(code-review:review)` too): a fresh-context defect reviewer (focused on the work type's tests and the plan's consumers) and a spec reviewer against the approved plan and the issue, each finding verified by a separate opus agent; you pick what to fix, and the fixes' delta is reviewed again, with the spec reviewer re-reading the whole change against the plan (two rounds at most)
7. **Close out** — multi-repo handoff if needed; `Closes` vs `Refs`

Epics, spikes, and new features are out of scope — use `/feature-dev:spec`.

## Running in a Herdr pane

`/github-issues:verify <issues> --pane` resolves the issue list here, then verifies in a separate session in a sibling pane. Posting approvals happen in the pane; the ledger comes back here.

Inside [Herdr](https://herdr.dev) only; outside it, `--pane` says so and runs normally. Approvals and questions appear in the pane, with a Herdr notification. Flow and exit codes: `references/herdr-pane.md` (a synced copy of `shared/herdr-pane/` in the marketplace repo).

## Needs

- `gh`, installed and authenticated with repo scope
- `jq`
- For `verify`, a local checkout of the repo the issues belong to; sibling repos checked out next to it are used as consumer evidence
- Optional: a ClickUp MCP server named `clickup-local`, used by `work` to link the PR to a task
- No browser

## Read-only agent guard (`agent-bash-guard`)

A `PreToolUse` hook watches the Bash calls of this plugin's read-only agents — those whose `tools:` grants Bash only with patterns (`Bash(git diff *)`) and no Write/Edit. Claude Code does not enforce those patterns, so the hook is what does. It classifies each call against a deny-list of commands that change something (writes outside `/tmp`, file mutation, git and gh commands that write, scripts and build tools) and logs the decision to `${CLAUDE_CONFIG_DIR:-~/.claude}/agent-bash-guard/audit.jsonl`. Reads, and anything matching the agent's own declared patterns, pass. The main session and agents with plain `Bash` are never touched.

| `AGENT_BASH_GUARD` | Effect |
|---|---|
| `audit` (default) | Never blocks; logs `allow` / `would-deny` with the rule |
| `enforce` | Denies, telling the agent which rule and what to use instead |
| `off` | Does nothing |

It is text matching, not a sandbox, and it fails open. Canonical source and tests: `shared/agent-bash-guard/` in the plugin repository.
