import assert from 'node:assert/strict'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { chromium, devices } from 'playwright'

const [origin, oracleFile, output] = process.argv.slice(2)
assert(/^https:\/\/clanreport-web-dev\.[a-z0-9-]+\.workers\.dev$/u.test(origin),
  'Hosted benchmark only accepts the isolated ClanReport DEV hostname')
const oracle = JSON.parse(await readFile(oracleFile, 'utf8'))
const repetitions = Number(process.env.CLAN_REPETITIONS ?? 4)
const terms = ['Clash', 'War', 'an', 'oo', 'Dragon', 'zzzzzz', oracle.profiles.player.tag, '#NOTFOUND']
const rank = oracle.rankings.find(row => row.filter.kind === 'player' && row.rows.length > 10)
assert(rank)
const { month, minimum, ...filters } = rank.filter
const ranking = '/rankings?' + new URLSearchParams({ ...filters, season: month, minimum: String(minimum) })
const http1 = process.env.CLAN_HTTP1 === '1'
const netlog = process.env.CLAN_NETLOG
const browser = await chromium.launch({
  executablePath: process.env.CLAN_CHROMIUM || undefined,
  args: [
    ...(http1 ? ['--disable-http2', '--disable-quic'] : []),
    ...(netlog ? [`--log-net-log=${netlog}`] : []),
  ],
})
await mkdir(output, { recursive: true })
const series = []
const failures = []
const attempts = []

function summarize() {
  const groups = {}
  for (const row of series) (groups[[row.kind, row.mode, row.state].join('/')] ??= []).push(row)
  return Object.fromEntries(Object.entries(groups).map(([group, rows]) => [group, {
    samples: rows.length, ...Object.fromEntries([
      'elapsed', 'ttfb', 'fcp', 'lcp', 'transfer', 'dataTransfer', 'jsTransfer', 'requests',
      'networkRequests', 'localCache', 'scriptMs', 'requestSpan',
    ].flatMap(key => {
      const sorted = rows.map(row => row[key]).filter(Number.isFinite).sort((a, b) => a - b)
      if (!sorted.length) return []
      const middle = Math.floor(sorted.length / 2)
      const median = sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2
      return [[key, { samples: sorted.length, median,
        p95: sorted.length >= 20 ? sorted[Math.ceil(sorted.length * .95) - 1] : null, max: sorted.at(-1) }]]
    })),
  }]))
}

function reliability() {
  const grouped = {}
  for (const attempt of attempts) {
    const key = `${attempt.flow ?? 'home-search'}/${attempt.mode}/${attempt.state}`
    const summary = (grouped[key] ??= { attempted: 0, succeeded: 0, failed: 0, failureRate: 0,
      retries: 0, retriedAttempts: 0, transport: {}, failedStages: {} })
    summary.attempted += 1
    summary[attempt.status === 'success' ? 'succeeded' : 'failed'] += 1
    summary.failureRate = summary.failed / summary.attempted
    summary.retries += attempt.dataRetries.length
    summary.retriedAttempts += Number(attempt.dataRetries.length > 0)
    if (attempt.status !== 'success') {
      const stage = attempt.failedStage ?? attempt.flow
      summary.failedStages[stage] = (summary.failedStages[stage] ?? 0) + 1
    }
    for (const { resource, error } of attempt.transportErrors) {
      const category = `${resource}/${error}`
      summary.transport[category] = (summary.transport[category] ?? 0) + 1
    }
  }
  return grouped
}

async function setup(mode) {
  const context = await browser.newContext(mode === 'mobile' ? devices['Pixel 7'] : { viewport: { width: 1440, height: 900 } })
  await context.addInitScript(() => {
    if (!localStorage.getItem('clanreport.locale')) localStorage.setItem('clanreport.locale', 'en')
    window.__clanPaint = { lcp: null }
    new PerformanceObserver(list => {
      window.__clanPaint.lcp = list.getEntries().at(-1)?.startTime ?? null
    }).observe({ type: 'largest-contentful-paint', buffered: true })
  })
  const page = await context.newPage()
  page.setDefaultTimeout(13_000)
  const networkErrors = []
  page.on('requestfailed', request => networkErrors.push({
    path: new URL(request.url()).pathname, resource: request.resourceType(), error: request.failure()?.errorText,
    firstParty: new URL(request.url()).origin === origin,
  }))
  page.on('response', response => {
    const url = new URL(response.url())
    if (response.status() >= 400 && url.origin === origin) networkErrors.push({
      path: url.pathname, resource: response.request().resourceType(), error: `HTTP ${response.status()}`, firstParty: true,
    })
  })
  const cdp = await context.newCDPSession(page)
  await cdp.send('Performance.enable')
  if (mode === 'mobile') {
    await cdp.send('Network.enable')
    await cdp.send('Network.emulateNetworkConditions', {
      offline: false, latency: 120, downloadThroughput: 200_000, uploadThroughput: 75_000,
    })
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 })
  }
  return { context, page, cdp, networkErrors }
}

