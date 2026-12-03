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
  function filterCases(cases, reviews, f) {
    f = f || {};
    const status = f.status || 'all', priority = f.priority || 'all';
    return cases.map((_, i) => i).filter(i =>
      matchesQuery(cases[i], i, f.q) &&
      (status === 'all' || statusOf(reviews, i) === status) &&
      (priority === 'all' || String(cases[i].priority || '').toLowerCase() === priority));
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

  /** Метаданные проекта только из реальных данных: suite_path/project, ID историй из AC и пути источника. */
  function deriveMeta(draft, coverage) {
    draft = draft || {}; coverage = coverage || {};
    const suite = Array.isArray(draft.suite_path) ? draft.suite_path.filter(Boolean) : [];
    const ids = new Set();
    (coverage.items || []).forEach(e => { const s = e.story || storyOf(e.id); if (s) ids.add(s); });
    const folder = /(?:^|\/)([A-Z]+-\d+)(?:\/|_)/.exec(String(coverage.source || ''));
    if (folder) ids.add(folder[1]);
    const sorted = [...ids].sort();
    return {
      title: suite[0] || draft.project || '',
      subtitle: suite.slice(1).join(' / '),
      project: draft.project || '',
      ba: sorted.filter(s => s.startsWith('BA-')),
      stories: sorted.filter(s => !s.startsWith('BA-')),
      source: coverage.source || '',
    };
  }

  // Фильтры Coverage. Ключи совместимы с V2 (covered = Generated, attention = AI review required). Категории пересекаются.
  const COVERAGE_FILTERS = ['all', 'covered', 'approved', 'not_covered', 'conflict', 'attention'];
  const COVERAGE_FILTER_LABEL = { all: 'All', covered: 'Generated', approved: 'Approved', not_covered: 'Not covered', conflict: 'Conflict', attention: 'AI review required' };
  const AI_NEEDS = ['NEEDS_FIX', 'NEEDS_CLARIFICATION'];
  /** AI review required: хотя бы у одного связанного кейса вердикт AI NEEDS_*. Решение QA сюда не входит. */
  const aiReviewRequired = e => (e.cases || []).some(x => AI_NEEDS.includes(x.ai_status)) || (e.attention || []).length > 0;
  function matchCoverage(e, status) {
    switch (status) {
      case 'all': return true;
      case 'approved': return !!e.approved;
      case 'attention': return aiReviewRequired(e);
      default: return e.status === status;
    }
  }
  function filterCoverage(items, f) {
    f = f || {};
    const q = norm(f.q), status = f.status || 'all', story = f.story || 'all';
    return (items || []).filter(e =>
      (!q || norm(e.id).includes(q) || norm(e.quote).includes(q) || norm(e.reason).includes(q)) &&
      (story === 'all' || (e.story || storyOf(e.id) || '—') === story) &&
      matchCoverage(e, status));
  }
  /** Количество требований в каждой категории фильтра — по всем требованиям, независимо от текущего поиска/фильтра. */
  function coverageFilterCounts(items) {
    const r = {};
    COVERAGE_FILTERS.forEach(k => { r[k] = (items || []).filter(e => matchCoverage(e, k)).length; });
    return r;
  }
  /** Взаимоисключающий сегмент диаграммы: approved ⊂ covered; conflict и not_covered — только без связанных кейсов (server.py). */
  function coverageBucket(e) {
    if (e.status === 'covered') return e.approved ? 'approved' : 'generated';
    if (e.status === 'conflict') return 'conflict';
    return 'not_covered';
  }
  const BUCKET_LABEL = { approved: 'Approved', generated: 'Generated', conflict: 'Conflict', not_covered: 'Not covered' };
  /** Сводка из items (реальные данные). Сумма сегментов всегда равна total; один AC учитывается один раз. */
  function coverageSummary(items) {
    items = items || [];
    const ids = new Set(items.map(e => e.id));
    const b = { approved: 0, generated: 0, conflict: 0, not_covered: 0 };
    items.forEach(e => { b[coverageBucket(e)]++; });
    const total = items.length, covered = b.approved + b.generated;
    return { total, covered, approved: b.approved, not_covered: b.not_covered, conflict: b.conflict,
      attention: items.filter(aiReviewRequired).length, buckets: b,
      generatedPct: pct(covered, total), approvedPct: pct(b.approved, total), duplicateIds: total - ids.size };
  }
  /** Ссылки на AC в тексте конфликта: «US-46000 AC-11», «BA-45957 AC-3», «US46000-AC-11». Сопоставление по номерам (AC-3 = AC-03). */
  const REF_RE = /\b([A-Z]{2,})-?(\d+)[\s-]*AC-?(\d+)\b/g;
  const refKey = (p, n, a) => p + Number(n) + '#' + Number(a);
  function acKey(id) { const m = /^([A-Z]{2,})-?(\d+)-AC-?(\d+)$/.exec(String(id || '')); return m ? refKey(m[1], m[2], m[3]) : null; }
  /** Стороны противоречия: текущее требование и требования, на которые ссылается описание конфликта. Ничего не изменяет. */
  function conflictSides(entry, items) {
    const byKey = new Map(); (items || []).forEach(e => { const k = acKey(e.id); if (k) byKey.set(k, e); });
    const self = acKey(entry && entry.id), seen = new Set(), others = [], missing = [];
    let m; REF_RE.lastIndex = 0;
    const text = String((entry && entry.reason) || '');
    while ((m = REF_RE.exec(text))) {
      const k = refKey(m[1], m[2], m[3]); if (k === self || seen.has(k)) continue; seen.add(k);
      if (byKey.has(k)) others.push(byKey.get(k)); else missing.push(m[0]);
    }
    return { others, missing };
  }
  function groupByStory(items) {
    const map = new Map();
    (items || []).forEach(e => { const s = e.story || storyOf(e.id) || '—'; if (!map.has(s)) map.set(s, []); map.get(s).push(e); });
    return [...map.entries()].sort((a, b) => (a[0].startsWith('BA-') ? 0 : 1) - (b[0].startsWith('BA-') ? 0 : 1) || a[0].localeCompare(b[0]))
      .map(([story, list]) => ({ story, items: list, covered: list.filter(e => e.status === 'covered').length, approved: list.filter(e => e.approved).length }));
  }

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

  // Open Questions — только из существующих данных: open_questions кейсов и конфликты требований (ac.json → coverage.items).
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
    (items || []).filter(e => e.status === 'conflict').forEach(e => {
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
    return { kind: src.kind || src.type || 'unknown', label: src.label || src.title || SOURCE_LABEL[src.kind || src.type] || 'Source', ref: src.ref || src.reference || src.url || '', url: src.url || '', quote: src.quote || src.text || '', visual_description: src.visual_description || '', version: src.version || src.date || '', content_hash: src.content_hash || '' };
  }
  function discrepancies(cases, items, explicitDoc) {
    const legacy = openQuestions(cases, items), explicit = Array.isArray(explicitDoc) ? explicitDoc : ((explicitDoc && explicitDoc.items) || []);
    const out = [], byId = new Map();
    const push = d => { const id = String(d.id || 'D' + (out.length + 1)); if (byId.has(id)) return; const x = Object.assign({}, d, { id }); byId.set(id, x); out.push(x); };
    explicit.forEach((d, i) => {
      if (!d || typeof d !== 'object') return;
      const text = String(d.question || d.summary || d.description || d.issue || ''), sources = (d.sources || [d.source_a, d.source_b]).map(normalizeSource).filter(Boolean);
      const kinds = [...new Set(sources.map(s => s.kind).concat(sourceKinds(text)))];
      const legacyKind = discrepancyKind(text, kinds, d.kind), type = REQ_TYPES.includes(d.type) ? d.type : (legacyKind === 'conflict' ? 'discrepancy' : legacyKind === 'missing' ? 'missing_requirement' : 'ambiguity');
      push({ id: d.id || 'REQ-' + String(i + 1).padStart(3, '0'), fingerprint: d.fingerprint || '', texts: [text].filter(Boolean), question: text, title: d.title || '', context: d.context || d.description || '', kind: legacyKind, type, issue_type: type, typeLabel: ISSUE_TYPE_LABEL[type] || discrepancyType(kinds, d.type, legacyKind), category: d.category || '', severity: d.severity || (d.blocks || d.blocks_development ? 'blocking' : 'major'), blocks_development: !!(d.blocks || d.blocks_development), status: REQ_STATUS.includes(d.status) ? d.status : 'new',
        owner_roles: d.owner_roles || (d.owner ? [d.owner] : []), owner: (d.owner_roles || []).join(', ') || d.owner || '', decision: d.decision || '', decided_by: d.decided_by || '', impact: Array.isArray(d.impact) ? d.impact : (d.impact ? [d.impact] : []), possible_options: d.possible_options || [], sources, cases: d.affected_test_cases || d.cases || [], reqs: (d.affected_requirements || d.requirements || d.reqs || []).map(r => typeof r === 'string' ? { id: r, raw: r } : r), evidence: d.evidence || [], first_seen_at: d.first_seen_at || '', last_seen_at: d.last_seen_at || '', analysis_run_id: d.analysis_run_id || '', history: d.history || [], explicit: true });
    });
    legacy.forEach(g => {
      if (byId.has(g.id)) return;
      const text = g.texts.join(' '), kinds = sourceKinds(text + ' ' + g.evidence.join(' '));
      const kind = discrepancyKind(text, kinds, g.kinds.includes('requirement') ? 'conflict' : null);
      const sources = kinds.map(k => ({ kind: k, label: SOURCE_LABEL[k], ref: g.evidence.filter(e => sourceKinds(e).includes(k)).join(', '), quote: '' }));
      const type = kind === 'conflict' ? 'discrepancy' : 'ambiguity';
      push(Object.assign({}, g, { question: g.texts[0] || '', context: '', kind, type: discrepancyType(kinds, null, kind), issue_type: type, typeLabel: ISSUE_TYPE_LABEL[type], severity: kind === 'conflict' ? 'major' : 'minor', blocks_development: false, status: 'new', owner_roles: [], owner: '', decision: '', impact: [], possible_options: [], sources, explicit: false }));
    });
    return out;
  }
  function filterDiscrepancies(list, f) {
    f = f || {}; const q = norm(f.q), kind = f.kind || 'all';
    return (list || []).filter(d => (kind === 'all' || (kind === 'open' && !CLOSED_REQ_STATUS.includes(d.status)) || (kind === 'blocking' && (d.blocks_development || d.severity === 'blocking')) || d.kind === kind || d.type === kind || d.issue_type === kind || d.status === kind || d.severity === kind || (d.owner_roles || []).includes(kind) || (d.sources || []).some(s => s.kind === kind)) &&
      (!q || [d.id, d.type, d.status, d.severity, d.owner, d.decision].concat(d.texts || [], (d.sources || []).flatMap(s => [s.label, s.ref, s.quote]), (d.reqs || []).map(r => r.id || r.raw)).some(v => norm(v).includes(q))));
  }
  function requirementsSummary(list) {
    const unique = [...new Map((list || []).map(x => [x.id, x])).values()];
    return { total: unique.length, open: unique.filter(x => !CLOSED_REQ_STATUS.includes(x.status)).length,
      blocking: unique.filter(x => !CLOSED_REQ_STATUS.includes(x.status) && (x.blocks_development || x.severity === 'blocking')).length,
      resolved: unique.filter(x => x.status === 'resolved').length };
  }
  function refinementMarkdown(meta, list) {
    const open = (list || []).filter(x => !CLOSED_REQ_STATUS.includes(x.status));
    const lines = ['# Requirements Review — Refinement Questions', '', '- Feature: ' + (meta.title || '—'), '- User Stories: ' + ((meta.stories || []).join(', ') || '—'), '- Analysis date: ' + (meta.date || '—'), '- Preliminary readiness: ' + (meta.readiness || (open.some(x => x.blocks_development || x.severity === 'blocking') ? 'Not Ready' : 'Analysis Incomplete')), ''];
    const groups = [['Blocking Questions', x => x.blocks_development || x.severity === 'blocking'], ['Business Logic', x => /business/i.test(x.category + ' ' + x.impact.join(' '))], ['Security', x => /security|auth/i.test(x.category + ' ' + x.impact.join(' '))], ['Integrations', x => /integration|api/i.test(x.category + ' ' + x.impact.join(' '))], ['Validation', x => /validation|testability/i.test(x.category + ' ' + x.impact.join(' '))], ['UI/UX', x => /ui|ux|design/i.test(x.category + ' ' + x.impact.join(' '))], ['Scope & Dependencies', x => ['scope_clarification','dependency'].includes(x.issue_type || x.type)], ['Other Questions', () => true]];
    const used = new Set(); groups.forEach(([name, match]) => { const rows = open.filter(x => !used.has(x.id) && match(x)); if (!rows.length) return; lines.push('## ' + name, ''); rows.forEach(x => { used.add(x.id); const typ=x.issue_type || x.type; lines.push('### ' + x.id + ' — ' + (x.question || x.title || 'Question'), '', '- Type: ' + (ISSUE_TYPE_LABEL[typ] || typ), '- Severity: ' + x.severity, '- Owner: ' + ((x.owner_roles || []).join(' / ') || '—'), '- Sources: ' + ((x.sources || []).map(s => s.label || SOURCE_LABEL[s.kind] || s.kind).join('; ') || '—')); if (x.context) lines.push('- Context: ' + x.context); if ((x.impact || []).length) lines.push('- Impact: ' + x.impact.join('; ')); (x.sources || []).filter(s => s.quote || s.visual_description).forEach(s => lines.push('  - Evidence (' + (s.label || s.kind) + '): ' + (s.quote || s.visual_description))); lines.push(''); }); });
    return lines.join('\n');
  }

  /** Adaptive Review Block: поле QA Comment раскрыто всегда при Needs Fix; при Pending / Approved — только по действию QA. */
  const commentExpanded = (status, userOpen) => status === 'needs_fix' || !!userOpen;
  /** Состояние кнопок экспорта. QA Decisions не учитываются иначе, чем через счётчики — решение не меняется. */
  function exportView(c, exp) {
    exp = exp || { state: 'none' };
    return { canExport: c.approved > 0, allApproved: c.total > 0 && c.approved === c.total, state: exp.state || 'none',
      ready: exp.state === 'ready', stale: exp.state === 'stale', failed: exp.state === 'failed', partial: !!exp.partial };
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
  function withSuiteHeaders(cases, order) {
    if (!order.some(i => suiteOf(cases[i]))) return order.map(i => ({ i }));
    const out = [], counts = {};
    order.forEach(i => { const s = suiteOf(cases[i]); counts[s] = (counts[s] || 0) + 1; });
    let prev = null;
    order.forEach(i => { const s = suiteOf(cases[i]); if (s !== prev) { out.push({ suite: s, count: counts[s] }); prev = s; } out.push({ i }); });
    return out;
  }
  /** Запасной справочник полей Qase — копия qa_config.json → review_fields (тест сверяет их). Используется, если сервер
   *  не прислал fields (например, процесс запущен до обновления server.py): редактор полей работает и без перезапуска. */
  const DEFAULT_FIELDS = {"options": {"status": [{"value": "actual", "label": "Actual", "verified": true}, {"value": "draft", "label": "Draft", "verified": true}, {"value": "deprecated", "label": "Deprecated", "verified": false}, {"value": "ai-reviewed", "label": "AI reviewed", "verified": false}], "priority": [{"value": "undefined", "label": "Not set", "verified": true}, {"value": "high", "label": "High", "verified": true}, {"value": "medium", "label": "Medium", "verified": true}, {"value": "low", "label": "Low", "verified": true}], "type": [{"value": "other", "label": "Other", "verified": true}, {"value": "smoke", "label": "Smoke", "verified": true}, {"value": "regression", "label": "Regression", "verified": true}], "layer": [{"value": "", "label": "Not set", "verified": true}, {"value": "e2e", "label": "E2E", "verified": true}, {"value": "functional", "label": "Functional", "verified": true}, {"value": "api-integration", "label": "API Integration", "verified": false}, {"value": "api", "label": "API", "verified": false}, {"value": "contract", "label": "Contract", "verified": false}, {"value": "unit", "label": "Unit", "verified": false}], "automation": [{"value": "is-not-automated", "label": "Manual", "verified": true}], "case_kind": [{"value": "Test case", "label": "Test case", "verified": false}, {"value": "Checklist", "label": "Checklist", "verified": true}], "platform": [{"value": "All (Web + Mobile)", "label": "All (Web + Mobile)", "slug": "all-web-mobile", "verified": true}, {"value": "Web", "label": "Web", "slug": "web", "verified": true}, {"value": "Mobile", "label": "Mobile", "slug": "mobile", "verified": true}]}, "level_tags": {"smoke": "Smoke", "critical_path": "Critical Path", "extended": "Extended"}, "layer_tags": {"functional": "Functional", "e2e": "E2E", "api": "API", "api-integration": "API Integration", "contract": "Contract", "unit": "Unit"}, "case_kind": {"id": 3, "internal_id": 3, "title": "Case Kind", "type": 3, "value": ["Checklist"]}, "area_tags": ["Manager Area", "Member Area", "Support Area", "Mobile"], "platform": {"id": 4, "internal_id": 4, "title": "Platform", "type": 3}};
  const fieldsOr = f => (f && f.options && Object.keys(f.options).length ? f : DEFAULT_FIELDS);
  const pct = (n, d) => (d ? Math.round((n / d) * 100) : 0);
  const fmtTime = s => Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');

  return { esc, ckey, clone, norm, STATUSES, STATUS_LABEL, PRIORITIES, INVALIDATED_MSG, AI_STATUSES, statusOf, counts, matchesQuery,
    filterCases, neighbor, normalizeCase, stable, sameCase, hash, caseHash, validCase, moveItem, emptyStep, storyOf, deriveMeta,
    COVERAGE_FILTERS, COVERAGE_FILTER_LABEL, filterCoverage, coverageFilterCounts, aiReviewRequired, coverageBucket, BUCKET_LABEL,
    coverageSummary, acKey, conflictSides, groupByStory, pct, fmtTime,
    stepColumns, progress, lineCount, levelOf, LEVEL_TAGS, openQuestions, filterQuestions, discrepancies, filterDiscrepancies, requirementsSummary, refinementMarkdown, SOURCE_LABEL, REQ_TYPES, REQ_STATUS, CLOSED_REQ_STATUS, ISSUE_TYPE_LABEL, exportView, translationView, qaseImportView, commentExpanded,
    fieldOptions, optionLabel, reservedTags, freeTags, setLevel, setLayer, addTags, removeTag, caseKindOf, setCaseKind, customOf, setCustom, tagWarnings, DEFAULT_FIELDS, fieldsOr, suiteOf, withSuiteHeaders };
});
