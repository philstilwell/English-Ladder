'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {checkDailyPublication} = require('../cloudflare/check-daily-publication.cjs');

function fixture(t, releaseDate = '2026-10-20') {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'daily-publication-'));
  t.after(() => fs.rmSync(root, {recursive: true, force: true}));
  const levels = ['beginner', 'intermediate', 'advanced'];
  const image = `assets/news/${releaseDate}-abcdef123456.webp`;
  const bodies = new Map([
    ['index.html', `news/${releaseDate}`],
    ['archive.html', levels.map(level => `news/${releaseDate}/${level}.html`).join(' ')],
    ['lesson-data.json', JSON.stringify(Object.fromEntries(levels.map(level =>
      [level, {url: `news/${releaseDate}/${level}.html`}])))] ,
    [`archive/lessons/${releaseDate}.json`, JSON.stringify({
      release_date: releaseDate,
      levels: Object.fromEntries(levels.map(level => [level, {file_path: `${level}.html`}])),
    })],
    [`assets/news/${releaseDate}.json`, JSON.stringify({path: image})],
    [image, 'saved image bytes'],
  ]);
  for (const level of levels) {
    bodies.set(`${level}.html`, `news/${releaseDate}/${level}.html`);
    bodies.set(`news/${releaseDate}/${level}.html`, `Lesson ${releaseDate}`);
  }
  if (releaseDate >= '2026-12-09') {
    const base = 'pdf/lesson-plans';
    const page = `${base}/${releaseDate}.html`;
    const links = [];
    for (const level of levels) {
      const name = `English-Ladder_${releaseDate}_${level[0].toUpperCase()}${level.slice(1)}.pdf`;
      const pdf = Buffer.from('%PDF-' + name);
      bodies.set(`${base}/${name}`, pdf);
      const hash = require('node:crypto').createHash('sha256').update(pdf).digest('hex');
      links.push(`<a href="${name}" data-sha256="${hash}">PDF</a>`);
      bodies.set(`${level}.html`, bodies.get(`${level}.html`) + `<a href="${page}">Lesson Plans</a>`);
      const dated = `news/${releaseDate}/${level}.html`;
      bodies.set(dated, bodies.get(dated) + `<a href="../../${page}">Lesson Plans</a>`);
    }
    bodies.set('index.html', bodies.get('index.html') + `<a href="${page}">Lesson Plans</a>`);
    bodies.set(page, links.join('') + '<a href="archive.html">Browse earlier lesson plans</a>');
    bodies.set(`${base}/archive.html`, `<a href="${releaseDate}.html">Story</a>`);
  }
  for (const [file, body] of bodies) {
    fs.mkdirSync(path.dirname(path.join(root, file)), {recursive: true});
    fs.writeFileSync(path.join(root, file), body);
  }
  bodies.set('/', bodies.get('index.html'));
  const request = async url => {
    const file = url.pathname === '/' ? '/' : url.pathname.slice(1);
    return {status: bodies.has(file) ? 200 : 404, body: Buffer.from(bodies.get(file) || 'Not found')};
  };
  return {options: {root, releaseDate, origin: new URL('https://example.invalid'), request, sleep: async () => {}},
    bodies, image};
}

test('a complete live edition is verified without packaging or rendering any files', async t => {
  const {options} = fixture(t);
  const result = await checkDailyPublication(options);
  assert.equal(result.releaseDate, options.releaseDate);
  assert.equal(fs.existsSync(path.join(options.root, '.cf-site')), false);
});

test('a stale homepage cannot qualify as a published daily edition', async t => {
  const {options, bodies} = fixture(t);
  bodies.set('index.html', 'news/2026-10-19');
  await assert.rejects(checkDailyPublication(options), /missing news\/2026-10-20/);
});

test('a missing lesson level prevents the shortcut', async t => {
  const {options, bodies} = fixture(t);
  bodies.delete('news/2026-10-20/advanced.html');
  await assert.rejects(checkDailyPublication(options), /expected HTTP 200, got 404/);
});

test('different live lesson data prevents the shortcut', async t => {
  const {options, bodies} = fixture(t);
  bodies.set('archive/lessons/2026-10-20.json', '{"release_date":"2026-10-19"}');
  await assert.rejects(checkDailyPublication(options), /content mismatch/);
});

test('a missing or corrupt illustration prevents the shortcut', async t => {
  const {options, bodies, image} = fixture(t);
  bodies.set(image, 'corrupt live image');
  await assert.rejects(checkDailyPublication(options), /content mismatch/);
  bodies.delete(image);
  await assert.rejects(checkDailyPublication(options), /expected HTTP 200, got 404/);
});

test('a blocked host is inconclusive, never a shortcut success', async t => {
  const {options} = fixture(t);
  options.request = async () => ({status: 403, body: Buffer.from('Blocked')});
  await assert.rejects(checkDailyPublication(options), /expected HTTP 200, got 403/);
});

const {waitForDailyPublication} = require('../cloudflare/check-daily-publication.cjs');
test('rollout supervision continues through stale data and a missing archive until verified', async () => {
  let now = 0;
  let attempts = 0;
  const result = await waitForDailyPublication({}, {
    timeoutMs: 100, intervalMs: 30, clock: () => now,
    pause: async ms => { now += ms; }, log: () => {},
    check: async () => {
      attempts++;
      if (attempts === 1) throw new Error('lesson-data.json: content mismatch');
      if (attempts === 2) throw new Error('archive: expected HTTP 200, got 404');
      return {verified: true};
    },
  });
  assert.deepEqual(result, {verified: true});
  assert.equal(attempts, 3);
});
test('rollout timeout preserves an actionable failure instead of success', async () => {
  let now = 0;
  await assert.rejects(waitForDailyPublication({}, {
    timeoutMs: 60, intervalMs: 30, clock: () => now,
    pause: async ms => { now += ms; }, log: () => {},
    check: async () => { throw new Error('archive still missing'); },
  }), /timed out: archive still missing.*Keep the publication handoff/);
});

test('a missing or stale classroom packet prevents publication of a new edition', async t => {
  const {options, bodies} = fixture(t, '2026-12-09');
  await checkDailyPublication(options);
  const file = 'pdf/lesson-plans/English-Ladder_2026-12-09_Advanced.pdf';
  bodies.set(file, 'other edition');
  await assert.rejects(checkDailyPublication(options), /Advanced.pdf: content mismatch/);
  bodies.delete(file);
  await assert.rejects(checkDailyPublication(options), /Advanced.pdf: expected HTTP 200, got 404/);
});
