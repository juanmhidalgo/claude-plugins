---
name: repeated-asks
description: |
  Use when the user asks what they keep typing by hand across sessions, or suspects a
  request they repeat deserves a skill: "what do I keep asking for", "I always write the
  same thing to make you…", "is there a pattern in my prompts", "what should become a
  skill". Reads the human prompts of every Claude config dir (~/.claude, ~/.claude-work…)
  and reports each repeated request with its count, the user's own words, the existing
  skill that overlaps it, and where the fix belongs.
  Do NOT use for the cost and friction of a session (/retro:session), for how a plugin
  behaved (/retro:session plugin mode), or unless the user asked for a cross-project look:
  it reads prompt text from every project, work ones included.
argument-hint: "[a request you suspect you repeat] [--days N]"
keywords:
  - retrospective
  - repeated-prompts
  - missing-skill
  - cross-project
triggers:
  - "what do I keep asking you for"
  - "I always write the same thing"
  - "which of my prompts should be a skill"
allowed-tools:
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/repeated_asks.py *)
  - Bash(${CLAUDE_PLUGIN_ROOT}/scripts/plugin-runs.sh *)
  - Read
  - Grep
  - Glob
  - Edit
  - Write
  - AskUserQuestion
---

# Repeated asks

A request the user types by hand in many sessions is a standing rule or a skill nobody
wrote. Find it, measure it, and route it to where the fix lives.

Request: **$ARGUMENTS**

## Scope

This is `retro`'s second exception to "one project at a time": it reads prompt text from
every project in every config dir. Run it only because the user asked. Quote prompts in
the report only as far as the finding needs; never send them anywhere else.

## 1. Measure

```bash
${CLAUDE_PLUGIN_ROOT}/scripts/repeated_asks.py --days 30                   # candidates: phrases in >=4 sessions and >=2 projects
${CLAUDE_PLUGIN_ROOT}/scripts/repeated_asks.py --grep '<regex>' --days 30  # every prompt matching a suspected request
```

`--days`, `--min-sessions`, `--min-projects`, `--top`, `--context` and `--json` tune it.
The current session is excluded, so the request that started this does not count.

**A request comes back in different words each time**, and the words that carry it are often
function words ("una a una", "uno a uno", "1 a 1", "de a una"), which the candidate list
ignores. So:

- **The user named a suspected request:** write one case-insensitive alternation covering
  its paraphrases in every language they use, run `--grep`, read the snippets for
  near misses, widen the regex once, and run it again.
- **They did not:** run candidates, drop the ones that are where they work rather than what
  they ask (paths, repo names, ticket URLs) and templates sent by a tool, then `--grep` each
  remaining lead with its paraphrases before calling it a pattern.

## 2. Qualify each pattern

For each pattern, from the `--grep` output:

1. **Count:** hits, sessions, projects, config dirs, date range (the script's summary line).
2. **The requirements, in the user's words:** what the request asks for every time, and
   what it adds only sometimes. Quote each from a hit.
3. **Existing coverage:** search this repo's skills and commands (`*/skills/*/SKILL.md`,
   `*/commands/*.md`) for one that overlaps. Then check with `plugin-runs.sh <plugin> --days N`
   whether it was invoked in the period. Covered but never invoked is a description or
   trigger problem; covered but contradicting a requirement is a skill problem.
4. **What the model did when asked by hand** (optional, one or two hits): the transcript
   path is `<config>/projects/<project dir>/<session>*.jsonl`; read only the turns after the
   hit. It tells you whether the gap is knowing what to do or doing it consistently.

A pattern in fewer than 3 sessions or only one project is not yet a skill: route it to a
CLAUDE.md line or drop it.

## 3. Report, then apply

One block per pattern, most sessions first:

```
PATTERN — <the request, in one line>
  Evidence:    <N> hits, <S> sessions, <P> projects, <config dirs>, <first> to <last>
  In your words: "<quote>" (<project>, <date>) · "<quote>" (…)
  Requirements: <what every hit asks> | sometimes: <what some add>
  Coverage:    <skill that overlaps, invoked K times> or none
  Destination: <new skill in <plugin> | that skill's description | a CLAUDE.md line>
  Change:      <the concrete edit>
```

Then ask which to apply. Changes to a plugin in this repo follow
[action-mapping.md](../session/references/action-mapping.md) (version bump, CHANGELOG,
marketplace entry).
