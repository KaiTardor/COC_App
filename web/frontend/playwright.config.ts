import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  testMatch: '**/*.spec.ts',
  workers: 1,
  timeout: 45_000,
  use: {
    baseURL: process.env.CLAN_LAB_URL || 'http://127.0.0.1:4173',
    launchOptions: {
      executablePath: process.env.CLAN_CHROMIUM || undefined,
      args: process.env.CLAN_HTTP1 === '1' ? ['--disable-http2', '--disable-quic'] : [],
    },
  },
})
