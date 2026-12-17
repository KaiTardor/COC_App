// Open a browser before a separately approved DEV rollout and observe it through the switch.
import assert from 'node:assert/strict'
import { writeFile } from 'node:fs/promises'
import { chromium } from 'playwright'

const [origin, previous, next, readyFile] = process.argv.slice(2)
const snapshot = /^\d{8}T\d{6}Z-[a-f0-9]{8}$/u
assert.equal(origin, 'https://clanreport-web-dev.clanreport.workers.dev')
assert(snapshot.test(previous) && snapshot.test(next) && next > previous)

const browser = await chromium.launch({ executablePath: process.env.CLAN_CHROMIUM || undefined })
try {
  const page = await browser.newPage()
  await page.addInitScript(() => localStorage.setItem('clanreport.locale', 'en'))
  const pointer = async () => (await page.request.get(`${origin}/current.json`)).json()
  assert.equal((await pointer()).snapshot_id, previous)
  const oldManifest = await (await page.request.get(`${origin}/versions/${previous}.json`)).json()
  const errors = []
  page.on('response', response => {
    const url = new URL(response.url())
    if (url.origin === origin && response.status() >= 400 && /^\/(assets|versions|blobs)\//u.test(url.pathname)) {
      errors.push(`${response.status()} ${url.pathname}`)
    }
  })
  await page.goto(origin)
  await page.getByTestId('snapshot').waitFor()
  assert((await page.getByTestId('snapshot').textContent()).includes(previous))
  if (readyFile) await writeFile(readyFile, previous)
  console.log(`Browser pinned to ${previous}; waiting for the approved rollout of ${next}`)
  await page.waitForFunction(async id => {
    const response = await fetch('/current.json', { cache: 'no-store' })
    return response.ok && (await response.json()).snapshot_id === id
  }, next, { polling: 3000, timeout: 15 * 60 * 1000 })
  await page.getByRole('link', { name: 'Rankings', exact: true }).click()
  await page.getByLabel('Minimum').waitFor()
  assert((await page.getByTestId('snapshot').textContent()).includes(previous))
  assert((await page.request.get(`${origin}/blobs/${oldManifest.ranking.scopes}.json`)).ok())
  await page.getByRole('button', { name: 'Check for updates' }).click()
  await page.getByTestId('snapshot').filter({ hasText: next }).waitFor()
  assert.deepEqual(errors, [])
  console.log(`Retained tab survived the rollout and switched from ${previous} to ${next}`)
} finally {
  await browser.close()
}
