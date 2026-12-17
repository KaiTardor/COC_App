import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { expect, test } from './browser-test'

const tag = '#TEST'
const snapshot = '20261217T083800Z-be982a32'
const history = [
  ['2026-03', 'normal', 'win', null, 'March winner'],
  ['2026-03', 'normal', 'tie', null, 'March draw'],
  ['2026-03', 'normal', 'tie', null, 'Second draw'],
  ['2026-03', 'normal', null, null, 'Unknown rival'],
  ['2026-05', 'normal', null, null, 'May unknown rival'],
  ['2026-06', 'normal', 'lose', null, 'June loss'],
  ['2026-03', 'cwl', 'win', 1, 'Round one rival', 24, 9, 10],
  ['2026-03', 'cwl', 'lose', 2, 'Round two rival', 19, 8, 10],
  ['2026-05', 'cwl', 'tie', 1, 'May CWL draw', 24, 9, 10],
  ['2026-06', 'cwl', 'win', 2, 'June CWL rival', 30, 10, 10],
]

test.beforeEach(async ({ page }) => {
  const responses = new Map<string, string>()
  const add = (value: unknown, path?: string) => {
    const body = JSON.stringify(value)
    const hash = createHash('sha256').update(body).digest('hex')
    responses.set(path ?? `/blobs/${hash}.json`, body)
    return hash
  }
  const bucket = (value: unknown) => add([add({ [tag]: value })])
  const digest = add({
    snapshot_id: snapshot, format_version: 2, published_at_utc: '2026-12-17T08:38:00Z',
    profiles: {
      'profile/clan': bucket(['42', 'DEV result fixture', null, 15, true, [10, 0, 0, 0, 0, [
        ['2026-03', 6], ['2026-05', 2], ['2026-06', 2],
      ]]]),
      'history/clan': bucket(history),
    },
    history_fields: { clan: ['month', 'war_type', 'result', 'round_number', 'opponent', 'stars', 'attacks_used', 'attacks_available'] },
    public_views: {
      'clan-cwl': [bucket([{ season: '2026-03', division_name: 'Gold League I', with_result: 2, win_rate: 50 }]), 1],
      'clan-groups': [bucket(['2026-03', '2026-06', '2026-04', '2026-05', '2026-06'].map((month, i) => ({
        month, group_key: String(i + 1), names: [`Group ${i + 1}`], wars: 7,
      }))), 1],
      'clan-normal': [bucket([
        { month: '2026-03', wars: 4, with_attacks: 0, with_players: 0 },
        { month: '2026-05', wars: 1, with_attacks: 0, with_players: 0 },
        { month: '2026-06', wars: 1, with_attacks: 0, with_players: 0 },
      ]), 1],
    },
  }, `/versions/${snapshot}.json`)
  add({ snapshot_id: snapshot, format_version: 2, sha256: digest }, '/current.json')
  await page.route(/\/(?:current\.json|versions\/[^/]+\.json|blobs\/[^/]+\.json)$/u, route => {
    const body = responses.get(new URL(route.request().url()).pathname)
    return route.fulfill({ status: body ? 200 : 404, contentType: 'application/json', body: body ?? '{}' })
  })
  await page.emulateMedia({ reducedMotion: 'reduce' })
})

test('normal result rates, missing observations, selection and CSV', async ({ page }) => {
  await page.goto(`/clan/${encodeURIComponent(tag)}?pestana=normal`)
  const rates = page.getByRole('region', { name: 'Result rates' })
  await expect(rates.locator('dd')).toHaveText([/^25%/u, /^50%/u, /^75%/u])
  const chart = page.getByRole('heading', { name: 'Normal war results by month' }).locator('..')
  await chart.getByText('Chart data', { exact: true }).click()
  const table = chart.getByRole('table')
  await expect(table.locator('tbody th')).toHaveText(['2026-03', '2026-04', '2026-05', '2026-06'])
  const marchDraw = table.getByRole('button', { name: '2026-03 · Draws: 2 (66.67%)' })
  await expect(table.getByRole('button', { name: '2026-03 · Losses: 0 (0%)' })).toBeVisible()
  await expect(table.getByRole('row', { name: '2026-04 — — —' })).toBeVisible()
  await expect(table.getByRole('row', { name: '2026-05 — — —' })).toBeVisible()
  await expect(chart.locator('svg text').filter({ hasText: /^Draws$/u })).toBeVisible()
  const bar = await chart.locator('svg path[fill="#c6a262"]').evaluateAll(paths => {
    const rect = paths.map(path => path.getBoundingClientRect()).find(rect => rect.height > 15 && rect.width > 5)
    return rect && { x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 }
  })
  expect(bar).toBeTruthy()
  await page.mouse.move(bar!.x, bar!.y)
  await expect(chart.locator('svg text').filter({ hasText: /2 \(66\.67%\)/u })).toBeVisible()
  await page.mouse.click(bar!.x, bar!.y)
  await expect(page).toHaveURL(/temporada=2026-03&resultado=tie/u)
  await expect(marchDraw).toHaveAttribute('aria-pressed', 'true')
  await expect(rates.locator('dd')).toHaveText([/^33\.33%/u, /^66\.67%/u, /^100%/u])
  const warHistory = page.getByRole('table', { name: 'War history' })
  await expect(warHistory.locator('tbody tr')).toHaveCount(2)
  await expect(warHistory.getByRole('columnheader', { name: 'Attacks used' })).toHaveCount(0)
  await marchDraw.click()
  await expect(page.getByRole('combobox', { name: 'Season', exact: true })).toHaveValue('')
  await expect(warHistory.locator('tbody tr')).toHaveCount(6)
  await page.locator('summary').filter({ hasText: /^Monthly samples and capture$/u }).click()
  const samples = page.getByRole('table', { name: 'Monthly samples and capture' })
  await expect(samples.getByRole('columnheader', { name: 'With individual attacks' })).toHaveCount(0)
  const download = page.waitForEvent('download')
  await samples.locator('xpath=ancestor::section[1]').getByRole('button', { name: 'CSV' }).click()
  const csv = await readFile(await (await download).path(), 'utf8')
  expect(csv).toContain('"2026-03","4","3","1","2","0","33.33","66.67","100"')
  expect(csv).toContain('"2026-04","","","","","","","",""')
})

