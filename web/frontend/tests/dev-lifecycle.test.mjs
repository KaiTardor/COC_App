import assert from 'node:assert/strict'
import test from 'node:test'
import { chromium } from 'playwright'
import { openRankings, waitForPublishedSnapshot } from './dev-lifecycle-actions.mjs'

test('the rollout observer uses Main navigation even when Home also links to Rankings', async () => {
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage()
    await page.setContent(`
      <nav aria-label="Main"><a href="#main-rankings">Rankings</a></nav>
      <main>
        <a href="#shortcut-rankings">Rankings</a>
        <section aria-label="Filters"><label>Minimum attacks<input type="number" /></label></section>
      </main>`)
    assert.equal(await page.getByRole('link', { name: 'Rankings', exact: true }).count(), 2)
    await openRankings(page)
    assert.match(page.url(), /#main-rankings$/u)
  } finally {
    await browser.close()
  }
})

test('the observer keeps waiting when an asynchronous request still returns the previous snapshot', async () => {
  let requests = 0
  const page = { request: { get: async () => ({
    ok: () => true,
    json: async () => ({ snapshot_id: ++requests < 3 ? 'previous' : 'next' }),
  }) } }
  await waitForPublishedSnapshot(page, 'next', { intervals: [1], timeout: 1000 })
  assert.equal(requests, 3)
})
