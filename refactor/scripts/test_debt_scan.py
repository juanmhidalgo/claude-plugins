#!/usr/bin/env python3
"""Tests for debt_scan.py. Standard library only.

Run from anywhere:  python3 refactor/scripts/test_debt_scan.py
"""

from __future__ import annotations

import collections
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name('debt_scan.py')
sys.dont_write_bytecode = True  # keep __pycache__ out of the plugin directory
sys.path.insert(0, str(SCRIPT.parent))
import debt_scan as ds  # noqa: E402


class TempRepo(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text))

    def commit(self) -> None:
        run = lambda *a: subprocess.run(['git', '-C', str(self.repo), *a], check=True, capture_output=True)  # noqa: E731
        run('init', '-q')
        run('add', '-A')
        run('-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-qm', 'init')


class Matching(unittest.TestCase):
    def test_leading_double_star_also_matches_at_the_root(self):
        self.assertTrue(ds.matches('migrations/0001.py', '**/migrations/**'))
        self.assertTrue(ds.matches('apps/a/migrations/0001.py', '**/migrations/**'))
        self.assertFalse(ds.matches('apps/a/models.py', '**/migrations/**'))

    def test_default_exclusions_cover_tests_and_build_output(self):
        for path in ['apps/a/tests/test_x.py', 'src/a.spec.js', 'src/__tests__/a.js', 'dist/app.js', 'apps/a/test_models.py']:
            self.assertTrue(ds.excluded(path, ds.DEFAULT_EXCLUDE), path)
        self.assertFalse(ds.excluded('apps/a/services.py', ds.DEFAULT_EXCLUDE))


class Classification(unittest.TestCase):
    def test_versioned_pairs_from_the_scanned_repos(self):
        pairs = [
            ('apps/interviews/workflows/nodes/x.py', 'apps/interviews/workflows/v4/nodes/x.py'),
            ('src/views/AgentInterviewReport.vue', 'src/views/NewAgentInterviewReport.vue'),
            ('src/components/AdvancedSettingsSheet.vue', 'src/components/AdvancedSettingsSheetV2.vue'),
            ('src/report/renderers/ScorecardRenderer.vue', 'src/report/redesign/renderers/RedesignScorecardRenderer.vue'),
        ]
        for a, b in pairs:
            self.assertTrue(ds.is_versioned_pair(a, b), (a, b))
            self.assertEqual(ds.clone_subkind(a, b), 'versioned-copy')

    def test_unrelated_names_are_not_versions(self):
        self.assertFalse(ds.is_versioned_pair('src/GuidePreviewSheet.vue', 'src/InterviewGuidePreviewSheet.vue'))
        # "Newsletter" starts with "New" but is not a version marker: the prefix needs a capital after it.
        self.assertFalse(ds.is_versioned_pair('src/Newsletter.vue', 'src/letter.vue'))

    def test_half_extraction_needs_exactly_one_shared_side(self):
        self.assertEqual(ds.clone_subkind('apps/i/services/_internal.py', 'apps/i/services/summary.py'), 'half-extraction')
        self.assertEqual(ds.clone_subkind('src/components/Card.vue', 'src/composables/useCard.js'), 'half-extraction')
        self.assertEqual(ds.clone_subkind('src/utils/a.js', 'src/utils/b.js'), 'clone')
        self.assertEqual(ds.clone_subkind('src/a.js', 'src/a.js'), 'same-file')


class Roots(TempRepo):
    def test_monorepo_roots_are_detected_per_directory(self):
        self.write('backend/pyproject.toml', '[project]\nname="b"\n')
        self.write('frontend/package.json', json.dumps({'dependencies': {'vue': '3'}}))
        self.write('web/package.json', json.dumps({'dependencies': {'react': '18'}}))
        self.write('docs/readme.md', 'x')
        roots = ds.detect_roots(self.repo, {})
        self.assertEqual(roots, [{'path': 'backend', 'stack': 'python'}, {'path': 'frontend', 'stack': 'vue'}, {'path': 'web', 'stack': 'react'}])

    def test_config_roots_win(self):
        self.write('pyproject.toml', '')
        self.assertEqual(ds.detect_roots(self.repo, {'roots': [{'path': 'src', 'stack': 'vue'}]}), [{'path': 'src', 'stack': 'vue'}])


