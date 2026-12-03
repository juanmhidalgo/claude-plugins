#!/usr/bin/env python3
"""debt_scan.py - find technical-debt candidates in a repository with deterministic tools.

The tools find candidates; a reviewer decides which are debt (the debt-triage
workflow). This script never judges, only measures and ranks.

Usage:
    python3 -I debt_scan.py --repo <path> --out <file.json> [--no-npx]

Stacks are detected per directory (the repo root and its first-level
directories): a Python root has manage.py or pyproject.toml, a Vue root has a
package.json depending on vue. A React root is reported as unsupported.

Detectors:
    jscpd v5 (npx)      duplicated blocks, any stack
    python AST          functions with the same normalized body (renamed copies)
    ruff C901           complexity, Python
    eslint              complexity and long functions, Vue (the repo's own eslint)
    knip (npx)          unused files and dependencies, Vue
    literals            model ids and URLs scattered across files, any stack
    git log             churn per file over the last year, used for ranking

A detector whose tool is missing or fails is reported with its status; the
scan goes on with the rest. Optional config: .debt-scan.toml at the repo root
(exclude, intentional, roots, thresholds).
"""

from __future__ import annotations

import argparse
import ast
import collections
import fnmatch
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

DEFAULT_EXCLUDE = [
    '**/migrations/**', '**/tests/**', '**/test_*.py', '**/*_test.py', '**/conftest.py',
    '**/__pycache__/**', '**/node_modules/**', '**/dist/**', '**/build/**', '**/coverage/**',
    '**/*.spec.*', '**/*.test.*', '**/__tests__/**', '**/__mocks__/**', '**/mocks/**',
    '**/*.min.*', '**/vendor/**', '**/.claude/**',
]
DEFAULT_THRESHOLDS = {'complexity': 15, 'function_lines': 80, 'clone_min_lines': 8, 'clone_min_tokens': 70}
PY_EXT = ('.py',)
JS_EXT = ('.js', '.mjs', '.cjs', '.ts', '.vue', '.jsx', '.tsx')

# A file whose name or directory says "shared code": a clone with one side here
# and the other elsewhere is an extraction that left its original copy behind.
SHARED_STEMS = {'shared', '_internal', 'common', 'helpers', 'utils', 'base', 'core'}
SHARED_DIRS = {'shared', 'common', 'composables', 'utils', 'helpers', 'lib'}
# Markers that make two paths "versions" of one another once removed.
VERSION_DIR = re.compile(r'^(v\d+|legacy|old|new|redesign|next)$', re.I)
VERSION_PREFIX = re.compile(r'^(New|Old|Legacy|Redesign|Next)(?=[A-Z])')
VERSION_SUFFIX = re.compile(r'(V\d+|_v\d+|Old|Legacy|New|Next)$')

MODEL_ID = re.compile(r'''["'`]((?:gpt-|o[1-9]-|claude-|gemini-|text-embedding-|whisper-)[A-Za-z0-9.\-]+)["'`]''')
URL = re.compile(r'''["'`](https?://[^"'`\s{}]+)["'`]''')
URL_IGNORE = re.compile(r'(w3\.org|example\.(com|org)|localhost|127\.0\.0\.1|schemas\.xmlsoap|oasis-open)')


# --- config and files ----------------------------------------------------------------

def load_config(repo: Path) -> dict:
    path = repo / '.debt-scan.toml'
    if not path.exists():
        return {}
    with path.open('rb') as fh:
        return tomllib.load(fh)


def matches(path: str, pattern: str) -> bool:
    """Glob match where `*` crosses directories and a leading `**/` also matches at the root."""
    if fnmatch.fnmatch(path, pattern):
        return True
    return pattern.startswith('**/') and fnmatch.fnmatch(path, pattern[3:])


def excluded(path: str, patterns: list[str]) -> bool:
    return any(matches(path, p) for p in patterns)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True, check=True).stdout


def tracked_files(repo: Path, root: str, exts: tuple[str, ...], patterns: list[str]) -> list[str]:
    spec = [] if root == '.' else [root]
    out = git(repo, 'ls-files', '--', *spec)
    return [f for f in out.splitlines() if f.endswith(exts) and not excluded(f, patterns)]


# --- stacks ---------------------------------------------------------------------------

