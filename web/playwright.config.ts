import { defineConfig } from '@playwright/test';

const port = Number(process.env.BEARINGSENSE_PORT ?? 8391);
const command = process.env.BEARINGSENSE_COMMAND ?? 'uv run --no-sync bearingsense serve';

export default defineConfig({
  testDir: 'e2e',
  outputDir: 'test-results',
  fullyParallel: true,
  workers: 4,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    channel: process.env.PLAYWRIGHT_CHANNEL,
    trace: 'retain-on-failure',
  },
  webServer: {
    command: `${command} --port ${port}`,
    cwd: '..',
    url: `http://127.0.0.1:${port}/api/health`,
    timeout: 60_000,
  },
});
