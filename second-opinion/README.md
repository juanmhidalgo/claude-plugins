# second-opinion

Get second opinions from external AIs on code reviews, architecture decisions, and implementation approaches — directly from Claude Code.

## What it does

The `/second-opinion` command gathers relevant context from your codebase (diffs, files, git history) and sends it to an external AI for review. It supports four backends:

| Backend | CLI Required | Best For |
|---------|-------------|----------|
| **Codex** (default) | `codex` | Code review, bug detection |
| **Gemini** | `gemini` | Architecture feedback, broad analysis |
| **Copilot** | `copilot` | GitHub-aware reviews |
| **Claude** | `claude` | Alternative Claude perspective (different session) |

## Needs

At least one backend CLI, installed and authenticated (API key or the CLI's own login):

```bash
npm i -g @openai/codex              # Codex
npm i -g @google/gemini-cli         # Gemini
npm i -g @github/copilot            # Copilot (also needs `gh auth login` or GITHUB_TOKEN)
npm i -g @anthropic-ai/claude-code  # Claude (you likely already have this)
```

- `jq`, for the hook that strips the scripts' progress logs (without it the logs stay, nothing breaks)
- No MCP servers or browser
- Claude Code 2.1.287 or later for the progress band (optional, see below). On older versions the band is not there and everything else works.

Turn off backends you do not have with `/plugin configure second-opinion` (one toggle per CLI, all on by default). A disabled backend is never called, and with no `--backend` the first enabled one is used.

## Installation

```bash
# Add the marketplace (if not already added)
/plugin marketplace add juanmhidalgo/claude-plugins

# Install the plugin
/plugin install second-opinion@juanmhidalgo-plugins
```

## Usage

```bash
# Review staged changes (default backend: Codex)
/second-opinion review staged

# Review a specific file with Gemini
/second-opinion --backend gemini review src/auth.ts

# Review current branch changes with Copilot
/second-opinion --backend copilot review branch

# Ask a free-form question with Claude
/second-opinion --backend claude "Is this the right approach for handling auth tokens?"
```

### Backend selection

Specify a backend explicitly with `--backend <name>`, or mention it naturally:

- "ask **codex** to review" / "get **openai** opinion" → Codex
- "ask **gemini**" / "**google** review" → Gemini
- "ask **copilot**" / "**github** review" → Copilot
- "ask **claude**" / "**anthropic** opinion" → Claude

### Review types

| Command | What it does |
|---------|-------------|
| `review staged` | Reviews your staged git changes (`git diff --cached`) |
| `review <file>` | Reviews a specific file |
| `review branch` | Reviews all changes on current branch vs base |
| Free-form text | Asks the AI your question with relevant code context |

### Progress band

The calls take three to five minutes. While one runs, a row above the prompt says which backend is being waited on and for how long, as in `asking codex · 1m12s`, and goes away when the call ends. The band comes from a mod (`hooks/register.ts`), so it needs Claude Code 2.1.287 or later and does not draw in `claude -p`; there, the Bash tool row is all you see. It only reads the commands of this plugin's own `scripts/ask-*.sh` and never changes a call or its result. Its state lives for the session (backend name and start time); nothing is saved to disk.

The filtering of the scripts' progress logs is separate: a `PostToolUse` hook in the skill, which works on every version and where mods are turned off.

## Security

The skill automatically scans gathered context for secrets (API keys, tokens, passwords) and redacts them before sending to any external AI. It will warn you if secrets are detected.

## Backend comparison

| Feature | Codex | Gemini | Copilot | Claude |
|---------|-------|--------|---------|--------|
| Default timeout | 180s | 180s | 180s | 180s |
| JSON output | Yes | Yes | No | Yes |
| Writable mode | Yes | Yes | Yes | No |
| Sandbox mode | Yes | Yes | No | No |
| Custom model | Yes | Yes | Yes | Yes |