def stack_of(directory: Path) -> list[str]:
    stacks = []
    if (directory / 'manage.py').exists() or (directory / 'pyproject.toml').exists():
        stacks.append('python')
    pkg = directory / 'package.json'
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text())
        except (json.JSONDecodeError, OSError):
            data = {}
        deps = {**data.get('dependencies', {}), **data.get('devDependencies', {})}
        if 'vue' in deps:
            stacks.append('vue')
        elif 'react' in deps:
            stacks.append('react')
    return stacks


def detect_roots(repo: Path, config: dict) -> list[dict]:
    if config.get('roots'):
        return [{'path': r['path'], 'stack': r['stack']} for r in config['roots']]
    roots = [{'path': '.', 'stack': s} for s in stack_of(repo)]
    for child in sorted(p for p in repo.iterdir() if p.is_dir() and not p.name.startswith('.') and p.name != 'node_modules'):
        for s in stack_of(child):
            if not any(r['stack'] == s and r['path'] == '.' for r in roots):
                roots.append({'path': child.name, 'stack': s})
    return roots


# --- classification -------------------------------------------------------------------

def version_key(path: str) -> str:
    parts = path.split('/')
    dirs = [d for d in parts[:-1] if not VERSION_DIR.match(d)]
    stem, dot, ext = parts[-1].partition('.')
    stem = VERSION_SUFFIX.sub('', VERSION_PREFIX.sub('', stem))
    return '/'.join([*dirs, f'{stem}{dot}{ext}'])


def is_versioned_pair(a: str, b: str) -> bool:
    return a != b and version_key(a) == version_key(b)


def is_shared(path: str) -> bool:
    parts = path.split('/')
    stem = parts[-1].split('.')[0]
    return stem in SHARED_STEMS or any(d in SHARED_DIRS for d in parts[:-1])


def clone_subkind(a: str, b: str) -> str:
    if a == b:
        return 'same-file'
    if is_versioned_pair(a, b):
        return 'versioned-copy'
    if is_shared(a) != is_shared(b):
        return 'half-extraction'
    return 'clone'


# --- detectors ------------------------------------------------------------------------

def status(name: str, root: str, state: str, note: str = '') -> dict:
    return {'detector': name, 'root': root, 'status': state, 'note': note}


def normalize_report_path(repo: Path, scan_dir: str, path: str) -> str:
    """jscpd v4 reports paths relative to the cwd, v5 relative to the scanned directory."""
    if (repo / path).exists():
        return path
    joined = path if scan_dir == '.' else f'{scan_dir}/{path}'
    return joined


def clones_from_jscpd(report: dict, repo: Path, scan_dir: str) -> list[dict]:
    pairs: dict[tuple[str, str], dict] = {}
    for dup in report.get('duplicates', []):
        a = normalize_report_path(repo, scan_dir, dup['firstFile']['name'])
        b = normalize_report_path(repo, scan_dir, dup['secondFile']['name'])
        key = (min(a, b), max(a, b))
        entry = pairs.setdefault(key, {'lines': 0, 'blocks': []})
        entry['lines'] += dup.get('lines', 0)
        entry['blocks'].append({
            'a': {'file': a, 'start': dup['firstFile'].get('start'), 'end': dup['firstFile'].get('end')},
            'b': {'file': b, 'start': dup['secondFile'].get('start'), 'end': dup['secondFile'].get('end')},
        })
    out = []
    for (a, b), entry in pairs.items():
        out.append({
            'kind': 'clone', 'subkind': clone_subkind(a, b), 'files': sorted({a, b}),
            'metric': {'lines': entry['lines'], 'blocks': len(entry['blocks'])},
            'locations': [loc for blk in entry['blocks'][:6] for loc in (blk['a'], blk['b'])],
            'source': ['jscpd'],
        })
    return out


