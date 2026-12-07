# CLAUDE.md

<project_context>
Claude Code plugins marketplace. Each top-level directory (e.g., `code-review/`, `feature-dev/`) is a plugin that bundles slash commands, agents, and skills. The marketplace registry lives in `.claude-plugin/marketplace.json`.
</project_context>

<architecture>

## Plugin layout

```
.claude-plugin/
  marketplace.json     # Marketplace registry

<plugin-name>/
  .claude-plugin/
    plugin.json        # Plugin metadata (name, version, description)
  commands/            # Slash commands (*.md)
  agents/              # Specialized agents (*.md)
  skills/<name>/SKILL.md  # Skills with optional references/
  scripts/             # Shell scripts
  CHANGELOG.md
  README.md
```

**Shared files**: plugins cannot read each other's files at runtime, so a file several plugins need lives once under `shared/<name>/` and is copied into each plugin listed in `shared/<name>/plugins` (`*.sh` and `*.py` → `scripts/`, `*.md` → `references/`). Edit the canonical file, then run `shared/sync.sh --write`; `shared-sync-check.sh` warns on drift. Every plugin that receives a changed copy needs its own version bump.

For deeper conventions (frontmatter fields, discoverability, progressive disclosure), see `.claude/rules/plugin-creation.md` (auto-loaded when working in a plugin directory). For skill testing, see `.claude/rules/skill-testing.md`.

**Tests.** Workflow scripts (`<plugin>/workflows/*.js`) have unit tests under `tests/workflows/`: `node --test tests/workflows/*.test.mjs` from the repo root (no dependencies; Node 22 does not expand a bare directory argument). `harness.mjs` loads a script the way the Workflow tool does and injects stubbed globals; the test supplies `agent(prompt, opts)` and dispatches on `opts.label`, the harness provides `parallel`/`pipeline` with the tool's semantics and records every call. When you change a workflow's retry, aggregation or sort rules, update its test file. Shell scripts have bash tests next to them (`<plugin>/tests/test-*.sh`, `shared/args/tests/`, `scripts/test-release-check.sh`); Python scripts have unittest files beside them (`<plugin>/scripts/test_*.py`, `shared/agent-bash-guard/tests/`). Run the ones for the scripts you touched.

</architecture>

<critical_rules>

<rule id="version-bump">

## Version Management (IMPORTANT: never skip)

When modifying any plugin:

1. **Bump the version** in the plugin's `.claude-plugin/plugin.json`
2. **Use semantic versioning**: patch (0.0.x) for fixes, minor (0.x.0) for features, major (x.0.0) for breaking changes
3. **Update the CHANGELOG.md** in the plugin's root with the changes made
4. **Mirror the new version** in `.claude-plugin/marketplace.json` — the registry duplicates every plugin's version, and a stale entry pins installs to the old version

NEVER skip version bumping. Two `PostToolUse` hooks remind you mid-edit: `version-bump-check.sh` warns when a plugin file is edited without a bump or CHANGELOG entry, and `marketplace-sync-check.sh` warns when a registry version drifts from its `plugin.json`. Bypass either with `SKIP_VERSION_CHECK=1` for genuinely in-progress work. After touching either hook, run `bash .claude/hooks/test-hooks.sh`.

**The commit gate enforces it.** `.githooks/pre-commit` runs `scripts/release-check.sh --staged`, which fails the commit when a staged plugin change keeps its HEAD version, the staged CHANGELOG has no heading for the new version, a registry version differs from its `plugin.json`, `shared/sync.sh --check` reports drift, or `claude plugin validate --strict` fails for a changed plugin (these two read the working tree; validate is skipped with a notice when `claude` is not on PATH or with `RELEASE_CHECK_SKIP_VALIDATE=1`). It is not active until you run `git config core.hooksPath .githooks` once per clone. Bypass a single commit with `SKIP_VERSION_CHECK=1 git commit ...`; the gate prints that it was bypassed. Tests: `bash scripts/test-release-check.sh`.

When editing `marketplace.json`, change the version lines in place. Re-serializing the file (e.g. `json.dump`) reflows every inline `keywords` array and turns a 3-line change into a 120-line diff.

</rule>

</critical_rules>

<conventions>

<rule id="ai-review-verification">

## AI Code Review Principle

Treat AI review comments as unverified: check each one against the actual code before acting on it. Applies to all code review workflows.

</rule>

<rule id="prd-observable-behavior">

## PRD Documentation Standard

PRDs focus on observable behavior, not implementation details. Describe what users can do, not how it's implemented.

</rule>

</conventions>

<compaction>

When compacting, preserve: files modified, plugin versions bumped (plugin.json and marketplace.json), test commands run and their results, and open decisions.

</compaction>

<plugin_catalog>

For the full plugin list, commands, and usage examples, see `README.md` or run `/plugin marketplace` in Claude Code.

</plugin_catalog>
