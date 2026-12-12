// Construct only from the authenticated CEFR responses. Neither the account record
// nor the original transcript belongs in this module or the PDF metadata.
const levels = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'];
const areas = { range: 'Words you use', accuracy: 'Making sentences',
  coherence: 'Connecting ideas', interaction: 'Keeping a conversation going' };
const ink = '#152641', text = '#293D57', muted = '#506580', blue = '#234DEB', teal = '#086E69';
const pale = '#EEF3FF', line = '#D8E1ED';
const W = 511;
const fmt = new Intl.DateTimeFormat('en-US', {dateStyle:'medium', timeZone:'UTC'});
const date = value => fmt.format(new Date(value.slice(0, 10)));
const number = n => String(n).padStart(2, '0');
const range = r => r.lower === r.upper ? r.lower : r.lower + '–' + r.upper;
const words = value => value.replace(/\s+/g, ' ').trim();
const note = (value, options = {}) => ({text:value, fontSize:10, lineHeight:1.24, color:muted, ...options});
const label = value => ({text:value.toUpperCase(), color:blue, fontSize:9, characterSpacing:1.4, bold:true});
const heading = (value, options = {}) => ({text:value, fontSize:23, lineHeight:1.08, color:ink, bold:true, ...options});
const rule = (top=0, bottom=0) => ({canvas:[{type:'line', x1:0, y1:0, x2:W, y2:0, lineWidth:0.7, lineColor:line}], margin:[0,top,0,bottom]});
const block = (...stack) => ({stack, unbreakable:true});
const confidence = r => (r.confidence === 'moderate' ? 'Moderate' : 'Low') + ' confidence';
const lessons = r => {
  const count = r.sessionCount ?? r.sourceSessions.length;
  return 'Based on ' + count + (count === 1 ? ' lesson' : ' lessons');
};
const lesson = r => 'Latest lesson ' + date(r.latestSessionId);

function header() {
  const ladder = [{type:'rect',x:0,y:0,w:21,h:21,r:5,color:blue}];
  const bar = (x1,y1,x2,y2) => ladder.push({type:'line',x1,y1,x2,y2,lineWidth:1.35,lineColor:'#FFFFFF'});
  bar(7.5,4,7.5,17); bar(13.5,4,13.5,17);
  for (const y of [6.5,10.5,14.5]) bar(7.5,y,13.5,y);
  return {margin:[42,26,42,0],stack:[{columns:[
    {width:29,canvas:ladder},
    {text:'English Ladder',color:blue,bold:true,fontSize:15,margin:[0,1,0,0]},
    {...label('Conversational English'),alignment:'right',color:muted,margin:[0,5,0,0]}
  ]},rule(12)]};
}

function footer(page,total) {
  return {margin:[42,8,42,0],stack:[rule(0,10),{columns:[
    note('Your English in conversation', {fontSize:9}),
    note('Page ' + page + ' of ' + total, {alignment:'right',bold:true,color:blue,fontSize:9})
  ]}]};
}

// Print the letters inside each band so the scale also reads in black and white.
function scale(record, compact=false) {
  const band = levels.map((level,i) => {
    const selected = i >= levels.indexOf(record.lower) && i <= levels.indexOf(record.upper);
    return {text:level, alignment:'center', bold:selected, color:selected?'#FFFFFF':muted,
      fillColor:selected?blue:'#EAF0F8', fontSize:compact?10:13, margin:[0,compact?3:7,0,compact?3:7]};
  });
  return {table:{widths:levels.map(()=>'*'),body:[band]},layout:{
    hLineWidth:()=>0,vLineWidth:i=>i>0&&i<6?2:0,vLineColor:()=>'#FFFFFF',
    paddingLeft:()=>0,paddingRight:()=>0,paddingTop:()=>0,paddingBottom:()=>0
  }};
}

function inset(stack) {
  return {table:{widths:['*'],body:[[{stack,fillColor:pale,margin:[15,12,15,11]}]]}, layout:'noBorders'};
}

function practice(record, earlier=false) {
  if (!record.focus) return [];
  return [block(inset([
    label(earlier ? 'Practice from this review' : 'Your next step'),
    heading(record.focus,{fontSize:earlier?15:19,color:blue,margin:[0,6,0,7]}),
    {text:record.practice,fontSize:earlier?11.5:13,lineHeight:1.22}
  ]))];
}