def run_jscpd(repo: Path, root: dict, patterns: list[str], thresholds: dict, allow_npx: bool) -> tuple[dict, list[dict]]:
    name = 'jscpd'
    if not allow_npx or not shutil.which('npx'):
        return status(name, root['path'], 'unavailable', 'npx not allowed or not installed'), []
    scan_dir = root['path']
    if root['stack'] in ('vue', 'react') and (repo / scan_dir / 'src').is_dir():
        scan_dir = 'src' if scan_dir == '.' else f'{scan_dir}/src'
    with tempfile.TemporaryDirectory() as tmp:
        cmd = ['npx', '-y', 'jscpd@5', scan_dir, '--min-tokens', str(thresholds['clone_min_tokens']),
               '--min-lines', str(thresholds['clone_min_lines']), '--ignore', ','.join(patterns),
               '--reporters', 'json', '--output', tmp]
        if root['stack'] == 'python':
            cmd[4:4] = ['--format', 'python']
        try:
            proc = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, timeout=900)
        except subprocess.TimeoutExpired:
            return status(name, root['path'], 'failed', 'timed out after 900s'), []
        report_path = Path(tmp) / 'jscpd-report.json'
        if not report_path.exists():
            return status(name, root['path'], 'failed', (proc.stderr or proc.stdout)[-300:]), []
        report = json.loads(report_path.read_text())
    total = report.get('statistics', {}).get('total', {})
    note = f"{total.get('clones', 0)} clones, {total.get('duplicatedLines', 0)} lines ({round(total.get('percentage', 0), 2)}%)"
    return status(name, root['path'], 'ran', note), clones_from_jscpd(report, repo, scan_dir)


class _Normalize(ast.NodeTransformer):
    """Rename identifiers and constants so renamed copies hash the same; attribute names stay."""

    def visit_Name(self, node):
        return ast.copy_location(ast.Name(id='_', ctx=node.ctx), node)

    def visit_arg(self, node):
        node.arg = '_'
        node.annotation = None
        return node

    def visit_Constant(self, node):
        return ast.copy_location(ast.Constant(value=type(node.value).__name__), node)


def function_fingerprints(source: str, min_statements: int = 8) -> list[dict]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = node.body
        first = body[0] if body else None
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
            body = body[1:]
        statements = sum(1 for n in body for x in ast.walk(n) if isinstance(x, ast.stmt))
        if statements < min_statements:
            continue
        module = ast.Module(body=body, type_ignores=[])
        normalized = _Normalize().visit(ast.parse(ast.unparse(module)))
        digest = hashlib.sha1(ast.dump(normalized).encode()).hexdigest()
        out.append({'hash': digest, 'name': node.name, 'start': node.lineno, 'end': node.end_lineno, 'statements': statements})
    return out


def python_function_clones(repo: Path, files: list[str]) -> list[dict]:
    groups: dict[str, list[dict]] = collections.defaultdict(list)
    for path in files:
        try:
            source = (repo / path).read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue
        for fp in function_fingerprints(source):
            groups[fp['hash']].append({**fp, 'file': path})
    out = []
    for members in groups.values():
        if len(members) < 2:
            continue
        files_in = sorted({m['file'] for m in members})
        a, b = (files_in + files_in)[:2]
        out.append({
            'kind': 'clone', 'subkind': clone_subkind(a, b), 'files': files_in,
            'metric': {'lines': sum(m['end'] - m['start'] + 1 for m in members[1:]), 'statements': members[0]['statements'], 'copies': len(members)},
            'locations': [{'file': m['file'], 'start': m['start'], 'end': m['end'], 'name': m['name']} for m in members],
            'source': ['ast'],
        })
    return out


def run_ruff(repo: Path, root: dict, patterns: list[str], thresholds: dict) -> tuple[dict, list[dict]]:
    name = 'ruff'
    if not shutil.which('ruff'):
        return status(name, root['path'], 'unavailable', 'ruff not installed'), []
    target = root['path']
    proc = subprocess.run(
        ['ruff', 'check', target, '--isolated', '--select', 'C901', '--output-format', 'json', '-q',
         '--exclude', ','.join(patterns)],
        cwd=repo, capture_output=True, text=True,
    )
    try:
        report = json.loads(proc.stdout or '[]')
    except json.JSONDecodeError:
        return status(name, root['path'], 'failed', proc.stderr[-300:]), []
    out = complexity_from_ruff(report, repo, patterns, thresholds['complexity'])
    return status(name, root['path'], 'ran', f'{len(report)} functions above 10, {len(out)} at or above {thresholds["complexity"]}'), out


def complexity_from_ruff(report: list[dict], repo: Path, patterns: list[str], threshold: int) -> list[dict]:
    out = []
    for item in report:
        match = re.search(r'`(.+?)` is too complex \((\d+)', item.get('message', ''))
        if not match:
            continue
        path = str(Path(item['filename']).resolve().relative_to(repo.resolve()))
        value = int(match.group(2))
        if value < threshold or excluded(path, patterns):
            continue
        row = item['location']['row']
        out.append({'kind': 'complexity', 'subkind': 'function', 'files': [path],
                    'metric': {'complexity': value},
                    'locations': [{'file': path, 'start': row, 'end': row, 'name': match.group(1)}], 'source': ['ruff']})
    return out


