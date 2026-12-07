# plugin-recorder

A mod (a plugin of function hooks) that keeps a **metadata-only** log of how plugins run,
so a later `/retro:session --plugin <name>` can answer "how did that plugin behave over
there?" without anyone pasting session IDs from another project. While it is loaded it also:

- draws a one-line **progress band** above the prompt while subagents run, e.g.
  `tdd · 12 subagents done · tdd-runner running 4m · turn 38m` — quiet when nothing runs;
- shows a **line on the notification bar the moment a subagent call fails** (error,
  denied, or refused at spawn), with this turn's failure count and the last
  `subagent_type`, e.g. `plugin-recorder: 3 subagents failed this turn (last: x:y failed)`.
  The line is replaced in place, so a batch of failed spawns reads as one count instead of
  toasts covering each other.

## Install

```
/plugin marketplace add juanmhidalgo/claude-plugins
/plugin install plugin-recorder@juanmhidalgo-plugins
```

## Needs

- Claude Code **2.1.333+** (`engines` in `plugin.json`; an older Claude Code does not
  install or load it). The bar line and the `session.state` event it relies on arrived in
  2.1.333.
- Terminal CLI. The band and toasts are drawn on the terminal surface; a `claude -p` run
  records the same events but draws nothing.
- To read the data: the `retro` plugin (`/retro:session --plugin <name>`), or `jq`.

## What it stores

One JSON object per line, one file per session. Every line carries `v` (schema version),
`ts` (ISO time) and `sid` (session id), plus:

| `ev` | Fields |
|------|--------|
| `session.start` | `project` (**basename** of the cwd only), `interactive`, `cc` (Claude Code version); `implicit: true` when no `session.start` event fired for that session id (after `/clear`) and the first record wrote it |
| `invoke` | `kind` (`command`/`skill`), `plugin`, `name` (`feature-dev:tdd`), `version` (the version the skill was loaded from when Claude Code says, else `installed_plugins.json`, or null) |
| `agent` | `subagent_type`, `plugin`, `ctx` (last plugin command/skill invoked), `status` (`completed`/`async_launched`/`error`/`denied`/`lost`), `durationMs`, `agentId`, `inSubagent`, `toolUses`, `tokens`. `lost` is a background subagent still listed as running when the session went idle; it carries no `agentId`/`toolUses`/`tokens` and is not a second call |
| `stop` | who stopped a turn: `source` (`user`/`session`/`system`), `via` (`terminal`/`client`), `turnRunning` |
| `agent.spawn` | a spawn the engine refused: `subagent_type`, `plugin`, `status: "denied"` |
| `turn` | `agentId` (null on the main loop), `subagent_type`, `ctx`, `reason`, `durationMs`, `model`, `usage` (`in`/`out`/`cacheRead`/`cacheWrite` token counts) |
| `session.end` | `reason` |

Only namespaced invocations (`plugin:name`) are recorded; your own un-namespaced skills
and built-in commands are not.

## What it never stores

Prompt text, command arguments, skill text, tool inputs (other than `subagent_type`), tool
results, error messages, file contents, or any full path. The project is its directory's
basename only. This matters because the same files collect sessions from every project on
the machine — work and personal.

## Where the files live

```
~/.claude/plugins/data/plugin-recorder-<marketplace>/sessions/<session-id>.jsonl
~/.claude/plugins/data/plugin-recorder-inline/sessions/<session-id>.jsonl   # --plugin-dir
```

(`$CLAUDE_CONFIG_DIR` replaces `~/.claude` when set.) This is the directory Claude Code
hands a plugin as `${CLAUDE_PLUGIN_DATA}`. A mod's `$` has no accessor for it, and the
process environment's `CLAUDE_PLUGIN_DATA` can belong to *another* plugin, so the mod
derives the path from its own install location (`plugins/cache/<marketplace>/...`).
Writes go through `$.fs.write`; each process writes only its own session's file, so
parallel sessions never share a writer. `$.fs.write` refuses a file over 4 MiB, so a
session's file is continued in `<session-id>.<ms>.jsonl` before it reaches 3.5 MiB (and a
file already past the read cap is never overwritten).

## Clearing it

```bash
rm -r ~/.claude/plugins/data/plugin-recorder-*/sessions
```

Uninstalling the plugin from its last scope also deletes its data directory.

## Security

Mods are **unsandboxed JavaScript running with your user's permissions** inside the
Claude Code process. This one reads `installed_plugins.json` (for version strings only),
reads `HOME`/`CLAUDE_CONFIG_DIR`, and writes under its data directory; `claude plugin
validate plugin-recorder` lists exactly what it hooks and calls. Read `hooks/` before
installing, as you would any code you run.

## Development

```bash
claude plugin validate --strict plugin-recorder
claude plugin test plugin-recorder
claude --plugin-dir plugin-recorder         # try it live
```

Run `claude plugin test` and `claude -p --plugin-dir` from a plain shell. Started from
inside a Claude Code session (a Bash tool call), they inherit that session's child-process
environment (`CLAUDECODE`, `CLAUDE_CODE_CHILD_SESSION`, `CLAUDE_CODE_ENTRYPOINT`,
`CLAUDE_CODE_SESSION_ID`, `CLAUDE_CODE_MESSAGING_*`) and report hooks modules as turned
off. Clear those first, e.g. `env -u CLAUDECODE -u CLAUDE_CODE_CHILD_SESSION ... claude plugin test plugin-recorder`.
