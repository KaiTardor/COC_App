/** Run only after the isolated old-snapshot DEV deployment is live. */
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { readFile, writeFile } from 'node:fs/promises'
import { resolve, join } from 'node:path'
import { promisify } from 'node:util'
import { chromium } from 'playwright'

const [origin, pair, rollback, output] = process.argv.slice(2)
assert(/^https:\/\/clanreport-web-dev\.[a-z0-9-]+\.workers\.dev$/u.test(origin))
const config = resolve('experiments/web_serving/cloudflare/wrangler.dev.jsonc')
const next = JSON.parse(await readFile(join(pair, 'current.json'), 'utf8')).snapshot_id
const previous = JSON.parse(await readFile(join(rollback, 'current.json'), 'utf8')).snapshot_id
assert(next > previous)
const browser = await chromium.launch({ executablePath: process.env.CLAN_CHROMIUM || undefined })
const page = await browser.newPage()
const records = {}
const exec = promisify(execFile)
const env = { ...process.env, CI: '1', WRANGLER_SEND_METRICS: 'false', WRANGLER_HIDE_BANNER: 'true' }

async function deploy(label, path) {
  const start = performance.now()
  const { stdout, stderr } = await exec('npx', ['--yes', 'wrangler@4.173.1', 'deploy', '--config', config,
    '--assets', path, '--no-autoconfig', '--message', `Phase 4 DEV: ${label}`], {
    env, timeout: 240_000, maxBuffer: 8 * 1024 * 1024,
  })
  const version = /^Current Version ID: ([a-f0-9-]+)/m.exec(stdout)?.[1]
  assert(version, `Could not identify ${label} deployment`)
  records[label] = { version, elapsed_seconds: (performance.now() - start) / 1000,
    asset_lines: stdout.split('\n').filter(line => /upload|matching files|assets directory/iu.test(line)).slice(-12) }
  await writeFile(output + `.${label}.log`, stdout + stderr)
  await writeFile(output, JSON.stringify(records, null, 2))
}

async function waitPointer(id) {
  await page.waitForFunction(async id => {
    try {
      return (await (await fetch('/current.json', { cache: 'no-store' })).json()).snapshot_id === id
    } catch {
      return false
    }
  }, id, { timeout: 45_000, polling: 1200 })
}

async function assertPinned(id) {
  await page.getByTestId('snapshot').waitFor()
  assert((await page.getByTestId('snapshot').textContent()).includes(id))
}

let updated = false
let rollbackAttempted = false
try {
  await page.goto(origin)
  await waitPointer(previous)
  await assertPinned(previous)
  const retained = JSON.parse(await readFile(join(rollback, 'versions', previous + '.json'), 'utf8'))
  await deploy('update-pair', pair)
  updated = true
  await waitPointer(next)
  await page.getByRole('link', { name: 'Rankings', exact: true }).click()
  await page.getByLabel('Minimum').waitFor()
  await assertPinned(previous)
  const oldBlob = await page.request.get(`${origin}/blobs/${retained.ranking.scopes}.json`)
  assert.equal(oldBlob.status(), 200)
  records.old_browser_survived_update = true
  await page.getByRole('button', { name: 'Check for updates' }).click()
  await assertPinned(next)
  records.explicit_refresh_changed_snapshot = true
  rollbackAttempted = true
  await deploy('rollback-pointer', rollback)
  await waitPointer(previous)
  await assertPinned(next)
  const newManifest = await page.request.get(`${origin}/versions/${next}.json`)
  assert.equal(newManifest.status(), 200)
  await page.getByRole('button', { name: 'Check for updates' }).click()
  await assertPinned(previous)
  records.rollback_retained_new_snapshot = true
} finally {
  try {
    if (updated && rollbackAttempted) {
      await deploy('restore-current', pair)
      await waitPointer(next)
      await page.reload()
      await assertPinned(next)
      records.final_snapshot = next
    }
    await writeFile(output, JSON.stringify(records, null, 2))
  } finally {
    await browser.close()
  }
}
