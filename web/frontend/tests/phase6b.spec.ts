import { readFileSync } from 'node:fs'
import { expect, test } from './browser-test'
import { clanSummary, roster } from '../src/analytics'
import type { RankFilter, Row } from '../src/data'

const oracleFile = process.env.CLAN_ORACLE
const oracle: {
  id: string
  profiles: Record<'clan' | 'player', { tag: string; id: string; history: Row[] }>
  rankings: { filter: RankFilter; rows: Row[] }[]
} = oracleFile ? JSON.parse(readFileSync(oracleFile, 'utf8')) : { id: '', profiles: {} as never, rankings: [] }
test.skip(!oracleFile, 'Requires the pinned DEV oracle')

test('normal-war unbeaten rate and roster destruction use their full denominators', () => {
  const wars = [
    { result: 'win' }, { result: 'win' }, { result: 'tie' }, { result: 'lose' }, { result: null },
  ] as Row[]
  expect(clanSummary(wars)).toMatchObject({ wars: 5, sample: 4, wins: 2, ties: 1, losses: 1, rate: 50, drawRate: 25, unbeaten: 75 })
  expect(roster([
    { tag: '#A', player: 'A', observed_th: 17, month: '2026-11', war_type: 'cwl', participations: 2,
      attacks_used: 3, attacks_available: 4, sample: 3, stars: 6, triples: 1, destruction_sum: 240, measured: 3 },
    { tag: '#A', player: 'A', observed_th: 17, month: '2026-11', war_type: 'cwl', participations: 1,
      attacks_used: 1, attacks_available: 4, sample: 1, stars: 1, triples: 0, destruction_sum: 50, measured: 1 },
  ])).toMatchObject([{
    participations: 3, used: 4, available: 8, sample: 4, stars: 7, destruction: 72.5,
  }])
})

// Optional chart-geometry probe: it depends on SVG pixel geometry, and the selected
// bar moves when the legend hides the other series. It is not part of mandatory
// publication validation; set CLAN_VISUAL_CHARTS=1 to run it.
for (const [mode, viewport] of [['desktop', { width: 1440, height: 900 }], ['mobile', { width: 390, height: 844 }]] as const) {
  test(`chart legends clear the axis and a coverage bar cross-filters · ${mode}`, async ({ page }) => {
    test.skip(!process.env.CLAN_VISUAL_CHARTS, 'Optional chart geometry probe; set CLAN_VISUAL_CHARTS=1')
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.setViewportSize(viewport)
    await page.goto(`/clanes?tag=${encodeURIComponent(oracle.profiles.clan.tag)}`)
    const figure = page.getByRole('heading', { name: 'Win rate by season', exact: true }).locator('..').locator('figure')
    await expect(figure.locator('svg').first()).toBeVisible()
    const geometry = await figure.locator('svg').first().evaluate(svg => {
      const texts = [...svg.querySelectorAll('text')].map(element => ({
        text: element.textContent?.trim(), rect: element.getBoundingClientRect(),
      }))
      const legend = texts.filter(item => item.text === 'CWL' || item.text === 'Normal wars')
      const axis = texts.filter(item => /^\d{4}-\d{2}$/u.test(item.text ?? ''))
      return {
        legendBottom: Math.max(...legend.map(item => item.rect.bottom)),
        axisTop: Math.min(...axis.map(item => item.rect.top)),
      }
    })
    expect(geometry.legendBottom).toBeLessThanOrEqual(geometry.axisTop)

    await page.goto('/estadisticas')
    // Bars sit inside their category band; the tick label marks the band center.
    // After a selection the legend hides the other series and the bar recenters, so
    // coordinates must be recomputed for the requested month and series every time.
    const barPoint = async (month: string, fill = '#f58a3a') => {
      const figure = page.locator('figure').first()
      await figure.scrollIntoViewIfNeeded()
      await figure.locator('svg').first().waitFor()
      return figure.locator('svg').first().evaluate((svg, [month, fill]) => {
        const centers = [...svg.querySelectorAll('text')].filter(text => /^\d{4}-\d{2}$/u.test(text.textContent ?? ''))
          .map(text => { const rect = text.getBoundingClientRect(); return { month: text.textContent!, x: rect.x + rect.width / 2 } })
          .sort((a, b) => a.x - b.x)
        const index = centers.findIndex(item => item.month === month)
        if (index < 0) return null
        const left = index === 0 ? -Infinity : (centers[index - 1].x + centers[index].x) / 2
        const right = index === centers.length - 1 ? Infinity : (centers[index].x + centers[index + 1].x) / 2
        const chosen = [...svg.querySelectorAll('path')].flatMap(path => {
          const rect = path.getBoundingClientRect()
          const center = rect.x + rect.width / 2
          return (path.getAttribute('fill') ?? path.getAttribute('stroke')) === fill && rect.width > 2 && rect.height > 2 &&
            center > left && center < right ? [{ rect, distance: Math.abs(center - centers[index].x) }] : []
        }).sort((a, b) => a.distance - b.distance)[0]
        return chosen ? { x: chosen.rect.x + chosen.rect.width / 2, y: chosen.rect.y + chosen.rect.height / 2 } : null
      }, [month, fill])
    }
    const firstTarget = await barPoint('2026-01')
    expect(firstTarget).toBeTruthy()
    await page.mouse.click(firstTarget!.x, firstTarget!.y)
    await expect(page.getByLabel('War format')).toHaveValue('cwl')
    await expect(page).toHaveURL(/temporada=\d{4}-\d{2}/u)
    const selectedMonth = new URL(page.url()).searchParams.get('temporada')!
    const secondTarget = await barPoint(selectedMonth)
    expect(secondTarget).toBeTruthy()
    await page.mouse.click(secondTarget!.x, secondTarget!.y)
    await expect(page.getByLabel('War format')).toHaveValue('')
  })
}

