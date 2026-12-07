#!/usr/bin/env bash
# Tests for hooks/strip-info-logs.sh. Run: bash second-opinion/tests/test-strip-info-logs.sh
set -u

HOOK="$(cd "$(dirname "$0")/.." && pwd)/hooks/strip-info-logs.sh"
GREEN=$'\033[0;32m'
YELLOW=$'\033[0;33m'
RED=$'\033[0;31m'
NC=$'\033[0m'
PASS=0
FAIL=0

# input <command> <stdout> <stderr> → PostToolUse input as Claude Code sends it
input() {
    jq -n --arg c "$1" --arg o "$2" --arg e "$3" '{
        hook_event_name: "PostToolUse",
        tool_name: "Bash",
        tool_input: {command: $c},
        tool_response: {stdout: $o, stderr: $e, interrupted: false, isImage: false}
    }'
}

check() {
    local name=$1 expected=$2 actual=$3
    if [ "$expected" = "$actual" ]; then
        PASS=$((PASS + 1))
    else
        FAIL=$((FAIL + 1))
        printf 'FAIL %s\n  expected: %q\n  actual:   %q\n' "$name" "$expected" "$actual"
    fi
}

ASK="bash /x/scripts/ask-codex.sh 'q'"

# 1. Info lines go, the answer and every other field stay.
out=$(input "$ASK" "THE ANSWER" "${GREEN}[ask-codex]${NC} Ejecutando Codex..."$'\n'"${GREEN}[ask-codex]${NC} Prompt: q" | bash "$HOOK")
check "answer kept" "THE ANSWER" "$(jq -r '.hookSpecificOutput.updatedToolOutput.stdout' <<<"$out")"
check "info stripped" "" "$(jq -r '.hookSpecificOutput.updatedToolOutput.stderr' <<<"$out")"
check "interrupted kept" "false" "$(jq -r '.hookSpecificOutput.updatedToolOutput.interrupted' <<<"$out")"
check "isImage kept" "false" "$(jq -r '.hookSpecificOutput.updatedToolOutput.isImage' <<<"$out")"
check "event name" "PostToolUse" "$(jq -r '.hookSpecificOutput.hookEventName' <<<"$out")"

# 2. Warnings, errors and the wrapped CLI's own stderr survive.
err_in="${GREEN}[ask-claude]${NC} Ejecutando Claude..."$'\n'"${YELLOW}[ask-claude]${NC} aviso"$'\n'"${RED}[ask-claude]${NC} Claude finalizó con código de error: 1"$'\n'"raw cli error"
out=$(input "bash ask-claude.sh q" "" "$err_in" | bash "$HOOK")
check "warn/err kept" "${YELLOW}[ask-claude]${NC} aviso"$'\n'"${RED}[ask-claude]${NC} Claude finalizó con código de error: 1"$'\n'"raw cli error" \
    "$(jq -r '.hookSpecificOutput.updatedToolOutput.stderr' <<<"$out")"

# 2b. What Claude Code 2.1.337 actually sends: stderr merged into stdout, stderr
#     empty, plus fields the hook must pass through.
real=$(jq -n --arg c "$ASK" --arg o "${GREEN}[ask-codex]${NC} Ejecutando Codex..."$'\n'"${YELLOW}[ask-codex]${NC} KEEP"$'\n'"THE ANSWER" '{
    tool_input: {command: $c},
    tool_response: {stdout: $o, stderr: "", interrupted: false, isImage: false, noOutputExpected: false}
}')
out=$(bash "$HOOK" <<<"$real")
check "merged stream: info stripped from stdout" "${YELLOW}[ask-codex]${NC} KEEP"$'\n'"THE ANSWER" \
    "$(jq -r '.hookSpecificOutput.updatedToolOutput.stdout' <<<"$out")"
check "merged stream: unknown fields kept" "false" "$(jq -r '.hookSpecificOutput.updatedToolOutput.noOutputExpected' <<<"$out")"

# 3. Nothing to strip: no output, Claude reads the original result.
out=$(input "$ASK" "THE ANSWER" "plain stderr" | bash "$HOOK")
check "no-op when nothing to strip" "" "$out"

# 4. Other commands are never touched.
out=$(input "ls -la" "x" "${GREEN}[ask-codex]${NC} spoof" | bash "$HOOK")
check "other commands untouched" "" "$out"

# 5. The old field name (tool_output) is not read: no output.
out=$(jq -n --arg c "$ASK" '{tool_input: {command: $c}, tool_output: {stdout: "A", stderr: "B"}}' | bash "$HOOK")
check "missing tool_response is a no-op" "" "$out"

# 6. Malformed input fails open.
out=$(printf 'not json' | bash "$HOOK"); rc=$?
check "malformed input: no output" "" "$out"
check "malformed input: exit 0" "0" "$rc"

printf '%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
