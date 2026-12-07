# Changelog

## [1.1.5] - 2026-12-07

### Removed

- The `Stop` hooks in the frontmatter of `commands/audit.md`, `commands/profile.md`. They were declared as `- event: Stop`, a form Claude Code loads without error and never runs, so none of them ever fired; and a `Stop` hook's plain `echo` output is shown to neither Claude nor the user, so in the right form they would still print nothing. No behavior changes.

## [1.1.4] - 2026-10-02

### Changed
- README gains a **Needs** section listing prerequisites (`gh`, MCP servers, browser, external CLIs), replacing the old Requirements list.

## [1.1.3] - 2026-09-22

### Fixed
- `audit` and `profile` no longer route users to each other in their descriptions. `audit` asks for each finding to be labeled measured or estimated instead of a caps-lock "never optimize without measurement" on a command that applies no fixes.

## [1.1.2] - 2026-05-07

### Changed
- Added `Do NOT use for…` boundary to `/performance:profile` description (directs broad scans to `/performance:audit`).

### Why
Aligns description with Anthropic's Claude Code best practices.

## [1.1.1] - 2026-05-06

### Changed
- Trimmed `performance-optimization` skill description to fit Claude Code's skill-listing budget.

## [1.1.0] - 2026-04-16

### Changed
- Rewrote skill/command descriptions to contain only triggering conditions and boundaries, removing workflow step summaries that caused the model to shortcut skill bodies

## [1.0.0] - 2026-04-04

### Added

- `audit` command: Performance audit with measure-first approach, anti-pattern scanning, and bottleneck identification
- `profile` command: Focused profiling of specific functions, endpoints, or components with timing data
- `performance-optimization` skill: Optimization workflow, Core Web Vitals targets, symptom decision tree, performance budgets
- Reference: Performance checklist for frontend (images, JS, CSS, network, rendering) and backend (database, API, infrastructure)
