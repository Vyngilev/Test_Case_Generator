// Тесты чистой логики Dashboard (review/static/logic.js). Запуск: node --test review/tests/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const L = require('../static/logic.js');

const mk = (key, title, priority = 'high', extra = {}) => ({ case_key: key, title, priority, description: 'd', source_ref: 'US1-AC-01', steps_type: 'classic',
  steps: [{ position: 1, action: 'a', data: '', expected_result: 'r', steps: [] }], postconditions: null, ...extra });
const cases = [mk('COMP-MGR-001', 'Compromised accounts: сохранить пометку'), mk('COMP-MOB-009', 'Mobile: завершить сессию', 'medium'),
  mk('API-003', 'API: retry письма', 'low'), mk('X-4', 'Очень длинное название '.repeat(20), 'medium')];
const reviews = { 0: { status: 'approved' }, 1: { status: 'needs_fix' }, 3: { status: 'bogus' } };

test('XSS: esc экранирует HTML-спецсимволы', () => {
  assert.equal(L.esc('<img src=x onerror="alert(1)">&\''), '&lt;img src=x onerror=&quot;alert(1)&quot;&gt;&amp;&#39;');
  assert.equal(L.esc(null), ''); assert.equal(L.esc(undefined), ''); assert.equal(L.esc(0), '0');
});

test('Review status и counts/progress', () => {
  assert.equal(L.statusOf(reviews, 3), 'pending'); // неизвестный статус → pending
  const c = L.counts(cases, reviews);
  assert.deepEqual([c.total, c.approved, c.needs_fix, c.pending, c.reviewed, c.progress, c.approvedPct, c.completed], [4, 1, 1, 2, 2, 50, 25, false]);
  assert.equal(L.counts([], {}).progress, 0);
  assert.equal(L.counts([cases[0]], { 0: { status: 'approved' } }).completed, true);
});

test('Search: по названию (RU/EN), ключу и номеру TC, регистронезависимо', () => {
  assert.deepEqual(L.filterCases(cases, reviews, { q: 'СОХРАНИТЬ' }), [0]);
  assert.deepEqual(L.filterCases(cases, reviews, { q: 'retry' }), [2]);
  assert.deepEqual(L.filterCases(cases, reviews, { q: 'mob-009' }), [1]);
  assert.deepEqual(L.filterCases(cases, reviews, { q: 'tc 3' }), [2]);
  assert.deepEqual(L.filterCases(cases, reviews, { q: '  ' }), [0, 1, 2, 3]);
  assert.deepEqual(L.filterCases(cases, reviews, { q: 'нет такого' }), []);
});

test('Filters: статус и priority, комбинированно', () => {
  assert.deepEqual(L.filterCases(cases, reviews, { status: 'pending' }), [2, 3]);
  assert.deepEqual(L.filterCases(cases, reviews, { priority: 'medium' }), [1, 3]);
  assert.deepEqual(L.filterCases(cases, reviews, { status: 'pending', priority: 'medium' }), [3]);
});

test('Navigation: neighbor в отфильтрованном порядке и вне его', () => {
  const order = [1, 3, 5];
  assert.equal(L.neighbor(order, 3, 1), 5); assert.equal(L.neighbor(order, 3, -1), 1);
  assert.equal(L.neighbor(order, 5, 1), null); assert.equal(L.neighbor(order, 1, -1), null);
  assert.equal(L.neighbor(order, 2, 1), 3); assert.equal(L.neighbor(order, 2, -1), 1); // текущий не в фильтре
  assert.equal(L.neighbor([], 0, 1), null);
});

test('Edit: normalizeCase повторяет прежний collect() — позиции и пустые postconditions', () => {
  const c = mk('K', 't', 'high', { postconditions: '   ', steps: [{ action: 'b' }, { position: 7, action: 'a' }] });
  const n = L.normalizeCase(c);
  assert.equal(n.postconditions, null); assert.deepEqual(n.steps.map(s => s.position), [1, 2]);
  assert.equal(c.postconditions, '   '); // исходник не мутирован
  assert.ok(L.sameCase(mk('K', 't'), mk('K', 't')));
  assert.ok(!L.sameCase(mk('K', 't'), mk('K', 't2')));
  assert.ok(L.sameCase({ a: 1, b: { c: 2 } }, { b: { c: 2 }, a: 1 })); // порядок ключей не важен
});

test('Steps: add / delete / reorder через moveItem', () => {
  const s = ['a', 'b', 'c', 'd'];
  assert.deepEqual(L.moveItem(s, 0, 2), ['b', 'c', 'a', 'd']);
  assert.deepEqual(L.moveItem(s, 3, 0), ['d', 'a', 'b', 'c']);
  assert.deepEqual(L.moveItem(s, 1, 1), s); assert.deepEqual(L.moveItem(s, 9, 0), s);
  assert.deepEqual(s, ['a', 'b', 'c', 'd']);
  assert.deepEqual(L.emptyStep(), { action: '', data: '', expected_result: '', steps: [] });
});

test('Validation: зеркало server.py valid_case()', () => {
  assert.deepEqual(L.validCase(mk('K', 't')), []);
  assert.deepEqual(L.validCase({ ...mk('K', ''), description: ' ', source_ref: '' }), ['Missing title', 'Missing description', 'Missing source_ref']);
  assert.deepEqual(L.validCase({ ...mk('K', 't'), steps_type: 'gherkin' }), ['steps_type must be classic']);
  assert.deepEqual(L.validCase({ ...mk('K', 't'), steps: [] }), ['Missing steps']);
  assert.deepEqual(L.validCase({ ...mk('K', 't'), steps: [{ action: '', expected_result: '' }, { action: 'x', expected_result: ' ' }] }),
    ['Step 1: missing action', 'No expected result in any step']);
});

test('Project overview: метаданные только из реальных данных', () => {
  const m = L.deriveMeta({ suite_path: ['Compromised accounts', 'Phase 1'], project: '' },
    { source: 'requirements/BA-45957/BA-45957_consolidated.md', items: [{ id: 'US46000-AC-01', story: 'US-46000' }, { id: 'US46075-AC-02' }, { id: 'BA45957-AC-1' }] });
  assert.deepEqual(m, { title: 'Compromised accounts', subtitle: 'Phase 1', project: '', ba: ['BA-45957'], stories: ['US-46000', 'US-46075'], source: 'requirements/BA-45957/BA-45957_consolidated.md' });
  assert.deepEqual(L.deriveMeta(null, null), { title: '', subtitle: '', project: '', ba: [], stories: [], source: '' });
});

test('Утилиты: storyOf, acKey, fmtTime, caseHash стабилен', () => {
  assert.equal(L.storyOf('US46000-AC-01'), 'US-46000'); assert.equal(L.storyOf('AC-1'), '');
  assert.equal(L.acKey('US46000-AC-08'), L.acKey('US46000-AC-8'));
  assert.equal(L.fmtTime(1747), '29:07'); assert.equal(L.fmtTime(5), '0:05');
  assert.equal(L.caseHash(mk('K', 't')), L.caseHash(JSON.parse(JSON.stringify(mk('K', 't')))));
  assert.notEqual(L.caseHash(mk('K', 't')), L.caseHash(mk('K', 'u')));
});

test('Большой объём: 1000 кейсов фильтруются быстро', () => {
  const many = Array.from({ length: 1000 }, (_, i) => mk('K-' + i, (i % 2 ? 'English title ' : 'Русское название ') + i, ['high', 'medium', 'low'][i % 3]));
  const t = Date.now(); const r = L.filterCases(many, {}, { q: 'русское', priority: 'low' }); const dt = Date.now() - t;
  assert.ok(r.length > 100 && r.every(i => i % 2 === 0 && i % 3 === 2)); assert.ok(dt < 200, 'took ' + dt + 'ms');
});

// ---------------- Session 1 ----------------
test('Session 1: колонки шагов и Show Test Data (ширины в сумме 100%)', () => {
  const off = L.stepColumns(false), on = L.stepColumns(true);
  assert.deepEqual(off, [['num', 5], ['action', 47], ['expected_result', 48]]);
  assert.deepEqual(on, [['num', 5], ['action', 37], ['data', 18], ['expected_result', 40]]);
  assert.equal(off.reduce((a, c) => a + c[1], 0), 100); assert.equal(on.reduce((a, c) => a + c[1], 0), 100);
});

