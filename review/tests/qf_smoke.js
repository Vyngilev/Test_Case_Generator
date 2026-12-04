/* UI smoke Fix with AI (Stage 6.2). ТОЛЬКО на изолированной копии проекта с mock AI (QA_CLAUDE_BIN=<копия>/mock_ai/fake_claude.py),
   никогда на реальном output/ и с реальным Claude CLI: тест запускает Fix with AI и меняет кейсы и решения.
   Сценарий mock AI — по метке в QA Comment: [fail] [conflict] [none] [partial] [prio], иначе completed (см. docs/QA_WORKSPACE.md).
   Запуск: Dashboard копии → вкладка Test Cases → Console: await eval(await (await fetch('/static/qf_smoke.js')).text()) → {passed, failed, results}.
   Использует кейсы с индексами 3–9 (ui_smoke.js — 0–2). */
(async () => {
  const S = window.__qa.S, L = window.__qa.L, $ = id => document.getElementById(id), q = s => document.querySelector(s), wait = ms => new Promise(r => setTimeout(r, ms));
  const results = []; const ok = (name, cond, info) => results.push({ name, pass: !!cond, info: cond ? undefined : info });
  const click = sel => { const el = typeof sel === 'string' ? q(sel) : sel; if (!el) throw new Error('no ' + sel); el.click(); };
  const type = (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); };
  const keyOf = i => S.data.draft.cases[i].case_key;
  const status = i => L.statusOf(S.data.state.reviews, i);
  const open = async i => { click('.case-item[data-i="' + i + '"]'); await wait(250); };
  const comment = async t => { if (!$('qa-comment')) { click('[data-act=cmt-open]'); await wait(80); } type($('qa-comment'), t); await wait(50); };
  const panel = () => ($('qf-panel') || {}).textContent || '';
  const btn = () => q('[data-act="qf-start"]');
  const pill = i => (q('.case-item[data-i="' + i + '"] .qf-mark') || {}).textContent || '';
  const dialog = async yes => { for (let n = 0; n < 40 && !q('dialog.cdlg'); n++) await wait(50); const d = q('dialog.cdlg'); if (!d) return false;
    const t = d.querySelector('.cdlg-title').textContent; [...d.querySelectorAll('.cdlg-foot button')][yes ? 1 : 0].click(); await wait(150); return t; };
  const until = async (fn, ms = 30000) => { const end = Date.now() + ms; while (Date.now() < end) { if (fn()) return true; await wait(200); } return false; };
  const finished = () => until(() => !(S.data.qa_fix && S.data.qa_fix.running) && !S.qf.starting && !q('.qf-live'));
  // локальная рабочая копия может пересоздаваться при отрисовке, но не должна отличаться от серверной версии (нет устаревших правок / autosave)
  const clean = i => { const k = keyOf(i), w = S.ws[k]; return (!w || (L.sameCase(w.case, S.data.draft.cases[i]) && String(w.comment ?? '') === String((S.data.state.reviews[String(i)] || {}).comment ?? ''))) &&
    !S.drafts[k] && !S.autosaved[k] && !(JSON.parse(localStorage.getItem('vqa-backup-v1') || '{}'))[k]; };
  const of = window.fetch; let posts = 0;
  window.fetch = (u, o) => { if (String(u).includes('/api/qa_fix') && o && o.method === 'POST') posts++; return of(u, o); };
  const gateText = () => { const g = q('.rq-gate'); return g ? g.textContent + '\n' + g.title : ''; }; // текст pill + все группы причин из tooltip
  try {
    if (S.tab !== 'cases') click('[data-act=tab][data-tab=cases]');
    S.filters = { q: '', status: 'all', priority: 'all' }; const cf = q('[data-act=clear-filters]'); if (cf) cf.click(); await wait(100);
    ok('Fixture: ≥10 cases', S.data.draft.cases.length >= 10, S.data.draft.cases.length);

    // --- 1. Кнопка, подсказка, доступность
    await open(3); click('[data-act=mode][data-mode=view]'); await wait(50);
    ok('Button in Review block', !!q('#sec-review [data-act="qf-start"]'));
    ok('Hint text', (q('#sec-review .qf-hint') || {}).textContent === 'AI will update only the current test case. Manual changes will be saved first.');
    await comment('');
    ok('Empty comment → disabled', btn().disabled && /QA comment/.test(btn().title), btn().title);
    await comment('   ');
    ok('Whitespace comment → disabled', btn().disabled);
    await comment('x'.repeat(2001));
    ok('Too long comment → disabled', btn().disabled && /2000/.test(btn().title), btn().title);
    await comment('Уточни ожидаемый результат шага 1');
    ok('Valid comment → enabled', !btn().disabled, btn().title);
    ok('Save / Needs Fix / Approve stay', !!q('[data-act=save]') && !!q('[data-act=needs-fix]') && !!q('[data-act=approve-next]'));

    // --- 2. Save + Fix: ручная правка, двойной клик, фазы, блокировки
    const k3 = keyOf(3), t3 = S.data.draft.cases[3].title;
    click('[data-act=mode][data-mode=edit]'); await wait(100);
    type($('e-title'), t3 + ' [qf-manual]'); await wait(50);
    const p0 = posts; click(btn()); click(btn()); await wait(60); if (btn()) btn().click();
    ok('Running state appears', await until(() => !!q('.qf-live'), 8000), panel());
    ok('Double click → one request', posts - p0 === 1, posts - p0);
    ok('Real backend phase shown', Object.values(L.QF_PHASE).some(p => panel().includes(p)), panel());
    ok('No percent / fake stage', !/%/.test(panel()), panel());
    ok('Manual edit saved first', S.data.draft.cases[3].title === t3 + ' [qf-manual]', S.data.draft.cases[3].title);
    ok('Local copy matches server after Save + Fix', clean(3));
    ok('Comment locked while running', $('qa-comment') ? $('qa-comment').readOnly : true);
    ok('Save/Approve/Needs Fix disabled while running', q('[data-act=save]').disabled && q('[data-act=approve-next]').disabled && q('[data-act=needs-fix]').disabled);
    ok('List marker: AI fixing…', pill(3) === 'AI fixing…', pill(3));
    click('[data-act=mode][data-mode=edit]'); await wait(80);
    ok('Edit mode blocked while running', S.mode !== 'edit', S.mode);
    ok('Gate: AI fix in progress', /AI fix in progress/.test(gateText()) || !q('.rq-gate'), gateText());
    // второй «таб»: параллельный запуск отклоняется сервером
    const second = await of('/api/qa_fix', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'start', index: 4, key: keyOf(4), base_fingerprint: S.data.fingerprints['4'], comment: 'параллельно', request_id: 'smoke-2nd-tab' }) });
    ok('Second tab: parallel run → 409', second.status === 409, second.status);
    // навигация во время работы
    await open(4);
    ok('Other case: Fix disabled (another running)', btn().disabled && /another test case/.test(btn().title), btn().title);
    await open(3);
    ok('Back to running case: state kept', !!q('.qf-live'));

    // --- 3. Completed
    ok('Run finished', await finished());
    await wait(300);
    ok('Completed title', /QA Fix completed/.test(panel()), panel());
    ok('Summary: only non-zero counts', /1 step updated · 1 step added/.test(panel()) && !/\b0 (field|step)/.test(panel()), panel());
    ok('Reviewer result shown', /AI Review/.test(panel()) && /Pass/.test(panel()), panel());
    ok('QA status Pending Review', status(3) === 'pending' && /QA: /.test(panel()));
    ok('Manual edit kept after AI', S.data.draft.cases[3].title === t3 + ' [qf-manual]');
    ok('AI change applied', /Показано уведомление об успехе/.test(S.data.draft.cases[3].steps[0].expected_result));
    ok('No stale autosave / backup', clean(3));
    ok('Marker: AI Fixed · Pending Review', pill(3) === 'AI Fixed · Pending Review', pill(3));
    ok('Notice: changed by Fix with AI', /Changed by Fix with AI/.test(($('main') || document.body).textContent));
    ok('Gate: QA approval required', /QA approval required/.test(gateText()), gateText());
    // Diff
    click('#qf-panel [data-act="qf-view"]'); await wait(200);
    const dEl = $('qf-diff');
    ok('View changes → diff', !!dEl && /2 difference/.test(dEl.textContent), dEl && dEl.textContent.slice(0, 200));
    ok('Diff: manual edit not in AI diff', dEl && !dEl.textContent.includes('[qf-manual]'));
    ok('Diff: Changes only by default', dEl && dEl.querySelector('[data-act=qf-full][data-v="0"]').getAttribute('aria-pressed') === 'true');
    click('[data-act=qf-full][data-v="1"]'); await wait(150);
    ok('Diff: Full test case', $('qf-diff') && $('qf-diff').textContent.includes('[qf-manual]'));
    click('[data-act=qf-full][data-v="0"]'); await wait(100);
    // История
    const h = $('ins-qf');
    ok('History card', !!h && h.querySelectorAll('.qfh').length === 1, h && h.textContent.slice(0, 200));
    ok('History: comment, result, reviewer, tokens', h && /Уточни ожидаемый результат шага 1/.test(h.textContent) && /Completed/.test(h.textContent) && /AI Review: Pass/.test(h.textContent) && /1800 in \/ 600 out/.test(h.textContent) && /1 step updated · 1 step added/.test(h.textContent) && /\$0\.0250/.test(h.textContent), h && h.textContent);
    ok('History: separate from BA Update', h && /QA Fix History/.test(h.textContent) && /BA Update changes are shown separately/.test(h.textContent));
    // Approve → отметка остаётся, gate освобождается
    click('[data-act=approve-next]'); await wait(700);
    ok('Approve after AI fix', status(3) === 'approved', status(3));
    ok('Marker after Approve: AI Fixed', pill(3) === 'AI Fixed', pill(3));
    ok('Gate: approval reason gone', !/QA approval required/.test(gateText()), gateText());
    // Повторный запуск с тем же комментарием — осознанное подтверждение, без него AI не вызывается
    await open(3); const p1 = posts;
    click(btn()); const dt = await dialog(false);
    ok('Same comment → confirm dialog', dt === 'Run Fix with AI again?', dt);
    await wait(300);
    ok('Declined → no new run', !S.data.qa_fix.running && (S.data.qa_fix.history[k3] || []).length === 1 && posts - p1 === 1);

    // --- 4. Partial
    await open(4); await comment('[partial] Уточни шаг 1 и добавь точный текст ошибки'); click(btn());
    ok('Partial: finished', await finished()); await wait(300);
    ok('Partial title', /QA Fix partially completed/.test(panel()), panel());
    ok('Partial: applied + unapplied with reason', /Applied requests/.test(panel()) && /Unapplied requests/.test(panel()) && /missing in the sources/.test(panel()), panel());
    ok('Partial: not shown as complete', !/QA Fix completed/.test(panel()) && status(4) === 'pending');
    ok('Partial: unapplied count visible in summary', /1 request not applied/.test((q('#qf-panel .qf-sum') || {}).textContent || ''), panel());

    // --- 5. No changes: Approval не сбрасывается, нет Diff и AI Pass
    await open(5); click('[data-act=mode][data-mode=view]'); await wait(50);
    if (status(5) !== 'approved') { click('[data-act=approve-next]'); await wait(700); await open(5); }
    const fp5 = S.data.fingerprints['5'];
    await comment('[none] Проверь шаг 1'); click(btn());
    ok('No changes: finished', await finished()); await wait(300);
    ok('No changes title + reason', /No changes required/.test(panel()) && /менять нечего/.test(panel()), panel());
    ok('No changes: no diff button, no AI Pass', !q('#qf-panel [data-act="qf-view"]') && !/AI Review/.test(panel()), panel());
    ok('No changes: approval kept', status(5) === 'approved' && S.data.fingerprints['5'] === fp5, status(5));
    ok('No changes: no marker', pill(5) === '', pill(5));

    // --- 6. Reviewer skipped (только Priority)
    await open(6); await comment('[prio] Понизь приоритет'); click(btn());
    ok('Priority only: finished', await finished()); await wait(300);
    ok('Reviewer skipped shown honestly', /AI Review skipped/.test(panel()) && /not required/.test(panel()) && !/Pass/.test(panel()), panel());

    // --- 7. Conflict → Cancel
    await open(7); const st7 = status(7), fp7 = S.data.fingerprints['7'];
    await comment('[conflict] Поменяй лимит на 5'); click(btn());
    ok('Conflict: finished', await finished()); await wait(300);
    ok('Conflict title + source ref', /Requirements conflict/.test(panel()) && /Conflicts with the sources/.test(panel()) && /does not change requirements/.test(panel()), panel());
    ok('Conflict: AI changes not saved', /AI changes: not saved/.test(panel()) && S.data.fingerprints['7'] === fp7);
    ok('Conflict: Retry + Cancel', !!q('#qf-panel [data-act=qf-retry]') && !!q('#qf-panel [data-act=qf-cancel]'));
    ok('Conflict: Fix disabled until resolved', btn().disabled && /Retry or Cancel/.test(btn().title), btn().title);
    ok('Conflict marker', pill(7) === 'AI Fix · Conflict', pill(7));
    ok('Gate: Requirements conflict', /Requirements conflict/.test(gateText()), gateText());
    click('#qf-panel [data-act=qf-cancel]'); await dialog(true); await wait(700);
    ok('Cancel: marker gone, case and decision unchanged', pill(7) === '' && status(7) === st7 && S.data.fingerprints['7'] === fp7, [pill(7), status(7)]);
    ok('Cancel: gate reason gone', !/Requirements conflict/.test(gateText()), gateText());

    // --- 8. Failed → Retry с изменённым комментарием
    await open(8); await comment('[fail] Сломай ответ'); click(btn());
    ok('Failed: finished', await finished()); await wait(300);
    ok('Failed title, no traceback', /QA Fix failed/.test(panel()) && !/Traceback|File "/.test(panel()), panel());
    ok('Failed: what was saved', /Manual edits:/.test(panel()) && /AI changes: not saved/.test(panel()));
    ok('Failed marker + gate', pill(8) === 'AI Fix · Failed' && /AI fix failed/.test(gateText()), [pill(8), gateText()]);
    await comment('[none] Повтор после ошибки');
    ok('Retry: unsaved comment warning', /not saved yet/.test(panel()), panel());
    click('[data-act=save]'); await wait(700);
    ok('Retry: differs from failed attempt', /Повтор после ошибки/.test(panel()) && /differs from the failed attempt/.test(panel()), panel());
    ok('Long comment clamped, full text in tooltip', !!q('#qf-panel .qf-clamp[title]'));
    click('#qf-panel [data-act=qf-retry]');
    ok('Retry: finished', await finished()); await wait(300);
    const h8 = (S.data.qa_fix.history[keyOf(8)] || []);
    ok('Retry: new attempt recorded', h8.length === 2 && h8[1].attempt === 2 && h8[0].resolution && h8[0].resolution.action === 'retried', h8);
    ok('Retry result shown', /No changes required/.test(panel()), panel());
    ok('Failed marker cleared after retry', pill(8) === '', pill(8));

    // --- 9. 409 stale: правки другой вкладки, локальные правки не теряются
    await open(9); click('[data-act=mode][data-mode=edit]'); await wait(100);
    const k9 = keyOf(9), c9 = JSON.parse(JSON.stringify(S.data.draft.cases[9]));
    type($('e-title'), c9.title + ' [mine]'); await comment('Уточни шаг 1 (stale)');
    c9.description = c9.description + ' (другая вкладка)';
    const other = await of('/api/save', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ index: 9, key: k9, base_fingerprint: S.data.fingerprints['9'], case: c9, comment: '' }) });
    ok('Other tab saved', other.ok, other.status);
    const p2 = posts; click(btn()); await wait(1200);
    ok('Stale: 409, no run started', posts - p2 === 1 && !(S.data.qa_fix.history[k9] || []).length);
    ok('Stale: my edits kept locally', S.ws[k9] && S.ws[k9].case.title.endsWith('[mine]'));
    ok('Stale: other tab change not overwritten', /другая вкладка/.test(S.data.draft.cases[9].description));
    ok('Stale: message shown', [...document.querySelectorAll('.toast')].some(t => /not started/.test(t.textContent)));

    // --- 10. BA Update busy → кнопка недоступна
    const saved = S.data.ba_update; S.data.ba_update = Object.assign({}, saved, { running: { issue: 'REQ-X', job: 'x' } });
    await open(4);
    ok('BA Update running → Fix disabled', btn().disabled && /BA Update/.test(btn().title), btn().title);
    S.data.ba_update = saved;
  } catch (e) { results.push({ name: 'EXCEPTION', pass: false, info: String(e && e.stack || e) }); }
  finally { window.fetch = of; }
  const failed = results.filter(r => !r.pass);
  return { passed: results.length - failed.length, failed: failed.length, failures: failed, total: results.length };
})();
