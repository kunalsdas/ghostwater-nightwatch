import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'

// Standalone preview bundle: the app plus a mocked host SDK, built to dist-preview/.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@kirocrew/app-sdk': fileURLToPath(new URL('./preview/mock-app-sdk.ts', import.meta.url)),
    },
  },
  build: { outDir: 'dist-preview', emptyOutDir: true },
})
