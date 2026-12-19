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
          include: [
            '@radix-ui/react-radio-group',
            '@sentry/react',
            'react-dom/client',
          ],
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
      {
        // The same database tests on Postgres with row-level security
        // (worker/pg/d1-on-postgres.ts, #1909).
        test: {
          name: 'worker-pg',
          include: ['worker/**/*.test.ts'],
          // These run the bundled Worker inside Miniflare (workerd).
          exclude: [
            'worker/pg/**',
            'worker/checkout.test.ts',
            'worker/credits.test.ts',
            'worker/embedded-checkout.test.ts',
          ],
          environment: 'node',
          setupFiles: ['worker/pg/d1-on-postgres.ts'],
        },
      },
    ],
  },
})
