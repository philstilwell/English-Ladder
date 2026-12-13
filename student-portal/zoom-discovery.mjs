import { CATCH_UP_LOOKBACK, endedInWindow, pastMeeting } from './codex-nightly.mjs';

export const noteIdValid = id => typeof id === 'string' && /^[\w-]{10,80}$/.test(id);
const manualOverlap = 2 * 86400000;
// Zoom's instance index sometimes supplies only a start. A Zoom meeting
// can last up to 30 hours (Zoom KB0067966). This only narrows metadata
// probes. Never manufacture an end time from a start or planned duration.
const maxMeetingLength = 30 * 3600000;
const final = job => ['published', 'ignored', 'skipped'].includes(job?.status);
const incomplete = () => { throw new Error('discovery_incomplete'); };
const add = (items, value) => { if (!items.includes(value)) items.push(value); };

async function start(c, owner, window) {
  // Earlier lessons can only trigger an approval warning. Preparation still
  // enforces each active student's own cutoff and verifies the actual meeting.
  const students = Object.values(await c.students());
  const cutoff = Math.min(...students.map(s => Date.parse(s.startAfter))) -
    (c.env.LESSON_PROCESSOR === 'codex' ? CATCH_UP_LOOKBACK : 0);
  if (!Number.isFinite(cutoff)) incomplete();
  const base = { ownerId: owner.userId, cutoff, cursors: [], rooms: owner.pmi ? [String(owner.pmi)] : [], instances: [],
    stats: { requests: 0, files: 0, rooms: 0, eligible: 0, checked: 0, notes: 0 } };
  const jobs = [...(await c.storage.list({ prefix: 'job:' })).values()].filter(j => !final(j));
  if (window) {
    // Start from actual meetings. A newly edited file cannot establish when
    // its lesson ended. Also handle signed Zoom events outside indexed rooms.
    const since = Date.parse(window.from), until = Date.parse(window.through);
    const candidates = jobs.filter(j => j.meetingId && (Number.isFinite(Date.parse(j.endedAt)) ? endedInWindow(j.endedAt, window)
      : (j.sourceEventAt || j.receivedAt) >= since));
    for (const job of candidates) {
      if (!base.instances.some(m => m.uuid === job.meetingId)) {
        base.instances.push({ uuid: job.meetingId, start_time: job.startedAt || null });
      }
    }
    return { ...base, phase: 'rooms', window, since, until };
  }
  // Historical operator discovery is separate from the automatic check.
  const checkpoint = await c.storage.get('discovery-since');
  const since = checkpoint ? Math.max(cutoff, Date.parse(checkpoint)) : cutoff;
  if (!Number.isFinite(since)) incomplete();
  return {
    ...base, since, until: Date.now(), phase: 'files',
    watch: jobs.filter(j => j.meetingId && j.lastError === 'transcript_unusable').map(j => j.meetingId),
    // A previous partial search may have found notes without meeting details.
    recover: jobs.some(j => !j.meetingId || j.lastError === 'meeting_reference_missing'),
    missing: []
  };
}

// Every Zoom list uses the same rule: finish its pages, or fail without
// advancing the time window. One cursor history per list, including on resume.
function more(s, result) {
  const token = result.next_page_token;
  if (!token) { s.cursors = []; return false; }
  if (typeof token !== 'string' || s.cursors.includes(token)) incomplete();
  s.cursors.push(token);
  return true;
}

async function foundFile(c, hash, s, noteId, checkOnly) {
  if (!noteIdValid(noteId)) incomplete();
  const key = 'job:' + await hash(noteId);
  const prior = await c.storage.get(key);
  if (final(prior)) return;
  if (prior?.meetingId) add(s.watch, prior.meetingId);
  else add(s.missing, noteId);
  if (checkOnly) return;
  if (!prior) {
    await c.storage.put({ [key]: { noteId, receivedAt: Date.now(), nextAt: 0, status: 'pending', tries: 0 } });
  } else if (prior.status === 'needs_attention' &&
      ['transcript_unusable', 'meeting_pending', 'meeting_reference_missing'].includes(prior.lastError)) {
    await c.storage.put({ [key]: { ...prior, status: 'pending', tries: 0, nextAt: 0 } });
  }
}

async function linkNote(c, hash, s, instance, note, checkOnly) {
  const noteId = note?.note_id;
  if (!noteIdValid(noteId)) incomplete();
  const id = await hash(noteId);
  if (!s.window) s.missing = s.missing.filter(item => item !== noteId);
  s.stats.notes++;
  if (checkOnly) {
    // Only one-way job identifiers for comparing with recent private receipts.
    if (s.window || Date.parse(instance.start_time) >= s.until - manualOverlap) add(s.recentMatches, id);
    return;
  }
  const key = 'job:' + id, prior = await c.storage.get(key);
  if (final(prior)) return;
  const changed = Date.parse(note.modified_time) > (Date.parse(prior?.modifiedAt) || 0);
  const modifiedAt = changed ? note.modified_time : prior?.modifiedAt;
  // Keep the same per-job readiness reservation even after metadata arrives.
  await c.storage.put({ [key]: { receivedAt: Date.now(), nextAt: 0, status: 'pending', tries: 0, ...prior,
    noteId, meetingId: instance.uuid, startedAt: instance.start_time, modifiedAt,
    ...(s.window ? { endedAt: instance.end_time } : {}),
    ...(prior?.status === 'needs_attention' && ['meeting_reference_missing', 'meeting_pending', 'transcript_unusable'].includes(prior.lastError) ? { status: 'pending' } : {}),
    ...(prior?.lastError === 'transcript_unusable' && changed ? { lastError: null } : {}) } });
}

