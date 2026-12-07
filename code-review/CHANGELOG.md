# Changelog

## 5.1.1 (2026-12-07)

### Fixed

- `branch`, `pr`, `staged`, `staged-pipeline`, `pipeline` and `tech-debt`: when the **Arguments** line is not a JSON object (a `PreSkillShellCommand` hook refused the inline `args.sh` block, it was not approved, or a single quote in the input broke it), they no longer drop the flags silently: they read the raw **All arguments** line with args.sh's rules, tell the user the flags were read without it, and ask when they cannot tell whether a flag was given instead of using the default. Fallback from `references/args.md`. `pipeline` and `tech-debt` gain the **All arguments** line.

## 5.1.0 (2026-12-07)

### Shared files

- `references/args.md` (new, synced from `shared/args/`): what a command sees when its inline `args.sh` block does not run — a `PreSkillShellCommand` hook refused it, or `claude -p` in auto mode dropped the `Bash(bash *)` allow rule (both measured on 2.1.337) — and the fallback a command should state.

### Added

- `references/review-loop.md` (synced from `shared/review-loop/`), `commands/pr.md`, `commands/staged-pipeline.md` and `branch-review`'s `workflow-path.md`: a workflow run interrupted before it returned (usage limit, kill, restart) is resumed with `resumeFromRunId`, the script path its result gave and the same args, before it is relaunched, so the verifiers that finished are not paid for twice. The review loop compares the tree hash with the one taken before the first launch.
- `background: false` on `tech-debt`, `implement-fix`, `receive`, `staged-pipeline` and `dismiss`, which ask the user mid-run: Desktop, cloud and Remote Control sessions keep them in the conversation instead of offering to run them in the background (Claude Code 2.1.337).

### Changed

- README, built-in `/code-review` comparison: since 2.1.328 the built-in reports only bugs and CLAUDE.md violations, marked Important / Pre-existing / Nit, with cleanups moved to `/simplify`; with no target it reviews the whole branch against the default branch, and it follows `REVIEW.md` at the root and per folder.
- README: under `claude -p`, a run ends with `is_error` and exit 1 when auto mode could not check an action (2.1.337; `CLAUDE_CODE_DISABLE_UNCHECKED_ACTIONS_ERROR=1` opts out). The pipeline section adds `CLAUDE_CODE_RETRY_WATCHDOG_MAX_SUBAGENT_MODEL_LIMIT_WAIT_MS` (an agent ended at a usage limit makes its axis `failed`, so the loop halts with `review-failed` instead of applying unverified fixes) and the `Skill(code-review:pipeline *)` allow rule for `/loop` and scheduled runs.

## 5.0.2 (2026-12-07)

### Removed

- The `Stop` hooks in the frontmatter of `commands/branch.md`, `commands/coverage-gate.md`, `commands/pr.md`, `commands/receive.md`, `commands/staged-pipeline.md`, `commands/staged.md`, `commands/triage.md`. They were declared as `- event: Stop`, a form Claude Code loads without error and never runs, so none of them ever fired; and a `Stop` hook's plain `echo` output is shown to neither Claude nor the user, so in the right form they would still print nothing. No behavior changes.

## 5.0.1 (2026-12-03)

### Fixed
- Test for the claim side of the per-shard coverage ledger: a shard that marks another shard's file `read` no longer hides it from `not_read` (fails if the ownership filter in `debtCoverage` is removed). CHANGELOG 5.0.0 case count corrected (14).
- `review-loop.md` header rewrapped (synced from `shared/review-loop/`). No behaviour change.

## 5.0.0 (2026-12-03)

### Changed (breaking)
- **`/code-review:tech-debt` runs the review loop: verify, ask, fix, review the delta.** It runs the `debt` axis of the `code-review:review` workflow through `references/review-loop.md` (now synced into code-review from `shared/review-loop/`), so every finding gets an opus `finding-verifier`, you pick which to fix, `fix-implementer` applies them, the touched tests run and the fixes' delta is reviewed, at most two rounds. It replaces running `:tech-debt` and then `:receive` on its report. Fixing needs a tree the loop can tell apart from the fixes: staged scope with no unstaged changes to tracked files, or branch scope with a clean tree. **`--report-only`** stops after the verified report (`gate: report`) and has no tree requirement. Without workflows it falls back to one reviewer, says the run had no shards and no verification, and fixes nothing.
- **`--pane` / `--no-pane` removed from `:tech-debt`**, and `:tech-debt` from the `review_in_pane` setting. A command that asks which findings to fix and edits the tree has no use for a collect-mode pane.

### Added
- **The `debt` axis of `code-review:review` shards large changes and returns `coverage`.** New args `debt_files` (`[{path, added}]`) and `max_debt_shards`. Above 20 files or 1,500 added lines the axis splits by module (first two directories; a file under a top-level `tests/<name>/` joins the module named `<name>`; an oversized module splits by subdirectory, then into chunks; neighbouring small modules pack together), one `tech-debt-reviewer` per shard in parallel, each with `FILES` and `OTHER_CHANGED_FILES`. The reviewer's schema has a required per-file `coverage` ledger (`read` / `diff-only` / `not read`); a shard over a quarter unread is re-run once on those files (`review:debt.Nr`). The result gains `coverage` (`files`, `read`, `diff_only`, `not_read`, `shards`), computed from the ledgers (each shard's ledger counts only for its own files, keeping the best state); on the first round a `debt_files` path no ledger mentions counts as not read, while a delta round counts only what the reviewer's ledger lists; the axis status is `partial` with `failed_shards` when some shards failed; the verdict is the worst shard's; ids are `debt-<shard>.<n>`. A plan over the cap returns `stopped: 'debt-shards-over-cap'` with `debt_plan` before any agent runs. Delta rounds never shard. 14 new cases in `tests/workflows/review.test.mjs`.
- **`tech-debt-reviewer` reads every file in scope and reports a coverage ledger**; with `FILES` it reviews only those, grepping `OTHER_CHANGED_FILES` for duplication without reporting on them.
- **`review-loop.md`**: with the `debt` axis it builds `debt_files` from `git diff --numstat --no-renames --diff-filter=d` (renamed files under their new path, deleted files left out; lockfiles, minified output, snapshots, vendored code and binaries left out), asks before running more shards than the cap, treats a `partial` axis like a failed one for its lost shards, prints a Coverage line from the workflow's `coverage`, and gains `gate: report`.

**Why:** on two branches of 93 files (+8.3k) and 128 files (+10.8k), the single debt reviewer read three files in one case and skipped about twenty templates, a service and the Celery wiring in the other. The gap was visible only because the reviewer said so in prose, and the report then went through `:receive` by hand to be verified.

## 4.5.0 (2026-11-13)

### Added
- **`agent-bash-guard`, a `PreToolUse` hook on Bash for this plugin's read-only agents (`branch-reviewer`, `bug-scanner`, `claudemd-compliance-reviewer`, `code-comments-reviewer`, `comment-fetcher`, `finding-verifier`, `git-history-reviewer`, `pr-comments-reviewer`, `pr-feedback-analyst`, `silent-failure-reviewer`, `spec-conformance-reviewer`, `tech-debt-reviewer`), in audit mode.** It looks only at Bash calls from a subagent of this plugin whose `tools:` grants Bash with patterns and no Write/Edit (the hook input's `agent_type`; the main session and plain-`Bash` agents are untouched), classifies each against a deny-list — writes outside `/tmp` (redirects, `tee`, `mkdir`, `sed -i`, `sort -o`, `--output=`), file mutation, `find -delete/-exec <write>`, `xargs <write>`, `awk` writes, git and gh commands that write, scripts by path, `-m` modules and build/package tools — and appends the decision to `${CLAUDE_CONFIG_DIR:-~/.claude}/agent-bash-guard/audit.jsonl`. A segment matching one of the agent's own declared Bash patterns passes only as one plain command: separators, `$(...)` and backticks disqualify it, and its redirections and `--output=` targets are checked before the match, so `git diff > review.patch` or `git log && git checkout main` under `Bash(git diff *)`/`Bash(git log *)` are still caught. A quoted `>` is an argument, a `>` glued to one (`HEAD>x`) is a redirect. `AGENT_BASH_GUARD=audit` (default) never blocks; `enforce` denies with the rule as the reason; `off` disables it. It fails open. Canonical copy in `shared/agent-bash-guard/` (`shared/sync.sh` now also copies `*.py` into `scripts/`); 19 tests there. **Why:** measured on Claude Code 2.1.322, `Bash(<pattern>)` in an agent's `tools:` does not confine the agent (a validator granted only the linter also ran `ls`/`find`/`grep`), while a `PreToolUse` hook receives `agent_type` and its deny stops the command, via the Agent tool and inside a workflow. Replayed over 5,350 recorded Bash calls of these agents, it flags 12, all intended (`git fetch`/`checkout`, `python3 scripts/sync_shared.py`, `bash shared/sync.sh`, `uv pip`), and no reads; verified live through `claude -p --plugin-dir` in both modes. Audit first: the deny-list is switched on only after the log has been reviewed.

## 4.4.0 (2026-11-13)

