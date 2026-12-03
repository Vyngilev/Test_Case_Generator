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

test('Requirements Coverage: поиск, фильтры, группировка BA/US', () => {
  const items = [
    { id: 'BA45957-AC-3', story: 'BA-45957', quote: 'Email contains no links', status: 'conflict', approved: false, attention: [], reason: 'CONFLICT C1' },
    { id: 'US46000-AC-01', story: 'US-46000', quote: 'Mark as compromised button', status: 'covered', approved: true, attention: [] },
    { id: 'US46000-AC-09', story: 'US-46000', quote: 'Revoke sessions', status: 'covered', approved: false, attention: ['K — AI NEEDS_CLARIFICATION'] },
    { id: 'US46075-AC-02', story: 'US-46075', quote: 'Password reset — Mobile', status: 'not_covered', approved: false, attention: [] }];
  assert.deepEqual(L.filterCoverage(items, { q: 'ac-09' }).map(e => e.id), ['US46000-AC-09']);
  assert.deepEqual(L.filterCoverage(items, { q: 'mobile' }).map(e => e.id), ['US46075-AC-02']);
  assert.deepEqual(L.filterCoverage(items, { q: 'c1' }).map(e => e.id), ['BA45957-AC-3']); // поиск по причине
  assert.deepEqual(L.filterCoverage(items, { status: 'covered' }).length, 2);
  assert.deepEqual(L.filterCoverage(items, { status: 'approved' }).map(e => e.id), ['US46000-AC-01']);
  assert.deepEqual(L.filterCoverage(items, { status: 'attention' }).map(e => e.id), ['US46000-AC-09']);
  assert.deepEqual(L.filterCoverage(items, { story: 'US-46000', status: 'covered' }).length, 2);
  const g = L.groupByStory(items);
  assert.deepEqual(g.map(x => [x.story, x.items.length, x.covered, x.approved]), [['BA-45957', 1, 0, 0], ['US-46000', 2, 2, 1], ['US-46075', 1, 0, 0]]);
  assert.equal(L.storyOf('US46000-AC-01'), 'US-46000'); assert.equal(L.storyOf('AC-1'), '');
});

test('Утилиты: pct, fmtTime, caseHash стабилен', () => {
  assert.equal(L.pct(28, 38), 74); assert.equal(L.pct(1, 0), 0);
  assert.equal(L.fmtTime(1747), '29:07'); assert.equal(L.fmtTime(5), '0:05');
  assert.equal(L.caseHash(mk('K', 't')), L.caseHash(JSON.parse(JSON.stringify(mk('K', 't')))));
  assert.notEqual(L.caseHash(mk('K', 't')), L.caseHash(mk('K', 'u')));
});

test('Большой объём: 1000 кейсов фильтруются быстро', () => {
  const many = Array.from({ length: 1000 }, (_, i) => mk('K-' + i, (i % 2 ? 'English title ' : 'Русское название ') + i, ['high', 'medium', 'low'][i % 3]));
  const t = Date.now(); const r = L.filterCases(many, {}, { q: 'русское', priority: 'low' }); const dt = Date.now() - t;
  assert.ok(r.length > 100 && r.every(i => i % 2 === 0 && i % 3 === 2)); assert.ok(dt < 200, 'took ' + dt + 'ms');
});

test('Coverage V3: сводка, взаимоисключающие сегменты, пересекающиеся фильтры', () => {
  const c = (key, ai, qa) => ({ index: 0, key, title: key, ai_status: ai, review_status: qa });
  const items = [
    { id: 'US1-AC-01', status: 'covered', approved: true, cases: [c('A', 'PASS', 'approved'), c('B', 'NEEDS_FIX', 'pending')], attention: ['B — AI NEEDS_FIX'] },
    { id: 'US1-AC-02', status: 'covered', approved: false, cases: [c('A', 'PASS', 'pending')], attention: [] },
    { id: 'US1-AC-03', status: 'covered', approved: false, cases: [c('C', 'PASS', 'needs_fix')], attention: [] }, // AI Pass ≠ Approved
    { id: 'US1-AC-04', status: 'conflict', approved: false, cases: [], attention: [], reason: 'CONFLICT: US-1 AC-4 противоречит US-1 AC-2' },
    { id: 'US1-AC-05', status: 'not_covered', approved: false, cases: [], attention: [], reason: 'Вне scope' }];
  const sm = L.coverageSummary(items);
  assert.deepEqual([sm.total, sm.covered, sm.approved, sm.conflict, sm.not_covered, sm.attention], [5, 3, 1, 1, 1, 1]);
  assert.deepEqual(sm.buckets, { approved: 1, generated: 2, conflict: 1, not_covered: 1 });
  assert.equal(Object.values(sm.buckets).reduce((a, b) => a + b, 0), sm.total); // один AC — один сегмент, несколько кейсов не удваивают
  assert.deepEqual([sm.generatedPct, sm.approvedPct, sm.duplicateIds], [60, 20, 0]);
  assert.deepEqual(L.coverageFilterCounts(items), { all: 5, covered: 3, approved: 1, not_covered: 1, conflict: 1, attention: 1 });
  // фильтры пересекаются: AC-01 одновременно Generated, Approved и AI review required
  ['covered', 'approved', 'attention'].forEach(k => assert.ok(L.filterCoverage(items, { status: k }).some(e => e.id === 'US1-AC-01'), k));
  assert.equal(L.coverageBucket(items[0]), 'approved'); assert.equal(L.coverageBucket(items[2]), 'generated');
  assert.equal(L.COVERAGE_FILTER_LABEL.attention, 'AI review required');
  // AI review required — и по ai_status кейса, без строк attention
  assert.ok(L.aiReviewRequired({ cases: [c('X', 'NEEDS_CLARIFICATION', 'approved')] }));
  assert.ok(!L.aiReviewRequired({ cases: [c('X', 'PASS', 'pending')] }));
  assert.equal(L.coverageSummary([items[0], items[0]]).duplicateIds, 1);
});

