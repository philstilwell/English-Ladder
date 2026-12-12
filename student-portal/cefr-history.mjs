import { validateCefr } from './cefr.mjs';

const PREFIX = 'cefr:history:';
export const CEFR_HISTORY_PAGE_SIZE = 12;
export function validReviewDate(day) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return false;
  const date = new Date(day);
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === day;
}
export function validCefrHistoryCursor(value) {
  return value === null || /^\d{4}-\d{2}-\d{2}:[a-f0-9]{64}$/.test(value) && validReviewDate(value.slice(0, 10));
}

// Reading history never changes an estimate, a review reservation or a lesson.
// Full snapshots and storage cursors are reserved for the administrator route.
export async function cefrHistory(storage, before = null) {
  const rows = [...await storage.list({ prefix: PREFIX, reverse: true,
    limit: CEFR_HISTORY_PAGE_SIZE + 1, ...(before ? { end: PREFIX + before } : {}) })];
  const page = rows.slice(0, CEFR_HISTORY_PAGE_SIZE);
  const history = page.map(([, record]) => validateCefr(record));
  // Support an older saved estimate that predates the monthly history writer.
  // Keep its original date and do not create a new review merely by reading it.
  if (!before && !rows.length) {
    const current = await storage.get('cefr:current');
    if (current) history.push(validateCefr(current));
  }
  return { history, nextCursor: rows.length > CEFR_HISTORY_PAGE_SIZE ? page.at(-1)[0].slice(PREFIX.length) : null };
}

// Include only what the PDF displays. Keep session IDs, source lists,
// private storage keys and any unrelated fields out of student responses.
export function reportReview(record) {
  const { state, assessedOn, latestSessionId, rationale, lower, upper, confidence, sourceSessions, aspects, evidence } = record;
  const summary = { state, assessedOn, latestSessionId: latestSessionId.slice(0,10), rationale };
  return state === 'estimated' ? { ...summary, lower, upper, confidence, sessionCount: sourceSessions.length, aspects,
    evidence: evidence.map(({sessionId, at, quote, note}) => ({ sessionId: sessionId.slice(0,10), at, quote, note })) } : summary;
}
