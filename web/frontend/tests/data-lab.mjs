// Use the browser's real data client with a reproducible local fetch adapter.
import assert from 'node:assert/strict'
import { readFile, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { gzipSync } from 'node:zlib'
import ts from 'typescript'

const [site, expectedPath, packingPath, output] = process.argv.slice(2)
const expected = JSON.parse(await readFile(expectedPath, 'utf8'))
const packing = JSON.parse(await readFile(packingPath, 'utf8'))
const families = new Map()
const routes = new Map()
for (const [route, hash] of Object.entries(packing.routes)) {
  const family = route.includes('/lex') ? 'hydration' : route.startsWith('search') ? 'discovery' : 'other'
  families.set(hash, family)
  routes.set(hash, route)
}
const compiled = ts.transpileModule(await readFile(new URL('../src/data.ts', import.meta.url), 'utf8'), {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
}).outputText
const { connect } = await import('data:text/javascript;base64,' + Buffer.from(compiled).toString('base64'))
let transfers = []
const hosted = /^https:\/\/clanreport-web-dev\.[a-z0-9-]+\.workers\.dev$/u.test(site)
const network = globalThis.fetch
globalThis.fetch = async (path, options) => {
  options?.signal?.throwIfAborted()
  const response = hosted ? await network(new URL(path, site), options) : null
  const bytes = response ? Buffer.from(await response.clone().arrayBuffer())
    : await readFile(join(site, path), { signal: options?.signal })
  const hash = /^\/blobs\/([a-f0-9]{64})\.json$/.exec(path)?.[1]
  const gz = packing.files[hash]?.[1] ?? gzipSync(bytes, { level: 6 }).length
  transfers.push({ path, route: routes.get(hash), family: families.get(hash) ?? 'other', raw: bytes.length, gz })
  return response ?? new Response(bytes, { headers: { 'Content-Type': 'application/json' } })
}

async function action(callback) {
  const snapshot = await connect()
  assert.equal(snapshot.id, expected.id)
  transfers = []
  const start = performance.now()
  const result = await callback(snapshot)
  const ms = performance.now() - start
  return { result, stats: { ms, requests: transfers.length, gzip: transfers.reduce((n, r) => n + r.gz, 0),
    discovery: transfers.filter(r => r.family === 'discovery').reduce((n, r) => n + r.gz, 0),
    hydrate: transfers.filter(r => r.family === 'hydration').reduce((n, r) => n + r.gz, 0),
    discoveryRequests: transfers.filter(r => r.family === 'discovery').length,
    hydrationRequests: transfers.filter(r => r.family === 'hydration').length,
    routes: transfers.map(r => r.route ?? r.path) } }
}

const report = { search: [], profile: [], ranking: [] }
if (expected.global) assert.deepEqual((await action(snapshot => snapshot.global())).result, expected.global)
for (const [term, truth] of Object.entries(expected.search)) {
  const { result, stats } = await action(snapshot => snapshot.search(term))
  for (const kind of ['clan', 'player']) {
    assert.deepEqual(result[kind], truth[kind].map(row => [row.tag, row.name, row.badge_url, row.level, row.wars]),
      `search ${JSON.stringify(term)} ${kind}`)
  }
  report.search.push({ term, examined: result.examined, ...stats })
}
for (const [kind, truth] of Object.entries(expected.profiles)) {
  const header = await action(snapshot => snapshot.header(kind, truth.tag))
  const history = await action(snapshot => snapshot.history(kind, truth.tag))
  assert.equal(header.result[0], truth.id)
  assert.equal(typeof header.result[0], 'string')
  assert.deepEqual(history.result, truth.history)
  const summary = header.result.at(-1)
  if (truth.history.length) {
    const sum = (rows, field) => rows.reduce((total, row) => total + (row[field] ?? 0), 0)
    if (kind === 'player') {
      assert.deepEqual(summary.slice(0, 5), [truth.history.length, sum(truth.history, 'attack_stars'),
        sum(truth.history, 'scored_attacks'), sum(truth.history, 'triples'), sum(truth.history, 'scored_attacks')])
    } else {
      const observed = truth.history.filter(row => row.attacks_available !== null && row.attacks_used !== null)
      assert.deepEqual(summary.slice(0, 5), [truth.history.length, sum(observed, 'attacks_used'),
        sum(observed, 'attacks_available'), truth.history.filter(row => row.result === 'win').length,
        truth.history.filter(row => ['win', 'lose', 'tie'].includes(row.result)).length])
    }
    const months = new Map()
    for (const row of truth.history) {
      if (!row.month) continue
      const key = row.month.slice(0, 7)
      months.set(key, (months.get(key) ?? 0) + (kind === 'clan' ? 1 : (row.scored_attacks ?? 0)))
    }
    assert.deepEqual(summary[5], Array.from(months).sort())
  } else {
    assert.equal(summary, null)
  }
  report.profile.push({ kind, tag: truth.tag, summary: header.stats, history: history.stats })
}
for (const truth of expected.rankings) {
  const { result, stats } = await action(snapshot => snapshot.ranking(truth.filter))
  assert.equal(result.length, truth.rows.length)
  assert.deepEqual(result.map((row, i) => Object.fromEntries(
    Object.keys(truth.rows[i]).map(field => [field, row[field]]))), truth.rows, JSON.stringify(truth.filter))
  if (truth.pairs) {
    assert.deepEqual((await action(snapshot => snapshot.pairs(truth.filter))).result, truth.pairs)
  }
  report.ranking.push({ filter: truth.filter, ...stats })
}
await writeFile(output, JSON.stringify(report, null, 2))
console.log(`Node client parity: ${report.search.length * 2} search lists, ${report.profile.length} histories, ${report.ranking.length} ranks`)