test('CWL groups, round filtering and partial coverage fit on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`/clan/${encodeURIComponent(tag)}?pestana=cwl`)
  await page.getByLabel('Partial coverage').click()
  await expect(page.getByText(/Historical collection began in March 2026/u)).toBeVisible()
  await page.getByLabel('Partial coverage').click()
  const groups = page.getByRole('link').filter({ hasText: /Group \d/u })
  await expect(groups).toHaveCount(3)
  await expect(groups.first()).toContainText('2026-06')
  await page.getByRole('button', { name: 'View 2 more groups' }).click()
  await expect(groups).toHaveCount(5)
  await page.getByRole('button', { name: 'Show fewer groups' }).click()
  await expect(groups).toHaveCount(3)
  const season = page.getByRole('combobox', { name: 'Season', exact: true })
  await season.selectOption('2026-03')
  await expect(groups).toHaveCount(1)
  await expect(page.getByRole('button', { name: /more groups/u })).toHaveCount(0)
  const winRound = page.getByRole('heading', { name: 'Win rate by round', exact: true }).locator('..')
  await winRound.getByText('Chart data', { exact: true }).click()
  await winRound.getByRole('button', { name: /1 · Win rate by round: 100%/u }).click()
  await expect(page).toHaveURL(/ronda=1/u)
  await expect(page.getByRole('table', { name: 'Round samples' }).locator('tbody tr')).toHaveCount(1)
  await expect(page.getByRole('region', { name: 'Result rates' }).locator('dd')).toHaveText([/^100%/u, /^0%/u, /^100%/u])
  await page.getByRole('button', { name: 'Clear selection: Round: 1' }).click()
  await expect(page.getByRole('table', { name: 'Round samples' }).locator('tbody tr')).toHaveCount(2)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  await page.getByRole('button', { name: 'Reset filters' }).click()
  await expect(season).toHaveValue('')
})

test('Spanish summary separates formats and preserves the chart stack while selected', async ({ page }) => {
  await page.goto(`/clan/${encodeURIComponent(tag)}?lang=es`)
  const rates = page.getByRole('region', { name: 'Tasas de resultados' })
  for (const label of ['Tasa de victorias', 'Tasa de empates', 'Tasa de imbatibilidad'])
    await expect(rates.getByText(label, { exact: true })).toBeVisible()
  await page.getByLabel('Cobertura parcial').click()
  await expect(page.getByText(/marzo de 2026/u)).toBeVisible()
  const balance = page.getByRole('heading', { name: 'Balance por temporada · CWL', exact: true }).locator('..')
  await expect(page.getByRole('heading', { name: 'Balance por temporada · Guerras normales' })).toBeVisible()
  await expect(balance.locator('svg text').filter({ hasText: /^Victorias$/u })).toBeVisible()
  await balance.getByText('Datos del gráfico', { exact: true }).click()
  await balance.getByRole('button', { name: /2026-03 · Victorias: 1/u }).click()
  await expect(page).toHaveURL(/temporada=2026-03&resultado=win&modalidad=cwl/u)
  await expect(balance.locator('svg text').filter({ hasText: /^Derrotas$/u })).toBeVisible()
  await expect(balance.getByRole('button', { name: /2026-03 · Victorias: 1/u })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('table', { name: 'Historial de guerras' }).locator('tbody tr')).toHaveCount(1)
})