class JscpdParsing(TempRepo):
    def report(self, a: str, b: str, lines: int = 20) -> dict:
        return {'duplicates': [{'lines': lines, 'firstFile': {'name': a, 'start': 1, 'end': lines}, 'secondFile': {'name': b, 'start': 5, 'end': 5 + lines}}]}

    def test_v5_paths_relative_to_the_scanned_directory_are_rooted(self):
        self.write('apps/a/x.py', '')
        self.write('apps/b/x.py', '')
        out = ds.clones_from_jscpd(self.report('a/x.py', 'b/x.py'), self.repo, 'apps')
        self.assertEqual(out[0]['files'], ['apps/a/x.py', 'apps/b/x.py'])

    def test_v4_paths_that_exist_are_kept(self):
        self.write('apps/a/x.py', '')
        self.write('apps/b/x.py', '')
        out = ds.clones_from_jscpd(self.report('apps/a/x.py', 'apps/b/x.py'), self.repo, 'apps')
        self.assertEqual(out[0]['files'], ['apps/a/x.py', 'apps/b/x.py'])

    def test_blocks_of_one_pair_add_up(self):
        r = self.report('a.py', 'b.py', 10)
        r['duplicates'].append({'lines': 7, 'firstFile': {'name': 'b.py', 'start': 1, 'end': 7}, 'secondFile': {'name': 'a.py', 'start': 1, 'end': 7}})
        out = ds.clones_from_jscpd(r, self.repo, '.')
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]['metric'], {'lines': 17, 'blocks': 2})


BODY = """
def {name}(items, limit):
    total = 0
    seen = set()
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        total += item.size
        if total > limit:
            break
    result = [total, len(seen)]
    return result
"""


class FunctionClones(TempRepo):
    def test_renamed_copy_hashes_the_same(self):
        a = ds.function_fingerprints(BODY.format(name='one'))
        b = ds.function_fingerprints(BODY.format(name='two').replace('items', 'rows').replace('total', 'acc'))
        self.assertEqual(a[0]['hash'], b[0]['hash'])

    def test_attribute_names_still_distinguish(self):
        a = ds.function_fingerprints(BODY.format(name='one'))
        b = ds.function_fingerprints(BODY.format(name='one').replace('item.size', 'item.weight'))
        self.assertNotEqual(a[0]['hash'], b[0]['hash'])

    def test_short_functions_are_ignored(self):
        self.assertEqual(ds.function_fingerprints('def f():\n    return 1\n'), [])

    def test_copies_across_files_become_one_candidate(self):
        self.write('apps/x/services/_internal.py', BODY.format(name='calc'))
        self.write('apps/x/services/summary.py', BODY.format(name='calc'))
        out = ds.python_function_clones(self.repo, ['apps/x/services/_internal.py', 'apps/x/services/summary.py'])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]['subkind'], 'half-extraction')
        self.assertEqual({loc['name'] for loc in out[0]['locations']}, {'calc'})


class LinterParsing(unittest.TestCase):
    def test_ruff_keeps_only_at_or_above_threshold(self):
        repo = Path('/r')
        report = [
            {'filename': '/r/apps/a.py', 'message': '`big` is too complex (41 > 10)', 'location': {'row': 51}},
            {'filename': '/r/apps/b.py', 'message': '`small` is too complex (12 > 10)', 'location': {'row': 3}},
            {'filename': '/r/apps/migrations/0001.py', 'message': '`m` is too complex (30 > 10)', 'location': {'row': 1}},
        ]
        out = ds.complexity_from_ruff(report, repo, ds.DEFAULT_EXCLUDE, 15)
        self.assertEqual([(c['files'][0], c['metric']['complexity'], c['locations'][0]['name']) for c in out], [('apps/a.py', 41, 'big')])

    def test_eslint_names_only_when_the_message_quotes_one(self):
        report = [{'filePath': '/r/src/a.vue', 'messages': [
            {'ruleId': 'complexity', 'message': "Async function 'load' has a complexity of 16. Maximum allowed is 10.", 'line': 4},
            {'ruleId': 'complexity', 'message': 'Arrow function has a complexity of 27. Maximum allowed is 10.', 'line': 9},
            {'ruleId': 'complexity', 'message': 'Arrow function has a complexity of 11. Maximum allowed is 10.', 'line': 20},
            {'ruleId': 'max-lines-per-function', 'message': "Function 'setup' has too many lines (120). Maximum allowed is 80.", 'line': 30},
            {'ruleId': 'no-console', 'message': 'Unexpected console statement.', 'line': 2},
        ]}]
        out = ds.complexity_from_eslint(report, Path('/r'), ds.DEFAULT_EXCLUDE, 15)
        self.assertEqual([(c['locations'][0]['name'], c['metric']) for c in out],
                         [('load', {'complexity': 16}), ('', {'complexity': 27}), ('setup', {'lines': 120})])

    def test_knip_groups_unused_files_by_directory_and_lists_dependencies(self):
        report = {'files': ['src/views/a.vue', 'src/views/b.vue', 'src/utils/c.js', '.claude/x.vue'],
                  'issues': [{'file': 'package.json', 'dependencies': [{'name': 'left-pad'}], 'devDependencies': [{'name': '@types/x'}]}]}
        out = ds.unused_from_knip(report, 'frontend', ds.DEFAULT_EXCLUDE)
        files = [c for c in out if c['subkind'] == 'files']
        self.assertEqual(sorted(c['metric']['files'] for c in files), [1, 2])
        self.assertTrue(all(f.startswith('frontend/') for c in files for f in c['files']))
        deps = [c for c in out if c['subkind'] == 'dependencies'][0]
        self.assertEqual([loc['name'] for loc in deps['locations']], ['left-pad', '@types/x'])


