# Changelog

## [1.3.1] - 2026-12-07

### Removed

- The `Stop` hooks in the frontmatter of `commands/architecture.md`, `commands/explore.md`, `commands/start.md`. They were declared as `- event: Stop`, a form Claude Code loads without error and never runs, so none of them ever fired; and a `Stop` hook's plain `echo` output is shown to neither Claude nor the user, so in the right form they would still print nothing. No behavior changes.

## [1.3.0] - 2026-10-02

### Added
- `architecture` takes `[ascii|html] [output-path]` and asks when no format is given. ASCII stays the default; HTML writes a standalone page with a Mermaid diagram (to the system temp directory unless a path is given) and opens it with `xdg-open`/`open`.

### Changed
- README gains a **Needs** section listing prerequisites (`gh`, MCP servers, browser, external CLIs), replacing the old Requirements list.

## [1.2.1] - 2026-09-22

### Fixed
- `start` no longer tells the model to use the Explore agent after spawning `onboard-discoverer`. `explore` states the scope to follow instead of "be thorough".

## [1.2.0] - 2026-04-16

### Changed
- Rewrote skill/command descriptions to contain only triggering conditions and boundaries, removing workflow step summaries that caused the model to shortcut skill bodies

## [1.1.1] - 2026-04-13

### Changed
- Upgrade `onboard-discoverer` and `architecture-mapper` agents from haiku to sonnet for better exploration quality

## [1.1.0] - 2026-03-11

### Added
- `onboard-discoverer` agent for thorough project analysis (tech stack, entry points, configuration)
- `architecture-mapper` agent for mapping project architecture (layers, components, boundaries, dependencies)

### Changed
- Commands now use Agent tool instead of Task tool
- `start` command uses dedicated `onboard:onboard-discoverer` subagent
- `architecture` command uses dedicated `onboard:architecture-mapper` subagent
- `explore` command uses generic Explore agent via Agent tool

## [1.0.0] - 2026-01-24

### Added
- `/onboard:start` - Generate onboarding guide for new developers
- `/onboard:explore` - Deep exploration of specific codebase topics
- `/onboard:architecture` - High-level architecture overview with diagrams
- All commands use Explore agent for thorough codebase investigation