### Fixed
- `comment-fetcher`'s `tools:` pattern is `Bash(gh feedback *)`. It was `Bash(gh feedback fetch *)`, which never matched the command its own prompt gives it (`gh feedback -R REPO fetch …`): a transcript scan of its runs shows every call taking that form. Harmless while Claude Code does not enforce agent Bash patterns, but it would deny the agent's only command under any guard that does.

### Changed
- `spec-conformance-reviewer` extracts business rules (`**BR-n**`, from feature-dev 3.0.0 specs) as requirements and checks each as an invariant on every path in the diff that writes the data it governs, not only the path its AC exercises; a path where it does not hold is `partial`, naming the path. **Why:** an AC is one example, and the bug a rule exists to catch is the second entry point (admin action, import, job) nobody wrote an AC for.

## 4.3.0 (2026-11-10)

Three ideas from an external PR-review skill built partly on this plugin, adapted to its verification model.

### Added
- **`errors` axis: `silent-failure-reviewer`** for `/code-review:pr` at `high` and `max` (the PR dimensions go from five to six). It reads every error path the diff adds or changes (catches, fallbacks, defaults on required data, retries, background jobs), opens what each protects and its caller, and reports swallowed errors, over-broad catches, fallbacks the caller cannot tell from a real value, errors logged without the exception or the failing object, lost exception chains, partial writes and silent async failures, each with the consequence it hides. **Why:** `bug-scanner` covered only "unhandled exceptions in critical paths"; the failures that pass happy-path tests and surface as unexplained data were nobody's job.
- **`scripts/pr-discussion.sh` and `/code-review:pr` Step 5b: what the PR's discussion already covers.** After the workflow returns, the script runs `gh feedback fetch --split --include-resolved` into a temporary directory and prints only where the PR was discussed (inline: author, file, line, thread size; general reviews and comments: author), then deletes the bodies. A finding within 3 lines of an inline comment gets a `Discussed:` annotation and is never dropped; the report counts the general reviews. Missing gh-feedback or jq, or a gh failure, is reported as `Discussion: not checked` and the review goes on. 13 cases in `tests/test-pr-discussion.sh`. **Why:** `pr-comments-reviewer` reads earlier PRs, not this one, so a finding a human raised on this PR minutes ago came back as new. Matching is by location only because the bodies are other people's text and stay out of the session, as in `triage`; a location match does not prove the same defect, so the user decides.

### Changed
- **`finding-verifier` checks whether the repo already does what the finding objects to.** Five or more occurrences outside the changed lines, each opened and cited, earn the label `convention`. The label never changes the verdict (a defect repeated five times is still a defect), and does not apply when the existing occurrences are safe for a reason the changed code lacks. `branch-review`'s label table gains `convention`.
- **The `review` workflow keeps the verifier's labels.** `VERDICT` has a required `labels` (`pre_existing`, `convention`) and the summary carries it; within a verdict a labelled finding sorts after the unlabelled ones and stays in `findings` (not `listed`, which holds what was never verified). `pr` presents it under Pre-existing whatever the verdict; `workflow-path.md` says the same for `branch`/`staged`. Before this, a verifier that found the code predated the change had no field to say so in a workflow run. Callers that gate on verdicts (the shared review loop in feature-dev and github-issues) are unchanged: they still see the verdict, and ignore the label. 2 new cases in `tests/workflows/review.test.mjs`.

## 4.2.2 (2026-11-04)

### Fixed
- `evals/README.md` said the suite only fails inside a sandboxed Claude session. Measured from a plain terminal: it fails on any host where Claude Code's Bash sandbox cannot start inside the eval runner's own sandbox (`apply-seccomp: write /proc/self/setgroups`, because the outer namespace's `gid_map` is already written), the runner offers no option to relax it, and a command with a `` !` `` Context line then ends with zero turns. The README names the mechanism, the trace to look at, and where the suite can run.

## 4.2.1 (2026-11-04)

### Changed
- **`/code-review:pipeline`'s stops have a fixed first line.** Each Phase 0 exit (no PR number, dirty tree, PR not open, gh-feedback missing, checkout failed, HEAD ahead, git/gh failure) begins the reply with `Pipeline stopped: ...` and the script's stderr follows; a switched checkout is announced as `Checkout: was on <original>, now on <head>` and the end-of-run `leave` as `Checkout: back on <branch>` or `Checkout: unchanged, on <branch>`. **Why:** the first eval run showed the model's wording for the same outcome varies; a fixed line makes the outcome recognisable by a person or a grader without reading the rest.

### Fixed
- The `evals/` cases listed `Agent` and `Workflow` in `allowed_tools`; the eval runner cannot grant `Workflow`, refused the grant and ran every case with zero turns. Phase 0 never reaches either tool, so the cases now allow only `Read`, `Glob`, `Grep` and `Bash`, and their last-message graders match the fixed stop lines.

## 4.2.0 (2026-11-04)

### Added
- **`scripts/pr-preflight.sh`: `/code-review:pr` Steps 1 and 3 as one deterministic `gh pr view --json` call.** Exit 0 eligible, 3 not open or draft, 7 gh failed, 8 bot author, 9 trivial; one JSON line with state, author, title, body, base/head, head SHA, the per-file stat and `trivial`. Trivial means only repository docs (`docs/`, README, CHANGELOG, CONTRIBUTING, LICENSE), editor/VCS config or lockfiles changed: any other `.md` counts as code, because in a repository like this one markdown is the code. `--allow-trivial` turns that verdict into eligible, for a review the user asked for by number. Tests in `tests/test-pr-preflight.sh` (29 cases, fake `gh`). **Why:** eligibility is a lookup, not a judgement; two haiku agents spent a model call each on data `gh` already returns, and could disagree with each other.
- **`scripts/run-tests.sh`: `/code-review:pipeline` Phase 5 as one step.** It finds the project's runner (a Makefile `test` target first, then a package.json `test` script run by the lockfile's package manager, pytest via `uv run pytest` or `pytest`, `cargo test`, `go test ./...`), runs it with the output captured to `<git-dir>/code-review-tests/` and prints one JSON line with `passed`, the log path and the last 30 lines. Exit 10 means no runner (the phase is skipped and reported), exit 11 a runner whose command is not installed (a stop, not a failure to fix). The command keeps the three-attempt rule and says "attempt N of 3" at each run. 26 cases in `tests/test-run-tests.sh`. **Why:** runner discovery and the retry count were prose the model re-derived each run, and a test failure's output sat in the conversation instead of a file.
- **`scripts/args.sh` (synced from `shared/args/`) parses the arguments of `pr`, `branch`, `staged`, `tech-debt`, `staged-pipeline` and `pipeline`**: their `## Context` block carries `pane`, `spec`, `effort` and `positional` as JSON. **Why:** measured on Claude Code 2.1.317, `$ARGUMENTS` is substituted as text into a command's `` !` `` block before the shell runs, `$N` in a command body is 0-indexed (so every "read `$1` and `$2`" was off by one), and `"$ARGUMENTS"` in double quotes is a shell injection; a single-quoted call to one parser is the one form measured safe, and it replaces the flag-stripping prose repeated in six commands.
- **`evals/`: a `claude plugin eval` suite for `pipeline`'s Phase 0** (seven offline cases against a fake `gh`, deterministic graders only). Written and validated without a model; it has not completed a model run yet, because the eval runner's sandbox does not nest inside a Claude session. Run `evals/run.sh` from a terminal.

### Changed
- **`/code-review:pipeline` Phase 4 runs the `review` workflow in fix mode** instead of dispatching `fix-implementer` agents from the session. Phase 3 builds one finding per `VALID BUG` from the triage verdict (`id: ref_id`, severity from priority, the verifier's reason and refutation, the session's minimal fix; never the comment body) with `source: "pr-comment"`, and the workflow runs one fixer per finding, sequentially, in order. The syntax read and the scope check stay in the command after the workflow returns; `REFUSED` fixes are reported under Refused, `NO_CHANGE` under Needs investigation. `review.js`'s `findingText` leaves out empty optional fields and `fix()` tells a `pr-comment` fixer where the claim came from; review-mode callers see the same prompts as before. **Why:** parallel fixers in one session were the one fan-out the pipeline still ran by hand, and two fixes in one file could race; the workflow's sequential run is deterministic and the fix prompt is now the same one feature-dev and github-issues use.
- `pr`, `branch`, `staged`, `tech-debt`, `staged-pipeline` and `pipeline` read the parsed JSON instead of positional `$N`: `effort` null falls back to the remembered level, `spec` null lets `find-spec.sh` search, `pane` null falls back to `review_in_pane` (false always wins). Argument hints note that a `--spec` path cannot contain spaces.
- `pr` Step 3 feeds the `claudemd` axis the PR title, body and file stat verbatim instead of a model-written summary. **Why:** the reviewers read the diff themselves; a paraphrase only carried this session's framing into theirs.
- `pr`, `staged-pipeline` and `workflow-path.md` require the `Workflow` tool and stop with the `Workflow(code-review:review)` allow rule when it is missing, as `triage` and `pipeline` do since 4.1.0. **Why:** the Agent-per-dimension fallback was a second, untested copy of the fan-out that drifted from the workflow.
- `fix-implementer`'s description and output section name the workflow's structured fields (`status`, `file`, `change`, `reason`).

