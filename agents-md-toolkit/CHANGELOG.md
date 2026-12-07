# Changelog

All notable changes to the agents-md-toolkit plugin will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.10.1] - 2026-12-07

### Removed

- The `Stop` hooks in the frontmatter of `commands/analyze-claude-md.md`, `commands/init.md`, `commands/optimize-claude-md.md`. They were declared as `- event: Stop`, a form Claude Code loads without error and never runs, so none of them ever fired; and a `Stop` hook's plain `echo` output is shown to neither Claude nor the user, so in the right form they would still print nothing. No behavior changes.

## [0.10.0] - 2026-11-01

### Changed
- **Renamed to `agents-md-toolkit`** (formerly `claude-md-toolkit`): the `claude-` prefix is reserved for plugin names and `claude plugin validate --strict` refused the marketplace over it. The plugin is about the CLAUDE.md / AGENTS.md instructions files, hence the name. Install it as `agents-md-toolkit@juanmhidalgo-plugins`; the commands are now `/agents-md-toolkit:init`, `/agents-md-toolkit:analyze-claude-md` and `/agents-md-toolkit:optimize-claude-md`. The skill keeps its name (`claude-md-best-practices`).
- The two command references moved out of `commands/` (`commands/init.references/…` → `references/init-standalone-detection-and-templates.md`, `commands/optimize-claude-md.references/…` → `references/optimize-levels-and-strategies.md`): the validator reads every `.md` under `commands/` as a command and warned about their missing frontmatter. The commands point at them through `${CLAUDE_PLUGIN_ROOT}/references/`.
- `plugin.json` `skills[0]` points to the skill's directory (`./skills/claude-md-best-practices`), not to its `SKILL.md`, as the validator requires.

## [0.9.1] - 2026-10-02

### Changed
- README gains a **Needs** section listing prerequisites (`gh`, MCP servers, browser, external CLIs).

## [0.9.0] - 2026-09-22

### Changed
- **Critical rules are stated with their reason, not with persuasion language.** `references/persuasion.md` is replaced by `references/critical-rules.md`: one plain statement per rule with its reason, mechanically checkable rules moved to hooks, and emphasis reserved for a rule observed being skipped. Current models follow instructions literally, so `YOU MUST` / `No exceptions` / `IMMEDIATELY` made them over-apply rules in cases they were not written for.
- `analyze-claude-md` no longer scores files up for persuasion principles, and `init` / `optimize-claude-md` no longer inject them into generated CLAUDE.md files; the standalone template's code-quality rule is one line with its reason.
- Token estimates are measured with `wc -w` instead of guessed at 8 tokens/line; dropped the unsourced "40-60%" XML-tags claim and the hardcoded 200K context-window figure.

## [0.8.0] - 2026-05-07

### Changed
- Split `/agents-md-toolkit:init` (363 → 145 lines) into core + `init.references/standalone-detection-and-templates.md`. Workflow stays inline; framework-detection bash, template selection, the generic-small template body, and error-handling tables move to references.
- Split `/agents-md-toolkit:optimize-claude-md` (241 → 83 lines) into core + `optimize-claude-md.references/levels-and-strategies.md`. Workflow stays inline; per-level optimization scopes, XML structure target, conciseness moves, and the full success message move to references.

### Why
Aligns with Anthropic's Claude Code progressive-disclosure best practice. No behavior changes.

## [0.7.1] - 2026-05-06

### Changed
- Trimmed `claude-md-best-practices` skill description to fit Claude Code's skill-listing budget.

## [0.7.0] - 2026-04-16

### Changed
- Rewrote skill/command descriptions to contain only triggering conditions and boundaries, removing workflow step summaries that caused the model to shortcut skill bodies

## [0.6.0] - 2026-01-24

### Changed
- Refactored `claude-md-best-practices` skill with progressive disclosure pattern
  - Reduced SKILL.md from 349 lines to ~120 lines (65% reduction)
  - Moved detailed examples to `references/` directory:
    - `references/patterns.md` - XML patterns and examples
    - `references/persuasion.md` - Persuasion principles with examples
    - `references/optimization.md` - CLAUDE.md optimization patterns
    - `references/anti-patterns.md` - Anti-pattern table and checklist
  - Core instructions now load fast, detailed content loads on-demand
  - Follows Anthropic's recommended skill structure

### Improved
- Token efficiency: Full skill only loaded when references are needed
- Better context management for large skills

## [0.5.0] - 2026-01-23

### Added
- Added `hooks` to all commands (`analyze-claude-md`, `optimize-claude-md`, `init`) for next step guidance

### Improved
- Updated `claude-md-best-practices` skill description with "when NOT to use" guidance
- Skill now explicitly states it should NOT be used for general prompt engineering or non-CLAUDE.md files

## [0.4.0] - 2026-01-15

### Added
- Added `keywords` and `triggers` fields to all commands and skill for improved discoverability
- Commands now include semantic keywords for search and natural language triggers for intent matching
- Plugin-level keywords and triggers added to plugin.json

### Changed
- Skill description simplified (triggers moved to dedicated field)

## [0.3.3] - 2026-01-08

### Fixed
- Use explicit path instead of wildcards for skills in plugin.json
  - Changed from `./skills/*/SKILL.md` to `./skills/claude-md-best-practices/SKILL.md`
  - Wildcard patterns not supported by plugin system
  - Resolves persistent "skills path not found" error

## [0.3.2] - 2026-01-08

