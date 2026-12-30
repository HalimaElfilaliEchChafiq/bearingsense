import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: 'stories',
  outputDir: 'test-results',
  reporter: [['list']],
  use: { baseURL: 'http://127.0.0.1:6473', channel: process.env.PLAYWRIGHT_CHANNEL },
  webServer: {
    command: 'pnpm exec vite preview --outDir storybook-static --port 6473 --host 127.0.0.1',
    url: 'http://127.0.0.1:6473/index.json',
  },
});
