import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { expect, test } from './browser-test'
import { rankCandidates } from '../src/data'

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
  const bucket = (value: unknown) => keyed({ [tag]: value })
  const keyed = (entries: Record<string, unknown>) => add([add(entries)])
  const personal = [18, 30, 36, 7, 18, [['2026-03', 6], ['2026-06', 12]]]
  const attackReference = { role: 'attack', month: '2026-03', war_type: 'cwl', opponent_th: 15,
    total: 10, matched: 6, peers: 32, own_s0: 0, own_s1: 0, own_s2: 2, own_s3: 4, peer_s0: 0, peer_s1: 2, peer_s2: 1, peer_s3: 3,
    measured_total: 9, measured_matched: 5, measured_peers: 30, own_damage: 425, reference_damage: 350 }
  const ranks = Array.from({ length: 14 }, (_, i) => [i + 1, 10, i === 0 ? tag : `#PLAYER${i}`, `Player ${i + 1}`, 10, 95 - i])
  const digest = add({
    snapshot_id: snapshot, format_version: 2, published_at_utc: '2026-12-17T08:38:00Z',
    profiles: {
      'profile/clan': keyed({ '#RIVAL': ['46', 'Rival clan', null, 15, false, null], [tag]: ['42', 'DEV result fixture', null, 15, true, [10, 0, 0, 0, 0, [
        ['2026-03', 6], ['2026-05', 2], ['2026-06', 2],
      ]]] }),
      'history/clan': bucket(history.map(row => [...Array.from({ length: 8 }, (_, i) => row[i] ?? null),
        row[4] === 'March draw' ? '#RIVAL' : null])),
      'profile/player': keyed({ [tag]: ['43', 'DEV player', 16, personal], '#RIVAL': ['44', 'Known rival', 15, null],
        '#COMPARE': ['45', 'Reference player', 16, personal] }),
      'history/player': keyed({ [tag]: [], '#COMPARE': [] }),
      'history/player_attacks': bucket(Array.from({ length: 18 }, (_, i) =>
        ['2026-06', 'cwl', 16, 15, i === 0 ? 'Unresolved rival' : 'Known rival', i === 0 ? null : '#RIVAL', i % 4, i])),
    },
    history_fields: { clan: ['month', 'war_type', 'result', 'round_number', 'opponent', 'stars', 'attacks_used', 'attacks_available', 'opponent_tag'],
      player_attacks: ['month', 'war_type', 'attacker_th', 'defender_th', 'rival', 'rival_tag', 'stars', 'destruction_pct'] },
    ranking: { scopes: add([{ '2026-03-01': { cwl: [''] } }, {}]),
      selectors: keyed({ '2026-03-01/cwl//False': { '16/15': [[10, 14]] } }),
      player: { hot: add({ '2026-03-01/cwl//16/15/False/triples': add({ '5': ranks }) }) },
    },
    ranking_fields: { player: ['tag', 'player', 'ignored_sample', 'triples'] },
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
      'player-attacks': [bucket([
        { month: '2026-03', war_type: 'cwl', attacker_th: 16, defender_th: 15, stars: 3, attacks: 3, attacks_with_destruction: 3, destruction_sum: 300 },
        { month: '2026-03', war_type: 'cwl', attacker_th: 16, defender_th: 15, stars: 1, attacks: 1, attacks_with_destruction: 1, destruction_sum: 25 },
        { month: '2026-06', war_type: 'cwl', attacker_th: 16, defender_th: 15, stars: 2, attacks: 4, attacks_with_destruction: 4, destruction_sum: 260 },
      ]), 1],
      'player-defense': [keyed({ '#COMPARE': [{ month: '2026-03', war_type: 'cwl', attacker_th: 17,
        attacks: 5, scored: 5, stars_sum: 0, triples: 0, measured: 5, destruction_sum: 50 }], [tag]: [
        { month: '2026-03', war_type: 'cwl', attacker_th: 17, attacks: 4, scored: 4, stars_sum: 9, triples: 2, measured: 3, destruction_sum: 250 },
        { month: '2026-06', war_type: 'cwl', attacker_th: 17, attacks: 5, scored: 4, stars_sum: 6, triples: 0, measured: 2, destruction_sum: 110 },
      ] }), 1],
      'equivalent-attacks': [keyed({ '#COMPARE': [
        attackReference, { ...attackReference, month: '2026-06', matched: 3, measured_matched: 2 },
        { ...attackReference, role: 'defense', opponent_th: 17, total: 5, matched: 5, own_s0: 5, own_s2: 0, own_s3: 0,
          peer_s1: 0, peer_s2: 5, peer_s3: 0, own_damage: 50, reference_damage: 350 },
      ] }), 1],
      roster: [bucket([{ tag, player: 'DEV player', observed_th: 16, month: '2026-03', war_type: 'cwl', participations: 4,
        stars: 9, triples: 2, sample: 4, measured: 3, destruction_sum: 225 }]), 1],
      'league-months': [add(['2026-03', '2026-06']), 0],
      'leagues': [keyed(Object.fromEntries(['2026-03', '2026-06'].map(month => [month, {
        summary: { wars: 7, participations: 14, clans: 8 }, coverage: [{ division_name: 'Gold League I', wars: 7, groups: 1 }],
        divisions: [{ division_id: '5', division_name: 'Gold League I' }, { division_id: '4', division_name: 'Silver League I' }],
        rounds: { '': [{ round_number: 1, avg_stars: 2, triples: 0, sample: 20, used: 20, available: 30 }], '5': [] },
      }]))), 1],
      'league-analytics': [add({
        lineups: [['2026-03', '5', 'Gold League I', 16, 3, 1, 4, 2], ['2026-03', '5', 'Gold League I', 15, 1, null, null, 0],
          ['2026-03', '4', 'Silver League I', 15, 4, 6, 8, 4], ['2026-06', '5', 'Gold League I', 16, 8, 8, 12, 6]],
        attacks: [['2026-03', '5', 'Gold League I', 16, 15, 2, 1, 3, 2, 150],
          ['2026-06', '5', 'Gold League I', 16, 16, 4, 2, 8, 3, 270],
          ['2026-03', '4', 'Silver League I', 16, 15, 5, 2, 10, 4, 260]],
      }), 0],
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
  await chart.getByText('Chart data', { exact: true }).focus()
  await page.keyboard.press('Enter')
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
  const warHistory = page.getByRole('table', { name: 'Normal war history', exact: true })
  await expect(warHistory.locator('tbody tr')).toHaveCount(2)
  await expect(warHistory.getByRole('link', { name: 'March draw', exact: true })).toHaveAttribute('href', '/clan/%23RIVAL')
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
  await page.getByLabel('Partial coverage').press('Escape')
  const groups = page.getByRole('link').filter({ hasText: /Group \d/u })
  await expect(groups).toHaveCount(3)
  await expect(groups.first()).toContainText('2026-06')
  await page.getByRole('button', { name: 'Expand (2)' }).click()
  await expect(groups).toHaveCount(5)
  await page.getByRole('button', { name: 'Collapse', exact: true }).click()
  await expect(groups).toHaveCount(3)
  const season = page.getByRole('combobox', { name: 'Season', exact: true })
  await season.selectOption('2026-03')
  await expect(groups).toHaveCount(1)
  await expect(page.getByRole('button', { name: /^Expand \(/u })).toHaveCount(0)
  const winRound = page.getByRole('heading', { name: 'Win rate by round', exact: true }).locator('..')
  await winRound.getByText('Chart data', { exact: true }).focus()
  await page.keyboard.press('Enter')
  await winRound.getByRole('button', { name: /1 · Win rate by round: 100%/u }).click()
  await expect(page).toHaveURL(/ronda=1/u)
  await expect(page.getByRole('table', { name: 'CWL round performance' }).locator('tbody tr')).toHaveCount(1)
  await expect(page.getByRole('region', { name: 'Result rates' }).locator('dd')).toHaveText([/^100%/u, /^0%/u, /^100%/u])
  await page.getByRole('button', { name: 'Clear selection: Round: 1' }).click()
  await expect(page.getByRole('table', { name: 'CWL round performance' }).locator('tbody tr')).toHaveCount(2)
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
  await balance.getByText('Datos del gráfico', { exact: true }).focus()
  await page.keyboard.press('Enter')
  await balance.getByRole('button', { name: /2026-03 · Victorias: 1/u }).click()
  await expect(page).toHaveURL(/temporada=2026-03&resultado=win&modalidad=cwl/u)
  await expect(balance.locator('svg text').filter({ hasText: /^Derrotas$/u })).toBeVisible()
  await expect(balance.getByRole('button', { name: /2026-03 · Victorias: 1/u })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('table', { name: 'Historial de guerras' }).locator('tbody tr')).toHaveCount(1)
})

test('pagination, sorting and scroll are restored on Back from a known opponent', async ({ page }) => {
  await page.goto(`/player/${encodeURIComponent(tag)}?pestana=historial`)
  const attacks = page.getByRole('table', { name: 'Attack history' })
  const panel = attacks.locator('xpath=ancestor::section[1]')
  await expect(attacks.locator('tbody tr')).toHaveCount(10)
  await expect(attacks.getByRole('link', { name: 'Unresolved rival' })).toHaveCount(0)
  await panel.getByLabel('Rows per page').selectOption('5')
  await attacks.getByRole('button', { name: 'Destr. (%)' }).click()
  await panel.getByRole('button', { name: 'Next', exact: true }).click()
  await expect(panel.getByText('6–10 of 18')).toBeVisible()
  const opponent = attacks.getByRole('link', { name: 'Known rival' }).first()
  await opponent.scrollIntoViewIfNeeded()
  const originalY = await page.evaluate(() => window.scrollY)
  await opponent.click()
  await expect(page.getByRole('heading', { name: 'Known rival' })).toBeVisible()
  await page.goBack()
  await expect(panel.getByText('6–10 of 18')).toBeVisible()
  await expect(panel.getByLabel('Rows per page')).toHaveValue('5')
  await expect(attacks.getByRole('columnheader', { name: 'Destr. (%)' })).toHaveAttribute('aria-sort', 'ascending')
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeCloseTo(originalY, -1)
  await panel.getByRole('searchbox').fill('Unresolved rival')
  await expect(attacks.locator('tbody tr')).toHaveCount(1)
})

test('sidebar preference and contextual help persist without visible chart-data panels', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto(`/clan/${encodeURIComponent(tag)}`)
  const content = page.locator('#content')
  const before = (await content.boundingBox())!.width
  await page.getByRole('button', { name: 'Collapse sidebar' }).click()
  expect((await content.boundingBox())!.width).toBeGreaterThan(before)
  await page.reload()
  await expect(page.getByRole('button', { name: 'Expand sidebar' })).toBeVisible()
  const info = page.getByRole('button', { name: 'Partial coverage' })
  await info.hover()
  await expect(page.getByRole('tooltip').filter({ hasText: 'March 2026' })).toBeVisible()
  await page.getByRole('heading', { name: 'DEV result fixture' }).hover()
  await expect(page.getByRole('tooltip').filter({ hasText: 'March 2026' })).toBeHidden()
  await info.focus()
  await info.press('Enter')
  await expect(info).toHaveAttribute('aria-expanded', 'true')
  await info.press('Escape')
  await expect(info).toHaveAttribute('aria-expanded', 'false')
})