test('Session 1: Review Progress ≠ Approval Progress', () => {
  const cs = [mk('A', 'a'), mk('B', 'b'), mk('C', 'c'), mk('D', 'd')];
  const p = L.progress(cs, { 0: { status: 'approved' }, 1: { status: 'needs_fix' } });
  assert.equal(p.review, 50); assert.equal(p.approval, 25); assert.equal(p.allApproved, false);
  assert.equal(L.progress(cs, { 0: { status: 'approved' }, 1: { status: 'approved' }, 2: { status: 'approved' }, 3: { status: 'approved' } }).allApproved, true);
  assert.deepEqual(L.progress([], {}), { review: 0, approval: 0, reviewed: 0, approved: 0, total: 0, allApproved: false });
});

test('Session 1: состояние экспорта (disabled при 0, JSON ready / outdated / failed)', () => {
  const c = n => ({ total: 3, approved: n });
  assert.equal(L.exportView(c(0)).canExport, false);
  assert.equal(L.exportView(c(2), { state: 'ready', partial: true }).ready, true);
  assert.equal(L.exportView(c(2), { state: 'ready', partial: true }).partial, true);
  assert.equal(L.exportView(c(3), { state: 'stale' }).stale, true);
  assert.equal(L.exportView(c(3), { state: 'failed' }).failed, true);
  assert.equal(L.exportView(c(3)).allApproved, true);
});

test('Import to Qase: состояние перевода (none / running / ready / stale / failed)', () => {
  assert.equal(L.translationView().state, 'none');
  assert.equal(L.translationView({ state: 'weird' }).state, 'none');
  assert.deepEqual(L.translationView({ state: 'running', step: 'translating 8/9' }), { state: 'running', running: true, ready: false, stale: false, failed: false, step: 'translating 8/9' });
  assert.equal(L.translationView({ state: 'ready' }).ready, true);
  assert.equal(L.translationView({ state: 'stale' }).stale, true);
  assert.equal(L.translationView({ state: 'failed' }).failed, true);
});

test('Import to Qase: состояние импорта (none / running / done / changed / failed)', () => {
  assert.equal(L.qaseImportView().state, 'none');
  assert.equal(L.qaseImportView({ state: 'x' }).state, 'none');
  assert.equal(L.qaseImportView({ state: 'done' }).imported, true);
  assert.equal(L.qaseImportView({ state: 'changed' }).changed, true);
  assert.equal(L.qaseImportView({ state: 'running' }).running, true);
  assert.equal(L.qaseImportView({ state: 'failed' }).failed, true);
});

test('Session 1: нормализация не трогает Test Data (скрытие колонки не меняет данные)', () => {
  const c = mk('A', 'a', 'high', { steps: [{ position: 1, action: 'a', data: 'Логин test1', expected_result: 'r', steps: [] }, { position: 2, action: 'b', data: '', expected_result: '', steps: [] }] });
  const n = L.normalizeCase(c);
  assert.deepEqual(n.steps.map(s => s.data), ['Логин test1', '']);
  assert.ok(L.sameCase(c, n));
});

test('Session 1: Open Questions из данных (ID, кейсы, требования, Evidence, конфликты ac.json)', () => {
  const items = [{ id: 'US46000-AC-11', conflict: false }, { id: 'BA45957-AC-3', conflict: true, reason: 'CONFLICT C1: BA-45957 AC-3 противоречит US-46000 AC-11', lines: 'L1-L1' }];
  const cs = [
    mk('K1', 't1', 'high', { source_ref: 'US46000-AC-11: L1', open_questions: ['C1: BA-45957 AC-3 противоречит US-46000 AC-11', 'Без ID: см. AC-11 и W1-7'] }),
    mk('K2', 't2', 'high', { open_questions: ['C1: другая формулировка'] }),
  ];
  const q = L.openQuestions(cs, items);
  const c1 = q.find(g => g.id === 'C1');
  assert.deepEqual(c1.cases.map(x => x.key), ['K1', 'K2']);
  assert.deepEqual(c1.reqs.map(r => r.id), ['BA45957-AC-3', 'US46000-AC-11']);
  assert.deepEqual(c1.kinds.sort(), ['case', 'requirement']);
  assert.ok(c1.evidence.includes('ac.json BA45957-AC-3 L1-L1'));
  const auto = q.find(g => g.auto);
  assert.equal(auto.id, 'TC 1 · Q2'); assert.deepEqual(auto.reqs.map(r => r.id), ['US46000-AC-11']); assert.deepEqual(auto.evidence, ['W1-7']);
  assert.equal(q[q.length - 1].auto, true); // вопросы с ID — первыми
  assert.equal(L.filterQuestions(q, { kind: 'requirement' }).length, 1);
  assert.equal(L.filterQuestions(q, { q: 'w1-7' }).length, 1); // поиск по тексту
  assert.equal(L.filterQuestions(q, { q: 'формулировка' }).length, 1);
  assert.deepEqual(L.openQuestions([], []), []);
});

test('Discrepancy Registry: structured записи и конфликт ac.json; open_questions кейсов не становятся находками', () => {
  const items = [{ id: 'US46000-AC-11', conflict: false }, { id: 'US46000-AC-12', conflict: true, reason: 'CONFLICT C3: Description US-46000 говорит о toggle, Wiki W1-2 и макет M1-2 — о кнопке' }];
  const cs = [mk('K1', 't1', 'high', { source_ref: 'US46000-AC-11', open_questions: ['Q4: Figma недоступен', 'разрешение «laptop screen» не определено'] })];
  const explicit = { items: [{ id: 'C9', kind: 'conflict', type: 'Wiki ↔ Wiki', summary: 'Две страницы задают разные лимиты', severity: 'blocking', status: 'confirmed', requirements: ['US46000-AC-11'],
    sources: [{ kind: 'wiki', label: 'Page A', ref: '/A', quote: '10' }, { kind: 'wiki', label: 'Page B', ref: '/B', quote: '20' }] }] };
  const ds = L.discrepancies(cs, items, explicit);
  assert.deepEqual(ds.map(x => x.id).sort(), ['C3', 'C9'], 'case notes (Q4, TC 1 · Q2) are not in the list');
  assert.equal(ds.find(x => x.id === 'C9').sources.length, 2);
  const c3 = ds.find(x => x.id === 'C3');
  assert.equal(c3.type, 'User Story ↔ Wiki ↔ Figma'); assert.equal(c3.issue_type, 'discrepancy'); assert.equal(c3.origin, 'ac_json');
  assert.equal(c3.severity, '', 'severity of an ac.json note is not guessed');
  assert.equal(L.filterDiscrepancies(ds, { kind: 'figma' }).length, 1);
  assert.equal(L.filterDiscrepancies(ds, { kind: 'wiki' }).length, 2);
  assert.equal(L.filterDiscrepancies(ds, { q: '/b' })[0].id, 'C9');
  assert.deepEqual(L.discrepancies(cs, [], { items: [] }), [], 'only case notes → empty Requirements Review');
});

test('Requirements Review: NEEDS_CLARIFICATION из ac.json — Ambiguity; явная missing_requirement — Missing Requirement', () => {
  const items = [{ id: 'US1-AC-02', conflict: true, reason: 'NEEDS_CLARIFICATION: не задано, что видит пользователь без доступа' }];
  const doc = { items: [{ id: 'REQ-006', type: 'missing_requirement', title: 'Нет доступа', question: 'Что видит пользователь без разрешения на доступ?', severity: 'minor', status: 'new',
    sources: [{ type: 'wiki', title: 'W', reference: 'Permissions' }], affected_requirements: ['US1-AC-09'] }] };
  const ds = L.discrepancies([], items, doc);
  assert.equal(ds.find(x => x.id === 'REQ-006').typeLabel, 'Missing Requirement');
  const note = ds.find(x => x.id === 'US1-AC-02');
  assert.equal(note.issue_type, 'ambiguity'); assert.equal(note.typeLabel, 'Ambiguity'); assert.equal(note.explicit, false);
  assert.deepEqual(L.filterDiscrepancies(ds, { kind: 'missing_requirement' }).map(x => x.id), ['REQ-006']);
});

test('Requirements Review: ссылка на находку по точному ID (REQ-001 ≠ REQ-0010)', () => {
  const list = [{ id: 'REQ-0010' }, { id: 'REQ-001' }];
  assert.equal(L.findIssueRef(list, 'see REQ-001: Wiki').id, 'REQ-001');
  assert.equal(L.findIssueRef(list, 'REQ-0010').id, 'REQ-0010');
  assert.equal(L.findIssueRef([{ id: 'REQ-001' }], 'REQ-0010 and XREQ-001'), null);
  assert.equal(L.findIssueRef([{ id: 'C1' }], 'CONFLICT C1 (Wiki)').id, 'C1');
  assert.equal(L.findIssueRef(list, ''), null);
});

