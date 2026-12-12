import test from 'node:test';
import assert from 'node:assert/strict';
import pdfMake from '../public/pdfmake/pdfmake.min.js';
import fonts from '../public/pdfmake/vfs_fonts.js';
import { makeReport } from '../public/cefr-report.mjs';
import { reportReview } from '../cefr-history.mjs';

// PDF.js only extracts text and destinations here. No native canvas is required.
globalThis.DOMMatrix ??= class {};
const reader = await import('../public/pdfjs/pdf.min.mjs');
reader.GlobalWorkerOptions.workerSrc = './pdf.worker.min.mjs';
pdfMake.vfs = fonts.pdfMake.vfs;

const review = (day, lower='B1', upper='B2') => ({
  assessedOn:day,latestSessionId:day+'-1200',state:'estimated',lower,upper,
  confidence:'low',sourceSessions:['2026-03-05-1200',day+'-1200'],
  rationale:'Review text for ' + day,
  focus:'Ask someone to repeat a word',practice:'Pick a word. Ask a friend to say it again.',
  aspects:['range','accuracy','coherence','interaction'].map(area=>({area,detail:'Some clear independent language in this area.'})),
  evidence:[{sessionId:'2026-03-05-1200',at:'00:11:12',quote:'Could you say that again?',example:'Could you repeat that, please?',note:'Your question already works well.'},
    {sessionId:day+'-1200',at:'00:20:55',quote:'Let’s try tomorrow.',example:'Let’s try again tomorrow.',note:'A suggestion.'}]
});

async function extract(data) {
  const file = await makeReport(pdfMake,data);
  assert.equal(file.type,'application/pdf');
  const bytes = new Uint8Array(await file.arrayBuffer());
  const raw = Buffer.from(bytes).toString('latin1');
  assert.match(raw,/^%PDF/);
  assert.ok(raw.includes('/FontFile2'));
  assert.equal(raw.match(/\/FontFile2\b/g).length,raw.match(/\/Type \/FontDescriptor\b/g).length);
  const task = reader.getDocument({data:bytes,disableFontFace:true,isEvalSupported:false,useWasm:false});
  try {
    const pdf = await task.promise, pages = [];
    const dest = await pdf.getDestination('history');
    assert.ok(dest);
    for (let i=1;i<=pdf.numPages;i++) {
      const page = await pdf.getPage(i);
      const text = (await page.getTextContent()).items.map(item=>item.str).join(' ').replace(/\s+/g,' ');
      assert.ok(text.includes('Page ' + i + ' of ' + pdf.numPages));
      pages.push(text);
    }
    assert.match(pages[await pdf.getPageIndex(dest[0])],/Level over time/);
    return pages.join(' ');
  } finally { await task.destroy(); }
}

test('student and administrator PDFs show the same content without exposing private session identifiers',async()=>{
  const cefr=review('2026-10-25'), history=[cefr,review('2026-09-25','A2','B1')];
  const schedule={availableSessions:3,nextReviewOn:'2026-11-25'};
  const student={cefr:reportReview(cefr),history:history.map(reportReview),schedule};
  assert.doesNotMatch(JSON.stringify(student),/sourceSessions|2026-03-05-1200/);
  assert.equal(await extract(student),await extract({cefr,history,schedule}));
});

test('downloadable report embeds fonts and includes the retained estimate, dates, evidence and older reviews exactly once', async()=>{
  const cefr=review('2026-10-25','B1','B1'), old=review('2026-09-25','A2','B1');
  const last={assessedOn:'2026-11-25',latestSessionId:'2026-11-18-1000',state:'insufficient',rationale:'Too little independent language.'};
  const text=await extract({cefr, history:[last,structuredClone(cefr),old],schedule:{nextReviewOn:'2026-12-25',availableSessions:3,lastReviewState:'insufficient'},email:'secret@example.com'});
  for (const phrase of ['Estimated CEFR level','Low confidence','Based on 2 lessons','Dec 25, 2026','Lessons available now: 3',
    'We kept your earlier level','Words you use','Making sentences','Connecting ideas','Keeping a conversation going',
    'From your lessons','00:11:12','Let’s try tomorrow.', 'A suggestion.', 'From A2–B1 on Sep 25, 2026 to B1.',
    'First saved estimate.', 'No new estimate.',last.rationale,old.rationale,cefr.practice,cefr.focus,
    'It can get words wrong','A quote may have mistakes','Your question already works well.',cefr.evidence[0].example]) assert.ok(text.includes(phrase),phrase);
  assert.equal(text.split('Try saying').length-1,4);
  assert.ok(text.indexOf(cefr.focus)<text.indexOf('Estimated CEFR level'));
  assert.equal(text.split(cefr.rationale).length,2);
  assert.doesNotMatch(text,/secret@example|Administrator only|2026-11-18-1000/);
});

test('single or inconclusive first reviews never imply a trend or invent a band', async()=>{
  const single=await extract({cefr:review('2026-04-01'),history:[]});
  assert.match(single,/starting estimate/);
  assert.doesNotMatch(single,/Same estimate as/);
  const insufficient={state:'insufficient',assessedOn:'2026-10-15',latestSessionId:'2026-10-10-1200',rationale:'More language needed.'};
  const text=await extract({cefr:insufficient,history:[insufficient]});
  assert.match(text,/More language needed/);
  assert.doesNotMatch(text,/confidence|First saved estimate|starting estimate|B1|Supporting learner/);
});
