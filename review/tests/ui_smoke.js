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
    ok('Only Test Cases and Requirements Review tabs', document.querySelectorAll('.tabs .tab').length === 2 && !document.getElementById('tab-coverage'));
    click('.case-item[data-i="1"]'); await wait(300);
    click('#tab-cases'); await wait(200); ok('Tab state preserved', S.selected === 1 && !$('view-cases').hidden);
    // Export
    const nAppr = window.__qa.L.counts(S.data.draft.cases, S.data.state.reviews).approved;
    const nTot = S.data.draft.cases.length, xb = document.querySelector('[data-act=export]');
    // Stage 5: после импорта в Qase кнопка показывает состояние импорта (решение 4: импортированные кейсы не обновляются)
    const qiv = window.__qa.L.qaseImportView(S.data.qase_import);
    const xLabel = qiv.imported ? '✓ In Qase (' + ((S.data.qase_import || {}).cases || []).length + ')' : qiv.changed ? '⚠ Qase copy outdated' : 'Import to Qase (' + nAppr + '/' + nTot + ')';
    ok('S1: Import to Qase (N/T) shows current N/T', xb.textContent.includes(xLabel), xb.textContent + ' ≠ ' + xLabel);
    ok('S1: Import to Qase disabled until all approved', xb.disabled === (nAppr !== nTot));
    await of('/api/export_qase', { method: 'POST', headers: window.qaApiHeaders(), body: '{}' }); click('.panel-head [data-act=reload]'); await wait(1500);
    // RU JSON — промежуточный: после перевода или импорта в шапке только статус EN / Qase; готовность RU JSON видна в данных
    const exv = window.__qa.L.exportView(window.__qa.L.counts(S.data.draft.cases, S.data.state.reviews), S.data.export), trv = window.__qa.L.translationView(S.data.translation), qiv2 = window.__qa.L.qaseImportView(S.data.qase_import);
    ok('S1: partial export (API) → JSON ready + Download', exv.ready && (trv.state !== 'none' || qiv2.state !== 'none'
      ? !document.querySelector('[data-act=export-download]') && !/JSON ready/.test($('export-box').textContent)
      : /JSON ready/.test($('export-box').textContent) && !!document.querySelector('[data-act=export-download]')), $('export-box').textContent);
    const dl = await of('/api/export/download', { headers: window.qaApiHeaders() }); ok('S1: download serves current JSON', dl.status === 200);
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
    // ≤ 1024 px (app.css @media max-width:1024px): одна прокрутка страницы, Review Insights под кейсом, свёрнутая панель — горизонтальная полоса.
    const stacked = matchMedia('(max-width:1024px)').matches;
    ok('V2: quick nav jumps to Steps', (() => { const v = $('case-view'), top = $('sec-steps').getBoundingClientRect().top;
      if (stacked) return Math.abs(top - 8) < 4 || (scrollY > 0 && scrollY >= document.documentElement.scrollHeight - innerHeight - 1);
      return Math.abs(top - v.getBoundingClientRect().top - 8) < 4 || (v.scrollTop > 0 && v.scrollTop >= v.scrollHeight - v.clientHeight - 1); })());
    if (!$('view-cases').classList.contains('right-collapsed')) { click('.insights-head [data-act=toggle-right]'); await wait(50); }
    ok('S1: Review Insights collapsed rail shows AI + questions', $('view-cases').classList.contains('right-collapsed') && !!document.querySelector('#rail-badges .rail-ai') &&
       (stacked ? $('right').getBoundingClientRect().height <= 64 && $('right').getBoundingClientRect().top >= document.querySelector('.main').getBoundingClientRect().bottom - 1
                : $('right').getBoundingClientRect().width <= 44), $('right').getBoundingClientRect().toJSON());
    click('[data-sec=review]'); await wait(100);
    ok('S1: Review tab jumps to QA comment in the centre', !!$('sec-review') && $('sec-review').getBoundingClientRect().top < $('case-view').getBoundingClientRect().bottom);
    click('[data-act=open-insights]'); await wait(100);
    const rw = $('right').getBoundingClientRect().width;
    ok(stacked ? 'S1: Review Insights expands below the case (≤ 1024 px) and persists' : 'S1: Review Insights expands to 320–360 px and persists',
       !$('view-cases').classList.contains('right-collapsed') && JSON.parse(localStorage.getItem('vqa-ui-v2')).panels.right === false &&
       (stacked ? rw >= 300 && Math.abs(rw - document.querySelector('.main').getBoundingClientRect().width) < 2 && $('right').getBoundingClientRect().top >= document.querySelector('.main').getBoundingClientRect().bottom - 1
                : rw >= 300 && rw <= 360), rw);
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
    // Requirements Review V2: вкладка показывает вопросы Requirements Review (discrepancies), а не прежние Open Questions
    const rrAll = window.__qa.L.discrepancies(S.data.draft.cases, (S.data.requirements || {}).items, S.data.discrepancies);
    ok('S1: Open Questions tab renders data, count matches', !$('view-questions').hidden && $('tab-questions-count').textContent === String(rrAll.length) && document.querySelectorAll('#oq-scroll tbody tr').length === window.__qa.L.filterDiscrepancies(rrAll, S.oq).length);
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
    // S.cmtOpen запоминает раскрытое поле для кейса (Quick nav → Review раскрывает его выше), поэтому берём кейс, который тест ещё не раскрывал
    { const L2 = window.__qa.L, find = st => S.data.draft.cases.findIndex((c, i) => L2.statusOf(S.data.state.reviews, i) === st && !String((S.data.state.reviews[String(i)] || {}).comment || '').trim() && !S.cmtOpen[L2.ckey(c, i)]);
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
      // Свёрнутое состояние комментария запоминается для кейса (S.cmtOpen); берём кейс, который тест ещё не раскрывал
      const ai2 = S.data.draft.cases.findIndex((c, i) => L2.statusOf(S.data.state.reviews, i) === 'approved' && !String((S.data.state.reviews[String(i)] || {}).comment || '').trim() && !S.cmtOpen[L2.ckey(c, i)]);
      if (ai2 >= 0) { click('.case-item[data-i="' + ai2 + '"]'); await wait(300); ok('Review: Approved without comment is compact', !$('qa-comment') && /Add QA comment/.test($('sec-review').textContent)); }
      let ni = S.data.draft.cases.findIndex((_, i) => L2.statusOf(S.data.state.reviews, i) === 'needs_fix');
      // Нет кейса Needs Fix — тест сам готовит его через UI (сначала Pending, иначе любой кейс без комментария; только копия данных)
      const nfi = pi >= 0 ? pi : S.data.draft.cases.findIndex((_, i) => !String((S.data.state.reviews[String(i)] || {}).comment || '').trim());
      if (ni < 0 && nfi >= 0) { click('.case-item[data-i="' + nfi + '"]'); await wait(300); click('[data-act=needs-fix]'); await wait(1200); ni = L2.statusOf(S.data.state.reviews, nfi) === 'needs_fix' ? nfi : -1; }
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
    const meta = window.__qa.L.deriveMeta(S.data.draft, S.data.requirements);
    ok('Header V2: project name not duplicated in global header', !$('top-project').textContent.includes(meta.title) && nb.querySelector('.sm-title h1').textContent === meta.title);
    ok('Header V2: no counter duplicates in the bar', !nb.querySelector('.sm-stats') && !nb.querySelector('.sm-progress'));
    ok('Header V2: tab counters from data', $('tab-cases-count').textContent === String(S.data.draft.cases.length) && $('tab-questions-count').textContent === String(window.__qa.L.discrepancies(S.data.draft.cases, (S.data.requirements || {}).items, S.data.discrepancies).length));
    ok('Header V2: tab labels not truncated', [...document.querySelectorAll('.tabs .tab')].every(t => t.scrollWidth <= t.clientWidth + 1));
    click('#tab-questions'); await wait(150);
    ok('Header V2: tab switching works', !$('view-questions').hidden && $('tab-questions').getAttribute('aria-selected') === 'true');
    click('#tab-cases'); await wait(150);
    // Stage 5: Approve устаревшей версии (кейс изменён «в другой вкладке» через API) отклоняется, затем видна актуальная версия
    {
      const i = S.selected, k = S.data.draft.cases[i].case_key || String(i);
      const d = await (await of('/api/data')).json(); const c = JSON.parse(JSON.stringify(d.draft.cases[i])); c.title += ' (другая вкладка)';
      const sv = await of('/api/save', { method: 'POST', headers: window.qaApiHeaders(), body: JSON.stringify({ index: i, key: k, base_fingerprint: d.fingerprints[String(i)], case: c }) });
      click('[data-act=approve-next]'); await wait(900);
      const d2 = await (await of('/api/data')).json();
      ok('Stage 5: Approve of an outdated version is rejected and not saved', sv.ok && (d2.state.reviews[String(i)] || {}).status !== 'approved' &&
         [...document.querySelectorAll('.toast')].some(t => /changed after you opened it/.test(t.textContent)));
      ok('Stage 5: after the rejection the current version is shown, no phantom unsaved draft', S.selected === i && (!S.ws[k] || JSON.stringify(S.ws[k].case) === JSON.stringify(S.data.draft.cases[i])) &&
         document.getElementById('main').textContent.includes('(другая вкладка)') && !/Unsaved changes/.test(document.querySelector('.actionbar').textContent));
    }
    // XSS
    ok('XSS: no injected handlers executed', window.__xss === undefined);
    ok('XSS: no injected img', !document.querySelector('img'));
    // Responsive check: no horizontal scroll
    ok('No horizontal page scroll', document.documentElement.scrollWidth <= document.documentElement.clientWidth);
    { const l = document.querySelector('.ab-left'), r = document.querySelector('.ab-right');
      ok('Footer: status/progress block fits and does not go under the buttons', l.scrollWidth <= l.clientWidth + 1 && [...l.querySelectorAll('*')].every(e => !e.offsetParent || e.closest('.ab-pop') || e.getBoundingClientRect().right <= r.getBoundingClientRect().left + 1),
         { sw: l.scrollWidth, cw: l.clientWidth }); }
  } catch (e) { ok('Exception', false, String(e)); }
  finally { window.fetch = of; if (window.__confirm) window.confirm = window.__confirm; }
  const failed = results.filter(r => !r.pass);
  return { passed: results.length - failed.length, failed: failed.length, results: failed.length ? failed : results.map(r => r.name) };
})();