test('Requirements Review: состояние прогона и покрытие источников', () => {
  assert.deepEqual(L.reviewRun({ items: [] }), { ran: false, at: '', status: '', count: 0 });
  assert.equal(L.reviewRun(null).ran, false);
  const r = L.reviewRun({ analysis: { analyzed_at: '2026-12-05T10:00:00', status: 'completed', limitations: [{ source_id: 'S04' }] }, items: [] });
  assert.equal(r.ran, true); assert.equal(r.count, 0, 'a run with zero findings is still a run'); assert.equal(r.limitations.length, 1);
  const cov = L.sourceCoverage([{ id: 'S1', status: 'READ' }, { id: 'S2', status: 'SOURCE_UNAVAILABLE' }, { id: 'S3', status: 'SKIPPED_IRRELEVANT' }, { id: 'S4', status: 'SKIPPED_DEPTH_LIMIT' }, { id: 'S5', status: 'PENDING' }, null]);
  assert.equal(cov.total, 5); assert.equal(cov.read, 1); assert.deepEqual(cov.unavailable.map(s => s.id), ['S2']); assert.equal(cov.skipped, 2); assert.deepEqual(cov.other.map(s => s.id), ['S5']);
  assert.deepEqual(L.sourceCoverage(undefined), { total: 0, read: 0, unavailable: [], skipped: 0, other: [] });
});

test('Session 1: уровень (Level) берётся из тегов без изменений', () => {
  assert.equal(L.levelOf({ tags: ['E2E', 'Critical Path'] }), 'Critical Path');
  assert.equal(L.levelOf({ tags: ['46000'] }), '');
});

test('Adaptive Review Block: поле QA Comment раскрыто при Needs Fix, при Pending/Approved — по действию QA', () => {
  assert.equal(L.commentExpanded('needs_fix', false), true);
  assert.equal(L.commentExpanded('needs_fix', undefined), true);
  assert.equal(L.commentExpanded('pending', undefined), false);
  assert.equal(L.commentExpanded('approved', false), false);
  assert.equal(L.commentExpanded('pending', true), true);
  assert.equal(L.commentExpanded('approved', true), true);
});

test('Поля Qase и теги: уровень/слой синхронизируют теги, свободные теги добавляются и удаляются', () => {
  const F = { level_tags: { smoke: 'Smoke', critical_path: 'Critical Path', extended: 'Extended' },
    layer_tags: { functional: 'Functional', e2e: 'E2E', api: 'API', contract: 'Contract' }, case_kind: { id: 3, internal_id: 3, title: 'Case Kind', type: 3, value: ['Checklist'] } };
  const c = { layer: 'functional', tags: ['Critical Path', 'Functional', '30496', 'Copy Trading', 'Member Area'], custom_fields: [] };
  assert.deepEqual(L.freeTags(c, F), ['30496', 'Copy Trading', 'Member Area']);
  L.setLevel(c, 'Smoke', F); assert.deepEqual(c.tags.slice(0, 2), ['Smoke', 'Functional']);
  L.setLayer(c, 'e2e', F); assert.equal(c.layer, 'e2e'); assert.deepEqual(c.tags.slice(0, 2), ['Smoke', 'E2E']);
  assert.ok(!c.tags.includes('Functional'));
  L.setLayer(c, '', F); assert.equal(c.layer, ''); assert.ok(!c.tags.includes('E2E'));
  assert.ok(L.tagWarnings(c, F).some(w => w.includes('Layer is not set')));
  L.setLayer(c, 'contract', F); assert.deepEqual(L.tagWarnings(c, F), []);
  const r = L.addTags(c, 'Mobile, copy trading, Extended, New tag', F);
  assert.deepEqual(r.added, ['Mobile', 'New tag']);
  assert.deepEqual(r.rejected.map(x => x.reason), ['duplicate', 'reserved']);
  L.removeTag(c, 'New tag'); assert.ok(!c.tags.includes('New tag'));
  L.removeTag(c, '30496'); assert.ok(L.tagWarnings(c, F).some(w => w.includes('Work item ID')));
  assert.equal(L.caseKindOf(c, F.case_kind), '');
  L.setCaseKind(c, 'Test case', F.case_kind); assert.deepEqual(c.custom_fields, [{ id: 3, internal_id: 3, title: 'Case Kind', type: 3, value: ['Test case'] }]);
  L.setCaseKind(c, 'Checklist', F.case_kind); assert.equal(L.caseKindOf(c, F.case_kind), 'Checklist'); assert.equal(c.custom_fields.length, 1);
  L.setCustom(c, 'Mobile', L.DEFAULT_FIELDS.platform); assert.equal(L.customOf(c, L.DEFAULT_FIELDS.platform), 'Mobile'); assert.equal(L.caseKindOf(c, F.case_kind), 'Checklist');
  assert.equal(c.custom_fields.length, 2); assert.equal(L.customOf(c, undefined), '');
  assert.deepEqual(F.case_kind.value, ['Checklist']); // справочник не мутируется
});

test('Поля Qase: legacy-значение только у кейса, где оно стоит; неизвестное значение не теряется', () => {
  const opts = [{ value: 'is-not-automated', label: 'Manual', verified: true }, { value: 'automated', label: 'Automated', verified: false },
    { value: 'to-be-automated', label: 'To be automated', verified: true, legacy: true }];
  assert.deepEqual(L.fieldOptions(opts, 'is-not-automated').map(o => o.label), ['Manual', 'Automated']);
  assert.deepEqual(L.fieldOptions(opts, 'to-be-automated').map(o => o.label), ['Manual', 'Automated', 'To be automated']);
  const u = L.fieldOptions(opts, 'weird'); assert.equal(u[u.length - 1].value, 'weird'); assert.ok(u[u.length - 1].unknown);
  assert.equal(L.optionLabel(opts, 'automated'), 'Automated');
});

test('Поля Qase: запасной справочник совпадает с qa_config.json и подставляется без fields от сервера', async () => {
  const fs = await import('node:fs');
  const cfg = JSON.parse(fs.readFileSync(new URL('../../qa_config.json', import.meta.url), 'utf8'));
  assert.deepEqual(L.DEFAULT_FIELDS.options, cfg.review_fields);
  assert.deepEqual(L.DEFAULT_FIELDS.layer_tags, cfg.layer_tags);
  assert.equal(L.fieldsOr(undefined), L.DEFAULT_FIELDS);
  assert.equal(L.fieldsOr({}), L.DEFAULT_FIELDS);
  const srv = { options: { status: [] } }; assert.equal(L.fieldsOr(srv), srv);
});

test('Requirements Review: комбинированные фильтры, уникальные счётчики и refinement export', () => {
  const doc = { items: [
    { id: 'REQ-001', type: 'discrepancy', question: 'Какой переход использовать?', severity: 'blocking', blocks_development: true, status: 'new', owner_roles: ['BA'], impact: ['Security'], sources: [{ type: 'wiki', title: 'W1', quote: 'A' }] },
    { id: 'REQ-002', type: 'ambiguity', question: 'Какой лимит актуален?', severity: 'minor', status: 'resolved', decision: '10', owner_roles: ['PO'], sources: [] },
    { id: 'REQ-003', type: 'untestable_requirement', question: 'Как измерять быстро?', severity: 'major', status: 'accepted_risk', decision: 'Risk accepted', owner_roles: ['DEV'], category: 'validation', impact: ['Testability'], sources: [] }
  ] };
  const xs = L.discrepancies([], [], doc), sm = L.requirementsSummary(xs);
  assert.deepEqual(sm, { total: 3, open: 1, blocking: 1, resolved: 1 });
  assert.equal(L.filterDiscrepancies(xs, { kind: 'blocking' })[0].id, 'REQ-001');
  assert.equal(L.filterDiscrepancies(xs, { kind: 'ambiguity' })[0].id, 'REQ-002');
  assert.equal(L.filterDiscrepancies(xs, { kind: 'BA' })[0].id, 'REQ-001');
  assert.equal(L.filterDiscrepancies(xs, { kind: 'wiki', q: 'переход' })[0].id, 'REQ-001');
  const md = L.refinementMarkdown({ title: 'Auth', stories: ['US-1'], date: '2026-12-03' }, xs);
  assert.match(md, /Блокируют разработку/); assert.match(md, /REQ-001/); assert.doesNotMatch(md, /REQ-002|REQ-003/);
  assert.doesNotMatch(md, /Severity|Owner|readiness|blocking|discrepancies\.json/i);
});

