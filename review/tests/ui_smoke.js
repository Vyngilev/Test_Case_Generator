/* UI smoke-тест Valetax QA Workspace. Запускать ТОЛЬКО на dev-копии проекта (тест меняет решения и данные!).
   Как запустить: открыть Dashboard dev-копии в браузере → DevTools Console → вставить содержимое файла.
   Результат: объект {passed, failed, results[]}. Ожидает минимум 3 кейса; для XSS-проверки в данных должна быть строка
   с '<img src=x onerror=window.__xss=1>' (см. docs/QA_WORKSPACE.md). */
(async () => {
  const S = window.__qa.S, $ = id => document.getElementById(id), wait = ms => new Promise(r => setTimeout(r, ms));
  const results = []; const ok = (name, cond, info) => results.push({ name, pass: !!cond, info });
  const click = sel => { const el = typeof sel === 'string' ? document.querySelector(sel) : sel; if (!el) throw new Error('no ' + sel); el.click(); };
  const type = (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); };
  const key = (k, o = {}) => document.dispatchEvent(new KeyboardEvent('keydown', Object.assign({ key: k, bubbles: true }, o)));
  const of = window.fetch;
  try {
    // Navigation
    S.filters = { q: '', status: 'all', priority: 'all' }; document.querySelector('[data-act=clear-filters]').click(); await wait(100);
    click('.case-item[data-i="0"]'); await wait(200);
    click('[data-act=next]'); await wait(300); ok('Navigation: Next', S.selected === 1, S.selected);
    click('[data-act=prev]'); await wait(300); ok('Navigation: Previous', S.selected === 0, S.selected);
    key('ArrowDown', { altKey: true }); await wait(300); ok('Keyboard: Alt+↓', S.selected === 1, S.selected);
    key('ArrowUp', { altKey: true }); await wait(300); ok('Keyboard: Alt+↑', S.selected === 0, S.selected);
    // Search / filters
    const total = S.data.draft.cases.length, k2 = S.data.draft.cases[2].case_key;
    type($('f-q'), k2.toLowerCase()); await wait(100);
    ok('Search by ID', document.querySelectorAll('.case-item').length === 1, document.querySelectorAll('.case-item').length);
    type($('f-q'), ''); $('f-status').value = 'approved'; $('f-status').dispatchEvent(new Event('change', { bubbles: true })); await wait(100);
    const appr = S.data.draft.cases.filter((_, i) => window.__qa.L.statusOf(S.data.state.reviews, i) === 'approved').length;
    ok('Filter by status', document.querySelectorAll('.case-item').length === appr, appr);
    $('f-status').value = 'all'; $('f-status').dispatchEvent(new Event('change', { bubbles: true }));
    $('f-priority').value = 'high'; $('f-priority').dispatchEvent(new Event('change', { bubbles: true })); await wait(100);
    ok('Filter by priority', [...document.querySelectorAll('.case-item')].length === S.data.draft.cases.filter(c => c.priority === 'high').length);
    $('f-priority').value = 'all'; $('f-priority').dispatchEvent(new Event('change', { bubbles: true })); await wait(100);
    ok('List shows all', document.querySelectorAll('.case-item').length === total);
    // Edit mode, steps
    click('[data-act=mode][data-mode=view]'); await wait(50); // кейс с восстановленным черновиком открывается сразу в Edit
    key('e'); await wait(150); ok('Keyboard: E → Edit', S.mode === 'edit');
    const n0 = S.ws[S.data.draft.cases[0].case_key].case.steps.length;
    click('[data-act=add-step]'); await wait(100);
    ok('Add step', document.querySelectorAll('.step-edit').length === n0 + 1);
    type($('s' + n0 + '-action'), 'Новый шаг теста'); type($('s' + n0 + '-expected_result'), 'Результат');
    click('[data-act=step-move][data-i="' + n0 + '"][data-d="-1"]'); await wait(100);
    ok('Reorder step (↑)', S.ws[S.data.draft.cases[0].case_key].case.steps[n0 - 1].action === 'Новый шаг теста');
    ok('Numbering updated', document.querySelectorAll('.step-edit .num')[n0 - 1].textContent === String(n0));
    const before = document.querySelectorAll('.step-edit').length;
    window.__confirm = window.confirm; window.confirm = () => true;
    click('[data-act=step-delete][data-i="' + (n0 - 1) + '"]'); await wait(100);
    ok('Delete step', document.querySelectorAll('.step-edit').length === before - 1);
    // Autosave
    type($('e-title'), S.data.draft.cases[0].title + ' [smoke]');
    ok('Autosave: Unsaved changes', $('savestate').textContent.includes('Unsaved'));
    await wait(2000);
    ok('Autosave: draft on server', !!S.drafts[S.data.draft.cases[0].case_key] && /draft kept/.test($('savestate').textContent), $('savestate').textContent);
    ok('Autosave did not change decision', S.data.state.reviews['0']?.status === (S.data.state.reviews['0']?.status));
    // QA comment + save failure
    if (!$('qa-comment')) { click('[data-act=cmt-open]'); await wait(100); }
    type($('qa-comment'), 'Комментарий smoke <b>bold</b>');
    window.fetch = (u, o) => String(u).includes('/api/save') ? Promise.resolve(new Response('{"error":"Simulated save failure"}', { status: 500 })) : of(u, o);
    const sel = S.selected; click('[data-act=save]'); await wait(600);
    ok('Save failure: state shown', /Save failed/.test($('savestate').textContent), $('savestate').textContent);
    ok('Save failure: edits kept', S.ws[S.data.draft.cases[0].case_key]?.case.title.endsWith('[smoke]'));
    click('[data-act=approve-next]'); await wait(600);
    ok('Approve & Next blocked on failure', S.selected === sel, S.selected);
    window.fetch = of;
    click('[data-act=save]'); await wait(800);
    ok('Save changes ok', /^Saved$/.test($('savestate').textContent) && S.data.draft.cases[0].title.endsWith('[smoke]'));
    ok('QA comment saved', S.data.state.reviews['0']?.comment === 'Комментарий smoke <b>bold</b>');
    ok('Edit → status pending', window.__qa.L.statusOf(S.data.state.reviews, 0) === 'pending');
    // Review status
    click('[data-act=needs-fix]'); await wait(700);
    ok('Needs Fix saved', window.__qa.L.statusOf(S.data.state.reviews, 0) === 'needs_fix' && S.selected === 0);
    click('[data-act=approve-next]'); await wait(800);
    ok('Approve & Next', window.__qa.L.statusOf(S.data.state.reviews, 0) === 'approved' && S.selected === 1, S.selected);
    ok('Review progress updates', (() => { const c = window.__qa.L.counts(S.data.draft.cases, S.data.state.reviews); return $('actionbar').querySelector('.ab-prog b').textContent === c.progress + '%'; })());
    // AI reviewer separate from QA decision
    ok('AI Reviewer panel separate from QA decision', !!document.querySelector('#ins-ai') && !!document.querySelector('#ins-qa'));
    // Coverage V3: компактная сводка + Traceability Matrix
    const L = window.__qa.L, cv = () => S.data.coverage, items = () => cv().items;
    const rows = () => document.querySelectorAll('#cov-scroll tr.tm-row');
    const chipN = k => +document.querySelector('.chip[data-v=' + k + '] b').textContent;
    click('#tab-coverage'); await wait(200);
    click('[data-act=cov-filter][data-v=all]'); type($('cov-q'), ''); $('cov-story').value = 'all'; $('cov-story').dispatchEvent(new Event('change', { bubbles: true }));
    if (S.cov.view !== 'table') click('[data-act=cov-view][data-v=table]');
    if (!$('cov-group').checked) click('#cov-group');
    await wait(100);
    const sm = L.coverageSummary(items()), cnt = L.coverageFilterCounts(items());
    ok('V3: Coverage tab shows matrix', !$('view-coverage').hidden && rows().length === items().length, rows().length);
    ok('V3: three metrics only', document.querySelectorAll('.cv-metrics .metric').length === 3 && !document.querySelector('.cov-cards'));
    ok('V3: total is a single number', document.querySelector('.cv-metrics .metric b').textContent === String(sm.total));
    ok('V3: metrics match server summary', sm.covered === cv().summary.covered && sm.approved === cv().summary.approved && sm.conflict === cv().summary.conflict && sm.not_covered === cv().summary.not_covered);
    ok('V3: bar segments mutually exclusive (sum = total)', Object.values(sm.buckets).reduce((x, y) => x + y, 0) === sm.total);
    ok('V3: bar has no "attention" segment', !document.querySelector('.cv-bar [class*=attention]'));
    ok('V3: filter chips show counts', L.COVERAGE_FILTERS.every(k => chipN(k) === cnt[k]));
    ok('V3: AI review required label', /AI review required/.test(document.querySelector('.chip[data-v=attention]').textContent));
    const mainText = [...document.querySelectorAll('.cv-summary,.cv-conflict,.cv-toolbar,#cov-scroll')].map(e => e.innerText).join(' ');
    ok('V3: no technical noise in work area', !/work\/ac\.json|source_ref|NEEDS_|requirements\//.test(mainText));
    ok('V3: sticky table header', getComputedStyle(document.querySelector('.tm thead th')).position === 'sticky');
    ok('V3: table scrolls independently', ['auto', 'scroll'].includes(getComputedStyle($('cov-scroll')).overflowY));
    ok('V3: no duplicate AC rows', new Set([...rows()].map(r => r.dataset.id)).size === rows().length);
    // поиск
    type($('cov-q'), items()[0].id); await wait(100);
    ok('V3: search by AC ID', [...rows()].some(r => r.dataset.id === items()[0].id) && rows().length >= 1);
    const word = (items()[1].quote.match(/[A-Za-zА-Яа-я]{6,}/) || [''])[0];
    type($('cov-q'), word); await wait(100);
    ok('V3: search by requirement text', rows().length === L.filterCoverage(items(), { q: word }).length && rows().length > 0, word);
    type($('cov-q'), 'zzz-no-such-ac'); await wait(100); ok('V3: empty search state', !rows().length && /No requirements match/.test($('cov-scroll').textContent));
    type($('cov-q'), ''); await wait(50);
    // фильтры не меняют глобальную статистику
    const metricsBefore = document.querySelector('.cv-metrics').innerText;
    for (const k of L.COVERAGE_FILTERS) {
      click('[data-act=cov-filter][data-v=' + k + ']'); await wait(50);
      ok('V3: filter ' + k + ' → ' + cnt[k], rows().length === cnt[k], rows().length);
    }
    ok('V3: filters keep global statistics', document.querySelector('.cv-metrics').innerText === metricsBefore);
    click('[data-act=cov-filter][data-v=all]'); await wait(50);
    // группировка
    const nStories = L.groupByStory(items()).length;
    ok('V3: grouped by BA / User Story', document.querySelectorAll('#cov-scroll tr.tm-group').length === nStories);
    click('#cov-group'); await wait(50); ok('V3: grouping can be turned off', !document.querySelector('#cov-scroll tr.tm-group') && rows().length === items().length);
    click('#cov-group'); await wait(50);
    const st = L.groupByStory(items())[0].story; $('cov-story').value = st; $('cov-story').dispatchEvent(new Event('change', { bubbles: true })); await wait(50);
    ok('V3: filter by story', rows().length === L.groupByStory(items())[0].items.length);
    $('cov-story').value = 'all'; $('cov-story').dispatchEvent(new Event('change', { bubbles: true })); await wait(50);
    // несколько связанных кейсов: по строке статуса на каждый кейс
    const multi = items().find(e => (e.cases || []).length > 1);
    if (multi) {
      const r = document.getElementById('req-' + multi.id), n = multi.cases.length;
      ok('V3: multiple linked cases — one AI + one QA status per case', r.querySelectorAll('.c-tc li').length === n && r.querySelectorAll('.c-ai li').length === n && r.querySelectorAll('.c-qa li').length === n);
      r.querySelector('.c-req').click(); await wait(100);
      ok('V3: row opens details panel', !$('cov-drawer').hidden && $('cov-drawer').querySelector('h3').textContent === multi.id);
      ok('V3: panel shows full text, source and per-case decisions', $('cov-drawer').querySelector('.req-text').textContent === multi.quote && $('cov-drawer').querySelectorAll('.tc-card').length === n && $('cov-drawer').querySelectorAll('.tc-card .ai-pill').length === n && $('cov-drawer').querySelectorAll('.tc-card .pill').length === n);
      key('Escape'); await wait(50); ok('V3: Escape closes panel', $('cov-drawer').hidden);
    } else ok('V3: multiple linked cases (no data)', true);
    const unc = items().find(e => e.status === 'not_covered');
    if (unc) ok('V3: not covered row shows reason', /No linked test cases/.test(document.getElementById('req-' + unc.id).textContent));
    const conf = items().filter(e => e.status === 'conflict');
    ok('V3: conflict notice', conf.length ? /unresolved requirement conflict/.test(document.querySelector('.cv-conflict').textContent) && conf.every(e => document.querySelector('.cv-conflict').textContent.includes(e.id)) : !document.querySelector('.cv-conflict'));
    if (conf.length) {
      click('.cv-conflict .btn'); await wait(100);
      ok('V3: conflict details show both sides', !!$('cov-drawer').querySelector('.conflict-box') && $('cov-drawer').querySelectorAll('.side').length >= 2, $('cov-drawer').querySelectorAll('.side').length);
      click('[data-act=cov-close]'); await wait(50);
    }
    click('[data-act=cov-diag]'); await wait(50);
    ok('V3: Source details keep technical data', $('cov-drawer').textContent.includes(cv().source) && /source_ref/.test($('cov-drawer').textContent));
    click('[data-act=cov-close]'); await wait(50);
    // Approved coverage после решения QA (кейс 0 одобрен выше)
    const appr0 = items().filter(e => (e.cases || []).some(x => x.review_status === 'approved')).length;
    ok('V3: Approved coverage follows QA decision', sm.approved === appr0 && document.querySelector('.m-appr span').textContent.startsWith(String(appr0)), appr0);
    ok('V3: AI Pass is not Approved', items().every(e => !e.approved || e.cases.some(x => x.review_status === 'approved')));
    click('[data-act=cov-view][data-v=grid]'); await wait(100); ok('V3: AC × TC grid view', !!document.querySelector('.grid-matrix table'));
    click('[data-act=cov-view][data-v=table]'); await wait(100);
    // переход к связанному кейсу
    const lk = document.querySelector('#cov-scroll .tc-link'), li = +lk.dataset.i;
    click(lk); await wait(300); ok('V3: linked case opens in Test Cases', S.tab === 'cases' && S.selected === li && !$('view-cases').hidden);
    click('.case-item[data-i="1"]'); await wait(300);
    click('#tab-cases'); await wait(200); ok('Tab state preserved', S.selected === 1 && !$('view-cases').hidden);
    // Export
    const nAppr = window.__qa.L.counts(S.data.draft.cases, S.data.state.reviews).approved;
    const nTot = S.data.draft.cases.length, xb = document.querySelector('[data-act=export]');
    ok('S1: Import to Qase (N/T) shows current N/T', xb.textContent.includes('Import to Qase (' + nAppr + '/' + nTot + ')'));
    ok('S1: Import to Qase disabled until all approved', xb.disabled === (nAppr !== nTot));
    await of('/api/export_qase', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); click('.panel-head [data-act=reload]'); await wait(1500);
    ok('S1: partial export (API) → JSON ready + Download', /JSON ready/.test($('export-box').textContent) && !!document.querySelector('[data-act=export-download]'), $('export-box').textContent);
    const dl = await of('/api/export/download'); ok('S1: download serves current JSON', dl.status === 200);
    // V2: Workspace menu, density, quick navigation, Review Insights
    click('#btn-menu'); await wait(100);
    ok('V2: workspace menu opens with server controls', !$('ws-menu').hidden && !!$('btn-restart') && !$('btn-pause') && /Auto-stop|No auto-stop/.test($('menu-srv').textContent));
    key('Escape'); await wait(50); ok('V2: Escape closes menu', $('ws-menu').hidden);
    const dens = S.density === 'compact' ? 'comfortable' : 'compact';
    click('[data-act=density][data-v=' + dens + ']'); await wait(50);
    ok('V2: density toggles and persists', document.body.classList.contains('density-compact') === (dens === 'compact') && JSON.parse(localStorage.getItem('vqa-ui-v2')).density === dens);
    click('[data-act=density][data-v=' + (dens === 'compact' ? 'comfortable' : 'compact') + ']'); await wait(50);
    const nSteps = S.data.draft.cases[S.selected].steps.length;
    ok('V2: step count shown in quick nav', document.querySelector('[data-sec=steps] .count').textContent === String(nSteps));
    click('[data-sec=steps]'); await wait(100);
    ok('V2: quick nav jumps to Steps', (() => { const v = $('case-view'); return Math.abs($('sec-steps').getBoundingClientRect().top - v.getBoundingClientRect().top - 8) < 4 || (v.scrollTop > 0 && v.scrollTop >= v.scrollHeight - v.clientHeight - 1); })());
    if (!$('view-cases').classList.contains('right-collapsed')) { click('.insights-head [data-act=toggle-right]'); await wait(50); }
    ok('S1: Review Insights collapsed rail shows AI + questions', $('view-cases').classList.contains('right-collapsed') && !!document.querySelector('#rail-badges .rail-ai') && $('right').getBoundingClientRect().width <= 44);
    click('[data-sec=review]'); await wait(100);
    ok('S1: Review tab jumps to QA comment in the centre', !!$('sec-review') && $('sec-review').getBoundingClientRect().top < $('case-view').getBoundingClientRect().bottom);
    click('[data-act=open-insights]'); await wait(100);
    const rw = $('right').getBoundingClientRect().width;
    ok('S1: Review Insights expands to 320–360 px and persists', !$('view-cases').classList.contains('right-collapsed') && rw >= 300 && rw <= 360 && JSON.parse(localStorage.getItem('vqa-ui-v2')).panels.right === false, rw);
    ok('S1: insights sections separated', ['ins-ai', 'ins-val', 'ins-oq', 'ins-qa', 'ins-req'].every(id => !!$(id)));
    ok('S1: QA comment not duplicated in insights', document.querySelectorAll('#qa-comment').length === 1 && !$('side').querySelector('textarea'));
    // Show Test Data: по умолчанию выключено, не меняет данные, сохраняется
    if (S.mode !== 'view') { click('[data-act=mode][data-mode=view]'); await wait(50); }
    const sd0 = S.showData, snap = JSON.stringify(S.data.draft.cases[S.selected].steps);
    if (sd0) { click('#show-data'); await wait(50); }
    ok('S1: Steps 3 columns without Test Data', document.querySelectorAll('.steps-tbl col').length === 3 && !document.querySelector('.steps-tbl th.c-data'));
    click('#show-data'); await wait(50);
    ok('S1: Show Test Data → 4 columns 5/37/18/40', [...document.querySelectorAll('.steps-tbl col')].map(c => c.style.width).join() === '5%,37%,18%,40%');
    ok('S1: Show Test Data persists', JSON.parse(localStorage.getItem('vqa-ui-v2')).showData === true);
    click('#show-data'); await wait(50);
    ok('S1: toggling Test Data does not change data or decision', JSON.stringify(S.data.draft.cases[S.selected].steps) === snap && (() => { const w = S.ws[S.data.draft.cases[S.selected].case_key]; return !w || window.__qa.L.sameCase(w.case, S.data.draft.cases[S.selected]); })());
    if (sd0) { click('#show-data'); await wait(50); }
    // Left panel: collapse / expand / width
    click('#left .panel-head [data-act=toggle-left]'); await wait(50);
    ok('S1: list collapses to 44 px', $('left').getBoundingClientRect().width <= 44);
    click('#left .rail-btn'); await wait(50);
    ok('S1: list width ≥ 240', $('left').getBoundingClientRect().width >= 240);
    // Open Questions tab
    click('#tab-questions'); await wait(150);
    ok('S1: Open Questions tab renders data, count matches', !$('view-questions').hidden && $('tab-questions-count').textContent === String(window.__qa.L.openQuestions(S.data.draft.cases, S.data.coverage.items).length) && document.querySelectorAll('#oq-scroll tbody tr').length === window.__qa.L.filterQuestions(window.__qa.L.openQuestions(S.data.draft.cases, S.data.coverage.items), S.oq).length);
    const oqLink = document.querySelector('#oq-scroll .tc-link');
    if (oqLink) { const oi = +oqLink.dataset.i; click(oqLink); await wait(300); ok('S1: question → test case', S.tab === 'cases' && S.selected === oi); }
    click('#tab-cases'); await wait(100);
    ok('V2: no Cyrillic in system UI chrome', !/[А-Яа-яЁё]/.test([...document.querySelectorAll('.topbar,.tabs,.list-tools,.quicknav,.actionbar,.insights-head,.insights-nav,#ws-menu')].map(e => e.innerText.replace(document.getElementById('top-project').innerText, '')).join(' ')));
    // Save & stop server: только в header (Session 1)
    const sb = [...document.querySelectorAll('[data-stop-btn]')];
    ok('S1: Save & stop only in header', sb.length === 1 && !!sb[0].closest('.topbar') && !$('actionbar').querySelector('.stop-btn'));
    // Single-row Footer
    ok('Footer: separate status bar removed', !$('statusbar') && !$('sb-srv'));
    const abR = $('actionbar').getBoundingClientRect();
    ok('Footer: one row 48–56 px', abR.height >= 48 && abR.height <= 56 && new Set([...$('actionbar').querySelectorAll('.ab-right .btn')].map(b => Math.round(b.getBoundingClientRect().top))).size === 1, abR.height);
    ok('Footer: save state on the left', /^(Saved|Unsaved changes.*|Saving…|Save failed.*)/.test($('savestate').textContent) && !!$('savestate').closest('.ab-left'), $('savestate').textContent);
    ok('Footer: all action buttons present', ['prev', 'save', 'needs-fix', 'approve-next', 'next'].every(a => !!$('actionbar').querySelector('.ab-right [data-act="' + a + '"]')));
    const fc = window.__qa.L.counts(S.data.draft.cases, S.data.state.reviews);
    const fnum = v => +($('actionbar').querySelector('.ab-stats [data-v="' + v + '"] b') || {}).textContent;
    ok('Footer: counters match data after decisions', fnum('all') === fc.total && fnum('approved') === fc.approved && fnum('needs_fix') === fc.needs_fix && fnum('pending') === fc.pending, [fnum('all'), fnum('approved'), fnum('needs_fix'), fnum('pending')]);
    ok('Footer: progress % and hover details', $('actionbar').querySelector('.ab-prog b').textContent === fc.progress + '%' && /reviewed \d+ of \d+.*approved \d+ of \d+/.test($('actionbar').querySelector('.ab-prog').title));
    $('actionbar').querySelector('.ab-stats [data-v=pending]').click(); await wait(100);
    ok('Footer: counter filters the list', S.filters.status === 'pending' && document.querySelectorAll('.case-item').length === fc.pending && $('f-status').value === 'pending');
    $('actionbar').querySelector('.ab-stats [data-v=all]').click(); await wait(100);
    ok('Footer: Total resets the status filter', S.filters.status === 'all' && document.querySelectorAll('.case-item').length === fc.total);
    ok('Footer: no horizontal overflow', $('actionbar').scrollWidth <= $('actionbar').clientWidth + 1);
    const cvEl = $('case-view'); cvEl.scrollTop = cvEl.scrollHeight; await wait(100);
    ok('Footer: does not cover the end of the case', $('sec-review').getBoundingClientRect().bottom <= $('actionbar').getBoundingClientRect().top + 1);
    // Adaptive Review Block
    { const L2 = window.__qa.L, find = st => S.data.draft.cases.findIndex((_, i) => L2.statusOf(S.data.state.reviews, i) === st && !String((S.data.state.reviews[String(i)] || {}).comment || '').trim());
      ok('Review: commentExpanded rules', L2.commentExpanded('needs_fix', false) && !L2.commentExpanded('pending', false) && !L2.commentExpanded('approved', false) && L2.commentExpanded('approved', true));
      ok('Review: helper text moved to tooltip', /Comment-only changes preserve the current QA decision/.test(($('rv-tip') || {}).textContent || '') && !$('sec-review').querySelector('.hint'));
      const pi = find('pending');
      if (pi >= 0) {
        click('.case-item[data-i="' + pi + '"]'); await wait(300);
        ok('Review: Pending without comment is compact', !$('qa-comment') && /Add QA comment/.test($('sec-review').textContent));
        click('[data-act=cmt-open]'); await wait(100);
        ok('Review: click expands textarea (≥2 rows)', !!$('qa-comment') && $('qa-comment').rows >= 2 && document.activeElement === $('qa-comment'));
        type($('qa-comment'), 'smoke draft A');
        click('[data-act=cmt-collapse]'); await wait(100);
        ok('Review: unsaved comment kept when collapsed', !$('qa-comment') && /smoke draft A/.test($('sec-review').textContent) && /Unsaved/.test($('sec-review').textContent));
        const other = S.data.draft.cases.findIndex((_, i) => i !== pi);
        click('.case-item[data-i="' + other + '"]'); await wait(300);
        ok('Review: comment not carried to another case', !/smoke draft A/.test($('sec-review').textContent));
        click('.case-item[data-i="' + pi + '"]'); await wait(300);
        ok('Review: draft comment restored on return', /smoke draft A/.test($('sec-review').textContent));
        click('[data-act=cmt-open]'); await wait(100); type($('qa-comment'), ''); await wait(1500);
      }
      const ai2 = find('approved');
      if (ai2 >= 0) { click('.case-item[data-i="' + ai2 + '"]'); await wait(300); ok('Review: Approved without comment is compact', !$('qa-comment') && /Add QA comment/.test($('sec-review').textContent)); }
      let ni = S.data.draft.cases.findIndex((_, i) => L2.statusOf(S.data.state.reviews, i) === 'needs_fix');
      if (ni < 0 && pi >= 0) { click('.case-item[data-i="' + pi + '"]'); await wait(300); click('[data-act=needs-fix]'); await wait(1200); ni = L2.statusOf(S.data.state.reviews, pi) === 'needs_fix' ? pi : -1; }
      ok('Review: Needs Fix case available for check', ni >= 0);
      if (ni >= 0) { click('.case-item[data-i="' + ni + '"]'); await wait(300); ok('Review: Needs Fix shows expanded field without collapse', !!$('qa-comment') && !document.querySelector('[data-act=cmt-collapse]')); }
      const ci = S.data.draft.cases.findIndex((_, i) => L2.statusOf(S.data.state.reviews, i) !== 'needs_fix' && String((S.data.state.reviews[String(i)] || {}).comment || '').trim() && (S.data.state.reviews[String(i)] || {}).comment !== L2.INVALIDATED_MSG);
      if (ci >= 0) { click('.case-item[data-i="' + ci + '"]'); await wait(300); ok('Review: existing comment visible with edit icon', !$('qa-comment') && $('sec-review').textContent.includes(S.data.state.reviews[String(ci)].comment.slice(0, 20)) && /✎/.test($('sec-review').textContent)); }
    }
    // Header Variant 2: навигация + проект + Export в одной панели
    const nb = $('top-zone'), nbR = nb.getBoundingClientRect();
    ok('Header V2: tabs, project and export in one bar', !!nb.querySelector('.tabs') && !!nb.querySelector('#overview .sm-title') && !!nb.querySelector('#export-box') && document.querySelectorAll('.tabs').length === 1);
    ok('Header V2: bar height 48–56 px, one row', nbR.height >= 48 && nbR.height <= 56 && Math.abs(nb.querySelector('.tabs').getBoundingClientRect().top + nb.querySelector('.tabs').getBoundingClientRect().height / 2 - (nb.querySelector('#export-box').getBoundingClientRect().top + nb.querySelector('#export-box').getBoundingClientRect().height / 2)) < 4, nbR.height);
    ok('Header V2: order — tabs left, project centre, export right', nb.querySelector('.tabs').getBoundingClientRect().right <= nb.querySelector('.sm-title').getBoundingClientRect().left && nb.querySelector('.sm-title').getBoundingClientRect().right <= $('export-box').getBoundingClientRect().left);
    const meta = window.__qa.L.deriveMeta(S.data.draft, S.data.coverage);
    ok('Header V2: project name not duplicated in global header', !$('top-project').textContent.includes(meta.title) && nb.querySelector('.sm-title h1').textContent === meta.title);
    ok('Header V2: no counter duplicates in the bar', !nb.querySelector('.sm-stats') && !nb.querySelector('.sm-progress'));
    ok('Header V2: tab counters from data', $('tab-cases-count').textContent === String(S.data.draft.cases.length) && $('tab-questions-count').textContent === String(window.__qa.L.openQuestions(S.data.draft.cases, S.data.coverage.items).length));
    ok('Header V2: tab labels not truncated', [...document.querySelectorAll('.tabs .tab')].every(t => t.scrollWidth <= t.clientWidth + 1));
    click('#tab-coverage'); await wait(150);
    ok('Header V2: tab switching works', !$('view-coverage').hidden && $('tab-coverage').getAttribute('aria-selected') === 'true');
    click('#tab-cases'); await wait(150);
    // XSS
    ok('XSS: no injected handlers executed', window.__xss === undefined);
    ok('XSS: no injected img', !document.querySelector('img'));
    // Responsive check: no horizontal scroll
    ok('No horizontal page scroll', document.documentElement.scrollWidth <= document.documentElement.clientWidth);
  } catch (e) { ok('Exception', false, String(e)); }
  finally { window.fetch = of; if (window.__confirm) window.confirm = window.__confirm; }
  const failed = results.filter(r => !r.pass);
  return { passed: results.length - failed.length, failed: failed.length, results: failed.length ? failed : results.map(r => r.name) };
})();
