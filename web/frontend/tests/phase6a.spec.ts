import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from './browser-test'
import type { RankFilter, Row } from '../src/data'

const oracleFile = process.env.CLAN_ORACLE
const oracle: {
  id: string; rankings: { filter: RankFilter; rows: Row[] }[]
  profiles: { clan: { tag: string } }
  search: { Clash: Record<'clan' | 'player', { tag: string }[]> }
} = oracleFile ? JSON.parse(readFileSync(oracleFile, 'utf8')) : {}
test.skip(!oracleFile, 'Requires the pinned DEV ranking oracle')

test('ranking totals, localized metrics, legacy scope and exact return link', async ({ page }) => {
  const entry = oracle.rankings.find(({ filter, rows }) => filter.kind === 'player' && filter.mode === 'cwl' &&
    filter.metric === 'triples' && rows.length > 10)!
  const [attack, defense] = entry.filter.pair.split('/')
  const legacy = new URLSearchParams({ pestana: 'cwl', modalidad: 'normal', tipo: 'jugadores', lang: 'ES',
    temporada: entry.filter.month.slice(0, 7), metrica: 'triples', division: entry.filter.division || 'todas',
    minimo: String(entry.filter.minimum), ataque: attack, defensa: defense })
  await page.goto(`/rankings?${legacy}`)
  const table = page.getByRole('table', { name: 'Resultados del ranking' })
  await expect(table.locator('tbody tr')).toHaveCount(Math.min(10, entry.rows.length))
  await expect(page.getByText('Participantes mostrados', { exact: true }).locator('..')).toContainText(String(entry.rows.length))
  const total = entry.rows.reduce((sum, row) => sum + Number(row.sample), 0)
  await expect(page.getByText('Muestra del ranking', { exact: true }).locator('..')).toContainText(new Intl.NumberFormat('es').format(total))
  const first = table.locator('tbody tr').first()
  const best = entry.rows[0]
  const percentage = new Intl.NumberFormat('es', { style: 'percent', maximumFractionDigits: 2 })
    .format(Number(best.triples) / 100)
  await expect(first.getByRole('cell').first()).toHaveText(String(best.position))
  await expect(first.getByRole('cell').last()).toHaveText(percentage)
  const leader = first.getByRole('link')
  await expect(leader).toHaveAttribute('href', `/player/${encodeURIComponent(String(best.tag))}?origen=rankings`)
  await leader.click()
  await page.getByRole('button', { name: 'Historial', exact: true }).click()
  await page.getByRole('link', { name: 'Volver a Rankings' }).click()
  await expect(page.getByLabel('Ayuntamiento atacante')).toHaveValue(attack)
  await expect(page.getByLabel('Ayuntamiento defensor')).toHaveValue(defense)
  await expect(table.locator('tbody tr')).toHaveCount(Math.min(10, entry.rows.length))
})

test('CWL player, CWL clan and normal player remember different ranking filters', async ({ page }) => {
  await page.goto('/rankings')
  await page.getByLabel('Metric').selectOption('avg_stars')
  await page.getByLabel('Minimum attacks').fill('7')
  await page.getByLabel('Minimum attacks').press('Enter')
  await page.getByLabel('Entity').selectOption('clan')
  await page.getByLabel('Metric').selectOption('usage')
  await page.getByLabel('Minimum wars').fill('6')
  await page.getByLabel('Minimum wars').press('Enter')
  await page.getByRole('button', { name: 'Normal wars', exact: true }).click()
  await expect(page.getByLabel('Entity')).toHaveCount(0)
  await expect(page.getByLabel('Division')).toHaveCount(0)
  await page.getByLabel('Minimum attacks').fill('9')
  await page.getByLabel('Minimum attacks').press('Enter')
  await page.getByRole('button', { name: 'CWL', exact: true }).click()
  await expect(page.getByLabel('Entity')).toHaveValue('clan')
  await expect(page.getByLabel('Metric')).toHaveValue('usage')
  await expect(page.getByLabel('Minimum wars')).toHaveValue('6')
  await page.getByLabel('Entity').selectOption('player')
  await expect(page.getByLabel('Metric')).toHaveValue('avg_stars')
  await expect(page.getByLabel('Minimum attacks')).toHaveValue('7')
  await page.getByRole('button', { name: 'Normal wars', exact: true }).click()
  await expect(page.getByLabel('Minimum attacks')).toHaveValue('9')
})