ESLINT_RULES = {
    'complexity': ['warn', 10],
    'max-lines-per-function': ['warn', {'max': 80, 'skipBlankLines': True, 'skipComments': True}],
}


def run_eslint(repo: Path, root: dict, patterns: list[str], thresholds: dict) -> tuple[dict, list[dict]]:
    name = 'eslint'
    base = repo / root['path']
    binary = base / 'node_modules' / '.bin' / 'eslint'
    if not binary.exists():
        return status(name, root['path'], 'unavailable', 'no eslint in node_modules (run the install first)'), []
    target = 'src' if (base / 'src').is_dir() else '.'
    rules = {**ESLINT_RULES, 'max-lines-per-function': ['warn', {**ESLINT_RULES['max-lines-per-function'][1], 'max': thresholds['function_lines']}]}
    with tempfile.TemporaryDirectory() as tmp:
        out_file = Path(tmp) / 'eslint.json'
        subprocess.run([str(binary), target, '--no-warn-ignored', '--rule', json.dumps(rules), '-f', 'json', '-o', str(out_file)],
                       cwd=base, capture_output=True, text=True, timeout=900)
        if not out_file.exists():
            return status(name, root['path'], 'failed', 'eslint wrote no report'), []
        report = json.loads(out_file.read_text())
    out = complexity_from_eslint(report, repo, patterns, thresholds['complexity'])
    return status(name, root['path'], 'ran', f'{len(out)} functions at or above complexity {thresholds["complexity"]} or {thresholds["function_lines"]} lines'), out


def complexity_from_eslint(report: list[dict], repo: Path, patterns: list[str], threshold: int) -> list[dict]:
    out = []
    for entry in report:
        path = str(Path(entry['filePath']).resolve().relative_to(repo.resolve()))
        if excluded(path, patterns):
            continue
        for msg in entry.get('messages', []):
            rule = msg.get('ruleId')
            if rule == 'complexity':
                match = re.search(r'complexity of (\d+)', msg.get('message', ''))
                value = int(match.group(1)) if match else 0
                if value < threshold:
                    continue
                metric = {'complexity': value}
            elif rule == 'max-lines-per-function':
                match = re.search(r'too many lines \((\d+)\)', msg.get('message', ''))
                metric = {'lines': int(match.group(1)) if match else 0}
            else:
                continue
            # "Async function 'load' has ..." names it; "Arrow function has ..." does not.
            name = re.search(r"'([^']+)' has", msg.get('message', ''))
            out.append({'kind': 'complexity', 'subkind': 'function', 'files': [path], 'metric': metric,
                        'locations': [{'file': path, 'start': msg.get('line'), 'end': msg.get('endLine') or msg.get('line'),
                                       'name': name.group(1) if name else ''}],
                        'source': ['eslint']})
    return out


