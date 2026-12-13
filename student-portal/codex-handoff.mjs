// Operator-only handoff: Codex reads Zoom directly and sends reviewed results.
// No inference, raw transcript response, account administration, or login access.
import { readTranscript, sessionId } from './server-quiz-model.mjs';
import { validateFeedback } from './feedback.mjs';
import { validateAssessment, assessmentReferences } from './assessment.mjs';
import { CATCH_UP_LOOKBACK, RECHECK_DELAY, runDate, sourceVersion, preparationState, delayedSource, catchUpWarnings, lessonWindow, endedInWindow, pastMeeting } from './codex-nightly.mjs';
import { codexCefr } from './codex-cefr.mjs';
import { verifyLessonSummary, summaryFocus } from './zoom-summary.mjs';
const enc = new TextEncoder();
// Codex reads complete sources in bounded chunks; the inactive server-AI path keeps its smaller default.
const DAILY_TRANSCRIPT_MAX_CHARS = 1000000;
const json = (data, status = 200) => Response.json(data, { status });
export const canonical = value => JSON.stringify(sort(value));
function sort(value) {
  if (Array.isArray(value)) return value.map(sort);
  if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map(k => [k, sort(value[k])]));
  return value;
}
export const digest = async value => [...new Uint8Array(await crypto.subtle.digest('SHA-256', enc.encode(canonical(value))))].map(x => x.toString(16).padStart(2, '0')).join('');
export async function codexAuthorized(request, env) {
  const token = request.headers.get('Authorization')?.replace(/^Bearer /, '');
  if (env.LESSON_PROCESSOR !== 'codex' || !/^[a-f0-9]{64}$/.test(env.CODEX_HANDOFF_SECRET || '') ||
      !/^[a-f0-9]{64}$/.test(token || '') || request.headers.has('Origin') || request.headers.has('Sec-Fetch-Site')) return false;
  const key = await crypto.subtle.importKey('raw', enc.encode(env.CODEX_HANDOFF_SECRET), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
  const expected = await crypto.subtle.sign('HMAC', key, enc.encode(env.CODEX_HANDOFF_SECRET));
  return crypto.subtle.verify('HMAC', key, expected, enc.encode(token));
}
async function prepared(c, id, catchUp, summaryRepair = false, window = null) {
  if (!/^[a-f0-9]{64}$/.test(id || '')) throw new Error('invalid_job');
  const key = 'job:' + id, job = await c.storage.get(key);
  if (!job || job.status === 'ignored' || job.status === 'skipped' && !catchUp) throw new Error('job_unavailable');
  // An explicit operator request may include one exact pre-activation lesson.
  // It never changes the account cutoff or authorizes any other source.
  if (catchUp && (typeof catchUp !== 'object' || Array.isArray(catchUp) ||
      Object.keys(catchUp).sort().join(',') !== 'noteId,startedAt,studentId' ||
      catchUp.noteId !== job.noteId || !/^[a-z0-9-]{2,40}$/.test(catchUp.studentId || '') ||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(catchUp.startedAt || ''))) throw new Error('invalid_catch_up');
  const students = await c.students();
  if (job.studentId && !students[job.studentId]) throw new Error('student_changed');
  if (catchUp && (!students[catchUp.studentId] || job.studentId && job.studentId !== catchUp.studentId)) throw new Error('student_changed');
  let context = job.studentId ? await c.portal(job.studentId, '/automation/context') : null;
  const known = context?.sourceNotes.find(s => s.noteId === job.noteId);
  if (summaryRepair && (!known || !context.publishedSessions.includes(known.id))) throw new Error('job_unavailable');
  if (!summaryRepair && known && context.publishedSessions.includes(known.id)) {
    await c.saveJob(key, { ...job, status: 'published', sessionId: known.id, lastError: null, modelIssue: null, modelStage: null, phase: null, recoveryAt: null });
    return { duplicate: true, studentId: job.studentId, sessionId: known.id };
  }
  // Recheck the actual end before requesting any transcript, even for a job
  // delivered by webhook, queued in an earlier run or retried after midnight.
  const meeting = await pastMeeting(c, job.meetingId);
  const start = Date.parse(meeting.start_time), end = Date.parse(meeting.end_time);
  if (catchUp && catchUp.startedAt !== meeting.start_time) throw new Error('invalid_catch_up');
  if (window && Number.isFinite(end) && !endedInWindow(meeting.end_time, window)) {
    return { skipped: true, outsideWindow: true };
  }
  if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start || end > Date.now() - 900000 ||
      Date.parse(job.modifiedAt) > Date.now() - 900000 || job.sourceEventAt > Date.now() - 900000) throw new Error('meeting_pending');
  const note = await c.zoom('/my_notes/notes/' + encodeURIComponent(job.noteId) + '/content?include=transcript');
  const transcript = readTranscript(note, students, { maxChars: DAILY_TRANSCRIPT_MAX_CHARS });
  if (job.studentId && job.studentId !== transcript.studentId) throw new Error('student_changed');
  if (catchUp && catchUp.studentId !== transcript.studentId) throw new Error('student_changed');
  if (start < Date.parse(transcript.student.startAfter) && !catchUp && !summaryRepair) {
    context ||= await c.portal(transcript.studentId, '/automation/context');
    const published = context.sourceNotes.find(s => s.noteId === job.noteId && context.publishedSessions.includes(s.id));
    if (published) {
      await c.saveJob(key, { ...job, studentId: transcript.studentId, sessionId: published.id, status: 'published', lastError: null, skipReason: null });
      return { duplicate: true, studentId: transcript.studentId, sessionId: published.id };
    }
    await c.checkSource(key, job);
    if (canonical((await c.students())[transcript.studentId]) !== canonical(transcript.student)) throw new Error('student_changed');
    const approvalRequired = start >= Date.parse(transcript.student.startAfter) - CATCH_UP_LOOKBACK;
    await c.saveJob(key, { ...job, studentId: transcript.studentId, startedAt: meeting.start_time, endedAt: meeting.end_time, status: 'skipped', lastError: null,
      skipReason: approvalRequired ? 'catch_up_required' : 'before_activation' });
    return { skipped: true, approvalRequired, studentId: transcript.studentId, startedAt: meeting.start_time };
  }
  context ||= await c.portal(transcript.studentId, '/automation/context');
  const sid = sessionId(meeting.start_time, transcript.student.timeZone);
  if (summaryRepair ? known.id !== sid : context.publishedSessions.includes(sid)) throw new Error('source_changed');
  const currentFeedback = summaryRepair ? await c.portal(transcript.studentId, '/' + sid) : null;
  if (summaryRepair && currentFeedback?.source.noteId !== job.noteId) throw new Error('source_changed');
  const { segments } = transcript;
  const source = { noteId: job.noteId, sourceHash: await digest(note.transcript), segmentCount: segments.length,
    coverageStart: segments[0].at, coverageEnd: segments.reduce((m,s) => s.end > m ? s.end : m, ''),
    timestamps: [...new Set(segments.map(s => s.at))] };
  const learnerIds = note.transcript.speakers.filter(s => transcript.student.zoomNames.some(n => n.toLowerCase() === s.display_name.toLowerCase())).map(s => s.speaker_id);
  const instructorNames = JSON.parse(c.env.ZOOM_INSTRUCTOR_NAMES || '["Phil","Phil Stilwell"]');
  const instructorIds = note.transcript.speakers.filter(s => instructorNames.some(n => n.toLowerCase() === s.display_name.toLowerCase())).map(s => s.speaker_id);
  const snapshot = { sourceHash: source.sourceHash, ...(summaryRepair ? { currentFeedback } : {}), student: transcript.student, priorAssessment: context.assessment,
    attempts: context.attempts, meeting: { start_time: meeting.start_time, end_time: meeting.end_time }, ...(catchUp ? { catchUp } : {}) };
  const nextJob = { ...job, studentId: transcript.studentId, sessionId: sid, startedAt: meeting.start_time, endedAt: meeting.end_time, lastError: null };
  await c.checkSource(key, job);
  if (canonical((await c.students())[transcript.studentId]) !== canonical(transcript.student)) throw new Error('student_changed');
  if (!summaryRepair) await c.saveJob(key, nextJob);
  return { id, studentId: transcript.studentId, student: { firstName: transcript.student.firstName, timeZone: transcript.student.timeZone },
    sessionId: sid, meeting: snapshot.meeting, source, summaryFocus: summaryFocus(transcript.studentId), speakerRoles: { learnerIds, instructorIds },
    ...(summaryRepair ? { currentFeedback } : {}),
    snapshotHash: await digest(snapshot), context: { assessment: context.assessment, attempts: context.attempts }, ...(catchUp ? { catchUp } : {}),
    _job: nextJob, _student: transcript.student };
}
function validateOutput(input, p) {
  const records = input.records;
  if (input.review?.approved !== true || input.review?.fullTranscript !== true || input.review?.independent !== true ||
      !Array.isArray(records?.feedback) || records.feedback.length !== 1 || !Array.isArray(records.quizzes) || records.quizzes.length !== 1) throw new Error('content_review_failed');
  const f = validateFeedback(records.feedback[0], p.sessionId), a = validateAssessment(records.assessment);
  verifyLessonSummary(p.source, p.studentId, f.zoomSummary, input.review);
  const q = validateAssessment({ ...a, quiz: records.quizzes[0].quiz }).quiz;
  if (f.source.noteId !== p.source.noteId || f.source.segmentCount !== p.source.segmentCount ||
      f.source.coverageStart !== p.source.coverageStart || f.source.coverageEnd !== p.source.coverageEnd ||
      Date.parse(f.startedAt) !== Date.parse(p.meeting.start_time) || f.timeZone !== p.student.timeZone ||
      q?.questions.length !== 7 || q.generatedForSession !== p.sessionId || canonical(q) !== canonical(a.quiz) || a.plan.some(x => !x.aiPrompt)) throw new Error('invalid_evidence');
  const times = new Set(p.source.timestamps);
  const priorRefs = new Set((p.context.assessment ? assessmentReferences(p.context.assessment) : []).map(r => r.sessionId + ':' + r.at));
  const validRef = r => r.sessionId === p.sessionId ? times.has(r.at) : priorRefs.has(r.sessionId + ':' + r.at);
  if ([...f.strengths, ...f.focus, ...f.vocabulary].some(x => !times.has(x.at)) || !assessmentReferences(a).some(r => r.sessionId === p.sessionId) || assessmentReferences(a).some(r => !validRef(r))) throw new Error('invalid_evidence');
  const evidence = records.quizzes[0].evidence;
  if (!Array.isArray(evidence) || evidence.length !== 7 || evidence.some((e,i) => e.questionIndex !== i || !e.references?.length || e.references.some(r => !validRef(r))) ||
      evidence.filter(e => e.references.some(r => r.sessionId === p.sessionId)).length < 4) throw new Error('invalid_evidence');
  const { zoomSummary: _summary, ...englishFeedback } = f;
  if (/https?:\/\/|mynotes\.zoom|<\/?[a-z]|\bCEFR\b|\b[ABC][12]\b/i.test(JSON.stringify({ f: englishFeedback, a }))) throw new Error('unsafe_content');
  return { feedback: [f], assessment: a, quizzes: [{ quiz: q, evidence }], priorAssessment: p.context.assessment };
}
// Each response covers part of ONE reserved search. Only the coordinator may
// choose the window, cursors or meeting IDs. The operator gets a one-use handle.
const discoveryBatch = 24; // Leave space for authentication and maintenance.
async function discoveryPage(c, action, input) {
  const nightly = action === 'nightly-discover';
  if ('checkOnly' in input && (nightly || input.checkOnly !== true)) throw new Error('discovery_incomplete');
  const checkOnly = !nightly && input.checkOnly === true;
  const key = nightly ? 'nightly-search-page' : checkOnly ? 'check-search-page' : 'operator-search-page';
  const day = runDate(), now = Date.now();
  let reservation = nightly ? await c.storage.get('codex-discovery') : null;
  let pending;
  if ('continuation' in input) {
    pending = await c.storage.get(key);
    if (!pending || pending.token !== input.continuation || pending.expiresAt <= now ||
        (nightly && (reservation?.runDate !== day || pending.day !== day || pending.checks !== reservation.checks))) {
      throw new Error('discovery_incomplete');
    }
    // Consume before any Zoom request. On an interruption keep the checkpoint
    // unchanged and use only the already authorized follow-up.
    await c.storage.delete(key);
  } else {
    if (nightly) {
      const first = reservation?.runDate !== day;
      if (!first && !(reservation.checks === 1 && Date.parse(reservation.recheckAt) <= now)) return null;
      const window = first ? lessonWindow(now) : reservation.window || lessonWindow(Date.parse(reservation.recheckAt) - RECHECK_DELAY);
      reservation = { runDate: day, window, checks: first ? 1 : 2,
        recheckAt: first ? new Date(now + RECHECK_DELAY).toISOString() : null };
      await c.storage.put({ 'codex-discovery': reservation });
    }
    await c.storage.delete(key);
    if (!checkOnly) {
      await c.pruneTranscripts();
      await c.storage.put({ 'retention-error': null });
    }
  }
  const students = await c.students();
  const roster = await digest(students);
  if (pending && pending.roster !== roster) throw new Error('student_changed');
  let result;
  if (Object.keys(students).length) {
    if (!pending) {
      await c.accessToken();
      if (!checkOnly) await c.refreshDirectory();
    }
    const window = nightly ? reservation.window : checkOnly ? pending?.state.window || lessonWindow(now) : undefined;
    result = await c.discover({ state: pending?.state, limit: discoveryBatch, checkOnly, window });
    if (result?.state) {
      const token = crypto.randomUUID();
      const next = { token, day, checks: reservation?.checks, roster, state: result.state,
        expiresAt: pending?.expiresAt ?? now + RECHECK_DELAY };
      if (enc.encode(JSON.stringify(next)).length > 120000) throw new Error('discovery_incomplete');
      await c.storage.put({ [key]: next });
      return json({ continuation: token });
    }
  }
  if (checkOnly) return json({ checkOnly: true, window: result?.window || lessonWindow(now), stats: result?.stats || null, recentMatches: result?.recentMatches || [] });
  if (nightly) await c.storage.put({ 'codex-discovery': { ...reservation, eligibleMeetings: result?.stats?.eligible ?? 0 } });
  const at = new Date().toISOString();
  await c.storage.put({ 'last-check': at, 'connection-error': null, 'last-codex-check': at });
  return null;
}

