export const meta = {
  name: 'debt-triage',
  description: 'Judge technical-debt candidates found by debt_scan.py in batches, one read-only debt-triager per batch, and return a backlog ordered by priority',
  whenToUse: 'Launched with args by /refactor:debt-scan after the scan script ran. Not meant to be run by hand: the scan, the candidate selection and the report live in the command.',
  phases: [{ title: 'Triage', detail: 'one debt-triager per batch of candidates, in parallel' }],
}

// args:
//   repo:        absolute path of the repository the candidates belong to
//   candidates:  candidates from debt_scan.py's report, already cut to the ones to triage
//                ({ id, kind, subkind, title, files, locations, metric, churn, score })
//   batch_size:  candidates per triager (default BATCH_SIZE)
//
// Returns { summary, backlog, intended, not_debt, unsure, untriaged }. `summary` comes
// first so it survives a result cut off at the end. `backlog` holds the DEBT verdicts
// sorted by priority; a candidate no triager returned is in `untriaged`, never dropped.

const BATCH_SIZE = 5
const VERDICTS = ['DEBT', 'INTENDED', 'NOT_DEBT', 'UNSURE']
const ACTIONS = ['delete-copy', 'extract-shared', 'split', 'centralize', 'remove-unused', 'decide-version', 'simplify', 'other']

const RESULT = {
  type: 'object',
  properties: {
    id: { type: 'string' },
    verdict: { type: 'string', enum: VERDICTS },
    title: { type: 'string' },
    why: { type: 'string' },
    consequence: { type: 'string' },
    counter_case: { type: 'string' },
    action: { type: 'string', enum: ACTIONS },
    impact: { type: 'integer' },
    risk: { type: 'integer' },
    effort: { type: 'integer' },
    evidence: { type: 'array', items: { type: 'string' } },
  },
  required: ['id', 'verdict', 'title', 'why', 'consequence', 'counter_case', 'action', 'impact', 'risk', 'effort', 'evidence'],
}

const REPORT = {
  type: 'object',
  properties: { completed: { type: 'boolean' }, results: { type: 'array', items: RESULT } },
  required: ['completed', 'results'],
}

// What a triager sees of a candidate: enough to find it, nothing the script
// only uses for ranking.
const brief = (c) => ({ id: c.id, kind: c.kind, subkind: c.subkind, title: c.title, files: c.files, locations: (c.locations || []).slice(0, 12), metric: c.metric, churn: c.churn, examples: c.examples })

function chunk(items, size) {
  const out = []
  for (let i = 0; i < items.length; i += size) out.push(items.slice(i, i + size))
  return out
}

// One retry. A batch that reports `completed: false`, or leaves out an id it
// was given, is re-run for the missing ids only; what the first attempt did
// return is kept.
async function triageBatch(batch, index) {
  const got = new Map()
  let pending = batch
  for (let attempt = 0; attempt < 2 && pending.length; attempt++) {
    const label = `triage:${index + 1}${attempt ? ':retry' : ''}`
    const report = await agent(
      `REPO: ${args.repo}\nCANDIDATES:\n${JSON.stringify(pending.map(brief), null, 1)}\nOUTPUT_PATH: none — return the results through the structured output tool. Do not write any file.`,
      { label, phase: 'Triage', schema: REPORT, agentType: 'refactor:debt-triager' },
    )
    const wanted = new Set(pending.map((c) => c.id))
    for (const r of (report && report.results) || []) if (wanted.has(r.id) && !got.has(r.id)) got.set(r.id, r)
    pending = pending.filter((c) => !got.has(c.id))
  }
  // A plain array: what a parallel() thunk returns is serialized, and a Map
  // comes back as {} (seen live as "TypeError: {} is not iterable").
  return [...got.values()]
}

const clamp = (n) => Math.min(5, Math.max(1, Math.round(Number(n) || 1)))

// Priority = (impact + risk) × (6 − effort): cheap fixes to costly debt first,
// the same formula tech-debt-reviewer uses.
function scored(candidate, r) {
  const base = { ...candidate, triage: r }
  if (r.verdict !== 'DEBT') return base
  const impact = clamp(r.impact)
  const risk = clamp(r.risk)
  const effort = clamp(r.effort)
  return { ...base, triage: { ...r, impact, risk, effort }, priority: (impact + risk) * (6 - effort) }
}

const candidates = args.candidates || []
phase('Triage')
const batches = chunk(candidates, args.batch_size || BATCH_SIZE)
log(`${candidates.length} candidates in ${batches.length} batches`)
const maps = await parallel(batches.map((b, i) => () => triageBatch(b, i)))

const results = new Map()
for (const list of maps) for (const r of list || []) results.set(r.id, r)

const out = { DEBT: [], INTENDED: [], NOT_DEBT: [], UNSURE: [] }
const untriaged = []
for (const c of candidates) {
  const r = results.get(c.id)
  if (!r) untriaged.push({ id: c.id, title: c.title })
  else out[r.verdict].push(scored(c, r))
}
out.DEBT.sort((a, b) => b.priority - a.priority || b.score - a.score)

const summary = {
  candidates: candidates.length,
  batches: batches.length,
  debt: out.DEBT.length,
  intended: out.INTENDED.length,
  not_debt: out.NOT_DEBT.length,
  unsure: out.UNSURE.length,
  untriaged: untriaged.length,
  top: out.DEBT.slice(0, 10).map((c) => ({ id: c.id, priority: c.priority, action: c.triage.action, title: c.triage.title })),
}

return { summary, backlog: out.DEBT, intended: out.INTENDED, not_debt: out.NOT_DEBT, unsure: out.UNSURE, untriaged }
