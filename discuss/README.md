# discuss

Critical feature discussion and idea refinement tools for Claude Code.

## Running in a Herdr pane

`/discuss:adversarial-doc-review <doc> --pane` runs the review in a separate session in a sibling pane, instead of a subagent: the "new session with only the doc path" fallback, done for you. The report comes back here.

Inside [Herdr](https://herdr.dev) only; outside it, `--pane` says so and runs normally. Approvals and questions appear in the pane, with a Herdr notification. Flow and exit codes: `references/herdr-pane.md` (a synced copy of `shared/herdr-pane/` in the marketplace repo).

## Installation

```bash
# Add marketplace (if not already added)
/plugin marketplace add juanmhidalgo/claude-plugins

# Install plugin
/plugin install discuss@juanmhidalgo-plugins
```

## Commands

### `/discuss:feature <feature or idea>`

Critical analysis with a skeptical Staff Engineer perspective. Explores the codebase first with a single read-only Explore agent that returns `path:line` facts (HIGH-confidence findings cite them), identifies gaps, risks, and offers alternatives.

**Example:**
```
/discuss:feature add caching layer for API responses
```

---

### `/discuss:brainstorm <problem or feature>`

Generate 4-6 distinct approaches to solve a problem. Covers different tradeoffs: simple vs robust, build vs buy, different architectures.

**Example:**
```
/discuss:brainstorm user authentication system
```

---

### `/discuss:challenge <proposal>`

Argue AGAINST a proposal to stress-test it. Finds weaknesses before you commit. If your idea survives, proceed with confidence.

**Example:**
```
/discuss:challenge migrate to microservices
```

---

### `/discuss:tradeoffs <option1> vs <option2>`

Compare 2-4 specific options with structured pros/cons matrix. Produces decision criteria tailored to your project's context.

**Example:**
```
/discuss:tradeoffs REST vs GraphQL vs gRPC
```

## Skills

### `/discuss:grill <plan, decision, or idea>`

Interviews you until every decision is settled. Questions come in rounds: each round asks only what can be decided now, each question carries a recommended answer, and "yes" accepts it (reply `1 yes, 3 no: <reason>`). Facts it can look up in the code it looks up itself; only decisions reach you. Ends with a ledger of decisions and a pointer to `/feature-dev:spec`. No question cap; say "wrap up" to stop early.

**Example:**
```
/discuss:grill move session storage from cookies to Redis
```

---

### `/discuss:decide [where the questions are]`

Settles decisions that are already pending (open questions in `DECISIONS.md` or a spec, issues waiting on you, review findings, or the ones raised in the conversation), **one per turn**. Facts and already-settled questions it answers itself, citing the source, so only real decisions reach you. Each question comes as `<ID> (n de M)`, with options, the recommended one first, and why it beats the runner-up. Every answer is recorded where its question lives. Use `grill` when the decisions still have to be discovered; use `decide` when the list already exists.

**Example:**
```
/discuss:decide Q46 Q48 Q49 Q50 in docs/DECISIONS.md
```

---

### `/discuss:wait-what [the part that lost you]`

Your last message did not land. The agent re-explains it in the conversation's language: context first, short sentences, jargon defined or replaced, a table or diagram only when shorter than the prose, and shorter than the original. User-invoked only; the model never decides on its own that you are lost.

**Example:**
```
/discuss:wait-what the part about the frontier
```

---

### `/discuss:show-me [--local] [what to draw]`

Draws what you are discussing as an HTML page with inline SVG. It picks the form from the question: a **flow** (what crosses a boundary), a **topology** (who talks to whom), a **pipeline** (stages, actors, what each stage emits) or a **sequence** (numbered calls between services). It only draws what it can source, from the conversation, `file:line` or a doc section. Inferred or proposed parts are dashed and labelled. Under the diagram it puts a bold one-line takeaway, then its sources and its gaps. It publishes as a private artifact when an artifact tool is available, and otherwise writes a local file. `--local` (or "keep it local") skips the artifact even when it is available: it writes the file and opens it in your browser. Use it for material that should not leave your machine. It also triggers on its own when you ask to graph or draw something.

**Example:**
```
/discuss:show-me how a webhook from the external system becomes a domain event
/discuss:show-me --local the auth flow between the gateway and the services
```

---

### `/discuss:adversarial-doc-review <doc-path> [design|descriptive]`

Adversarial review of a technical document that already exists as a **file** — PRD, ADR, spec, RFC, architecture doc. Dispatches the `doc-adversary` subagent in a **fresh context** and reports only what would cause a bad architecture, design, or implementation decision. Not a proofreader and not a completeness checker.

Also triggers on "poke holes in this doc", "red team this design doc", "sanity check this spec".

**Example:**
```
/discuss:adversarial-doc-review docs/adr/0007-event-bus.md design
```

**Two modes:**

| Mode | For | Materiality judged by |
|------|-----|----------------------|
| `design` | Decisions not yet made or built (PRD, ADR, RFC, spec) | Cost of reversal |
| `descriptive` | Claims to describe a system that exists (architecture, data model, integration docs) | Cost of reversal **+** divergence from the code |

If both apply, `descriptive` runs first — a wrong base state invalidates the design review that follows.

**Before acting on the report:** spot-check two entries in its *Falsification attempts* section. Zero findings with an empty falsification log is a failed review, not a clean bill of health.

**After fixing the doc, run it again.** This is where a large share of the value is. In field testing the pattern reproduced twice: on both second passes, roughly a third of the findings were defects introduced by the *fix round* rather than by the original document — the fix round is written by someone who has just been told what was wrong and now believes they understand the problem. The re-run must not be told it is a second pass. Stop when a round yields no HIGH/MEDIUM, or when its findings are all ground an earlier round covered *in the same document*; if a third round still opens new HIGH territory, the document needs rewriting rather than a fourth patch.

**Documents travel in sets — fix the claim, not the file.** The reviewer sees one document at a time (deliberately), but a spec, a plan, and per-repo handoffs restate the same claims. Before re-reviewing, grep the siblings for the claim you just corrected. In field testing this was four of six findings in a third round.

**Out of scope:** READMEs, changelogs, code review, and ideas still in conversation with no file — use `/discuss:challenge` for that last one. Runbooks and checklists are out of scope *as runbooks* (an operator under pressure is a different severity model), but inside a document set they are still restatement sites: dispatch them with `SCOPE: restated claims only` so the design claims they inherit get reviewed. In field testing the excluded checklist was the one document carrying a retracted instruction that, if followed, would have made its own success criterion pass while removing a security control.

---

## Typical Workflow

```
/discuss:feature "vague idea"       → Identify problems
    ↓
/discuss:brainstorm                 → Generate alternatives
    ↓
/discuss:tradeoffs A vs B           → Compare top options
    ↓
/discuss:challenge                  → Stress-test decision
    ↓
/discuss:grill                      → Settle every open decision
                                      (/discuss:decide when the questions already exist)
    ↓
/feature-dev:spec                   → Formalize as structured spec
    ↓
/discuss:adversarial-doc-review     → Red-team the written spec/ADR
    ↓
/feature-dev:explore-plan           → Explore and plan implementation
```

`/discuss:challenge` and `/discuss:adversarial-doc-review` are the same skepticism at
two different stages: the first attacks an idea while it is still in conversation, the
second attacks a document after it is written — and must run in a fresh context, because
a reviewer that already holds the doc's framing cannot form an independent model of the
problem.

Each command ends by printing the next step, including cross-plugin suggestions. `grill` and `wait-what` are adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT).

## Needs

- Nothing beyond Claude Code: no `gh`, MCP servers, browser, or external CLIs
- A codebase to provide context (optional but recommended)
- Web access, only when a discussion uses WebFetch/WebSearch

## License

MIT License - See [LICENSE](../LICENSE) for details.
