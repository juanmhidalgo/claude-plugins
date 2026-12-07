---
name: decide
description: |
  Use when several decisions are already pending and the user wants to settle them one at
  a time: "vamos una a una", "haceme las preguntas de a una", "uno a uno con las opciones",
  "walk me through these one by one", "Q46, Q48 and Q50, one at a time". The questions
  already exist: open questions in a DECISIONS file or a spec, issues waiting on a human,
  review findings, or the ones raised in this conversation. Ends with every answer
  recorded where its question lives. Do NOT use to discover the decisions of a plan from scratch
  (/discuss:grill), to compare the options of one decision in depth (/discuss:tradeoffs),
  or for a one-pass critique (/discuss:feature).
argument-hint: "[where the questions are: a file, IDs, an issue label]"
allowed-tools: [Read, Grep, Glob, Edit, Agent, AskUserQuestion]
background: false
keywords:
  - decisions
  - one-at-a-time
  - open-questions
  - recommendation
triggers:
  - "vamos una a una"
  - "haceme las preguntas de a una"
  - "uno a uno con las preguntas y las opciones"
  - "walk me through the open questions one by one"
---

# Decide

Settle the pending decisions in: **$ARGUMENTS** (empty: the ones open in this conversation).

## 1. Collect

Take the questions from what the arguments name (a file, IDs such as `Q46 Q48`, an issue
label, a review output). With no arguments, take the ones raised in this conversation; if
there are none, look for an "Open questions" section in `DECISIONS.md`, the current
spec or plan, and ask which set to use only if you find more than one.

Keep each question's own ID. Give one (`D1`, `D2`…) only to questions that have none.

## 2. Triage: only decisions reach the user

Before asking anything, sort every question into one of three:

| Kind | What you do |
|---|---|
| A fact (the code, a log, a doc, the data answers it) | Find it yourself. For a broad search, dispatch an Agent with `subagent_type: "Explore"` and `model: "sonnet"`. |
| Already settled (an earlier decision, the spec, a repo convention answers it) | Resolve it and cite the source. |
| A decision (scope, product behaviour, risk accepted, cost, a trade-off only the user owns) | It goes to the user. |

Open with one short message: how many you resolved alone, each in one line with its
source, and that any of them can be reopened. Then how many remain, and which one you
start with and why.

## 3. Order

A question whose answer changes the options of others goes first. Then by impact: what
is hardest to reverse, or blocks the most work. Never ask a question whose options
depend on an answer you have not heard yet.

## 4. Ask exactly one per turn

One question per turn, always. Four short questions in one picker is still a batch.

- **Header:** `<ID> (n de M)`, or `(n of M)` in English: the user always knows how many are left.
- **Question:** one or two plain sentences in the conversation's language: what is at stake and what happens today. Replace internal jargon with the plain word, or define it.
- **Options:** two to four, the recommended one first and marked "(Recomendado)" / "(Recommended)". Each option's description states its consequence, not just its name.
- **Why:** one or two lines on why the recommendation beats the runner-up, not only why it is good.

Use `AskUserQuestion` with a single question. When the setup does not fit a picker (it
needs a table, code, or more than about three lines of context), write the question as
text with options `A`, `B`, `C` and the recommendation, and wait for the reply.

An answer outside the options ("A, but open an issue for C") is a full answer: carry out
the follow-up, and show a draft before anything that leaves the repo (an issue, a comment).

| If you catch yourself thinking | Why it is wrong |
|---|---|
| "These four are short and independent, one picker is faster" | Observed: the user asked "uno a uno" and got four per picker; it is the exact thing they asked not to get. |
| "The user will accept the recommendation anyway, I'll just state it" | Accepting is their call; a recommendation recorded without an answer is a decision you made for them. |
| "I'll list all the questions first so they see the whole picture" | Give the count and the order in one line; the questions themselves come one per turn. |

After each answer, recompute: if it unblocks, voids or adds questions, say so in one line
("With this, Q23 no longer applies") and adjust M.

## 5. Record as you go

Record each answer right after it is given, where the question lives:

- **A file** (`DECISIONS.md`, a spec): edit the entry now: decided, the answer, who decided (the user, or the user accepting the recommendation), the date.
- **Issues**: collect the comments and post them at the end, after showing the list and getting one confirmation.
- **The conversation**: the ledger is the record.

Do not commit unless the user asks. "Skip" or "later" leaves a question open: never record
it as accepted. "Wrap up" ends the asking: go straight to the ledger.

## 6. Close

Print the ledger:

| ID | Decision | Answer | Decided by |
|---|---|---|---|

Then the questions you resolved alone (with their source), and the ones still open. End
with one line naming the next step (commit the record, `/feature-dev:spec`, resume the
work the decisions were blocking).
