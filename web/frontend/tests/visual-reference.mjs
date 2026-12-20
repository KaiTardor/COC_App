import { mkdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { chromium } from 'playwright'

const [origin, output] = process.argv.slice(2)
const render = origin === 'https://clanreport.onrender.com'
if (!render && origin !== 'https://clanreport-web-dev.clanreport.workers.dev') {
  throw new Error('Expected the read-only Render reference or the isolated Cloudflare DEV URL')
}
const browser = await chromium.launch({ executablePath: process.env.CLAN_CHROMIUM || undefined })
await mkdir(output, { recursive: true })
const clan = process.env.CLAN_REFERENCE_CLAN ?? '#22QCLJQYV'
const player = process.env.CLAN_REFERENCE_PLAYER ?? '#20YYQLCY8'
const routes = {
  home: '/', clans: '/clanes', clan: `/clanes?tag=${encodeURIComponent(clan)}&pestana=resumen`,
  players: '/jugadores', player: `/jugadores?tag=${encodeURIComponent(player)}&pestana=resumen`,
  cwl: '/cwl?temporada=2026-11', group: `/clanes?tag=${encodeURIComponent(clan)}&pestana=cwl&temporada=2026-11&grupo=14046662847541241156`,
  rankings: '/rankings?pestana=cwl&temporada=2026-11&tipo=jugadores',
  coverage: '/estadisticas', project: '/proyecto',
}
const sections = process.env.CLAN_VISUAL_SECTIONS?.split(',') ?? Object.keys(routes)
const modes = process.env.CLAN_VISUAL_MODES?.split(',') ?? ['desktop', 'mobile']
const results = []
try {
  for (const [mode, viewport] of Object.entries({ desktop: { width: 1440, height: 900 }, mobile: { width: 390, height: 844 } })) {
    if (!modes.includes(mode)) continue
    const page = await browser.newPage({ viewport, isMobile: mode === 'mobile', deviceScaleFactor: 1 })
    for (const [section, route] of Object.entries(routes)) {
      if (!sections.includes(section)) continue
      try {
        const url = new URL(route, origin)
        url.searchParams.set('lang', 'es')
        let response = await page.goto(url.href, { waitUntil: 'domcontentloaded', timeout: 45_000 })
        for (let attempt = 1; render && response.status() >= 500 && attempt <= 2; attempt += 1) {
          response = await page.reload({ waitUntil: 'domcontentloaded', timeout: 45_000 })
        }
        if (response.status() !== 200) throw new Error(`HTTP ${response.status()}`)
        const heading = page.locator(render ? '[data-testid="stMain"] h1:visible' : 'main h1:visible').first()
        await heading.waitFor({ timeout: 25_000 })
        if (section !== 'project') {
          const selector = render ? '[data-testid="stMetric"]:visible, [data-testid="stSelectbox"]:visible, input:not([readonly]):visible'
            : 'main dl:visible, main select:visible, main input:visible'
          await page.locator(selector).first().waitFor({ timeout: 12_000 })
        }
        if (section === 'group') {
          const group = render ? page.getByText('Grupo CWL', { exact: true })
            : page.getByRole('heading', { name: 'Grupo CWL observado' })
          await group.first().scrollIntoViewIfNeeded({ timeout: 12_000 })
        }
        if (render) {
          await page.getByRole('button', { name: 'Stop', exact: true }).waitFor({ state: 'hidden', timeout: 15_000 }).catch(() => {})
          if (section === 'home') {
            await page.getByRole('link', { name: 'Ver ranking completo' }).waitFor({ timeout: 10_000 }).catch(() => {})
            await page.waitForLoadState('networkidle', { timeout: 8_000 }).catch(() => {})
          }
        } else if (section === 'home') {
          await page.getByRole('heading', { name: 'En el radar · Ranking CWL' }).waitFor({ timeout: 15_000 })
        } else if (['clan', 'player'].includes(section)) {
          await page.locator('figure svg').first().waitFor({ timeout: 15_000 })
        } else if (['group', 'rankings', 'cwl'].includes(section)) {
          await page.locator('tbody tr').first().waitFor({ timeout: 15_000 })
        }
        await page.evaluate(() => document.fonts.ready)
        await page.screenshot({ path: join(output, `${mode}-${section}.png`), animations: 'disabled', timeout: 10_000 })
        results.push({ mode, section, heading: await heading.textContent(), url: page.url() })
      } catch (error) {
        results.push({ mode, section, error: String(error), url: page.url() })
      }
    }
    await page.close()
  }
} finally {
  await writeFile(join(output, 'capture.json'), JSON.stringify(results, null, 2))
  await browser.close()
}
