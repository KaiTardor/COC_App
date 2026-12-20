import { expect } from '@playwright/test'

export async function waitForPublishedSnapshot(page, expected, options = {}) {
  await expect.poll(async () => {
    const response = await page.request.get('/current.json', {
      headers: { 'Cache-Control': 'no-cache' }, timeout: 5000,
    })
    return response.ok() ? (await response.json()).snapshot_id : undefined
  }, { intervals: [3000], timeout: 15 * 60 * 1000, ...options }).toBe(expected)
}

export async function openRankings(page) {
  await page.getByRole('navigation', { name: 'Main', exact: true })
    .getByRole('link', { name: 'Rankings', exact: true }).click()
  await page.getByRole('region', { name: 'Filters', exact: true })
    .getByRole('spinbutton', { name: /^Minimum (attacks|wars)$/u }).waitFor()
}
