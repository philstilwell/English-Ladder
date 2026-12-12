import { validateCefr, withLearnerText } from './cefr.mjs';
import { transcriptHash } from './transcript-cache.mjs';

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
  return { history: await Promise.all(history.map(record => learnerReview(storage,record))),
    nextCursor: rows.length > CEFR_HISTORY_PAGE_SIZE ? page.at(-1)[0].slice(PREFIX.length) : null };
}

// Earlier reviews remain immutable. Match each separately saved rewrite to
// the entire original review, including the order and text of its examples.
export const reviewDigest = record => transcriptHash(JSON.stringify(validateCefr(record)));
export async function learnerReview(storage, record) {
  if (record?.state !== 'estimated' || record.focus) return record;
  const saved = await storage.get('cefr:learner:' + record.assessedOn);
  if (!saved || saved.digest !== await reviewDigest(record)) return record;
  return withLearnerText(record,saved.writing);
}

// Add learner wording once to an existing estimate. A retry cannot replace an
// earlier edit, change sharing, create a new estimate or alter its evidence.
export async function addLearnerText(txn, input) {
  const invalid = () => Response.json({error:'Check the report wording and review date.'},{status:400});
  const conflict = () => Response.json({error:'The review changed or already has learner wording.'},{status:409});
  if (!validReviewDate(input?.day) || !/^[a-f0-9]{64}$/.test(input.digest)) return invalid();
  const key = 'cefr:learner:' + input.day;
  const rows = await txn.list({prefix:PREFIX + input.day + ':',limit:2});
  const source = rows.size ? [...rows.values()][0] : await txn.get('cefr:current');
  if (rows.size > 1 || source?.assessedOn !== input.day || source.state !== 'estimated' || source.focus ||
      await reviewDigest(source) !== input.digest) return conflict();
  let revised;
  try { revised = withLearnerText(validateCefr(source),input.writing); } catch { return invalid(); }
  const { rationale, focus, practice, aspects } = revised;
  const writing = {rationale,focus,practice,aspects,evidence:revised.evidence.map(({example,note})=>({example,note}))};
  const saved = { digest:input.digest, writing };
  const prior = await txn.get(key);
  if (prior && JSON.stringify(prior)!==JSON.stringify(saved)) return conflict();
  if (!prior) await txn.put({[key]:saved});
  return Response.json({saved:true,day:input.day,examples:writing.evidence.length});
}

// Include only what the PDF displays. Keep session IDs, source lists,
// private storage keys and any unrelated fields out of student responses.
export function reportReview(record) {
  const { state, assessedOn, latestSessionId, rationale, lower, upper, confidence, sourceSessions, aspects, evidence } = record;
  const summary = { state, assessedOn, latestSessionId: latestSessionId.slice(0,10), rationale };
  return state === 'estimated' ? { ...summary, lower, upper, confidence, sessionCount: sourceSessions.length, aspects,
    ...(record.focus ? {focus:record.focus,practice:record.practice} : {}),
    evidence: evidence.map(({sessionId, at, quote, note, example}) => ({ sessionId: sessionId.slice(0,10), at, quote, note,
      ...(example ? {example} : {}) })) } : summary;
}