test('seasonal player and league metrics use the captured samples', async ({ page }) => {
  await page.goto(`/player/${encodeURIComponent(tag)}?pestana=ataque&lang=es`)
  const attackTrend = page.getByRole('heading', { name: 'Tasa de triples por temporada' }).locator('..')
  await attackTrend.getByText('Datos del gráfico').focus()
  await page.keyboard.press('Enter')
  await expect(attackTrend.getByRole('button', { name: /2026-03.*75.*Ataques analizados: 4/u })).toBeVisible()
  await attackTrend.getByRole('button', { name: /2026-03.*75.*Ataques analizados: 4/u }).click()
  await expect(page).toHaveURL(/temporada=2026-03/u)
  await page.getByRole('button', { name: 'Defensa', exact: true }).click()
  const defenseTrend = page.getByRole('heading', { name: 'Tasa de triples recibidos por temporada' }).locator('..')
  await defenseTrend.getByText('Datos del gráfico').focus()
  await page.keyboard.press('Enter')
  await expect(defenseTrend.getByRole('button', { name: /2026-03.*50.*Defensas analizadas: 4/u })).toBeVisible()
  await expect(defenseTrend.getByRole('button', { name: /2026-06.*0.*Defensas analizadas: 4/u })).toBeVisible()
  await page.goto('/cwl?temporada=2026-03&lang=en')
  await page.getByRole('button', { name: 'Divisions', exact: true }).click()
  const comparison = page.getByRole('table', { name: 'Offense comparison sample' })
  await expect(page.getByRole('img', { name: 'Observed Town Hall composition' })).toBeVisible()
  const composition = page.getByRole('heading', { name: 'Observed Town Hall composition' }).locator('..')
  await composition.getByText('Chart data').focus()
  await page.keyboard.press('Enter')
  await expect(composition.getByRole('button', { name: /Gold League I · TH 16: 3 \(75%\).*records: 4/u })).toBeVisible()
  const cell = page.getByRole('table', { name: 'Stars per attack', exact: true }).getByRole('button', { name: /1\.5.*Attacks analyzed: 2/u })
  await cell.click()
  await expect(page).toHaveURL(/division=5/u)
  await expect(comparison.locator('tbody tr')).toContainText('1.5')
  await page.getByLabel('Silver League I', { exact: true }).check()
  await expect(page).toHaveURL(/comparar_div=5%2C4/u)
  await expect(page.getByRole('heading', { name: 'Stars per attack · by season' }).locator('..').locator('svg text')
    .filter({ hasText: /^Silver League I$/u })).toBeVisible()
  await page.getByLabel('Offense metric').selectOption('usage')
  await expect(comparison.locator('tbody tr')).toContainText('25%')
  await expect(page.getByRole('combobox', { name: 'Defender TH' })).toHaveCount(0)
  await page.getByLabel('Offense metric').selectOption('destruction')
  await page.getByLabel('Attacker TH').selectOption('16')
  await page.getByLabel('Defender TH').selectOption('15')
  await expect(comparison.locator('tbody tr')).toContainText('75%')
})