class Literals(TempRepo):
    def test_model_ids_need_three_files_urls_two(self):
        self.write('a.py', 'M = "gpt-4o"\nU = "https://api.vendor.io/v1"\n')
        self.write('b.py', 'M = "gemini-2.5-flash"\nU = "https://api.vendor.io/v1"\nX = "https://example.com/x"\n')
        out = ds.scattered_literals(self.repo, ['a.py', 'b.py'])
        self.assertEqual([c['subkind'] for c in out], ['url'])
        self.write('c.js', "const m = 'claude-sonnet-4'\n")
        out = ds.scattered_literals(self.repo, ['a.py', 'b.py', 'c.js'])
        model = [c for c in out if c['subkind'] == 'model-id'][0]
        self.assertEqual(model['metric'], {'literals': 3, 'files': 3})


class MergeAndRank(unittest.TestCase):
    def clone(self, files, lines, source, subkind='clone', locations=None):
        return {'kind': 'clone', 'subkind': subkind, 'files': files, 'metric': {'lines': lines}, 'locations': locations or [], 'source': [source]}

    def test_jscpd_and_ast_on_the_same_files_merge(self):
        merged = ds.merge_clones([
            self.clone(['a.py', 'b.py'], 30, 'jscpd', locations=[{'file': 'a.py', 'start': 1, 'end': 30}]),
            self.clone(['a.py', 'b.py'], 12, 'ast', locations=[{'file': 'a.py', 'start': 3, 'end': 15, 'name': 'calc'}]),
        ])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]['source'], ['ast', 'jscpd'])
        self.assertEqual(merged[0]['metric']['lines'], 30)
        self.assertEqual(merged[0]['locations'][0]['name'], 'calc')

    def test_intentional_needs_every_file_to_match(self):
        config = {'intentional': [{'paths': ['frozen/**', 'apps/domain/**'], 'reason': 'frozen copy'}]}
        both = self.clone(['apps/domain/x.py', 'frozen/x.py'], 10, 'jscpd')
        one = self.clone(['apps/other/x.py', 'frozen/x.py'], 10, 'jscpd')
        kept, dropped = ds.drop_intentional([both, one], config)
        self.assertEqual([c['files'] for c in kept], [one['files']])
        self.assertEqual(dropped[0]['intentional'], 'frozen copy')

    def test_rank_orders_by_size_times_churn_and_assigns_ids(self):
        cands = [
            self.clone(['a.py', 'b.py'], 100, 'jscpd'),
            self.clone(['c.py', 'd.py'], 100, 'jscpd', subkind='versioned-copy'),
            {'kind': 'complexity', 'subkind': 'function', 'files': ['e.py'], 'metric': {'complexity': 41},
             'locations': [{'file': 'e.py', 'start': 51, 'end': 51, 'name': 'big'}], 'source': ['ruff']},
        ]
        ranked = ds.rank(cands, collections.Counter({'e.py': 104}))
        self.assertEqual([c['id'] for c in ranked], ['c1', 'c2', 'c3'])
        self.assertEqual(ranked[0]['files'], ['e.py'])
        self.assertEqual(ranked[0]['title'], 'big in e.py:51 (complexity 41)')
        self.assertEqual(ranked[1]['subkind'], 'versioned-copy')  # same churn: the versioned-copy bonus decides


class EndToEnd(TempRepo):
    def test_cli_without_npx_writes_the_report(self):
        self.write('pyproject.toml', '[project]\nname="x"\n')
        self.write('.debt-scan.toml', 'exclude = ["prompts/**"]\n')
        self.write('apps/x/_internal.py', BODY.format(name='calc'))
        self.write('apps/x/summary.py', BODY.format(name='calc'))
        self.write('prompts/p.py', BODY.format(name='calc'))
        self.commit()
        out = self.repo / 'out.json'
        proc = subprocess.run([sys.executable, '-I', str(SCRIPT), '--repo', str(self.repo), '--out', str(out), '--no-npx'],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(out.read_text())
        self.assertEqual(result['roots'], [{'path': '.', 'stack': 'python'}])
        self.assertEqual(result['config'], '.debt-scan.toml')
        jscpd = [d for d in result['detectors'] if d['detector'] == 'jscpd'][0]
        self.assertEqual(jscpd['status'], 'unavailable')
        clones = [c for c in result['candidates'] if c['kind'] == 'clone']
        self.assertEqual(len(clones), 1)
        self.assertEqual(clones[0]['files'], ['apps/x/_internal.py', 'apps/x/summary.py'])


if __name__ == '__main__':
    unittest.main()
