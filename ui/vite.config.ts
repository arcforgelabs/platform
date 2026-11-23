/// <reference types="vitest/config" />
import path from 'path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { tanstackRouter } from '@tanstack/router-plugin/vite'
import { playwright } from '@vitest/browser-playwright'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    tanstackRouter({
      target: 'react',
      autoCodeSplitting: true,
    }),
    react(),
    tailwindcss(),
  ],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  test: {
    silent: 'passed-only',
    unstubEnvs: true,
    projects: [
      {
        extends: true,
        // Found at first load in CI: Vite then reloads the page mid-run and
        // the browser test run hangs until the job times out. Listing them
        // here bundles them before the first test.
        optimizeDeps: {
          include: ['@sentry/react', 'react-dom/client'],
        },
        test: {
          name: 'ui',
          include: ['src/**/*.test.{ts,tsx}'],
          browser: {
            enabled: true,
            // CHROMIUM_PATH lets a machine with its own Chromium run the tests.
            provider: playwright(
              process.env.CHROMIUM_PATH
                ? {
                    launchOptions: {
                      executablePath: process.env.CHROMIUM_PATH,
                    },
                  }
                : {}
            ),
            instances: [{ browser: 'chromium' }],
          },
        },
      },
      {
        test: {
          name: 'worker',
          include: ['worker/**/*.test.ts'],
          environment: 'node',
        },
      },
    ],
  },
})
