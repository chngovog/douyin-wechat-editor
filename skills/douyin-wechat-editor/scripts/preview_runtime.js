'use strict';

// Isolated local HTML QA. No persistent browser profile or private runtime paths.
const fs = require('node:fs');
const path = require('node:path');

const DEFAULT_ASSET_TIMEOUT_MS = 10000;

function loadPlaywright(loader = require) {
  let api;
  try {
    api = loader('playwright');
  } catch (error) {
    throw new Error('Cannot load Playwright from the normal Node module path. '
      + 'Install this repository\'s dependencies with npm install; then retry. '
      + `Original error: ${error.message}`, { cause: error });
  }
  if (!api || !api.chromium) throw new Error('The installed Playwright module has no chromium API.');
  return { chromium: api.chromium, moduleName: 'playwright' };
}

function browserOptions(chromium, env = process.env, exists = fs.existsSync) {
  if (env.BROWSER_EXE) {
    if (!exists(env.BROWSER_EXE)) {
      throw new Error(`BROWSER_EXE does not exist: ${env.BROWSER_EXE}. Set it to a Chromium browser executable.`);
    }
    return { executablePath: env.BROWSER_EXE, browserSource: 'BROWSER_EXE' };
  }
  const managed = chromium.executablePath();
  if (managed && exists(managed)) {
    return { executablePath: managed, browserSource: 'playwright-managed' };
  }
  const roots = [env.ProgramW6432, env.ProgramFiles, env['ProgramFiles(x86)'], env.LOCALAPPDATA].filter(Boolean);
  const installed = [];
  for (const relative of [['Google', 'Chrome', 'Application', 'chrome.exe'],
    ['Microsoft', 'Edge', 'Application', 'msedge.exe']]) {
    for (const root of new Set(roots)) installed.push(path.join(root, ...relative));
  }
  if (process.platform === 'darwin') {
    installed.push('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
      '/Applications/Chromium.app/Contents/MacOS/Chromium');
  }
  for (const executablePath of installed) {
    if (exists(executablePath)) return { executablePath, browserSource: 'installed-browser-headless' };
  }
  const names = process.platform === 'win32'
    ? ['chrome.exe', 'msedge.exe', 'chromium.exe']
    : ['chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable', 'microsoft-edge'];
  for (const directory of (env.PATH || env.Path || '').split(path.delimiter).filter(Boolean)) {
    for (const name of names) {
      const executablePath = path.join(directory.replace(/^"|"$/g, ''), name);
      if (exists(executablePath)) return { executablePath, browserSource: 'PATH-headless' };
    }
  }
  throw new Error('Playwright loaded, but no Chromium browser executable was found. '
    + 'Set BROWSER_EXE to an installed Chrome/Edge/Chromium executable, make one available on PATH, '
    + 'or install Playwright Chromium with npx playwright install chromium.');
}

function bounded(promise, timeoutMs, label) {
  let timer;
  return Promise.race([
    promise,
    new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(`${label} timed out after ${timeoutMs} ms.`)), timeoutMs);
    }),
  ]).finally(() => clearTimeout(timer));
}

function assetTimeout(env = process.env) {
  const value = env.ARTICLE_ASSET_TIMEOUT_MS;
  if (value === undefined || value === '') return DEFAULT_ASSET_TIMEOUT_MS;
  const timeout = Number(value);
  if (!Number.isInteger(timeout) || timeout < 1 || timeout > 30000) {
    throw new Error('ARTICLE_ASSET_TIMEOUT_MS must be an integer from 1 to 30000.');
  }
  return timeout;
}

function isLocalUrl(url) {
  try { return ['file:', 'data:', 'about:'].includes(new URL(url).protocol); }
  catch (_) { return false; }
}

async function launchPreviewBrowser({ load = loadPlaywright, env = process.env, exists = fs.existsSync } = {}) {
  const { chromium, moduleName } = load();
  const selection = browserOptions(chromium, env, exists);
  try {
    const browser = await bounded(chromium.launch({
      headless: true, executablePath: selection.executablePath, timeout: 30000,
      args: ['--disable-gpu', '--mute-audio'],
    }), 31000, 'Launching isolated preview browser');
    return { browser, runtime: { moduleName, ...selection } };
  } catch (error) {
    throw new Error(`Cannot launch isolated headless browser (${selection.browserSource}): ${error.message}. `
      + 'Check BROWSER_EXE and the browser\'s system dependencies.', { cause: error });
  }
}

async function waitForLocalAssets(page, timeoutMs = DEFAULT_ASSET_TIMEOUT_MS) {
  return bounded(page.evaluate(async ({ timeoutMs }) => {
    async function settle(promise) {
      let timer;
      try {
        return await Promise.race([
          Promise.resolve(promise).then(value => ({ state: 'ready', value }),
            error => ({ state: 'failed', message: String(error && error.message || error) })),
          new Promise(resolve => { timer = setTimeout(() => resolve({ state: 'timeout' }), timeoutMs); }),
        ]);
      } finally { clearTimeout(timer); }
    }
    const images = Array.from(document.images);
    const [fonts, decoded] = await Promise.all([
      settle(document.fonts ? document.fonts.ready.then(() => true) : true),
      settle(Promise.allSettled(images.map(image => Promise.resolve().then(() => image.decode())))),
    ]);
    const failedImages = decoded.state === 'ready'
      ? decoded.value.filter(result => result.status === 'rejected').length : null;
    return {
      timeout_ms: timeoutMs, fonts_state: fonts.state, fonts_error: fonts.message || null,
      images_state: decoded.state, image_decode_failures: failedImages,
      passed: fonts.state === 'ready' && decoded.state === 'ready' && failedImages === 0,
    };
  }, { timeoutMs }), timeoutMs + 1000, 'Waiting for local fonts and image decoding');
}

module.exports = { loadPlaywright, browserOptions, bounded, assetTimeout, isLocalUrl,
  launchPreviewBrowser, waitForLocalAssets };
