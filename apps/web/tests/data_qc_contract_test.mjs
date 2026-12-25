import assert from 'node:assert/strict';
import { createDataManagementService } from '../src/services/dataManagement.ts';
import { createApiQCService } from '../src/services/qc.ts';
const version = 'a'.repeat(32);
let requests = [];
const data = createDataManagementService({ fetchImpl: async (url, init) => {
  requests.push({ url, init });
  return Response.json({ versions: [{ version, source: 'synthetic-m11', license: 'project-test-only', quality_status: 'VALIDATED_SYNTHETIC', synthetic: true }], returned_count: 1 });
} });
assert.equal((await data.versions())[0].version, version);
assert.equal((await createApiQCService(data).inspect(version)).kind, 'version-metadata');
await assert.rejects(createApiQCService(data).inspect('missing'), /指定版本/);
const bytes = new ArrayBuffer(3);
await data.upload('preview', bytes, '2025-01-01T00:00:00Z');
assert.equal(requests.at(-1).init.body, bytes);
assert.equal(requests.at(-1).init.headers['X-As-Of'], '2025-01-01T00:00:00Z');
await assert.rejects(createDataManagementService({ fetchImpl: async () => Response.json({}, { status: 401 }) }).versions(), /401/);
await assert.rejects(createDataManagementService({ fetchImpl: async () => Response.json({ versions: [{ version, synthetic: false }], returned_count: 1 }) }).versions(), /来源/);
console.log('Data management and QC metadata contracts, version isolation and failures: PASS');
