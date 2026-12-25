import { existsSync } from 'node:fs';
import { chromium } from 'playwright-core';

/** Prefer an explicitly configured browser, then an installed desktop Chrome. */
export function browserExecutable() {
  return process.env.CHROMIUM_EXECUTABLE ||
    ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/chromium']
      .find(path => existsSync(path)) || chromium.executablePath();
}
