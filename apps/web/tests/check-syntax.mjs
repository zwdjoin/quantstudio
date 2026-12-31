import { readdir } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const testDirectory = dirname(fileURLToPath(import.meta.url));
const files = (await readdir(testDirectory))
  .filter(file => file.endsWith('.mjs') && file !== 'check-syntax.mjs')
  .sort();

let failed = false;
for (const file of files) {
  const path = join(testDirectory, file);
  const result = spawnSync(process.execPath, ['--check', path], { encoding: 'utf8' });
  if (result.status !== 0) {
    failed = true;
    console.error(`Syntax check failed: ${file}`);
    if (result.stdout) console.error(result.stdout.trim());
    if (result.stderr) console.error(result.stderr.trim());
  }
}

if (failed) process.exitCode = 1;
else console.log(`Node test syntax: ${files.length} files passed`);
