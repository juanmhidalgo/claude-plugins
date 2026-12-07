# args.sh: when the Arguments line is not JSON

Commands parse their flags with an injected command:

```markdown
- **Arguments**: !`bash "${CLAUDE_PLUGIN_ROOT}/scripts/args.sh" '$ARGUMENTS'`
- **All arguments**: $ARGUMENTS
```

The parsing rules are in the header of `scripts/args.sh`. This page covers the
cases where the **Arguments** line holds no JSON object at all.

## What Claude reads instead (measured on 2.1.337, `claude -p`, probe plugin)

| Cause | The Arguments line reads |
|-------|--------------------------|
| A `PreSkillShellCommand` hook (settings or plugin) refuses the command: exit 2 with a reason on stderr, or `permissionDecision: "deny"` | `[not run: blocked by hook: <reason>]` |
| The command is not approved where it loads. Seen in auto mode, where `Bash(bash *)` passed with `--allowedTools` is dropped as a rule that bypasses the classifier | `` [run this first, exactly as written, and use its output: `bash "<root>/scripts/args.sh" '<args>'`] `` |
| args.sh exits non-zero | The same `[run this first, ...]` text |
| A single quote in the user's input | The shell error `unmatched '` |

The command still loads, the turn goes on, and the `-p` run ends with
`is_error: false` and exit 0. Nothing tells the user that the flags were lost.

A `PreSkillShellCommand` hook sees `command_name` (`<plugin>:<command>`),
`command_source: "plugin"`, `invoked_by` and `tool_input.command` with
`$ARGUMENTS` already substituted. `PreToolUse` hooks never see injected
commands.

## What the model does with it

With the wording `code-review` uses ("Read its fields; do not parse the raw
arguments yourself"), haiku answered `effort=unknown pane=unknown` for
`--pane high foo`. It obeyed the instruction and did not read the
`All arguments` line. A command that then falls back to its defaults drops
the user's flags without saying so.

## What a command should do

1. Keep the raw `**All arguments**: $ARGUMENTS` line next to the parsed one,
   so the fallback has its input.
2. Say what to do when the parsed line is not a JSON object. Put this next to
   "do not parse the raw arguments yourself":

   > If the **Arguments** line is not a JSON object (it reads `[not run: ...]`,
   > `[run this first ...]` or a shell error), do not run args.sh by hand. Read
   > **All arguments** with the same rules: `--pane`/`--no-pane`, `--spec X`,
   > the first of `low|medium|high|max` as the effort, everything else
   > positional. Tell the user that the flags were read without args.sh.

   Running args.sh by hand as a Bash tool call is what the `[run this first]`
   text asks for. It works where the call is approved, but it is a tool call
   that `PreToolUse` hooks and permission rules judge, so a project that
   refused the injected command will usually refuse this call too.
3. Do not rely on a default effort or pane silently when the line failed. A
   command that cannot tell whether a flag was given should ask.
