import { test, describe } from 'node:test'
import assert from 'node:assert/strict'
import { loadWorkflow, labels } from './harness.mjs'

const wf = await loadWorkflow('refactor/workflows/debt-triage.js')

const cand = (i, over = {}) => ({ id: `c${i}`, kind: 'clone', subkind: 'clone', title: `t${i}`, files: [`a${i}.py`, `b${i}.py`], locations: [], metric: { lines: 10 }, churn: 1, score: 100 - i, ...over })
const result = (id, over = {}) => ({ id, verdict: 'DEBT', title: `debt ${id}`, why: 'w', consequence: 'c', counter_case: 'cc', action: 'delete-copy', impact: 3, risk: 3, effort: 2, evidence: ['[read] a.py:1'], ...over })
const ids = (prompt) => JSON.parse(prompt.split('CANDIDATES:\n')[1].split('\nOUTPUT_PATH')[0]).map((c) => c.id)
const ARGS = (n, over = {}) => ({ repo: '/repo', candidates: Array.from({ length: n }, (_, i) => cand(i + 1)), ...over })

// Default stub: every candidate it is given comes back as DEBT.
const allDebt = (over = () => ({})) => (prompt) => ({ completed: true, results: ids(prompt).map((id) => result(id, over(id))) })

describe('batching', () => {
  test('candidates split into batches of 5, one debt-triager each, in parallel', async () => {
    const { calls, result: r } = await wf.run(ARGS(12), allDebt())
    assert.deepEqual(labels(calls), ['triage:1', 'triage:2', 'triage:3'])
    assert.deepEqual(calls.map((c) => ids(c.prompt).length), [5, 5, 2])
    assert.equal(calls[0].opts.agentType, 'refactor:debt-triager')
    assert.equal(calls[0].opts.phase, 'Triage')
    assert.match(calls[0].prompt, /^REPO: \/repo\nCANDIDATES:\n/)
    assert.equal(r.summary.batches, 3)
  })

  test('batch_size overrides the default', async () => {
    const { calls } = await wf.run(ARGS(4, { batch_size: 2 }), allDebt())
    assert.deepEqual(labels(calls), ['triage:1', 'triage:2'])
  })

  test('the triager sees the candidate brief, not the ranking score', async () => {
    const { calls } = await wf.run(ARGS(1), allDebt())
    const sent = JSON.parse(calls[0].prompt.split('CANDIDATES:\n')[1].split('\nOUTPUT_PATH')[0])[0]
    assert.deepEqual(Object.keys(sent).sort(), ['churn', 'files', 'id', 'kind', 'locations', 'metric', 'subkind', 'title'])
    assert.equal(sent.score, undefined)
  })
})

describe('retry', () => {
  test('a batch that leaves ids out is retried for the missing ids only; the first answers are kept', async () => {
    const stub = (prompt, opts) => {
      const got = ids(prompt)
      if (opts.label === 'triage:1') return { completed: false, results: [result(got[0], { title: 'first' })] }
      return { completed: true, results: got.map((id) => result(id, { title: 'retry' })) }
    }
    const { calls, result: r } = await wf.run(ARGS(3), stub)
    assert.deepEqual(labels(calls), ['triage:1', 'triage:1:retry'])
    assert.deepEqual(ids(calls[1].prompt), ['c2', 'c3'])
    assert.equal(r.backlog.find((c) => c.id === 'c1').triage.title, 'first')
    assert.equal(r.summary.untriaged, 0)
  })

  test('a candidate missing after the retry is untriaged, never dropped', async () => {
    const { result: r } = await wf.run(ARGS(2), () => null)
    assert.deepEqual(r.untriaged, [{ id: 'c1', title: 't1' }, { id: 'c2', title: 't2' }])
    assert.equal(r.summary.untriaged, 2)
    assert.equal(r.summary.debt, 0)
  })

  test('results for ids the batch was not given are ignored', async () => {
    const { result: r } = await wf.run(ARGS(1), () => ({ completed: true, results: [result('c1'), result('c99')] }))
    assert.deepEqual(r.backlog.map((c) => c.id), ['c1'])
  })
})

describe('verdicts and priority', () => {
  test('verdicts sort into their lists; only DEBT gets a priority', async () => {
    const verdict = { c1: 'DEBT', c2: 'INTENDED', c3: 'NOT_DEBT', c4: 'UNSURE' }
    const { result: r } = await wf.run(ARGS(4), allDebt((id) => ({ verdict: verdict[id] })))
    assert.deepEqual([r.backlog, r.intended, r.not_debt, r.unsure].map((l) => l.map((c) => c.id)), [['c1'], ['c2'], ['c3'], ['c4']])
    assert.equal(r.intended[0].priority, undefined)
    assert.deepEqual(Object.keys(r).slice(0, 1), ['summary'])
  })

  test('priority is (impact + risk) x (6 - effort), highest first; ties fall back to the scan score', async () => {
    const scores = { c1: { impact: 2, risk: 2, effort: 4 }, c2: { impact: 5, risk: 5, effort: 1 }, c3: { impact: 3, risk: 3, effort: 3 }, c4: { impact: 3, risk: 3, effort: 3 } }
    const { result: r } = await wf.run(ARGS(4), allDebt((id) => scores[id]))
    assert.deepEqual(r.backlog.map((c) => [c.id, c.priority]), [['c2', 50], ['c3', 18], ['c4', 18], ['c1', 8]])
    assert.deepEqual(r.summary.top.map((t) => t.id), ['c2', 'c3', 'c4', 'c1'])
  })

  test('scores outside 1-5 are clamped before the priority is computed', async () => {
    const { result: r } = await wf.run(ARGS(1), allDebt(() => ({ impact: 9, risk: 0, effort: -2 })))
    assert.deepEqual([r.backlog[0].triage.impact, r.backlog[0].triage.risk, r.backlog[0].triage.effort, r.backlog[0].priority], [5, 1, 1, 30])
  })
})

test('no candidates: no agent, an empty backlog', async () => {
  const { calls, result: r } = await wf.run({ repo: '/repo', candidates: [] }, () => { throw new Error('no agent expected') })
  assert.equal(calls.length, 0)
  assert.equal(r.summary.candidates, 0)
})

test('meta is extracted from the script', () => {
  assert.equal(wf.meta.name, 'debt-triage')
})
