// Lesson summaries are reviewed against the complete transcript. Old source
// copies remain readable, but new publications require the lesson format.
export const MAX_ZOOM_SUMMARY = 100000;
export async function zoomSummarySource(note) {
  const text = note?.generated_note_content;
  if (text == null || text === '') return null;
  if (typeof text !== 'string' || text.length > MAX_ZOOM_SUMMARY) throw Error('zoom_summary_invalid');
  if (!text.trim()) return null;
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(text)));
  return { text, sourceHash: [...new Uint8Array(bytes)].map(x => x.toString(16).padStart(2, '0')).join('') };
}
export function validateZoomSummary(value) {
  if (value?.kind === 'lesson') {
    if (typeof value.text !== 'string' || !value.text.trim() || value.text.length > 12000 ||
        !/^[a-f0-9]{64}$/.test(value.sourceHash || '') || !['esl','pronunciation'].includes(value.focus) ||
        !Array.isArray(value.evidence) || !value.evidence.length || value.evidence.length > 100 ||
        value.evidence.some(t => typeof t !== 'string' || !/^\d{2}:[0-5]\d:[0-5]\d$/.test(t)) ||
        Object.keys(value).some(k => !['kind','text','sourceHash','focus','evidence'].includes(k))) throw Error('zoom_summary_invalid');
    return { kind: 'lesson', text: value.text, sourceHash: value.sourceHash, focus: value.focus, evidence: [...new Set(value.evidence)] };
  }
  if (!value || typeof value.text !== 'string' || value.text.length > MAX_ZOOM_SUMMARY ||
      !/^[a-f0-9]{64}$/.test(value.sourceHash || '') || !Array.isArray(value.omissions) || value.omissions.length > 500 ||
      Object.keys(value).some(k => !['text', 'sourceHash', 'omissions'].includes(k))) throw Error('zoom_summary_invalid');
  let end = 0;
  const omissions = value.omissions.map(r => {
    if (!r || Object.keys(r).sort().join(',') !== 'end,start' || !Number.isSafeInteger(r.start) || !Number.isSafeInteger(r.end) ||
        r.start < end || r.end <= r.start || r.end > MAX_ZOOM_SUMMARY) throw Error('zoom_summary_invalid');
    end = r.end; return { start: r.start, end: r.end };
  });
  return { text: value.text, sourceHash: value.sourceHash, omissions };
}
export const summaryFocus = studentId => studentId === 'tk26' ? 'pronunciation' : 'esl';
export function visibleSummary(value) {
  return { text: value.text, ...(value.kind === 'lesson' ? { kind: 'lesson' } : {}) };
}
export function verifyLessonSummary(source, studentId, value, review) {
  if (review?.zoomSummaryChecked !== true || review?.lessonFocusChecked !== true || review?.confidentialNamesChecked !== true)
    throw Error('zoom_summary_review_required');
  const summary = validateZoomSummary(value);
  if (summary.kind !== 'lesson' || summary.sourceHash !== source.sourceHash || summary.focus !== summaryFocus(studentId) ||
      summary.evidence.some(t => !source.timestamps.includes(t))) throw Error('zoom_summary_changed');
  if (/https?:\/\/|<\/?[a-z]/i.test(summary.text)) throw Error('unsafe_content');
  return summary;
}
export function verifyZoomSummary(source, value, review) {
  if (!source) {
    if (value != null) throw Error('zoom_summary_changed');
    return;
  }
  if (review?.zoomSummaryChecked !== true) throw Error('zoom_summary_review_required');
  const copy = validateZoomSummary(value);
  if (copy.sourceHash !== source.sourceHash) throw Error('zoom_summary_changed');
  let cursor = 0, expected = '';
  for (const r of copy.omissions) {
    if (r.end > source.text.length) throw Error('zoom_summary_invalid');
    expected += source.text.slice(cursor, r.start); cursor = r.end;
  }
  expected += source.text.slice(cursor);
  if (copy.text !== expected) throw Error('zoom_summary_changed');
}
