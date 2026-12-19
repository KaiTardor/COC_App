import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from './browser-test'
import type { Page } from '@playwright/test'
import { rankCandidates } from '../src/data'
import type { RankFilter, Row } from '../src/data'

const oracleFile = process.env.CLAN_ORACLE
const oracle: {
  id: string
  search: Record<string, Record<'clan' | 'player', { tag: string; name: string }[]>>
  profiles: Record<'clan' | 'player', { tag: string; id: string }>
  rankings: { filter: RankFilter; rows: Row[] }[]
} = oracleFile ? JSON.parse(readFileSync(oracleFile, 'utf8')) : {}
test.skip(!oracleFile || !process.env.CLAN_SITE, 'Requires the staged DEV release and its Gold oracle')
const output = process.env.CLAN_SCREENSHOTS
if (output) mkdirSync(output, { recursive: true })

function rankingUrl(filter: RankFilter) {
  const { month, minimum, ...rest } = filter
  return '/rankings?' + new URLSearchParams({ ...rest, season: month, minimum: String(minimum) })
}

test('combined search, profile navigation and precise identifier', async ({ page }) => {
  const term = oracle.profiles.player.tag
  await page.goto('/')
  await page.getByRole('textbox', { name: 'Name or tag' }).fill(term)
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  const result = page.getByRole('link', { name: new RegExp(term.slice(1)) }).first()
  await expect(result).toBeVisible()
  await result.click()
  await expect(page.getByTestId('profile-id')).toHaveText(oracle.profiles.player.id)
  expect(BigInt(oracle.profiles.player.id)).toBeGreaterThan(BigInt(Number.MAX_SAFE_INTEGER))
  await page.goBack()
  await expect(result).toBeVisible()
  await page.getByRole('textbox', { name: 'Name or tag' }).fill('Clash')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  const results = page.getByTestId('search-results').locator('a.result')
  const tags = [...oracle.search.Clash.clan, ...oracle.search.Clash.player].map(row => row.tag)
  await expect(results).toHaveCount(tags.length)
  expect((await results.locator('small').allTextContents())).toEqual(tags)
  if (output) await page.screenshot({ path: join(output, 'search-desktop.png'), fullPage: false })
  await page.getByRole('textbox', { name: 'Name or tag' }).fill('#NOTFOUND')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await expect(page.getByText('No results', { exact: true })).toHaveCount(2)
  await page.getByRole('textbox', { name: 'Name or tag' }).fill('a')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await expect(page.getByText('Enter at least two characters or a full tag.')).toBeVisible()
})

test('direct ranking matches DuckDB and invalid URL filters recover', async ({ page }) => {
  const entry = oracle.rankings.find(candidate => candidate.filter.kind === 'player' && candidate.rows.length > 10)!
  await page.goto(rankingUrl(entry.filter))
  const row = page.locator('tbody tr').first()
  await expect(row.locator('td').first()).toHaveText(String(entry.rows[0].position))
  await expect(row.getByRole('link')).toHaveAttribute('href', `/player/${encodeURIComponent(String(entry.rows[0].tag))}?origen=rankings`)
  await expect(page.locator('tbody tr')).toHaveCount(Math.min(10, entry.rows.length))
  if (output) await page.screenshot({ path: join(output, 'rankings-desktop.png'), fullPage: false })
  await row.getByRole('link').click()
  await expect(page.getByTestId('profile-id')).toBeVisible()
  await page.goto('/rankings?minimum=not-a-number&pair=bad&metric=invalid&division=nope&season=2099-01')
  await expect(page.getByLabel('Minimum')).toHaveValue('5')
  await expect(page.getByLabel('Metric')).toHaveValue('triples')
  await expect(page.getByLabel('Attacker Town Hall')).not.toHaveValue('bad')
  await page.getByLabel('Minimum').fill('100')
  await page.getByLabel('Minimum').press('Enter')
  await expect(page.getByText('No eligible candidates')).toBeVisible()
})

test('editing a pending search prevents stale results from replacing the next search', async ({ page }) => {
  const manifest = JSON.parse(readFileSync(join(process.env.CLAN_SITE!, 'versions', `${oracle.id}.json`), 'utf8'))
  await page.goto('/')
  await expect(page.getByText('Recorded attacks', { exact: true })).toBeVisible()
  let release!: () => void
  let started!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  const requested = new Promise<void>(resolve => { started = resolve })
  let first = true
  await page.route(`**/blobs/${manifest.case}.json`, async route => {
    if (first) {
      first = false
      started()
      await pending
    }
    await route.continue().catch(() => { /* An aborted search can close the route. */ })
  })
  const input = page.getByRole('textbox', { name: 'Name or tag' })
  const submit = page.getByRole('button', { name: 'Search', exact: true })
  try {
    await input.fill('ÉLITE')
    await submit.click()
    await requested
    await expect(page.getByRole('status')).toContainText('Loading')
    await input.fill('#NOTFOUND')
    await submit.click()
    await expect(page.getByText('No results', { exact: true })).toHaveCount(2)
  } finally {
    release()
  }
  await expect(page.getByTestId('search-results').locator('.result')).toHaveCount(0)
})

