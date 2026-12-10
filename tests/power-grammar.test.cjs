const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {JSDOM}=require('jsdom');
const root=path.join(__dirname,'..');
const html=fs.readFileSync(path.join(root,'power-grammar.html'),'utf8');
const script=fs.readFileSync(path.join(root,'power-grammar.js'),'utf8');
test('shared exercise links open the containing set without revealing its answer',()=>{
 const dom=new JSDOM(html,{url:'https://englishladder.com/power-grammar.html#power-grammar-157',runScripts:'outside-only'});
 try {
  dom.window.requestAnimationFrame=fn=>fn();
  dom.window.HTMLElement.prototype.scrollIntoView=()=>{};
  dom.window.eval(script);
  const doc=dom.window.document;
  assert.equal(doc.querySelector('#power-grammar-set-16').open,true);
  assert.equal(doc.querySelector('#power-grammar-157 .pg-answer').open,false);
  assert.equal(doc.querySelectorAll('.pg-set[open]').length,1);
  dom.window.location.hash='#power-grammar-set-20';
  dom.window.dispatchEvent(new dom.window.Event('hashchange'));
  assert.equal(doc.querySelector('#power-grammar-set-20').open,true);
  dom.window.location.hash='#power-grammar-999';
  assert.doesNotThrow(()=>dom.window.dispatchEvent(new dom.window.Event('hashchange')));
 } finally {dom.window.close();}
});

test('legacy Power Grammar fragments forward to the exercise page while topic links stay put', () => {
 const {runInNewContext} = require('node:vm');
 const script = fs.readFileSync(path.join(root, 'grammar-topic-links.js'), 'utf8');
 const calls = [];
 const location = {hash: '#grammar-topics', search: '?from=lesson', replace: url => calls.push(url)};
 let onHashChange;
 runInNewContext(script, {location, window: {addEventListener: (event, fn) => { onHashChange = fn; }}});
 assert.deepEqual(calls, []);
 for (const hash of ['#power-grammar', '#power-grammar-157', '#power-grammar-set-16', '#other']) {
  location.hash = hash;
  onHashChange();
 }
 assert.deepEqual(calls, ['power-grammar.html?from=lesson', 'power-grammar.html?from=lesson#power-grammar-157',
                          'power-grammar.html?from=lesson#power-grammar-set-16']);
});
