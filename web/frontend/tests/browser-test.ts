import { test as base, expect } from '@playwright/test'

const test = base.extend({
  page: async ({ page }, use) => {
    await page.addInitScript(() => {
      if (!localStorage.getItem('clanreport.locale')) localStorage.setItem('clanreport.locale', 'en')
    })
    await use(page)
  },
})

export { expect, test }
