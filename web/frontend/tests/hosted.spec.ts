import { expect, test } from './browser-test'

test('DEV indexing headers, navigational 404s and history navigation', async ({ page, request, baseURL }) => {
  test.skip(!baseURL?.includes('.workers.dev'), 'Static routing and response headers are verified on Cloudflare')
  const home = await request.get('/')
  expect(home.status()).toBe(200)
  expect(home.headers()['x-robots-tag']).toContain('noindex')
  const robots = await request.get('/robots.txt')
  expect(await robots.text()).toContain('Disallow: /')
  for (const path of ['/blobs/' + '0'.repeat(64) + '.json', '/versions/missing.json']) {
    const unknown = await page.goto(path)
    expect(unknown?.status()).toBe(404)
    await expect(page.getByText('DEV · Experimental preview')).toHaveCount(0)
  }
  await page.goto('/')
  await expect(page.getByText('DEV · Experimental preview')).toBeVisible()
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Rankings', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Rankings' })).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('Minimum')).toBeVisible()
  await page.goBack()
  await expect(page.getByRole('textbox', { name: 'Name or tag' })).toBeVisible()
  await page.goForward()
  await expect(page.getByLabel('Minimum')).toBeVisible()
})
