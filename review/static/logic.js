/* Valetax QA Workspace — чистая логика без DOM (браузер: window.QALogic, Node: require). Тесты: review/tests/logic.test.mjs */
(function (root, factory) {
  const m = factory();
  if (typeof module === 'object' && module.exports) module.exports = m;
  else root.QALogic = m;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC[c]);
  const ckey = (c, i) => String((c && c.case_key) || i);
  const clone = v => JSON.parse(JSON.stringify(v ?? null));
  const norm = s => String(s ?? '').toLowerCase().replace(/\s+/g, ' ').trim();

  const STATUSES = ['approved', 'needs_fix', 'pending'];
  const STATUS_LABEL = { approved: 'Approved', needs_fix: 'Needs Fix', pending: 'Pending' };
  const PRIORITIES = ['high', 'medium', 'low'];
  // Текст, который server.py подставляет вместо комментария, когда содержание одобренного кейса изменилось.
  const INVALIDATED_MSG = 'Содержание изменилось: требуется повторное утверждение';
  const AI_STATUSES = { PASS: 'Pass', NEEDS_FIX: 'Needs fix', NEEDS_CLARIFICATION: 'Needs clarification' };

  function statusOf(reviews, i) {
    const s = reviews && reviews[String(i)] && reviews[String(i)].status;
    return STATUSES.includes(s) ? s : 'pending';
  }

  function counts(cases, reviews) {
    const c = { total: cases.length, approved: 0, needs_fix: 0, pending: 0 };
    cases.forEach((_, i) => { c[statusOf(reviews, i)]++; });
    c.reviewed = c.approved + c.needs_fix;
    c.progress = c.total ? Math.round((c.reviewed / c.total) * 100) : 0;
    c.approvedPct = c.total ? Math.round((c.approved / c.total) * 100) : 0;
    c.completed = c.total > 0 && c.pending === 0 && c.needs_fix === 0;
    return c;
  }

  function matchesQuery(c, i, q) {
    q = norm(q);
    if (!q) return true;
    return [c && c.title, c && c.case_key, 'tc ' + (i + 1)].some(v => norm(v).includes(q));
  }

  /** Индексы кейсов (в исходном порядке), подходящих под поиск и фильтры. */
  function filterCases(cases, reviews, f, ba) {
    f = f || {};
    const status = f.status || 'all', priority = f.priority || 'all', bf = f.ba || 'all';
    return cases.map((_, i) => i).filter(i =>
      matchesQuery(cases[i], i, f.q) &&
      (status === 'all' || statusOf(reviews, i) === status) &&
      (priority === 'all' || String(cases[i].priority || '').toLowerCase() === priority) &&
      (bf === 'all' || baMatches(baView(ba, cases[i], i, statusOf(reviews, i)), bf)));
  }

  // ---------------- Stage 4: BA marker, фильтр BA Changes, Diff (без AI, только сохранённые снимки) ----------------
  const BA_FILTERS = { any: 'BA changes', updated: 'BA: updated', new: 'BA: new', unapproved: 'BA: awaiting QA approval', removal: 'BA: removal proposed' };
  /** BA marker кейса из /api/data → ba_changes (output/ba_updates.json). null — кейс BA Update не трогал. */
  function baView(ba, c, i, status) {
    const info = ba && ba[ckey(c, i)];
    if (!info) return null;
    const content = (info.events || []).filter(e => e.kind === 'updated' || e.kind === 'created');
    const kind = info.kind === 'new' ? 'new' : content.length ? 'updated' : 'removal';
    const rem = (info.events || []).filter(e => e.kind === 'remove_proposal'), lastRem = rem[rem.length - 1];
    const label = kind === 'new' ? 'New' : kind === 'updated' ? 'Updated' : info.pending_removal ? 'Removal proposed' : lastRem && lastRem.status === 'kept' ? 'Kept (removal declined)' : 'Removal decided';
    return { kind, label, issue: info.latest.issue, version: info.latest.decision_version, status: status || 'pending', changes: content.length,
      removal: info.pending_removal || null, base: info.base || null, events: info.events || [], fingerprint: info.fingerprint, qaseId: info.qase_id };
  }
  function baMatches(v, f) {
    if (!v) return false;
    if (f === 'any') return true;
    if (f === 'updated' || f === 'new') return v.kind === f;
    if (f === 'unapproved') return v.kind !== 'removal' && v.status !== 'approved';
    if (f === 'removal') return !!v.removal;
    return true;
  }

  const DIFF_TEXT = [['title', 'Title'], ['description', 'Description'], ['preconditions', 'Preconditions'], ['postconditions', 'Postconditions']];
  const DIFF_SCALAR = [['priority', 'Priority'], ['severity', 'Severity'], ['status', 'Status'], ['type', 'Type'], ['layer', 'Layer'], ['behavior', 'Behavior'],
    ['automation', 'Automation'], ['is_flaky', 'Flaky'], ['milestone', 'Milestone'], ['steps_type', 'Steps type'], ['source_ref', 'Source / AC']];
  const DIFF_LIST = [['tags', 'Tags'], ['open_questions', 'Open questions']];
  const DIFF_SKIP = new Set(['case_key', 'ai_review', 'reviewer_notes', 'steps', 'custom_fields', 'suite', 'position'].concat(DIFF_TEXT.map(x => x[0]), DIFF_SCALAR.map(x => x[0]), DIFF_LIST.map(x => x[0])));
  const blank = v => v === undefined || v === null || (typeof v === 'string' && !v.trim()) || (Array.isArray(v) && !v.length);
  const show = v => (blank(v) ? '' : typeof v === 'string' ? v : stable(v));
  /** Пословный diff двух текстов (LCS). parts: [{t:'same'|'add'|'del', s}]. Очень длинные тексты — целиком del + add. */
  function textDiff(a, b) {
    a = String(a ?? ''); b = String(b ?? '');
    if (a === b) return [{ t: 'same', s: a }];
    const A = a.match(/\s+|[^\s]+/g) || [], B = b.match(/\s+|[^\s]+/g) || [];
    if (A.length * B.length > 250000) return [...(a ? [{ t: 'del', s: a }] : []), ...(b ? [{ t: 'add', s: b }] : [])];
    const n = A.length, m = B.length, T = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
    for (let x = n - 1; x >= 0; x--) for (let y = m - 1; y >= 0; y--) T[x][y] = A[x] === B[y] ? T[x + 1][y + 1] + 1 : Math.max(T[x + 1][y], T[x][y + 1]);
    const out = [], push = (t, s) => { const l = out[out.length - 1]; if (l && l.t === t) l.s += s; else out.push({ t, s }); };
    let x = 0, y = 0;
    while (x < n && y < m) { if (A[x] === B[y]) { push('same', A[x]); x++; y++; } else if (T[x + 1][y] >= T[x][y + 1]) push('del', A[x++]); else push('add', B[y++]); }
    while (x < n) push('del', A[x++]); while (y < m) push('add', B[y++]);
    return out;
  }
  function fieldChange(field, label, a, b, text) {
    const kind = stable(blank(a) ? null : a) === stable(blank(b) ? null : b) ? 'same' : blank(a) ? 'added' : blank(b) ? 'removed' : 'changed';
    const r = { field, label, kind, before: show(a), after: show(b) };
    if (text && kind === 'changed') r.parts = textDiff(r.before, r.after);
    return r;
  }
  function listChange(field, label, a, b) {
    a = (Array.isArray(a) ? a : []).map(String); b = (Array.isArray(b) ? b : []).map(String);
    const added = b.filter(x => !a.includes(x)), removed = a.filter(x => !b.includes(x));
    const kind = !added.length && !removed.length ? (stable(a) === stable(b) ? 'same' : 'changed') : !a.length ? 'added' : !b.length ? 'removed' : 'changed';
    return { field, label, kind, before: a.join(', '), after: b.join(', '), added, removed, items: b.map(x => ({ s: x, t: added.includes(x) ? 'add' : 'same' })).concat(removed.map(x => ({ s: x, t: 'del' }))) };
  }
  const cfMap = c => { const m = {}; (Array.isArray(c && c.custom_fields) ? c.custom_fields : []).forEach(f => { if (f && f.id != null) m[f.id] = f; }); return m; };
  const stepKey = s => stable({ a: String((s && s.action) ?? ''), d: String((s && s.data) ?? ''), e: String((s && s.expected_result) ?? '') });
  const STEP_PARTS = [['action', 'Action'], ['data', 'Test data'], ['expected_result', 'Expected result']];
  const words = s => new Set(String(s ?? '').toLowerCase().match(/[\p{L}\p{N}]+/gu) || []);
  function similarity(a, b) {
    const A = words([a.action, a.data, a.expected_result].join(' ')), B = words([b.action, b.data, b.expected_result].join(' '));
    if (!A.size && !B.size) return 1;
    let inter = 0; A.forEach(w => { if (B.has(w)) inter++; });
    return inter / (A.size + B.size - inter);
  }
  /** Diff шагов: same / moved (тот же шаг на другом месте) / changed (похожий шаг с правками) / added / removed.
   *  Порядок — как в новой версии; удалённые шаги стоят на месте, где были. */
  function stepsDiff(before, after) {
    before = Array.isArray(before) ? before : []; after = Array.isArray(after) ? after : [];
    const kb = before.map(stepKey), ka = after.map(stepKey), n = kb.length, m = ka.length;
    const pairA = new Array(m).fill(-1), exact = new Array(m).fill(false), usedB = new Array(n).fill(false);
    // 1) одинаковые шаги (ближайший по позиции), 2) похожие шаги с правками
    for (let y = 0; y < m; y++) { let best = -1; for (let x = 0; x < n; x++) if (!usedB[x] && kb[x] === ka[y] && (best < 0 || Math.abs(x - y) < Math.abs(best - y))) best = x; if (best >= 0) { pairA[y] = best; exact[y] = true; usedB[best] = true; } }
    const cand = [];
    for (let y = 0; y < m; y++) if (pairA[y] < 0) for (let x = 0; x < n; x++) if (!usedB[x]) { const sc = similarity(before[x], after[y]) - Math.abs(x - y) * 0.01; if (sc >= 0.35) cand.push([sc, x, y]); }
    cand.sort((p, q) => q[0] - p[0]).forEach(([, x, y]) => { if (pairA[y] < 0 && !usedB[x]) { pairA[y] = x; usedB[x] = true; } });
    // 3) порядок: пары, входящие в наибольшую возрастающую подпоследовательность, стоят на месте; остальные — перемещены
    const ys = []; for (let y = 0; y < m; y++) if (pairA[y] >= 0) ys.push(y);
    const len = ys.map(() => 1), cost = ys.map(y => Math.abs(pairA[y] - y)), prev = ys.map(() => -1);
    ys.forEach((y, a) => { for (let b = 0; b < a; b++) if (pairA[ys[b]] < pairA[y]) { const L2 = len[b] + 1, C2 = cost[b] + Math.abs(pairA[y] - y); if (L2 > len[a] || (L2 === len[a] && C2 < cost[a])) { len[a] = L2; cost[a] = C2; prev[a] = b; } } });
    let best = -1; ys.forEach((_, a) => { if (best < 0 || len[a] > len[best] || (len[a] === len[best] && cost[a] < cost[best])) best = a; });
    const inOrder = new Set(); for (let a = best; a >= 0; a = prev[a]) inOrder.add(ys[a]);
    const out = [], emitted = new Array(n).fill(false);
    const flushRemoved = upTo => { for (let x = 0; x < upTo; x++) if (!usedB[x] && !emitted[x]) { emitted[x] = true; out.push({ kind: 'removed', from: x + 1, to: null, before: before[x], after: null }); } };
    for (let y = 0; y < m; y++) {
      const x = pairA[y];
      if (x < 0) { out.push({ kind: 'added', from: null, to: y + 1, before: null, after: after[y] }); continue; }
      if (inOrder.has(y)) flushRemoved(x);
      const moved = !inOrder.has(y);
      const r = { kind: exact[y] ? (moved ? 'moved' : 'same') : 'changed', from: x + 1, to: y + 1, before: before[x], after: after[y] };
      if (!exact[y]) { r.parts = {}; STEP_PARTS.forEach(([f]) => { if (String(before[x][f] ?? '') !== String(after[y][f] ?? '')) r.parts[f] = textDiff(before[x][f], after[y][f]); }); if (moved) r.moved = true; }
      out.push(r);
    }
    flushRemoved(n);
    return out;
  }
  /** Детерминированный diff двух версий кейса (draft-формат Dashboard). fields — все поддерживаемые поля с kind;
   *  steps — stepsDiff; changed — число изменённых полей + шагов. Неизвестные поля сравниваются как значения. */
  function caseDiff(before, after, fields) {
    before = before || {}; after = after || {};
    const out = [];
    DIFF_TEXT.forEach(([f, l]) => out.push(fieldChange(f, l, before[f], after[f], true)));
    DIFF_SCALAR.forEach(([f, l]) => out.push(fieldChange(f, l, before[f], after[f], f === 'source_ref')));
    out.push(fieldChange('suite', 'Suite', suiteOf(before), suiteOf(after)));
    const cb = cfMap(before), ca = cfMap(after), F = fieldsOr(fields);
    const cfLabel = id => (F.platform && F.platform.id == id ? 'Platform' : F.case_kind && F.case_kind.id == id ? 'Case Kind' : ((ca[id] || cb[id]).title || 'Custom field ' + id));
    Object.keys(Object.assign({}, cb, ca)).sort().forEach(id => out.push(fieldChange('custom_fields.' + id, cfLabel(id), cb[id] && cb[id].value, ca[id] && ca[id].value)));
    DIFF_LIST.forEach(([f, l]) => out.push(listChange(f, l, before[f], after[f])));
    Object.keys(Object.assign({}, before, after)).filter(k => !DIFF_SKIP.has(k)).sort().forEach(k => out.push(fieldChange(k, k, before[k], after[k])));
    const steps = stepsDiff(before.steps, after.steps);
    const changedFields = out.filter(x => x.kind !== 'same').length, changedSteps = steps.filter(x => x.kind !== 'same').length;
    return { fields: out, steps, changedFields, changedSteps, changed: changedFields + changedSteps };
  }
  /** Что сравнивать в карточке BA: mode 'summary' — база (последняя согласованная версия, иначе «до» первого изменения) → текущий кейс;
   *  число — конкретное событие истории (before → after). Возвращает {state, title, diff?}; state: diff | new | missing. */
  function baDiffView(v, current, mode, fields) {
    if (!v) return null;
    const content = v.events.filter(e => e.kind === 'updated' || e.kind === 'created');
    if (mode === 'summary' || mode == null) {
      const b = v.base;
      if (!b) return { state: 'none', title: 'No content changes by BA Update' };
      if (b.kind === 'new') return { state: 'new', title: 'New test case — created by BA Update ' + b.issue + ' v' + b.decision_version + '. There is no previous version to compare.' };
      if (b.kind === 'missing' || !b.case) return { state: 'missing', title: 'The previous version is not stored, so no diff can be shown. Review the full test case.' };
      const t = b.kind === 'approved' ? 'Current vs the last QA-approved version (before ' + b.issue + ' v' + b.decision_version + ')'
        : b.kind === 'unapproved' ? 'Current vs the version before ' + b.issue + ' v' + b.decision_version + ' (it was not approved by QA then; no approved version is stored)'
        : 'Current vs the version before ' + b.issue + ' v' + b.decision_version + ' (whether QA had approved it is not recorded)';
      return { state: 'diff', title: t, diff: caseDiff(b.case, current, fields), base: b };
    }
    const e = content[mode];
    if (!e) return { state: 'missing', title: 'This change is not in the history any more.' };
    if (e.kind === 'created') return { state: 'new', title: 'Created by ' + e.issue + ' v' + e.decision_version + ' — no previous version.', event: e };
    if (!e.before) return { state: 'missing', title: 'The version before ' + e.issue + ' v' + e.decision_version + ' is not stored, so no diff can be shown.', event: e };
    const last = mode === content.length - 1, after = e.after || (last ? current : null);
    if (!after) return { state: 'missing', title: 'The version after ' + e.issue + ' v' + e.decision_version + ' is not stored, so no diff can be shown.', event: e };
    return { state: 'diff', title: e.issue + ' v' + e.decision_version + ': before → after this update' + (!e.after && last ? ' (after = current test case)' : ''), diff: caseDiff(e.before, after, fields), event: e };
  }


  // ---------------- Fix with AI (QA FIX, Stage 6.2) ----------------
  // Только отображение состояния, которое вернул сервер (/api/data → qa_fix, GET /api/qa_fix). Серверные проверки здесь не повторяются:
  // qaFixCheck лишь решает, активна ли кнопка; окончательное решение — за POST /api/qa_fix.
  const QF_COMMENT_MAX = 2000;
  const QF_PHASE = { generating: 'Generating changes', validating: 'Validating test case', reviewing: 'AI Review', saving: 'Saving result' };
  const QF_TITLE = { running: 'Fix with AI in progress', completed: 'QA Fix completed', partial: 'QA Fix partially completed', no_changes: 'No changes required',
    conflict: 'Requirements conflict', failed: 'QA Fix failed', cancelled: 'QA Fix cancelled' };
  const QF_SHORT = { running: 'In progress', completed: 'Completed', partial: 'Partial', no_changes: 'No changes', conflict: 'Conflict', failed: 'Failed', cancelled: 'Cancelled' };
  const QF_UNAPPLIED = { unsupported_field: 'Change it manually in Edit — Fix with AI does not change this field', missing_information: 'Not added: missing in the sources',
    conflicts_with_requirements: 'Not applied: contradicts the requirements', out_of_scope: 'Not applied: outside this test case', ambiguous: 'Not applied: the request is ambiguous' };
  const QF_VERDICT = { PASS: 'Pass', NEEDS_FIX: 'Needs Fix', NEEDS_CLARIFICATION: 'Needs Clarification' };
  /** Можно ли нажать Fix with AI. o: {comment, runningHere, running, baRunning, busy, unresolved, stale}. */
  function qaFixCheck(o) {
    const c = String((o && o.comment) ?? '').trim();
    if (o.runningHere) return { ok: false, reason: 'Fix with AI is running for this test case.' };
    if (o.running) return { ok: false, reason: 'Fix with AI is running for another test case (' + o.running + '). Wait until it finishes.' };
    if (o.baRunning) return { ok: false, reason: 'BA Update (Apply & Update Test Cases) is running. Wait until it finishes.' };
    if (o.busy) return { ok: false, reason: 'Saving… wait a moment.' };
    if (o.unresolved) return { ok: false, reason: 'The previous Fix with AI for this test case ended with ' + o.unresolved + '. Retry or Cancel it first.' };
    if (o.stale) return { ok: false, reason: 'This test case changed on the server after you started editing. Discard your draft first.' };
    if (!c) return { ok: false, reason: 'Write a QA comment first: it tells the AI what to fix.' };
    if (c.length > QF_COMMENT_MAX) return { ok: false, reason: 'QA comment is longer than ' + QF_COMMENT_MAX + ' characters.' };
    return { ok: true, reason: 'Save your edits and the QA comment, then let AI update only this test case.' };
  }
  /** Текст ошибки для пользователя: без traceback / вывода CLI, не длиннее 400 символов. */
  function qaFixError(s) {
    s = String(s ?? '').split(/Traceback \(most recent call last\)/)[0].replace(/\s+/g, ' ').trim();
    return s.length > 400 ? s.slice(0, 397) + '…' : s;
  }
  function qaFixReviewer(rv, status) {
    if (!rv) return null; // Reviewer не запускался (no_changes, conflict, ошибка до ревью) — никакого «AI Pass»
    if (rv.skipped) return { kind: 'skipped', text: 'AI Reviewer not required: only Priority / tags changed.' };
    if (!rv.verdict) return null;
    return { kind: rv.verdict, text: 'AI Reviewer: ' + (QF_VERDICT[rv.verdict] || rv.verdict) + (rv.summary ? ' — ' + rv.summary : ''),
      check: rv.comment_check || null };
  }
  /** Вид одного запуска: заголовок, фаза, Diff before → after (только сохранённые версии), applied / unapplied, Retry / Cancel. */
  function qaFixView(run, fields) {
    if (!run) return null;
    const st = run.status, saved = st === 'completed' || st === 'partial';
    const d = saved && run.before && run.after ? caseDiff(run.before, run.after, fields) : null;
    const n = k => (d ? d.steps.filter(s => s.kind === k).length : 0);
    return { status: st, title: QF_TITLE[st] || st, short: QF_SHORT[st] || st, running: st === 'running', phase: run.phase || null, phaseLabel: QF_PHASE[run.phase] || '',
      diff: d, counts: d ? { fields: d.changedFields, steps: d.changedSteps, changed: n('changed'), added: n('added'), removed: n('removed'), moved: n('moved') } : null,
      applied: (run.applied || []).map(a => ({ request: String(a.request ?? ''), change: String(a.change ?? '') })),
      unapplied: (run.unapplied || []).map(u => ({ request: String(u.request ?? ''), reason: u.reason, text: QF_UNAPPLIED[u.reason] || String(u.reason || ''), detail: String(u.detail ?? '') })),
      conflicts: (run.conflicts || []).map(c => ({ request: String(c.request ?? ''), source: String(c.source ?? ''), detail: String(c.detail ?? '') })),
      rationale: String(run.rationale ?? ''), errors: (run.errors || []).map(qaFixError).filter(Boolean), reviewer: qaFixReviewer(run.reviewer, st),
      unresolved: (st === 'failed' || st === 'conflict') && !run.resolution, aiSaved: saved, manualSaved: !!run.manual_edits_saved,
      changedFields: run.changed_fields || [], run };
  }
  /** Какой комментарий уйдёт в AI при Retry (сервер берёт сохранённый, иначе — комментарий прошлой попытки) и чем он отличается. */
  function qaFixRetryInfo(run, savedComment, draftComment) {
    const prev = String((run && run.comment) ?? '').trim(), saved = String(savedComment ?? '').trim(), draft = String(draftComment ?? '').trim();
    const used = saved || prev;
    return { comment: used, changed: used !== prev, unsaved: draft !== saved, previous: prev };
  }
  /** Сводка изменений Fix with AI: только ненулевые показатели («1 field updated · 1 step updated · 1 step added»); без изменений — «No changes required». */
  function qaFixSummary(c) {
    if (!c) return 'No changes required';
    const n = (k, w, verb) => (c[k] ? c[k] + ' ' + w + (c[k] === 1 ? '' : 's') + ' ' + verb : '');
    const parts = [n('fields', 'field', 'updated'), n('changed', 'step', 'updated'), n('added', 'step', 'added'), n('removed', 'step', 'removed'), n('moved', 'step', 'moved')].filter(Boolean);
    return parts.length ? parts.join(' · ') : 'No changes required';
  }
  /** Отметка в списке кейсов — из истории запусков (не из содержимого кейса). hist — строки истории кейса (старые → новые). */
  function qaFixMarker(hist, status, flagged) {
    hist = Array.isArray(hist) ? hist : [];
    const last = hist[hist.length - 1];
    if (!last) return null;
    if (last.status === 'running') return { cls: 'qf-run', label: 'AI fixing…', title: 'Fix with AI is running: ' + (QF_PHASE[last.phase] || 'starting') };
    if ((last.status === 'failed' || last.status === 'conflict') && !last.resolution) return { cls: 'qf-err', label: last.status === 'conflict' ? 'AI Fix · Conflict' : 'AI Fix · Failed', title: 'Retry or Cancel in Review' };
    const done = hist.filter(r => r.status === 'completed' || r.status === 'partial');
    if (!done.length) return null;
    const pending = !!flagged && status !== 'approved';
    return { cls: pending ? 'qf-pending' : 'qf-done', label: pending ? 'AI Fixed · Pending Review' : 'AI Fixed', title: 'Changed by Fix with AI (' + done.length + 'x), last ' + String(done[done.length - 1].finished_at || '').replace('T', ' ') };
  }
  /** Причины блокировки экспорта (requirements_gate) по группам. keys — Case ID из причин вида «KEY: …». */
  const GATE_GROUPS = [['qf_running', /Fix with AI is running/, 'AI fix in progress'], ['qf_conflict', /Fix with AI ended with conflict/, 'Requirements conflict'],
    ['qf_failed', /Fix with AI ended with failed/, 'AI fix failed'], ['qf_approval', /changed by Fix with AI awaits QA approval/, 'QA approval required'],
    ['ba', /BA Update|removal proposed/, 'BA Update review'], ['rr', /[\s\S]/, 'Requirements Review']];
  function gateSummary(reasons) {
    const out = [];
    (reasons || []).forEach(r => {
      const g = GATE_GROUPS.find(x => x[1].test(String(r)));
      let e = out.find(x => x.id === g[0]); if (!e) { e = { id: g[0], label: g[2], items: [], keys: [], qaFix: g[0].startsWith('qf_') }; out.push(e); }
      e.items.push(String(r)); const k = /^([^:\s]+):/.exec(String(r)); if (k) e.keys.push(k[1]);
    });
    return out.sort((a, b) => GATE_GROUPS.findIndex(g => g[0] === a.id) - GATE_GROUPS.findIndex(g => g[0] === b.id));
  }

  /** Соседний кейс в отфильтрованном порядке; если текущий не в списке — ближайший по индексу. */
  function neighbor(order, current, dir) {
    if (!order.length) return null;
    const pos = order.indexOf(current);
    if (pos >= 0) { const n = pos + dir; return n >= 0 && n < order.length ? order[n] : null; }
    if (dir > 0) { const n = order.find(i => i > current); return n === undefined ? null : n; }
    for (let k = order.length - 1; k >= 0; k--) if (order[k] < current) return order[k];
    return null;
  }

  /** Нормализация перед сохранением — повторяет прежний collect() Dashboard (позиции шагов, пустые postconditions → null). */
  function normalizeCase(c) {
    const x = clone(c);
    if (typeof x.postconditions === 'string' && !x.postconditions.trim()) x.postconditions = null;
    x.steps = Array.isArray(x.steps) ? x.steps : [];
    x.steps.forEach((s, i) => { if ('position' in s || x.steps_type === 'classic') s.position = i + 1; });
    return x;
  }

  function stable(v) {
    if (Array.isArray(v)) return '[' + v.map(stable).join(',') + ']';
    if (v && typeof v === 'object') return '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + stable(v[k])).join(',') + '}';
    return JSON.stringify(v === undefined ? null : v);
  }
  const sameCase = (a, b) => stable(normalizeCase(a)) === stable(normalizeCase(b));

  function hash(s) { let h = 5381; s = String(s); for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0; return (h >>> 0).toString(36); }
  const caseHash = c => hash(stable(normalizeCase(c)));

  /** Зеркало server.py valid_case() — для подсказки до сохранения. Решение принимает сервер. */
  function validCase(c) {
    const errors = [];
    for (const f of ['title', 'description', 'priority', 'source_ref'])
      if (typeof c[f] !== 'string' || !c[f].trim()) errors.push('Missing ' + f);
    if (c.steps_type !== 'classic') errors.push('steps_type must be classic');
    if (!Array.isArray(c.steps) || !c.steps.length) errors.push('Missing steps');
    else {
      c.steps.forEach((s, i) => {
        if (!s || typeof s !== 'object' || typeof s.action !== 'string' || !s.action.trim()) errors.push('Step ' + (i + 1) + ': missing action');
      });
      if (!c.steps.some(s => s && typeof s === 'object' && String(s.expected_result ?? '').trim())) errors.push('No expected result in any step');
    }
    return errors;
  }

  function moveItem(arr, from, to) {
    const a = arr.slice();
    if (from < 0 || from >= a.length || to < 0 || to >= a.length || from === to) return a;
    const [m] = a.splice(from, 1); a.splice(to, 0, m); return a;
  }
  const emptyStep = () => ({ action: '', data: '', expected_result: '', steps: [] });

  const STORY_RE = /^([A-Z]+)(\d+)-AC-/;
  function storyOf(id) { const m = STORY_RE.exec(String(id || '')); return m ? m[1] + '-' + m[2] : ''; }

  /** Метаданные проекта только из реальных данных: suite_path/project, ID историй из AC (requirements) и пути источника. */
  function deriveMeta(draft, requirements) {
    draft = draft || {}; const req = requirements || {};
    const suite = Array.isArray(draft.suite_path) ? draft.suite_path.filter(Boolean) : [];
    const ids = new Set();
    (req.items || []).forEach(e => { const s = e.story || storyOf(e.id); if (s) ids.add(s); });
    const folder = /(?:^|\/)([A-Z]+-\d+)(?:\/|_)/.exec(String(req.source || ''));
    if (folder) ids.add(folder[1]);
    const sorted = [...ids].sort();
    return {
      title: suite[0] || draft.project || '',
      subtitle: suite.slice(1).join(' / '),
      project: draft.project || '',
      ba: sorted.filter(s => s.startsWith('BA-')),
      stories: sorted.filter(s => !s.startsWith('BA-')),
      source: req.source || '',
    };
  }

  /** Ключ AC для сопоставления ссылок вида «US-46000 AC-11» и «US46000-AC-11» (AC-3 = AC-03). */
  const refKey = (p, n, a) => p + Number(n) + '#' + Number(a);
  function acKey(id) { const m = /^([A-Z]{2,})-?(\d+)-AC-?(\d+)$/.exec(String(id || '')); return m ? refKey(m[1], m[2], m[3]) : null; }

  // ---------------- Session 1 (QA Workspace v2.1 redesign) ----------------
  /** Колонки таблицы шагов (ТЗ п.7): без Test Data # 5 / Action 47 / Expected 48; с Test Data # 5 / Action 37 / Test Data 18 / Expected 40. */
  function stepColumns(showData) {
    return showData ? [['num', 5], ['action', 37], ['data', 18], ['expected_result', 40]] : [['num', 5], ['action', 47], ['expected_result', 48]];
  }
  /** Review Progress = (Approved + Needs Fix) / Total; Approval Progress = Approved / Total. Проценты 0–100, округление вниз до целого не нужно — Math.round. */
  function progress(cases, reviews) {
    const c = counts(cases, reviews);
    return { review: c.progress, approval: c.approvedPct, reviewed: c.reviewed, approved: c.approved, total: c.total, allApproved: c.total > 0 && c.approved === c.total };
  }
  /** Число строк текста (для свёрнутых блоков Preconditions/Postconditions). */
  const lineCount = v => String(v ?? '').split('\n').filter(x => x.trim()).length;
  /** Классификация (уровень) кейса — тег уровня из данных (Smoke / Critical Path / Extended). Значение не вычисляется и не меняется. */
  const LEVEL_TAGS = ['Smoke', 'Critical Path', 'Extended'];
  const levelOf = c => ((c && c.tags) || []).find(t => LEVEL_TAGS.includes(t)) || '';

  // Open Questions — только из существующих данных: open_questions кейсов и конфликты требований (ac.json → requirements.items).
  // Идентификатор берётся из текста («C1: …»); у вопросов без ID — «TC n · Q m». Связанные требования и Evidence — ссылки, найденные в тексте.
  const OQ_ID_RE = /^\s*([A-Z]{1,3}\d+(?:\.\d+)?)\s*[:—–-]\s+/;
  const OQ_EVIDENCE_RE = /\b(?:[WM]\d+-\d+|L\d{2,4}(?:-L\d{2,4})?)\b/g;
  const AC_TEXT_RE = /\b(?:([A-Z]{2,})-?(\d+)[\s-]+)?AC-?(\d+)\b/g;
  function oqRefs(text, caseAcIds, byKey) {
    const reqs = [], seen = new Set(); let m; AC_TEXT_RE.lastIndex = 0;
    while ((m = AC_TEXT_RE.exec(String(text || '')))) {
      let id = null;
      if (m[1]) { const e = byKey.get(refKey(m[1], m[2], m[3])); id = e ? e.id : null; }
      else { const cand = (caseAcIds || []).filter(a => { const k = /AC-?(\d+)$/.exec(a); return k && Number(k[1]) === Number(m[3]); }); if (cand.length === 1) id = cand[0]; }
      const key = id || m[0]; if (seen.has(key)) continue; seen.add(key);
      reqs.push({ id, raw: m[0] });
    }
    return reqs;
  }
  function openQuestions(cases, items) {
    const byKey = new Map(); (items || []).forEach(e => { const k = acKey(e.id); if (k) byKey.set(k, e); });
    const groups = new Map(), order = [];
    const get = (id, auto) => { if (!groups.has(id)) { groups.set(id, { id, auto, texts: [], cases: [], reqs: [], evidence: [], kinds: [] }); order.push(id); } return groups.get(id); };
    const addU = (arr, v, key = x => x) => { if (!arr.some(x => key(x) === key(v))) arr.push(v); };
    (cases || []).forEach((c, i) => {
      const acIds = String((c && c.source_ref) || '').match(/(?:[A-Z]+\d+-)?AC-\d+/g) || [];
      ((c && c.open_questions) || []).forEach((q, n) => {
        const text = String(q ?? ''); if (!text.trim()) return;
        const m = OQ_ID_RE.exec(text), id = m ? m[1] : 'TC ' + (i + 1) + ' · Q' + (n + 1);
        const g = get(id, !m);
        addU(g.texts, m ? text.slice(m[0].length) : text);
        addU(g.cases, { index: i, key: L_ckey(c, i) }, x => x.index);
        oqRefs(text, acIds, byKey).forEach(r => addU(g.reqs, r, x => x.id || x.raw));
        (text.match(OQ_EVIDENCE_RE) || []).forEach(ev => addU(g.evidence, ev));
        addU(g.kinds, 'case');
      });
    });
    (items || []).filter(e => e.conflict).forEach(e => {
      const m = /CONFLICT\s+([A-Z]{1,3}\d+)/.exec(String(e.reason || '')), id = m ? m[1] : e.id;
      const g = get(id, false);
      addU(g.texts, String(e.reason || '').replace(/^\s*CONFLICT\s+[A-Z]{1,3}\d+\s*[:—–-]?\s*/, ''));
      addU(g.reqs, { id: e.id, raw: e.id }, x => x.id || x.raw);
      oqRefs(e.reason, [], byKey).forEach(r => addU(g.reqs, r, x => x.id || x.raw));
      if (e.lines) addU(g.evidence, 'ac.json ' + e.id + ' ' + e.lines);
      addU(g.kinds, 'requirement');
    });
    const num = id => { const m = /^([A-Z]+)(\d+)/.exec(id); return m ? [m[1], Number(m[2])] : null; };
    return order.map(id => groups.get(id)).sort((a, b) => {
      const x = num(a.id), y = num(b.id);
      if (a.auto !== b.auto) return a.auto ? 1 : -1;
      if (x && y) return x[0].localeCompare(y[0]) || x[1] - y[1];
      return 0;
    });
  }
  const L_ckey = ckey;
  function filterQuestions(list, f) {
    f = f || {}; const q = norm(f.q), kind = f.kind || 'all';
    return (list || []).filter(g => (kind === 'all' || g.kinds.includes(kind)) &&
      (!q || norm(g.id).includes(q) || g.texts.some(t => norm(t).includes(q)) || g.reqs.some(r => norm(r.id || r.raw).includes(q))));
  }

  // Discrepancy Registry. Explicit work/discrepancies.json items take precedence; legacy open_questions
  // are converted without losing data. A discrepancy is evidence, not an instruction and not a resolution.
  const SOURCE_LABEL = { story: 'User Story', acceptance_criteria: 'Acceptance Criteria', feature: 'Feature', business_analysis: 'Business Analysis', wiki: 'Wiki', figma: 'Figma', api: 'API', document: 'Document', implementation: 'Implementation', unknown: 'Unspecified' };
  const REQ_TYPES = ['discrepancy', 'missing_requirement', 'ambiguity', 'untestable_requirement', 'missing_scenario', 'scope_clarification', 'dependency', 'risk'];
  const REQ_STATUS = ['new', 'confirmed', 'in_discussion', 'resolved', 'accepted_risk', 'rejected', 'reopened'];
  const CLOSED_REQ_STATUS = ['resolved', 'accepted_risk', 'rejected'];
  const ISSUE_TYPE_LABEL = { discrepancy: 'Discrepancy', missing_requirement: 'Missing Requirement', ambiguity: 'Ambiguity', untestable_requirement: 'Untestable Requirement', missing_scenario: 'Missing Scenario', scope_clarification: 'Scope Clarification', dependency: 'Dependency', risk: 'Risk' };
  function sourceKinds(text) {
    const s = String(text || ''), out = [];
    if (/\b(?:BA|US|EPIC|FEATURE)-?\d+\b|\bAC-?\d+\b/i.test(s)) out.push('story');
    if (/\bwiki\b|\bW\d+-\d+\b/i.test(s)) out.push('wiki');
    if (/\bfigma\b|\b(?:макет|design)\b|\bM\d+-\d+\b/i.test(s)) out.push('figma');
    if (/\b(?:реализац|implementation|фактическ)\b/i.test(s)) out.push('implementation');
    return [...new Set(out)];
  }
  function discrepancyType(kinds, explicit, kind) {
    if (explicit) return explicit;
    const a = [...new Set(kinds)];
    if (kind === 'conflict' && a.length === 1) return (SOURCE_LABEL[a[0]] || a[0]) + ' ↔ ' + (SOURCE_LABEL[a[0]] || a[0]);
    return a.length > 1 ? a.map(k => SOURCE_LABEL[k] || k).join(' ↔ ') : a.length ? (SOURCE_LABEL[a[0]] || a[0]) + ' gap' : 'Missing information';
  }
  function discrepancyKind(text, kinds, explicit) {
    if (explicit) return explicit;
    const s = norm(text);
    if (/(противореч|не сход|расхожд|\bvs\b|conflict|different)/.test(s) && kinds.length > 1) return 'conflict';
    if (/(не определ|отсутств|unknown|missing|уточн|согласоват)/.test(s)) return 'missing';
    return kinds.length > 1 ? 'conflict' : 'clarification';
  }
  function normalizeSource(src) {
    if (!src) return null;
    if (typeof src === 'string') return { kind: sourceKinds(src)[0] || 'unknown', label: src, ref: '', quote: '' };
    return { kind: src.kind || src.type || 'unknown', label: src.label || src.title || SOURCE_LABEL[src.kind || src.type] || 'Source', ref: src.ref || src.reference || src.url || '', url: src.url || '', quote: src.quote || src.text || '', values: Array.isArray(src.values) ? src.values : [], visual_description: src.visual_description || '', version: src.version || src.date || '', content_hash: src.content_hash || '' };
  }
  /** Requirements Review list = explicit registry items (work/discrepancies.json) + CONFLICT / NEEDS_CLARIFICATION notes
   *  from ac.json.uncovered. Test-case open_questions are NOT findings: they stay in their test cases (Questions pill).
   *  `cases` is kept in the signature for callers; it is no longer read here. */
  function discrepancies(cases, items, explicitDoc) {
    const legacy = openQuestions([], items), explicit = Array.isArray(explicitDoc) ? explicitDoc : ((explicitDoc && explicitDoc.items) || []);
    const out = [], byId = new Map();
    const push = d => { const id = String(d.id || 'D' + (out.length + 1)); if (byId.has(id)) return; const x = Object.assign({}, d, { id }); byId.set(id, x); out.push(x); };
    explicit.forEach((d, i) => {
      if (!d || typeof d !== 'object') return;
      const text = String(d.question || d.summary || d.description || d.issue || ''), sources = (d.sources || [d.source_a, d.source_b]).map(normalizeSource).filter(Boolean);
      const kinds = [...new Set(sources.map(s => s.kind).concat(sourceKinds(text)))];
      const legacyKind = discrepancyKind(text, kinds, d.kind), type = REQ_TYPES.includes(d.type) ? d.type : (legacyKind === 'conflict' ? 'discrepancy' : legacyKind === 'missing' ? 'missing_requirement' : 'ambiguity');
      push({ id: d.id || 'REQ-' + String(i + 1).padStart(3, '0'), fingerprint: d.fingerprint || '', texts: [text].filter(Boolean), question: text, title: d.title || '', context: d.context || d.description || '', kind: legacyKind, type, issue_type: type, typeLabel: ISSUE_TYPE_LABEL[type] || discrepancyType(kinds, d.type, legacyKind), category: d.category || '', severity: d.severity || (d.blocks || d.blocks_development ? 'blocking' : 'major'), blocks_development: !!(d.blocks || d.blocks_development), status: REQ_STATUS.includes(d.status) ? d.status : 'new',
        owner_roles: d.owner_roles || (d.owner ? [d.owner] : []), owner: (d.owner_roles || []).join(', ') || d.owner || '', decision: d.decision || '', decided_by: d.decided_by || '', impact: Array.isArray(d.impact) ? d.impact : (d.impact ? [d.impact] : []), possible_options: d.possible_options || [], sources, cases: d.affected_test_cases || d.cases || [], reqs: (d.affected_requirements || d.requirements || d.reqs || []).map(r => typeof r === 'string' ? { id: r, raw: r } : r), evidence: d.evidence || [], first_seen_at: d.first_seen_at || '', last_seen_at: d.last_seen_at || '', analysis_run_id: d.analysis_run_id || '', history: d.history || [], decision_ref: d.decision_ref || '', decision_version: d.decision_version || 0, decided_at: d.decided_at || '', needs_reconfirmation: !!d.needs_reconfirmation, test_update: d.test_update || null, legacy_type: d.legacy_type || '', explicit: true });
    });
    // Stage 5: пометка CONFLICT / NEEDS_CLARIFICATION в ac.json.uncovered — не отдельный вопрос, если все её AC уже описаны
    // в явных вопросах work/discrepancies.json (иначе один и тот же AC показывался дважды, второй раз как Discrepancy).
    const coveredAc = new Set(out.flatMap(x => (x.reqs || []).map(r => String(r.id || r.raw || ''))).filter(Boolean));
    // Type of an ac.json note comes from its own marker: CONFLICT → Discrepancy, NEEDS_CLARIFICATION → Ambiguity.
    // Severity is not guessed: it stays empty («—») until a Requirements Review run puts the issue into the registry.
    const conflictIds = new Set((items || []).filter(e => e && e.conflict && /CONFLICT|противореч/i.test(String(e.reason || '')))
      .map(e => { const m = /CONFLICT\s+([A-Z]{1,3}\d+)/.exec(String(e.reason || '')); return m ? m[1] : e.id; }));
    legacy.forEach(g => {
      if (byId.has(g.id)) return;
      if (g.reqs.length && g.reqs.every(r => coveredAc.has(String(r.id || r.raw || '')))) return;
      // Пометка ссылается на уже заведённый вопрос реестра (NEEDS_CLARIFICATION: REQ-005 …) — это тот же вопрос, не новый.
      if (out.some(x => x.explicit && findIssueRef([x], g.texts.join(' ')))) return;
      const text = g.texts.join(' '), kinds = sourceKinds(text + ' ' + g.evidence.join(' '));
      const type = conflictIds.has(g.id) ? 'discrepancy' : 'ambiguity', kind = type === 'discrepancy' ? 'conflict' : 'clarification';
      const sources = kinds.map(k => ({ kind: k, label: SOURCE_LABEL[k], ref: g.evidence.filter(e => sourceKinds(e).includes(k)).join(', '), quote: '' }));
      push(Object.assign({}, g, { question: g.texts[0] || '', context: '', kind, type: discrepancyType(kinds, null, kind), issue_type: type, typeLabel: ISSUE_TYPE_LABEL[type], severity: '', blocks_development: false, status: 'new', owner_roles: [], owner: '', decision: '', impact: [], possible_options: [], sources, origin: 'ac_json', explicit: false }));
    });
    return out;
  }
  /** Issue referenced in free text by its exact ID: «REQ-001» must not match «REQ-0010» or «XREQ-001». */
  function findIssueRef(list, text) {
    const s = String(text || '');
    return (list || []).find(x => { const id = String((x && x.id) || ''); if (!id) return false;
      return new RegExp('(^|[^A-Za-z0-9_-])' + id.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?![A-Za-z0-9_])').test(s); }) || null;
  }
  /** State of the last Requirements Review run (discrepancies.json → analysis). ran=false: no run was merged for this feature. */
  function reviewRun(doc) {
    const a = (doc && !Array.isArray(doc) && doc.analysis && typeof doc.analysis === 'object') ? doc.analysis : null;
    const items = Array.isArray(doc) ? doc : ((doc && doc.items) || []);
    if (!a) return { ran: false, at: '', status: '', count: items.length };
    return { ran: true, at: String(a.analyzed_at || ''), status: String(a.status || ''), count: items.length, limitations: Array.isArray(a.limitations) ? a.limitations : [] };
  }
  /** Source coverage (work/source_registry.json → /api/data.source_coverage): counts and the sources that limit the analysis. */
  const COVERAGE_GROUP = { READ: 'read', SOURCE_UNAVAILABLE: 'unavailable', SKIPPED_IRRELEVANT: 'skipped', SKIPPED_DEPTH_LIMIT: 'skipped' };
  function sourceCoverage(list) {
    const rows = (list || []).filter(s => s && typeof s === 'object'), by = g => rows.filter(s => (COVERAGE_GROUP[s.status] || 'other') === g);
    return { total: rows.length, read: by('read').length, unavailable: by('unavailable'), skipped: by('skipped').length, other: by('other') };
  }
  function filterDiscrepancies(list, f) {
    f = f || {}; const q = norm(f.q), kind = f.kind || 'all';
    return (list || []).filter(d => (kind === 'all' || (kind === 'open' && !CLOSED_REQ_STATUS.includes(d.status)) || (kind === 'reconfirm' && d.needs_reconfirmation) || (kind === 'tests_pending' && testUpdateView(d).pending) || (kind === 'blocking' ? (!CLOSED_REQ_STATUS.includes(d.status) && (d.blocks_development || d.severity === 'blocking')) : ( d.kind === kind || d.type === kind || d.issue_type === kind || d.status === kind || d.severity === kind || (d.owner_roles || []).includes(kind) || (d.sources || []).some(s => s.kind === kind)))) &&
      (!q || [d.id, d.type, d.status, d.severity, d.owner, d.decision].concat(d.texts || [], (d.sources || []).flatMap(s => [s.label, s.ref, s.quote]), (d.reqs || []).map(r => r.id || r.raw)).some(v => norm(v).includes(q))));
  }
  /** Кнопки-фильтры Requirements Review. Сохранённый в браузере фильтр, которого нет среди кнопок (например, из старой версии
   *  интерфейса), сбрасывается на Open — иначе список фильтровался бы незаметно, без подсвеченной кнопки. */
  // Two groups in the UI (Status / Type); one saved key `kind`, so filters saved by older versions still resolve.
  const REQ_STATUS_FILTERS = [['all', 'All'], ['open', 'Open'], ['blocking', 'Blocking'], ['resolved', 'Resolved'], ['accepted_risk', 'Accepted Risk'], ['rejected', 'Rejected'], ['reconfirm', 'Needs reconfirmation'], ['tests_pending', 'Cases not updated']];
  const REQ_TYPE_FILTERS = [['discrepancy', 'Discrepancy'], ['missing_requirement', 'Missing Requirement'], ['ambiguity', 'Ambiguity'], ['untestable_requirement', 'Untestable']];
  const REQ_FILTERS = REQ_STATUS_FILTERS.concat(REQ_TYPE_FILTERS);
  function reqFilter(saved) {
    const f = saved && typeof saved === 'object' ? saved : {};
    return { q: typeof f.q === 'string' ? f.q : '', kind: REQ_FILTERS.some(([k]) => k === f.kind) ? f.kind : 'open' };
  }
  function requirementsSummary(list) {
    const unique = [...new Map((list || []).map(x => [x.id, x])).values()];
    return { total: unique.length, open: unique.filter(x => !CLOSED_REQ_STATUS.includes(x.status)).length,
      blocking: unique.filter(x => !CLOSED_REQ_STATUS.includes(x.status) && (x.blocks_development || x.severity === 'blocking')).length,
      resolved: unique.filter(x => x.status === 'resolved').length };
  }

  // ---------------- Requirements Review card (V2 Stage 2) ----------------
  /** Сегменты текста с выделенными противоречащими значениями (values источника). Только разбиение — экранирование в UI. */
  function highlightParts(text, values) {
    const s = String(text || ''), low = s.toLowerCase(), marks = [];
    (values || []).map(v => String(v || '').trim()).filter(Boolean).sort((a, b) => b.length - a.length).forEach(v => {
      let from = 0, i;
      while ((i = low.indexOf(v.toLowerCase(), from)) >= 0) {
        if (!marks.some(m => i < m[1] && i + v.length > m[0])) marks.push([i, i + v.length]);
        from = i + v.length;
      }
    });
    marks.sort((a, b) => a[0] - b[0]);
    const out = []; let pos = 0;
    marks.forEach(([a, b]) => { if (a > pos) out.push({ t: s.slice(pos, a), hit: false }); out.push({ t: s.slice(a, b), hit: true }); pos = b; });
    if (pos < s.length || !out.length) out.push({ t: s.slice(pos), hit: false });
    return out.filter(x => x.t);
  }
  /** Связанные тест-кейсы только по существующим связям: affected_test_cases (ключи), ссылки legacy-вопроса на кейсы,
   *  AC из affected_requirements в source_ref кейса (полный ID). Новые связи не придумываются. */
  function affectedCases(issue, cases, reviews) {
    const out = [], seen = new Set(), list = cases || [];
    const add = (i, via) => { if (i < 0 || i >= list.length || seen.has(i)) return; seen.add(i); const c = list[i] || {};
      out.push({ index: i, key: ckey(c, i), title: c.title || '', status: statusOf(reviews || {}, i), via }); };
    (issue.cases || []).forEach(x => {
      if (x && typeof x === 'object' && Number.isInteger(x.index)) add(x.index, 'question');
      else { const i = list.findIndex((c, n) => ckey(c, n) === String(x)); if (i >= 0) add(i, 'linked'); }
    });
    const ids = (issue.reqs || []).map(r => r.id || r.raw).filter(Boolean);
    if (ids.length) list.forEach((c, i) => {
      const refs = String((c && c.source_ref) || '').split(/[;,\s]+/).map(t => t.replace(/:$/, ''));
      if (ids.some(id => refs.includes(id))) add(i, 'AC');
    });
    return out;
  }
  /** User Story ID вопроса — из ID требований (US46000-AC-11 → US-46000). */
  function issueStories(issue) {
    return [...new Set((issue.reqs || []).map(r => storyOf(r.id || r.raw)).filter(Boolean))].sort();
  }
  const TEST_UPDATE_LABEL = { not_started: 'Not applied to test cases', updating: 'Updating test cases…', updated: 'Test cases updated', no_changes: 'No test changes needed', failed: 'Test case update failed' };
  const BA_STEP_LABEL = { preparing: 'Preparing context', generating: 'AI Generator is updating test cases', validating: 'Python validation and lint', reviewing: 'AI Reviewer is checking changed cases', saving: 'Saving changes' };
  /** Состояние актуализации кейсов по решению (отдельно от статуса вопроса). pending — блокирует экспорт.
   *  aiNoChanges — AI не нашёл, что менять, и ждёт подтверждения QA; run — итог последнего запуска Apply & Update. */
  function testUpdateView(issue) {
    const tu = (issue && issue.test_update) || null;
    if (!tu || !issue || issue.status !== 'resolved') return { state: 'none', label: '', pending: false, running: false, aiNoChanges: false, blocked: false, run: null, errors: [], changed: [], created: [], removals: [], notes: [], platformMissing: [] };
    const st = TEST_UPDATE_LABEL[tu.state] ? tu.state : 'not_started', run = tu.last_run || null;
    const aiNoChanges = st === 'not_started' && !!run && run.outcome === 'no_changes' && (run.decision_version == null || run.decision_version === issue.decision_version);
    const label = aiNoChanges ? 'AI: no test changes needed — confirm' : TEST_UPDATE_LABEL[st];
    return { state: st, label, pending: ['not_started', 'updating', 'failed'].includes(st), by: tu.by || '', step: tu.step || '', stepLabel: BA_STEP_LABEL[tu.step] || '',
      // blocked — проверка перед AI (нет Platform): AI не вызывался, решение сохранено
      blocked: st !== 'updating' && st !== 'updated' && st !== 'no_changes' && !!run && run.outcome === 'blocked' && (run.decision_version == null || run.decision_version === issue.decision_version),
      platformMissing: (run && run.outcome === 'blocked' && run.platform_missing) || [],
      notes: (st === 'updated' && run && run.reviewer && run.reviewer.notes) || [],
      running: st === 'updating', aiNoChanges, run, errors: (run && run.outcome === 'blocked' ? run.errors : tu.errors || (run && run.errors)) || [],
      changed: (st === 'updated' && run && run.changed) || [], created: (st === 'updated' && run && run.created) || [], removals: (st === 'updated' && run && run.remove_proposals) || [] };
  }
  /** Предыдущие версии решения из history (from → to), новые первыми. */
  function decisionHistory(issue) {
    return ((issue && issue.history) || []).filter(h => h && h.changes && (h.changes.decision || h.changes.decision_ref))
      .map(h => ({ at: h.at || '', from: (h.changes.decision || {}).from ?? null, to: (h.changes.decision || {}).to ?? null,
        ref_from: (h.changes.decision_ref || {}).from ?? null, ref_to: (h.changes.decision_ref || {}).to ?? null,
        version: ((h.changes.decision_version || {}).to) ?? null })).reverse();
  }
  /** Пустое решение (или только пробелы) сохранить нельзя. */
  const validResolution = text => !!String(text ?? '').trim();
  /** Выделить конкретные противоречащие значения (values источника) внутри цитаты: **значение**. */
  function markValues(text, values) {
    let out = String(text || '');
    (values || []).filter(v => String(v || '').trim()).sort((a, b) => String(b).length - String(a).length).forEach(v => {
      const i = out.toLowerCase().indexOf(String(v).toLowerCase());
      if (i >= 0 && !/\*\*$/.test(out.slice(0, i))) out = out.slice(0, i) + '**' + out.slice(i, i + String(v).length) + '**' + out.slice(i + String(v).length);
    });
    return out;
  }
  /** Copy Question: готовое сообщение аналитику. Только то, что нужно для решения: что говорит каждый источник
   *  (цитата или явно помеченное описание дизайна, ссылка), в чём разница, вопрос, влияние и варианты.
   *  Без severity / owner / status, fingerprint, путей к файлам и вопросов организации тестирования. */
  function questionMessage(x, meta) {
    meta = meta || {};
    const head = [x.id, meta.title].filter(Boolean).join(' · ') + (x.title ? ' — ' + x.title : '');
    const lines = ['**' + head + '**', ''];
    (x.sources || []).forEach(s => {
      const name = [SOURCE_LABEL[s.kind] || s.kind || 'Source', s.label && s.label !== SOURCE_LABEL[s.kind] ? s.label : '', s.ref && s.ref !== s.url ? s.ref : '']
        .filter(Boolean).join(' · ') + (s.version ? ' (' + s.version + ')' : '');
      if (s.quote) lines.push('• ' + name + ': «' + markValues(String(s.quote).trim(), s.values) + '»');
      else if (s.visual_description) lines.push('• ' + name + ' (описание макета): ' + markValues(s.visual_description, s.values));
      else lines.push('• ' + name);
      if (s.url) lines.push('  ' + s.url);
    });
    if ((x.sources || []).length) lines.push('');
    if (x.context) lines.push(({ missing_requirement: 'Чего не хватает: ', ambiguity: 'Что неоднозначно: ', untestable_requirement: 'Почему нельзя проверить: ' }[x.issue_type || x.type] || 'Разница: ') + x.context);
    lines.push('Вопрос: ' + (x.question || x.title || ''));
    // Варианты, которые уже названы в тексте вопроса, не повторяются.
    const opts = (x.possible_options || []).filter(o => String(o || '').trim() && !norm(x.question).includes(norm(o)));
    if (opts.length) lines.push('Возможные варианты (можно предложить другой): ' + opts.join(' / '));
    if ((x.impact || []).length) lines.push('Влияние: ' + x.impact.join('; '));
    return lines.join('\n');
  }
  /** Export Questions: открытые вопросы для аналитиков — блокирующие первыми, каждый в формате Copy Question. */
  function refinementMarkdown(meta, list) {
    meta = meta || {};
    const open = (list || []).filter(x => !CLOSED_REQ_STATUS.includes(x.status));
    const lines = ['# Requirements Review — вопросы к аналитикам', '', '- Feature: ' + (meta.title || '—'), '- User Stories: ' + ((meta.stories || []).join(', ') || '—'), '- Дата: ' + (meta.date || '—'), ''];
    const block = open.filter(x => x.blocks_development), rest = open.filter(x => !x.blocks_development);
    [['Блокируют разработку', block], ['Остальные вопросы', rest]].forEach(([name, rows]) => {
      if (!rows.length) return;
      lines.push('## ' + name, '');
      rows.forEach(x => lines.push(questionMessage(x, { title: '' }), '', '---', ''));
    });
    if (!open.length) lines.push('Открытых вопросов нет.');
    return lines.join('\n');
  }


  /** Adaptive Review Block: поле QA Comment раскрыто всегда при Needs Fix; при Pending / Approved — только по действию QA. */
  const commentExpanded = (status, userOpen) => status === 'needs_fix' || !!userOpen;
  /** Состояние кнопок экспорта. QA Decisions не учитываются иначе, чем через счётчики — решение не меняется. */
  function exportView(c, exp) {
    exp = exp || { state: 'none' };
    // invalid — JSON собран, но сейчас не проходит lint / сверку наборов кейсов; unconfirmed — новые нерешённые пункты без
    // подтверждения QA; withWarnings — готов, но QA подтвердил экспорт с нерешёнными пунктами (не «полностью готов»).
    return { canExport: c.approved > 0, allApproved: c.total > 0 && c.approved === c.total, state: exp.state || 'none',
      ready: exp.state === 'ready', stale: exp.state === 'stale', failed: exp.state === 'failed', partial: !!exp.partial,
      invalid: exp.state === 'invalid', unconfirmed: exp.state === 'unconfirmed',
      withWarnings: exp.state === 'ready' && !!(exp.acknowledged && exp.acknowledged.count), acknowledged: (exp.acknowledged && exp.acknowledged.count) || 0 };
  }

  /** Готовность экспорта (/api/data.export_readiness): problems — экспорт невозможен, warnings — нужен явный Confirm QA. */
  function readinessView(rd, exp) {
    rd = rd || {}; exp = exp || {};
    const warnings = Array.isArray(rd.warnings) ? rd.warnings : [], problems = Array.isArray(rd.problems) ? rd.problems : [];
    const acked = exp.state === 'ready' && !!(exp.acknowledged && exp.acknowledged.count);
    const n = k => warnings.filter(w => w.kind === k).length;
    return { problems, warnings, sig: rd.warnings_sig || null, needsConfirm: warnings.length > 0 && !acked, acknowledged: acked,
      blocking: n('blocking_question'), sources: n('source_unavailable') + n('source_unread'), lintErrors: ((rd.lint || {}).error_count) || 0,
      openQuestions: rd.open_questions || 0 };
  }

  /** Текст подтверждения QA перед экспортом с нерешёнными пунктами. */
  function confirmText(warnings) {
    const list = (warnings || []).map(w => '• ' + (w.text || w)).join('\n');
    return 'Export with unresolved items?\n\n' + list + '\n\nBA has not decided these questions and/or these sources were not compared with the test cases. ' +
      'The Qase JSON will be marked "confirmed with warnings". Nothing is sent to Qase. Continue?';
  }

  /** Состояние перевода на английский (кнопка Import to Qase): none / running / ready / stale / failed. */
  function translationView(tr) {
    tr = tr || { state: 'none' };
    const st = ['running', 'ready', 'stale', 'failed'].includes(tr.state) ? tr.state : 'none';
    return { state: st, running: st === 'running', ready: st === 'ready', stale: st === 'stale', failed: st === 'failed', step: tr.step || '' };
  }

  /** Состояние импорта в Qase: none / running / done (imported) / changed / failed. */
  function qaseImportView(q) {
    q = q || { state: 'none' };
    const st = ['running', 'done', 'changed', 'failed'].includes(q.state) ? q.state : 'none';
    return { state: st, running: st === 'running', imported: st === 'done', changed: st === 'changed', failed: st === 'failed' };
  }

  // ---------------- Поля Qase и теги (редактор кейса при ревью) ----------------
  // Справочник приходит с сервера (/api/data → fields, из qa_config.json → review_fields). Функции меняют только переданную копию кейса.
  const lc = s => String(s ?? '').trim().toLowerCase();
  /** Значения выпадающего списка: legacy — только если оно уже стоит у кейса; неизвестное текущее значение — отдельной строкой, чтобы не потерять его молча. */
  function fieldOptions(opts, current) {
    const cur = current == null ? '' : String(current);
    const list = (opts || []).filter(o => !o.legacy || o.value === cur);
    if (!list.some(o => o.value === cur) && cur !== '') list.push({ value: cur, label: cur + ' (not in list)', verified: false, unknown: true });
    return list;
  }
  const optionLabel = (opts, v) => { const o = (opts || []).find(x => x.value === (v ?? '')); return o ? o.label : (v ? String(v) : ''); };
  const levelTagList = f => Object.values((f && f.level_tags) || {}).filter(Boolean);
  const layerTagList = f => Object.values((f && f.layer_tags) || {}).filter(Boolean);
  /** Теги, которые задаются через Level / Layer (а не свободным вводом). */
  const reservedTags = f => levelTagList(f).concat(layerTagList(f));
  const isReserved = (t, f) => reservedTags(f).some(r => lc(r) === lc(t));
  /** Свободные теги кейса (ID work item, фича, область, прочие) — всё, кроме тегов уровня и слоя. */
  const freeTags = (c, f) => ((c && c.tags) || []).filter(t => !isReserved(t, f));
  /** Уровень: заменяет тег уровня (ровно один, первым). Тип и приоритет не трогает — их QA выбирает отдельно. */
  function setLevel(c, tag, f) {
    const lv = levelTagList(f), rest = (c.tags || []).filter(t => !lv.some(x => lc(x) === lc(t)));
    c.tags = tag ? [tag].concat(rest) : rest;
    return c;
  }
  /** Слой: меняет layer и синхронно тег слоя (validate_qase_cases.py требует совпадения). */
  function setLayer(c, layer, f) {
    c.layer = layer || '';
    const ly = layerTagList(f), lv = levelTagList(f);
    const tags = (c.tags || []).filter(t => !ly.some(x => lc(x) === lc(t)));
    const want = ((f && f.layer_tags) || {})[layer];
    if (want) { const at = tags.findIndex(t => lv.some(x => lc(x) === lc(t))); tags.splice(at + 1, 0, want); }
    c.tags = tags;
    return c;
  }
  /** Добавление тегов из строки (через запятую). Дубли (без учёта регистра) и теги уровня/слоя не добавляются. */
  function addTags(c, text, f) {
    const tags = (c.tags || []).slice(), added = [], rejected = [];
    String(text ?? '').split(/[,\n]/).map(t => t.trim().replace(/\s+/g, ' ')).filter(Boolean).forEach(t => {
      if (isReserved(t, f)) rejected.push({ tag: t, reason: 'reserved' });
      else if (tags.some(x => lc(x) === lc(t))) rejected.push({ tag: t, reason: 'duplicate' });
      else { tags.push(t); added.push(t); }
    });
    c.tags = tags;
    return { added, rejected };
  }
  function removeTag(c, tag) { c.tags = (c.tags || []).filter(t => t !== tag); return c; }
  /** Case Kind — кастомное поле Qase (id из qa_config.json); значение хранится списком: ["Checklist"]. */
  function caseKindOf(c, def) {
    const id = def ? def.id : 3, fld = ((c && c.custom_fields) || []).find(x => x && x.id === id);
    return fld && Array.isArray(fld.value) && fld.value.length ? String(fld.value[0]) : '';
  }
  function setCaseKind(c, value, def) {
    const id = def ? def.id : 3, list = (c.custom_fields || []).slice(), k = list.findIndex(x => x && x.id === id);
    if (k >= 0) list[k] = Object.assign({}, list[k], { value: [value] });
    else list.unshift(Object.assign(clone(def || { id, title: 'Case Kind' }), { value: [value] }));
    c.custom_fields = list;
    return c;
  }
  /** Platform и другие кастомные поля-списки Qase (def из qa_config.json: id/title) — то же хранение, что у Case Kind. */
  const customOf = (c, def) => (def ? caseKindOf(c, def) : '');
  const setCustom = (c, value, def) => (def ? setCaseKind(c, value, def) : c);
  /** Подсказки по тегам до сохранения (финальная проверка — validate_qase_cases.py при сборке Qase JSON). */
  function tagWarnings(c, f) {
    const tags = (c && c.tags) || [], out = [];
    const lv = tags.filter(t => levelTagList(f).includes(t));
    if (lv.length !== 1) out.push('Level tag: exactly one of ' + levelTagList(f).join(' / ') + ' is required');
    const want = ((f && f.layer_tags) || {})[c && c.layer];
    if (!c || !c.layer) out.push('Layer is not set');
    else if (want && !tags.includes(want)) out.push('Layer tag "' + want + '" is missing');
    if (!tags.some(t => /^\d+$/.test(String(t)))) out.push('Work item ID tag (e.g. 46075) is missing');
    if (!freeTags(c, f).some(t => !/^\d+$/.test(String(t)))) out.push('No feature / area tag');
    return out;
  }
  /** Сьют кейса внутри папки фичи: 'Member Area / Verification'; '' — кейс прямо в папке фичи (build_qase.py → case.suite). */
  const suiteOf = c => (Array.isArray(c && c.suite) ? c.suite.map(s => String(s ?? '').trim()).filter(Boolean).join(' / ') : '');
  /** Список кейсов с заголовками сьютов: [{suite, count}] перед первым кейсом каждой группы, иначе {i}.
   *  Заголовки только если у фичи есть сьюты; порядок кейсов не меняется (draft уже в порядке дерева). */
  /** collapsed — {имя сьюта: true}: свёрнутый сьют даёт только заголовок (с collapsed: true), его кейсы не выводятся. */
  function withSuiteHeaders(cases, order, collapsed) {
    if (!order.some(i => suiteOf(cases[i]))) return order.map(i => ({ i }));
    const out = [], counts = {}, cl = collapsed || {};
    order.forEach(i => { const s = suiteOf(cases[i]); counts[s] = (counts[s] || 0) + 1; });
    let prev = null;
    order.forEach(i => {
      const s = suiteOf(cases[i]);
      if (s !== prev) { out.push(cl[s] ? { suite: s, count: counts[s], collapsed: true } : { suite: s, count: counts[s] }); prev = s; }
      if (!cl[s]) out.push({ i });
    });
    return out;
  }
  /** Запасной справочник полей Qase — копия qa_config.json → review_fields (тест сверяет их). Используется, если сервер
   *  не прислал fields (например, процесс запущен до обновления server.py): редактор полей работает и без перезапуска. */
  const DEFAULT_FIELDS = {"options": {"status": [{"value": "actual", "label": "Actual", "verified": true}, {"value": "draft", "label": "Draft", "verified": true}, {"value": "deprecated", "label": "Deprecated", "verified": false}, {"value": "ai-reviewed", "label": "AI reviewed", "verified": false}], "priority": [{"value": "undefined", "label": "Not set", "verified": true}, {"value": "high", "label": "High", "verified": true}, {"value": "medium", "label": "Medium", "verified": true}, {"value": "low", "label": "Low", "verified": true}], "type": [{"value": "other", "label": "Other", "verified": true}, {"value": "smoke", "label": "Smoke", "verified": true}, {"value": "regression", "label": "Regression", "verified": true}], "layer": [{"value": "", "label": "Not set", "verified": true}, {"value": "e2e", "label": "E2E", "verified": true}, {"value": "functional", "label": "Functional", "verified": true}, {"value": "api-integration", "label": "API Integration", "verified": false}, {"value": "api", "label": "API", "verified": false}, {"value": "contract", "label": "Contract", "verified": false}, {"value": "unit", "label": "Unit", "verified": false}], "automation": [{"value": "is-not-automated", "label": "Manual", "verified": true}, {"value": "automated", "label": "Automated", "verified": true}], "case_kind": [{"value": "Test case", "label": "Test case", "verified": false}, {"value": "Checklist", "label": "Checklist", "verified": true}], "platform": [{"value": "All (Web + Mobile)", "label": "All (Web + Mobile)", "slug": "all-web-mobile", "verified": true}, {"value": "Web", "label": "Web", "slug": "web", "verified": true}, {"value": "Mobile", "label": "Mobile", "slug": "mobile", "verified": true}]}, "level_tags": {"smoke": "Smoke", "critical_path": "Critical Path", "extended": "Extended"}, "layer_tags": {"functional": "Functional", "e2e": "E2E", "api": "API", "api-integration": "API Integration", "contract": "Contract", "unit": "Unit"}, "case_kind": {"id": 3, "internal_id": 3, "title": "Case Kind", "type": 3, "value": ["Checklist"]}, "area_tags": ["Manager Area", "Member Area", "Support Area", "Mobile"], "platform": {"id": 4, "internal_id": 4, "title": "Platform", "type": 3}};
  const fieldsOr = f => (f && f.options && Object.keys(f.options).length ? f : DEFAULT_FIELDS);

  // ---------------- Генерация порциями и пути (docs/BATCH_GENERATION_SPEC.md §10.3) ----------------
  const QASE_ROOT = 'Feature Testing — In Progress';
  const GEN_STATE = { planning: 'Building the plan', plan_ready: 'Plan ready — waiting for QA approval', approved: 'Plan approved — generation not started',
    generating: 'Generating test cases', generated: 'Generated — assembling', assembled: 'Assembled — AI review pending', reviewing: 'AI review',
    fixing: 'AI fix round', ready: 'Generated', blocked: 'Generation blocked', failed: 'Generation failed', unknown: 'Generation state unknown' };
  const hhmm = ts => { const m = /T(\d\d:\d\d)/.exec(String(ts || '')); return m ? m[1] : ''; };
  function batchesText(b) {
    b = b || {}; const n = k => Number(b[k] || 0), total = n('done') + n('running') + n('failed') + n('blocked');
    if (!total) return '';
    return 'Batches: ' + n('done') + ' done' + (n('running') ? ', ' + n('running') + ' running' : '') + (n('failed') ? ', ' + n('failed') + ' failed' : '') + (n('blocked') ? ', ' + n('blocked') + ' blocked' : '');
  }
  /** /api/data.generation → строка прогресса для страницы фичи; null — генерации порциями нет и драйвер не работает. */
  function generationView(g) {
    if (!g) return null;
    const lease = g.lease && g.lease.kind !== 'dashboard' ? g.lease : null;
    if (!g.exists && !lease) return null;
    const reasons = (g.unavailable || []).map(String);
    const parts = [];
    if (g.exists) {
      const a = g.approval || {};
      parts.push(a.valid ? 'Plan approved ' + hhmm(a.approved_at) + (a.via ? ' (' + (a.via === 'chat' ? 'in chat' : 'full pipeline request') + ')' : '')
        : a.approved_at ? 'Plan approval outdated' : 'Plan not approved yet');
      if (g.items && g.items.total) parts.push('Items: ' + (g.items.done || 0) + '/' + g.items.total + ' done' + (g.items.blocked ? ', ' + g.items.blocked + ' blocked' : ''));
      const bt = batchesText(g.batches); if (bt) parts.push(bt);
      if (g.compact && g.compact.state === 'dashboard') parts.push('edited in Dashboard after assembly');
    }
    if (lease) parts.push('running now: ' + (lease.operation || lease.kind));
    const state = g.exists ? (g.state || 'unknown') : 'generating';
    const label = g.exists ? (GEN_STATE[state] || state) : 'Batch generation is running';
    const tone = state === 'failed' || state === 'blocked' || g.status_error ? 'error' : (state === 'ready' && !reasons.length && !lease) ? 'ok' : 'warn';
    return { label, state, parts, reasons: g.blocked_reason && !reasons.some(r => r.includes(g.blocked_reason)) && state !== 'ready' ? reasons.concat(String(g.blocked_reason)) : reasons, tone,
      error: g.status_error || '' };
  }
  /** Карточка фичи (jobs[].generation — краткое состояние) → значок; null — генерации нет. */
  function generationBadge(b) {
    if (!b) return null;
    if (!b.state) return b.lease ? { text: 'Generating…', tone: 'warn', title: 'Running now: ' + (b.operation || b.lease) } : null;
    const prog = b.total ? ' ' + (b.done || 0) + '/' + b.total : '';
    const bt = batchesText(b.batches);
    const title = [GEN_STATE[b.state] || b.state, b.total ? 'Items: ' + (b.done || 0) + '/' + b.total + ' done' : '', bt, b.blocked_reason || '', b.lease ? 'Running now: ' + (b.operation || b.lease) : ''].filter(Boolean).join('\n');
    if (b.state === 'ready') return { text: 'Generated' + prog, tone: 'ok', title };
    if (b.state === 'failed' || b.state === 'blocked') return { text: (b.state === 'failed' ? 'Generation failed' : 'Generation blocked') + prog, tone: 'error', title };
    if (b.state === 'plan_ready') return { text: 'Plan awaits approval', tone: 'warn', title };
    return { text: 'Generating' + prog, tone: 'warn', title };
  }
  /** Рабочая папка (job): название и откуда оно. suite_path[0] — только запасной вариант: это не папка в Qase. */
  function workingFolder(job, draft) {
    const sp = Array.isArray(draft && draft.suite_path) ? draft.suite_path.filter(Boolean) : (job && job.suite_path) || [];
    if (job && job.title && job.title_source !== 'suite_path') return { id: job.id, title: job.title, fromSuitePath: false, legacy: !!job.legacy, suitePath: sp };
    const t = (job && job.title) || sp[0] || (draft && draft.project) || (job && job.id) || '';
    return { id: job ? job.id : '', title: t, fromSuitePath: !!sp.length && t === sp[0], legacy: !!(job && job.legacy), suitePath: sp };
  }
  /** Папка фичи в Qase: фактическая после импорта, иначе планируемая (название подтверждается в окне Import to Qase). */
  function qaseFolder(job, plannedTitle, imported) {
    if (imported && imported.feature_title) return { path: QASE_ROOT + ' / ' + imported.feature_title, feature: imported.feature_title, planned: false, url: (job && job.qase && job.qase.url) || imported.feature_suite_url || '' };
    const ft = String(plannedTitle || '').trim();
    return { path: QASE_ROOT + ' / ' + (ft || '<ID> | <Feature>'), feature: ft, planned: true, url: '' };
  }
  /** Путь назначения группы кейсов в Qase: <папка фичи> / <case.suite>. */
  const qaseGroupPath = (feature, suite) => [feature || 'Feature folder', suite].filter(Boolean).join(' / ');
  /** Планируемое имя папки фичи для карточки другой фичи (как defaultFeatureTitle: «<ID> | <Фича>»). */
  function plannedFeatureTitle(job) {
    const t = String((job && job.title) || ''), sp = (job && job.suite_path) || [];
    if (/^\d+ \| /.test(t)) return t;
    if (sp[0] && /^\d+ \| /.test(sp[0])) return sp[0];
    const id = String((job && !job.legacy && job.id) || '').replace(/\D/g, '');
    return (id ? id + ' | ' : '') + t;
  }
  const fmtTime = s => Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');

  return { esc, ckey, clone, norm, STATUSES, STATUS_LABEL, PRIORITIES, INVALIDATED_MSG, AI_STATUSES, statusOf, counts, matchesQuery,
    filterCases, neighbor, normalizeCase, stable, sameCase, hash, caseHash, validCase, moveItem, emptyStep, storyOf, deriveMeta,
    acKey, fmtTime,
    stepColumns, progress, lineCount, levelOf, LEVEL_TAGS, openQuestions, filterQuestions, discrepancies, filterDiscrepancies, REQ_FILTERS, REQ_STATUS_FILTERS, REQ_TYPE_FILTERS, findIssueRef, reviewRun, sourceCoverage, reqFilter, requirementsSummary, refinementMarkdown, questionMessage, markValues, highlightParts, affectedCases, issueStories, testUpdateView, TEST_UPDATE_LABEL, BA_STEP_LABEL, decisionHistory, validResolution, SOURCE_LABEL, REQ_TYPES, REQ_STATUS, CLOSED_REQ_STATUS, ISSUE_TYPE_LABEL, exportView, readinessView, confirmText, translationView, qaseImportView, commentExpanded,
    fieldOptions, optionLabel, reservedTags, freeTags, setLevel, setLayer, addTags, removeTag, caseKindOf, setCaseKind, customOf, setCustom, tagWarnings, DEFAULT_FIELDS, fieldsOr, suiteOf, withSuiteHeaders,
    BA_FILTERS, baView, baMatches, textDiff, stepsDiff, caseDiff, baDiffView,
    QF_COMMENT_MAX, QF_PHASE, QF_TITLE, QF_SHORT, QF_UNAPPLIED, qaFixCheck, qaFixError, qaFixView, qaFixRetryInfo, qaFixMarker, qaFixSummary, gateSummary,
    QASE_ROOT, GEN_STATE, generationView, generationBadge, workingFolder, qaseFolder, qaseGroupPath, plannedFeatureTitle };
});
