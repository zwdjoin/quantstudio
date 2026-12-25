import assert from 'node:assert/strict';
import { createApiStrategyService } from '../src/services/strategy.ts';
const version = 'a'.repeat(32);
const definition = { version, instrumentId: 'INS_SYN_00001', start: '2024-01-02', end: '2024-01-08', asOf: '2025-01-01T00:00:00Z', formula: 'MA(C,2)', initialCash: '1000', quantity: 10, commissionPerFill: '1' };
let sent;
const service = createApiStrategyService({ fetchImpl: async (url, init) => {
  sent = { url, init, body: JSON.parse(init.body) };
  const d = sent.body.definition;
  return Response.json({ id: 'run', name: 'test', status: 'COMPLETED', definition: d, result: { version, instrument_id: d.instrument_id, as_of: '2025-01-01T00:00:00.000000+00:00', formula: d.formula, price_view: 'raw', synthetic: true, source: 'synthetic-m11', license: 'project-test-only', quality_status: 'VALIDATED_SYNTHETIC', coverage: 'VERSIONED_SYNTHETIC_DATASET_ONLY' } });
} });
assert.equal((await service.run('test', definition)).id, 'run');
assert.equal(sent.body.definition.commission_per_fill, '1');
assert.equal(sent.init.credentials, 'include');
await assert.rejects(createApiStrategyService({ fetchImpl: async () => Response.json({ code: 'AUTH_REQUIRED' }, { status: 401 }) }).run('test', definition), /AUTH_REQUIRED/);
await assert.rejects(createApiStrategyService({ fetchImpl: async () => Response.json({ id: 'bad', result: { synthetic: false }, definition: {} }) }).get('bad'), /来源/);
console.log('StrategyService contract, normalized PIT, request mapping and failure isolation: PASS');
