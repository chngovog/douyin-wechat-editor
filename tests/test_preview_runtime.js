'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const vm = require('node:vm');
const runtime = require('../skills/douyin-wechat-editor/scripts/preview_runtime');
const chromium = { executablePath: () => 'managed-browser' };

test('normal Node resolution loads Playwright and gives an actionable missing dependency error', () => {
  let requested;
  assert.equal(runtime.loadPlaywright(name => { requested = name; return { chromium }; }).chromium, chromium);
  assert.equal(requested, 'playwright');
  assert.throws(() => runtime.loadPlaywright(() => { throw new Error('MODULE_NOT_FOUND'); }), /npm install/);
});

test('explicit executable wins and an invalid explicit path does not silently fall back', () => {
  assert.equal(runtime.browserOptions(chromium, { BROWSER_EXE: 'chosen' }, () => true).executablePath, 'chosen');
  assert.throws(() => runtime.browserOptions(chromium, { BROWSER_EXE: 'missing' }, p => p === 'managed-browser'), /BROWSER_EXE/);
});

test('uses existing managed executable, then standard installed browser directories', () => {
  assert.equal(runtime.browserOptions(chromium, {}, p => p === 'managed-browser').browserSource, 'playwright-managed');
  const chrome = path.join('programs', 'Google', 'Chrome', 'Application', 'chrome.exe');
  assert.equal(runtime.browserOptions(chromium, { ProgramFiles: 'programs' }, p => p === chrome).executablePath, chrome);
  const edge = path.join('programs', 'Microsoft', 'Edge', 'Application', 'msedge.exe');
  assert.equal(runtime.browserOptions(chromium, { ProgramFiles: 'programs' }, p => p === edge).executablePath, edge);
});

test('PATH fallback works without machine-specific cache directories', () => {
  const name = process.platform === 'win32' ? 'chromium.exe' : 'chromium';
  const executable = path.join('portable-bin', name);
  assert.equal(runtime.browserOptions(chromium, { PATH: 'portable-bin' }, p => p === executable).executablePath, executable);
  assert.throws(() => runtime.browserOptions(chromium, {}, () => false), /BROWSER_EXE.*PATH/);
});

test('launch always uses a fresh headless browser and a bounded timeout', async () => {
  const calls = [];
  const fakeBrowser = {};
  const fakeChromium = { ...chromium, launch: async options => { calls.push(options); return fakeBrowser; } };
  const result = await runtime.launchPreviewBrowser({ load: () => ({ chromium: fakeChromium, moduleName: 'playwright' }),
    env: {}, exists: p => p === 'managed-browser' });
  assert.equal(result.browser, fakeBrowser);
  assert.equal(calls[0].headless, true);
  assert.equal(calls[0].timeout, 30000);
  assert.equal(calls[0].userDataDir, undefined);
  assert.ok(calls[0].args.includes('--mute-audio'));
});

test('only local document protocols pass the network route', () => {
  for (const url of ['file:///tmp/page.html', 'data:image/gif;base64,AA==', 'about:blank']) assert.equal(runtime.isLocalUrl(url), true);
  for (const url of ['https://example.invalid/', 'http://127.0.0.1:1234/', 'ws://localhost/', 'ftp://localhost/', 'invalid']) {
    assert.equal(runtime.isLocalUrl(url), false);
  }
});

test('asset wait configuration stays finite', () => {
  assert.equal(runtime.assetTimeout({}), 10000);
  assert.equal(runtime.assetTimeout({ ARTICLE_ASSET_TIMEOUT_MS: '50' }), 50);
  for (const value of ['0', '-1', 'Infinity', '30001', '1.5', 'NaN']) {
    assert.throws(() => runtime.assetTimeout({ ARTICLE_ASSET_TIMEOUT_MS: value }), /1 to 30000/);
  }
});

function pageWith(document) {
  return { evaluate: async (fn, argument) => vm.runInNewContext(`(${fn.toString()})`,
    { document, Promise, setTimeout, clearTimeout })(argument) };
}

test('successful fonts and image decoding complete the asset check', async () => {
  const result = await runtime.waitForLocalAssets(pageWith({ fonts: { ready: Promise.resolve() },
    images: [{ decode: () => Promise.resolve() }] }), 50);
  assert.equal(result.passed, true);
  assert.equal(result.image_decode_failures, 0);
});

test('stalled fonts and image decoding each end in a specific timeout', { timeout: 3000 }, async () => {
  const fonts = await runtime.waitForLocalAssets(pageWith({ fonts: { ready: new Promise(() => {}) }, images: [] }), 20);
  assert.equal(fonts.fonts_state, 'timeout');
  assert.equal(fonts.passed, false);
  const images = await runtime.waitForLocalAssets(pageWith({ fonts: { ready: Promise.resolve() },
    images: [{ decode: () => new Promise(() => {}) }] }), 20);
  assert.equal(images.images_state, 'timeout');
  assert.equal(images.passed, false);
});

test('decode failures are reported rather than treated as successful assets', async () => {
  const result = await runtime.waitForLocalAssets(pageWith({ fonts: { ready: Promise.resolve() },
    images: [{ decode: () => Promise.reject(new Error('invalid image')) }] }), 50);
  assert.equal(result.images_state, 'ready');
  assert.equal(result.image_decode_failures, 1);
  assert.equal(result.passed, false);
});

test('host timeout bounds a browser evaluation which never returns', { timeout: 3000 }, async () => {
  await assert.rejects(runtime.bounded(new Promise(() => {}), 20, 'test operation'), /test operation timed out/);
});
