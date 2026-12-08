// make_og_card.cjs - builds docs/og-card.png, the 1200x630 image that link
// previews (LinkedIn, Slack, iMessage) show when the page is shared.
//
// The map half is a screenshot of the page's own map, so the image can never
// show a different map from the page. The title and tract count are read from
// the page; the one-line finding is below and must match the page's own
// summary, which verify_published_figures.py checks. Run it after make_web.py:
//
//   npm i -D playwright @fontsource/lora @fontsource/source-sans-3
//   node make_og_card.cjs
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const HERE = __dirname;
const font = f => 'data:font/woff2;base64,' +
  fs.readFileSync(path.join(HERE, 'node_modules/@fontsource', f)).toString('base64');

(async () => {
  const exe = process.env.CHROMIUM_PATH;              // optional, for sandboxed CI
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  await page.goto('file://' + path.join(HERE, 'index.html'));
  await page.waitForTimeout(800);
  const facts = await page.evaluate(() => ({
    title: document.querySelector('h1').textContent.trim(),
    tracts: document.querySelectorAll('#tract-shapes path').length,
  }));
  const frame = await page.$('.map-frame');
  const map = (await frame.screenshot()).toString('base64');

  const card = `<!doctype html><html><head><style>
    @font-face{font-family:Lora;font-weight:600;src:url(${font('lora/files/lora-latin-600-normal.woff2')})}
    @font-face{font-family:'Source Sans 3';font-weight:400;src:url(${font('source-sans-3/files/source-sans-3-latin-400-normal.woff2')})}
    @font-face{font-family:'Source Sans 3';font-weight:600;src:url(${font('source-sans-3/files/source-sans-3-latin-600-normal.woff2')})}
    html,body{margin:0;width:1200px;height:630px;overflow:hidden;background:#f8f6f1}
    .l{position:absolute;left:0;top:0;width:505px;height:630px;box-sizing:border-box;
       padding:70px 40px 0 60px;font-family:'Source Sans 3',sans-serif;color:#1d1b18}
    h1{font-family:Lora,serif;font-weight:600;font-size:46px;line-height:1.1;
       letter-spacing:-.02em;margin:0 0 22px}
    .d{font-size:20px;line-height:1.4;color:#2f5d4f;font-weight:600;margin:0 0 26px}
    .rule{border-top:1px solid #ddd6c8;margin:0 0 20px}
    .by{font-size:16px;color:#6b665d}
    .r{position:absolute;left:505px;top:0;width:695px;height:630px;
       background:#e9e5dc url(data:image/png;base64,${map}) center/contain no-repeat}
  </style></head><body>
    <div class="l"><h1>${facts.title}</h1>
      <p class="d">Location explains where shops are. It does not predict which shop spaces sit empty.</p>
      <div class="rule"></div>
      <div class="by">${facts.tracts} census tracts &middot; City of Vancouver, 2021<br>Christine Peng &middot; Vancouver, BC</div>
    </div><div class="r"></div></body></html>`;
  const out = await browser.newPage({ viewport: { width: 1200, height: 630 } });
  await out.setContent(card);
  await out.waitForTimeout(300);
  await out.screenshot({ path: path.join(HERE, 'docs', 'og-card.png') });
  console.log(`wrote docs/og-card.png: "${facts.title}", ${facts.tracts} tracts`);
  await browser.close();
})();
