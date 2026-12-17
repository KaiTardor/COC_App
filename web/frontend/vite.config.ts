import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

export default defineConfig({
  publicDir: process.env.CLAN_DATA_DIR || false,
  plugins: [react(), tailwind()],
  build: { copyPublicDir: false },
})