function overview(record, schedule) {
  const estimated = record.state === 'estimated';
  const plan = [
    note('We start after two lessons. After that, we can check again each month. We use two to four recent lessons.'),
  ];
  if (Number.isInteger(schedule.availableSessions)) plan.push(note('Lessons available now: ' + schedule.availableSessions + '.', {margin:[0,3,0,0]}));
  if (schedule.nextReviewOn) plan.push(note('Next check from ' + date(schedule.nextReviewOn) + ' if there are new lessons.', {bold:true,color:blue,margin:[0,3,0,0]}));
  return [
    heading('Your English in conversation',{fontSize:29}),
    note('Reviewed ' + date(record.assessedOn) + '     /     ' + lesson(record),{margin:[0,3,0,20],fontSize:11}),
    ...(estimated ? [
      heading('What you can do',{fontSize:17,color:teal,margin:[0,0,0,6]}),
      {text:words(record.rationale),fontSize:13,margin:[0,0,0,18]},
      ...practice(record),
      rule(22,16),
      heading('Estimated CEFR level',{fontSize:15,margin:[0,0,0,4]}),
      {columns:[{width:155,text:range(record),fontSize:37,lineHeight:1,bold:true,color:blue},
        {stack:[scale(record)],margin:[0,6,0,0]}]},
      note(record.lower === record.upper ? 'This is our best estimate for these lessons.' :
        'You showed skills from both levels. We need more examples to be sure of the higher level.',{margin:[0,4,0,0],fontSize:11}),
      note(lessons(record) + '    /    ' + confidence(record) + ' in this estimate',{bold:true,color:ink,margin:[0,9,0,3],fontSize:11}),
      note(record.confidence === 'moderate'
        ? 'We saw similar examples in several lessons. More conversations will help us check the level.'
        : 'We need more examples of you speaking on your own to be sure of the level.'),
      ...(schedule.lastReviewState === 'insufficient' ?
        [note('We need more conversation for a new estimate. We kept your earlier level.',{margin:[0,8,0,0],bold:true})] : [])
    ] : [
      heading('Let’s hear a little more',{color:teal,fontSize:21}),
      {text:words(record.rationale),margin:[0,8,0,10]},
      {text:'Next time, tell your teacher about something you did. Add one detail. You can start with “Yesterday I…”'}
    ]),
    block(heading('When we check again',{fontSize:13,margin:[0,16,0,5]}),...plan),
    block(heading('What this means',{fontSize:13,margin:[0,16,0,5]}),
      note('CEFR is a scale from A1 to C2. It stands for Common European Framework of Reference for Languages. This estimate uses AI and the written record of your lessons. It is not an official test. We can’t judge pronunciation or speed from text. We don’t test listening, reading or writing here.'))
  ];
}

function skills(record, compact=false) {
  return record.aspects.map(({area,detail},i) => block(
    compact ? rule(5,5) : rule(17,15),
    {columns:[
      {width:34, text:number(i+1),color:blue,bold:true,fontSize:15},
      {stack:[heading(areas[area],{fontSize:compact?13:15,margin:[0,0,0,5]}),{text:words(detail),fontSize:compact?11:12.5,lineHeight:1.2}]}
    ]}
  ));
}

function examples(record, earlier=false, single=false) {
  const entries = record.evidence.map((ref,index) => ({columns:[
    {width:103,stack:[
      {text:number(index+1),fontSize:15,bold:true,color:teal},
      note(date(ref.sessionId),{fontSize:10,margin:[0,4,0,0]}),note(ref.at,{fontSize:10})
    ]},
    {stack:[
      {...label('Automatic transcript'),color:muted,fontSize:8.5,characterSpacing:1},
      {text:'“' + words(ref.quote) + '”',color:muted,fontSize:11,lineHeight:1.18,margin:[0,3,0,6]},
      ...(ref.example ? [
        {text:'Try saying',color:blue,bold:true,fontSize:10.5},
        {text:ref.example,color:blue,bold:true,fontSize:13,lineHeight:1.16,margin:[0,1,0,4]}
      ] : []),
      {text:words(ref.note),fontSize:11,lineHeight:1.18,color:ink}
    ]}
  ]}));
  // Balance small groups so a final quotation rarely needs a page on its own.
  // Long entries can still flow onto a new page with their heading and warning.
  const pages = [];
  for (let start = 0; start < entries.length;) {
    const remaining = entries.length - start;
    const count = Math.ceil(remaining / Math.ceil(remaining / 4));
    pages.push(entries.slice(start, start + count));
    start += count;
  }
  return pages.map((group,page) => {
    const gap = single && page === pages.length-1 ? 9 : group.length < 4 ? 16 : 11;
    return {pageBreak:'before',table:{widths:['*'],headerRows:1,keepWithHeaderRows:1,dontBreakRows:true,
    body:[[{stack:[
      heading(earlier ? 'Earlier examples' : 'From your lessons'),
      note('Reviewed ' + date(record.assessedOn) + '     /     ' + range(record),{margin:[0,2,0,10]}),
      {text:'The transcript is automatic. It can get words wrong. A quote may have mistakes or sound unnatural. '
        + (record.focus ? 'Practice the blue example. It shows one natural way to say it.' : 'Ask your teacher how to say the idea naturally.'),
        color:ink,fontSize:11.5,lineHeight:1.2,margin:[0,0,0,3]}
    ]}],...group.map(entry=>[entry])]},
    layout:{hLineWidth:i=>i?0.6:0,hLineColor:()=>line,vLineWidth:()=>0,paddingLeft:()=>0,paddingRight:()=>0,
      paddingTop:i=>i?gap:0,paddingBottom:()=>gap}};
  });
}

