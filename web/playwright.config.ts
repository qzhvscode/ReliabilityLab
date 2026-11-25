import { defineConfig } from '@playwright/test';

// 使用系统自带浏览器，不下载：Windows 用 Edge，CI（ubuntu）用预装的 Chrome
const channel = process.platform === 'win32' ? 'msedge' : 'chrome';

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  timeout: 180_000,
  expect: { timeout: 20_000 },
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: { baseURL: 'http://localhost:5173', channel, trace: 'retain-on-failure', locale: 'zh-CN' },
  webServer: [
    {
      command: `${process.env.RLAB_PYTHON ?? 'python'} ../scripts/e2e_server.py`,
      url: 'http://127.0.0.1:8000/health',
      timeout: 120_000,
      reuseExistingServer: false,
    },
    { command: 'npm run dev', url: 'http://localhost:5173', timeout: 60_000, reuseExistingServer: false },
  ],
});
