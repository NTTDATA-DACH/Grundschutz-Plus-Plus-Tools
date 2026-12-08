/*
 * Offline regression tests for the pinned ITGS bridge in both browser tools.
 * Execute the production functions with network/UI boundaries stubbed; no model calls.
 */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import vm from 'node:vm';
import { test } from 'node:test';

const ssp = fs.readFileSync(new URL('../ssp_generator.html', import.meta.url), 'utf8');
const mst = fs.readFileSync(new URL('../../one-page-apps/mindeststandard-oscal.html', import.meta.url), 'utf8');
const digest = bytes => createHash('sha256').update(Buffer.from(bytes)).digest('hex');
const uuid = '67c185f2-ebfd-49cc-a910-9a6dd0901578';
const codeBetween = (source, start, end) => {
  const first = source.indexOf(start), last = source.indexOf(end, first);
  assert.ok(first >= 0 && last > first, `Missing production code: ${start}`);
  return source.slice(first, last);
};
const fixture = prop => ({
  'mapping-collection': { mappings: [{ maps: [{
    relationship: 'subset-of',
    sources: [{ 'id-ref': 'SYS.1.1.A1-UA.2' }],
    targets: [
      { 'id-ref': 'OLD.1.1', props: [{ name: prop, value: uuid.toUpperCase() }] },
      { 'id-ref': 'VRB.1.2' },
      { 'id-ref': 'CURRENT.1.1', props: [{ name: prop, value: 'unknown-uuid' }] },
    ],
  }] }] },
});
const response = doc => {
  const bytes = Buffer.from(JSON.stringify(doc));
  return { bytes, hash: digest(bytes), fetch: async () => ({ ok: true, arrayBuffer: async () => bytes }) };
};

for (const prop of ['alt-identifier', 'oscal_uuid']) {
  test(`E-004 SSP resolves ${prop} and skips dangling targets without ID fallback`, async () => {
    const net = response(fixture(prop)), logs = [];
    let requests = 0;
    const context = vm.createContext({
      fetch: async () => { requests++; return net.fetch(); },
      TextDecoder, sha256Hex: async bytes => digest(bytes),
      BSI_ITGS_MAP_URL: 'https://test.invalid/mapping', BSI_ITGS_MAP_PIN_SHA256: net.hash,
      BSI_ITGS_MAP_PIN_COMMIT: 'test',
      bpState: { altIdIndex: new Map([[uuid, 'CURRENT.1.1']]) },
      aiLog: (...args) => logs.push(args),
    });
    vm.runInContext(codeBetween(ssp, 'const ED23_ID_RE =', 'async function aiResolveEd23Coverage'), context);
    const result = await vm.runInContext('loadBsiItgsIndex()', context);
    const entries = result.index.get('SYS.1.1.A1');
    assert.equal(entries.length, 1);
    assert.equal(entries[0].id, 'CURRENT.1.1');
    assert.equal(entries[0].ua, '2');
    assert.equal(entries[0].rel, 'subset-of');
    assert.equal(result.skippedTargets, 2);
    assert.equal(logs[0][0], 'warn');
    assert.equal(await vm.runInContext('loadBsiItgsIndex()', context), result);
    assert.equal(requests, 1);
  });

  test(`E-004 Mindeststandard resolves ${prop} and reports missing UUIDs`, async () => {
    const net = response(fixture(prop)), logs = [];
    const context = vm.createContext({
      fetch: net.fetch, TextDecoder, sha256Hex: async bytes => digest(bytes),
      GSMAP_URL: 'https://test.invalid/mapping', GSMAP_SHA256: net.hash,
      $: () => ({}), refreshPills() {}, computeBridgeAll() {}, renderAll() {},
      l: Object.fromEntries(['info', 'ok', 'warn', 'debug', 'err'].map(level =>
        [level, message => logs.push([level, message])])),
      state: { gsmap: null, catalog: { byUuid: new Map([[uuid, { id: 'CURRENT.1.1' }]]) } },
    });
    vm.runInContext(codeBetween(mst, 'function propOf(', 'function modalOfControl('), context);
    vm.runInContext(codeBetween(mst, 'async function loadGsmap()', "$('btn-load-gsmap').onclick"), context);
    vm.runInContext(codeBetween(mst, 'function bridgeFor(', 'function computeBridgeAll('), context);
    await vm.runInContext('loadGsmap()', context);
    const bridge = vm.runInContext("bridgeFor({ refs: ['SYS.1.1.A1'] })", context);
    assert.equal(bridge.length, 1);
    assert.equal(bridge[0].cid, 'CURRENT.1.1');
    assert.equal(bridge[0].rel, 'subset-of');
    assert.equal(context.state.gsmap.skippedTargets, 1);
    assert.ok(logs.some(([level]) => level === 'warn'));
    assert.ok(logs.some(([level, message]) => level === 'debug' && message.includes('unknown-uuid')));
  });
}

test('E-004 SSP rejects a hash mismatch and allows a fresh retry', async () => {
  const net = response(fixture('alt-identifier'));
  let requests = 0;
  const context = vm.createContext({
    fetch: async () => { requests++; return net.fetch(); },
    TextDecoder, sha256Hex: async bytes => digest(bytes),
    BSI_ITGS_MAP_URL: 'https://test.invalid/mapping', BSI_ITGS_MAP_PIN_SHA256: 'wrong',
  });
  vm.runInContext(codeBetween(ssp, 'const ED23_ID_RE =', 'async function aiResolveEd23Coverage'), context);
  await assert.rejects(vm.runInContext('loadBsiItgsIndex()', context), /SHA-256/);
  await assert.rejects(vm.runInContext('loadBsiItgsIndex()', context), /SHA-256/);
  assert.equal(requests, 2);
});

test('Changed browser sources have valid JavaScript syntax', () => {
  new vm.Script(fs.readFileSync(new URL('../gpp-core.js', import.meta.url), 'utf8'));
  const pages = fs.readdirSync(new URL('..', import.meta.url)).filter(name => name.endsWith('.html'));
  for (const html of [...pages.map(name => new URL(`../${name}`, import.meta.url)),
    new URL('../../one-page-apps/mindeststandard-oscal.html', import.meta.url)]) {
    const source = fs.readFileSync(html, 'utf8');
    for (const script of source.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
      if (/\bsrc=|\btype=["'](?:application\/ld\+json|importmap)/i.test(script[1])) continue;
      new vm.Script(script[2], { filename: html.pathname });
    }
  }
});