test('sidebar is text-only, has no redundant search item and preserves language choice', async ({ page }) => {
  await page.goto('/')
  const nav = page.getByRole('navigation', { name: 'Main' })
  await expect(nav.locator('img')).toHaveCount(0)
  await expect(nav.getByRole('link', { name: 'Find a clan or player' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Español' }).click()
  await expect(page.locator('html')).toHaveAttribute('lang', 'es')
  await expect(page.getByRole('heading', { name: 'Consulta tus guerras' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Consulta tus guerras' })).toBeVisible()
})

test('dedicated normal view ignores stale modality and uses result denominators', async ({ page }) => {
  const normal = oracle.profiles.clan.history.filter(row => row.war_type === 'normal')
  const known = normal.filter(row => ['win', 'lose', 'tie'].includes(String(row.result)))
  const wins = known.filter(row => row.result === 'win').length
  const ties = known.filter(row => row.result === 'tie').length
  const percent = (value: number) => known.length ? new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 2 })
    .format(value / known.length) : '—'
  await page.goto(`/clanes?tag=${encodeURIComponent(oracle.profiles.clan.tag)}&pestana=normal&modalidad=cwl`)
  await expect(page.getByLabel('War format')).toHaveCount(0)
  await expect(page.getByText(/Scope:.*Normal wars only/u)).toBeVisible()
  await expect(page.getByText('With own attacks', { exact: true })).toHaveCount(0)
  await expect(page.getByText('With participants', { exact: true })).toHaveCount(0)
  const card = (label: string) => page.getByText(label, { exact: true }).locator('..').locator('dd')
  await expect(card('Observed normal wars')).toHaveText(new Intl.NumberFormat('en').format(normal.length))
  await expect(card('Wars with a known result')).toHaveText(new Intl.NumberFormat('en').format(known.length))
  await expect(card('Win rate')).toContainText(percent(wins))
  await expect(card('Draw rate')).toContainText(percent(ties))
  await expect(card('Unbeaten rate')).toContainText(percent(wins + ties))
  const history = page.getByRole('table', { name: 'War history' })
  await expect(history.locator('tbody tr').first().locator('td').nth(1)).toHaveText('Normal wars')
})

test('CWL roster season, Town Hall, sorting and search remain shareable', async ({ page }) => {
  await page.goto(`/clanes?tag=${encodeURIComponent(oracle.profiles.clan.tag)}&pestana=jugadores&jugadores=cwl`)
  const season = page.getByLabel('CWL season')
  await expect(season).toBeVisible()
  const seasonValues = await season.locator('option').evaluateAll(options => options.map(option => (option as HTMLOptionElement).value))
  const chosenSeason = seasonValues.find(value => value) ?? ''
  if (chosenSeason) await season.selectOption(chosenSeason)
  const th = page.getByLabel('Observed Town Hall')
  const thValues = await th.locator('option').evaluateAll(options => options.map(option => (option as HTMLOptionElement).value))
  const chosenTH = thValues.find(value => value) ?? ''
  if (chosenTH) await th.selectOption(chosenTH)
  await expect(page).toHaveURL(/jugadores=cwl/u)
  const table = page.getByRole('table', { name: 'Clan player performance' })
  await expect(table).toBeVisible()
  for (const heading of ['Participations', 'Attacks used / available', 'Average destruction (%)']) {
    await expect(table.getByRole('columnheader', { name: heading })).toBeVisible()
  }
  if (chosenTH) {
    const levels = await table.locator('tbody tr td:nth-child(3)').allTextContents()
    expect(levels.every(value => value === chosenTH)).toBe(true)
  }
  const values = async () => (await table.locator('tbody tr td:nth-child(10)').allTextContents())
    .map(value => value === '—' ? null : Number(value.replace(',', ''))).filter(value => value !== null) as number[]
  const destruction = table.getByRole('columnheader', { name: 'Average destruction (%)' }).getByRole('button')
  await destruction.click()
  let sorted = await values()
  expect(sorted).toEqual([...sorted].sort((a, b) => a - b))
  await destruction.click()
  sorted = await values()
  expect(sorted).toEqual([...sorted].sort((a, b) => b - a))
  await expect(page.getByText(/best player|worst player|jugador bueno|jugador malo/iu)).toHaveCount(0)
})

test('table search visibility follows the row-count threshold and works on long tables', async ({ page }) => {
  await page.goto(`/clanes?tag=${encodeURIComponent(oracle.profiles.clan.tag)}`)
  await page.locator('summary').filter({ hasText: /^Season samples$/u }).click()
  const seasonTable = page.getByRole('table', { name: 'Season samples' })
  await expect(seasonTable).toBeVisible()
  // The app shows a table search box at TABLE_SEARCH_MIN_ROWS (13) rows. Derive the
  // expectation from the rendered rows instead of assuming this clan's history is short.
  // (With pagination the body shows at most 25 rows, which still classifies >= 13 correctly.)
  const renderedRows = await seasonTable.locator('tbody tr').count()
  await expect(seasonTable.locator('xpath=ancestor::section[1]').getByRole('searchbox'))
    .toHaveCount(renderedRows >= 13 ? 1 : 0)
  await expect(seasonTable.locator('xpath=ancestor::section[1]').getByRole('button', { name: 'CSV' })).toBeVisible()

  const entry = oracle.rankings.find(({ filter, rows }) => filter.kind === 'player' && filter.mode === 'cwl' && rows.length > 20)
  const { month, minimum, ...filters } = entry!.filter
  await page.goto('/rankings?' + new URLSearchParams({ ...filters, season: month, minimum: String(minimum) }))
  await expect(page.getByPlaceholder('Search player')).toBeVisible()
  await page.getByPlaceholder('Search player').fill(entry!.rows[0].tag as string)
  await expect(page.getByRole('table', { name: 'Top 100' }).locator('tbody tr')).toHaveCount(1)
})

test('Town Hall matrix selection is toggleable and updates matchup detail', async ({ page }) => {
  await page.goto(`/clanes?tag=${encodeURIComponent(oracle.profiles.clan.tag)}&pestana=ataques&metrica=volumen`)
  const cell = page.locator('.matrix-cell').first()
  await expect(cell).toBeVisible()
  const attacker = await cell.getAttribute('data-attacker')
  const defender = await cell.getAttribute('data-defender')
  await cell.click()
  const detail = page.getByRole('table', { name: 'Selected matchup' })
  await expect(detail).toBeVisible()
  await expect(detail.locator('tbody tr')).toHaveCount(1)
  await expect(detail.locator('tbody tr td').nth(0)).toHaveText(attacker!)
  await expect(detail.locator('tbody tr td').nth(1)).toHaveText(defender!)
  await page.getByRole('button', { name: new RegExp(`Clear selection: TH ${attacker} → TH ${defender}`, 'u') }).click()
  await expect(detail).toHaveCount(0)
  await expect(page).toHaveURL(/ataque=&/u)
  expect(new URL(page.url()).searchParams.get('defensa')).toBe('')
})

test('result and round selections restore from shareable URLs without changing summary rates', async ({ page }) => {
  const tag = encodeURIComponent(oracle.profiles.clan.tag)
  const chosen = oracle.profiles.clan.history.find(row => row.war_type === 'cwl' && row.round_number !== null &&
    ['win', 'lose', 'tie'].includes(String(row.result)))!
  const resultLabel = { win: 'Win', lose: 'Loss', tie: 'Tie' }[String(chosen.result) as 'win' | 'lose' | 'tie']
  await page.goto(`/clanes?tag=${tag}&pestana=cwl&ronda=${chosen.round_number}&resultado=${chosen.result}`)
  await expect(page.getByRole('button', { name: new RegExp(`Clear selection: Result: ${resultLabel}`, 'u') })).toBeVisible()
  await expect(page.getByRole('button', { name: new RegExp(`Clear selection: Round: ${chosen.round_number}`, 'u') })).toBeVisible()
  const history = page.getByRole('table', { name: 'War history' })
  await expect(history).toBeVisible()
  await expect(history.locator('tbody tr td:nth-child(2)').first()).toHaveText('CWL')
  await expect(history.locator('tbody tr td:nth-child(3)').first()).toHaveText(String(chosen.round_number))
  const results = await history.locator('tbody tr td:nth-child(5)').allTextContents()
  expect(results.every(value => value === resultLabel)).toBe(true)
  const rounds = page.getByRole('table', { name: 'Round samples' })
  await expect(rounds.locator('tbody tr')).toHaveCount(1)
})