test('full eligible cold rankings retain shared places above the display limit', () => {
  const candidates = Array.from({ length: 125 }, (_, i) => [`#${i}`, 5 + i, i >= 2 ? 10 : 90])
  const fields = ['tag', 'sample', 'triples']
  const full = rankCandidates('player', 'triples', 5, fields, candidates, Infinity)
  expect(full).toHaveLength(125)
  expect(full.slice(0, 3).map(row => row.position)).toEqual([1, 1, 3])
  expect(rankCandidates('player', 'triples', 5, fields, candidates)).toHaveLength(100)
})

test('offensive and defensive reference charts use comparable samples and seasonal gaps', async ({ page }) => {
  await page.goto('/player/%23COMPARE?pestana=comparativas&temporada=2026-03')
  const table = page.getByRole('table', { name: 'Weighted peer benchmark' })
  await expect(table.locator('tbody tr')).toContainText('+16.67 pp')
  await expect(page.getByRole('img', { name: 'Player vs reference' })).toBeVisible()
  await expect(page.getByRole('img', { name: 'Difference by opponent TH' })).toBeVisible()
  await expect(page.getByRole('img', { name: 'Star distribution vs equivalent reference' })).toBeVisible()
  const trend = page.getByRole('heading', { name: 'Seasonal comparison with reference' }).locator('..')
  await trend.getByText('Chart data').focus()
  await page.keyboard.press('Enter')
  await expect(trend.getByRole('row', { name: '2026-06 — —' })).toBeVisible()
  await page.getByLabel('Reference metric').selectOption('destruction')
  await expect(table.locator('tbody tr')).toContainText('+15 pp')
  await page.goto('/player/%23COMPARE?pestana=defensa&temporada=2026-03&referencia_defensa=destruction')
  const defense = page.getByRole('table', { name: 'Defense against equivalent players' })
  await expect(defense.locator('.outcome-win')).toHaveText('-60 pp')
  await expect(page.getByRole('img', { name: 'Defense vs reference' })).toBeVisible()
})