test('profile filters persist per tag and reset leaves the current tab active', async ({ page }) => {
  const tag = encodeURIComponent(oracle.profiles.clan.tag)
  await page.goto(`/clanes?tag=${tag}&pestana=ataques&metrica=volumen`)
  await expect(page.getByLabel('Metric')).toHaveValue('volumen')
  await page.getByLabel('War format').selectOption('normal')
  await page.getByRole('button', { name: 'CWL', exact: true }).click()
  await expect(page.getByLabel('War format')).toHaveCount(0)
  const filters = page.getByRole('region', { name: 'Filters' })
  await filters.getByRole('button', { name: 'Filter scope' }).click()
  await expect(filters.getByRole('tooltip')).toHaveText('All history · CWL only')
  await page.getByRole('button', { name: 'Attack analysis', exact: true }).click()
  await expect(page.getByLabel('War format')).toHaveValue('normal')
  await page.goto(`/clanes?tag=${tag}`)
  await expect(page.getByLabel('Metric')).toHaveValue('volumen')
  await page.getByRole('button', { name: 'Reset filters', exact: true }).click()
  await expect(page.getByLabel('Metric')).toHaveValue('triples')
  await expect(page.getByLabel('War format')).toHaveValue('')
})

test('a popular corpus term makes a single search data request and misses are not saved', async ({ page }) => {
  const manifest = JSON.parse(readFileSync(join(process.env.CLAN_SITE!, 'versions', `${oracle.id}.json`), 'utf8'))
  const hash = manifest.search_highlights.clash
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'CWL ranking preview' })).toBeVisible()
  const urls: string[] = []
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (path.startsWith('/blobs/')) urls.push(path)
  })
  await page.getByRole('textbox', { name: 'Name or tag' }).fill('Clash')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  const tags = [...oracle.search.Clash.clan, ...oracle.search.Clash.player].map((row: { tag: string }) => row.tag)
  const results = page.getByTestId('search-results').locator('small')
  await expect(results).toHaveText(tags)
  expect(urls).toEqual([`/blobs/${hash}.json`])
  await page.getByRole('textbox', { name: 'Name or tag' }).fill('#NOTFOUND')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await expect(page.getByText('No results', { exact: true })).toHaveCount(2)
  await expect(page.getByRole('button', { name: 'Clash', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '#NOTFOUND', exact: true })).toHaveCount(0)
})

test('a pinned earlier release still resolves its ranking scopes and old peer layout', async ({ page }) => {
  const prior = process.env.CLAN_RETAINED_SITE
  test.skip(!prior, 'Requires the saved entry and manifests from an earlier release of the same snapshot')
  await page.route(url => url.pathname === '/', route => route.fulfill({
    contentType: 'text/html', body: readFileSync(join(prior!, 'index.html')),
  }))
  await page.route('**/current.json', route => route.fulfill({
    contentType: 'application/json', body: readFileSync(join(prior!, 'current.json')),
  }))
  await page.route(`**/versions/${oracle.id}.json`, route => route.fulfill({
    contentType: 'application/json', body: readFileSync(join(prior!, 'versions', `${oracle.id}.json`)),
  }))
  await page.goto('/')
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Rankings', exact: true }).click()
  await expect(page.getByLabel('Minimum')).toBeVisible()
  await expect(page.getByRole('table', { name: 'Top 100' })).toBeVisible()
  await page.getByRole('link', { name: 'Home', exact: true }).click()
  await page.getByRole('textbox', { name: 'Name or tag' }).fill('#20YYQLCY8')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.getByRole('link', { name: /#20YYQLCY8/u }).click()
  await page.getByRole('button', { name: 'Comparisons', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Weighted peer benchmark', exact: true })).toBeVisible()
})

test('a fresh browser defaults to Spanish and accepts existing favorite entries', async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL })
  try {
    await page.addInitScript(() => {
      if (!sessionStorage.getItem('seeded-favorite')) {
        localStorage.setItem('clanreport.favorites.v1', JSON.stringify([{ path: 'clanes', name: 'STYLE', tag: '#22QCLJQYV' }]))
        sessionStorage.setItem('seeded-favorite', 'yes')
      }
    })
    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Consulta tus guerras', exact: true })).toBeVisible()
    await page.getByRole('link', { name: 'STYLE · #22QCLJQYV' }).click()
    await expect(page.getByRole('button', { name: 'Quitar favorito' })).toHaveAttribute('aria-pressed', 'true')
    await page.getByRole('button', { name: 'English' }).click()
    await page.reload()
    await expect(page.getByRole('button', { name: 'Remove favorite' })).toBeVisible()
  } finally {
    await page.close()
  }
})

test('a failed entry-module request leaves a working document reload', async ({ page }) => {
  const entry = /\/assets\/index-[^/]+\.js$/u
  await page.route(entry, route => route.abort('connectionreset'))
  await page.goto('/')
  const reload = page.getByRole('link', { name: 'Volver a cargar / Reload' })
  await expect(reload).toBeVisible()
  await page.unroute(entry)
  await reload.click()
  await expect(page.getByText('Recorded attacks', { exact: true })).toBeVisible()
})
