import { mkdir } from 'node:fs/promises'
import { join } from 'node:path'
import { chromium } from 'playwright'

const [origin, output] = process.argv.slice(2)
await mkdir(output, { recursive: true })
const browser = await chromium.launch({ executablePath: process.env.CLAN_CHROMIUM || undefined })
const clan = process.env.CLAN_REFERENCE_CLAN ?? '#22QCLJQYV'
const routes = {
  clan: `/clanes?tag=${encodeURIComponent(clan)}&pestana=resumen&lang=es`,
  normal: `/clanes?tag=${encodeURIComponent(clan)}&pestana=normal&lang=es`,
  players: `/clanes?tag=${encodeURIComponent(clan)}&pestana=jugadores&jugadores=cwl&lang=es`,
  coverage: '/estadisticas?lang=es',
  leagues: '/cwl?pestana=divisiones&lang=es',
}
for (const [mode, viewport] of Object.entries({ desktop: { width: 1440, height: 900 }, mobile: { width: 390, height: 844 } })) {
  const page = await browser.newPage({ viewport, isMobile: mode === 'mobile' })
  for (const [section, route] of Object.entries(routes)) {
    await page.goto(new URL(route, origin).href, { waitUntil: 'domcontentloaded', timeout: 45_000 })
    await page.getByRole('heading', { level: 1 }).waitFor()
    if (section === 'coverage') await page.locator('figure svg').first().waitFor()
    if (section === 'leagues') await page.getByRole('table', { name: 'Rendimiento por ronda de CWL' }).waitFor()
    if (section === 'players') await page.getByRole('table', { name: 'Rendimiento de los jugadores' }).waitFor()
    if (section === 'clan') await page.locator('figure svg').first().waitFor()
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({ path: join(output, `${mode}-${section}.png`), animations: 'disabled' })
  }
  await page.close()
}
await browser.close()