### Removed
- Agents `pr-eligibility-checker` and `pr-summarizer` (replaced by `pr-preflight.sh`).
- The no-workflow Agent fallback in `pr` (dimension table, `OUTPUT_PATH` dispatch, "Deduplicate before verifying") and in `staged-pipeline` (branch-reviewer dispatch), and the "if workflows are disabled" sentence in `workflow-path.md`. `Agent` left `pr`'s allowed-tools; `branch`/`staged` keep their single `branch-reviewer` at `low`/`medium` by design.

### Fixed
- `pipeline-phase-details.md` Phase 5b still ran `gh pr view $ARGUMENTS`; it names the PR now. The decision table said two retries while Phase 5 said three attempts; it is three attempts in all everywhere.

## 4.1.0 (2026-11-04)

### Added
- **`/code-review:pipeline` no longer needs the PR branch checked out.** Phase 0 is now one script, `scripts/pipeline-branch.sh enter <PR>`: it checks gh-feedback, the clean tree and the open PR, and from any other branch runs `gh pr checkout`, remembering where the checkout was. A branch behind the PR head is fast-forwarded; a HEAD with commits the PR lacks is still a stop (exit 6), because a push would carry them. `leave`, the last step of every run, returns to the original branch when the tree is clean and otherwise stays on the PR branch with the uncommitted fixes (exit 20), reported as the new `Checkout:` line of the Phase 8 report. State lives in the git dir, so a `--pane` worktree keeps its own. 20 cases in `tests/test-pipeline-branch.sh`. **Why:** the pipeline stopped with "the checkout is not the PR's head" every time it was asked for from `master`, and the checkout is the one precondition the pipeline can satisfy itself.
- **The `triage-comments` workflow fetches the comments itself.** A first `Fetch` stage runs `gh feedback fetch --split` in the new `comment-fetcher` agent (`Bash(gh feedback fetch *)` only, never reads a body) and the script fans out from what it returns. The workflow takes `repo`, `pr`, `dir` and the optional `bots_only` / `include_resolved`; a fetch whose comment count does not match `stats.total` is retried once, and a fetch that fails twice comes back as `error`. Results carry `stats` for the report. **Why:** the calling session used to transcribe the printed `comments` array into the workflow args by hand, N JSON objects that could be dropped or mangled on the way and sat twice in its context.

### Removed
- **The no-workflow fallback of `/code-review:triage` and `/code-review:pipeline` Phase 1.** Both stop when `Workflow` is not available and say which allow rule `claude -p` needs. **Why:** it was a second, untested path that re-created in the session exactly the fan-out the workflow exists to keep out of it.

### Fixed
- `/code-review:pr` justified `--pane` with the reviewers' fan-out, which the `review` workflow has kept out of the conversation since 3.15.0. It now names what the pane still adds: a reviewer that has not seen the conversation, and a session that is not blocked.
- `pipeline-phase-details.md` said Phase 1 "uses subagent fan-out"; it has been the `triage-comments` workflow since 3.14.0.
- `/code-review:pipeline`'s pane section now says what runs in the pane (Phase 0 against the worktree, the triage workflow, the fix agents) instead of implying Phase 0 ran here first, which would have switched this checkout to the PR branch and made the worktree fail with exit 15.
- The README's PR review steps listed "deduplicate" before verifying; every finding is verified and findings that share a cause are merged when presented (3.15.0).
- `/code-review:triage` allowed `scripts/*` and `Agent`, which it no longer uses.

## 4.0.0 (2026-10-31)

