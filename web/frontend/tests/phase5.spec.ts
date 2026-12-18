import { mkdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from './browser-test'

const paths = process.env.CLAN_VIEWS_ORACLE
const data: {
  snapshot: string
  profiles: Record<'clan' | 'player', { tag: string; month?: string }>
  groups: { clan: string; month: string; id: string }[]
} = paths ? JSON.parse(readFileSync(paths, 'utf8')) : { snapshot: '', profiles: {}, groups: [] }
test.skip(!paths, 'Requires the pinned expanded-view oracle')
const screenshots = process.env.CLAN_PHASE5_SCREENSHOTS
if (screenshots) mkdirSync(screenshots, { recursive: true })

test('clan tabs, scoped historical rows, roster and matchup filters', async ({ page }) => {
  const clan = data.profiles.clan
  await page.goto(`/clanes?tag=${encodeURIComponent(clan.tag)}&pestana=ataques&metrica=volumen`)
  await expect(page.getByRole('heading', { name: 'Town Hall matchup matrix' })).toBeVisible()
  await expect(page.getByLabel('Metric')).toHaveValue('volumen')
  await page.getByLabel('Metric').selectOption('destruccion')
  await expect(page).toHaveURL(/metrica=destruccion/u)
  await page.reload()
  await expect(page.getByLabel('Metric')).toHaveValue('destruccion')
  await page.getByRole('button', { name: 'Players', exact: true }).click()
  const roster = page.getByRole('table', { name: 'Clan player performance' })
  await expect(roster).toBeVisible()
  await expect(roster.getByRole('link').first()).toHaveAttribute('href', /^\/player\//)
  await page.getByRole('button', { name: 'Normal wars', exact: true }).click()
  await expect(page.getByText('Observed normal wars', { exact: true }).locator('..').locator('dd')).toHaveText(/^[1-9]/u)
  await page.getByRole('button', { name: 'CWL', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'CWL division history' })).toBeVisible()
  await page.getByRole('button', { name: 'Reset filters', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'CWL division history' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Filters' })
    .getByRole('combobox', { name: 'Season', exact: true })).toHaveValue('')
})

test('player attack, defense, weighted benchmarks and individual history', async ({ page }) => {
  const player = data.profiles.player
  await page.goto(`/jugadores?tag=${encodeURIComponent(player.tag)}&pestana=ataque`)
  await expect(page.getByRole('combobox', { name: 'Attacker TH', exact: true })).toBeEnabled()
  await expect(page.getByRole('heading', { name: 'Performance by opposing Town Hall', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Defense', exact: true }).click()
  await expect(page.getByText('Attacks received', { exact: true }).first()).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Defense history', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Comparisons', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Weighted peer benchmark', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'History', exact: true }).click()
  await expect(page.getByRole('table', { name: 'Historical clans' }).getByRole('link').first()).toBeVisible()
  await expect(page.getByRole('table', { name: 'Attack history' })).toBeVisible()
})

test('league coverage, division rounds, legacy group link and unofficial label', async ({ page }) => {
  const entry = data.groups[0]
  await page.goto('/cwl')
  await expect(page.getByRole('table', { name: 'Division coverage' })).toBeVisible()
  await page.getByRole('button', { name: 'Divisions', exact: true }).click()
  await expect(page.getByRole('table', { name: 'CWL round performance' })).toBeVisible()
  await page.goto(`/clanes?tag=${encodeURIComponent(entry.clan)}&pestana=cwl&temporada=${entry.month.slice(0, 7)}&grupo=${entry.id}`)
  await expect(page).toHaveURL(new RegExp(`/cwl/grupo/${entry.id}`))
  await expect(page.getByText('Official group standings are not available in this history.')).toBeVisible()
  await expect(page.getByRole('table', { name: 'Observed group participants' }).getByRole('link').first()).toBeVisible()
})

test('coverage alias, matrix, CSV and localized methodology', async ({ page }) => {
  await page.goto('/guerras')
  await expect(page.getByRole('heading', { name: 'Data coverage' })).toBeVisible()
  await page.getByText('Performance sample detail', { exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Town Hall matchup matrix' })).toBeVisible()
  const [csv] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'CSV' }).first().click()])
  expect(csv.suggestedFilename()).toBe('clanreport.csv')
  const file = await csv.path()
  expect(readFileSync(file, 'utf8')).toMatch(/"Season","Wars"/u)
  await page.goto('/proyecto?lang=es#aviso-legal')
  await expect(page.getByRole('heading', { name: 'Aviso legal' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Política de contenido de fans de Supercell' })).toBeVisible()
  await page.goto('/')
  await expect(page.getByRole('textbox', { name: 'Nombre o tag' })).toBeVisible()
})

test('favorites and recent searches persist across fresh page navigation', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('textbox', { name: 'Name or tag' }).fill('#20YYQLCY8')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.getByRole('link', { name: /#20YYQLCY8/u }).click()
  await page.getByRole('button', { name: 'Save favorite' }).click()
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Favorites' })).toBeVisible()
  await expect(page.getByRole('button', { name: '#20YYQLCY8', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'CWL ranking preview' })).toBeVisible()
})

test('shared profile URL restores the effective selection in a fresh page', async ({ page, context }) => {
  const clan = data.profiles.clan
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.goto(`/clanes?tag=${encodeURIComponent(clan.tag)}&pestana=ataques&metrica=volumen`)
  await page.getByLabel('Metric').selectOption('estrellas')
  await page.getByRole('button', { name: 'Share this view' }).click()
  await expect(page.getByText('Link copied')).toBeVisible()
  const link = new URL(await page.evaluate(() => navigator.clipboard.readText()))
  expect(link.searchParams.get('tag')).toBe(clan.tag)
  expect(link.searchParams.get('pestana')).toBe('ataques')
  expect(link.searchParams.get('metrica')).toBe('estrellas')
  const opened = await context.newPage()
  await opened.goto(link.href)
  await expect(opened.getByLabel('Metric')).toHaveValue('estrellas')
  await opened.close()
})

for (const [mode, viewport] of [['desktop', { width: 1440, height: 900 }], ['mobile', { width: 390, height: 844 }]] as const) {
  test(`major public sections are responsive · ${mode}`, async ({ page }) => {
    await page.setViewportSize(viewport)
    const group = data.groups[0]
    // Chart alternatives also contain rows, but start collapsed by design.
    const tables: Record<string, string> = {
      cwl: 'Division coverage', group: 'Observed group participants', rankings: 'Ranking results',
    }
    for (const [section, url] of [
      ['home', '/'], ['clans', `/clan/${encodeURIComponent(data.profiles.clan.tag)}`],
      ['players', `/player/${encodeURIComponent(data.profiles.player.tag)}`],
      ['cwl', '/cwl'], ['group', `/cwl/grupo/${group.id}?temporada=${group.month.slice(0, 7)}`],
      ['rankings', '/rankings'], ['coverage', '/estadisticas'], ['project', '/proyecto'],
    ]) {
      await page.goto(url)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await expect(page.getByTestId('snapshot')).toContainText(data.snapshot)
      if (section === 'clans' || section === 'players') await expect(page.locator('figure svg').first()).toBeVisible()
      if (tables[section]) await expect(page.getByRole('table', { name: tables[section], exact: true })
        .locator('tbody tr').first()).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width)
      if (screenshots) await page.screenshot({ path: join(screenshots, `${mode}-${section}.png`), animations: 'disabled' })
    }
  })
}
