# Digest fields and the log schema behind them

Facts verified against real local session logs (first verified on Claude Code 2.1.272; the
type table, notices, interrupts and workflows re-verified on 2.1.331–2.1.337 logs, 103 sessions
from this machine's config dirs, 2026-12-07). They are not documented anywhere and every one of them
is a trap someone has already fallen into.

## Where the logs live

`~/.claude/projects/<encoded-cwd>/<session-id>.jsonl`

The encoding replaces **`/`, `.` and `_`** with `-`. Verified against every local project
directory that has logs: 26 matches, 0 mismatches. Replacing only `/` — the obvious
implementation — silently finds nothing for any path containing a dot (`~/.claude`
becomes `-home-<user>--claude`, note the double dash).

## Entry types in one file

A session file is not just a conversation. Types seen in practice (2.1.331–2.1.337, 103
sessions; the counts are that sample's totals, for scale only):

| Type | What it is |
|------|-----------|
| `assistant` / `user` | the conversation (9450 / 5925) |
| `data-flow-records` | data-flow bookkeeping — the most numerous type overall (11831), ahead of `attachment` in 44 of 103 files; never part of the conversation |
| `attachment` | injected file/context payloads (6098) |
| `api-request`, `api-request-blob`, `api-request-route`, `api-request-shape` | per-request records; not turns, not cost |
| `cost-state` | the measured totals (see below) |
| `system` | `subtype`: `stop_hook_summary`, `turn_duration`, `away_summary`, `informational`, `local_command`, `compact_boundary`, `permission_retry` (see Friction signals) |
| `file-history-snapshot` / `file-history-delta` | edit tracking |
| `permission-mode`, `mode`, `last-prompt`, `ai-title`, `custom-title`, `agent-name`, `queue-operation`, `session-owner`, `atis-latch`, `tools-used` | UI/session state |
| `pr-link`, `bridge-session`, `frame-link`, `derived-from` | links to a PR, a remote/bridged session, or the session this one was forked from |
| `artifact-autoreact-ledger`, `artifact-comment-monitor`, `data-flow-incomplete` | rare (under 60 in the sample) |

Anything that counts entries by type must name the types it wants; "everything that is not
`user`" picks up thousands of bookkeeping rows.

## Counting human turns

**Do not count `{"type":"user"}` entries.** In a measured sample, 484 of 587 user entries
were `tool_result` payloads, 15 were injected meta, and only ~88 were actually the person
typing. Counting the raw type over-reports human input by roughly 6x.

A human turn is: `type == "user"`, `isMeta != true`, `isSidechain != true`, content is a
string or `text` block (never `tool_result`), and does not start with
`<local-command-stdout>`, `Caveat:`, `<task-notification>` or `[Request interrupted by user`.

**Interrupts are user entries too.** Pressing Esc writes `[Request interrupted by user]` (or
`… for tool use]`) as a `user` entry — as a string or a `text` block — with no `isMeta`.
Counted as human turns they inflate the count; the digest drops them and reports
`interrupts: N` under FRICTION instead.

Slash-command invocations arrive as human turns wrapping `<command-name>…</command-name>`.

## Subagents

`isSidechain` is **false on every entry** in current versions — subagent transcripts are not
inlined into the parent session file. Any metric that splits "main thread vs subagent" on
that flag will report 0 forever. Delegation is measured instead by counting `Agent`/`Task`
tool calls and reading their `subagent_type`, plus `Workflow` tool calls: their `input`
carries `name` (a plugin workflow, e.g. `code-review:review`), `scriptPath`, or an inline
`script`. One Workflow call fans out into many agents that do not appear as `Agent` calls in
the parent file.

## cost-state — the only measured cost

The last `cost-state` entry carries `totalCostUSD`, `totalDuration` (wall clock, ms),
`totalAPIDuration`, `totalToolDuration`, `totalLinesAdded` / `totalLinesRemoved`, and a
`modelUsage` map with per-model input/output/thinking/cache tokens.

It is flushed at session end, not continuously: 2 of 9 sessions in one sampled project have
none at all, and a session that is still open — including the one you are running the digest
from — will usually have no record yet. The digest says so rather than reporting zero.

**This is the common case when running a retro on the current session**, and it removes the
one number that ranks findings best. When there is no `COST & EFFORT` block, rank by wall
clock (`slowest turns`), denials and hook blocks instead, and say in the report that cost was
unavailable — do not estimate it. For a cost figure, target a finished session by id.

## Friction signals

- **`toolDenialKind`** on a user entry: `user-rejected` (the person said no),
  `permission-rule` (a settings rule blocked it), `automode-blocked` (the auto-mode
  classifier blocked it). The tool name is on the matching assistant `tool_use`, joined by
  `tool_use_id`.
- **`is_error: true`** on a `tool_result`: failed tool call. Hook denials also surface here,
  with the hook's message as the error text.
- **`preventedContinuation`** / **`hookErrors`**: a Stop hook blocked or errored.
- **`system` / `turn_duration`** with `durationMs`: per-turn wall clock. The slowest turns
  are where the session actually spent its time.
- **`system` / `compact_boundary`**: one compaction. `content` is "Conversation compacted";
  `compactMetadata.trigger` is `auto` or `manual`, with `preTokens` / `postTokens` /
  `durationMs`.
- **`system` / `informational`**: a notice Claude Code wrote into the conversation, `level`
  `notice` or `warning`, text in `content`. Seen: "Compacted while idle, before the prompt cache
  expired" (by far the most common), "Unknown command: /x:y", "Args from unknown skill: …",
  "plugin-recorder: its skill.prompt hook was skipped …", "Artifact comment monitor … didn't
  resume", "Session model … could not be restored". Two kinds are not friction and the digest
  leaves them out: the release notes ("Version 2.1.N: …") and cross-session "<name> is idle —
  finished a turn" notices. The 2.1.336 "automatic compaction gives up" line was not seen in
  any local log, so its subtype is unverified.
- **`system` / `permission_retry`** (`level` `info`, `commands`, `heardAtNextPrompt`): the
  person let Claude retry a call that was denied — "Told Claude it may retry …" or "At your
  next prompt, Claude will be told it may retry …". The text quotes the command.

## Performance

The script streams: `grep -m1` for header fields, per-line `jq` elsewhere, and a
`tool_use_id` join through sorted temp files rather than slurping the file. A 2.8 MB
session digests without loading into memory.