async function scriptDuration(cdp) {
  return (await cdp.send('Performance.getMetrics')).metrics.find(metric => metric.name === 'ScriptDuration')?.value * 1000
}

async function telemetry(page, isNavigation = false) {
  return page.evaluate(isNavigation => {
    const navigation = isNavigation ? performance.getEntriesByType('navigation')[0] : null
    const resources = [...(navigation ? [navigation] : []), ...performance.getEntriesByType('resource')]
    const net = resources.filter(row => row.transferSize > 0)
    const transfer = items => items.reduce((total, row) => total + row.transferSize, 0)
    return {
      requests: resources.length, networkRequests: net.length, localCache: resources.length - net.length,
      transfer: transfer(net), dataTransfer: transfer(net.filter(row => row.name.endsWith('.json'))),
      jsTransfer: transfer(net.filter(row => row.name.endsWith('.js'))),
      requestSpan: resources.length ? Math.max(...resources.map(row => row.responseEnd))
        - Math.min(...resources.map(row => row.startTime)) : 0,
      dnsMs: navigation ? navigation.domainLookupEnd - navigation.domainLookupStart : undefined,
      connectMs: navigation ? navigation.connectEnd - navigation.connectStart : undefined,
      ttfb: navigation?.responseStart,
      fcp: navigation ? performance.getEntriesByName('first-contentful-paint')[0]?.startTime ?? null : undefined,
      lcp: navigation ? window.__clanPaint.lcp : undefined,
      waterfall: resources.map(row => ({
        path: new URL(row.name).pathname, cache: row.transferSize === 0,
        start: row.startTime, firstByte: row.responseStart, end: row.responseEnd,
        encoded: row.encodedBodySize, decoded: row.decodedBodySize, protocol: row.nextHopProtocol,
      })),
    }
  }, isNavigation)
}

async function home(page, cdp, mode, state, sample) {
  const start = performance.now()
  const response = await page.goto(origin)
  assert.equal(response.status(), 200)
  await page.getByText('Recorded attacks', { exact: true }).waitFor()
  if (oracle.global) {
    const observed = await page.locator('dl dd').allTextContents()
    const fmt = new Intl.NumberFormat('en')
    assert.deepEqual(observed, ['clans', 'players', 'total_wars', 'attacks'].map(key => fmt.format(oracle.global[key])))
  }
  await page.getByText('DEV · Experimental preview').waitFor()
  assert((await page.getByTestId('snapshot').textContent()).includes(oracle.id))
  const elapsed = performance.now() - start
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  })
  // Chromium resets this counter on navigation; subtract only for SPA actions.
  series.push({ kind: 'home', mode, state, sample, elapsed, scriptMs: await scriptDuration(cdp),
    edge: response.headers()['cf-ray'], encoding: response.headers()['content-encoding'],
    ...await telemetry(page, true) })
}

async function timed(page, cdp, labels, run) {
  await page.evaluate(() => performance.clearResourceTimings())
  const script = await scriptDuration(cdp)
  const start = performance.now()
  await run()
  series.push({ ...labels, elapsed: performance.now() - start, scriptMs: await scriptDuration(cdp) - script,
    ...await telemetry(page) })
}

async function search(page, term) {
  // The actual DEV player found by the oracle may differ from the example tag.
  await page.getByRole('textbox', { name: 'Name or tag' }).fill(term)
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  const expected = oracle.search[term]
  const results = page.getByTestId('search-results').locator('.result')
  if (!expected) {
    await results.first().waitFor()
    assert((await results.locator('small').allTextContents()).includes(term))
    return
  }
  const tags = [...expected.clan, ...expected.player].map(row => row.tag)
  const ready = tags.length ? results.first() : page.getByText('No results', { exact: true }).first()
  const alert = page.getByRole('alert')
  await ready.or(alert).first().waitFor()
  assert.equal(await alert.count(), 0, 'Search asset reads did not complete')
  assert.deepEqual(await results.locator('small').allTextContents(), tags, term)
}

async function retryEntries(page) {
  try {
    return await page.evaluate(() => performance.getEntriesByName('clanreport:data-retry').map(row => row.detail))
  } catch {
    return []
  }
}