test('Coverage V3: стороны конфликта из описания (без изменения требований)', () => {
  const items = [{ id: 'BA45957-AC-3', quote: 'no links', reason: 'CONFLICT C1: BA-45957 AC-3 («contains no links») противоречит US-46000 AC-11 и US-99 AC-1' },
    { id: 'US46000-AC-11', quote: 'Reset password button' }];
  const before = JSON.stringify(items);
  const s = L.conflictSides(items[0], items);
  assert.deepEqual(s.others.map(e => e.id), ['US46000-AC-11']); // AC-11 найден, сам AC-3 исключён
  assert.deepEqual(s.missing, ['US-99 AC-1']);
  assert.equal(JSON.stringify(items), before);
  assert.equal(L.acKey('US46000-AC-08'), L.acKey('US46000-AC-8'));
  assert.deepEqual(L.conflictSides({ id: 'X1-AC-1', reason: '' }, items), { others: [], missing: [] });
});

test('Coverage V3: 500 требований × несколько кейсов — быстро и без дублей', () => {
  const items = Array.from({ length: 500 }, (_, i) => ({ id: 'US' + (i % 5) + '-AC-' + i, story: 'US-' + (i % 5), quote: 'Requirement ' + i,
    status: i % 4 === 3 ? 'not_covered' : 'covered', approved: i % 8 === 0, attention: [],
    cases: i % 4 === 3 ? [] : [{ key: 'K' + i, ai_status: i % 6 ? 'PASS' : 'NEEDS_FIX', review_status: i % 8 === 0 ? 'approved' : 'pending' }, { key: 'K' + (i + 1), ai_status: 'PASS', review_status: 'pending' }] }));
  const t = Date.now();
  const sm = L.coverageSummary(items), cnt = L.coverageFilterCounts(items), g = L.groupByStory(L.filterCoverage(items, { q: 'requirement 4' }));
  assert.ok(Date.now() - t < 200);
  assert.equal(sm.total, 500); assert.equal(sm.covered, 375); assert.equal(Object.values(sm.buckets).reduce((a, b) => a + b, 0), 500);
  assert.equal(cnt.approved, 63); assert.equal(g.reduce((a, x) => a + x.items.length, 0), L.filterCoverage(items, { q: 'requirement 4' }).length);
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
  const items = [{ id: 'US46000-AC-11', status: 'covered' }, { id: 'BA45957-AC-3', status: 'conflict', reason: 'CONFLICT C1: BA-45957 AC-3 противоречит US-46000 AC-11', lines: 'L1-L1' }];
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

test('Discrepancy Registry: legacy и structured записи, пары источников и фильтры', () => {
  const items = [{ id: 'US46000-AC-11', status: 'covered' }];
  const cs = [mk('K1', 't1', 'high', { source_ref: 'US46000-AC-11', open_questions: ['C3: Description US-46000 говорит о toggle, Wiki W1-2 и макет M1-2 — о кнопке'] })];
  const explicit = { items: [{ id: 'C9', kind: 'conflict', type: 'Wiki ↔ Wiki', summary: 'Две страницы задают разные лимиты', severity: 'blocking', status: 'confirmed', requirements: ['US46000-AC-11'],
    sources: [{ kind: 'wiki', label: 'Page A', ref: '/A', quote: '10' }, { kind: 'wiki', label: 'Page B', ref: '/B', quote: '20' }] }] };
  const ds = L.discrepancies(cs, items, explicit);
  assert.equal(ds.length, 2);
  assert.equal(ds.find(x => x.id === 'C9').sources.length, 2);
  assert.equal(ds.find(x => x.id === 'C3').type, 'User Story ↔ Wiki ↔ Figma');
  assert.equal(L.filterDiscrepancies(ds, { kind: 'figma' }).length, 1);
  assert.equal(L.filterDiscrepancies(ds, { kind: 'wiki' }).length, 2);
  assert.equal(L.filterDiscrepancies(ds, { q: '/b' })[0].id, 'C9');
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
  assert.match(md, /Blocking Questions/); assert.match(md, /REQ-001/); assert.doesNotMatch(md, /REQ-002|REQ-003/);
});

test('Сьюты: заголовки групп в списке кейсов', () => {
  const cs = [mk('A', 't'), mk('B', 't', 'high', { suite: ['Manager Area', 'Settings'] }), mk('C', 't', 'high', { suite: ['Manager Area', 'Settings'] }),
    mk('D', 't', 'high', { suite: ['Member Area'] })];
  assert.equal(L.suiteOf(cs[1]), 'Manager Area / Settings'); assert.equal(L.suiteOf(cs[0]), ''); assert.equal(L.suiteOf({ suite: 'x' }), '');
  assert.deepEqual(L.withSuiteHeaders(cs, [0, 1, 2, 3]), [{ suite: '', count: 1 }, { i: 0 }, { suite: 'Manager Area / Settings', count: 2 }, { i: 1 }, { i: 2 },
    { suite: 'Member Area', count: 1 }, { i: 3 }]);
  assert.deepEqual(L.withSuiteHeaders(cs, [2]), [{ suite: 'Manager Area / Settings', count: 1 }, { i: 2 }]); // фильтр: счётчик по видимым
  assert.deepEqual(L.withSuiteHeaders([mk('A', 't'), mk('B', 't')], [0, 1]), [{ i: 0 }, { i: 1 }]); // фича без сьютов — без заголовков
});