def run_knip(repo: Path, root: dict, patterns: list[str], allow_npx: bool) -> tuple[dict, list[dict]]:
    name = 'knip'
    if not allow_npx or not shutil.which('npx'):
        return status(name, root['path'], 'unavailable', 'npx not allowed or not installed'), []
    base = repo / root['path']
    try:
        proc = subprocess.run(['npx', '-y', 'knip@5', '--reporter', 'json', '--no-exit-code'],
                              cwd=base, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return status(name, root['path'], 'failed', 'timed out after 900s'), []
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return status(name, root['path'], 'failed', (proc.stderr or proc.stdout)[-300:]), []
    out = unused_from_knip(report, root['path'], patterns)
    return status(name, root['path'], 'ran', f"{len(report.get('files', []))} unused files"), out


def unused_from_knip(report: dict, root_path: str, patterns: list[str]) -> list[dict]:
    prefix = '' if root_path == '.' else f'{root_path}/'
    files = [f'{prefix}{f}' for f in report.get('files', []) if not excluded(f'{prefix}{f}', patterns)]
    out = []
    by_dir: dict[str, list[str]] = collections.defaultdict(list)
    for f in files:
        parts = f.split('/')
        by_dir['/'.join(parts[:min(len(parts) - 1, 3)]) or '.'].append(f)
    for directory, members in sorted(by_dir.items()):
        out.append({'kind': 'unused', 'subkind': 'files', 'files': sorted(members), 'metric': {'files': len(members)},
                    'locations': [{'file': f, 'start': 1, 'end': 1} for f in sorted(members)[:20]],
                    'title_hint': f'{len(members)} unused files under {directory}', 'source': ['knip']})
    deps = []
    for issue in report.get('issues', []):
        for kind in ('dependencies', 'devDependencies'):
            deps.extend(d['name'] for d in issue.get(kind) or [])
    if deps:
        pkg = f'{prefix}package.json'
        out.append({'kind': 'unused', 'subkind': 'dependencies', 'files': [pkg], 'metric': {'dependencies': len(deps)},
                    'locations': [{'file': pkg, 'start': 1, 'end': 1, 'name': d} for d in deps],
                    'title_hint': 'unused dependencies: ' + ', '.join(deps), 'source': ['knip']})
    return out


def scattered_literals(repo: Path, files: list[str]) -> list[dict]:
    """Model ids spread over 3+ files, and URLs repeated in 2+ files."""
    models: dict[str, set[str]] = collections.defaultdict(set)
    urls: dict[str, set[str]] = collections.defaultdict(set)
    for path in files:
        try:
            text = (repo / path).read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue
        for m in MODEL_ID.finditer(text):
            models[m.group(1)].add(path)
        for m in URL.finditer(text):
            if not URL_IGNORE.search(m.group(1)):
                urls[m.group(1)].add(path)
    out = []
    model_files = sorted({f for fs in models.values() for f in fs})
    if len(model_files) >= 3:
        out.append({'kind': 'literal', 'subkind': 'model-id', 'files': model_files,
                    'metric': {'literals': len(models), 'files': len(model_files)},
                    'locations': [{'file': f, 'start': 1, 'end': 1} for f in model_files],
                    'title_hint': f'{len(models)} model ids hardcoded across {len(model_files)} files',
                    'examples': sorted(models, key=lambda k: -len(models[k]))[:8], 'source': ['literals']})
    repeated = {u: fs for u, fs in urls.items() if len(fs) >= 2}
    if repeated:
        url_files = sorted({f for fs in repeated.values() for f in fs})
        out.append({'kind': 'literal', 'subkind': 'url', 'files': url_files, 'metric': {'literals': len(repeated), 'files': len(url_files)},
                    'locations': [{'file': f, 'start': 1, 'end': 1} for f in url_files[:20]],
                    'title_hint': f'{len(repeated)} URLs repeated across files', 'examples': sorted(repeated)[:8], 'source': ['literals']})
    return out


# --- merge, churn, rank ---------------------------------------------------------------

def merge_clones(candidates: list[dict]) -> list[dict]:
    """One candidate per set of files: jscpd and the AST detector often find the same copy."""
    merged: dict[tuple, dict] = {}
    rest = []
    for c in candidates:
        if c['kind'] != 'clone':
            rest.append(c)
            continue
        key = tuple(c['files'])
        if key not in merged:
            merged[key] = c
            continue
        m = merged[key]
        m['source'] = sorted(set(m['source']) | set(c['source']))
        m['metric']['lines'] = max(m['metric'].get('lines', 0), c['metric'].get('lines', 0))
        names = [loc for loc in c['locations'] if loc.get('name')]
        m['locations'] = names + [loc for loc in m['locations'] if loc not in names]
    return list(merged.values()) + rest


def drop_intentional(candidates: list[dict], config: dict) -> tuple[list[dict], list[dict]]:
    rules = config.get('intentional', [])
    kept, dropped = [], []
    for c in candidates:
        rule = next((r for r in rules if all(any(matches(f, p) for p in r.get('paths', [])) for f in c['files'])), None)
        if rule:
            dropped.append({**c, 'intentional': rule.get('reason', '')})
        else:
            kept.append(c)
    return kept, dropped


def churn_by_file(repo: Path) -> collections.Counter:
    out = git(repo, 'log', '--since=1.year', '--name-only', '--pretty=format:')
    return collections.Counter(line for line in out.splitlines() if line)


SIZE = {
    'clone': lambda m: m.get('lines', 0),
    'complexity': lambda m: m.get('complexity', 0) * 5 or m.get('lines', 0) // 2,
    'unused': lambda m: m.get('files', 0) * 10 or m.get('dependencies', 0) * 15,
    'literal': lambda m: m.get('files', 0) * 20,
}
BONUS = {'versioned-copy': 1.5, 'half-extraction': 1.5}


def rank(candidates: list[dict], churn: collections.Counter) -> list[dict]:
    """An ordering heuristic, not a verdict: size times how often the code changes."""
    for c in candidates:
        c['churn'] = max((churn.get(f, 0) for f in c['files']), default=0)
        size = SIZE[c['kind']](c['metric'])
        c['score'] = round(size * (1 + math.log2(1 + c['churn'])) * BONUS.get(c['subkind'], 1), 1)
    candidates.sort(key=lambda c: -c['score'])
    for i, c in enumerate(candidates, 1):
        c['id'] = f'c{i}'
        c['title'] = c.pop('title_hint', None) or default_title(c)
    return candidates


def default_title(c: dict) -> str:
    files = c['files']
    if c['kind'] == 'clone':
        what = {'versioned-copy': 'versioned copy', 'half-extraction': 'copy left behind by an extraction',
                'same-file': 'repeated blocks', 'clone': 'duplicated code'}[c['subkind']]
        where = files[0] if len(files) == 1 else f'{files[0]} <> {files[1]}' + (f' (+{len(files) - 2})' if len(files) > 2 else '')
        return f'{what}: {where} ({c["metric"].get("lines", 0)} lines)'
    if c['kind'] == 'complexity':
        loc = c['locations'][0]
        metric = ', '.join(f'{k} {v}' for k, v in c['metric'].items())
        return f'{loc.get("name") or "function"} in {loc["file"]}:{loc["start"]} ({metric})'
    return f'{c["kind"]} {c["subkind"]}: {", ".join(files[:3])}'


# --- main -----------------------------------------------------------------------------

def scan(repo: Path, allow_npx: bool = True) -> dict:
    config = load_config(repo)
    patterns = DEFAULT_EXCLUDE + list(config.get('exclude', []))
    thresholds = {**DEFAULT_THRESHOLDS, **config.get('thresholds', {})}
    roots = detect_roots(repo, config)
    statuses, candidates = [], []
    for root in roots:
        if root['stack'] == 'react':
            statuses.append(status('stack', root['path'], 'unsupported', 'React is not covered in v1; only jscpd and literals ran'))
        st, found = run_jscpd(repo, root, patterns, thresholds, allow_npx)
        statuses.append(st)
        candidates += found
        exts = PY_EXT if root['stack'] == 'python' else JS_EXT
        files = tracked_files(repo, root['path'], exts, patterns)
        candidates += scattered_literals(repo, files)
        statuses.append(status('literals', root['path'], 'ran', f'{len(files)} files read'))
        if root['stack'] == 'python':
            found = python_function_clones(repo, files)
            statuses.append(status('python-ast', root['path'], 'ran', f'{len(found)} groups of renamed function copies'))
            candidates += found
            st, found = run_ruff(repo, root, patterns, thresholds)
            statuses.append(st)
            candidates += found
        if root['stack'] == 'vue':
            st, found = run_eslint(repo, root, patterns, thresholds)
            statuses.append(st)
            candidates += found
            st, found = run_knip(repo, root, patterns, allow_npx)
            statuses.append(st)
            candidates += found
    candidates, intentional = drop_intentional(merge_clones(candidates), config)
    ranked = rank(candidates, churn_by_file(repo))
    return {
        'repo': repo.name,
        'head': git(repo, 'rev-parse', '--short', 'HEAD').strip(),
        'config': '.debt-scan.toml' if (repo / '.debt-scan.toml').exists() else None,
        'roots': roots,
        'thresholds': thresholds,
        'detectors': statuses,
        'counts': dict(collections.Counter(f"{c['kind']}/{c['subkind']}" for c in ranked)),
        'intentional': [{'files': c['files'], 'reason': c['intentional']} for c in intentional],
        'candidates': ranked,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or '').split('\n')[0])
    parser.add_argument('--repo', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--no-npx', action='store_true', help='skip the detectors that download a package (jscpd, knip)')
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
    result = scan(repo, allow_npx=not args.no_npx)
    Path(args.out).write_text(json.dumps(result, indent=1))
    print(f"{result['repo']}@{result['head']}: roots {', '.join(r['path'] + ':' + r['stack'] for r in result['roots']) or 'none'}")
    for st in result['detectors']:
        print(f"  {st['detector']:<11} {st['root']:<10} {st['status']:<11} {st['note']}")
    print(f"  candidates: {len(result['candidates'])} {result['counts']}; intentional: {len(result['intentional'])}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
