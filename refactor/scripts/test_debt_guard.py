#!/usr/bin/env python3
"""Tests for debt_guard.py. Standard library only.

Run from anywhere:  python3 refactor/scripts/test_debt_guard.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name('debt_guard.py')
sys.dont_write_bytecode = True  # keep __pycache__ out of the plugin directory
sys.path.insert(0, str(SCRIPT.parent))
import debt_guard as dg  # noqa: E402


def cand(i, kind, subkind, files, **extra):
    return {'id': f'c{i}', 'kind': kind, 'subkind': subkind, 'files': files, 'metric': extra.pop('metric', {}),
            'title': f't{i}', **extra}


def verdict(c, v, action='other', why='w'):
    out = {**c, 'triage': {'verdict': v, 'action': action, 'title': c['title'], 'why': why}}
    if v == 'DEBT':
        out['priority'] = 10
    return out


def triage(debt=(), intended=(), not_debt=(), unsure=()):
    return {'backlog': list(debt), 'intended': list(intended), 'not_debt': list(not_debt), 'unsure': list(unsure)}


class TempRepo(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


PY_SCAN = {
    'head': 'abc1234', 'roots': [{'path': '.', 'stack': 'python'}],
    'detectors': [{'detector': 'jscpd', 'root': '.', 'status': 'ran', 'note': '10 clones, 300 lines (1.2%)'},
                  {'detector': 'ruff', 'root': '.', 'status': 'ran', 'note': ''}],
    'candidates': [
        cand(1, 'complexity', 'function', ['apps/a.py'], metric={'complexity': 30}),
        cand(2, 'complexity', 'function', ['apps/b.py'], metric={'complexity': 18}),
        cand(3, 'clone', 'versioned-copy', ['apps/nodes/x.py', 'apps/v4/nodes/x.py']),
        cand(4, 'clone', 'half-extraction', ['apps/shared.py', 'apps/teams.py']),
        cand(5, 'literal', 'model-id', ['apps/a.py', 'apps/b.py', 'apps/c.py']),
    ],
}


class Inventory(TempRepo):
    def test_ruff_complexity_in_pyproject_is_present(self):
        self.write('pyproject.toml', '[tool.ruff.lint]\nselect = ["E", "C90"]\n[tool.ruff.lint.mccabe]\nmax-complexity = 12\n')
        inv = dg.ruff_inventory(self.repo, self.repo)
        self.assertEqual(inv, {'config': 'pyproject.toml', 'complexity': True, 'max_complexity': 12})

    def test_ruff_without_c90_is_extend_and_no_ruff_is_new(self):
        self.write('ruff.toml', 'line-length = 100\n')
        self.assertEqual(dg.ruff_inventory(self.repo, self.repo)['complexity'], False)
        (self.repo / 'ruff.toml').unlink()
        self.write('pyproject.toml', '[project]\nname = "x"\n')
        self.assertIsNone(dg.ruff_inventory(self.repo, self.repo)['config'])

    def test_eslint_complexity_and_bulk_suppressions_by_installed_version(self):
        self.write('eslint.config.js', "export default [{ rules: { complexity: ['error', 15] } }]\n")
        self.write('node_modules/eslint/package.json', '{"version": "9.23.1"}')
        inv = dg.eslint_inventory(self.repo, self.repo, {})
        self.assertEqual((inv['complexity'], inv['bulk_suppressions']), (True, False))
        self.write('node_modules/eslint/package.json', '{"version": "9.39.5"}')
        self.assertTrue(dg.eslint_inventory(self.repo, self.repo, {})['bulk_suppressions'])

    def test_repo_level_tooling(self):
        self.write('.pre-commit-config.yaml', 'repos:\n  - repo: local\n    hooks:\n      - id: file-size\n      - id: ruff\n')
        self.write('.github/workflows/lint.yml', 'steps:\n  - run: pre-commit run --all-files\n')
        self.write('.semgrep/rules.yml', 'rules: []\n')
        self.write('apps/old/DEPRECATED.md', 'x')
        inv = dg.inventory(self.repo, [{'path': '.', 'stack': 'python'}])['repo']
        self.assertEqual(inv['pre_commit']['hooks'], ['file-size', 'ruff'])
        self.assertEqual(inv['ci_mentions']['pre-commit'], ['.github/workflows/lint.yml'])
        self.assertEqual(inv['precommit_mentions'], ['ruff'])
        self.assertEqual(inv['semgrep'], ['.semgrep'])
        self.assertEqual(inv['deprecated_docs'], ['apps/old/DEPRECATED.md'])


class RootOf(unittest.TestCase):
    def test_deepest_root_wins(self):
        roots = [{'path': '.', 'stack': 'python'}, {'path': 'frontend', 'stack': 'vue'}]
        self.assertEqual(dg.root_of('frontend/src/a.vue', roots), 'frontend')
        self.assertEqual(dg.root_of('frontend-old/a.vue', roots), '.')
        self.assertEqual(dg.root_of('apps/a.py', roots), '.')


class Build(TempRepo):
    def build(self, tri, scan=PY_SCAN):
        return dg.build(scan, tri, self.repo, 'abc1234')

    def rules(self, result):
        return [(p['rule'], p['status']) for p in result['proposals']]

    def test_only_debt_verdicts_create_rules_and_every_rule_cites_them(self):
        c = {x['id']: x for x in PY_SCAN['candidates']}
        r = self.build(triage(debt=[verdict(c['c1'], 'DEBT', 'split'), verdict(c['c3'], 'DEBT', 'decide-version')]))
        self.assertEqual([p['rule'] for p in r['proposals']],
                         ['complexity-gate', 'duplication-gate', 'deprecation-register', 'scheduled-scan'])
        gate = r['proposals'][0]
        self.assertEqual([e['id'] for e in gate['evidence']], ['c1'])
        self.assertEqual(gate['baseline']['existing'], 2)  # every complexity finding is frozen, not only the triaged one
        self.assertEqual(gate['baseline']['over_complexity'], 2)
        self.assertEqual([p['id'] for p in r['proposals']], ['p1', 'p2', 'p3', 'p4'])

    def test_intended_becomes_an_exclusion_and_a_debt_scan_entry(self):
        c = {x['id']: x for x in PY_SCAN['candidates']}
        r = self.build(triage(debt=[verdict(c['c1'], 'DEBT')], intended=[verdict(c['c2'], 'INTENDED', why='flat dispatch')]))
        gate = r['proposals'][0]
        self.assertEqual(gate['exclusions'], [{'from': 'c2', 'paths': ['apps/b.py'], 'reason': 'flat dispatch'}])
        scheduled = r['proposals'][-1]
        self.assertIn('reason = "flat dispatch"', scheduled['config'])

    def test_all_judged_not_debt_is_not_recommended_but_leftovers_are_untriaged(self):
        c = {x['id']: x for x in PY_SCAN['candidates']}
        r = self.build(triage(not_debt=[verdict(c['c1'], 'NOT_DEBT')]))
        self.assertEqual(r['proposals'], [])
        untriaged = {u['rule']: u for u in r['untriaged']}
        self.assertEqual(untriaged['complexity-gate']['candidates'], 1)  # c2 never reached triage
        self.assertEqual(untriaged['complexity-gate']['judged'], 'c1 NOT_DEBT')
        both = triage(not_debt=[verdict(c['c1'], 'NOT_DEBT'), verdict(c['c2'], 'NOT_DEBT')])
        self.assertEqual([n['rule'] for n in self.build(both)['not_recommended']], ['complexity-gate'])

    def test_half_extraction_and_literals_need_a_written_rule(self):
        c = {x['id']: x for x in PY_SCAN['candidates']}
        r = self.build(triage(debt=[verdict(c['c4'], 'DEBT', 'delete-copy'), verdict(c['c5'], 'DEBT', 'centralize')]))
        authored = [p['rule'] for p in r['proposals'] if p.get('needs_authoring')]
        self.assertEqual(authored, ['shared-module-guard', 'literal-source'])

    def test_status_follows_the_inventory(self):
        self.write('pyproject.toml', '[tool.ruff.lint]\nextend-select = ["C901"]\n')
        self.write('.pre-commit-config.yaml', 'repos: []\n')
        c = {x['id']: x for x in PY_SCAN['candidates']}
        r = self.build(triage(debt=[verdict(c['c1'], 'DEBT')]))
        self.assertEqual(r['proposals'][0]['status'], 'present')
        self.assertEqual(r['proposals'][0]['place'], 'pre-commit')
        self.assertFalse(r['proposals'][0]['enforced'])  # configured, but no hook or CI job runs ruff
        self.write('.pre-commit-config.yaml', 'repos:\n  - hooks:\n      - id: ruff\n')
        self.write('.github/workflows/lint.yml', 'run: pre-commit run --all-files\n')
        self.assertTrue(self.build(triage(debt=[verdict(c['c1'], 'DEBT')]))['proposals'][0]['enforced'])

    def test_vue_root_gets_eslint_and_knip_but_python_gets_no_unused_gate(self):
        scan = {'head': 'abc', 'roots': [{'path': 'frontend', 'stack': 'vue'}, {'path': '.', 'stack': 'python'}],
                'detectors': [], 'candidates': [
                    cand(1, 'complexity', 'function', ['frontend/src/a.js'], metric={'lines': 120}),
                    cand(2, 'unused', 'files', ['frontend/src/x.vue', 'frontend/src/y.vue'])]}
        c = {x['id']: x for x in scan['candidates']}
        r = self.build(triage(debt=[verdict(c['c1'], 'DEBT'), verdict(c['c2'], 'DEBT', 'remove-unused')]), scan)
        by = {p['rule']: p for p in r['proposals']}
        self.assertEqual(by['complexity-gate']['root'], 'frontend')
        self.assertIn('ESLint', by['complexity-gate']['tool'])
        self.assertIn('eslint did not run', by['complexity-gate']['baseline']['how'])
        self.assertEqual(by['unused-gate']['baseline']['existing_files'], 2)

    def test_triage_files_merge_by_candidate_later_wins_and_ids_follow_the_scan(self):
        c = {x['id']: x for x in PY_SCAN['candidates']}
        old_run = triage(not_debt=[verdict({**c['c1'], 'id': 'c9'}, 'NOT_DEBT')],  # same candidate, older id
                         debt=[verdict(cand(77, 'clone', 'clone', ['gone.py', 'x.py']), 'DEBT')])
        new_run = triage(debt=[verdict(c['c1'], 'DEBT')])
        entries, dropped = dg.merge_triages(PY_SCAN, [old_run, new_run])
        self.assertEqual([(e['id'], e['verdict']) for e in entries], [('c1', 'DEBT')])
        self.assertEqual(dropped, 1)
        entries, _ = dg.merge_triages(PY_SCAN, [old_run])
        self.assertEqual([(e['id'], e['verdict']) for e in entries], [('c1', 'NOT_DEBT')])
        self.assertEqual(self.build([old_run, new_run])['dropped_verdicts'], 1)

    def test_stale_when_head_moved(self):
        self.assertTrue(dg.build({**PY_SCAN, 'head': 'zzz9999'}, triage(), self.repo, 'abc1234')['stale'])
        self.assertFalse(self.build(triage())['stale'])


class Cli(TempRepo):
    def test_cli_writes_the_report_and_rejects_a_non_scan(self):
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)
        scan, tri, out = (Path(self._tmp.name) / n for n in ('s.json', 't.json', 'o.json'))
        scan.write_text(json.dumps(PY_SCAN))
        c = PY_SCAN['candidates'][0]
        tri.write_text(json.dumps(triage(debt=[verdict(c, 'DEBT')])))
        proc = subprocess.run([sys.executable, '-I', str(SCRIPT), '--repo', str(self.repo), '--scan', str(scan),
                               '--triage', str(tri), '--triage', str(tri), '--out', str(out)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('complexity-gate', proc.stdout)
        self.assertEqual(json.loads(out.read_text())['proposals'][0]['rule'], 'complexity-gate')
        scan.write_text('{}')
        proc = subprocess.run([sys.executable, '-I', str(SCRIPT), '--repo', str(self.repo), '--scan', str(scan),
                               '--triage', str(tri), '--out', str(out)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)


if __name__ == '__main__':
    unittest.main()