test('Requirements Review: Copy Question — готовое сообщение аналитику', () => {
  const doc = { items: [{ id: 'REQ-006', type: 'discrepancy', title: 'Переход после успешного сброса пароля', severity: 'major', status: 'new', owner_roles: ['BA'],
    fingerprint: 'fp-secret', context: 'Разные экраны перехода и разное время.',
    question: 'Какое поведение необходимо реализовать после успешного сброса пароля?', impact: ['Web и Mobile'], possible_options: ['Main Dashboard через 5 секунд', 'Sign In через 10 секунд'],
    sources: [{ type: 'wiki', title: 'Reset Password', reference: 'W2-5', version: '2026-12-01', url: 'https://wiki/x', quote: 'клиент перенаправляется на Main Dashboard через 5 секунд', values: ['Main Dashboard', '5 секунд'] },
              { type: 'figma', title: 'Set Password', reference: 'M1-14', visual_description: 'Password changed, Sign In и таймер 00:10', values: ['Sign In', '00:10'] }] }] };
  const x = L.discrepancies([], [], doc)[0], msg = L.questionMessage(x, { title: 'Compromised accounts' });
  assert.match(msg, /^\*\*REQ-006 · Compromised accounts — Переход после успешного сброса пароля\*\*/);
  assert.match(msg, /• Wiki · Reset Password · W2-5 \(2026-12-01\): «клиент перенаправляется на \*\*Main Dashboard\*\* через \*\*5 секунд\*\*»/);
  assert.match(msg, /https:\/\/wiki\/x/);
  assert.match(msg, /• Figma · Set Password · M1-14 \(описание макета\): Password changed, \*\*Sign In\*\* и таймер \*\*00:10\*\*/);
  assert.match(msg, /Разница: Разные экраны/); assert.match(msg, /Вопрос: Какое поведение/);
  assert.match(msg, /можно предложить другой\): Main Dashboard через 5 секунд \/ Sign In через 10 секунд/); assert.match(msg, /Влияние: Web и Mobile/);
  assert.doesNotMatch(msg, /major|fp-secret|BA\b|status|new/i);
  // Цитата без values и источник без цитаты: без пустых строк «Влияние/Разница», без пометок
  const bare = L.questionMessage(L.discrepancies([], [], { items: [{ id: 'REQ-1', type: 'ambiguity', title: 'T', question: 'Q?', severity: 'minor', sources: [{ type: 'story', title: 'US-1', reference: 'AC-2' }] }] })[0], {});
  assert.equal(bare, '**REQ-1 — T**\n\n• User Story · US-1 · AC-2\n\nВопрос: Q?');
  assert.equal(L.markValues('5 секунд и 15 секунд', ['5 секунд']), '**5 секунд** и 15 секунд');
  // Варианты, уже названные в вопросе, не дублируются
  const named = L.questionMessage(Object.assign({}, x, { question: 'Main Dashboard через 5 секунд или Sign In через 10 секунд?' }), {});
  assert.doesNotMatch(named, /Возможные варианты/);
});

test('Сьюты: заголовки групп в списке кейсов', () => {
  const cs = [mk('A', 't'), mk('B', 't', 'high', { suite: ['Manager Area', 'Settings'] }), mk('C', 't', 'high', { suite: ['Manager Area', 'Settings'] }),
    mk('D', 't', 'high', { suite: ['Member Area'] })];
  assert.equal(L.suiteOf(cs[1]), 'Manager Area / Settings'); assert.equal(L.suiteOf(cs[0]), ''); assert.equal(L.suiteOf({ suite: 'x' }), '');
  assert.deepEqual(L.withSuiteHeaders(cs, [0, 1, 2, 3]), [{ suite: '', count: 1 }, { i: 0 }, { suite: 'Manager Area / Settings', count: 2 }, { i: 1 }, { i: 2 },
    { suite: 'Member Area', count: 1 }, { i: 3 }]);
  assert.deepEqual(L.withSuiteHeaders(cs, [2]), [{ suite: 'Manager Area / Settings', count: 1 }, { i: 2 }]); // фильтр: счётчик по видимым
  assert.deepEqual(L.withSuiteHeaders([mk('A', 't'), mk('B', 't')], [0, 1]), [{ i: 0 }, { i: 1 }]); // фича без сьютов — без заголовков
  assert.deepEqual(L.withSuiteHeaders(cs, [0, 1, 2, 3], { 'Manager Area / Settings': true }), [{ suite: '', count: 1 }, { i: 0 }, // свёрнутый сьют: только заголовок
    { suite: 'Manager Area / Settings', count: 2, collapsed: true }, { suite: 'Member Area', count: 1 }, { i: 3 }]);
});

// ---------------- Requirements Review V2, Stage 2: card, resolution, linked cases ----------------
const rq = (over = {}) => L.discrepancies([], [], { items: [Object.assign({ id: 'REQ-001', type: 'discrepancy', title: 'Переход после сброса', question: 'Какой экран показать?', status: 'new', severity: 'major',
  affected_requirements: ['US46000-AC-11'], sources: [{ type: 'wiki', title: 'Reset', reference: 'W2-5', quote: 'Main Dashboard через 5 секунд', values: ['5 секунд'] },
    { type: 'figma', title: 'Set Password', reference: 'M1-14', visual_description: 'Sign In, таймер 00:10', values: ['00:10'] }] }, over)] })[0];

test('RR card: sources keep quote vs design description and values; conflicting values highlighted', () => {
  const d = rq();
  assert.equal(d.sources[0].quote, 'Main Dashboard через 5 секунд'); assert.equal(d.sources[0].visual_description, '');
  assert.equal(d.sources[1].quote, ''); assert.equal(d.sources[1].visual_description, 'Sign In, таймер 00:10');
  assert.deepEqual(L.highlightParts(d.sources[0].quote, d.sources[0].values), [{ t: 'Main Dashboard через ', hit: false }, { t: '5 секунд', hit: true }]);
  assert.deepEqual(L.highlightParts('abc', ['zz']), [{ t: 'abc', hit: false }]);  // значение не найдено — ничего не выделяется и не придумывается
  assert.deepEqual(L.highlightParts('5 сек и 5 СЕК', ['5 сек']).filter(p => p.hit).map(p => p.t), ['5 сек', '5 СЕК']);
  assert.deepEqual(L.issueStories(d), ['US-46000']);
});

test('RR card: one question copy is a ready message without severity/status', () => {
  const m = L.questionMessage(rq(), { feature: 'F' });
  assert.match(m, /REQ-001/); assert.match(m, /Какой экран показать\?/); assert.match(m, /\*\*5 секунд\*\*/);
  assert.match(L.questionMessage(rq({ type: 'missing_requirement', context: 'Нет языка письма' }), {}), /Чего не хватает: Нет языка письма/);
  assert.doesNotMatch(m, /major|Severity|Status/i);
});

test('RR resolution: empty decision invalid; passthrough of decision fields; history newest first', () => {
  assert.equal(L.validResolution(''), false); assert.equal(L.validResolution(' \n\t'), false); assert.equal(L.validResolution(null), false); assert.equal(L.validResolution('Да'), true);
  const d = rq({ status: 'resolved', decision: 'B', decision_ref: 'chat/2', decision_version: 2, needs_reconfirmation: true, test_update: { state: 'not_started' },
    history: [{ at: 't1', changes: { decision: { from: null, to: 'A' }, decision_version: { from: null, to: 1 } } }, { at: 't2', changes: { severity: { from: 'minor', to: 'major' } } },
      { at: 't3', changes: { decision: { from: 'A', to: 'B' }, decision_ref: { from: null, to: 'chat/2' }, decision_version: { from: 1, to: 2 } } }] });
  assert.deepEqual([d.decision_ref, d.decision_version, d.needs_reconfirmation], ['chat/2', 2, true]);
  assert.deepEqual(L.decisionHistory(d).map(h => [h.at, h.from, h.to, h.version]), [['t3', 'A', 'B', 2], ['t1', null, 'A', 1]]);
});

test('RR test_update view: pending states block, no_changes/updated do not, legacy without state does not', () => {
  assert.deepEqual(L.testUpdateView(rq({ status: 'resolved', decision: 'X' })), { state: 'none', label: '', pending: false, running: false, aiNoChanges: false, blocked: false, run: null, errors: [], changed: [], created: [], removals: [], notes: [], platformMissing: [] });
  assert.deepEqual(L.testUpdateView(rq()).changed, []);  // открытый вопрос: карточка строит список кейсов без ошибок
  assert.equal(L.testUpdateView(rq({ status: 'resolved', test_update: { state: 'not_started' } })).pending, true);
  assert.equal(L.testUpdateView(rq({ status: 'resolved', test_update: { state: 'failed' } })).pending, true);
  assert.equal(L.testUpdateView(rq({ status: 'resolved', test_update: { state: 'no_changes', by: 'QA' } })).pending, false);
  assert.equal(L.testUpdateView(rq({ status: 'resolved', test_update: { state: 'updated' } })).label, 'Test cases updated');
  assert.equal(L.testUpdateView(rq({ status: 'new', test_update: { state: 'not_started' } })).pending, false);
  const list = [rq({ status: 'resolved', test_update: { state: 'not_started' } }), Object.assign(rq({ needs_reconfirmation: true }), { id: 'REQ-002' })];
  assert.deepEqual(L.filterDiscrepancies(list, { kind: 'tests_pending' }).map(x => x.id), ['REQ-001']);
  assert.deepEqual(L.filterDiscrepancies(list, { kind: 'reconfirm' }).map(x => x.id), ['REQ-002']);
});

