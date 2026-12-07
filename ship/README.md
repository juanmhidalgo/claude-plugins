# Ship Plugin

End-to-end shipping workflow for Claude Code. Takes your changes from working directory to remote with minimal interaction.

## What it does

`/ship` orchestrates the full git workflow in 8 phases:

1. **Preflight** — `scripts/ship-preflight.sh` reads the repo state once (branch, default branch, remote, upstream, dirty counts, open PR, gh, gh-feedback, PR templates) and stops with a distinct exit code when there is nothing to ship, the HEAD is detached or there is no remote; offers to create a feature branch if on the default one
2. **Smart Staging** — analyzes change cohesion; auto-stages if cohesive, groups and asks if mixed concerns
3. **Commit Message** — generates conventional commit automatically
4. **Test Gate** — detects and runs your test suite
5. **Commit & Push** — commits and pushes to remote
6. **Pull Request** — offers to create PR on feature branches and requests a Copilot review
7. **Watch** — waits in the background for CI and Copilot's review
8. **Act** — reports CI failures; hands Copilot's comments to `/code-review:pipeline`

## Smart Staging

The key feature. Instead of always asking what to stage, the plugin analyzes your changes:

- **Single concern** (e.g., all files relate to the same feature): auto-stages everything, no question asked
- **Mixed concerns** (e.g., a bug fix + unrelated feature work): groups changes by concern and asks which group to ship

This means zero friction in the common case, but still catches the "I fixed a bug while working on a feature" scenario.

## Usage

Say "let's ship it" (or "ship it", "ship this") in the conversation, or type `/ship`. Flags can be said in words: "ship it as a draft", "ship it, don't wait for CI".

```
/ship                    # Full workflow
/ship --skip-tests       # Skip test phase
/ship --no-pr            # Don't offer to create PR
/ship --draft            # Create PR as draft
/ship --no-watch         # Don't wait for CI or Copilot after the PR
/ship --no-notify        # Don't notify sibling sessions after push
/ship --yes              # Never ask: for a headless caller (implies --no-watch)
/ship --evidence-file f  # Add earlier test runs (one per line) under Evidence
/ship --skip-tests --draft  # Combine flags
```

`--yes` is for a caller that cannot answer, such as the `factory` plugin's stages or a command that invokes `/ship` with the Skill tool. It never branches (on the default branch it stops, preflight exit 3), stages every non-secret file when concerns are mixed, creates the PR without asking, continues without tests when no runner is found (saying so in Evidence), and with a clean tree that is ahead of the base runs the tests and goes on to the push and the PR. The watcher is skipped.

## The PR body

Four sections: **Summary** (one sentence of why, plus one visual derived from the diff when the change spans several files or changes control flow), **Evidence** (before/after from runs this session actually made; `not captured` otherwise, never invented), **Merge Danger** (one-way or two-way door, and blast radius) and **Rollback Triggers**. If the repo has its own `pull_request_template.md`, its headings win and Merge Danger and Rollback Triggers are appended only when it has no equivalent.

## Watching CI and Copilot

Once the branch has a PR, `/ship` starts `gh feedback watch` in the background and ends its turn; the session is re-invoked when it exits. It waits until every check has finished and, if Copilot's review was requested in this run, until Copilot has reviewed the PR's current head commit (30-minute cap).

- **CI failed**: the failing step's log is shown. `/ship` does not fix it.
- **Copilot left inline comments**: `/code-review:pipeline <PR#>` runs on them (triage, fix, test, push, resolve). Then CI is watched once more on the fix commit — no second Copilot round.
- **Copilot reviewed with no comments**, or **no checks**: reported, nothing else runs.

Draft PRs are watched for CI only. Without the `code-review` plugin, `/ship` stops and tells you to run the pipeline yourself.

While the watcher runs, a band above the prompt shows `PR #<n> checks` with a bar of finished checks (red when one failed), polled with `gh pr checks` once a minute; a terminal notification goes out when every check has finished. The band needs Claude Code 2.1.287 or later and draws only in the terminal app, not in `claude -p` or the VS Code extension; the skill works the same without it. It stops when the checks finish, after 30 minutes, or when the session ends.

**Cloud, Agent SDK and `claude -p` runs**: a background command there has a shorter default time limit, and an SDK session ends background commands once its host goes away. Set `BASH_DEFAULT_BACKGROUND_TIMEOUT_MS=1800000` (or more) so the 30-minute watcher is not killed first (in `claude -p`, `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` bounds the wait too). A watcher killed before it printed its result is reported as `CI: pending` with `gh pr checks <n>`, and not relaunched.

**From `/loop` or a scheduled task**: since Claude Code 2.1.325 these ask before running a skill that declares `allowed-tools`, which `/ship` does. To run it unattended, add `Skill(ship:ship)` to `permissions.allow`.

## Sibling Session Notification

After a successful push to the default branch, `/ship` looks for other live Claude Code sessions working on the same repository (e.g., parallel worktrees) via [cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging) and sends each one a short heads-up: what landed and whether rebasing is advisable. Best-effort by design — it's skipped for feature-branch pushes, with `--no-notify`, or when messaging isn't available (Claude Code < v2.1.224, Bedrock/Vertex/Foundry), and it can never fail the ship workflow.

## Evals

`evals/` holds a `claude plugin eval` suite for `/ship:ship`'s early stops: four offline cases (nothing to commit on a feature branch, `--yes` on the default branch, no remote, clean default branch) against a fake `gh` and the preflight script, with deterministic graders only. Run `evals/run.sh --model haiku --runs 1` from a terminal, not from inside a Claude session; see `evals/README.md`.

## Needs

- `gh`, installed and authenticated
- A git remote
- Phase 1 runs `scripts/ship-preflight.sh`; exit codes in the script header, tests in `tests/test-ship-preflight.sh`
- Optional: Copilot code review enabled on the repo (skip the request with `--skip-copilot-review`)
- Optional: the `code-review` plugin, for the hand-off of Copilot's comments to `/code-review:pipeline`. Listed under `optionalDependencies`, so Claude Code 2.1.331 or later installs it with `ship`; it can be disabled or uninstalled on its own
- The `gh-feedback` extension, for the watcher: `gh extension install juanmhidalgo/gh-feedback`. Without it `/ship` stops after the PR and tells you how to check CI
- No MCP servers or browser

## Installation

```
/plugin install ship@juanmhidalgo-plugins
```
