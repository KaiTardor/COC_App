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
    public_views: {
      'clan-tracking': [bucket({ [clan]: { status: 'ACTIVE' } }), 1],
      'clan-recovery': [bucket({ [clan]: { status: 'pending', months_from: '2026-09', months_to: '2026-11' } }), 1],
    },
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

test('clan tracking is a compact profile action with recovery details behind Info', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`${url('clan', clan)}?lang=es`)
  const actions = page.locator('.profile-hero .profile-actions')
  const status = actions.getByRole('group', { name: 'Estado de seguimiento' })
  await expect(status.getByText('En seguimiento', { exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Seguimiento y recuperación' })).toHaveCount(0)
  await expect(page.getByText('En cola de recuperación', { exact: false })).not.toBeVisible()
  await status.getByRole('button', { name: 'Sobre el seguimiento y la recuperación' }).click()
  await expect(status.getByRole('tooltip')).toContainText('En cola de recuperación')
  await expect(status.getByRole('tooltip')).toContainText('2026-09 → 2026-11')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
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
  const trigger = footer.getByRole('button', { name: 'Request tracking', exact: true })
  const actions = footer.getByRole('button', { name: 'Check for updates' }).locator('..')
  await expect(actions.getByRole('button', { name: 'Request tracking', exact: true })).toBeVisible()
  const dialog = page.getByRole('dialog', { name: 'Request tracking' })
  await expect(dialog).toBeHidden()
  await trigger.click()
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('Clan tag').fill(clan)
  await dialog.getByLabel('Request type').selectOption('reactivate')
  await dialog.getByLabel('Contact (optional)').fill('private@example.test')
  await dialog.getByLabel('Comment (optional)').fill('Please review')
  const send = dialog.getByRole('button', { name: 'Send request' })
  await expect(send).toBeDisabled()
  await dialog.getByRole('button', { name: 'Test verification' }).click()
  await send.click()
  await expect(dialog.getByRole('status')).toContainText('pending approval')
  await expect(dialog.getByLabel('Contact (optional)')).toHaveValue('')
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(trigger).toBeFocused()
})