test('RR linked cases: only existing links (case keys, exact AC IDs), empty when none', () => {
  const cases = [{ case_key: 'K1', title: 'A', source_ref: 'US46000-AC-11; US46000-AC-2' }, { case_key: 'K2', title: 'B', source_ref: 'US46000-AC-110' }, { case_key: 'K3', title: 'C', source_ref: '' }];
  const reviews = { K1: { status: 'approved', fingerprint: 'x' } };
  const got = L.affectedCases(rq({ affected_test_cases: ['K3', 'NOPE'] }), cases, reviews);
  assert.deepEqual(got.map(c => [c.key, c.via]), [['K3', 'linked'], ['K1', 'AC']]);  // AC-110 не совпадает с AC-11
  assert.deepEqual(L.affectedCases(rq({ affected_requirements: [] }), cases, {}), []);
  assert.deepEqual(L.affectedCases(rq(), [], {}), []);
});

test('RR backward compatibility: old questions without title/decision fields still render', () => {
  const d = L.discrepancies([], [], { items: [{ id: 'C6', type: 'risk', question: 'Старый вопрос', status: 'resolved', decision: 'Так' }] })[0];
  assert.deepEqual([d.title, d.decision, d.decision_version, d.needs_reconfirmation, d.test_update], ['', 'Так', 0, false, null]);
  assert.equal(L.testUpdateView(d).pending, false); assert.deepEqual(L.decisionHistory(d), []); assert.deepEqual(L.affectedCases(d, [], {}), []);
});

// ---------------- Requirements Review V2, Stage 3: Apply & Update state, Blocking counter ----------------
test('Blocking counts only open blocking questions (same as summary)', () => {
  const list = [rq({ blocks_development: true }), Object.assign(rq({ blocks_development: true, status: 'resolved', decision: 'X' }), { id: 'REQ-002' }), Object.assign(rq({ severity: 'blocking', status: 'rejected' }), { id: 'REQ-003' })];
  assert.deepEqual(L.filterDiscrepancies(list, { kind: 'blocking' }).map(x => x.id), ['REQ-001']);
  assert.equal(L.requirementsSummary(list).blocking, 1);
});

test('Apply & Update view: running step, AI no-changes awaiting QA, updated summary, failed reasons', () => {
  const run = rq({ status: 'resolved', decision_version: 2, test_update: { state: 'updating', step: 'reviewing' } });
  assert.deepEqual([L.testUpdateView(run).running, L.testUpdateView(run).pending, L.testUpdateView(run).stepLabel], [true, true, 'AI Reviewer is checking changed cases']);
  const noch = L.testUpdateView(rq({ status: 'resolved', decision_version: 2, test_update: { state: 'not_started', last_run: { outcome: 'no_changes', rationale: 'Нечего менять', decision_version: 2 } } }));
  assert.deepEqual([noch.aiNoChanges, noch.pending, noch.label], [true, true, 'AI: no test changes needed — confirm']);
  const stale = L.testUpdateView(rq({ status: 'resolved', decision_version: 3, test_update: { state: 'not_started', last_run: { outcome: 'no_changes', decision_version: 2 } } }));
  assert.equal(stale.aiNoChanges, false);  // результат для старой версии решения не показывается как текущий
  const upd = L.testUpdateView(rq({ status: 'resolved', test_update: { state: 'updated', by: 'AI', last_run: { outcome: 'updated', changed: ['K1'], created: ['K9'], remove_proposals: [{ key: 'K3', reason: 'r' }] } } }));
  assert.deepEqual([upd.pending, upd.changed, upd.created, upd.removals.map(r => r.key)], [false, ['K1'], ['K9'], ['K3']]);
  const bad = L.testUpdateView(rq({ status: 'resolved', test_update: { state: 'failed', errors: ['Reviewer verdict NEEDS_FIX'] } }));
  assert.deepEqual([bad.pending, bad.errors, bad.changed], [true, ['Reviewer verdict NEEDS_FIX'], []]);
});

test('Stage 3.1 card: Platform pre-check block and non-blocking reviewer notes', () => {
  const blocked = { status: 'resolved', decision_version: 2, test_update: { state: 'not_started', last_run: { outcome: 'blocked', decision_version: 2, errors: ['Platform is not set'], platform_missing: ['K-1', 'K-2'] } } };
  let v = L.testUpdateView(blocked);
  assert.equal(v.blocked, true); assert.deepEqual(v.platformMissing, ['K-1', 'K-2']); assert.deepEqual(v.errors, ['Platform is not set']); assert.equal(v.pending, true);
  v = L.testUpdateView({ ...blocked, decision_version: 3 });  // блокировка относится к прежней версии решения
  assert.equal(v.blocked, false);
  v = L.testUpdateView({ status: 'resolved', decision_version: 1, test_update: { state: 'failed', errors: ['old'], last_run: { outcome: 'blocked', decision_version: 1, errors: ['Platform is not set'] } } });
  assert.equal(v.blocked, true); assert.deepEqual(v.errors, ['Platform is not set']);
  v = L.testUpdateView({ status: 'resolved', decision_version: 1, test_update: { state: 'updated', last_run: { outcome: 'updated', changed: ['K-1'], reviewer: { verdict: 'PASS', notes: [{ key: 'K-1', blocking: false, comment: 'Plan' }] } } } });
  assert.equal(v.blocked, false); assert.equal(v.notes.length, 1); assert.equal(v.pending, false);
});

// ---------------- Stage 4: BA marker, фильтр BA Changes, Diff ----------------
const step = (a, e, d = '') => ({ position: 0, action: a, data: d, expected_result: e, steps: [] });
const plat = v => ({ id: 4, internal_id: 4, title: 'Platform', type: 3, value: [v] });
const kind = v => ({ id: 3, internal_id: 3, title: 'Case Kind', type: 3, value: [v] });
const v1 = { case_key: 'K-1', title: 'Фича: пометить клиента', description: 'Старое описание', preconditions: 'Клиент не помечен', priority: 'high', severity: 'normal', status: 'draft',
  suite: ['Manager Area'], tags: ['Critical Path', 'Functional', '46000'], custom_fields: [kind('Checklist'), plat('Web')],
  steps: [step('Открыть карточку', 'Карточка открыта'), step('Нажать Mark', 'Окно подтверждения'), step('Ввести MFA', 'Клиент помечен'), step('Открыть историю', 'Запись в истории')] };
const v2 = { ...v1, title: 'Фича: пометить клиента с MFA', description: 'Новое описание', preconditions: '', priority: 'medium', severity: 'major', status: 'actual',
  suite: ['Manager Area', 'MFA'], tags: ['Critical Path', 'Functional', '46000', 'Manager Area'], custom_fields: [kind('Test case'), plat('All (Web + Mobile)')],
  steps: [step('Открыть карточку', 'Карточка открыта'), step('Ввести MFA', 'Клиент помечен'), step('Нажать Mark и подтвердить', 'Окно подтверждения MFA'), step('Проверить письмо', 'Письмо отправлено')] };

test('Stage 4 Diff: every supported field, added / removed / changed values', () => {
  const d = L.caseDiff(v1, v2), by = Object.fromEntries(d.fields.map(f => [f.label, f]));
  assert.equal(by.Title.kind, 'changed'); assert.ok(by.Title.parts.some(p => p.t === 'add' && p.s.includes('MFA')));
  assert.equal(by.Description.kind, 'changed'); assert.equal(by.Preconditions.kind, 'removed'); assert.equal(by.Postconditions.kind, 'same');
  assert.deepEqual([by.Priority.before, by.Priority.after], ['high', 'medium']); assert.equal(by.Severity.kind, 'changed'); assert.equal(by.Status.kind, 'changed');
  assert.deepEqual([by.Suite.before, by.Suite.after], ['Manager Area', 'Manager Area / MFA']);
  assert.deepEqual([by.Platform.kind, by['Case Kind'].kind], ['changed', 'changed']); assert.equal(by.Platform.after, '["All (Web + Mobile)"]');
  assert.deepEqual([by.Tags.added, by.Tags.removed], [['Manager Area'], []]);
  assert.equal(L.caseDiff(v1, L.clone(v1)).changed, 0);
  const extra = L.caseDiff({ ...v1, milestone: null }, { ...v1, milestone: 7, custom_x: 'a' });
  assert.deepEqual(extra.fields.filter(f => f.kind !== 'same').map(f => [f.label, f.kind]), [['Milestone', 'added'], ['custom_x', 'added']]);
});