### Fixed
- Fixed skills path pattern in plugin.json to correctly match nested SKILL.md files
  - Changed from `./skills/*` to `./skills/*/SKILL.md`
  - Resolves "skills path not found" error during plugin installation
  - Plugin now correctly discovers skills in subdirectories

## [0.3.1] - 2026-01-08

### Fixed
- Fixed skills path in plugin.json from `./skills/*/claude-md-best-practices` to `./skills/*`
  - Corrected wildcard pattern to match actual directory structure
  - Plugin now loads skills correctly without path resolution errors

## [0.3.0] - 2026-01-07

### Added
- **New `/agents-md-toolkit:init` command** - Initialize or enhance CLAUDE.md with dual-mode support
  - **Enhance mode** (default): Optimizes existing CLAUDE.md generated by Claude Code's `/init` command
    - Leverages Anthropic's built-in project analysis from `/init`
    - Applies XML structure, priority attributes, and persuasion principles on top
    - Benefits from future improvements to `/init` by Anthropic
  - **Standalone mode** (`--standalone` flag): Generates optimized CLAUDE.md from scratch
    - Analyzes project automatically (size, framework, structure)
    - Selects appropriate template based on detected framework
    - Includes framework-specific rules and best practices
  - **Framework templates** included for common project types:
    - Generic (small/medium/large projects)
    - Django (Python web framework)
    - FastAPI (Python async API framework)
    - React (JavaScript UI library)
  - Smart project detection:
    - Detects project size (LOC) and sets appropriate token targets
    - Identifies framework from files (manage.py, package.json, etc.)
    - Falls back to generic template if detection fails
  - Safety features:
    - Creates backups before modifying existing files
    - Validates token count against targets
    - Clear error messages for missing prerequisites

### Improved
- Plugin now offers complete CLAUDE.md lifecycle management:
  1. `/agents-md-toolkit:init` - Generate or enhance
  2. `/agents-md-toolkit:analyze-claude-md` - Validate quality
  3. `/agents-md-toolkit:optimize-claude-md` - Iterative refinement

## [0.2.1] - 2026-01-07

### Fixed
- Fixed plugin.json schema validation errors
  - Added required `./` prefix to command paths
  - Added required `./` prefix to skill paths
  - Plugin now installs correctly without validation errors

## [0.2.0] - 2026-01-07

### Changed
- **Optimized all command and skill files using Anthropic's best practices (dog-fooding)**
  - Applied XML tag structure throughout all files for better parseability
  - Reduced token count by 30% (8,136 → 5,776 tokens)
  - Added proper hierarchy with nested tags and priority attributes
  - Consolidated repetitive content into structured sections
  - Removed verbose explanations of basic concepts

### Improved
- `/analyze-claude-md` command (214 → 165 lines, -23%)
  - Added XML tags for analysis criteria sections
  - Used `<context>`, `<task>`, and structured output format
  - Added `<rule priority="blocking">` for critical requirements
  - Improved clarity with weighted analysis dimensions

- `/optimize-claude-md` command (384 → 222 lines, -43%)
  - Restructured with clear XML workflow steps
  - Added persuasion principles (Authority: "YOU MUST", Scarcity: "IMMEDIATELY")
  - Consolidated optimization level descriptions
  - Improved safety checks with blocking priority

- `claude-md-best-practices` skill (419 → 335 lines, -21%)
  - Organized with semantic XML tags for each major section
  - Added clear examples with `<pattern_N>` naming
  - Consolidated persuasion principles section
  - Improved anti-patterns table format

### Technical
- Total line reduction: 1,017 → 722 lines (-30%)
- Total token savings: ~2,360 tokens (-30%)
- Created backups in `.backups/` directory for reference
- Maintained all essential content while improving structure

## [0.1.0] - 2026-01-07

### Added
- Initial release of agents-md-toolkit plugin
- `/analyze-claude-md` command - Comprehensive analysis of CLAUDE.md files against Anthropic's best practices
  - Analyzes structure (XML tags, hierarchy, consistency)
  - Evaluates conciseness (token efficiency, verbosity)
  - Checks content quality (essential sections, references, sensitive data)
  - Reviews memory patterns (imports, modularization)
  - Generates optimization score (0-100) with detailed recommendations
  - Provides token efficiency report with savings estimates
- `/optimize-claude-md` command - Automated optimization with three levels
  - Conservative: Add XML tags without content changes
  - Moderate (default): XML tags + consolidation + verbosity reduction
  - Aggressive: Complete restructuring for maximum token efficiency
  - Creates automatic backups before changes
  - Shows preview with side-by-side comparisons
  - Supports save-as-new or in-place optimization
- `claude-md-best-practices` skill - Consolidated Anthropic guidelines
  - XML tag usage patterns and best practices
  - CLAUDE.md structure and organization guidelines
  - Memory system hierarchy and modularization patterns
  - Persuasion principles for rule enforcement
  - Token efficiency optimization techniques
  - Quality checklist and anti-patterns to avoid
  - References official Anthropic documentation:
    - XML Tags: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/use-xml-tags
    - CLAUDE.md Guidelines: https://claude.com/blog/using-claude-md-files
    - Memory System: https://code.claude.com/docs/en/memory

### Features
- Automatic file location (checks `./CLAUDE.md`, `./.claude/CLAUDE.md`)
- Backup creation with timestamps before optimization
- Token savings estimation and reporting
- Side-by-side before/after previews
- Safety checks for content preservation and sensitive data
- Modular organization support (`.claude/rules/*.md`)
- Path-specific rules detection (YAML frontmatter)
