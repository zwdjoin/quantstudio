import { browserExecutable } from './browser_executable.mjs';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright-core';
const cwd = new URL('../', import.meta.url).pathname;
const server = spawn('npm', ['run', 'dev', '--', '--host', '127.0.0.1', '--port', '5185', '--strictPort'], { cwd, stdio: 'ignore' });
const browser = await chromium.launch({ headless: true, executablePath: browserExecutable() });
const page = await browser.newPage();
try {
  let ready = false; for (let i = 0; i < 80; i++) { try { if ((await fetch('http://127.0.0.1:5185')).ok) { ready = true; break; } } catch {} await new Promise(r => setTimeout(r, 250)); }
  assert.ok(ready, 'Vite test server did not start'); await page.goto('http://127.0.0.1:5185');
  const result = await page.evaluate(async () => {
    const { createApiWatchlistService, createDemoWatchlistService, WatchlistConflictError } = await import('/src/services/watchlist.ts');
    const { createApiFundamentalsService, createDemoFundamentalsService, FundamentalsError } = await import('/src/services/fundamentals.ts');
    const version = 'a'.repeat(32), id1 = 'INS_SYN_00001', id2 = 'INS_SYN_00002';
    const record = (instrumentId, code) => ({ instrumentId, issuerId: 'ISS_SYN_1', exchange: 'XSHG', market: 'CN', assetType: 'equity', timezone: 'Asia/Shanghai', listedOn: '2016-01-01', delistedOn: null, status: 'LISTED', code, name: `证券${code}`, aliases: [] });
    let requestedOn = ''; const securityMaster = { search: async ({ offset = 0, limit = 1000, on }) => { requestedOn = on; return { version, records: [record(id1, '600001'), record(id2, '600002')].slice(offset, offset + limit), totalCount: 2, hasMore: false, source: 'API', synthetic: true, receivedAt: '2026-12-21T00:00:00Z' }; } };
    let prefs = { revision: 0, workspace: null }, puts = 0, conflictOnce = true, failWrites = false, queryBody;
    const fetchImpl = async (url, init = {}) => {
      if (String(url).endsWith('/api/v1/master?')) return new Response('{}');
      if (String(url).includes('/api/v1/master?')) { requestedOn = new URL(String(url)).searchParams.get('on'); return new Response(JSON.stringify({ version, rows: [], total_count: 0, has_more: false, completeness: 'COMPLETE' })); }
      if (String(url).endsWith('/api/v1/preferences')) {
        if (init.method === 'PUT') { puts++; if (failWrites) return new Response(JSON.stringify({ code: 'WRITE_FAILED' }), { status: 503 }); const body = JSON.parse(init.body); if (conflictOnce) { conflictOnce = false; prefs = { revision: 1, workspace: { ...body.workspace, groups: { '我的自选': [id2, id1] } } }; return new Response(JSON.stringify({ code: 'PREFERENCE_CONFLICT' }), { status: 409 }); } if (body.expected_revision !== prefs.revision) return new Response(JSON.stringify({ code: 'PREFERENCE_CONFLICT' }), { status: 409 }); prefs = { revision: prefs.revision + 1, workspace: body.workspace }; return new Response(JSON.stringify(prefs)); }
        return new Response(JSON.stringify(prefs));
      }
      if (String(url).endsWith('/api/v1/query')) { queryBody = JSON.parse(init.body); return new Response(JSON.stringify({ version, rows: [{ instrument_id: id1, issuer_id: 'ISS_SYN_1', period_end: '2025-09-30', period_type: 'quarterly', accounting: 'CAS', statement: 'income', scope: 'consolidated', field: 'revenue', value: '123.45', currency: 'CNY', unit: 'CNY', source: 'synthetic-m11', event_time: '2025-10-30T07:00:00Z', published_at: '2025-10-30T08:00:00Z', available_at: '2025-10-30T08:05:00Z', revision: 1 }], returned_count: 1, completeness: 'COMPLETE' })); }
      return new Response('{}', { status: 404 });
    };
    const service = createApiWatchlistService({ baseUrl: 'http://contract.test', fetchImpl, securityMaster, seedWorkspace: { instrument_id: id1, start: '2025-01-01', end: '2026-12-31', as_of: '2026-12-21T00:00:00Z', price_view: 'raw', anchor: '2025-01-01', theme: 'dark', fields: ['code'], groups: { '我的自选': [id1] } } });
    let list = await service.load(); const initial = list.items.map(x => x.instrumentId).join(',');
    list = await service.add(id2); const conflictRebased = list.items.map(x => x.instrumentId).join(',');
    const afterDuplicate = await service.add(id2); const duplicateStable = afterDuplicate.items.length === 2;
    list = await service.move(id2, 0); const moved = list.items.map(x => x.instrumentId).join(',');
    list = await service.remove(id1); const removed = list.items.length === 1 && list.items[0].instrumentId === id2;
    failWrites = true; let failed = false; try { await service.add(id1); } catch (e) { failed = String(e).includes('WRITE_FAILED'); } failWrites = false; const retryRecovered = (await service.add(id1)).items.some(item => item.instrumentId === id1);
    let duplicateError = false; try { await new Promise(resolve => resolve()); await service.load(); } catch {}
    const fatalFetch = async () => new Response(JSON.stringify({ code: 'AUTH_REQUIRED' }), { status: 401 });
    let noFallback = false; try { await createApiWatchlistService({ fetchImpl: fatalFetch, securityMaster }).load(); } catch { noFallback = true; }
    const facts = createApiFundamentalsService({ baseUrl: 'http://contract.test', fetchImpl });
    const fundamental = await facts.query({ instrumentId: id1, version, asOf: '2026-12-21T00:00:00Z' });
    const empty = await createApiFundamentalsService({ fetchImpl: async () => new Response(JSON.stringify({ version, rows: [], returned_count: 0, completeness: 'COMPLETE' })) }).query({ instrumentId: id1, version, asOf: '2026-12-21T00:00:00Z' });
    let pitRejected = false; try { await createApiFundamentalsService({ fetchImpl: async () => new Response(JSON.stringify({ version, rows: [{ instrument_id: id1, issuer_id: 'ISS_SYN_1', period_end: '2025-09-30', period_type: 'quarterly', accounting: 'CAS', statement: 'income', scope: 'consolidated', field: 'revenue', value: '1', currency: 'CNY', unit: 'CNY', source: 'x', event_time: '2025-10-30T07:00:00Z', published_at: '2025-10-30T08:00:00Z', available_at: '2027-01-01T00:00:00Z', revision: 1 }], returned_count: 1, completeness: 'COMPLETE' })) }).query({ instrumentId: id1, version, asOf: '2026-12-21T00:00:00Z' }); } catch (e) { pitRejected = e.code === 'PIT_VIOLATION'; }
    let queryError = false; try { await createApiFundamentalsService({ fetchImpl: fatalFetch }).query({ instrumentId: id1, version, asOf: '2026-12-21T00:00:00Z' }); } catch { queryError = true; }
    const demo = await createDemoFundamentalsService().query({ instrumentId: 'INS_SYN_00000', version: 'DEMO-2026.12', asOf: '2026-12-21T00:00:00Z' });
    return { initial, conflictRebased, duplicateStable, moved, removed, failed, retryRecovered, noFallback, queryDataset: queryBody.dataset, queryAsOf: queryBody.as_of, queryInstrument: queryBody.instruments[0], emptyCount: empty.rows.length, fundamentalSource: fundamental.source, fundamentalCount: fundamental.rows.length, fundamentalTimes: fundamental.rows[0].publishedAt < fundamental.rows[0].availableAt && fundamental.rows[0].availableAt <= fundamental.asOf, pitRejected, queryError, demoSource: demo.source, demoSynthetic: demo.synthetic, requestedOn, puts };
  });
  assert.equal(result.initial, 'INS_SYN_00001'); assert.equal(result.conflictRebased, 'INS_SYN_00002,INS_SYN_00001'); assert.ok(result.duplicateStable); assert.equal(result.moved, 'INS_SYN_00002,INS_SYN_00001'); assert.ok(result.removed); assert.ok(result.failed); assert.ok(result.retryRecovered); assert.ok(result.noFallback); assert.equal(result.queryDataset, 'facts'); assert.equal(result.queryAsOf, '2026-12-21T00:00:00Z'); assert.equal(result.queryInstrument, 'INS_SYN_00001'); assert.equal(result.emptyCount, 0); assert.equal(result.fundamentalSource, 'API'); assert.equal(result.fundamentalCount, 1); assert.ok(result.fundamentalTimes); assert.ok(result.pitRejected); assert.ok(result.queryError); assert.equal(result.demoSource, 'SYNTHETIC / DEMO'); assert.ok(result.demoSynthetic); assert.equal(result.requestedOn, '2026-12-21'); assert.ok(result.puts >= 3);
  console.log('Watchlist/Fundamentals adapter contracts, conflict rebase, order, duplicate, error/no-fallback, and PIT checks: PASS (synthetic contract fixture; no live backend integration)');
} finally { await browser.close(); server.kill('SIGTERM'); }