function timeline(records) {
  const rows = records.map((row,index) => {
    const previous = records.slice(index+1).find(r=>r.state==='estimated');
    const comparison = !previous ? 'First saved estimate.' : range(row) === range(previous)
      ? 'Same estimate as ' + date(previous.assessedOn) + '.'
      : 'From ' + range(previous) + ' on ' + date(previous.assessedOn) + ' to ' + range(row) + '.';
    return [{text:date(row.assessedOn),bold:true,fontSize:11,color:ink},
      row.state === 'estimated' ?
        {stack:[{columns:[{width:65,text:range(row),color:blue,bold:true,fontSize:13},scale(row,true)]},
          note(comparison,{margin:[0,5,0,0]})]} :
        note('No new estimate. We kept any earlier level.',{bold:true,color:teal})];
  });
  return {pageBreak:records.length>1?'before':undefined,margin:[0,records.length>1?0:18,0,0],table:{widths:[115,'*'],headerRows:1,keepWithHeaderRows:1,dontBreakRows:true,
    body:[[{colSpan:2,stack:[heading('Level over time',{id:'history'}),
      note(records.length===1 && records[0].state==='estimated' ? 'This is your starting estimate. After your next review, you can compare the two.' : 'The newest review comes first. A different topic or more help in a lesson can change the estimate. One change alone can’t show all your progress.',{margin:[0,5,0,4]})]},{}],...rows]},
    layout:{vLineWidth:()=>0,hLineWidth:i=>i?0.7:0,hLineColor:()=>line,
      paddingLeft:()=>0,paddingRight:()=>0,paddingTop:i=>i?10:0,paddingBottom:()=>10}};
}

function earlierReview(r) {
  const estimated = r.state === 'estimated';
  return block(
    {...label('Review details'),margin:[0,10,0,4]},
    heading(date(r.assessedOn) + (estimated ? '    /    ' + range(r) : '    /    More conversation needed'),{fontSize:18}),
    note(lesson(r) + (estimated ? '    ·    ' + confidence(r) + '    ·    ' + lessons(r) : ''),{margin:[0,2,0,7]}),
    {text:words(r.rationale),fontSize:11.5,lineHeight:1.18,margin:[0,0,0,10]},
    ...practice(r,true)
  );
}

export function reportDefinition({cefr, schedule = {}, history}) {
  const records = [...history];
  // The retained estimate may appear *after* a newer inconclusive review.
  const current = records.find(r=>r.assessedOn===cefr.assessedOn && r.state===cefr.state && r.latestSessionId===cefr.latestSessionId);
  if (!current) records.push(cefr);
  records.sort((a,b)=>b.assessedOn.localeCompare(a.assessedOn));
  const content = overview(cefr,schedule);
  if (cefr.state === 'estimated') {
    content.push(heading('Four ways to practice',{pageBreak:'before',id:'skills'}),
      note('Reviewed ' + date(cefr.assessedOn) + '     /     ' + range(cefr),{margin:[0,3,0,4]}),
      ...skills(cefr),
      block(rule(20,16),heading('Try this with your teacher',{fontSize:15,color:teal,margin:[0,0,0,6]}),
        {text:'Choose one example on the next pages. Read the practice sentence aloud. Cover it and say the idea in your own words. Ask your teacher, “Does that sound natural?”',fontSize:12}),
      note('We look at what you say on your own. Reading aloud and repeating your teacher help you learn. We leave those parts out of the estimate.',{margin:[0,12,0,0]}),
      ...examples(cefr,false,records.length===1));
  }
  content.push(timeline(records));
  for (const r of records) {
    if (r === (current || cefr)) continue;
    content.push(earlierReview(r));
    if (r.state === 'estimated') content.push(...skills(r,true), ...examples(r,true));
  }
  return {
    info:{title:'Estimated CEFR level · ' + date(cefr.assessedOn),author:'English Ladder',subject:'Conversational English'},
    pageSize:'A4',pageMargins:[42,82,42,62],header,footer,content,
    defaultStyle:{font:'Roboto',fontSize:11.5,color:text,lineHeight:1.24}
  };
}

export function makeReport(pdfMake, data) {
  // Use the local stream so layout or font errors reject the same promise.
  return new Promise((resolve,reject) => {
    const stream = pdfMake.createPdf(reportDefinition(data)).getStream();
    const chunks = [];
    stream.on('data',chunk=>chunks.push(chunk));
    stream.on('error',reject);
    stream.on('end',()=>resolve(new Blob(chunks,{type:'application/pdf'})));
    stream.end();
  });
}