test('Stage 4 Diff: steps added, removed, changed and reordered', () => {
  const s = L.caseDiff(v1, v2).steps.map(x => [x.kind, x.from, x.to]);
  // одинаковые шаги считаются стоящими на месте (шаг 3 → 2 сдвинулся из-за перестановки), изменённый шаг 2 → 3 помечен moved
  assert.deepEqual(s, [['same', 1, 1], ['same', 3, 2], ['changed', 2, 3], ['added', null, 4], ['removed', 4, null]]);
  const ch = L.caseDiff(v1, v2).steps[2]; assert.ok(ch.parts.action && ch.parts.expected_result && !ch.parts.data && ch.moved);
  const S = a => a.map(x => step(x, 'e' + x)), k = (a, b) => L.stepsDiff(S(a), S(b)).map(x => [x.kind, x.from, x.to]);
  assert.deepEqual(k(['1', '2', '3'], ['3', '1', '2']), [['moved', 3, 1], ['same', 1, 2], ['same', 2, 3]]);
  assert.deepEqual(k(['1', '2', '3'], ['1', 'x', '2', '3']), [['same', 1, 1], ['added', null, 2], ['same', 2, 3], ['same', 3, 4]]);
  assert.deepEqual(k(['1', '2', '3'], ['1', '3']), [['same', 1, 1], ['removed', 2, null], ['same', 3, 2]]);
  assert.deepEqual(k([], ['1']), [['added', null, 1]]); assert.deepEqual(k(['1'], []), [['removed', 1, null]]);
  assert.deepEqual(L.textDiff('a b c', 'a c d'), [{ t: 'same', s: 'a ' }, { t: 'del', s: 'b ' }, { t: 'same', s: 'c' }, { t: 'add', s: ' d' }]);
});

const ev = (o) => ({ issue: 'REQ-1', decision_version: 1, kind: 'updated', notes: [], reviewer: {}, ...o });
const baInfo = (over) => ({ 'K-1': { key: 'K-1', exists: true, kind: 'updated', latest: { issue: 'REQ-2', decision_version: 1 }, fingerprint: 'f', qase_id: null, pending_removal: null,
  base: { kind: 'approved', case: v1, issue: 'REQ-1', decision_version: 1 }, events: [ev({ before: v1, after: { ...v1, title: 'mid' } }), ev({ issue: 'REQ-2', before: { ...v1, title: 'mid' }, after: null })], ...over } });

test('Stage 4 BA marker, filter and diff view states', () => {
  const cs = [{ ...v2 }, { ...v1, case_key: 'K-2' }, { ...v1, case_key: 'K-3' }];
  const ba = { ...baInfo(), 'K-2': { key: 'K-2', kind: 'new', latest: { issue: 'REQ-1', decision_version: 2 }, base: { kind: 'new', issue: 'REQ-1', decision_version: 2 }, events: [ev({ kind: 'created', after: v1 })], pending_removal: null },
    'K-3': { key: 'K-3', kind: 'removal', latest: { issue: 'REQ-1', decision_version: 1 }, base: null, events: [ev({ kind: 'remove_proposal', status: 'pending' })], pending_removal: { issue: 'REQ-1', decision_version: 1, reason: 'r' } } };
  const rv = { 0: { status: 'approved' } };
  const m = L.baView(ba, cs[0], 0, 'approved'); assert.deepEqual([m.kind, m.label, m.issue, m.version, m.status, m.changes], ['updated', 'Updated', 'REQ-2', 1, 'approved', 2]);
  assert.equal(L.baView(ba, { case_key: 'X' }, 5, 'pending'), null);
  const f = b => L.filterCases(cs, rv, { ba: b }, ba);
  assert.deepEqual([f('all'), f('any'), f('updated'), f('new'), f('unapproved'), f('removal')], [[0, 1, 2], [0, 1, 2], [0], [1], [1], [2]]);
  assert.deepEqual(L.filterCases(cs, rv, { ba: 'any', status: 'pending', q: 'K-2' }, ba), [1]);  // вместе с другими фильтрами
  assert.deepEqual(L.filterCases(cs, rv, { ba: 'any' }, undefined), []);
  let d = L.baDiffView(m, cs[0], 'summary'); assert.equal(d.state, 'diff'); assert.match(d.title, /last QA-approved version/); assert.ok(d.diff.changed > 0);
  d = L.baDiffView(m, cs[0], 0); assert.equal(d.state, 'diff'); assert.deepEqual(d.diff.fields.filter(x => x.kind !== 'same').map(x => x.label), ['Title']);
  d = L.baDiffView(m, cs[0], 1); assert.equal(d.state, 'diff'); assert.match(d.title, /after = current test case/);
  d = L.baDiffView(L.baView(ba, cs[1], 1, 'pending'), cs[1], 'summary'); assert.equal(d.state, 'new'); assert.equal(d.diff, undefined);
  const miss = L.baView(baInfo({ base: { kind: 'missing', case: null, issue: 'REQ-1', decision_version: 1 }, events: [ev({ before: null })] }), cs[0], 0, 'pending');
  assert.equal(L.baDiffView(miss, cs[0], 'summary').state, 'missing'); assert.equal(L.baDiffView(miss, cs[0], 0).state, 'missing');
  const unknown = L.baView(baInfo({ base: { kind: 'unknown', case: v1, issue: 'REQ-1', decision_version: 1 } }), cs[0], 0, 'pending');
  assert.match(L.baDiffView(unknown, cs[0], 'summary').title, /not recorded/);
});

test('Stage 5: uncovered-AC note (ac.json) is not a second RR issue when an explicit issue already covers the AC', () => {
  const items = [{ id: 'US1-AC-05', conflict: true, reason: 'NEEDS_CLARIFICATION: «быстро» не измеримо' }, { id: 'US1-AC-07', conflict: true, reason: 'CONFLICT C2: Wiki vs Story' }];
  const cs = [mk('K1', 't1', 'high', { source_ref: 'US1-AC-05', open_questions: ['Q1: Какой стенд использовать для AC-05?'] })];
  const doc = { items: [{ id: 'REQ-004', type: 'untestable_requirement', title: 'Срок «быстро»', question: 'Какой срок допустим?', severity: 'minor', affected_requirements: ['US1-AC-05'],
    sources: [{ type: 'acceptance_criteria', title: 'US-1', reference: 'AC-05', quote: 'быстро' }] }] };
  const ids = L.discrepancies(cs, items, doc).map(x => x.id);
  assert.ok(ids.includes('REQ-004'));
  assert.ok(!ids.includes('US1-AC-05'), 'covered uncovered-AC note is hidden');
  assert.ok(ids.includes('C2'), 'an uncovered-AC conflict without an explicit issue stays visible');
  assert.ok(!ids.includes('Q1'), 'test-case open questions stay in the test case, not in Requirements Review');
  assert.ok(L.discrepancies(cs, items, { items: [] }).map(x => x.id).includes('US1-AC-05'), 'without explicit issues the legacy note is shown as before');
});

test('Requirements Review: сохранённый фильтр не из списка кнопок сбрасывается на Open', () => {
  assert.deepEqual(L.reqFilter({ q: '', kind: 'wiki' }), { q: '', kind: 'open' });
  assert.deepEqual(L.reqFilter({ q: 'C3', kind: 'ambiguity' }), { q: 'C3', kind: 'ambiguity' });
  assert.deepEqual(L.reqFilter(null), { q: '', kind: 'open' });
  assert.ok(L.REQ_FILTERS.every(([k]) => L.reqFilter({ kind: k }).kind === k));
  assert.deepEqual(L.REQ_FILTERS, L.REQ_STATUS_FILTERS.concat(L.REQ_TYPE_FILTERS), 'Status and Type groups together keep every saved value valid');
  assert.ok(L.REQ_TYPE_FILTERS.every(([k]) => L.REQ_TYPES.includes(k)));
  assert.ok(!L.REQ_STATUS_FILTERS.some(([k]) => L.REQ_TYPES.includes(k)));
});

