// Capture the fixed public samples. Run explicitly; there are no CMS reads or credentials here.
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium, devices } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const rows = require('../data/visual-review.json');
const origins = { wix: 'https://www.fevercoach.us', main: 'https://fevercoach-website.vercel.app' };

async function capture(page, sample, site, filename) {
  const response = await page.goto(origins[site] + sample.path, { waitUntil: 'domcontentloaded', timeout: 50000 });
  if (response?.status() !== 200) throw Error('Page unavailable: ' + sample.path);
  const home = sample.section.startsWith('home');
  await page.locator(home ? 'h1' : 'article h1').first().waitFor({state: 'attached'});
  await page.evaluate(() => document.fonts.ready);
  if (!home) {
    const article = page.locator(site === 'wix' ? '[data-hook="post-description"]' : '.article-body').first();
    const media = article.locator(sample.section.startsWith('video') ? '[data-hook*=video],iframe,video' : 'img').first();
    await media.evaluate(node => node.scrollIntoView({block: 'center'}));
    if (await media.evaluate(node => node.tagName === 'IMG')) await media.evaluate(node => node.decode());
  }
  await page.screenshot({path: filename + '.jpg', quality: 83, timeout: 18000});
  if (sample.section === 'home-en') {
    await page.locator('footer, [id="SITE_FOOTER"]').last().evaluate(node => node.scrollIntoView({block: 'start'}));
    await page.screenshot({path: filename + '-footer.jpg', quality: 83, timeout: 18000});
  }
  return new Date().toISOString();
}

async function main() {
  if (!process.argv[2]) throw Error('Supply a new capture directory outside Git.');
  const out = path.resolve(process.argv[2]);
  await fs.mkdir(out); // Preserve earlier captures.
  const options = process.env.BROWSER_PATH ? { executablePath: process.env.BROWSER_PATH } : {};
  const browser = await chromium.launch(options);
  const stamps = {};
  const viewports = {
    mobile: {...devices['Pixel 7'], viewport: {width: 390, height: 844}, deviceScaleFactor: 1},
    desktop: {viewport: {width: 1440, height: 900}}
  };
  try {
    for (const [device, viewport] of Object.entries(viewports)) {
      const ctx = await browser.newContext({...viewport, reducedMotion: 'reduce'});
      for (const row of rows.filter(row => row.path && !['header','footer'].includes(row.section))) {
        for (const site of Object.keys(origins)) {
          const page = await ctx.newPage();
          const id = [device, row.section, site].join('-');
          try { stamps[id] = await capture(page, row, site, path.join(out, id)); }
          finally { await page.close(); }
        }
      }
      await ctx.close();
    }
    await fs.writeFile(path.join(out, 'capture-times.json'), JSON.stringify(stamps, null, 2));
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error.message); process.exitCode = 1; });
