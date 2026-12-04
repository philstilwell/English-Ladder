// Zoom summaries are source documents, separate from authored English feedback.
// Keep only an independently checked, omission-only copy; never interpret HTML.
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
