"""Tests for repeated_asks.py. Run: python3 -m unittest retro/scripts/test_repeated_asks.py"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repeated_asks as ra  # noqa: E402

NOW = datetime.now(timezone.utc)


def ts(days_ago: float = 1) -> str:
    return (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def typed(text: str, **extra) -> dict:
    event = {"type": "user", "timestamp": ts(), "promptSource": "typed", "message": {"content": text}}
    event.update(extra)
    return event


class Fixture:
    """A fake home with Claude config dirs, projects and sessions."""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name

    def session(self, config: str, project: str, session: str, events: list[dict]) -> str:
        d = os.path.join(self.home, config, "projects", f"-home-alice-{project}")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f"{session}.jsonl")
        with open(path, "w") as fh:
            for e in events:
                fh.write(json.dumps(e) + "\n")
        return path

    def run(self, *argv: str) -> str:
        out = io.StringIO()
        dirs = [a for d in ra.discover_config_dirs(self.home) for a in ("--config-dir", d)]
        with redirect_stdout(out), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
            code = ra.main([*dirs, *argv])
        assert code == 0, code
        return out.getvalue()


class HumanTextTest(unittest.TestCase):
    def test_typed_string_is_kept(self):
        self.assertEqual(ra.human_text(typed("vamos una a una")), "vamos una a una")

    def test_text_blocks_are_joined(self):
        e = typed("")
        e["message"]["content"] = [{"type": "text", "text": "hola"}, {"type": "image"}, {"type": "text", "text": "che"}]
        self.assertEqual(ra.human_text(e), "hola che")

    def test_automated_and_meta_are_dropped(self):
        dropped = [
            typed("x", isMeta=True),
            typed("x", isSidechain=True),
            typed("x", entrypoint="sdk-py"),
            typed("x", promptSource="sdk"),
            typed("This session is being continued from a previous conversation"),
            typed("<command-name>/ship</command-name>"),
            typed("<task-notification>done</task-notification>"),
            typed("Another Claude session sent a message: hi"),
            typed("[Request interrupted by user for tool use]"),
            {"type": "assistant", "message": {"content": "x"}},
        ]
        tool_result = typed("")
        tool_result["message"]["content"] = [{"type": "tool_result", "content": "ok"}]
        dropped.append(tool_result)
        for e in dropped:
            self.assertIsNone(ra.human_text(e), e)

    def test_pasted_blocks_are_stripped_closed_or_not(self):
        closed = typed('mirá esto <pasted_content id="1">secret log</pasted_content> y decime')
        self.assertEqual(ra.human_text(closed), "mirá esto   y decime")
        unclosed = typed('<pasted_content id="2"> a whole spec with no end')
        self.assertIsNone(ra.human_text(unclosed))


class NormalizeTest(unittest.TestCase):
    def test_accents_digits_urls_and_paths(self):
        tokens = ra.normalize_tokens("Justificá la Q46 en https://x.io/a y docs/DECISIONS.md")
        self.assertEqual(tokens, ["justifica", "la", "q#", "en", "y"])

    def test_project_label_drops_home(self):
        self.assertEqual(ra.project_label("-home-alice-Develop-api"), "Develop-api")
        self.assertEqual(ra.project_label("-Users-bob-src-web"), "src-web")


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        ask = "vamos una a una con las opciones y tu recomendacion"
        # Same request in 4 sessions, 3 projects, 2 config dirs.
        self.fx.session(".claude", "proj-a", "s1", [typed(ask)])
        self.fx.session(".claude", "proj-a", "s2", [typed("ok " + ask)])
        self.fx.session(".claude-work", "proj-b", "s3", [typed(ask + " por favor")])
        self.fx.session(".claude-work", "proj-c", "s4", [typed(ask)])
        # A bot template: many sessions but one project.
        for i in range(6):
            self.fx.session(".claude", "bot", f"b{i}", [typed("read the artifact do your work and hand it forward")])
        # Old prompt, outside --days.
        self.fx.session(".claude", "proj-d", "old", [typed(ask, timestamp=ts(90))])
        # A dir that is not a config dir.
        os.makedirs(os.path.join(self.fx.home, ".claude-empty"))

    def tearDown(self):
        self.fx.tmp.cleanup()

    def test_discovers_only_dirs_with_projects(self):
        names = [os.path.basename(d) for d in ra.discover_config_dirs(self.fx.home)]
        self.assertEqual(names, [".claude", ".claude-work"])

    def test_candidates_need_sessions_and_projects(self):
        out = self.fx.run("--min-sessions", "4", "--min-projects", "2", "--days", "30")
        self.assertIn('4 sess   3 proj  2 cfg  "las opciones y tu recomendacion"', out)
        # "una a una" is all stopwords: candidates cannot see it, --grep can.
        self.assertNotIn("una a una", out)
        self.assertNotIn("artifact", out)  # one project only

    def test_candidates_collapse_overlapping_windows(self):
        out = self.fx.run("--min-sessions", "4", "--days", "30")
        phrase_lines = [l for l in out.splitlines() if " sess " in l]
        self.assertEqual(len(phrase_lines), 1, out)

    def test_grep_summary_and_days(self):
        out = self.fx.run("--grep", "una a una", "--days", "30")
        self.assertIn("4 hits in 4 sessions, 3 projects, config dirs .claude, .claude-work", out)
        out_all = self.fx.run("--grep", "una a una", "--days", "120")
        self.assertIn("5 hits in 5 sessions", out_all)

    def test_current_session_is_excluded(self):
        dirs = [a for d in ra.discover_config_dirs(self.fx.home) for a in ("--config-dir", d)]
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "s1"}):
            ra.main([*dirs, "--grep", "una a una", "--days", "30"])
        self.assertIn("3 hits in 3 sessions", out.getvalue())

    def test_json_output(self):
        data = json.loads(self.fx.run("--grep", "una a una", "--days", "30", "--json"))
        self.assertEqual(data["summary"]["hits"], 4)
        self.assertEqual(data["scanned"]["config_dirs"], [".claude", ".claude-work"])

    def test_bad_regex_is_usage_error(self):
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(ra.main(["--config-dir", self.fx.home, "--grep", "("]), 2)


if __name__ == "__main__":
    unittest.main()
