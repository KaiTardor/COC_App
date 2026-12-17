import { chromium } from 'playwright'

const origin = 'https://clanreport-web-dev.clanreport.workers.dev'
const browser = await chromium.launch({ executablePath: process.env.CLAN_CHROMIUM || undefined })
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  await page.addInitScript(() => {
    new PerformanceObserver(list => {
      window.clanLcp = list.getEntries().at(-1)?.startTime
    }).observe({ type: 'largest-contentful-paint', buffered: true })
  })
  const failures = []
  page.on('requestfailed', request => failures.push({ path: new URL(request.url()).pathname, error: request.failure()?.errorText }))
  const attemptedAt = new Date().toISOString()
  try {
    const response = await page.goto(origin, { timeout: 20_000 })
    await page.getByText(/^(Recorded attacks|Ataques registrados)$/u).waitFor({ timeout: 15_000 })
    const metrics = await page.evaluate(async () => {
      const ready = performance.now()
      await document.fonts.ready
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
      const navigation = performance.getEntriesByType('navigation')[0]
      return { ttfb: navigation.responseStart, protocol: navigation.nextHopProtocol,
        fcp: performance.getEntriesByName('first-contentful-paint')[0]?.startTime,
        lcp: window.clanLcp, ready }
    })
    console.log(JSON.stringify({ attemptedAt, status: response.status(), edge: response.headers()['cf-ray'],
      cache: response.headers()['cf-cache-status'], snapshot: await page.getByTestId('snapshot').textContent(), ...metrics, failures }))
  } catch (error) {
    console.log(JSON.stringify({ attemptedAt, error: String(error), failures }))
    process.exitCode = 1
  }
} finally {
  await browser.close()
}