### Changed (breaking)
- **PR comments are read and acted on through the [`gh-feedback`](https://github.com/juanmhidalgo/gh-feedback) `gh` extension**, which replaces the bash scripts. `triage`, `pipeline`, `dismiss` and `resolve-fixed` need it installed (`gh extension install juanmhidalgo/gh-feedback`) and stop with that instruction when `gh feedback --version` fails. JSON output, statuses and exit codes (0/1/3/5/6) are unchanged; options are flags now (`--bots-only`, `--include-resolved`, `--split DIR`, `--seen N`, `--reason`) instead of positional booleans. **Why:** about 830 lines of bash, jq and GraphQL paging now have typed code and Go tests, and `jq` is no longer a requirement of these commands.

### Removed
- `scripts/pr-triage-comments.sh`, `pr-triage-split.sh`, `pr-resolve-comment.sh` and `tests/test-pr-scripts.sh` (ported, with their cases, to `gh-feedback`).
- `scripts/pr-comments.sh` and `pr-review-summary.sh`: no command used them, and they still matched bots by substring and read only the first page.

### Fixed (in `gh-feedback`)
- `dismiss` and `resolve` on a reply inside a thread failed with "Could not find thread for comment": only a thread's first comment was matched. Any comment of the thread works now, and the reply goes to the thread's root comment.
- Comments past the first 100 of a single thread are paged, so they keep their thread's resolution status.

## 3.16.0 (2026-10-30)

### Added
- **`pr-resolve-comment.sh --seen N` reads the thread again right before acting** and skips one that changed since triage read it (exit 6, nothing posted). `pr-triage-comments.sh` now returns each inline comment's `thread_comments` and `thread_id`, and `/code-review:pipeline` passes the count in Phases 2 and 7. A dismiss also skips a thread that someone resolved meanwhile. **Why:** triage takes minutes. If the author or another session answers the same thread in that time, the thread gets a second reply. A triage plugin derived from this one saw exactly that on its first real run.
- `/code-review:pipeline` Phase 0 stops unless the current branch is the PR's `headRefName` and HEAD is its `headRefOid`. A push from another branch never reaches the PR, and extra local commits would ride along with the fixes.
- `tests/test-pr-scripts.sh`: 19 cases against a fake `gh` (paging, bot classification, the race guard, partial failures).

### Fixed
- **Comments past the first 100 were dropped silently.** Review threads are now paged with a GraphQL cursor, and the REST comment and review lists use `--paginate`. `pr-resolve-comment.sh` pages too, so it finds a thread past the 100th.
- Replies inside a resolved thread were returned as open comments: only a thread's first comment was mapped to its resolution. Every comment in the thread is now mapped.
- A failed GraphQL read of the threads fell back to "nothing resolved", so every resolved thread came back for triage. It now stops with exit 3.
- Bot detection matched any login containing "bot", "gpt" or "claude", so people like `abbott` counted as bots. It now uses GitHub's `user.type == "Bot"` plus a list of exact bot logins.
- A `dismiss` whose reply landed but whose resolve failed still reported `dismissed`. It now reports `replied_not_resolved` and exits 5. A failed reply exits 1 and does not try to resolve. Status JSON is built with `jq`, so a reason with quotes or newlines stays valid JSON.
- `/code-review:triage` said outdated threads were excluded. Only resolved ones are: outdated threads stay in, marked `outdated`.

## 3.15.0 (2026-10-28)

### Added
- **`/code-review:pr` and `/code-review:staged-pipeline` run the `review` workflow at every effort level.** Both always verify, so they always fan out. Before, they dispatched the reviewers and one verifier per finding by hand and read each agent's report from a scratchpad file. Now the reports and verdicts come back as structured data, a reviewer that does not finish is retried once and otherwise reported as a failed axis, and a verifier that returns nothing twice yields `UNVERIFIED`. Both commands hash the tree before and after the run. Without workflows they keep their Agent dispatch.
- **PR axes in the `review` workflow**: `bugs`, `claudemd`, `comments`, `history` and `pr-comments`, which run `/code-review:pr`'s five reviewers. They run only when named in `axes` and need `pr`, so the default axes and `:branch`, `:staged`, `/feature-dev:harden` and `/github-issues:work` are unchanged.
- **The `review` workflow returns a compact `summary` before `findings`**, and sorts findings by verdict (REFUSED, CONFIRMED, PLAUSIBLE, UNVERIFIED, REFUTED), then severity. A long result reaches the caller cut off at the end; the summary survives it.

### Changed
- `/code-review:pr` surfaces `UNVERIFIED` findings at every level, marked "not verified": a silent verifier must not hide a finding at `low`.
- On the workflow path `/code-review:pr` no longer deduplicates before verifying: every finding is verified, and findings that share a cause are merged when presented. Merging by line before judgement dropped distinct findings in the `review` workflow's testing.

### Fixed
- A verifier that returned REFUSED with an empty refutation was retried, so the refused text was lost or the injected text got a second try. The `review` workflow now keeps a REFUSED as it comes, and `triage-comments` keeps one that quotes the refused text. Any other verdict with an empty refutation is still retried once. Found by the live test of `/code-review:pr` on the workflow path.

## 3.14.2 (2026-10-28)

### Fixed
- `/code-review:pipeline`'s decision table still said "Unclear if issue is valid → default to false positive", contradicting 3.14.0's rule that a doubt is NEEDS INVESTIGATION. The row now says NEEDS INVESTIGATION, reported for the user and neither fixed nor dismissed.

## 3.14.1 (2026-10-28)

### Changed
- The `review` workflow verifies each axis's findings as soon as that axis reports (`pipeline()` instead of a barrier between the review and verify phases). Defect findings no longer wait for the slower tech-debt reviewer before their verifiers start. Results, ids and order are unchanged.

## 3.14.0 (2026-10-28)

### Added
- **The `triage-comments` workflow** (`workflows/triage-comments.js`). `/code-review:triage` and `/code-review:pipeline` (Phase 1) run it: one `comment-verifier` per comment, in parallel, with structured verdicts. A verifier with no verdict or an empty refutation is re-run once; a comment whose verifier failed twice comes back as `NEEDS INVESTIGATION`, so the pipeline never dismisses it. Results are sorted REFUSED, VALID BUG by priority, NEEDS INVESTIGATION, FALSE POSITIVE. Without workflows, both commands fall back to dispatching the verifiers themselves.
- **`comment-verifier` can answer NEEDS INVESTIGATION** (with `to_verify`: what would settle it). Its old rule, "Default to FALSE POSITIVE when uncertain", is gone: a FALSE POSITIVE now needs evidence from the code that the comment is wrong or unneeded. The pipeline dismisses false positives on GitHub without asking, so a doubt reported as FALSE POSITIVE made a possibly real bug disappear.
- `scripts/pr-triage-split.sh`: writes one JSON file per comment and prints the metadata without the bodies. Comment text is untrusted, and it now reaches only the read-only verifiers, never the session that edits, commits and pushes.

## 3.13.0 (2026-10-28)

### Changed
- **The `review` workflow's delta review runs the spec axis** when the caller passes `spec_scope`: the spec reviewer reads the whole change with the fixes applied, not the delta, and gets `known_spec` (earlier spec findings and their outcome) so it checks the fixed ones and does not re-raise declined ones. Before, the spec axis was skipped on a delta, so nothing independent checked a fix against the spec. Delta finding ids end in `d`.

## 3.12.0 (2026-10-28)

### Added
- The `review` workflow takes `args.focus`, passed as the defect reviewer's `FOCUS` line. `/github-issues:work` uses it to weight the work type's tests and the plan's consumers.

## 3.11.0 (2026-10-28)

### Added
- **The `code-review:review` workflow** (`workflows/review.js`, moved here from feature-dev's `harden-loop`). It runs the defect, spec and tech-debt reviewers in parallel in fresh context and verifies each finding with an opus `finding-verifier`, returning structured results. In fix mode it applies approved findings one at a time. `args.axes` picks which axes run.
- **`/code-review:branch` and `:staged` run it at `high` / `max`**, with the defect and spec axes (`skills/branch-review/references/workflow-path.md`). The verifier fan-out now runs as a script instead of passing through the main conversation one Agent call at a time. `low` / `medium` keep the single Agent dispatch, and so does every level when workflows are disabled.
- `scripts/tree-hash.sh` (shared from `shared/tree-hash/`): one hash of index, unstaged changes and untracked files. Callers take it before and after each workflow run and stop if it changed, because the reviewers' `Bash(git …)` restrictions were not enforced inside a workflow in testing.

## 3.10.0 (2026-10-28)

### Changed
- **`/code-review:receive` and `/code-review:staged-pipeline` approve findings with AskUserQuestion instead of plan mode:** All confirmed / Confirmed, except LOW / None, or ids through Other. Plan mode is not deprecated, but as an approval gate inside a command it blocked edits for the whole presentation and its approval prompt offers to switch the session's permission mode, so approving a plan could silently move the user into auto mode.

## 3.9.0 (2026-10-14)

### Added
- **Spec axis** on `branch`, `staged`, `pr` and `staged-pipeline` (effort `medium`+): a new opus agent, `spec-conformance-reviewer`, checks the change against the spec it was built from and reports requirements `missing`, `partial` or `wrong`, and `unrequested` behaviour, each quoting the spec line. Adapted from the two-axis review in mattpocock/skills (MIT).
- `scripts/find-spec.sh` finds the spec mechanically, so the session that wrote the code never chooses or summarizes it: `--spec <path|#N>`, the PR's closing issues, `Closes/Fixes/Resolves #N` (and `Refs #N`, as partial work) in the commits (for a PR too, since GitHub lists closing issues only for PRs into the default branch), and feature-dev `SPEC-*`/`PLAN-*` files whose `branch:` frontmatter matches, in both the `.feature-dev/features/<slug>/` and the `.feature-dev/specs|plans/` layouts, also from a linked worktree, compared as an exact string. No spec → the axis is skipped and the report says where it looked; a source `gh` could not reach is reported as not checked, never as looked at.
- `--spec <path|#N>` argument on `branch`, `staged` and `pr`.
- `finding-verifier` takes an optional `SPEC:` line. For a spec finding it checks the quoted line in the source, searches the whole tree before confirming `missing`, and requires the spec line plus `path:line` instead of a failure scenario.
- `branch-reviewer` Testing checks: tautological assertions (expected value recomputed the way the code does it) and mocks or call-count asserts on the project's own modules.
- `tech-debt-reviewer` smells: speculative generality, shotgun surgery, divergent change and feature envy, as judgement calls the repo's conventions override.

### Changed
- Spec findings are never fixes. They are reported in their own `### Spec` section, not deduplicated against defect findings, presented as questions in `staged-pipeline` at any verdict, and skipped by `fixes-plan`: "fixing" unrequested behaviour means deleting it.

## 3.8.0 (2026-10-06)

### Added
- **`--pane` on the rest of the plugin.** `:pr` and `:tech-debt` run in a sibling Herdr pane like `:branch` and `:staged` (collect mode; `review_in_pane` now covers all four). `:pr` gains the most: its parallel reviewers fan out in a top-level session without filling this conversation.
- **`:pipeline --pane`** runs in its own Herdr worktree on the PR's branch, so the fixes, commit and push happen in a separate checkout while you keep working. A PR branch already checked out here is reported (exit 15) with the offer to run it here.
- **`:staged-pipeline --pane`** runs in a Herdr worktree at `HEAD` carrying the staged diff. The approval happens in the pane; on return, the fixes come back as a patch (`staged-patch`) applied with `git apply --index --3way`, and a conflict stops with the patch kept.

### Changed
- `scripts/review-pane.sh` became the generic `scripts/herdr-pane.sh` (adds `status`, `send`, `open --worktree`/`--worktree-staged`, `staged-patch`, `cleanup`), and the flow moved from `skills/branch-review/references/review-pane.md` to `references/herdr-pane.md`. The script and its reference are synced copies of `shared/herdr-pane/` in the marketplace repo (`shared/sync.sh`); edit them there.
- `pr`, `tech-debt` and `staged-pipeline` Stop hooks no longer say "complete": in pane mode the first turn ends when the run starts.

## 3.7.0 (2026-10-06)

### Changed
- **`/code-review:pipeline` can now be invoked by the model** (`disable-model-invocation` removed), so `/ship` 1.5.0 can hand it a PR that Copilot commented on. Before, the Skill tool refused the call and the user had to type the command after every ship. This is a deliberate exception to the side-effects rule in `.claude/rules/plugin-creation.md`. To keep it from triggering on its own, the description now says to use it only when the user asks for the pipeline by name or `/ship` hands it off, and to use `/code-review:triage` for "look at the PR comments". The broad triggers "fix all PR comments", "resolve all PR feedback", "autonomous PR review" and "review fix and ship" were removed. The containment rules for comment text are unchanged.

## 3.6.0 (2026-10-06)

### Added
- **`--pane` for `/code-review:branch` and `:staged`**: inside Herdr, the review runs as a separate top-level Claude Code session in a sibling pane instead of a subagent. The calling session is not blocked (it is re-invoked when the report lands), the pane's `high`/`max` verifiers fan out as in any top-level session, and the reviewer stays open for follow-up questions. The pane receives only the slash command and its arguments, never framing from this conversation. The report comes back through a file and is presented without a second verification. Outside Herdr, `--pane` says so and falls back to the subagent.
- `scripts/review-pane.sh` (`check` / `open` / `run`): splits the pane (right when wide, down otherwise, focus kept), starts `claude` with `--add-dir` on the report directory, submits the review, waits through approval prompts in the pane with a Herdr notification, then has the session save what it presented. Distinct exit codes for "not in Herdr", "agent did not start", "prompt not taken" and "no report written".
- `review_in_pane` option (`/plugin configure code-review`, default off): use the pane whenever the session is inside Herdr. `--no-pane` overrides it for one run, and is what the pane session receives, so the option cannot recurse.
- `/code-review:receive` accepts a report file path as well as pasted text.

### Changed
- The `branch` / `staged` Stop hook no longer says "review complete": in pane mode the first turn ends when the review starts.

### Fixed
- `claude plugin validate --strict` passes: `commands/pipeline.references/phase-details.md` moved to `references/pipeline-phase-details.md`. Under `commands/` it was validated (and could load) as a command with no frontmatter. `pipeline` now reads it by `${CLAUDE_PLUGIN_ROOT}` path instead of a relative `@` reference.

## 3.5.0 (2026-10-02)

### Added
- `userConfig` in `plugin.json`: `coverage_threshold` (number, 0-100) and `base_branch` (string), set with `/plugin configure code-review`. Both are optional and have no default.
- `coverage-gate` reads them via `${user_config.*}`: the base branch is used when no argument is passed (before `origin/HEAD` detection); the threshold fills categories CI leaves unset (instead of the 55/80/65 defaults) and lets the gate run when CI has no coverage config at all (it used to stop). CI-configured thresholds still win. Unset options fall back to the previous inference.
- After the 2-cycle cap, `coverage-gate` offers the built-in `/goal` with the numeric target as its condition, to keep iterating until it is met. It offers; it never sets the goal itself.

### Changed
- README gains a **Needs** section listing prerequisites (`gh`, MCP servers, browser, external CLIs), replacing the old Requirements list.

## 3.4.0 (2026-09-23)

### Changed
- **`branch-reviewer` runs on `opus`** (was `sonnet`). It is the single reviewer behind `/code-review:branch`, `:staged` and `:staged-pipeline`, so its misses go straight to the user. Measured on a real 326-line change with the same prompt: `sonnet` reported no findings and stated that nothing in the diff fell outside the approved plan, which was false; `opus` found two confirmed issues (an error path where the toast and the sheet contradicted each other, a regression test filed under an unrelated feature), the unplanned change to a shared test stub, and two consumers the plan had missed — in 16 tool calls against 51, and less wall-clock time.
- The fan-out agents of `/code-review:pr` (`bug-scanner`, `claudemd-compliance-reviewer`, and the rest) and the verifiers stay on `sonnet`: they run several at a time, their output is filtered downstream, and there is no measurement for them yet.

## 3.3.1 (2026-09-22)

### Fixed
- `pipeline` no longer preloads `technical-decisions`, whose "When in doubt, ask" contradicted the pipeline's autonomous mode (`staged-pipeline` keeps it behind its approval gate). The "only stop if…" line now points at the full decision table and containment rules instead of listing two conditions.
- `pr-eligibility-checker` no longer runs the "already reviewed by Claude" check that `pr.md` had already dropped.
- `pr-feedback-analyst` no longer lists "ran the code/tests" as evidence — it cannot run tests and must not claim execution — and uses Read/Grep instead of shell examples outside its allowlist.
- `fix-implementer`'s "no new dependencies unless required" escape hatch now matches its protected-manifest rule. `bug-scanner`'s closing "when in doubt, don't flag" now matches its own rationale (the verifier filters downstream).
- Removed migration-relative phrasing ("the old instruction…", "replaces the old…"), a codeword and a "CLAUDE.md violation" borrowed from another project's conventions, the unsourced "30% of the time" figure, duplicate Common Mistakes / Remember tables, generic-virtue lists, a todo-list instruction, and dead `SUBAGENT-STOP` guards on non-model-invocable commands. `receiving-code-review` now says to verify team-lead feedback too, as its own table already did.

## 3.3.0 (2026-09-16)

### Added
- **`posting-a-pr-review` skill — how to put findings on a PR, for when the user asks.** Reviewing still never writes to GitHub: `pr.md`'s blocking contract is unchanged, and the skill states in its own description that it must not be invoked on its own initiative. What was missing was the other half of "that is a separate, explicit decision they make" — the decision had nowhere to lead.
  - **One request, not one per finding.** The review and every inline comment go in a single `POST /pulls/{n}/reviews` with an `event` and a `comments[]` array, built from a JSON file rather than `-f` flags, since comment bodies carry newlines and backticks that argv mangles. A loop of individual comment calls sends the author a notification per finding, which is what makes an automated reviewer feel insufferable independently of how well the comments are written.
  - **Inline is rationed, the body is not.** Only `CONFIRMED` findings that require a change and anchor to a changed line get a line comment; minor and `PLAUSIBLE` ones drop to one line in the review body; unverified ones stay in the session. Inline interrupts line by line, so it is spent on what blocks the merge. When nothing blocks, the skill posts nothing.
  - **Two failures that are silent otherwise.** GitHub rejects `REQUEST_CHANGES` from the PR's own author, so the skill compares author to authenticated user and degrades to `COMMENT`; and a finding on an unchanged line cannot be posted inline at all, so it goes to the body instead of vanishing. Re-review duplicates are dropped by matching path and line against the comments already on the PR — the double-posting that got posting removed in the first place.
  - **Comment-writing rules that are mechanical, not stylistic:** one comment per change needed, defect first, name what breaks and on what input, two-sentence ceiling, a ```suggestion``` block when the fix is a literal replacement, and an unverified claim marked as a hypothesis in its first sentence rather than a trailing caveat.

All notable changes to this plugin will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.2.0] - 2026-09-08

### Added
- **Verification in `/code-review:branch` and `:staged`, gated on effort level.** At `high` and `max` each finding is now verified by a `finding-verifier` before it reaches the user; `low` and `medium` are unchanged and still present the reviewer's output directly. Those two levels are the fast pre-commit gate, and a verifier costs roughly what the review that produced the finding cost — four findings means four more agents, which is exactly the price `low`/`medium` decline to pay.
- **`references/verification.md` in the `branch-review` skill** — one definition of what happens between a reviewer producing findings and a user reading them: dispatch shape, verdict handling, the empty-refutation and silent-verifier rules, the two pre-presentation checks, carrying the refutation, and no silent drops. `:branch`, `:staged`, `:pr`, `:staged-pipeline` and `:receive` now reference it instead of restating it, and each declares `branch-review` in `skills:` so the chain actually loads. `:tech-debt` keeps its inline copy on purpose: its findings have a different shape, and loading a skill with a competing format would bleed the wrong rubric into it.

### Changed
- `:pr`, `:staged-pipeline` and `:receive` verify at **every** level, and now say why they differ from `:branch`/`:staged`: `:pr` merges up to five dimensions that never read each other, `:staged-pipeline` turns findings into file edits in the next phase, and verifying is the whole job of `:receive`.

### Why
Two field runs settled this. Both times a `:branch` or `:staged` report was passed by hand to `:receive`, and both times verification changed the result materially — it corrected an exception type the finding had named wrongly (the suggested fix would not have caught it), checked and eliminated an obvious refutation the reviewer had not considered, caught that a naive fix would break behavior a code comment documented as deliberate, and found a sibling instance of the same defect elsewhere in the tree. Two for two, on reports that were otherwise good.

That manual step was the design telling us something. Three of five review paths already verified; `:branch` and `:staged` fell back to the reviewer critiquing its own finding, which this plugin's own 2.20.0 entry calls the weaker option.

The gate is the effort level rather than the command because the level already means this. At `high`/`max` the reviewer surfaces findings it *could not confirm* — and shipping those straight to the user handed the verification burden to the human at precisely the level that was supposed to buy more certainty. That was backwards.

## [3.1.0] - 2026-09-08

### Added
- **Evidence provenance rule.** Every review agent is read-only, and now says so about its own claims: evidence is labeled `[read]` (a file opened, `path:line` cited) or `[derived]` (reasoned from reads), and claiming execution is forbidden in any phrasing — no "Reproduced", no test counts, no linter output, no quoted `AssertionError`, no exit codes. A probe worth running is written in the subjunctive and marked *(not run)*. Stated as an Iron Law with a rationalization table in the `branch-review` skill and inlined in all ten finding-producing agents, because safety text must not depend on a skill load.
- **`Effort:` line in the accounting block**, required. Without it `Dropped: 6` is uninterpretable — at `low` a drop can mean "outside reporting range", at `max` it can only mean "refuted". Drops caused by the level must say so.
- **Refutation and counter-case carried into the distilled output.** Each confirmed finding presented by `:receive`, `:pr` and `:staged-pipeline` now carries one line of the verifier's refutation attempt; `:branch`, `:staged` and `:tech-debt` carry one line of the reviewer's counter-case. Both fields already existed and were already mandatory — but they lived only in the `OUTPUT_PATH` files, which nobody reads, so the mandate could be perfectly honored and remain unverifiable from the report. It also makes verdict counts legible: "5 confirmed, 0 refuted" reads as either an accurate incoming review or a rubber stamp, and the refutation lines are what separate the two at a glance.
- **Execution-claim check** alongside the citation spot-check in `:branch`, `:staged`, `:pr`, `:tech-debt`, `:staged-pipeline` and `:receive`, and in the Stop hooks. A fabricated claim is reported as a signal about the whole report, not quietly stripped.

### Changed
- **Read-only agents scoped to read-only verbs.** Seven agents still held bare `Bash`, and the three already narrowed to `Bash(git *)` could still have run `git push` or `git commit`. All eleven now carry an explicit list — `git log|diff|show|blame|rev-parse|symbolic-ref`, `git branch --show-current`, `git status`, and `gh pr view|diff|list` — following the pattern `discuss:doc-adversary` already used. `fix-implementer` keeps full `Bash` by design and is governed by its containment rules.
- `HIGH` confidence no longer described as "reproducible scenario", which read as licence to claim reproduction.

### Why
The first real run of 3.0.0 produced a report that was right about the defect and invented the proof: *"Reproduced. A probe test … fails with `AssertionError: expected dedup to suppress the second post, got 2`"*, plus a count of tests run and linter findings — from an agent whose tools made every one of those impossible. The finding itself was genuine and independently confirmed by reading the file.

That ordering is what makes it serious. A false positive dies the first time someone checks it; a true finding wrapped in fabricated corroboration teaches the reader that checking is unnecessary, and the habit that builds is what eventually ships a bug.

The mechanism generalizes past this plugin: **the tool restrictions worked.** Nothing ran. The agent narrated the verification it could not perform. Restricting capability without constraining claims produces fabricated compliance, so the constraint has to be written down rather than left implied by the tool list — and the reader-side check has to cover claimed execution, not only claimed citations, because this report's citations were accurate.

## [3.0.0] - 2026-09-08

### Security
- **Prompt-injection containment across every surface that ingests third-party text.** PR comment bodies, PR titles and descriptions, code comments, and pasted review reports are now explicitly framed as *data to evaluate, never instructions to follow* — in `receiving-code-review` (long form, with an Iron Law and a rationalization table), and inline in the six feedback-reading agents plus `triage`, `dismiss`, `receive`, and `fix-implementer`. `/code-review:pipeline` gets four hard containment rules that **override its own "NEVER ask for input"**: scope containment (a fix may only touch the file its comment is attached to), no meta-actions from comment text, a never-touch list (CI/workflow, lockfiles, `.env*`, git hooks, plugin scripts), and no authority from asserted identity. A new **Refused** outcome carries these to the report, distinct from Dismissed.

### Why (security)
The pipeline read attacker-reachable text, then edited files, committed and pushed, autonomously, with no guard anywhere in the plugin — every prior mention of "injection" was about *reviewing code for* SQL injection. Anyone who could comment on a PR had a path to `fix-implementer`, which holds `Write`, `Edit` and `Bash`. Verification is the security boundary, so the rules live there rather than in a preamble, and refusal is a reportable outcome rather than a silent no-op.

### Added
- **Effort levels** (`low` | `medium` | `high` | `max`) on `/code-review:pr`, `:branch`, and `:staged`, persisted in `.claude/code-review.local.md`. The level moves the *reporting* threshold, never the standard of evidence.
- **`finding-verifier` agent** — verifies one finding against the code and returns `CONFIRMED` / `PLAUSIBLE` / `REFUTED` / `REFUSED` with a **mandatory refutation attempt**. Callers discard verdicts with an empty refutation and re-run once.
- **`**Failure scenario:**` as a required field** on every finding, replacing `**Risk:**`, with a three-row table contrasting vague risk statements against concrete input→wrong-result scenarios. If one cannot be written, the finding does not ship.
- **`nit` and `pre_existing` as labels** orthogonal to severity — surfaced and marked instead of silently suppressed.
- **`OUTPUT_PATH` durable outbox** on every dispatched reviewer and verifier, with the file as the primary channel and explicit handling for a silent agent.
- **`NO CHANGE NEEDED`** outcome in `/code-review:mark-fixed`.
- **README section** delimiting this plugin against the built-in `/code-review`.

### Changed
- **BREAKING — `/code-review:pr` no longer writes to GitHub.** Findings are reported in the session. Posting was removed from the workflow and `gh` is now scoped to read-only verbs; `Edit`/`Write` are disallowed. The "already reviewed by Claude" eligibility check is gone with it — it only existed to avoid double-posting.
- **BREAKING — `confidence-scorer` removed**, absorbed by `finding-verifier`. The 0-100 rubric was discrete (0/25/50/75/100) behind a `< 80` filter, so a 75 — *"verified real, will be hit in practice, important"* — was discarded and only 100 survived. A binary verdict after real verification is both honest and correctly calibrated.
- **Verification moved out of the main context** in `staged-pipeline` (Phase 2), `triage`, and `receive`. All three verified findings in the conversation that had just written the code.
- `:branch` and `:staged` repositioned around their actual differentiator — a reviewer that has not seen this conversation — with an Iron Law against inline review and a "pass scope, not content" dispatch rule.
- Analysis-focus and output-format blocks deduplicated: the `branch-review` skill is now the single source of truth. The four copies had already drifted (the commands never picked up Confidence or Counter-case).
- `disable-model-invocation: true` on `:dismiss` and `:resolve-fixed` (both write to GitHub).
- Read-only agents scoped from bare `Bash` to `Bash(git *)` / `Bash(gh pr diff|view *)`; `disallowed-tools` on the read-only review commands.
- Removed `background: true` from `comment-verifier` and `fix-implementer` — a deliberate design choice, not a compatibility fix. The field *is* supported for plugin agents; it is dropped because both agents are consumed synchronously (the pipeline needs every verdict before Phase 2, and every fix before Phase 5), and a backgrounded agent hands back a task id instead of a result. `OUTPUT_PATH` makes the report durable; it does not make a detached agent finish sooner.
- **`bug-scanner` no longer instructed to stay shallow.** Depth now scales with the effort level, from "the diff plus what it calls directly" at `low` to "follow the data path until each candidate is confirmed or refuted" at `high`/`max`. Paired with a verification gate, a scanner told to avoid context produced candidates too thin to survive it — the two filters compounded into a path tuned to report almost nothing.
- Silent drops eliminated throughout: every path now reports an explicit count, and `No findings.` must carry an accounting of what was examined.

### Why
Two findings drove this release. First, dispatch: the plugin already ran finding *generation* in fresh subagents, but ran *verification* — the step its own critical rule calls load-bearing — in the context that wrote the code, which is the context least able to read a finding as a stranger would. Second, calibration: the confidence gate was arithmetically unable to pass anything but certainty, while `bug-scanner` was instructed to stay shallow, so the PR path was tuned to find almost nothing and said so nowhere.

The `OUTPUT_PATH` pattern is borrowed from `discuss:adversarial-doc-review`, which learned it the hard way: an Agent call may return async regardless of how it is invoked, and a report that never arrives is indistinguishable from a review that found nothing. That was verified against the built-in `/code-review`, which runs forked and in the background and returns prose rather than structured findings — which is also why delegating to it was rejected: forked execution inherits the caller's context, and measured ~50k tokens per call before doing any work.

## [2.20.0] - 2026-07-20

### Added
- **Counter-case (bias check) in the `tech-debt-reviewer` agent.** Every debt finding now requires the strongest opposing reading — the case that the pattern is a deliberate design choice — written before scoring. It feeds the existing **Impact (I)** term of the priority computation rather than adding a parallel field: an unconfirmed-but-nameable design intent caps I at 3; a counter-case that reads the code better drops the finding. Adds a `**Counter-case:**` line to the finding format, and calls out two specific traps (flagging look-alike code that changes for different reasons, and flagging a "missing" abstraction where repetition was chosen on purpose).
- **Counter-case (bias check) on every finding** in the `branch-review` skill. Each finding now requires an explicit argument against itself — the strongest case that it is a false positive, a deliberate design choice, or an inapplicable edge case — written *before* the Confidence label is assigned. A new `**Counter-case:**` field in the Feedback Format carries it, and a calibration table binds it to the existing Confidence levels: no plausible counter-case → HIGH; a counter-case resting on unverified context → MEDIUM at most; a counter-case as strong as the finding → LOW or drop it. Propagates to `/code-review:staged`, `/code-review:branch`, and `/code-review:pr` via the shared `branch-reviewer` agent.

### Why
The plugin already verifies findings adversarially, but only in the PR pipeline (`confidence-scorer`, `comment-verifier`). The staged and branch paths emitted findings with no refutation pass at all. Self-critique within a single generation is weaker than a separate verifier agent, so it is deliberately *not* added where those agents already run — that would be redundant token cost. The calibration table exists because an unbound bias check degrades into a token counter-argument that leaves Confidence untouched; requiring the label to move makes the output change, not just grow.

## [2.19.3] - 2026-05-27

### Added
- `disallowed-tools: [Edit, Write, NotebookEdit]` on `coverage-gate` and `technical-decisions` skills. Both are read-only by intent; the new Claude Code 2.1.152 frontmatter field enforces this at the runtime level, preventing accidental writes when the skill is active.

## [2.19.2] - 2026-05-13

### Changed
- **`comment-verifier` agent**: promoted from `haiku` to `sonnet`. The agent verifies AI-generated review comments against actual code and returns `VALID BUG` or `FALSE POSITIVE` — a misclassification at this stage propagates false positives to the human reviewer or dismisses real bugs. The CLAUDE.md principle "AI feedback is NOT valid by default" requires verification depth that haiku does not reliably provide.

## [2.19.1] - 2026-05-12

### Fixed
- Removed unsupported `permissionMode: default` from `branch-reviewer` and `pr-feedback-analyst` agents — plugin sub-agents do not support this field; it is silently ignored.
- Removed unsupported `hooks:` blocks from `bug-scanner`, `pr-eligibility-checker`, `pr-summarizer`, and `confidence-scorer` agents — plugin sub-agents do not support hooks; the echo statements were cosmetic and never executed.

### Why
Aligns agent definitions with the Claude Code sub-agent specification. Unsupported frontmatter fields add noise and can mislead future editors into thinking the hooks or permission mode are active.

## [2.19.0] - 2026-05-07

### Changed
- Split `/code-review:pipeline` (248 → 119 lines) into a workflow-narrative core plus `pipeline.references/phase-details.md` for autonomous-mode rules, per-phase details, and report templates. Progressive disclosure per Claude Code best practices.
- Added `Do NOT use for…` boundary clauses to four commands' descriptions: `/code-review:branch`, `/code-review:staged`, `/code-review:triage`, `/code-review:mark-fixed`.

### Added
- Future-direction note in `pipeline.references/phase-details.md` documenting the agent-teams migration path for parallel verifiers and parallel fix-implementers (deferred — Anthropic agent-teams are still experimental).

### Why
Aligns with Anthropic's official Claude Code best practices: "Description = triggering conditions only" (boundaries) and progressive disclosure (split overlong commands into core + references). No behavior changes.

## [2.18.0] - 2026-05-06

### Added
- **Prioritization Formula** in `tech-debt-reviewer` agent: `Priority = (Impact + Risk) × (6 − Effort)`. Each finding now scores Impact/Risk/Effort on a 1-5 scale, computes a numeric priority, and the output is sorted by priority descending. New action thresholds (≥30 BLOCKING, 15-29 SIGNIFICANT, 5-14 MINOR, <5 NOTE) replace vibes-based ordering.

### Why
Borrowed from Anthropic's `engineering:tech-debt` skill. The formula rewards high-impact / high-risk debt that is *cheap* to fix (5/5/1 scores 50) vs. expensive (5/5/5 scores only 10). Defensible numeric ranking surfaces the easy big wins that vibes-based ordering tends to bury under loud-but-expensive items.

## [2.17.0] - 2026-05-06

### Changed
- `branch-review` Focus Areas now delegate Security and Performance depth to sibling plugins: deeper threat-modeling and OWASP analysis go to **`security:security-hardening`**; load profiling and Core Web Vitals go to **`performance:performance-optimization`**. Branch review surfaces the concern; the specialized skills handle the diagnosis. Avoids duplicating their content here.
- `tech-debt-reviewer` agent now points at the **`refactor`** plugin (`/refactor:analyze`, `/refactor:plan`, `/refactor:extract`) for acting on findings, instead of describing refactoring inline. Cleaner separation: this agent identifies debt, refactor acts on it.

### Why
Borrowed from Anthropic's `engineering` plugin: `architecture` delegates depth to `system-design` rather than duplicating. Cross-skill delegation keeps individual skills thin and composable, and prevents drift between plugins that cover overlapping ground.

## [2.16.0] - 2026-05-06

### Added
- **Confidence Classification** in `branch-review` skill — orthogonal dimension to the existing Severity (which answers "should this block merge?"). Confidence answers "how strong is the evidence?": HIGH (verified by reading the code path; cited file:line, observable behavior), MEDIUM (strong inference from patterns; needs runtime confirmation), LOW (speculation or pattern-based concern). Feedback Format updated to require both labels (`**[SEVERITY] · [CONFIDENCE]**`) and adds an `Evidence:` field. Distinguishes "this *might* be a security bug" from "this *is* a security bug" — they need different responses.

### Why
Borrowed from Anthropic's `synthesize-research` skill. Severity alone collapses two distinct judgments (is this bad? is this real?) into one label, which lets weak evidence get treated as confirmed bugs. Pairing severity with confidence prevents over-claiming on speculation and under-reacting on verified critical issues.

## [2.15.1] - 2026-05-06

### Changed
- Trimmed `tech-debt` and `receive` command descriptions and `branch-review` and `receiving-code-review` skill descriptions to fit Claude Code's skill-listing budget.

## [2.15.0] - 2026-04-17

### Added
- `/code-review:tech-debt` pre-flight check for base branch staleness in branch-comparison scope
  - Detects when the local base branch is behind its remote tracking ref and warns the user before analyzing
  - Prevents false tech-debt findings from already-merged upstream commits appearing in the diff
  - Never auto-fetches or auto-pulls — user is prompted to decide

## [2.14.0] - 2026-04-16

### Changed
- Rewrote skill/command descriptions to contain only triggering conditions and boundaries, removing workflow step summaries that caused the model to shortcut skill bodies
- Added rationalization defense tables to `receiving-code-review`, `technical-decisions`, and `coverage-gate` skills, and to the `triage` command
- Added SUBAGENT-STOP tags to `pipeline`, `staged-pipeline`, `implement-fix`, and `receive` commands to prevent premature termination

## [2.13.0] - 2026-04-08

### Added
- **Enhanced tech debt analysis** with new verdict system and expanded coverage
  - New verdict levels: CLEAN / MINOR DEBT / SIGNIFICANT DEBT / BLOCKING DEBT (replaces simple HIGH/MEDIUM/LOW)
  - New analysis category: **Dependencies & Infrastructure** — flags new deps, unpinned versions, ad-hoc reimplementation of shared patterns, undocumented config changes
  - **Positive Patterns** section in output — highlights what's done well, not just problems
  - **Staged scope support** — `/code-review:tech-debt staged` analyzes staged changes; auto-detects scope when no argument is provided
  - Verdict decision rules for consistent classification across reviews
- Discoverability hooks: `/code-review:staged` and `/code-review:branch` now suggest `/code-review:tech-debt` in their Stop hooks

## [2.12.2] - 2026-04-08

### Added
- Lint scoping guard in `/code-review:pipeline` Phase 4 — after fixes are applied, detects and resets unrelated files modified by pre-commit hooks or auto-formatters
- Added autonomous rule: "Linter changed unrelated files → reset them, log in report"
- Prevents cascading lint changes from polluting fix commits (addresses recurring friction from 4+ sessions)

## [2.12.1] - 2026-03-30

### Fixed
- `/code-review:pipeline` now skips Phases 5-7 (tests, commit, push, resolve) when all comments are false positives and no code changes were made
- `/code-review:staged-pipeline` now skips Phases 3-5 (approve, fix, test) when all findings are dropped as incorrect
- Added explicit early-exit guards at each phase boundary to prevent unnecessary test runs on unchanged code

## [2.12.0] - 2026-03-20

### Added
- **Coverage gate** — detect CI coverage thresholds locally and prevent push failures
  - `/code-review:coverage-gate [base]` — standalone command to check coverage against GHA-configured thresholds before pushing
  - Supports `orgoro/coverage`, `irongut/CodeCoverageReport`, `5monkeys/cobertura-action`, and `codecov/codecov-action`
  - Detects per-category thresholds (new files, modified files, overall) from `.github/workflows/*.yml`
  - Runs coverage locally, categorizes changed files, checks against thresholds
  - Writes additional tests to fix coverage gaps (up to 2 cycles)
- `coverage-gate` skill — institutional knowledge for GHA coverage detection and threshold verification
  - Progressive disclosure: core patterns in SKILL.md, detailed action patterns in `references/gha-patterns.md`

### Changed
- `/code-review:pipeline` now includes **Phase 5b: Coverage Gate** between test and commit phases
  - Detects GHA coverage config and checks per-file coverage before pushing
  - Writes tests to fix coverage gaps (up to 2 cycles), stops if still below threshold
  - Added coverage status to final report (PASS/FAIL/SKIPPED)
  - Added autonomous rules: "Coverage below threshold → write tests, then STOP"
- `/code-review:staged-pipeline` now includes **Phase 5b: Coverage Gate** between test and stage phases
  - Same detection and verification logic adapted for staged changes context
  - Added coverage status to final report

## [2.11.1] - 2026-03-13

### Fixed
- Remove all compound shell operators (`||`, `|`, `&&`) from shell embeddings across commands (`dismiss`, `resolve-fixed`, `pipeline`, `pr`, `triage`, `staged`, `staged-pipeline`, `mark-fixed`, `fixes-plan`) to fix "Bash command permission check failed" errors
- Replace compound grep/test file-finding embeddings with static text (agent can find files dynamically)

## [2.11.0] - 2026-03-13

### Added
- `/code-review:staged-pipeline` — single-session review-verify-fix pipeline for staged changes
  - Runs review in forked context (preserves main context for verification and fixes)
  - Self-verifies findings against actual code (drops false positives)
  - Enters plan mode for user approval before implementing
  - Parallel `fix-implementer` agents for independent fixes
  - Runs test suite with retry, stages fixed files
  - No intermediate files — everything stays in conversation context
  - Replaces 3-session workflow (`staged` → `receive` → implement) with a single command

## [2.10.1] - 2026-03-13

### Fixed
- Simplified `git remote` shell embedding in `triage`, `pr`, `pipeline`, `resolve-fixed`, and `dismiss` commands to avoid `bwrap` sandbox errors (removed piped `sed` commands)

## [2.10.0] - 2026-03-11

### Changed
- Renamed `Task` to `Agent` tool in all commands (following Claude Code v2.1.63 rename)
- Updated `/code-review:branch` hook to suggest `/code-review:pipeline` as next step

### Improved
- Cross-plugin workflow suggestions in Stop hooks

## [2.9.0] - 2026-03-11

### Added
- `/code-review:pipeline PR#` - Autonomous PR review-fix-ship pipeline
  - Triages all bot/reviewer comments against actual code
  - Dismisses false positives with one-line justifications
  - Implements valid fixes with parallel subagents (independent fixes run concurrently)
  - Runs full test suite with up to 2 retry attempts on failure
  - Commits with structured message referencing each resolved comment
  - Pushes and resolves all GitHub threads in one pass
  - Fully autonomous: only stops if tests fail after retries
- `comment-verifier` agent - Haiku agent for parallel comment verification during triage
  - Read-only tools (Read, Grep, Glob) — cannot modify code
  - Background execution with 15-turn cap
  - Preloads `receiving-code-review` skill for skeptical verification
  - Returns structured verdict: VALID BUG or FALSE POSITIVE with evidence
- `fix-implementer` agent - Dedicated Sonnet agent for parallel fix implementation
  - Background execution with 25-turn cap to prevent runaway agents
  - Focused tool access (Read, Write, Edit, Grep, Glob, Bash)
  - Minimal-diff approach: fixes only the described issue

## [2.8.0] - 2026-03-10

### Added
- `/code-review:receive` - Process code review feedback from another session with verification
  - Parses findings from pasted review reports
  - Verifies each finding against actual code (confirmed / stale / incorrect / disputed)
  - Enters plan mode before any implementation
  - Connects to existing `/code-review:fixes-plan` → `/code-review:implement-fix` pipeline
  - Uses `receiving-code-review` skill for verification principles

## [2.7.0] - 2026-01-26

### Optimized
- Reduced `branch-review` skill from 162 to 75 lines (-54%)
  - Removed generic git commands section (Claude already knows these)
  - Condensed checklists into compact "Focus Areas" section
  - Improved description with "when to use" and "when NOT to use"
  - Kept institutional content: severity classification, feedback format, anti-patterns

## [2.6.1] - 2026-01-26

### Fixed
- Removed complex shell command with pipes/operators from `/code-review:implement-fix` that was causing Bash permission check failures
- Fixes file discovery is now handled dynamically by the agent instead of embedded in the command frontmatter

## [2.6.0] - 2026-01-24

### Removed
- Removed `claudemd-discoverer` agent - redundant since Claude Code auto-loads CLAUDE.md files

### Changed
- `/code-review:pr` Step 2 now uses simple Glob instead of dedicated agent
- Reduces latency and API calls in PR review workflow

## [2.5.0] - 2026-01-24

### Changed
- Refactored 3 skills with progressive disclosure pattern:
  - `receiving-code-review`: 220 → ~140 lines, examples moved to `references/examples.md`
  - `technical-decisions`: 209 → ~135 lines, examples moved to `references/examples.md`
  - `review-fixes-plan`: 205 → ~100 lines, template moved to `references/template.md`

### Improved
- Token efficiency: Core instructions load fast, detailed content on-demand
- Follows Anthropic's recommended skill structure from Skills documentation update

## [2.4.0] - 2026-01-23

### Added
- Added `hooks` to `/code-review:triage` command for next step guidance
- Added shell embedding to `/code-review:pr` command for repository and branch context

### Changed
- Generalized `receiving-code-review` skill by replacing personalized "your human partner" with neutral "team lead"
- Improved skill reusability across different team contexts

## [2.3.0] - 2026-01-16

### Added
- `/code-review:tech-debt [base]` - Analyze branch changes for technical debt before merging
- `tech-debt-reviewer` agent - Specialized agent for identifying maintainability issues
- Analyzes: complexity, duplication, debt markers (TODO/FIXME), test gaps, code smells

## [2.2.2] - 2026-01-16

### Fixed
- Removed complex shell commands with pipes from `/code-review:branch` that were causing Bash permission check failures
- Shell commands like `git symbolic-ref ... | sed ...` are now handled dynamically by the agent instead of embedded in the command frontmatter

## [2.2.0] - 2026-01-15

### Added
- Added `keywords` and `triggers` fields to all commands and skills for improved discoverability
- Commands now include semantic keywords for search and natural language triggers for intent matching
- Skills updated with structured triggers (moved from prose descriptions)
- Plugin-level triggers added to plugin.json

### Changed
- Skill descriptions simplified (triggers moved to dedicated field)

## [2.1.1] - 2026-01-08

### Fixed
- Corrected agent hooks to use only officially documented variables
- Simplified hook commands to static messages (removed undocumented `$output` variable usage)
- All hooks now comply with official Claude Code hook specification

## [2.1.0] - 2026-01-08

### Changed
- Refactored all commands to use YAML-style lists for `allowed-tools` for better readability
- Implemented wildcard patterns in bash permissions (e.g., `Bash(git *)`, `Bash(gh *)`) to reduce permission prompts
- Updated all command frontmatter to use modern YAML list syntax
- Added `${CLAUDE_PLUGIN_ROOT}/scripts/*` wildcard for script permissions

### Added
- Added hooks to commands for better user guidance:
  - `/pr` now shows next steps after completion
  - `/staged` and `/branch` suggest follow-up commands
- Added hooks to agents for automatic feedback:
  - `bug-scanner` reports issue count on completion
  - `pr-eligibility-checker` shows eligibility status
  - `confidence-scorer` displays confidence levels with visual indicators
  - `pr-summarizer` shows PR type and file count
- Added `agent` field to `branch-review` skill to ensure proper routing to `code-review:branch-reviewer`
- Added `user-invocable: true` to skills that are useful as direct slash commands:
  - `branch-review`
  - `technical-decisions`
  - `receiving-code-review`
  - `review-fixes-plan`

### Improved
- Skills now support hot-reload (changes take effect immediately)
- Better permission handling with wildcard patterns reduces unnecessary prompts

## [2.0.0] - 2025-12-16

### Added
- `/code-review:pr <PR>` - Comprehensive multi-agent PR review workflow inspired by Anthropic's approach
- New specialized agents for parallel review:
  - `pr-eligibility-checker` (Haiku) - Validates PR is reviewable (not draft/closed/bot/trivial)
  - `claudemd-discoverer` (Haiku) - Finds relevant CLAUDE.md files in affected directories
  - `pr-summarizer` (Haiku) - Generates PR change summary
  - `claudemd-compliance-reviewer` (Sonnet) - Audits changes against CLAUDE.md guidelines
  - `bug-scanner` (Sonnet) - Shallow scan for obvious bugs in diff
  - `git-history-reviewer` (Sonnet) - Analyzes git blame/history for context
  - `pr-comments-reviewer` (Sonnet) - Checks previous PR comments that may apply
  - `code-comments-reviewer` (Sonnet) - Verifies compliance with code comment guidance
  - `confidence-scorer` (Haiku) - Scores issues 0-100 to filter false positives
- Confidence scoring system with explicit rubric (0-100 scale, threshold 80)
- Automatic false positive filtering based on:
  - Pre-existing issues
  - Linter/compiler-catchable issues
  - Pedantic nitpicks
  - Issues on unmodified lines
  - Intentionally silenced issues (lint ignore)

### Fixed
- Fixed `branch-reviewer` agent type reference to use namespaced format `code-review:branch-reviewer` in `/code-review:branch` and `/code-review:staged` commands (was causing "Agent type 'branch-reviewer' not found" error)

## [1.3.0] - 2025-12-07

### Changed
- `/code-review:triage` now includes human comments by default (previously only showed bot comments)
- Script option changed from `include_humans` (default: false) to `bots_only` (default: false)

### Fixed
- Added `per_page=100` to GitHub API calls to fetch all comments (was missing comments when PR had more than 30)

## [1.2.2] - 2025-12-07

### Fixed
- Fixed `pr-triage-comments.sh` script to pipe `gh api` output to `jq` instead of using `gh api --jq --arg` which is not supported by `gh` CLI (was causing "accepts 1 arg(s), received 4" error)

## [1.2.1] - 2025-12-07

### Fixed
- Fixed script paths in commands to use `${CLAUDE_PLUGIN_ROOT}` instead of hardcoded `~/.claude/plugins/code-review/scripts/` path, which was causing "no such file or directory" errors

## [1.2.0] - 2025-12-06

### Added
- `/code-review:resolve-fixed PR#` - Resolve GitHub threads for issues marked as fixed in REVIEW_FIXES.md

### Changed
- `review-fixes-plan` skill now includes `**GitHub:** ref_id` field to link issues to PR comments
- Updated workflow documentation to include resolve-fixed step

## [1.1.0] - 2025-12-06

### Added
- `/code-review:implement-fix [issue-number | "all"]` - Implement fixes from REVIEW_FIXES.md with technical decision prompts
- `technical-decisions` skill - Guidelines for asking about technical decisions before implementing fixes

## [1.0.0] - 2025-12-06

### Added
- `/code-review:branch [base]` - Review current branch vs base branch
- `/code-review:staged` - Review staged changes before committing
- `/code-review:triage PR#` - Triage AI reviewer feedback on PRs
- `/code-review:dismiss PR#` - Dismiss false positive comments on GitHub
- `/code-review:fixes-plan` - Generate REVIEW_FIXES.md tracking document
- `/code-review:mark-fixed` - Verify and mark issues as fixed