export async function codexHandoff(c, action, input) {
  if (c.env.LESSON_PROCESSOR !== 'codex' || c.env.AUTOMATION_ENABLED === 'true') return json({ error: 'codex_not_enabled' }, 409);
  const lease = crypto.randomUUID();
  const locked = await c.storage.transaction(async txn => {
    if ((await txn.get('run-lock'))?.until > Date.now()) return false;
    await txn.put({ 'run-lock': { lease, until: Date.now() + 900000 } }); return true;
  });
  if (!locked) return json({ error: 'busy' }, 409);
  try {
    if (action.startsWith('cefr-')) return await codexCefr(c, action, input, { digest, canonical });
    if (['summary-prepare','summary-publish'].includes(action)) {
      const p = await prepared(c, input.id, null, true);
      if (action === 'summary-prepare') { const { _job, _student, ...result } = p; return json(result); }
      if (input.snapshotHash !== p.snapshotHash) return json({ error: 'source_or_history_changed' }, 409);
      if (input.review?.approved !== true || input.review?.fullTranscript !== true || input.review?.independent !== true)
        throw new Error('content_review_failed');
      if (input.review.recordsHash !== await digest(input.summary)) return json({ error: 'reviewed_content_changed' }, 409);
      const summary = verifyLessonSummary(p.source, p.studentId, input.summary, input.review);
      await c.checkSource('job:' + input.id, p._job);
      if (canonical((await c.students())[p.studentId]) !== canonical(p._student)) throw new Error('student_changed');
      await c.portal(p.studentId, '/automation/summary', { sessionId: p.sessionId, priorFeedback: p.currentFeedback, summary });
      const saved = await c.portal(p.studentId, '/' + p.sessionId);
      if (canonical(saved) !== canonical({ ...p.currentFeedback, zoomSummary: summary })) throw new Error('publish_failed');
      return json({ ok: true, verified: true, studentId: p.studentId, sessionId: p.sessionId, summaryHash: await digest(summary), onlySummaryChanged: true });
    }
    // Cancel the obsolete one-time AI alarm as part of the explicit migration.
    const search = action === 'discover' || action === 'nightly-discover';
    const recovery = search && (input.checkOnly || input.continuation) ? null : await c.storage.get('recovery-once');
    if (recovery?.status === 'queued') {
      await c.storage.deleteAlarm();
      await c.storage.put({ 'recovery-once': { ...recovery, status: 'cancelled', reason: 'codex_migration' } });
      const key = 'job:' + recovery.id, job = await c.storage.get(key);
      if (job) await c.saveJob(key, { ...job, recoveryAt: null, nextAt: 0, ...(job.lastError === 'recovery_scheduled' ? { lastError: null } : {}) });
    }
    if (search) {
      const page = await discoveryPage(c, action, input);
      if (page) return page;
    }
    if (['discover', 'nightly-discover', 'queue'].includes(action)) {
      const discovery = await c.storage.get('codex-discovery');
      const window = action !== 'discover' && discovery?.runDate === runDate() ? discovery.window : null;
      const jobs = [...await c.storage.list({ prefix: 'job:' })].filter(([,j]) => !window || endedInWindow(j.endedAt, window));
      return json({ processor: 'codex', serverAI: false, discovery: discovery?.runDate === runDate() ? discovery : null,
        catchUpRequired: (await catchUpWarnings(c, jobs)).map(w => ({ ...w, noteId: jobs.find(([k]) => k === 'job:' + w.id)[1].noteId })),
        jobs: jobs.filter(([,j]) => ['pending','needs_attention'].includes(j.status)).map(([k,j]) => ({ id: k.slice(4), noteId: j.noteId, status: j.status, startedAt: j.startedAt || null, endedAt: j.endedAt || null, error: j.lastError || null, notedStudentId: j.notedStudentId || null, operatorNote: j.operatorNote || '', ...preparationState(j) })) });
    }
    if (!['prepare','nightly-prepare','publish'].includes(action)) return json({ error: 'not_found' }, 404);
    let window;
    if (action === 'nightly-prepare') {
      if (input.catchUp) throw new Error('invalid_catch_up');
      if (!/^[a-f0-9]{64}$/.test(input.id || '')) throw new Error('invalid_job');
      const key = 'job:' + input.id, job = await c.storage.get(key);
      if (!job || !['pending','needs_attention'].includes(job.status)) throw new Error('job_unavailable');
      const reservation = await c.storage.get('codex-discovery');
      window = reservation?.runDate === runDate() && reservation.window || lessonWindow();
      if (Number.isFinite(Date.parse(job.endedAt)) && !endedInWindow(job.endedAt, window)) return json({ skipped: true, outsideWindow: true });
      const state = preparationState(job);
      if (state.waiting || state.deferred) return json(state);
      // Reserve before reading Zoom, so a resumed/interrupted run cannot loop.
      await c.saveJob(key, { ...job, codexCheck: { runDate: runDate(), checks: job.codexCheck?.runDate === runDate() ? job.codexCheck.checks + 1 : 1,
        sourceVersion: sourceVersion(job), retryAt: null } });
    }
    const p = await prepared(c, input.id, input.catchUp, false, window);
    if (p.duplicate || p.skipped) return json(p);
    if (['prepare','nightly-prepare'].includes(action)) { const { _job, _student, ...result } = p; return json(result); }
    if (input.snapshotHash !== p.snapshotHash) return json({ error: 'source_or_history_changed' }, 409);
    if (input.review?.recordsHash !== await digest(input.records)) return json({ error: 'reviewed_content_changed' }, 409);
    const output = validateOutput(input, p);
    await c.checkSource('job:' + input.id, p._job);
    if (canonical((await c.students())[p.studentId]) !== canonical(p._student)) throw new Error('student_changed');
    const saved = await c.portal(p.studentId, '/learning-import', output);
    const after = await c.portal(p.studentId, '/automation/context');
    if (!after.publishedSessions.includes(p.sessionId)) throw new Error('publish_failed');
    const check = await c.portal(p.studentId, '/' + p.sessionId);
    if (canonical(check) !== canonical(output.feedback[0])) throw new Error('publish_failed');
    if (saved.currentUpdated && canonical(after.assessment) !== canonical(output.assessment)) throw new Error('publish_failed');
    for (const before of p.context.attempts) {
      const now = after.attempts.find(a => a.id === before.id);
      if (!now || before.answers.some((answers,i) => answers.some((v,j) => now.answers[i]?.[j] !== v))) throw new Error('publish_failed');
    }
    await c.saveJob('job:' + input.id, { ...p._job, status: 'published', publishedAt: new Date().toISOString(), publisher: 'codex',
      lastError: null, modelIssue: null, modelStage: null, phase: null, recoveryAt: null });
    return json({ ok: true, verified: true, sessionId: p.sessionId, questions: 7, preservedAttempts: p.context.attempts.length });
  } catch (error) {
    const allowed = ['invalid_catch_up','invalid_job','job_unavailable','student_changed','other_student','ambiguous_student','meeting_reference_missing','meeting_pending','source_changed','transcript_unusable','transcript_too_large','invalid_evidence','content_review_failed','unsafe_content','publish_failed','zoom_reconnect','zoom_unavailable','discovery_incomplete'];
    const code = /too many subrequests/i.test(error.message) ? 'zoom_request_limit'
      : [...allowed, 'zoom_summary_invalid', 'zoom_summary_changed', 'zoom_summary_review_required'].includes(error.message) ? error.message : 'handoff_failed';
    let retryAt = null;
    if (['prepare','nightly-prepare','publish'].includes(action) && /^[a-f0-9]{64}$/.test(input.id || '')) {
      const key = 'job:' + input.id, job = await c.storage.get(key);
      if (job && !['ignored','published','skipped'].includes(job.status)) {
        retryAt = action === 'nightly-prepare' && delayedSource(code) && job.codexCheck?.checks === 1 ? new Date(Date.now() + RECHECK_DELAY).toISOString() : null;
        await c.saveJob(key, { ...job, lastError: code === 'other_student' ? 'student_not_matched' : code,
          ...(action === 'nightly-prepare' && job.codexCheck ? { codexCheck: { ...job.codexCheck, retryAt } } : {}),
          status: ['other_student','ambiguous_student'].includes(code) || code === 'meeting_reference_missing' && !retryAt ? 'needs_attention' : 'pending' });
      }
    }
    if (action === 'nightly-prepare' && delayedSource(code)) return json({ error: code, waiting: Boolean(retryAt), retryAt, deferred: !retryAt });
    return json({ error: code }, 409);
  } finally {
    await c.storage.transaction(async txn => { if ((await txn.get('run-lock'))?.lease === lease) await txn.delete('run-lock'); });
  }
}