async function checkMobileProfile(page: Page, kind: 'clan' | 'player') {
  await test.step(`Open the Spanish ${kind} profile and check its responsive layout`, async () => {
    await page.goto(`/${kind}/${encodeURIComponent(oracle.profiles[kind].tag)}?lang=es`)
    await expect(page.getByTestId('profile-id')).toHaveText(oracle.profiles[kind].id)
    await expect(page.locator('figure svg').first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  })
  const chart = page.locator('figure').filter({ has: page.getByText('Datos del gráfico', { exact: true }) }).first()
  const toggle = chart.getByText('Datos del gráfico', { exact: true })
  const table = chart.locator('table')
  await test.step('Tap chart data and check the accessible table', async () => {
    await expect(table).toBeHidden()
    await toggle.tap()
    await expect(table.locator('tbody tr').first()).toBeVisible()
  })
  await test.step('Tap again to collapse the chart table', async () => {
    await toggle.tap()
    await expect(table).toBeHidden()
  })
  if (output) await page.screenshot({ path: join(output, `${kind}-mobile.png`), fullPage: true })
}

test.describe('mobile navigation and profiles', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

  test('home navigation and locale switch', async ({ page }) => {
    await test.step('Load the English home page', async () => {
      await page.goto('/')
      await expect(page.getByRole('heading', { name: 'Explore the war history' })).toBeVisible()
      await expect(page.getByText('Recorded attacks', { exact: true })).toBeVisible()
      if (output) await page.screenshot({ path: join(output, 'home-mobile.png'), fullPage: true })
    })
    await test.step('Switch to Spanish via the mobile menu', async () => {
      await page.getByRole('button', { name: 'Menu', exact: true }).tap()
      await page.getByRole('button', { name: 'Español' }).tap()
      await expect(page.locator('html')).toHaveAttribute('lang', 'es')
      await expect(page.getByRole('textbox', { name: 'Nombre o tag' })).toBeVisible()
      await page.reload()
      await expect(page.getByRole('textbox', { name: 'Nombre o tag' })).toBeVisible()
    })
  })

  test('clan profile and touch-accessible chart data', async ({ page }) => {
    await checkMobileProfile(page, 'clan')
  })

  test('player profile, chart data and lazy attack history', async ({ page }) => {
    const site = process.env.CLAN_SITE!
    const manifest = JSON.parse(readFileSync(join(site, 'versions', `${oracle.id}.json`), 'utf8'))
    const historyUrl = `/blobs/${manifest.profiles['history/player_attacks']}.json`
    const loaded: string[] = []
    page.on('request', request => loaded.push(new URL(request.url()).pathname))
    await checkMobileProfile(page, 'player')
    await test.step('Fetch attack history only after opening the history tab', async () => {
      expect(loaded).not.toContain(historyUrl)
      await page.getByRole('button', { name: 'Ver historial', exact: true }).tap()
      await expect(page.getByRole('table', { name: 'Historial de ataques', exact: true })
        .locator('tbody tr').first()).toBeVisible()
      await expect.poll(() => loaded.includes(historyUrl)).toBe(true)
    })
  })

  test('missing clan profile', async ({ page }) => {
    await test.step('Open an unknown clan and check the Spanish empty state', async () => {
      await page.goto('/clan/%23NOTFOUND?lang=es')
      await expect(page.getByRole('heading', { name: 'Perfil no encontrado' })).toBeVisible()
    })
  })
})

test('version pinning survives navigation and only changes on explicit refresh', async ({ page }) => {
  const versions = join(process.env.CLAN_SITE!, 'versions')
  const previous = readdirSync(versions).find(file => file !== `${oracle.id}.json`)
  expect(previous).toBeTruthy()
  const previousId = previous!.replace(/\.json$/, '')
  await page.goto('/')
  await expect(page.getByTestId('snapshot')).toContainText(oracle.id)
  const content = readFileSync(join(versions, previous!))
  await page.route('**/current.json', route => route.fulfill({ json: {
    snapshot_id: previousId, format_version: 2, sha256: createHash('sha256').update(content).digest('hex'),
  } }))
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Rankings', exact: true }).click()
  await expect(page.getByTestId('snapshot')).toContainText(oracle.id)
  await page.getByRole('button', { name: 'Check for updates' }).click()
  await expect(page.getByTestId('snapshot')).toContainText(previousId)
})

test('missing and corrupted assets surface an error; retry can recover', async ({ page }) => {
  const site = process.env.CLAN_SITE!
  const manifest = JSON.parse(readFileSync(join(site, 'versions', `${oracle.id}.json`), 'utf8'))
  const match = (url: URL) => url.pathname === `/blobs/${manifest.global}.json`
  await page.route(match, route => route.fulfill({ status: 404, body: 'Missing' }))
  await page.goto('/')
  await expect(page.getByRole('alert')).toContainText('Data unavailable', { timeout: 15_000 })
  await page.unroute(match)
  await page.route(match, route => route.fulfill({ json: { attacks: 0 } }))
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('alert')).toContainText('Data unavailable', { timeout: 15_000 })
  await page.unroute(match)
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByText('Recorded attacks', { exact: true })).toBeVisible()
})

