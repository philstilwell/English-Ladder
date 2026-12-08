const {test,afterEach}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');const path=require('node:path');const {JSDOM}=require('jsdom');
const root=path.join(__dirname,'..');
const concepts=JSON.parse(fs.readFileSync(path.join(root,'content/grammar-curriculum.json'),'utf8')).concepts;const open=[];const key='english-ladder-study-v1';
afterEach(()=>open.splice(0).forEach(d=>d.window.close()));
function load(number=35,stored,enhance=true){
 const file=`grammar-concepts/concept-${String(number).padStart(2,'0')}.html`;
 const dom=new JSDOM(fs.readFileSync(path.join(root,file),'utf8'),{url:`https://englishladder.com/${file}`,runScripts:'dangerously'});open.push(dom);
 if(stored)dom.window.localStorage.setItem(key,stored);
 if(enhance)dom.window.eval(fs.readFileSync(path.join(root,'site.js'),'utf8'));
 return dom;
}
function choice(question,text){return [...question.querySelectorAll('input')].find(input=>input.closest('label').textContent.trim()===text);}
test('original graphics enlarge and keep keyboard focus without redundant text links',()=>{
 for(const number of [1,5,35,concepts.at(-1).number]){
  const d=load(number);const doc=d.window.document;
  d.window.eval(fs.readFileSync(path.join(root,'app.js'),'utf8'));
  const trigger=doc.querySelector('.grammar-image-trigger');const box=doc.querySelector('.image-lightbox');
  const close=box.querySelector('.image-lightbox-close');
  assert.equal(box.hidden,true);assert.match(trigger.href,new RegExp(`concept-${String(number).padStart(2,'0')}\\.png$`));
  const click=new d.window.MouseEvent('click',{bubbles:true,cancelable:true});trigger.dispatchEvent(click);
  assert.equal(click.defaultPrevented,true);assert.equal(box.hidden,false);
  assert.equal(box.querySelector('img').src,trigger.href);assert.equal(box.querySelector('img').alt,trigger.querySelector('img').alt);
  assert.equal(doc.activeElement,close);assert.equal(doc.querySelector('.page-hero').inert,true);
  assert.equal(box.querySelector('a'),null);assert.equal(trigger.querySelector('.grammar-image-hint'),null);
  assert.equal(doc.querySelector('.concept-graphic figcaption'),null);
  close.dispatchEvent(new d.window.KeyboardEvent('keydown',{key:'Tab',shiftKey:true,bubbles:true,cancelable:true}));assert.equal(doc.activeElement,close);
  close.dispatchEvent(new d.window.KeyboardEvent('keydown',{key:'Tab',bubbles:true,cancelable:true}));assert.equal(doc.activeElement,close);
  close.dispatchEvent(new d.window.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
  assert.equal(box.hidden,true);assert.equal(doc.activeElement,trigger);assert.ok(!doc.querySelector('.page-hero').inert);
  assert.equal(box.querySelector('img').getAttribute('src'),null);
 }
});
test('the published practice starts with progress only and no score, before and after scripts load',()=>{
 const d=load(59,undefined,false);
 const progress=d.window.document.querySelector('[data-choice-progress][role="status"]');
 assert.equal(progress.textContent,'0 of 4 answered');
 d.window.eval(fs.readFileSync(path.join(root,'site.js'),'utf8'));
 assert.equal(progress.textContent,'0 of 4 answered');
});
test('the reported childhood-ability question grades will and could differently',()=>{
 const d=load();const doc=d.window.document;const q=doc.querySelector('[data-choice-question]');
 assert.match(q.textContent,/When I was seven/);assert.equal(doc.querySelector('textarea'),null);
 choice(q,'will').click();const feedback=q.querySelector('.choice-feedback');assert.match(feedback.textContent,/^Not quite\. “Will” refers to the future/);assert.equal(feedback.dataset.result,'incorrect');assert.equal(doc.querySelector('[data-choice-progress]').textContent,'1 of 4 answered · 0 correct');
 choice(q,'could').click();assert.match(feedback.textContent,/^Correct\. “Could” describes a general past ability/);assert.equal(feedback.dataset.result,'correct');assert.equal(doc.querySelector('[data-choice-progress]').textContent,'1 of 4 answered · 1 correct');
 assert.equal(q.querySelectorAll('input:checked').length,1);
 assert.ok(![...q.querySelectorAll('[data-choice-correct="false"]')].some(o=>/was able/.test(o.closest('label').textContent)));
});
test('wanting or trying to get tickets is not graded as an actual success',()=>{
 const d=load();const q=d.window.document.querySelectorAll('[data-choice-question]')[1];
 for(const text of ['hoped to','tried to']){choice(q,text).click();assert.equal(q.querySelector('.choice-feedback').dataset.result,'incorrect');}
 choice(q,'managed to').click();assert.equal(q.querySelector('.choice-feedback').dataset.result,'correct');
});
test('all grammar lessons expose only choices and every option reports the selected explanation',()=>{
 let count=0;
 for(const {number:n} of concepts){
  const d=load(n);const doc=d.window.document;
  assert.equal(doc.querySelector('textarea,input[type="text"],[contenteditable="true"]'),null,`concept ${n}`);
  const qs=[...doc.querySelectorAll('[data-choice-question]')];assert.equal(qs.length,4);
  for(const q of qs){
   const inputs=[...q.querySelectorAll('input[type="radio"]')];assert.equal(inputs.length,3);assert.equal(inputs.filter(i=>i.dataset.choiceCorrect==='true').length,1);
   assert.equal(q.querySelector('.choice-feedback').hidden,true);
   for(const input of inputs){input.click();const feedback=q.querySelector('.choice-feedback');assert.equal(feedback.hidden,false);assert.ok(feedback.textContent.includes(input.dataset.choiceFeedback));assert.equal(feedback.dataset.result,input.dataset.choiceCorrect==='true'?'correct':'incorrect');count++;}
  }
  d.window.close();open.pop();
 }
 assert.equal(count,concepts.reduce((total,c)=>total+3*(c.checks.length+1),0));
});
test('progress counts distinct answers and reveals the current score after the first answer',()=>{
 const d=load();const doc=d.window.document;
 const complete=doc.querySelector('[data-complete-study]');
 const progress=doc.querySelector('[data-choice-progress]');
 const qs=[...doc.querySelectorAll('[data-choice-question]')];
 assert.equal(progress.textContent,'0 of 4 answered');
 assert.equal(complete.disabled,true);
 for(const [index,q] of qs.slice(0,3).entries()){
  q.querySelector('[data-choice-correct="true"]').click();
  assert.equal(progress.textContent,`${index+1} of 4 answered · ${index+1} correct`);
  assert.equal(complete.disabled,true);
 }
 qs[3].querySelector('[data-choice-correct="false"]').click();
 assert.equal(progress.textContent,'4 of 4 answered · 3 correct');
 assert.equal(complete.disabled,true);
 qs[3].querySelector('[data-choice-correct="true"]').click();
 assert.equal(progress.textContent,'4 of 4 answered · 4 correct');
 assert.equal(complete.disabled,false);
 qs[0].querySelector('[data-choice-correct="false"]').click();
 assert.equal(progress.textContent,'4 of 4 answered · 3 correct');
 assert.equal(complete.disabled,true);
});
test('grammar choices are page-only even when a previous saved record is present',()=>{
 const d=load();const doc=d.window.document;const q=doc.querySelector('[data-choice-question]');
 choice(q,'will').click();assert.equal(d.window.localStorage.getItem(key),null);
 assert.equal(doc.querySelector('[data-save-study]'),null);
 const choices=Object.fromEntries([...doc.querySelectorAll('[data-choice-question]')].map(question=>[
  d.window.location.pathname+':'+question.dataset.studyChoice,question.querySelector('[data-choice-correct="true"]').value
 ]));
 const raw=JSON.stringify({enabled:true,history:[],words:[],drafts:{},choices});
 const next=load(35,raw);const nextDoc=next.window.document;
 assert.equal(nextDoc.querySelector('input[type="radio"]:checked'),null);assert.equal(nextDoc.querySelector('[data-complete-study]').disabled,true);
 assert.ok([...nextDoc.querySelectorAll('.choice-feedback')].every(feedback=>feedback.hidden));
 choice(nextDoc.querySelector('[data-choice-question]'),'could').click();
 assert.equal(nextDoc.querySelector('[data-choice-progress]').textContent,'1 of 4 answered · 1 correct');
 assert.equal(next.window.localStorage.getItem(key),raw);
});
test('unknown saved options cannot create a correct answer or unlock completion',()=>{
 const d=load();const doc=d.window.document;const q=doc.querySelector('[data-choice-question]');
 const stored={enabled:true,history:[],words:[],drafts:{},choices:{[d.window.location.pathname+':'+q.dataset.studyChoice]:'999'}};
 const next=load(35,JSON.stringify(stored));assert.equal(next.window.document.querySelector('input[type="radio"]:checked'),null);assert.equal(next.window.document.querySelector('[data-complete-study]').disabled,true);
});
