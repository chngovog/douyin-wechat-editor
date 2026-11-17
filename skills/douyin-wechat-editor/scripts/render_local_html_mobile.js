const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const { pathToFileURL } = require('url');
const { launchPreviewBrowser, waitForLocalAssets, assetTimeout, isLocalUrl, bounded } = require('./preview_runtime');

async function main() {
  const args = process.argv.slice(2);
  const layoutOnly = args[0] === '--layout-check';
  if (layoutOnly) args.shift();
  const [input, output] = args;
  if (!input || !output) throw new Error('Usage: node render_local_html_mobile.js [--layout-check] <html> <png|json>');
  const waitTimeout = assetTimeout();
  const digest = () => crypto.createHash('sha256').update(fs.readFileSync(input)).digest('hex');
  const htmlHash = digest();
  const { browser, runtime } = await launchPreviewBrowser();
  try {
    const page = await browser.newPage({ viewport: { width: 375, height: 812 },
      deviceScaleFactor: 1, serviceWorkers: 'block' });
    await page.route('**/*', route => {
      return isLocalUrl(route.request().url()) ? route.continue() : route.abort();
    });
    await page.goto(pathToFileURL(path.resolve(input)).href, { waitUntil: 'domcontentloaded', timeout: 30000 });
    const assetWait = await waitForLocalAssets(page, waitTimeout);
    const report = await page.evaluate(() => ({
      viewport_width: window.innerWidth,
      broken_images: Array.from(document.images).filter(i => !i.complete || !i.naturalWidth).length,
      horizontal_overflow: document.documentElement.scrollWidth > window.innerWidth,
      page_height: document.documentElement.scrollHeight,
      images: Array.from(document.images, i => ({natural_width:i.naturalWidth, natural_height:i.naturalHeight,
        display_width:i.getBoundingClientRect().width, display_height:i.getBoundingClientRect().height})),
    }));
    Object.assign(report, {html_sha256:htmlHash, checked_at:new Date().toISOString(),
      asset_wait:assetWait, runtime,
      passed:assetWait.passed && !report.broken_images && !report.horizontal_overflow && digest() === htmlHash,
      scope:layoutOnly ? 'DOM layout only; no screenshot, semantic, visual or WeChat verification'
        : 'Local legacy screenshot; no semantic or WeChat verification'});
    fs.mkdirSync(path.dirname(path.resolve(output)), {recursive:true});
    if (layoutOnly) fs.writeFileSync(output, JSON.stringify(report, null, 2));
    if (!report.passed) throw new Error(`Mobile layout failed (fonts=${assetWait.fonts_state}, `
      + `images=${assetWait.images_state}, decode_failures=${assetWait.image_decode_failures}): ${JSON.stringify(report)}`);
    if (!layoutOnly) await page.screenshot({ path: path.resolve(output), fullPage: true, timeout: 30000 });
    process.stdout.write(layoutOnly ? '375px layout checked without screenshot\n' : '375px legacy preview saved\n');
  } finally {
    await bounded(browser.close(), 5000, 'Closing isolated preview browser');
  }
}
main().catch(error => { process.stderr.write(`${error.stack || error}\n`); process.exitCode = 1; });
