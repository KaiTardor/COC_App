import { createHash } from 'node:crypto'
import { expect, test } from './browser-test'

const clan = '#2PY'
const player = '#2PR'
const id = '20261218T000000Z-00000001'
const url = (kind: string, tag: string) => `/${kind}/${encodeURIComponent(tag)}`

test.beforeEach(async ({ page }) => {
  const blobs = new Map<string, string>()
  const hash = (body: string) => createHash('sha256').update(body).digest('hex')
  const blob = (value: unknown) => {
    const body = JSON.stringify(value)
    const address = hash(body)
    blobs.set(address, body)
    return address
  }
  const summary = [1, 0, 0, 0, 0, [['2026-10', 1], ['2026-11', 1]]]
  const bucket = (rows: object) => blob([blob(rows)])
  const manifest = JSON.stringify({
    snapshot_id: id, format_version: 2, published_at_utc: '2026-12-18T00:00:00Z',
    profiles: {
      'profile/clan': bucket({ [clan]: ['clan-id', 'Recovery clan', null, 10, true, summary] }),
      'profile/player': bucket({ [player]: ['player-id', 'Recovery player', 15, summary] }),
      'history/clan': bucket({}), 'history/player': bucket({}), 'history/player_attacks': bucket({}),
    },
    history_fields: { clan: [], player: [], player_attacks: [] },
  })
  await page.addInitScript(() => {
    new MutationObserver(() => { document.documentElement.dataset.environment = 'dev' })
      .observe(document, { childList: true, subtree: true })
  })
  await page.route('**/current.json', route => route.fulfill({
    json: { snapshot_id: id, format_version: 2, sha256: hash(manifest) },
  }))
  await page.route('**/versions/*.json', route => route.fulfill({ contentType: 'application/json', body: manifest }))
  await page.route('**/blobs/*.json', route => route.fulfill({
    contentType: 'application/json', body: blobs.get(route.request().url().split('/').pop()!.slice(0, -5)),
  }))
})

test('sidebar restores clan and player routes, tabs and seasons independently', async ({ page }) => {
  const nav = page.getByRole('navigation', { name: 'Main' })
  await page.goto(`${url('player', player)}?pestana=historial&temporada=2026-10`)
  await expect(page.getByRole('heading', { name: 'Recovery player' })).toBeVisible()
  await page.goto(`${url('clan', clan)}?pestana=normal&temporada=2026-11`)
  await expect(page.getByRole('heading', { name: 'Recovery clan' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Normal wars', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await nav.getByRole('link', { name: 'Players', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Recovery player' })).toBeVisible()
  await expect(page.getByRole('combobox', { name: 'Season', exact: true })).toHaveValue('2026-10')
  await nav.getByRole('link', { name: 'Clans', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Recovery clan' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Normal wars', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('combobox', { name: 'Season', exact: true })).toHaveValue('2026-11')
})

test('mobile footer submits a pending request after Turnstile without credentials', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.route('https://challenges.cloudflare.com/turnstile/**', route => route.fulfill({
    contentType: 'application/javascript',
    body: `window.turnstile = {render: (node, options) => {
      const button = document.createElement('button'); button.type = 'button'; button.textContent = 'Test verification';
      button.onclick = () => options.callback('fixture-token'); node.append(button); return 'fixture';
    }, reset() {}, remove() {}}`,
  }))
  const devRequest = 'https://coc-activation-dev.clanreport.workers.dev/request'
  await page.route(url => url.href === devRequest || url.pathname === '/fixture-clan-request', async route => {
    const origin = route.request().headers().origin
    const headers = origin ? {
      'access-control-allow-origin': origin,
      'access-control-allow-methods': 'POST',
      'access-control-allow-headers': 'Content-Type',
    } : undefined
    if (route.request().method() === 'OPTIONS') {
      await route.fulfill({ status: 204, headers })
      return
    }
    expect(route.request().headers().authorization).toBeUndefined()
    expect(route.request().postDataJSON()).toEqual({
      clan_tag: clan, request_type: 'reactivate', contact: 'private@example.test',
      comment: 'Please review', turnstile_token: 'fixture-token',
    })
    await route.fulfill({ status: 202, headers, json: { status: 'received' } })
  })
  await page.goto(url('clan', clan))
  const footer = page.locator('footer')
  await footer.getByText('Clan request / contact').click()
  await footer.getByLabel('Clan tag').fill(clan)
  await footer.getByLabel('Request type').selectOption('reactivate')
  await footer.getByLabel('Contact (optional)').fill('private@example.test')
  await footer.getByLabel('Comment (optional)').fill('Please review')
  const send = footer.getByRole('button', { name: 'Send request' })
  await expect(send).toBeDisabled()
  await footer.getByRole('button', { name: 'Test verification' }).click()
  await send.click()
  await expect(footer.getByRole('status')).toContainText('pending approval')
  await expect(footer.getByLabel('Contact (optional)')).toHaveValue('')
})