// ---------------- Fix with AI (QA FIX, Stage 6.2) ----------------
const qfBase = { comment: 'Добавь проверку тоста', runningHere: false, running: null, baRunning: false, busy: false, unresolved: null, stale: false };
test('Fix with AI: доступность кнопки — комментарий, длина, конфликтующие операции', () => {
  assert.equal(L.qaFixCheck(qfBase).ok, true);
  for (const c of ['', '   ', null, undefined]) { const r = L.qaFixCheck({ ...qfBase, comment: c }); assert.equal(r.ok, false); assert.match(r.reason, /QA comment/); }
  assert.equal(L.qaFixCheck({ ...qfBase, comment: 'x'.repeat(L.QF_COMMENT_MAX) }).ok, true);
  const long = L.qaFixCheck({ ...qfBase, comment: 'x'.repeat(L.QF_COMMENT_MAX + 1) }); assert.equal(long.ok, false); assert.match(long.reason, /2000/);
  assert.match(L.qaFixCheck({ ...qfBase, runningHere: true }).reason, /running for this test case/);
  assert.match(L.qaFixCheck({ ...qfBase, running: 'K-2' }).reason, /another test case \(K-2\)/);
  assert.match(L.qaFixCheck({ ...qfBase, baRunning: true }).reason, /BA Update/);
  assert.equal(L.qaFixCheck({ ...qfBase, busy: true }).ok, false);
  assert.match(L.qaFixCheck({ ...qfBase, unresolved: 'failed' }).reason, /Retry or Cancel/);
  assert.match(L.qaFixCheck({ ...qfBase, stale: true }).reason, /changed on the server/);
  // идёт работа над этим кейсом — важнее пустого комментария
  assert.match(L.qaFixCheck({ ...qfBase, comment: '', runningHere: true }).reason, /running/);
});

test('Fix with AI: ошибки без traceback и длинного лога', () => {
  assert.equal(L.qaFixError('Generator failed:\n  bad JSON Traceback (most recent call last):\n  File "x.py"'), 'Generator failed: bad JSON');
  assert.equal(L.qaFixError('a'.repeat(1000)).length, 398);
  assert.equal(L.qaFixError(null), '');
});

const qfBefore = mk('K-1', 'Fix: before', 'high', { steps: [{ position: 1, action: 'a1', data: '', expected_result: 'r1', steps: [] }, { position: 2, action: 'a2', data: '', expected_result: 'r2', steps: [] }] });
const qfAfter = mk('K-1', 'Fix: after', 'high', { steps: [{ position: 1, action: 'a1', data: '', expected_result: 'r1 + тост', steps: [] }, { position: 2, action: 'a2', data: '', expected_result: 'r2', steps: [] }, { position: 3, action: 'a3', data: '', expected_result: 'r3', steps: [] }] });
test('Fix with AI: completed — Diff только из сохранённых before/after, счётчики полей и шагов', () => {
  const v = L.qaFixView({ status: 'completed', before: qfBefore, after: qfAfter, reviewer: { verdict: 'PASS', summary: 'ok' }, manual_edits_saved: true,
    applied: [{ request: 'тост', change: 'шаг 1' }] });
  assert.equal(v.title, 'QA Fix completed'); assert.equal(v.aiSaved, true); assert.equal(v.unresolved, false);
  assert.equal(v.counts.fields, 1); assert.equal(v.counts.changed, 1); assert.equal(v.counts.added, 1); assert.equal(v.counts.removed, 0);
  assert.ok(v.diff.changed >= 2); assert.equal(v.reviewer.kind, 'PASS'); assert.match(v.reviewer.text, /Pass — ok/);
  assert.deepEqual(v.applied, [{ request: 'тост', change: 'шаг 1' }]);
  // одинаковые before/after → пустой diff без изменений
  const same = L.qaFixView({ status: 'completed', before: qfBefore, after: L.clone(qfBefore) });
  assert.equal(same.counts.fields, 0); assert.equal(same.counts.steps, 0);
});

test('Fix with AI: partial, no_changes, reviewer skipped и не запускался', () => {
  const p = L.qaFixView({ status: 'partial', before: qfBefore, after: qfAfter, reviewer: { skipped: true, reason: 'priority' },
    unapplied: [{ request: 'смени Layer', reason: 'unsupported_field', detail: 'layer' }, { request: '?', reason: 'weird' }] });
  assert.equal(p.title, 'QA Fix partially completed'); assert.equal(p.reviewer.kind, 'skipped'); assert.match(p.reviewer.text, /not required/);
  assert.match(p.unapplied[0].text, /manually in Edit/); assert.equal(p.unapplied[1].text, 'weird');
  const n = L.qaFixView({ status: 'no_changes', before: qfBefore, after: qfAfter, rationale: 'уже есть' });
  assert.equal(n.diff, null); assert.equal(n.counts, null); assert.equal(n.reviewer, null); assert.equal(n.aiSaved, false); assert.equal(n.rationale, 'уже есть');
  assert.equal(L.qaFixView({ status: 'completed', before: qfBefore, after: qfAfter, reviewer: null }).reviewer, null); // нет «AI Pass», если Reviewer не запускался
  assert.equal(L.qaFixView(null), null);
});

test('Fix with AI: failed / conflict — нерешённые, без Diff, Retry-комментарий', () => {
  const f = L.qaFixView({ status: 'failed', before: qfBefore, errors: ['Validation failed Traceback (most recent call last): boom'], manual_edits_saved: true });
  assert.equal(f.unresolved, true); assert.equal(f.diff, null); assert.equal(f.aiSaved, false); assert.equal(f.manualSaved, true); assert.deepEqual(f.errors, ['Validation failed']);
  const c = L.qaFixView({ status: 'conflict', conflicts: [{ request: 'лимит 5', source: 'US1-AC-02', detail: 'в AC лимит 3' }] });
  assert.equal(c.title, 'Requirements conflict'); assert.equal(c.conflicts[0].source, 'US1-AC-02');
  assert.equal(L.qaFixView({ status: 'failed', resolution: { action: 'cancelled' } }).unresolved, false);
  assert.equal(L.qaFixView({ status: 'running', phase: 'reviewing' }).phaseLabel, 'AI Review');
  assert.deepEqual(Object.values(L.QF_PHASE), ['Generating changes', 'Validating test case', 'AI Review', 'Saving result']);
  // Retry: сервер берёт сохранённый комментарий, иначе — комментарий прошлой попытки
  assert.deepEqual(L.qaFixRetryInfo({ comment: 'A' }, 'A', 'A'), { comment: 'A', changed: false, unsaved: false, previous: 'A' });
  assert.equal(L.qaFixRetryInfo({ comment: 'A' }, 'B', 'B').changed, true);
  assert.equal(L.qaFixRetryInfo({ comment: 'A' }, '', '').comment, 'A');
  assert.equal(L.qaFixRetryInfo({ comment: 'A' }, 'A', 'C').unsaved, true);
});

test('Fix with AI: отметка в списке — из истории, сохраняется после Approve', () => {
  assert.equal(L.qaFixMarker([], 'pending', false), null);
  assert.equal(L.qaFixMarker([{ status: 'running', phase: 'validating' }], 'pending').label, 'AI fixing…');
  assert.equal(L.qaFixMarker([{ status: 'failed' }], 'pending').label, 'AI Fix · Failed');
  assert.equal(L.qaFixMarker([{ status: 'conflict' }], 'pending').cls, 'qf-err');
  assert.equal(L.qaFixMarker([{ status: 'failed', resolution: { action: 'cancelled' } }], 'pending'), null);
  assert.equal(L.qaFixMarker([{ status: 'no_changes' }], 'pending'), null);
  const h = [{ status: 'completed', finished_at: '2026-12-04T10:00:00' }];
  assert.equal(L.qaFixMarker(h, 'pending', true).label, 'AI Fixed · Pending Review');
  assert.equal(L.qaFixMarker(h, 'needs_fix', true).cls, 'qf-pending');
  assert.equal(L.qaFixMarker(h, 'approved', false).label, 'AI Fixed'); // история остаётся после Approve
  assert.equal(L.qaFixMarker([...h, { status: 'failed', resolution: { action: 'cancelled' } }], 'approved', false).label, 'AI Fixed');
});