test('one interrupted asset GET recovers on the same snapshot', async ({ page }) => {
  const manifest = JSON.parse(readFileSync(join(process.env.CLAN_SITE!, 'versions', `${oracle.id}.json`), 'utf8'))
  let interrupted = false
  await page.route(url => url.pathname === `/blobs/${manifest.global}.json`, async route => {
    if (!interrupted) {
      interrupted = true
      await route.abort('connectionreset')
    } else {
      await route.continue()
    }
  })
  await page.goto('/')
  await expect(page.getByText('Recorded attacks', { exact: true })).toBeVisible({ timeout: 15_000 })
  await expect(page.getByTestId('snapshot')).toContainText(oracle.id)
  expect(interrupted).toBe(true)
  expect(await page.evaluate(() => performance.getEntriesByName('clanreport:data-retry').length)).toBe(1)
})

test('null and zero do not tie; public responses contain no configuration', async ({ request }) => {
  const rows = rankCandidates('player', 'destruction', 5, ['tag', 'sample', 'destruction'],
    [['#A', 5, null], ['#B', 5, 0], ['#C', 5, 0]])
  expect(rows.map(row => [row.tag, row.position, row.destruction])).toEqual([
    ['#B', 1, 0], ['#C', 1, 0], ['#A', 3, null],
  ])
  const bundles = readdirSync('dist/assets').map(file => `/assets/${file}`)
  for (const path of ['/', '/current.json', `/versions/${oracle.id}.json`, ...bundles]) {
    const response = await request.get(path)
    expect(response.ok()).toBe(true)
    const body = await response.text()
    const audited = /^\/assets\/[^/]+\.js$/u.test(path)
      ? body.replace(/(["'`])https:\/\/coc-activation-dev\.clanreport\.workers\.dev\/request\1/gu, '""')
      : body
    // Keep checking the entire response; only the exact anonymous DEV URL is public.
    const privateConfig = /databricks_(?:host|token)|https?:\/\/[^/"'\s]*databricks\.(?:net|com)|coc.activation|client_secret|dapi[a-f0-9]{32}\b|\/Volumes\//i
    // Report the offending path without writing potentially private bytes to CI logs.
    expect(privateConfig.test(audited), `Private configuration in ${path}`).toBe(false)
  }
})

test('throttled mobile transfer and render timings', async ({ page, context }) => {
  test.skip(!process.env.CLAN_BROWSER_REPORT, 'Optional benchmark output')
  await page.setViewportSize({ width: 390, height: 844 })
  const cdp = await context.newCDPSession(page)
  await cdp.send('Network.enable')
  await cdp.send('Performance.enable')
  await cdp.send('Network.setCacheDisabled', { cacheDisabled: true })
  await cdp.send('Network.emulateNetworkConditions', {
    offline: false, latency: 120, downloadThroughput: 200_000, uploadThroughput: 75_000,
  })
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 })
  const start = Date.now()
  await page.goto('/')
  await expect(page.getByText('Recorded attacks', { exact: true })).toBeVisible()
  const initialMs = Date.now() - start
  const initial = await page.evaluate(() => {
    const resources = performance.getEntriesByType('resource') as PerformanceResourceTiming[]
    const navigation = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming
    const data = resources.filter(row => row.name.endsWith('.json'))
    return {
      requests: resources.length + 1,
      bytes: navigation.encodedBodySize + resources.reduce((sum, row) => sum + row.encodedBodySize, 0),
      dataRequests: data.length, dataBytes: data.reduce((sum, row) => sum + row.encodedBodySize, 0),
    }
  })
  await page.getByRole('textbox', { name: 'Name or tag' }).fill('Clash')
  await page.evaluate(() => performance.clearResourceTimings())
  const scriptTime = async () => (await cdp.send('Performance.getMetrics')).metrics.find(m => m.name === 'ScriptDuration')?.value ?? 0
  const scriptStart = await scriptTime()
  const searchStart = Date.now()
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await expect(page.getByTestId('search-results').locator('.result').first()).toBeVisible()
  const searchMs = Date.now() - searchStart
  const search = await page.evaluate(() => {
    const resources = performance.getEntriesByType('resource') as PerformanceResourceTiming[]
    return { requests: resources.length, bytes: resources.reduce((n, r) => n + r.encodedBodySize, 0) }
  })
  const searchScriptMs = 1000 * (await scriptTime() - scriptStart)
  writeFileSync(process.env.CLAN_BROWSER_REPORT!, JSON.stringify({ initialMs, initial, searchMs, search,
    searchScriptMs }, null, 2))
})
