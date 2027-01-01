'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM} = require('jsdom');

function page(folder, query = '') {
  const dir = path.join(__dirname, '..', folder);
  const read = name => fs.readFileSync(path.join(dir, name), 'utf8');
  const {window} = new JSDOM(read('index.html'), {
    url: 'https://example.org/' + folder + '/' + query, runScripts: 'outside-only'
  });
  return {window, document: window.document, run: name => window.eval(read(name))};
}

test('widget selects only the requested level and handles its title as text', async () => {
  const {window, document, run} = page('embed', '?level=advanced&theme=dark');
  const title = '<em>News</em>';
  window.fetch = async () => ({ok:true, json: async () => ({items:[
    {_edition:'2027-01-01', tags:['beginner'], title:'Easy'},
    {_edition:'2027-01-01', tags:['advanced'], title, content_text:'Brief'}
  ]})});
  run('widget.js');
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(document.querySelector('h1').textContent, title);
  assert.equal(document.documentElement.dataset.theme, 'dark');
  assert.deepEqual([...document.querySelectorAll('nav a:not([hidden])')].map(a => a.pathname),
    ['/news/2027-01-01/advanced.html']);
  window.close();
});

test('unavailable feed and unknown settings preserve rolling links', async () => {
  const {window, document, run} = page('embed', '?level=unknown&theme=other');
  window.fetch = async () => ({ok:false});
  run('widget.js');
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(document.documentElement.dataset.theme, 'light');
  assert.deepEqual([...document.querySelectorAll('nav a:not([hidden])')].map(a => a.pathname),
    ['/beginner.html', '/intermediate.html', '/advanced.html']);
  window.close();
});

test('embed preview uses the local build and copying uses the public address', () => {
  const {window, document, run} = page('syndicate');
  run('configure.js');
  for (const [key, value] of Object.entries({level:'Intermediate', theme:'auto', width:'480', height:'540'})) {
    document.getElementById(key).value = value;
  }
  document.querySelector('#level').dispatchEvent(new window.Event('change', {bubbles:true}));
  const iframe = JSDOM.fragment(document.querySelector('#code').value).querySelector('iframe');
  assert.equal(iframe.getAttribute('src'), 'https://englishladder.com/embed/?level=intermediate&theme=auto');
  assert.equal(iframe.width, '480');
  assert.equal(iframe.height, '540');
  assert.equal(document.querySelector('iframe').src, 'https://example.org/embed/?level=intermediate&theme=auto');
  assert.equal(document.querySelectorAll('li button').length, 7);
  window.close();
});
