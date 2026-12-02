#!/usr/bin/env python3
"""repeated_asks.py: find what the user keeps typing, across every Claude config dir.

A request typed by hand in many sessions is a skill nobody wrote yet. This script
reads the human prompts of recent sessions in every `~/.claude*/projects` folder
(or the ones given with --config-dir) and reports either:

  candidates (default)  phrases that recur across sessions AND projects
  --grep REGEX          every prompt matching a pattern you suspect, with a summary

It reads prompt text from every project, so it is opt-in: run it only when the
user asked for a cross-project look. Automated prompts are dropped (SDK
entrypoints, compaction summaries, teammate and task notifications, command
wrappers), pasted blocks are stripped, and the current session
($CLAUDE_CODE_SESSION_ID) is excluded so the request that started the search
does not count as a hit.

Stdlib only. Exit 0 on success, 2 on a usage error.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

# A prompt starting with one of these was written by the harness, not typed.
AUTOMATED_PREFIXES = (
    "This session is being continued",
    "Another Claude session sent a message",
    "<command-",
    "<local-command",
    "<task-notification",
    "<teammate-message",
    "<system-reminder",
    "<artifact-content",
    "<bash-input",
    "<bash-stdout",
    "Caveat: The messages below",
    "[Request interrupted by user",
)
BLOCK_TAGS = ("pasted_content", "system-reminder", "artifact-content-authored-by-others")
STOPWORDS = frozenset(
    """
    a al con de del el en es esa ese esto este la las le lo los me mi no o para pero por
    que se si su te un una uno y ya
    a an and are as at be but by do for from i if in is it me my of on or so that the
    this to we with you your
    """.split()
)


@dataclass(frozen=True)
class Prompt:
    timestamp: str
    config: str
    project: str
    session: str
    text: str


def discover_config_dirs(home: str) -> list[str]:
    """Every `<home>/.claude*` dir holding a `projects/` folder, plus CLAUDE_CONFIG_DIR."""
    found = {
        d for d in glob.glob(os.path.join(home, ".claude*")) if os.path.isdir(os.path.join(d, "projects"))
    }
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    if env and os.path.isdir(os.path.join(env, "projects")):
        found.add(env)
    return sorted(found)


def project_label(dir_name: str) -> str:
    """`-home-alice-Develop-acme-api` -> `Develop-acme-api`: drop the home prefix."""
    return re.sub(r"^-(home|Users)-[^-]+-", "", dir_name) or dir_name


def strip_blocks(text: str) -> str:
    for tag in BLOCK_TAGS:
        text = re.sub(rf"<{tag}\b[^>]*>.*?</{tag}>", " ", text, flags=re.S)
        text = re.sub(rf"<{tag}\b[^>]*/>", " ", text)
        # A block with no closing tag runs to the end of the prompt.
        text = re.sub(rf"<{tag}\b[^>]*>.*\Z", " ", text, flags=re.S)
    return text.strip()


def human_text(event: dict) -> str | None:
    """The typed text of a user event, or None when it is not a human prompt."""
    if event.get("type") != "user" or event.get("isMeta") or event.get("isSidechain"):
        return None
    if str(event.get("entrypoint", "")).startswith("sdk") or event.get("promptSource") == "sdk":
        return None
    content = event.get("message", {}).get("content")
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return None
        content = " ".join(
            b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"
        )
    if not isinstance(content, str):
        return None
    content = content.strip()
    if not content or content.startswith(AUTOMATED_PREFIXES):
        return None
    content = strip_blocks(content)
    return content or None


def load_prompts(config_dirs: list[str], since: datetime, exclude_session: str | None) -> list[Prompt]:
    prompts: list[Prompt] = []
    cutoff = since.timestamp()
    since_iso = since.strftime("%Y-%m-%dT%H:%M:%S")
    for config in config_dirs:
        config_name = os.path.basename(os.path.normpath(config))
        for path in glob.glob(os.path.join(config, "projects", "*", "*.jsonl")):
            if os.path.getmtime(path) < cutoff:
                continue
            session = os.path.basename(path)[: -len(".jsonl")]
            if exclude_session and session == exclude_session:
                continue
            project = project_label(os.path.basename(os.path.dirname(path)))
            with open(path, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(event, dict):
                        continue
                    text = human_text(event)
                    timestamp = str(event.get("timestamp", ""))
                    if text is None or (timestamp and timestamp < since_iso):
                        continue
                    prompts.append(Prompt(timestamp, config_name, project, session, " ".join(text.split())))
    prompts.sort(key=lambda p: p.timestamp)
    return prompts


def normalize_tokens(text: str) -> list[str]:
    # URLs and paths recur because of where you work, not what you ask for.
    text = re.sub(r"https?://\S+|\S*/\S+", " ", text)
    folded = unicodedata.normalize("NFKD", text.lower())
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return [re.sub(r"\d+", "#", t) for t in re.findall(r"[a-z0-9]+", folded)]


def candidates(
    prompts: list[Prompt], min_sessions: int, min_projects: int, max_chars: int, top: int
) -> list[dict]:
    sessions: dict[str, set[str]] = defaultdict(set)
    projects: dict[str, set[str]] = defaultdict(set)
    configs: dict[str, set[str]] = defaultdict(set)
    example: dict[str, Prompt] = {}
    for p in prompts:
        if len(p.text) > max_chars:
            continue
        tokens = normalize_tokens(p.text)
        seen: set[str] = set()
        for n in (3, 4, 5):
            for i in range(len(tokens) - n + 1):
                gram_tokens = tokens[i : i + n]
                if sum(t not in STOPWORDS and t != "#" for t in gram_tokens) < 2:
                    continue
                seen.add(" ".join(gram_tokens))
        for gram in seen:
            sessions[gram].add(p.session)
            projects[gram].add(p.project)
            configs[gram].add(p.config)
            example.setdefault(gram, p)
    ranked = sorted(
        (g for g in sessions if len(sessions[g]) >= min_sessions and len(projects[g]) >= min_projects),
        key=lambda g: (-len(sessions[g]), -len(projects[g]), -len(g)),
    )
    picked: list[dict] = []
    picked_sets: list[frozenset[str]] = []
    for gram in ranked:
        # A phrase inside (or around) one already listed, or found in exactly the
        # same sessions as one (overlapping windows of one sentence), is the same request.
        same_sessions = frozenset(sessions[gram])
        if same_sessions in picked_sets or any(gram in p["phrase"] or p["phrase"] in gram for p in picked):
            continue
        picked_sets.append(same_sessions)
        first = example[gram]
        picked.append(
            {
                "phrase": gram,
                "sessions": len(sessions[gram]),
                "projects": len(projects[gram]),
                "configs": len(configs[gram]),
                "example": f"{first.config}:{first.project} {first.timestamp[:10]}",
            }
        )
        if len(picked) >= top:
            break
    return picked


def grep(prompts: list[Prompt], pattern: re.Pattern[str], context: int) -> tuple[list[dict], dict]:
    hits = []
    for p in prompts:
        m = pattern.search(p.text)
        if not m:
            continue
        start = max(0, m.start() - context)
        end = min(len(p.text), m.end() + context)
        snippet = ("…" if start else "") + p.text[start:end] + ("…" if end < len(p.text) else "")
        hits.append(
            {
                "timestamp": p.timestamp[:16],
                "config": p.config,
                "project": p.project,
                "session": p.session[:8],
                "snippet": snippet,
            }
        )
    summary = {
        "hits": len(hits),
        "sessions": len({h["session"] for h in hits}),
        "projects": len({h["project"] for h in hits}),
        "configs": sorted({h["config"] for h in hits}),
        "first": hits[0]["timestamp"][:10] if hits else None,
        "last": hits[-1]["timestamp"][:10] if hits else None,
    }
    return hits, summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Find what the user keeps typing, across every Claude config dir.")
    ap.add_argument("--config-dir", action="append", help="a Claude config dir (repeatable); default: every ~/.claude*")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--grep", metavar="REGEX", help="case-insensitive pattern; prints every matching prompt")
    ap.add_argument("--context", type=int, default=160, help="chars of context around a --grep match")
    ap.add_argument("--min-sessions", type=int, default=4)
    ap.add_argument("--min-projects", type=int, default=2)
    ap.add_argument("--max-chars", type=int, default=1500, help="candidates skip longer prompts (pasted specs, logs)")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--include-current", action="store_true", help="do not exclude $CLAUDE_CODE_SESSION_ID")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    config_dirs = args.config_dir or discover_config_dirs(os.path.expanduser("~"))
    if not config_dirs:
        print("No Claude config dir with a projects/ folder found.", file=sys.stderr)
        return 2
    try:
        pattern = re.compile(args.grep, re.I) if args.grep else None
    except re.error as exc:
        print(f"Invalid --grep pattern: {exc}", file=sys.stderr)
        return 2

    since = datetime.now(timezone.utc) - timedelta(days=args.days)
    exclude = None if args.include_current else os.environ.get("CLAUDE_CODE_SESSION_ID")
    prompts = load_prompts(config_dirs, since, exclude)
    scanned = {
        "config_dirs": [os.path.basename(os.path.normpath(d)) for d in config_dirs],
        "days": args.days,
        "prompts": len(prompts),
        "sessions": len({p.session for p in prompts}),
        "projects": len({p.project for p in prompts}),
    }

    if pattern:
        hits, summary = grep(prompts, pattern, args.context)
        if args.json:
            print(json.dumps({"scanned": scanned, "summary": summary, "hits": hits}, ensure_ascii=False, indent=2))
            return 0
        for h in hits:
            print(f"{h['timestamp']}  {h['config']}:{h['project']}  {h['session']}\n    {h['snippet']}\n")
        print(
            f"{summary['hits']} hits in {summary['sessions']} sessions, {summary['projects']} projects, "
            f"config dirs {', '.join(summary['configs']) or '-'}; {summary['first'] or '-'} to {summary['last'] or '-'}"
        )
    else:
        found = candidates(prompts, args.min_sessions, args.min_projects, args.max_chars, args.top)
        if args.json:
            print(json.dumps({"scanned": scanned, "candidates": found}, ensure_ascii=False, indent=2))
            return 0
        for c in found:
            print(
                f"{c['sessions']:4d} sess {c['projects']:3d} proj {c['configs']:2d} cfg  "
                f"\"{c['phrase']}\"   e.g. {c['example']}"
            )
        if not found:
            print("No phrase reached the thresholds.")
    print(
        f"-- scanned {scanned['prompts']} human prompts, {scanned['sessions']} sessions, "
        f"{scanned['projects']} projects, last {args.days} days, in {', '.join(scanned['config_dirs'])}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
