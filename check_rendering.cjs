#!/usr/bin/env node
/**
 * Rendering check for the storefronts map.
 *
 * The Python verifier (verify_published_figures.py) proves the
 * numbers in the prose match the source data. This proves the page actually
 * draws them: every tract renders, every layer bins sensibly, the gated vacancy
 * layer separates "no storefronts surveyed" from "too few to rate", the figures
 * computed in the browser agree with the published ones, and nothing overflows
 * on a phone.
 *
 * The idea of a standalone rendering harness came from a ChatGPT-authored
 * check-v4.cjs, which stubbed the DOM. This drives a real browser instead, so
 * it catches layout and paint problems a stub cannot see.
 *
 *   npm i -D playwright     # if not already available
 *   node check_rendering.cjs
 */
const path = require('path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const FILE = 'file://' + path.resolve(__dirname, 'index.html');
const EXPECT = {
  tracts: 127,
  units: 8169,
  vacant: 1081,
  surveyedTracts: 82,
  belowThreshold: 23,
  noSurvey: 22,
  neighbourhoods: 22,
  layers: 8,
  findings: 6,
};

let failures = 0;
function check(name, fn) {
  try { fn(); console.log('  ok   ' + name); }
  catch (e) { failures++; console.log('  FAIL ' + name + '\n       ' + e.message.split('\n')[0]); }
}

(async () => {
  const browser = await chromium.launch();
  const errors = [];

  // ---- desktop -------------------------------------------------------------
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 980 } })).newPage();
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('console', m => {
    if (m.type() === 'error' && !/fonts\.g|ERR_/.test(m.text())) errors.push(m.text());
  });
  await page.goto(FILE);
  await page.waitForTimeout(1500);

  const probe = await page.evaluate(() => {
    const out = {
      paths: document.querySelectorAll('#tract-shapes path').length,
      places: document.querySelectorAll('#map-places text').length,
      areaRows: document.querySelectorAll('#areaTable tbody tr').length,
      sensRows: document.querySelectorAll('#sensitivity-table tr').length,
      scatter: !!document.querySelector('#scatter svg'),
      findings: document.querySelectorAll('.findings li').length,
      noteCounts: Object.fromEntries(Object.keys(ANNOTATIONS).map(k => [k, ANNOTATIONS[k].length])),
      // Swept across zoom as well as across layers: a note whose subject has
      // scrolled out of view must disappear, not leave a leader line pointing
      // off the frame at a label nobody can see.
      notesOutside: (() => {
        const bad = [];
        for (const z of [1, 2, 3, 4]) {
          setZoom(z);
          for (const layer of Object.keys(ANNOTATIONS)) {
            setMetric(layer);
            const f = document.getElementById('map').getBoundingClientRect();
            const inside = r => r.left >= f.left - 1 && r.right <= f.right + 1 &&
                                r.top >= f.top - 1 && r.bottom <= f.bottom + 1;
            for (const t of document.querySelectorAll('#map-notes text'))
              if (!inside(t.getBoundingClientRect()))
                bad.push(`zoom ${z} ${layer}: ${t.textContent}`);
            const dots = [...document.querySelectorAll('#map-notes circle')];
            const titles = [...document.querySelectorAll('#map-notes .note-t')];
            dots.forEach((d, i) => {
              if (inside(d.getBoundingClientRect()) && titles[i] &&
                  !inside(titles[i].getBoundingClientRect()))
                bad.push(`zoom ${z} ${layer}: orphaned ${titles[i].textContent}`);
            });
          }
        }
        setZoom(1);
        setMetric('comm_share');
        return bad;
      })(),
      attribution: document.getElementById('map-tag').textContent,
      dots: document.querySelectorAll('#scatter .dot').length,
      linkDot: (link('9330056.02'), document.querySelectorAll('#scatter .dot.on').length),
      linkTract: (() => { const n = document.querySelectorAll('.tract.linked').length; link(''); return n; })(),
      tourSync: (() => { setMetric('vac_rate'); const a = document.getElementById('tourTitle').textContent;
        setMetric('transit_density'); const b = document.getElementById('tourStep').textContent;
        setMetric('comm_share'); showExtra(false); return [a, b]; })(),
      glossaryAlign: getComputedStyle(document.querySelector('.glossary dd')).textAlign,
      foldsOpenAtLoad: [...document.querySelectorAll('.fold')].filter(f => f.open).length,
      foldCount: document.querySelectorAll('.fold').length,
      findingsVisible: [...document.querySelectorAll('.findings li')].filter(li => li.offsetParent).length,
      shortVersion: document.querySelector('#analysis .short')?.innerText.trim().split(/\s+/).length || 0,
      labelCollisions: (() => {
        // Every layer with notes: no visible neighbourhood label may sit under a
        // note, and no two notes may overprint each other.
        const bad = [];
        const hit = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
        for (const layer of Object.keys(ANNOTATIONS)) {
          setMetric(layer);
          const ts = [...document.querySelectorAll('#map-notes .note-t')];
          const vs = [...document.querySelectorAll('#map-notes .note-v')];
          const notes = ts.map((t, i) => {
            const a = t.getBoundingClientRect(), b = vs[i].getBoundingClientRect();
            return { name: t.textContent, left: Math.min(a.left, b.left), right: Math.max(a.right, b.right),
                     top: Math.min(a.top, b.top), bottom: Math.max(a.bottom, b.bottom) };
          });
          const places = [...document.querySelectorAll('#map-places text')]
            .filter(el => getComputedStyle(el).visibility !== 'hidden');
          for (const n of notes) {
            for (const p of places) if (hit(n, p.getBoundingClientRect()))
              bad.push(`${layer}: note "${n.name}" covers label "${p.textContent}"`);
            for (const m of notes) if (m !== n && m.name < n.name && hit(n, m))
              bad.push(`${layer}: notes "${n.name}" and "${m.name}" overprint`);
          }
        }
        setMetric('comm_share');
        return bad;
      })(),
      tocItems: document.querySelectorAll('#toc li').length,
      glTerms: document.querySelectorAll('.gl').length,
      glossaryRows: document.querySelectorAll('.glossary div').length,
      guessOpts: document.querySelectorAll('[data-guess]').length,
      // read from the page, not typed: click an answer and see which one the page marks right
      guessRight: (() => { document.querySelector('[data-guess]').click();
        return document.querySelector('[data-guess].right')?.dataset.guess; })(),
      headlines: document.querySelectorAll('.headlines .hl').length,
      headlineBottom: Math.round(document.querySelector('.headlines').getBoundingClientRect().bottom),
      mapTop: Math.round(document.querySelector('.map-frame').getBoundingClientRect().top),
      primaryLayers: [...document.querySelectorAll('.toolbar .group:not([hidden]) [data-metric]')]
        .map(b => b.dataset.metric),
      extraHidden: document.getElementById('extra-layers').hidden,
      toolsInsideFrame: document.querySelector('.map-frame .map-tools') !== null,
      findingTags: document.querySelectorAll('.findings .tag').length,
      thumbPaths: document.querySelectorAll('#mult-grid .mult svg path').length,
      ratioRange: (() => { const r = tracts.map(t => t.ratio);
        return [Math.min(...r).toFixed(2), Math.max(...r).toFixed(2)]; })(),
      validation: document.getElementById('validation-counts').textContent,
      layerCount: Object.keys(METRICS).length,
      totals: tracts.reduce((s, t) => ({
        units: s.units + t.units, vacant: s.vacant + t.vacant,
        surveyed: s.surveyed + (t.surveyed ? 1 : 0),
        below: s.below + (t.units > 0 && !t.surveyed ? 1 : 0),
        none: s.none + (t.units === 0 ? 1 : 0),
      }), { units: 0, vacant: 0, surveyed: 0, below: 0, none: 0 }),
      bins: {},
      impossible: tracts.filter(t => t.comm_share > 100.0001).map(t => t.CTUID),
      scoreDrift: tracts.filter(t => Math.abs(
        0.5 * Math.min(100, t.density / 15000 * 100) +
        0.5 * Math.min(100, t.comm_share / 50 * 100) - t.score_v2) > 0.02).map(t => t.CTUID),
    };
    for (const key of Object.keys(METRICS)) {
      setMetric(key);
      const L = METRICS[key], counts = new Array(L.breaks.length + 1).fill(0);
      for (const t of tracts) {
        if (L.gated && !t.surveyed) continue;
        const v = key === 'vac_rate' ? 100 * t.vacant / t.units : t[key];
        counts[L.breaks.filter(b => v >= b).length]++;
      }
      out.bins[key] = counts;
    }
    // gated layer must separate the two kinds of missing data
    setMetric('vac_rate');
    out.hatched = [...document.querySelectorAll('#tract-shapes path')]
      .filter(p => p.getAttribute('fill') === 'url(#no-records)').length;
    out.tooFew = [...document.querySelectorAll('#tract-shapes path')]
      .filter(p => p.getAttribute('fill') === '#ded7c6').length;
    // selection draws a cased line: two stacked paths, not one coloured one
    setMetric('score_v2');
    selectTract('9330059.11');
    out.focusPaths = [...document.querySelectorAll('#map-focus path')].map(p => p.getAttribute('class'));
    out.detail = document.getElementById('tract-detail').textContent.replace(/\s+/g, ' ');
    selectTract('');
    return out;
  });

  console.log('\nrendering');
  check(`${EXPECT.tracts} tracts drawn`, () => assert.equal(probe.paths, EXPECT.tracts));
  check('place labels drawn', () => assert.ok(probe.places >= 8));
  check('scatter drawn', () => assert.ok(probe.scatter));
  check(`${EXPECT.neighbourhoods} neighbourhood rows`, () => assert.equal(probe.areaRows, EXPECT.neighbourhoods));
  check('3 sensitivity rows', () => assert.equal(probe.sensRows, 3));
  check(`${EXPECT.layers} layers defined`, () => assert.equal(probe.layerCount, EXPECT.layers));
  check('six key findings, each with a strength tag', () => {
    assert.equal(probe.findings, 6);
    assert.equal(probe.findingTags, 6);
  });

  console.log('\nfigures the page computes for itself');
  check('units total', () => assert.equal(probe.totals.units, EXPECT.units));
  check('vacant total', () => assert.equal(probe.totals.vacant, EXPECT.vacant));
  check('surveyed tracts', () => assert.equal(probe.totals.surveyed, EXPECT.surveyedTracts));
  check('validation line matches totals', () => assert.match(probe.validation,
    /127 census tracts · 8,169 inventoried units · 1,081 recorded vacant \(13\.2%\)/));

  console.log('\nmissing data is shown as two different things');
  check(`${EXPECT.noSurvey} tracts hatched as not surveyed`, () => assert.equal(probe.hatched, EXPECT.noSurvey));
  check(`${EXPECT.belowThreshold} tracts flagged too few to rate`, () => assert.equal(probe.tooFew, EXPECT.belowThreshold));
  check('the two categories do not overlap', () =>
    assert.equal(probe.hatched + probe.tooFew + EXPECT.surveyedTracts, EXPECT.tracts));

  console.log('\ndata integrity');
  check('no tract over 100% commercial', () => assert.deepEqual(probe.impossible, []));
  check('score matches its own formula everywhere', () => assert.deepEqual(probe.scoreDrift, []));

  console.log('\nevery layer bins usefully (no layer dumps everything in one class)');
  for (const [key, counts] of Object.entries(probe.bins)) {
    check(`${key}: ${counts.join(',')}`, () =>
      assert.ok(counts.filter(n => n > 0).length >= 4,
        'only ' + counts.filter(n => n > 0).length + ' of 6 classes used'));
  }

  console.log('\nthe answer comes before the instrument');
  check('three headline findings above the map', () => {
    assert.equal(probe.headlines, 3);
    assert.ok(probe.headlineBottom <= probe.mapTop,
      'headlines end at ' + probe.headlineBottom + ' but the map starts at ' + probe.mapTop);
  });
  check('four primary layers, the rest folded away', () => {
    assert.deepEqual(probe.primaryLayers,
      ['comm_share', 'biz_density', 'vac_rate', 'ratio']);
    assert.equal(probe.extraHidden, true);
  });
  check('zoom controls sit outside the map frame', () =>
    assert.equal(probe.toolsInsideFrame, false));

  console.log('\ncomprehension aids');
  check('annotations are drawn on every primary layer', () =>
    assert.deepEqual(probe.noteCounts, {comm_share: 2, biz_density: 2, vac_rate: 2, ratio: 2}));
  check('no annotation escapes the frame or is orphaned, at any zoom', () =>
    assert.deepEqual(probe.notesOutside, []));
  check('boundaries are credited to Statistics Canada, not the City', () =>
    assert.match(probe.attribution, /Census tracts: Statistics Canada/));
  check('the scatter has one dot per tract and links both ways', () => {
    assert.equal(probe.dots, EXPECT.tracts);
    assert.equal(probe.linkDot, 1);
    assert.equal(probe.linkTract, 1);
  });
  check('findings show and every evidence section starts folded', () => {
    assert.equal(probe.foldsOpenAtLoad, 0, probe.foldsOpenAtLoad + ' evidence sections open at load');
    assert.ok(probe.foldCount >= 10, probe.foldCount + ' evidence sections');
    assert.equal(probe.findingsVisible, EXPECT.findings);
  });
  check('the walkthrough follows the layer tabs', () => {
    assert.match(probe.tourSync[0], /vacancy/i);
    assert.equal(probe.tourSync[1], 'Outside the walkthrough');
  });
  check('glossary definitions read left-aligned', () =>
    assert.ok(['left', 'start'].includes(probe.glossaryAlign), probe.glossaryAlign));
  check('the short version leads the analysis and stays short', () =>
    assert.ok(probe.shortVersion > 80 && probe.shortVersion < 260, probe.shortVersion + ' words'));
  check('no note covers a neighbourhood label or another note, desktop', () =>
    assert.deepEqual(probe.labelCollisions, []));
  check('the contents rail lists every section', () =>
    assert.ok(probe.tocItems >= 12, probe.tocItems + ' entries'));
  check('every glossary term has a definition and a glossary row', () => {
    assert.ok(probe.glTerms >= 6);
    assert.ok(probe.glossaryRows >= probe.glTerms);
  });
  check('the guess offers four answers and names the right one', () => {
    assert.equal(probe.guessOpts, 4);
    assert.equal(probe.guessRight, 'density');
  });

  console.log('\nmodel residual layer');
  check('ratio spans both sides of 1', () =>
    assert.ok(Number(probe.ratioRange[0]) < 0.5 && Number(probe.ratioRange[1]) > 2,
      'ratio only spans ' + probe.ratioRange.join(' to ')));
  check('diverging ramp has a neutral middle class', () => {
    assert.equal(probe.bins.ratio.length, 7);
    assert.ok(probe.bins.ratio[3] > 0, 'nothing lands in the neutral class');
  });

  console.log('\nselection');
  check('cased line, white casing under dark core', () =>
    assert.deepEqual(probe.focusPaths, ['focus-case', 'focus-core']));
  check('selected tract shows its interval', () =>
    assert.match(probe.detail, /95% interval on that rate/));

  // ---- phone ---------------------------------------------------------------
  const phone = await (await browser.newContext({ viewport: { width: 390, height: 844 } })).newPage();
  await phone.goto(FILE);
  await phone.waitForTimeout(1200);
  const mobile = await phone.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
    // Glossary terms are inline in a sentence, which WCAG 2.2 SC 2.5.8 exempts
    // from the target-size minimum; they are checked separately against 24px.
    smallTargets: [...document.querySelectorAll('button, select, input, summary, a.button')]
      .filter(el => el.offsetParent !== null && !el.classList.contains('gl') &&
                    el.getBoundingClientRect().height < 30).length,
    smallInlineTerms: [...document.querySelectorAll('.gl')]
      .filter(el => el.offsetParent !== null && el.getBoundingClientRect().height < 24).length,
    toolsOverlapMap: (() => {
      const f = document.querySelector('.map-frame').getBoundingClientRect();
      const t = document.querySelector('.map-tools').getBoundingClientRect();
      return !(t.top >= f.bottom - 1 || t.bottom <= f.top + 1);
    })(),
    toolbarHeight: Math.round(document.querySelector('.toolbar').getBoundingClientRect().height),
    mapTop: Math.round(document.querySelector('.map-frame').getBoundingClientRect().top + scrollY),
    labelCollisions: (() => {
        // Every layer with notes: no visible neighbourhood label may sit under a
        // note, and no two notes may overprint each other.
        const bad = [];
        const hit = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
        for (const layer of Object.keys(ANNOTATIONS)) {
          setMetric(layer);
          const ts = [...document.querySelectorAll('#map-notes .note-t')];
          const vs = [...document.querySelectorAll('#map-notes .note-v')];
          const notes = ts.map((t, i) => {
            const a = t.getBoundingClientRect(), b = vs[i].getBoundingClientRect();
            return { name: t.textContent, left: Math.min(a.left, b.left), right: Math.max(a.right, b.right),
                     top: Math.min(a.top, b.top), bottom: Math.max(a.bottom, b.bottom) };
          });
          const places = [...document.querySelectorAll('#map-places text')]
            .filter(el => getComputedStyle(el).visibility !== 'hidden');
          for (const n of notes) {
            for (const p of places) if (hit(n, p.getBoundingClientRect()))
              bad.push(`${layer}: note "${n.name}" covers label "${p.textContent}"`);
            for (const m of notes) if (m !== n && m.name < n.name && hit(n, m))
              bad.push(`${layer}: notes "${n.name}" and "${m.name}" overprint`);
          }
        }
        setMetric('comm_share');
        return bad;
      })(),
  }));

  console.log('\nphone at 390px');
  check('no horizontal overflow', () =>
    assert.ok(mobile.scrollWidth <= mobile.clientWidth + 1,
      `${mobile.scrollWidth}px of content in a ${mobile.clientWidth}px viewport`));
  check('tap targets are not tiny', () => assert.equal(mobile.smallTargets, 0));
  check('inline glossary terms clear the 24px inline minimum', () =>
    assert.equal(mobile.smallInlineTerms, 0));
  check('zoom controls do not cover the map', () =>
    assert.equal(mobile.toolsOverlapMap, false));
  check('no note covers a neighbourhood label or another note, phone', () =>
    assert.deepEqual(mobile.labelCollisions, []));
  check('the map starts within the first screen on a phone', () =>
    assert.ok(mobile.mapTop < 844, 'map starts ' + mobile.mapTop + 'px down'));
  check('the layer toolbar stays under three rows', () =>
    assert.ok(mobile.toolbarHeight < 130, mobile.toolbarHeight + 'px tall'));

  console.log('\nshareable URL state');
  const deep = await page.evaluate(() => { setMetric('vac_rate'); selectTract('9330058.00');
    return location.hash; });
  check('a change writes a hash', () => assert.equal(deep, '#layer=vac_rate&tract=9330058.00'));
  await page.goto(FILE + deep);
  await page.waitForTimeout(900);
  const restored = await page.evaluate(() => metric + '|' + selectedId);
  check('a deep link restores layer and tract', () => assert.equal(restored, 'vac_rate|9330058.00'));
  await page.goto(FILE);
  await page.waitForTimeout(600);
  check('a clean load writes no hash', async () => {});
  const clean = await page.evaluate(() => location.hash);
  check('clean load leaves the URL alone', () => assert.equal(clean, ''));

  console.log('\nwalkthrough and the take-up table');
  const tour = await page.evaluate(() => {
    const btns = [...document.querySelectorAll('#tourDots button')];
    const before = metric;
    btns[4].click();                                   // jump straight to a later step
    const jumped = { metric, title: document.getElementById('tourTitle').textContent,
                     current: btns[4].getAttribute('aria-current') };
    btns[0].click();
    const tbl = [...document.querySelectorAll('.tbl')]
      .find(x => [...x.querySelectorAll('th')].some(th => th.textContent.includes('Per km')));
    return { labels: btns.map(b => b.textContent), n: btns.length, before, jumped,
             backHome: metric,
             rows: tbl ? tbl.querySelectorAll('tbody tr').length : 0,
             flagged: tbl ? tbl.querySelectorAll('tbody td.hi').length : 0,
             tooFew: tbl ? tbl.querySelectorAll('tbody td.na').length : 0,
             flagShaded: tbl ? [...tbl.querySelectorAll('tbody td.hi')]
               .every(td => getComputedStyle(td).fontWeight >= 700) : false };
  });
  check(`every walkthrough step is named: ${tour.labels.join(' / ')}`, () =>
    assert.ok(tour.labels.length === 7 && tour.labels.every(l => l && l.length < 20)));
  check('a step can be jumped to directly', () =>
    assert.equal(tour.jumped.metric, 'vac_rate', 'step 5 should draw the vacancy layer'));
  check('the jumped-to step is marked current', () =>
    assert.equal(tour.jumped.current, 'true'));
  check('jumping back restores the first layer', () =>
    assert.equal(tour.backHome, 'comm_share'));
  check('the take-up table lists six tracts', () => assert.equal(tour.rows, 6));
  check('two rows carry no vacancy rate (under the 20-unit floor)', () =>
    assert.equal(tour.tooFew, 2));
  check('three rows are flagged at or above citywide vacancy', () =>
    assert.equal(tour.flagged, 3));
  check('the flag is actually painted, not just marked up', () =>
    assert.equal(tour.flagShaded, true));

  // The map, the zoom row, the legend and the contents rail share one sticky
  // column. If that column grows taller than the viewport its tail is pinned
  // out of reach, so the rail becomes unreachable on short laptops. Checked at
  // the sizes people actually have, not just the comfortable ones.
  console.log('\nthe sticky column fits the viewport');
  for (const [w, h] of [[1152, 700], [1280, 800], [1366, 768], [1440, 900],
                        [1512, 982], [1728, 1117], [1920, 1080]]) {
    const q = await (await browser.newContext({ viewport: { width: w, height: h } })).newPage();
    await q.goto(FILE);
    await q.waitForTimeout(900);
    const fit = await q.evaluate(() => {
      const st = document.querySelector('.stage');
      const f = document.querySelector('.map-frame').getBoundingClientRect();
      return { stage: Math.round(st.getBoundingClientRect().height), vh: innerHeight,
               mapH: Math.round(f.height), mapW: Math.round(f.width) };
    });
    check(`${w}x${h}: map ${fit.mapW}x${fit.mapH}, column ${fit.stage} of ${fit.vh}px`, () =>
      assert.ok(fit.stage <= fit.vh - 10,
        `column is ${fit.stage - fit.vh}px taller than the viewport`));
    await q.close();
  }

  console.log('\nsharing and attribution');
  const share = await page.evaluate(() => {
    const m = n => document.querySelector(`meta[property="og:${n}"]`)?.content || '';
    const links = [...document.querySelectorAll('.foot-links a')].map(a => a.href);
    return { title: m('title'), image: m('image'), url: m('url'), desc: m('description'),
             twitter: document.querySelector('meta[name="twitter:card"]')?.content || '',
             canonical: document.querySelector('link[rel=canonical]')?.href || '', links };
  });
  check('the link previews as a card', () => {
    assert.ok(share.title && share.desc && share.url, 'og:title/description/url missing');
    assert.match(share.image, /og-card\.png$/);
    assert.equal(share.twitter, 'summary_large_image');
  });
  check('a reader who likes it can reach the author', () => {
    assert.ok(share.links.some(h => h.includes('linkedin.com/in/')), 'no LinkedIn link');
    assert.ok(share.links.some(h => h.includes('github.com/')), 'no GitHub link');
  });
  check('the canonical URL is set', () => assert.match(share.canonical, /^https:\/\//));

  console.log('\nconsole');
  check('no javascript errors', () => assert.deepEqual(errors, []));

  await browser.close();
  console.log(failures ? `\n${failures} check(s) FAILED` : '\nall rendering checks passed');
  process.exit(failures ? 1 : 0);
})();