test('roster scatter and compact ranking filters keep profile navigation', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto(`/clan/${encodeURIComponent(tag)}?pestana=jugadores`)
  await expect(page.getByRole('img', { name: /^Offensive effectiveness and participation/u })).toBeVisible()
  await page.getByLabel('Effectiveness metric').selectOption('destruction')
  await expect(page.locator('svg text').filter({ hasText: /^Measured attacks$/u })).toBeVisible()
  await page.getByRole('table', { name: 'Clan player performance' }).getByRole('link', { name: 'DEV player' }).click()
  await expect(page).toHaveURL(/\/player\//u)
  await page.goBack()
  await expect(page.getByLabel('Effectiveness metric')).toHaveValue('destruction')
  await page.goto('/rankings')
  await expect(page.getByRole('table', { name: 'Ranking results' })).toBeVisible()
  expect((await page.getByLabel('Minimum attacks').boundingBox())!.y).toBeGreaterThan((await page.getByLabel('Season').boundingBox())!.y)
  await page.getByLabel('Result limit').selectOption('10')
  await expect(page).toHaveURL(/top=10/u)
  await expect(page.getByRole('table', { name: 'Ranking results' }).locator('tbody tr')).toHaveCount(10)
})

test.describe('touch interaction', () => {
  test.use({ hasTouch: true, isMobile: true, viewport: { width: 390, height: 844 } })
  test('coverage help opens and closes on tap', async ({ page }) => {
    await page.goto(`/clan/${encodeURIComponent(tag)}?lang=es`)
    const help = page.getByRole('button', { name: 'Cobertura parcial' })
    await help.tap()
    await expect(help).toHaveAttribute('aria-expanded', 'true')
    await expect(page.getByRole('tooltip').filter({ hasText: 'marzo de 2026' })).toBeVisible()
    await help.tap()
    await expect(help).toHaveAttribute('aria-expanded', 'false')
  })
})