test('Gate: группы причин QA FIX + BA Update + Requirements Review', () => {
  const g = L.gateSummary(['OQ-1 open', 'K-2: Fix with AI ended with failed — click Retry or Cancel', 'K-1: Fix with AI is running',
    'K-3: test case changed by Fix with AI awaits QA approval (Needs Fix)', 'BA-7: BA Update awaits QA approval', 'K-4: Fix with AI ended with conflict — click Retry or Cancel']);
  assert.deepEqual(g.map(x => x.id), ['qf_running', 'qf_conflict', 'qf_failed', 'qf_approval', 'ba', 'rr']);
  assert.deepEqual(g.map(x => x.label), ['AI fix in progress', 'Requirements conflict', 'AI fix failed', 'QA approval required', 'BA Update review', 'Requirements Review']);
  assert.deepEqual(g[0].keys, ['K-1']); assert.equal(g[0].qaFix, true); assert.equal(g[5].qaFix, false);
  assert.deepEqual(L.gateSummary([]), []); assert.deepEqual(L.gateSummary(undefined), []);
});

test('Fix with AI: сводка изменений — только ненулевые показатели', () => {
  assert.equal(L.qaFixSummary({ fields: 0, steps: 2, changed: 1, added: 1, removed: 0, moved: 0 }), '1 step updated · 1 step added');
  assert.equal(L.qaFixSummary({ fields: 2, steps: 3, changed: 0, added: 0, removed: 2, moved: 1 }), '2 fields updated · 2 steps removed · 1 step moved');
  assert.equal(L.qaFixSummary({ fields: 0, steps: 0, changed: 0, added: 0, removed: 0, moved: 0 }), 'No changes required');
  assert.equal(L.qaFixSummary(null), 'No changes required');
  assert.ok(!/\b0 /.test(L.qaFixSummary({ fields: 1, changed: 0, added: 0, removed: 0, moved: 0 })));
});

test('exportView: invalid / unconfirmed / ready с подтверждёнными предупреждениями — не «полностью готов»', () => {
  const c = { total: 2, approved: 2 };
  const inv = L.exportView(c, { state: 'invalid' }), unc = L.exportView(c, { state: 'unconfirmed' });
  assert.equal(inv.invalid, true); assert.equal(inv.ready, false);
  assert.equal(unc.unconfirmed, true); assert.equal(unc.ready, false);
  const ack = L.exportView(c, { state: 'ready', acknowledged: { count: 3 } });
  assert.equal(ack.ready, true); assert.equal(ack.withWarnings, true); assert.equal(ack.acknowledged, 3);
  assert.equal(L.exportView(c, { state: 'ready' }).withWarnings, false);
});

test('readinessView: блокирующие вопросы и источники требуют подтверждения, пока экспорт не подтверждён', () => {
  const rd = { warnings: [{ kind: 'blocking_question', id: 'REQ-1', text: 'REQ-1: open' }, { kind: 'source_unavailable', id: 'S4', text: 'S4 unavailable' },
    { kind: 'source_unread', id: 'S5', text: 'S5 not read' }], problems: [], warnings_sig: 'abc', lint: { error_count: 0 }, open_questions: 2 };
  const v = L.readinessView(rd, { state: 'none' });
  assert.deepEqual([v.needsConfirm, v.blocking, v.sources, v.openQuestions, v.sig], [true, 1, 2, 2, 'abc']);
  assert.equal(L.readinessView(rd, { state: 'ready', acknowledged: { count: 3 } }).needsConfirm, false);
  assert.equal(L.readinessView(rd, { state: 'unconfirmed' }).needsConfirm, true);
  const none = L.readinessView(undefined, undefined);
  assert.deepEqual([none.needsConfirm, none.problems.length, none.warnings.length, none.lintErrors], [false, 0, 0, 0]);
  assert.equal(L.readinessView({ problems: ['Lint: 2 error(s)'], lint: { error_count: 2 } }).lintErrors, 2);
});

test('confirmText перечисляет каждый нерешённый пункт и говорит, что в Qase ничего не уходит', () => {
  const t = L.confirmText([{ text: 'REQ-1: open blocking question' }, { text: 'S4 unavailable' }]);
  assert.match(t, /• REQ-1: open blocking question/); assert.match(t, /• S4 unavailable/); assert.match(t, /Nothing is sent to Qase/);
});

test('Генерация порциями: строка прогресса и причины (P-20)', () => {
  assert.equal(L.generationView(null), null);
  assert.equal(L.generationView({ exists: false, lease: null }), null);
  assert.equal(L.generationView({ exists: false, lease: { kind: 'dashboard' } }), null); // своя короткая аренда Dashboard — не генерация
  const run = L.generationView({ exists: true, state: 'generating', items: { total: 60, done: 30, blocked: 0 }, batches: { done: 2, running: 1, failed: 1, blocked: 0 },
    approval: { valid: true, approved_at: '2026-12-06T12:01:05', via: 'chat' }, unavailable: ['A new test case set is being generated'],
    lease: { kind: 'batch_driver', operation: 'generate_batch B-0004' }, compact: { state: 'none' } });
  assert.equal(run.label, 'Generating test cases'); assert.equal(run.tone, 'warn');
  assert.deepEqual(run.parts, ['Plan approved 12:01 (in chat)', 'Items: 30/60 done', 'Batches: 2 done, 1 running, 1 failed', 'running now: generate_batch B-0004']);
  assert.deepEqual(run.reasons, ['A new test case set is being generated']);
  const ready = L.generationView({ exists: true, state: 'ready', items: { total: 8, done: 8 }, batches: { done: 2 }, approval: { valid: true, approved_at: 'x', via: 'full_pipeline_request' },
    unavailable: [], lease: null, compact: { state: 'dashboard' } });
  assert.equal(ready.tone, 'ok'); assert.ok(ready.parts.includes('edited in Dashboard after assembly'));
  const stale = L.generationView({ exists: true, state: 'ready', approval: { valid: false, approved_at: '2026-12-06T12:01:05' }, unavailable: ['approval outdated'] });
  assert.equal(stale.tone, 'warn'); assert.equal(stale.parts[0], 'Plan approval outdated');
  const failed = L.generationView({ exists: true, state: 'failed', blocked_reason: 'plan: no AC', approval: {}, unavailable: [] });
  assert.equal(failed.tone, 'error'); assert.deepEqual(failed.reasons, ['plan: no AC']);
  assert.equal(L.generationView({ exists: false, lease: { kind: 'batch_driver', operation: 'plan' } }).label, 'Batch generation is running');
});

test('Карточка фичи: значок генерации', () => {
  assert.equal(L.generationBadge(null), null);
  assert.equal(L.generationBadge({ state: 'ready', total: 8, done: 8, batches: { done: 2 } }).text, 'Generated 8/8');
  assert.equal(L.generationBadge({ state: 'generating', total: 60, done: 15, batches: { done: 1 } }).tone, 'warn');
  assert.equal(L.generationBadge({ state: 'failed', total: 4, done: 0 }).tone, 'error');
  assert.equal(L.generationBadge({ state: 'plan_ready', total: 4, done: 0 }).text, 'Plan awaits approval');
  assert.equal(L.generationBadge({ lease: 'batch_driver', operation: 'plan' }).text, 'Generating…');
});

test('Рабочая папка ≠ suite_path ≠ папка в Qase (P-21)', () => {
  const job = { id: 'T1', title: '12345 | Partnership', title_source: 'index', suite_path: ['Partnership Area'] };
  const wf = L.workingFolder(job, { suite_path: ['Partnership Area'] });
  assert.deepEqual([wf.id, wf.title, wf.fromSuitePath, wf.suitePath], ['T1', '12345 | Partnership', false, ['Partnership Area']]);
  const fb = L.workingFolder({ id: 'T2', title: 'Partnership Area', title_source: 'suite_path' }, { suite_path: ['Partnership Area'] });
  assert.equal(fb.fromSuitePath, true); // название из suite_path помечается
  assert.deepEqual(L.qaseFolder(job, '12345 | Partnership', null), { path: 'Feature Testing — In Progress / 12345 | Partnership', feature: '12345 | Partnership', planned: true, url: '' });
  const imp = L.qaseFolder({ ...job, qase: { url: 'https://app.qase.io/project/V?suite=7' } }, 'x', { feature_title: '12345 | Real' });
  assert.deepEqual([imp.planned, imp.feature, imp.url], [false, '12345 | Real', 'https://app.qase.io/project/V?suite=7']);
  assert.equal(L.qaseGroupPath('12345 | Real', 'Member Area / Login'), '12345 | Real / Member Area / Login');
  assert.equal(L.qaseGroupPath('12345 | Real', ''), '12345 | Real');
  assert.equal(L.plannedFeatureTitle(job), '12345 | Partnership');
  assert.equal(L.plannedFeatureTitle({ id: 'MFA-29921', title: 'Партнёрка', suite_path: [] }), '29921 | Партнёрка');
  assert.equal(L.plannedFeatureTitle({ id: 'X', title: 'Area', suite_path: ['555 | Feature'] }), '555 | Feature');
});