try {
  for (const mode of ['desktop', 'mobile']) {
    for (let sample = 0; sample < repetitions; sample += 1) {
      for (const term of terms) {
        const { context, page, cdp, networkErrors } = await setup(mode)
        try {
          for (const state of ['cold', 'warm']) {
            const mark = networkErrors.length
            await page.evaluate(() => performance.clearMarks('clanreport:data-retry')).catch(() => {})
            const attempt = { mode, state, term, sample, status: 'failed', failedStage: 'home' }
            try {
              await home(page, cdp, mode, state, sample)
              attempt.failedStage = 'preview'
              if (process.env.CLAN_WAIT_PREVIEW === '1') {
                await page.getByRole('heading', { name: 'CWL ranking preview' }).waitFor()
              }
              if (sample === 0 && term === terms[0] && state === 'cold') {
                await page.screenshot({ path: join(output, `${mode}-home.png`), fullPage: true })
              }
              attempt.failedStage = 'search'
              await timed(page, cdp, { kind: 'search', mode, state, term, sample }, () => search(page, term))
              attempt.status = 'success'
              delete attempt.failedStage
            } catch (error) {
              const entry = { mode, state, term, sample, status: page.url(), error: String(error),
                transportErrors: networkErrors.slice(mark) }
              failures.push(entry)
              console.error(JSON.stringify(entry))
            } finally {
              attempts.push({ ...attempt, transportErrors: networkErrors.slice(mark), dataRetries: await retryEntries(page) })
            }
          }
          if (term === 'Clash' && sample === 0) await page.screenshot({ path: join(output, `${mode}-search.png`) })
        } finally {
          await context.close()
        }
      }
      const { context, page, cdp, networkErrors } = await setup(mode)
      try {
        // Same URLs cold and warm: this measures direct profile navigation and lazy chart render.
        for (const state of ['cold', 'warm']) {
          for (const kind of ['clan', 'player']) {
            const attempt = { mode, state, sample, flow: kind, status: 'failed' }
            const mark = networkErrors.length
            try {
              const profile = oracle.profiles[kind]
              const start = performance.now()
              await page.goto(`${origin}/${kind}/${encodeURIComponent(profile.tag)}`)
              await page.getByTestId('profile-id').waitFor({ state: 'attached' })
              assert.equal(await page.getByTestId('profile-id').textContent(), profile.id)
              await page.locator('figure svg').first().waitFor()
              series.push({ kind: 'profile', entity: kind, mode, state, sample, elapsed: performance.now() - start,
                scriptMs: await scriptDuration(cdp), ...await telemetry(page, true) })
              attempt.status = 'success'
              if (sample === 0 && state === 'warm') {
                await page.screenshot({ path: join(output, `${mode}-${kind}.png`), fullPage: true })
              }
            } catch (error) {
              failures.push({ ...attempt, error: String(error), transportErrors: networkErrors.slice(mark) })
            } finally {
              attempts.push({ ...attempt, transportErrors: networkErrors.slice(mark), dataRetries: await retryEntries(page) })
            }
          }
          const attempt = { mode, state, sample, flow: 'rankings', status: 'failed' }
          const mark = networkErrors.length
          try {
            const start = performance.now()
            await page.goto(origin + ranking)
            await page.locator('tbody tr').first().waitFor()
            series.push({ kind: 'ranking-navigation', mode, state, sample, elapsed: performance.now() - start,
              scriptMs: await scriptDuration(cdp), ...await telemetry(page, true) })
            await timed(page, cdp, { kind: 'ranking', mode, state, sample }, async () => {
              await page.getByLabel('Minimum').selectOption('100')
              await page.getByText('No eligible candidates').waitFor()
            })
            await timed(page, cdp, { kind: 'ranking-result', mode, state, sample }, async () => {
              await page.getByLabel('Minimum').selectOption(String(minimum))
              await page.locator('tbody tr').first().waitFor()
              assert.equal(await page.locator('tbody tr').count(), rank.rows.length)
            })
            attempt.status = 'success'
            if (sample === 0 && state === 'warm') {
              await page.screenshot({ path: join(output, `${mode}-rankings.png`) })
            }
          } catch (error) {
            failures.push({ ...attempt, error: String(error), transportErrors: networkErrors.slice(mark) })
          } finally {
            attempts.push({ ...attempt, transportErrors: networkErrors.slice(mark), dataRetries: await retryEntries(page) })
          }
        }
      } finally {
        await context.close()
      }
      await writeFile(join(output, 'samples.json'), JSON.stringify(series))
      await writeFile(join(output, 'summary.json'), JSON.stringify(summarize(), null, 2))
      await writeFile(join(output, 'failures.json'), JSON.stringify({ http1, failures }, null, 2))
      await writeFile(join(output, 'attempts.json'), JSON.stringify(attempts, null, 2))
      await writeFile(join(output, 'reliability.json'), JSON.stringify(reliability(), null, 2))
    }
  }
} finally {
  await browser.close()
}
