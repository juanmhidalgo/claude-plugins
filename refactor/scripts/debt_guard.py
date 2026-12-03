#!/usr/bin/env python3
"""Turn a debt scan and its triage into prevention proposals, backed by what the repo already has.

Reads the JSON that debt_scan.py wrote and the triage result that /refactor:debt-scan
saved, takes an inventory of the guard tooling the repository already configures
(linters, pre-commit, CI, semgrep, import-linter, knip, jscpd, CODEOWNERS), and maps
every DEBT verdict to the rule that would have stopped it:

    complexity        -> complexity gate (ruff C90 / ESLint complexity) with a baseline
    clone/*           -> duplication gate on the diff (jscpd)
    clone/versioned-copy, decide-version -> deprecation register (DEPRECATED.md)
    clone/half-extraction -> shared-module guard (needs a rule written from the finding)
    literal/*         -> single-source rule for the literal (needs a rule written)
    unused/*          -> knip in CI with the current findings as the baseline

A rule is proposed only from a DEBT verdict. INTENDED verdicts become exclusions
of the rule that would otherwise flag them; a kind whose triaged candidates were
all NOT_DEBT is listed as not recommended; a kind nobody triaged is listed as
untriaged. Each proposal says whether the tool is new, already there without the
rule (extend) or already enforcing it (present), and how many existing findings
the baseline would freeze. Nothing is written into the repository.

Stdlib only (Python 3.11+ for tomllib).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

DEFAULT_THRESHOLDS = {'complexity': 15, 'function_lines': 80, 'clone_min_lines': 8, 'clone_min_tokens': 70}

ESLINT_CONFIGS = ['eslint.config.js', 'eslint.config.mjs', 'eslint.config.cjs', 'eslint.config.ts',
                  '.eslintrc', '.eslintrc.js', '.eslintrc.cjs', '.eslintrc.json', '.eslintrc.yml', '.eslintrc.yaml']
RUFF_CONFIGS = ['ruff.toml', '.ruff.toml', 'pyproject.toml']
KNIP_CONFIGS = ['knip.json', '.knip.json', 'knip.jsonc', '.knip.jsonc', 'knip.ts', 'knip.config.ts', 'knip.config.js']
CI_GLOBS = ['.github/workflows/*.yml', '.github/workflows/*.yaml', '.gitlab-ci.yml',
            'bitbucket-pipelines.yml', '.circleci/config.yml']
CI_TOOLS = {
    'ruff': r'\bruff\b', 'eslint': r'\beslint\b', 'jscpd': r'\bjscpd\b', 'knip': r'\bknip\b',
    'semgrep': r'\bsemgrep\b', 'import-linter': r'\b(lint-imports|import-linter|importlinter)\b',
    'pre-commit': r'\bpre-commit\b', 'debt-scan': r'debt[-_]scan',
    'npm-lint': r'\b(npm|pnpm|yarn)\s+(run\s+)?lint\b',
}
# ESLint 9.24 added bulk suppressions (eslint-suppressions.json): a real baseline file.
ESLINT_SUPPRESSIONS = (9, 24)

# rule -> which (kind, subkind) verdicts it answers. '*' matches any subkind.
RULES = {
    'complexity-gate': [('complexity', '*')],
    'duplication-gate': [('clone', '*')],
    'deprecation-register': [('clone', 'versioned-copy')],
    'shared-module-guard': [('clone', 'half-extraction')],
    'literal-source': [('literal', '*')],
    'unused-gate': [('unused', '*')],
}
RULE_ORDER = list(RULES) + ['scheduled-scan']


# --- reading the repo ------------------------------------------------------------------

def read(path: Path) -> str:
    try:
        return path.read_text(errors='replace')
    except OSError:
        return ''


def load_toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def rel(repo: Path, path: Path) -> str:
    return path.relative_to(repo).as_posix()


def first_existing(dirs: list[Path], names: list[str]) -> Path | None:
    for d in dirs:
        for n in names:
            if (d / n).is_file():
                return d / n
    return None


def ruff_inventory(repo: Path, root_dir: Path) -> dict:
    """Where ruff is configured and whether C90 is selected."""
    for d in [root_dir, repo] if root_dir != repo else [repo]:
        for name in RUFF_CONFIGS:
            path = d / name
            if not path.is_file():
                continue
            data = load_toml(path)
            cfg = data.get('tool', {}).get('ruff') if name == 'pyproject.toml' else data
            if cfg is None:
                continue
            lint = cfg.get('lint', {})
            selected = [*cfg.get('select', []), *cfg.get('extend-select', []),
                        *lint.get('select', []), *lint.get('extend-select', [])]
            mccabe = lint.get('mccabe', cfg.get('mccabe', {}))
            return {
                'config': rel(repo, path),
                'complexity': any(s in ('ALL', 'C', 'C9', 'C90', 'C901') for s in selected),
                'max_complexity': mccabe.get('max-complexity'),
            }
    return {'config': None, 'complexity': False, 'max_complexity': None}


def version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.findall(r'\d+', text)[:3])


def eslint_inventory(repo: Path, root_dir: Path, package: dict) -> dict:
    path = first_existing([root_dir, repo], ESLINT_CONFIGS)
    text = read(path) if path else json.dumps(package.get('eslintConfig', ''))
    installed = load_json(root_dir / 'node_modules' / 'eslint' / 'package.json').get('version')
    return {
        'config': rel(repo, path) if path else ('package.json' if package.get('eslintConfig') else None),
        'complexity': bool(re.search(r'["\']?complexity["\']?\s*:', text)),
        'max_lines_per_function': 'max-lines-per-function' in text,
        'version': installed,
        'bulk_suppressions': bool(installed) and version_tuple(installed) >= ESLINT_SUPPRESSIONS,
    }


def knip_inventory(repo: Path, root_dir: Path, package: dict) -> dict:
    path = first_existing([root_dir], KNIP_CONFIGS)
    scripts = [k for k, v in package.get('scripts', {}).items() if 'knip' in str(v)]
    return {'config': rel(repo, path) if path else ('package.json' if 'knip' in package else None), 'scripts': scripts}


def ci_files(repo: Path) -> list[Path]:
    return sorted({p for g in CI_GLOBS for p in repo.glob(g) if p.is_file()})


def inventory(repo: Path, roots: list[dict]) -> dict:
    precommit = repo / '.pre-commit-config.yaml'
    precommit_text = read(precommit)
    ci = ci_files(repo)
    ci_text = {rel(repo, p): read(p) for p in ci}
    root_package = load_json(repo / 'package.json')
    semgrep = [rel(repo, p) for p in (repo / '.semgrep.yml', repo / '.semgrep.yaml', repo / '.semgrep') if p.exists()]
    importlinter = (repo / '.importlinter').is_file() or '[importlinter' in read(repo / 'setup.cfg') \
        or 'importlinter' in load_toml(repo / 'pyproject.toml').get('tool', {})
    deprecated = sorted(rel(repo, p) for p in repo.glob('**/DEPRECATED.md')
                        if 'node_modules' not in p.parts and '.git' not in p.parts)
    repo_level = {
        'pre_commit': {
            'config': '.pre-commit-config.yaml' if precommit.is_file() else None,
            'hooks': re.findall(r'^\s*-?\s*id:\s*([\w.-]+)', precommit_text, re.M),
        },
        'husky': (repo / '.husky').is_dir(),
        'lint_staged': 'lint-staged' in root_package or (repo / '.lintstagedrc').exists()
                       or any(repo.glob('.lintstagedrc.*')) or any(repo.glob('lint-staged.config.*')),
        'ci': list(ci_text),
        'ci_mentions': {tool: [f for f, t in ci_text.items() if re.search(rx, t)]
                        for tool, rx in CI_TOOLS.items()},
        'precommit_mentions': [tool for tool, rx in CI_TOOLS.items() if re.search(rx, precommit_text)],
        'semgrep': semgrep,
        'import_linter': importlinter,
        'jscpd_config': '.jscpd.json' if (repo / '.jscpd.json').is_file() else None,
        'codeowners': next((p for p in ('.github/CODEOWNERS', 'CODEOWNERS', 'docs/CODEOWNERS')
                            if (repo / p).is_file()), None),
        'deprecated_docs': deprecated,
        'debt_scan_config': (repo / '.debt-scan.toml').is_file(),
    }
    per_root = {}
    for root in roots:
        root_dir = repo / root['path']
        entry: dict = {'stack': root['stack']}
        if root['stack'] == 'python':
            entry['ruff'] = ruff_inventory(repo, root_dir)
        else:
            package = load_json(root_dir / 'package.json')
            entry['eslint'] = eslint_inventory(repo, root_dir, package)
            entry['knip'] = knip_inventory(repo, root_dir, package)
            entry['jscpd_script'] = [k for k, v in package.get('scripts', {}).items() if 'jscpd' in str(v)]
        per_root[root['path']] = entry
    return {'repo': repo_level, 'roots': per_root}


# --- mapping verdicts to rules -----------------------------------------------------------

def root_of(path: str, roots: list[dict]) -> str:
    """The deepest root that contains the path ('.' contains everything)."""
    best = '.'
    for r in roots:
        p = r['path'].rstrip('/')
        if p != '.' and (path == p or path.startswith(p + '/')) and len(p) > len(best if best != '.' else ''):
            best = p
    return best


def answers(rule: str, kind: str, subkind: str) -> bool:
    return any(k == kind and s in ('*', subkind) for k, s in RULES[rule])


def triage_entries(triage: dict) -> list[dict]:
    """Every triaged candidate as {id, kind, subkind, files, verdict, action, title, why}."""
    out = []
    for key, verdict in (('backlog', 'DEBT'), ('intended', 'INTENDED'), ('not_debt', 'NOT_DEBT'), ('unsure', 'UNSURE')):
        for c in triage.get(key, []) or []:
            t = c.get('triage', {})
            out.append({
                'id': c.get('id'), 'kind': c.get('kind'), 'subkind': c.get('subkind'), 'files': c.get('files', []),
                'verdict': t.get('verdict', verdict), 'action': t.get('action'),
                'title': t.get('title') or c.get('title'), 'why': t.get('why', ''), 'priority': c.get('priority'),
            })
    return out


def candidate_key(c: dict) -> tuple:
    return (c.get('kind'), c.get('subkind'), tuple(sorted(c.get('files') or [])))


def merge_triages(scan: dict, triages: list[dict]) -> tuple[list[dict], int]:
    """Entries from several triage files, oldest first: a later verdict on the same candidate wins.

    Candidate ids are assigned per scan, so entries are matched to the current scan by
    kind, subkind and files and take its id; one that is no longer in the scan is dropped.
    """
    ids = {candidate_key(c): c['id'] for c in scan.get('candidates', [])}
    merged: dict[tuple, dict] = {}
    dropped = 0
    for tri in triages:
        for e in triage_entries(tri):
            key = candidate_key(e)
            if key not in ids:
                dropped += 1
                continue
            merged[key] = {**e, 'id': ids[key]}
    return list(merged.values()), dropped


def entry_root(e: dict, roots: list[dict]) -> str:
    return root_of(e['files'][0], roots) if e['files'] else '.'


def jscpd_percentage(scan: dict, root: str) -> float | None:
    for st in scan.get('detectors', []):
        if st['detector'] == 'jscpd' and st['root'] == root and st['status'] == 'ran':
            m = re.search(r'\(([\d.]+)%\)', st.get('note', ''))
            return float(m.group(1)) if m else None
    return None


def detector_ran(scan: dict, detector: str, root: str) -> bool:
    return any(st['detector'] == detector and st['root'] == root and st['status'] == 'ran'
               for st in scan.get('detectors', []))


def candidates_in(scan: dict, roots: list[dict], root: str, kind: str) -> list[dict]:
    return [c for c in scan.get('candidates', [])
            if c['kind'] == kind and c['files'] and root_of(c['files'][0], roots) == root]


def hook_place(inv: dict, stack: str) -> str:
    repo = inv['repo']
    if stack == 'python' and repo['pre_commit']['config']:
        return 'pre-commit (it already runs in CI)' if repo['ci_mentions']['pre-commit'] else 'pre-commit'
    if stack != 'python' and (repo['husky'] or repo['lint_staged']):
        return 'lint-staged / husky'
    if repo['pre_commit']['config']:
        return 'pre-commit'
    return 'CI' if repo['ci'] else 'CI (no CI configuration found)'


def complexity_proposal(scan, inv, roots, root, stack, thresholds) -> dict:
    found = candidates_in(scan, roots, root, 'complexity')
    over = [c for c in found if c.get('metric', {}).get('complexity', 0) >= thresholds['complexity']]
    long_ = [c for c in found if c.get('metric', {}).get('lines', 0) >= thresholds['function_lines']]
    prefix = '' if root == '.' else f'{root}/'
    if stack == 'python':
        ruff = inv['roots'][root]['ruff']
        status = 'present' if ruff['complexity'] else ('extend' if ruff['config'] else 'new')
        tool = 'ruff C901'
        config = (f"[tool.ruff.lint]\nextend-select = [\"C90\"]\n\n[tool.ruff.lint.mccabe]\n"
                  f"max-complexity = {thresholds['complexity']}")
        baseline = (f"`ruff check {prefix or '.'} --select C901 --add-noqa` once: each of the {len(over)} "
                    "existing functions gets a visible `# noqa: C901`; a new one fails.")
        where = ruff['config']
    else:
        es = inv['roots'][root]['eslint']
        status = 'present' if es['complexity'] else ('extend' if es['config'] else 'new')
        tool = 'ESLint complexity + max-lines-per-function'
        config = (f"rules: {{\n  complexity: ['error', {thresholds['complexity']}],\n"
                  f"  'max-lines-per-function': ['error', {{ max: {thresholds['function_lines']}, "
                  "skipBlankLines: true, skipComments: true }],\n}")
        if es['bulk_suppressions']:
            baseline = (f"`eslint {prefix or '.'} --suppress-rule complexity --suppress-rule max-lines-per-function` "
                        f"once: the {len(found)} existing functions go to `eslint-suppressions.json`, which "
                        "`--prune-suppressions` shrinks as they are fixed.")
        else:
            baseline = (f"ESLint {es['version'] or '(not installed)'} has no bulk suppressions (9.24+): either "
                        f"upgrade, or freeze the {len(found)} existing functions with a per-line "
                        "`// eslint-disable-next-line complexity` added by a codemod.")
        where = es['config']
    repo = inv['repo']
    runner = 'ruff' if stack == 'python' else 'eslint'
    enforced = bool(repo['ci_mentions'][runner] or repo['ci_mentions']['pre-commit'] and runner in repo['precommit_mentions']
                    or (stack != 'python' and (repo['ci_mentions']['npm-lint'] or repo['husky'] or repo['lint_staged'])))
    baseline += ' Counts are production code only: the scan excluded tests, migrations and generated code.'
    return {'tool': tool, 'status': status, 'config_file': where, 'config': config, 'enforced': enforced,
            'baseline': {'existing': len(found), 'over_complexity': len(over), 'over_lines': len(long_),
                         'how': baseline}}


def duplication_proposal(scan, inv, root, thresholds) -> dict:
    repo = inv['repo']
    present = bool(repo['ci_mentions']['jscpd']) or 'jscpd' in repo['precommit_mentions'] \
        or bool(inv['roots'][root].get('jscpd_script'))
    status = 'present' if present else ('extend' if repo['jscpd_config'] else 'new')
    target = root if root != '.' else '.'
    config = (f"npx jscpd@5 {target} --min-tokens {thresholds['clone_min_tokens']} "
              f"--min-lines {thresholds['clone_min_lines']} --reporters json --output <dir>\n"
              "# then fail only when a clone overlaps lines the PR changed:\n"
              "# cross the report with `git diff --unified=0 origin/<base>...HEAD`")
    return {'tool': 'jscpd v5 on the diff', 'status': status, 'config_file': repo['jscpd_config'], 'config': config,
            'baseline': {'duplication_pct': jscpd_percentage(scan, root),
                         'how': 'No baseline file: old clones never fail, only a clone that touches changed lines. '
                                "jscpd's own --threshold is global and cannot ratchet."}}


def unused_proposal(scan, inv, roots, root) -> dict:
    knip = inv['roots'][root]['knip']
    in_ci = bool(inv['repo']['ci_mentions']['knip'])
    status = 'present' if in_ci else ('extend' if knip['config'] or knip['scripts'] else 'new')
    found = candidates_in(scan, roots, root, 'unused')
    files = sum(len(c['files']) for c in found if c['subkind'] == 'files')
    deps = sum(len(c['files']) for c in found if c['subkind'] == 'dependencies')
    return {'tool': 'knip in CI', 'status': status, 'config_file': knip['config'],
            'config': '{\n  "ignore": [<the files knip reports today>],\n  "ignoreDependencies": [<today\'s list>]\n}',
            'baseline': {'existing_files': files, 'existing_dependencies': deps,
                         'how': f'List the {files} files and {deps} dependencies knip reports today in the knip '
                                'config; CI runs `knip --include files,dependencies` and fails on anything new.'}}


def build(scan: dict, triage: dict | list[dict], repo: Path, head: str | None) -> dict:
    roots = scan.get('roots', [])
    thresholds = {**DEFAULT_THRESHOLDS, **(scan.get('thresholds') or {})}
    inv = inventory(repo, roots)
    entries, dropped = merge_triages(scan, triage if isinstance(triage, list) else [triage])
    stack = {r['path']: r['stack'] for r in roots}

    proposals, not_recommended, untriaged = [], [], []

    def related(rule: str, root: str | None = None) -> dict[str, list[dict]]:
        by = {'DEBT': [], 'INTENDED': [], 'NOT_DEBT': [], 'UNSURE': []}
        for e in entries:
            if answers(rule, e['kind'], e['subkind']) and (root is None or entry_root(e, roots) == root):
                by.setdefault(e['verdict'], []).append(e)
        return by

    def exclusions(items: list[dict]) -> list[dict]:
        return [{'from': e['id'], 'paths': e['files'], 'reason': e['why'] or e['title']} for e in items]

    def evidence(items: list[dict]) -> list[dict]:
        return [{'id': e['id'], 'title': e['title'], 'files': e['files'][:4], 'priority': e['priority']} for e in items]

    def skip(rule: str, root: str | None, by: dict, kind: str) -> None:
        """No DEBT verdict for this rule: untriaged if candidates are left, else not recommended."""
        judged = by['NOT_DEBT'] + by['INTENDED'] + by['UNSURE']
        seen = {e['id'] for e in judged}
        pending = [c for c in scan.get('candidates', []) if answers(rule, c['kind'], c['subkind'])
                   and c['files'] and (root is None or root_of(c['files'][0], roots) == root) and c['id'] not in seen]
        where = {'rule': rule, 'root': root}
        verdicts = ', '.join(f"{e['id']} {e['verdict']}" for e in judged)
        if pending:
            untriaged.append({**where, 'kind': kind, 'candidates': len(pending), 'top': [c['id'] for c in pending[:5]],
                              'judged': verdicts or None})
        elif judged:
            not_recommended.append({**where, 'reason': f'the triage judged every candidate: {verdicts}',
                                    'evidence': evidence(judged)})

    for root in [r['path'] for r in roots]:
        st = stack[root]
        for rule, builder, kind, detector in (
            ('complexity-gate', lambda: complexity_proposal(scan, inv, roots, root, st, thresholds), 'complexity',
             'ruff' if st == 'python' else 'eslint'),
            ('duplication-gate', lambda: duplication_proposal(scan, inv, root, thresholds), 'clone', 'jscpd'),
            ('unused-gate', lambda: unused_proposal(scan, inv, roots, root), 'unused', 'knip'),
        ):
            if rule == 'unused-gate' and st == 'python':
                continue
            if rule == 'complexity-gate' and st == 'react':
                continue
            by = related(rule, root)
            if not by['DEBT']:
                skip(rule, root, by, kind)
                continue
            p = builder()
            if not detector_ran(scan, detector, root) and rule != 'duplication-gate':
                p['baseline']['how'] += f' ({detector} did not run in the scan: the count is a lower bound.)'
            proposals.append({'rule': rule, 'root': root, 'stack': st, 'place': hook_place(inv, st),
                              'evidence': evidence(by['DEBT']), 'exclusions': exclusions(by['INTENDED']), **p})

    # Repo-level rules.
    by = related('deprecation-register')
    versioned = by['DEBT'] + [e for e in entries if e['verdict'] == 'DEBT' and e['action'] == 'decide-version'
                              and e not in by['DEBT']]
    if versioned:
        docs = inv['repo']['deprecated_docs']
        proposals.append({
            'rule': 'deprecation-register', 'root': '.', 'stack': None, 'place': 'repo docs + CI comment',
            'tool': 'DEPRECATED.md per old version', 'status': 'extend' if docs else 'new', 'config_file': None,
            'config': 'DEPRECATED.md beside the old version: what replaces it, the removal condition or date, '
                      'the tracking issue.',
            'baseline': {'how': f'{len(versioned)} versioned pair(s) today; each gets its entry.',
                         'existing_docs': docs},
            'evidence': evidence(versioned), 'exclusions': exclusions(by['INTENDED']),
        })
    else:
        skip('deprecation-register', None, by, 'clone/versioned-copy')

    for rule, tool, kind in (('shared-module-guard', 'local hook or semgrep rule per shared module', 'clone/half-extraction'),
                             ('literal-source', 'semgrep rule: the literal only in its source module', 'literal')):
        by = related(rule)
        if not by['DEBT']:
            skip(rule, None, by, kind)
            continue
        present = bool(inv['repo']['semgrep'])
        proposals.append({
            'rule': rule, 'root': '.', 'stack': None, 'place': hook_place(inv, 'python' if 'python' in stack.values() else 'js'),
            'tool': tool, 'status': 'extend' if present else 'new', 'config_file': (inv['repo']['semgrep'] or [None])[0],
            'config': None, 'needs_authoring': True,
            'baseline': {'how': 'Write the rule from each finding: the shared module it must import from, or the '
                                'module that owns the literal. Existing copies stay until the backlog item lands.'},
            'evidence': evidence(by['DEBT']), 'exclusions': exclusions(by['INTENDED']),
        })

    if proposals:
        intended = [e for e in entries if e['verdict'] == 'INTENDED']
        proposals.append({
            'rule': 'scheduled-scan', 'root': '.', 'stack': None, 'place': 'scheduled job',
            'tool': '/refactor:debt-scan on a schedule', 'status': 'extend' if inv['repo']['debt_scan_config'] else 'new',
            'config_file': '.debt-scan.toml' if inv['repo']['debt_scan_config'] else None,
            'config': '\n\n'.join(f'[[intentional]]\npaths = {json.dumps(e["files"][:6])}\nreason = {json.dumps(e["why"] or e["title"])}'
                                  for e in intended) or None,
            'baseline': {'how': 'Complexity x churn and duplication trends belong in a weekly or monthly report, '
                                'not in every PR. Commit .debt-scan.toml so INTENDED verdicts are not re-triaged.'},
            'evidence': [], 'exclusions': exclusions(intended),
        })

    proposals.sort(key=lambda p: (RULE_ORDER.index(p['rule']), p['root']))
    for i, p in enumerate(proposals, 1):
        p['id'] = f'p{i}'
    return {
        'repo': repo.name, 'head': head, 'scan_head': scan.get('head'),
        'stale': bool(head and scan.get('head') and not head.startswith(scan['head']) and not scan['head'].startswith(head)),
        'triaged': len(entries), 'dropped_verdicts': dropped, 'candidates': len(scan.get('candidates', [])),
        'thresholds': thresholds, 'inventory': inv,
        'proposals': proposals, 'not_recommended': not_recommended, 'untriaged': untriaged,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or '').split('\n')[0])
    parser.add_argument('--repo', required=True)
    parser.add_argument('--scan', required=True, help="debt_scan.py's JSON")
    parser.add_argument('--triage', required=True, action='append',
                        help='a triage result /refactor:debt-scan saved; repeat it, oldest first, to merge runs')
    parser.add_argument('--out', required=True)
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
    scan, triage = load_json(Path(args.scan)), [load_json(Path(t)) for t in args.triage]
    if not scan.get('roots'):
        print(f'error: {args.scan} is not a debt_scan.py report', file=sys.stderr)
        return 2
    try:
        head = subprocess.run(['git', '-C', str(repo), 'rev-parse', '--short', 'HEAD'],
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        head = None
    result = build(scan, triage, repo, head)
    Path(args.out).write_text(json.dumps(result, indent=1))
    print(f"{result['repo']}@{head} (scan {result['scan_head']}{', STALE' if result['stale'] else ''}): "
          f"{result['triaged']} triaged of {result['candidates']}"
          + (f" ({result['dropped_verdicts']} verdicts on candidates no longer in the scan dropped)" if result['dropped_verdicts'] else ''))
    for p in result['proposals']:
        print(f"  {p['id']:<4}{p['rule']:<22}{p['root']:<10}{p['status']:<9}{len(p['evidence'])} DEBT, "
              f"{len(p['exclusions'])} exclusions")
    for n in result['not_recommended']:
        print(f"  --  {n['rule']:<22}{n['root'] or '.':<10}not recommended")
    for u in result['untriaged']:
        print(f"  ??  {u['rule']:<22}{u['root'] or '.':<10}{u['candidates']} untriaged candidates")
    return 0


if __name__ == '__main__':
    sys.exit(main())