// One pass has a fixed search window. Only small metadata fields, never Zoom
// responses, titles or transcripts, can survive a request boundary.
export async function discoverZoom(c, hash, { state, limit = Infinity, checkOnly = false, window } = {}) {
  const owner = await c.storage.get('oauth');
  if (!owner?.userId || (state && state.ownerId !== owner.userId)) throw new Error('zoom_reconnect');
  const s = state || await start(c, owner, window);
  if (s.window?.from !== window?.from || s.window?.through !== window?.through) incomplete();
  if (checkOnly) s.recentMatches ??= [];
  const requestLimit = s.stats.requests + limit;
  for (;;) {
    if (s.phase === 'notes') {
      // Check recent sessions even when the file index has not caught up yet.
      // Fall back to older sessions for a delayed unmatched note, and revisit
      // older known meetings when their unfinished notes have been modified.
      while (!s.window && s.instances.length && !s.recover && !s.missing.length) {
        const next = s.instances.at(-1);
        if (Date.parse(next.start_time) >= s.since || s.watch.includes(next.uuid) || s.cursors.length) break;
        s.instances.pop();
      }
      if (!s.instances.length) break;
    }
    if (s.stats.requests >= requestLimit) return { state: s };
    const page = s.cursors.length ? { next_page_token: s.cursors.at(-1) } : {};
    if (s.phase === 'files') {
      s.stats.requests++;
      const result = await c.zoom('/docs/file_search', undefined, { file_types: ['note'], owner_id: owner.userId,
        modified_time_from: new Date(s.since).toISOString(), modified_time_to: new Date(s.until).toISOString(), page_size: 50, ...page });
      if (!Array.isArray(result?.files)) incomplete();
      for (const file of result.files) await foundFile(c, hash, s, file?.file_id, checkOnly);
      s.stats.files += result.files.length;
      if (!more(s, result)) s.phase = 'rooms';
    } else if (s.phase === 'rooms') {
      s.stats.requests++;
      const result = await c.zoom('/users/me/meetings?' + new URLSearchParams({ type: 'previous_meetings', page_size: '100', ...page }));
      if (!Array.isArray(result?.meetings)) incomplete();
      for (const meeting of result.meetings) add(s.rooms, String(meeting?.pmi || meeting?.id));
      if (!more(s, result)) {
        s.stats.rooms = s.rooms.length;
        s.phase = s.rooms.length ? 'instances' : 'notes';
      }
    } else if (s.phase === 'instances') {
      const room = s.rooms[0];
      if (!/^\d{9,11}$/.test(room)) incomplete();
      s.stats.requests++;
      const result = await c.zoom('/past_meetings/' + room + '/instances' +
        (s.cursors.length ? '?' + new URLSearchParams(page) : ''));
      if (!Array.isArray(result?.meetings)) incomplete();
      for (const item of result.meetings) {
        const start = Date.parse(item?.start_time);
        if (!Number.isFinite(start)) incomplete();
        if (start < s.cutoff) continue;
        if (s.window && (start >= s.until || (!item.end_time && start < s.since - maxMeetingLength))) continue;
        if (!item.uuid || typeof item.uuid !== 'string' || item.uuid.length > 128) incomplete();
        const existing = s.instances.find(m => m.uuid === item.uuid);
        const entry = existing || { uuid: item.uuid, start_time: item.start_time };
        if (s.window && item.end_time) Object.assign(entry, { start_time: item.start_time, end_time: item.end_time });
        if (!existing) s.instances.push(entry);
      }
      if (!more(s, result)) s.rooms.shift();
      if (!s.rooms.length) {
        if (!s.window) s.stats.eligible = s.instances.length;
        // Zoom makes no ordering guarantee. Pop the newest first across rooms.
        s.instances.sort((a, b) => Date.parse(a.start_time) - Date.parse(b.start_time));
        s.phase = 'notes';
      }
    } else if (s.phase === 'notes') {
      const instance = s.instances.at(-1);
      if (s.window && !instance.verified) {
        const indexed = Number.isFinite(Date.parse(instance.end_time));
        let detail;
        try {
          if (!indexed) s.stats.requests++;
          detail = indexed ? instance : await pastMeeting(c, instance.uuid);
        } catch (error) {
          if (!['zoom_unavailable','meeting_reference_missing'].includes(error.message)) throw error;
          s.failed = error.message;
          s.instances.pop();
          continue;
        }
        const start = Date.parse(detail?.start_time), end = Date.parse(detail?.end_time);
        if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) {
          s.failed = 'discovery_incomplete';
          s.instances.pop();
          continue;
        }
        if (start < s.cutoff || !endedInWindow(detail.end_time, s.window)) {
          s.instances.pop();
          continue;
        }
        Object.assign(instance, { start_time: detail.start_time, end_time: detail.end_time, verified: true });
        s.stats.eligible++;
        if (!indexed) continue; // The detail call used this request slot.
      }
      s.stats.requests++;
      const result = await c.zoom('/my_notes/notes?' + new URLSearchParams({ meeting_id: instance.uuid, ...page }));
      if (!Array.isArray(result?.notes)) incomplete();
      for (const note of result.notes) await linkNote(c, hash, s, instance, note, checkOnly);
      if (!more(s, result)) { s.instances.pop(); s.stats.checked++; }
    } else incomplete();
  }
  if (s.failed) throw new Error(s.failed);
  if (checkOnly) return { stats: s.stats, recentMatches: s.recentMatches, window: s.window };
  if (!s.window) await c.storage.put({ 'discovery-since': new Date(Math.max(s.cutoff, s.until - manualOverlap)).toISOString() });
  return { stats: s.stats };
}
