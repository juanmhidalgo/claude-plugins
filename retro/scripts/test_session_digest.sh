#!/usr/bin/env bash
# test_session_digest.sh — Tests for session-digest.sh and plugin-runs.sh
#
# Writes a synthetic session log (record shapes measured on Claude Code
# 2.1.333-2.1.337 logs, no real text) under a throwaway CLAUDE_CONFIG_DIR and
# asserts on the shape and friction counts, then feeds plugin-runs.sh synthetic
# plugin-recorder rows, including the newer `lost` and `stop` records.
#
# Usage: bash retro/scripts/test_session_digest.sh

set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
DIGEST="${HERE}/session-digest.sh"
RUNS="${HERE}/plugin-runs.sh"

T="$(mktemp -d "${TMPDIR:-/tmp}/session-digest-test.XXXXXX")"
trap 'rm -rf "${T}"' EXIT

PASS=0
FAIL=0
ok()   { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
bad()  { FAIL=$((FAIL + 1)); printf 'FAIL %s\n' "$1"; [[ -n "${2:-}" ]] && printf '     %s\n' "$2" | sed 's/^/     /'; }
has()  { if grep -qF -- "$2" <<<"$3"; then ok "$1"; else bad "$1" "expected '$2' in: $3"; fi; }
lacks(){ if grep -qF -- "$2" <<<"$3"; then bad "$1" "did not expect '$2' in: $3"; else ok "$1"; fi; }

# ── Fixture: one session log ─────────────────────────────────────────────────
PROJ="${T}/work/my.project"
mkdir -p "${PROJ}"
export CLAUDE_CONFIG_DIR="${T}/config"
# Same encoding as project-dir.sh: `/`, `.` and `_` become `-`.
LOGS="${CLAUDE_CONFIG_DIR}/projects/$(printf '%s' "${PROJ}" | sed 's#[/._]#-#g')"
mkdir -p "${LOGS}"
SID="00000000-0000-0000-0000-000000000001"
L="${LOGS}/${SID}.jsonl"

u()   { printf '{"type":"user","cwd":"%s","version":"2.1.337","timestamp":"2026-12-01T10:00:0%sZ","message":{"role":"user","content":%s}}\n' "${PROJ}" "$1" "$2"; }
a()   { printf '{"type":"assistant","timestamp":"2026-12-01T10:00:0%sZ","message":{"content":[%s]}}\n' "$1" "$2"; }
sys() { printf '{"type":"system","isMeta":true,"timestamp":"2026-12-01T10:00:09Z",%s}\n' "$1"; }
{
    u 1 '"first real prompt"'
    u 2 '[{"type":"text","text":"second real prompt"}]'
    u 3 '[{"type":"text","text":"[Request interrupted by user]"}]'
    u 4 '"[Request interrupted by user for tool use]"'
    a 5 '{"type":"tool_use","id":"t1","name":"Workflow","input":{"name":"code-review:review","args":"x"}}'
    a 5 '{"type":"tool_use","id":"t2","name":"Workflow","input":{"scriptPath":"/a/b/fanout.js"}}'
    a 5 '{"type":"tool_use","id":"t3","name":"Workflow","input":{"script":"agent()"}}'
    a 5 '{"type":"tool_use","id":"t4","name":"Agent","input":{"subagent_type":"Explore"}}'
    sys '"subtype":"compact_boundary","content":"Conversation compacted","compactMetadata":{"trigger":"auto","preTokens":1}'
    sys '"subtype":"compact_boundary","content":"Conversation compacted","compactMetadata":{"trigger":"manual","preTokens":1}'
    sys '"subtype":"compact_boundary","content":"Conversation compacted","compactMetadata":{"trigger":"auto","preTokens":1}'
    sys '"subtype":"informational","level":"warning","content":"Unknown command: /nope:thing"'
    sys '"subtype":"informational","level":"notice","content":"Compacted while idle, before the prompt cache expired"'
    sys '"subtype":"informational","level":"notice","content":"Compacted while idle, before the prompt cache expired"'
    sys '"subtype":"informational","level":"notice","content":"Version 2.1.337: · Added something"'
    sys '"subtype":"informational","level":"notice","content":"other-session is idle — finished a turn at 10:01"'
    sys '"subtype":"permission_retry","level":"info","content":"Told Claude it may retry ls /tmp","commands":["ls /tmp"]'
    sys '"subtype":"turn_duration","durationMs":4000'
} > "${L}"

out="$(cd "${PROJ}" && bash "${DIGEST}" 2>&1)"

echo "── human turns exclude interrupts (item 3)"
has   "two human turns"              "human turns:        2" "${out}"
has   "interrupts counted"           "interrupts:         2" "${out}"

echo "── workflows (item 4)"
has   "workflow count"               "workflows run:      3" "${out}"
has   "workflow by name"             "1 code-review:review" "${out}"
has   "workflow by script file"      "1 fanout.js"          "${out}"
has   "inline workflow"              "1 inline"             "${out}"
has   "agent still counted"          "1 Explore"            "${out}"

echo "── compactions and notices (item 2)"
has   "compactions split by trigger" "compactions:        3 (auto 2, manual 1)" "${out}"
has   "notice total excludes noise"  "notices:            4" "${out}"
has   "repeated notice grouped"      "x2 informational | notice | Compacted while idle" "${out}"
has   "unknown command listed"       "x1 informational | warning | Unknown command: /nope:thing" "${out}"
has   "permission_retry listed"      "x1 permission_retry | info | Told Claude it may retry ls /tmp" "${out}"
lacks "release notes left out"       "Version 2.1"          "${out}"
lacks "idle notices left out"        "is idle"              "${out}"

out="$(cd "${PROJ}" && bash "${DIGEST}" --notices 1 2>&1)"
lacks "--notices caps the list"      "Unknown command"      "${out}"
out="$(cd "${PROJ}" && bash "${DIGEST}" --notices x 2>&1)"
has   "--notices validates"          "--notices expects a number" "${out}"

echo "── a session with none of it"
L2="${LOGS}/00000000-0000-0000-0000-000000000002.jsonl"
u 1 '"only prompt"' > "${L2}"
out="$(cd "${PROJ}" && bash "${DIGEST}" --session 00000000-0000-0000-0000-000000000002 2>&1)"
has   "zero workflows"               "workflows run:      0" "${out}"
has   "zero compactions"             "compactions:        0" "${out}"
has   "zero notices"                 "notices:            0" "${out}"
has   "zero interrupts"              "interrupts:         0" "${out}"

# ── plugin-runs.sh: lost agents and stop records ─────────────────────────────
echo "── plugin-runs.sh"
REC="${T}/rec"
mkdir -p "${REC}/sessions"
r() { printf '{"v":1,"ts":"2026-12-01T10:00:00.000Z",%s}\n' "$1"; }
{
    r '"sid":"s1","ev":"session.start","project":"proj-a"'
    r '"sid":"s1","ev":"invoke","kind":"command","plugin":"demo","name":"demo:go","version":"1.0.0"'
    r '"sid":"s1","ev":"agent","plugin":"demo","subagent_type":"demo:worker","status":"completed","durationMs":2000'
    r '"sid":"s1","ev":"agent","plugin":"demo","subagent_type":"demo:worker","status":"lost"'
    r '"sid":"s1","ev":"stop","source":"user","via":"terminal","turnRunning":true'
    r '"sid":"s1","ev":"stop","source":"user","via":"terminal","turnRunning":false'
    r '"sid":"s1","ev":"stop","source":"system"'
} > "${REC}/sessions/s1.jsonl"
# A file rotated after /clear: same sid, a second session.start row.
{
    r '"sid":"s1","ev":"session.start","project":"proj-a"'
    r '"sid":"s1","ev":"invoke","kind":"skill","plugin":"demo","name":"demo:go","version":"1.0.0"'
} > "${REC}/sessions/s1.1764583200000.jsonl"
# Another session where the plugin did not run: its stops are not counted.
{
    r '"sid":"s2","ev":"session.start","project":"proj-b"'
    r '"sid":"s2","ev":"stop","source":"user"'
} > "${REC}/sessions/s2.jsonl"

out="$(PLUGIN_RECORDER_DIR="${REC}" bash "${RUNS}" demo 2>&1)"
has   "rotated file read"            "2x  demo:go  v1.0.0"  "${out}"
has   "lost in the subagent summary" "1 lost"               "${out}"
has   "lost is not a call"           "demo:worker: 1 calls" "${out}"
has   "lost is a failure"            "SPAWN / CALL FAILURES: 1" "${out}"
has   "failure row names lost"       "demo:worker  lost"    "${out}"
has   "by-project failures"          "proj-a: 1 sessions, 2 invocations, 1 subagent calls, 1 failures" "${out}"
has   "stops by source"              "2x  user via terminal  (1 while a turn ran)" "${out}"
has   "stop without via"             "1x  system"             "${out}"
lacks "other sessions' stops"        "3x  user"              "${out}"

# Old recordings have no stop rows: the section says so, nothing breaks.
grep -v '"ev":"stop"' "${REC}/sessions/s1.jsonl" > "${T}/s1" && mv "${T}/s1" "${REC}/sessions/s1.jsonl"
out="$(PLUGIN_RECORDER_DIR="${REC}" bash "${RUNS}" demo 2>&1)"
has   "no stop rows"                 "-- STOPS: 0"          "${out}"

echo
echo "${PASS} passed, ${FAIL} failed"
[[ "${FAIL}" -eq 0 ]]
