// Construct only from the authenticated CEFR responses. Neither the account record
// nor the original transcript belongs in this module or the PDF metadata.
const levels = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'];
const areas = { range: 'Vocabulary and sentence range', accuracy: 'Grammar control',
  coherence: 'Connecting ideas', interaction: 'Conversation skills' };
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
  return 'Evidence from ' + count + (count === 1 ? ' lesson' : ' lessons');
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
    note('Provisional CEFR estimate', {fontSize:9}),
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

function overview(record, schedule) {
  const estimated = record.state === 'estimated';
  const plan = [
    {text:'Review schedule',fontSize:13,bold:true,color:ink,margin:[0,0,0,5]},
    note('The first estimate uses two recorded lessons. Monthly reviews use the latest four available transcripts, with at least two required.'),
  ];
  if (Number.isInteger(schedule.availableSessions)) plan.push(note('Published lesson sources available: ' + schedule.availableSessions + '.', {margin:[0,4,0,0]}));
  if (schedule.nextReviewOn) plan.push(note('Next review from ' + date(schedule.nextReviewOn) + ', when new session evidence is available.', {bold:true,color:blue,margin:[0,4,0,0]}));
  return [
    heading('Estimated CEFR level',{fontSize:30}),
    note('Reviewed ' + date(record.assessedOn) + '     /     ' + lesson(record),{margin:[0,3,0,21],fontSize:11}),
    ...(estimated ? [
      {columns:[{width:156,text:range(record),fontSize:41,lineHeight:1,bold:true,color:blue},
        {stack:[scale(record)],margin:[0,9,0,0]}]},
      {text:confidence(record) + '    ·    ' + lessons(record),color:teal,bold:true,margin:[0,4,0,0]}
    ] : [heading('More evidence needed',{color:teal,fontSize:21})]),
    ...(estimated && schedule.lastReviewState === 'insufficient' ?
      [note('The latest review had too little reliable evidence. The earlier estimate is retained.',{margin:[0,8,0,0],bold:true})] : []),
    rule(20,19),
    heading('What the lessons show',{fontSize:16,margin:[0,0,0,7]}),
    {text:words(record.rationale),margin:[0,0,0,20]},
    block(inset(plan)),
    block(heading('How to read this report',{fontSize:13,margin:[0,20,0,5]}),
      note('CEFR is the Common European Framework of Reference for Languages, from A1 to C2. This is an AI-assisted estimate of conversational English from lesson transcripts, not a formal test result. It does not assess pronunciation, spoken pace, reading, writing, or listening independently.'))
  ];
}

function skills(record, compact=false) {
  return record.aspects.map(({area,detail},i) => block(
    compact ? rule(7,6) : rule(16,15),
    {columns:[
      {width:40, text:number(i+1),color:blue,bold:true,fontSize:15},
      {stack:[heading(areas[area],{fontSize:14,margin:[0,0,0,5]}),{text:words(detail),fontSize:compact?10.75:11.5,lineHeight:compact?1.15:1.24}]}
    ]}
  ));
}

function examples(record, earlier=false) {
  const entries = record.evidence.map(ref => ({columns:[
    {width:108,stack:[
      {text:date(ref.sessionId),fontSize:10.5,color:teal,bold:true},
      note('Transcript',{fontSize:9,margin:[0,4,0,0]}),note(ref.at,{fontSize:9})
    ]},
    {stack:[
      {text:'“' + words(ref.quote) + '”',color:ink,fontSize:11.5,bold:true,lineHeight:1.16},
      note(words(ref.note),{margin:[0,5,0,0],fontSize:10.5})
    ]}
  ]}));
  // An example, its lesson date and its explanation always move together.
  return {pageBreak:earlier?undefined:'before',margin:[0,earlier?18:0,0,0],table:{widths:['*'],headerRows:1,keepWithHeaderRows:1,dontBreakRows:true,
    body:[[{stack:[heading('Supporting learner examples'),note('Reviewed ' + date(record.assessedOn) + '     /     ' + range(record),{margin:[0,3,0,6]})]}],
      ...entries.map(entry=>[entry])]},
    layout:{hLineWidth:i=>i?0.6:0,hLineColor:()=>line,vLineWidth:()=>0,paddingLeft:()=>0,paddingRight:()=>0,
      paddingTop:i=>i?11:0,paddingBottom:()=>11}};
}

function timeline(records) {
  const rows = records.map((row,index) => {
    const previous = records.slice(index+1).find(r=>r.state==='estimated');
    const comparison = !previous ? 'First saved estimate.' : range(row) === range(previous)
      ? 'Same estimated range as ' + date(previous.assessedOn) + '.'
      : 'From ' + range(previous) + ' on ' + date(previous.assessedOn) + ' to ' + range(row) + '.';
    return [{text:date(row.assessedOn),bold:true,fontSize:11,color:ink},
      row.state === 'estimated' ?
        {stack:[{columns:[{width:65,text:range(row),color:blue,bold:true,fontSize:13},scale(row,true)]},
          note(comparison,{margin:[0,5,0,0]})]} :
        note('No new level assigned. Any earlier estimate stays in place.',{bold:true,color:teal})];
  });
  return {pageBreak:records.length>1?'before':undefined,margin:[0,records.length>1?0:18,0,0],table:{widths:[115,'*'],headerRows:1,keepWithHeaderRows:1,dontBreakRows:true,
    body:[[{colSpan:2,stack:[heading('Level over time',{id:'history'}),
      note(records.length===1 && records[0].state==='estimated' ? 'This is the starting estimate. Changes will appear after later monthly reviews.' : 'Each range reflects the evidence available on that date. The newest review appears first. Changes are not test scores.',{margin:[0,5,0,4]})]},{}],...rows]},
    layout:{vLineWidth:()=>0,hLineWidth:i=>i?0.7:0,hLineColor:()=>line,
      paddingLeft:()=>0,paddingRight:()=>0,paddingTop:i=>i?10:0,paddingBottom:()=>10}};
}

function earlierReview(r) {
  const estimated = r.state === 'estimated';
  return block(
    {...label('Review details'),margin:[0,16,0,4]},
    heading(date(r.assessedOn) + (estimated ? '    /    ' + range(r) : '    /    More evidence needed'),{fontSize:18}),
    note(lesson(r) + (estimated ? '    ·    ' + confidence(r) + '    ·    ' + lessons(r) : ''),{margin:[0,2,0,7]}),
    {text:words(r.rationale),fontSize:11,lineHeight:1.18}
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
    content.push(heading('Language skills',{pageBreak:'before',id:'skills'}),
      note('Reviewed ' + date(cefr.assessedOn) + '     /     ' + range(cefr),{margin:[0,3,0,4]}),
      ...skills(cefr), examples(cefr));
  }
  content.push(timeline(records));
  for (const r of records) {
    if (r === (current || cefr)) continue;
    content.push(earlierReview(r));
    if (r.state === 'estimated') content.push(...skills(r,true), examples(r,true));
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
