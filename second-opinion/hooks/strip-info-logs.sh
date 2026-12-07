#!/usr/bin/env bash
# strip-info-logs.sh — PostToolUse hook for second-opinion.
#
# The ask-*.sh scripts write progress lines to stderr through log() (green
# "[ask-XXX]" prefix: "Ejecutando Codex...", "Prompt: ..."). They are noise to
# Claude. This hook removes those lines from the Bash result and keeps
# everything else: the AI's answer, warn()/err() lines, and any stderr the
# wrapped CLI wrote. Filtering by line instead of emptying a stream keeps error
# details even if the hook runs on a failed call.
#
# Input: the Bash result is under .tool_response (stdout, stderr, interrupted,
# isImage, ...). The hook returns hookSpecificOutput.updatedToolOutput with the
# same shape, so every other field passes through unchanged.
# Fails open: with no jq, malformed input, or nothing to strip, it exits 0
# without output and Claude reads the original result.

set -u

command -v jq >/dev/null 2>&1 || exit 0

INPUT=$(cat 2>/dev/null) || exit 0
[ -z "$INPUT" ] && exit 0

COMMAND=$(jq -r '.tool_input.command // ""' <<<"$INPUT" 2>/dev/null) || exit 0

# Only operate on ask-*.sh invocations from this plugin
if ! [[ "$COMMAND" =~ ask-(codex|gemini|claude|copilot)\.sh ]]; then
    exit 0
fi

# Info lines start with the green escape (ESC[0;32m) and an [ask-XXX] tag.
# Both streams are filtered: Claude Code 2.1.337 merges a Bash command's stderr
# into tool_response.stdout and leaves .stderr empty (measured).
jq -c '
    def strip:
        if type == "string" then
            split("\n")
            | map(select(test("^\u001b\\[0;32m\\[ask-(codex|gemini|claude|copilot)\\]") | not))
            | join("\n")
        else . end;
    .tool_response
    | select(type == "object")
    | . as $orig
    | (.stdout |= strip | .stderr |= strip) as $new
    | select($new != $orig)
    | {
        hookSpecificOutput: {
            hookEventName: "PostToolUse",
            updatedToolOutput: $new
        }
    }
' <<<"$INPUT" 2>/dev/null || exit 0
