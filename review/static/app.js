/* Valetax QA Workspace — Dashboard UI (V2). API-контракт review/server.py не меняется.
   Принципы: AI recommends, QA decides; решение QA сохраняется только явным действием;
   автосохранение пишет черновик в output/review_session.json (не в cases.json и не в решения);
   localStorage — только настройки интерфейса и аварийная копия, не подтверждение сохранения.
   Системные тексты интерфейса — на английском; содержимое кейсов не переводится. */
(function () {
  'use strict';
  const L = window.QALogic, esc = L.esc, $ = id => document.getElementById(id);
  const UI_KEY = 'vqa-ui-v2', UI_KEY_V1 = 'vqa-ui-v1', BACKUP_KEY = 'vqa-backup-v1';
  const LEFT_W = { def: 300, min: 240, max: 480 };
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* storage недоступен — работаем без него */ } },
  };

  const S = {
    data: null, selected: 0, tab: 'cases', mode: 'view', home: true,
    filters: { q: '', status: 'all', priority: 'all', ba: 'all' },
    ws: {},          // рабочие копии по case_key: {case, comment, restored}
    drafts: {},      // черновики, подтверждённые сервером (review_session.json)
    autosaved: {},   // case_key → payload последнего успешного автосохранения
    panels: { left: false, right: true },    // false = развернута; Review Insights при первом открытии свёрнута (ТЗ п.8)
    leftW: LEFT_W.def, showData: false,      // ширина списка и «Show Test Data» (по умолчанию выключено) — UI preferences
    sections: { description: true, preconditions: false, postconditions: false },
    oq: { q: '', kind: 'open' }, cmtOpen: {}, rqOpen: {}, rqEdit: {}, stopping: false, exporting: false, translating: false, autoExport: 0,
    density: 'comfortable', overviewHidden: false,
    busy: false, save: { state: 'idle' },
    qf: { starting: false, req: {}, view: {}, full: false, hide: {}, runs: {}, loading: {} }, // Fix with AI (Stage 6.2): только UI; состояние — с сервера
    collapsedSuites: {},  // {имя сьюта: true} — свёрнутые группы в списке кейсов (UI preference)
    pausedView: false, stopped: false, restarting: false, loaded: false, loadError: '',
  };

  // ---------------- Pretty selects ----------------
  // Native macOS menus cannot be styled consistently. Keep the real <select> as the data/form contract,
  // and mirror it with an accessible Dashboard-styled listbox.
  const selectTone = (id, value) => {
    const v = String(value || '').toLowerCase();
    if (id.includes('status') || ['approved', 'pending', 'needs_fix', 'actual', 'draft', 'deprecated', 'ai-reviewed'].includes(v))
      return ({ approved: 'green', actual: 'green', pending: 'grey', draft: 'violet', needs_fix: 'red', deprecated: 'grey', 'ai-reviewed': 'violet' })[v] || 'grey';
    if (id.includes('priority') || ['high', 'medium', 'low', 'undefined'].includes(v))
      return ({ high: 'red', medium: 'amber', low: 'blue', undefined: 'grey', all: 'grey' })[v] || 'grey';
    if (id.includes('story')) return v === 'all' ? 'violet' : 'blue';
    if (id.includes('layer')) return 'blue';
    if (id.includes('level')) return 'violet';
    return 'neutral';
  };
  function closePrettySelects(except) {
    document.querySelectorAll('.pretty-select.open').forEach(w => {
      if (w === except) return;
      w.classList.remove('open');
      const b = w.querySelector('.ps-trigger'), m = w.querySelector('.ps-menu');
      if (b) b.setAttribute('aria-expanded', 'false');
      if (m) m.hidden = true;
    });
  }
  function enhanceSelect(sel) {
    if (!sel || sel.dataset.pretty === '1') return;
    sel.dataset.pretty = '1';
    const wrap = document.createElement('div'); wrap.className = 'pretty-select';
    sel.parentNode.insertBefore(wrap, sel); wrap.appendChild(sel);
    sel.classList.add('ps-native'); sel.tabIndex = -1; sel.setAttribute('aria-hidden', 'true');
    const trigger = document.createElement('button'); trigger.type = 'button'; trigger.className = 'ps-trigger'; trigger.setAttribute('aria-haspopup', 'listbox'); trigger.setAttribute('aria-expanded', 'false');
    const menu = document.createElement('div'); menu.className = 'ps-menu'; menu.setAttribute('role', 'listbox'); menu.hidden = true;
    wrap.append(trigger, menu);
    const sync = () => {
      const opts = [...sel.options], current = opts.find(o => o.value === sel.value) || opts[0];
      trigger.innerHTML = '<span class="ps-dot ' + selectTone(sel.id, current && current.value) + '"></span><span class="ps-label">' + esc(current ? current.textContent : '—') + '</span><span class="ps-chevron" aria-hidden="true"></span>';
      menu.innerHTML = '';
      opts.forEach((o, index) => {
        const item = document.createElement('button'); item.type = 'button'; item.className = 'ps-option'; item.setAttribute('role', 'option'); item.setAttribute('aria-selected', String(o.value === sel.value)); item.disabled = o.disabled;
        item.innerHTML = '<span class="ps-dot ' + selectTone(sel.id, o.value) + '"></span><span class="ps-label">' + esc(o.textContent) + '</span><span class="ps-check" aria-hidden="true">✓</span>';
        item.addEventListener('click', e => { e.stopPropagation(); if (o.disabled) return; sel.value = o.value; sel.dispatchEvent(new Event('change', { bubbles: true })); closePrettySelects(); menu.hidden = true; sync(); trigger.focus(); });
        item.addEventListener('mousemove', () => { menu.querySelectorAll('.kbd').forEach(x => x.classList.remove('kbd')); item.classList.add('kbd'); });
        item.dataset.index = index; menu.appendChild(item);
      });
    };
    // Прокрутка только внутри меню: scrollIntoView сдвигал по горизонтали всю панель списка (меню шире колонки фильтра).
    const reveal = el => { if (!el) return; const t = el.offsetTop, b = t + el.offsetHeight; if (t < menu.scrollTop) menu.scrollTop = t; else if (b > menu.scrollTop + menu.clientHeight) menu.scrollTop = b - menu.clientHeight; };
    const setOpen = on => { closePrettySelects(on ? wrap : null); wrap.classList.toggle('open', on); trigger.setAttribute('aria-expanded', String(on)); menu.hidden = !on; if (on) { const cur = menu.querySelector('[aria-selected=true]'); if (cur) { cur.classList.add('kbd'); reveal(cur); } } };
    trigger.addEventListener('click', e => { e.stopPropagation(); setOpen(!wrap.classList.contains('open')); });
    trigger.addEventListener('keydown', e => {
      if (e.key === 'Escape') { setOpen(false); return; }
      if (!['ArrowDown', 'ArrowUp', 'Home', 'End', 'Enter', ' '].includes(e.key)) return;
      e.preventDefault(); if (!wrap.classList.contains('open')) { setOpen(true); return; }
      const items = [...menu.querySelectorAll('.ps-option:not(:disabled)')], cur = menu.querySelector('.ps-option.kbd') || menu.querySelector('[aria-selected=true]'); let i = Math.max(0, items.indexOf(cur));
      if (e.key === 'Enter' || e.key === ' ') { (cur || items[0]).click(); return; }
      i = e.key === 'Home' ? 0 : e.key === 'End' ? items.length - 1 : Math.max(0, Math.min(items.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)));
      items.forEach(x => x.classList.remove('kbd')); if (items[i]) { items[i].classList.add('kbd'); reveal(items[i]); }
    });
    sel.addEventListener('change', sync); sync();
  }
  const enhanceSelects = root => (root || document).querySelectorAll('select.select').forEach(enhanceSelect);
  document.addEventListener('click', () => closePrettySelects());
  new MutationObserver(records => records.forEach(r => r.addedNodes.forEach(n => { if (n.nodeType === 1) { if (n.matches && n.matches('select.select')) enhanceSelect(n); enhanceSelects(n); } }))).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener('DOMContentLoaded', () => enhanceSelects(document));

  // ---------------- API ----------------
  // Защита локального API (аудит 2026-12-05): каждый запрос несёт CSRF-токен сервера и ID фичи, которую показывает вкладка.
  // Сервер отклоняет запрос, если фичу переключили в другой вкладке (409 job_mismatch) или токен устарел (403 csrf — токен
  // перечитывается и запрос повторяется один раз; так бывает после запуска сервера заново).
  let csrfToken = null;
  async function ensureCsrf(force) {
    if (csrfToken && !force) return;
    const r = await fetch('/api/csrf', { cache: 'no-store' });
    const j = await r.json(); csrfToken = j.token || null;
  }
  const activeJob = () => (S.data && S.data.active_job) || null;
  function apiHeaders() {
    const h = { 'Content-Type': 'application/json' };
    if (csrfToken) h['X-QA-CSRF'] = csrfToken;
    if (activeJob()) h['X-QA-Job'] = activeJob();
    return h;
  }
  window.qaApiHeaders = apiHeaders; // для ручных smoke-скриптов (ui_smoke.js, qf_smoke.js)
  async function api(path, body, retried) {
    if (body) await ensureCsrf();
    const r = await fetch('/api/' + path, { method: body ? 'POST' : 'GET', headers: apiHeaders(), body: body ? JSON.stringify(body) : undefined, cache: 'no-store' });
    if (r.status === 403 && body && !retried) {
      let e = {}; try { e = await r.clone().json(); } catch (x) { /* не JSON */ }
      if (e.csrf) { await ensureCsrf(true); return api(path, body, true); }
    }
    let j = {};
    try { j = await r.json(); } catch (e) { /* не JSON */ }
    if (!r.ok) { const err = new Error(j.error || ('HTTP ' + r.status)); err.data = j; err.status = r.status; throw err; } // data.errors — подробности для toast
    return j;
  }
  let queue = Promise.resolve();
  function enqueue(fn) { const p = queue.then(fn); queue = p.catch(() => {}); return p; } // записи строго по очереди — без гонок черновика и сохранения

  // ---------------- Данные ----------------
  const cases = () => (S.data && S.data.draft && S.data.draft.cases) || [];
  const reviews = () => (S.data && S.data.state && S.data.state.reviews) || {};
  const keyOf = i => L.ckey(cases()[i], i);
  const indexOfKey = k => cases().findIndex((c, i) => L.ckey(c, i) === k);
  const statusOf = i => L.statusOf(reviews(), i);
  const review = i => reviews()[String(i)] || {};
  const fpOf = i => ((S.data && S.data.fingerprints) || {})[String(i)]; // версия кейса на сервере (case_fingerprint), Stage 5
  const stale = i => { const w = peek(i); return !!(w && w.base && fpOf(i) && w.base !== fpOf(i) && caseDirty(i)); };
  const invalidated = i => review(i).status === 'pending' && review(i).comment === L.INVALIDATED_MSG;
  const savedComment = i => (invalidated(i) ? '' : String(review(i).comment ?? ''));
  const backups = () => store.get(BACKUP_KEY, {});
  // Локальное время в формате сервера (now_iso: YYYY-MM-DDTHH:MM:SS), чтобы сравнивать свежесть браузерной копии и серверного черновика.
  const localIso = () => { const d = new Date(), p = n => String(n).padStart(2, '0'); return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + 'T' + p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds()); };
  function putBackup(k, p, base) { const b = backups(), w = S.ws[k]; b[k] = { case: p.case, comment: p.comment, base, base_fp: w && w.base, at: localIso() }; store.set(BACKUP_KEY, b); }
  function dropBackup(k) { const b = backups(); if (k in b) { delete b[k]; store.set(BACKUP_KEY, b); } }

  function work(i = S.selected) {
    const c = cases()[i]; if (!c) return null;
    const k = keyOf(i);
    if (!S.ws[k]) {
      const d = S.drafts[k], b = backups()[k];
      let src = null;
      const bOk = b && b.base === L.caseHash(c);
      // Берём более свежую копию: браузерная появляется, когда сервер был недоступен и черновик не записался.
      if (bOk && (!d || String(b.at || '') > String(d.saved_at || ''))) src = { case: b.case, comment: b.comment, at: b.at, origin: 'browser' };
      else if (d) src = { case: d.case, comment: d.comment, at: d.saved_at, origin: 'server' };
      S.ws[k] = {
        case: L.clone(src && src.case ? Object.assign({}, src.case, { case_key: c.case_key }) : c),
        comment: src && src.comment != null ? String(src.comment) : savedComment(i),
        restored: src ? { at: src.at, origin: src.origin } : null,
        // версия, от которой начата правка: сервер отклонит Save, если кейс с тех пор изменился (другая вкладка, BA Update)
        base: (src && src.origin === 'server' && d.base_fingerprint) || (src && src.origin === 'browser' && b.base_fp) || fpOf(i),
      };
      if (src && src.origin === 'server' && dirty(i)) S.autosaved[k] = JSON.stringify(payload(i)); // черновик уже на сервере
    }
    return S.ws[k];
  }
  const peek = i => S.ws[keyOf(i)];
  const caseDirty = (i = S.selected) => { const w = peek(i); return !!w && !L.sameCase(w.case, cases()[i]); };
  const commentDirty = (i = S.selected) => { const w = peek(i); return !!w && String(w.comment ?? '') !== savedComment(i); };
  const dirty = (i = S.selected) => !!cases()[i] && (caseDirty(i) || commentDirty(i));
  const dirtyIndexes = () => cases().map((_, i) => i).filter(i => dirty(i));
  const hasDraft = i => !!S.drafts[keyOf(i)];
  const stepCount = c => (Array.isArray(c && c.steps) ? c.steps.length : 0);
  const plural = (n, w) => n + ' ' + w + (n === 1 ? '' : 's');

  async function reload() {
    const d = await api('data');
    // Рабочая копия — правка QA, только если она отличалась от версии, на которой открыта (проверка до замены данных).
    // Иначе после изменения кейса в другой вкладке / BA Update старая копия выглядела бы как «Unsaved changes» QA.
    const own = new Set(Object.keys(S.ws).filter(k => { const i = indexOfKey(k); return i >= 0 && dirty(i); }));
    S.data = d; S.drafts = Object.assign({}, (d.session && d.session.drafts) || {});
    for (const k of Object.keys(S.ws)) { const i = indexOfKey(k); if (i < 0 || !own.has(k) || !dirty(i)) delete S.ws[k]; }
    if (S.selected >= cases().length) S.selected = Math.max(0, cases().length - 1);
  }

  // ---------------- UI prefs (только удобство) ----------------
  function persistUi() {
    store.set(UI_KEY, { selectedKey: cases()[S.selected] ? keyOf(S.selected) : null, tab: S.tab, filters: S.filters, panels: S.panels, density: S.density, overviewHidden: S.overviewHidden,
      leftW: S.leftW, showData: S.showData, sections: S.sections, oq: S.oq, home: S.home, collapsedSuites: S.collapsedSuites });
  }
  function restoreUi() {
    // v2: новые настройки панелей. Из v1 переносятся только фильтры, вкладка и плотность — Review Insights при первом открытии свёрнута.
    let u = store.get(UI_KEY, null);
    if (!u) { const v1 = store.get(UI_KEY_V1, {}); u = { selectedKey: v1.selectedKey, tab: v1.tab, filters: v1.filters, density: v1.density, overviewHidden: v1.overviewHidden }; }
    if (typeof u.leftW === 'number') S.leftW = Math.min(LEFT_W.max, Math.max(LEFT_W.min, u.leftW));
    S.showData = u.showData === true;
    if (u.sections) Object.assign(S.sections, u.sections);
    if (u.collapsedSuites && typeof u.collapsedSuites === 'object') S.collapsedSuites = { ...u.collapsedSuites };
    if (u.oq) S.oq = L.reqFilter(u.oq);
    // В списке кейсов только фильтры Review status и Priority: поиск и BA Changes убраны — сохранённые значения сбрасываются,
    // иначе список фильтровался бы незаметно, без видимого поля.
    if (u.filters) Object.assign(S.filters, u.filters, { q: '', ba: 'all' });
    if (u.panels) Object.assign(S.panels, u.panels);
    if (u.density === 'compact' || u.density === 'comfortable') S.density = u.density;
    S.overviewHidden = !!u.overviewHidden;
    if (u.tab === 'questions') S.tab = u.tab;
    // Обновление страницы внутри фичи оставляет в ней (активная фича хранится на сервере в jobs/active.json).
    if (u.home === false) S.home = false;
    return u;
  }

  // ---------------- Toasts ----------------
  function toast(msg, kind = 'info', ms = 4500, host = 'toasts') {
    const t = document.createElement('div');
    t.className = 'toast ' + kind; t.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    t.innerHTML = '<span style="flex:1">' + esc(msg) + '</span><button aria-label="Close">×</button>';
    t.querySelector('button').onclick = () => t.remove();
    const box = $(host) || $('toasts');
    box.appendChild(t);
    // Тосты решений QA (Approved / Needs Fix) при быстром ревью не копятся: на экране не больше 3, самый старый убирается.
    if (box.id === 'case-toasts') while (box.children.length > 3) box.firstElementChild.remove();
    if (ms) setTimeout(() => t.remove(), ms);
  }

  // ---------------- Save state ----------------
  function computeSave() {
    if (S.save.state === 'failed' || S.save.state === 'saving') return S.save;
    const i = S.selected;
    if (!cases()[i] || !dirty(i)) return dirtyIndexes().length ? { state: 'draft', other: true } : { state: 'saved' };
    if (S.autosaved[keyOf(i)] === JSON.stringify(payload(i))) return { state: 'draft', at: (S.drafts[keyOf(i)] || {}).saved_at };
    return { state: 'unsaved' };
  }
  function renderSaveState() {
    drawStatusbar();
    const el = $('savestate'); if (!el) return;
    const s = computeSave();
    const label = {
      saved: 'Saved',
      unsaved: 'Unsaved changes',
      saving: 'Saving…',
      draft: s.other ? 'Unsaved changes in ' + plural(dirtyIndexes().length, 'other case') : 'Unsaved changes · draft kept' + (s.at ? ' ' + String(s.at).slice(11, 16) : ''),
      failed: 'Save failed',
    }[s.state] || '';
    const tip = {
      saved: 'All changes saved — everything is stored on the server.',
      unsaved: 'Changes are not stored yet. A draft is autosaved in about 1 second.',
      saving: 'Writing to the server…',
      draft: s.other ? 'Other test cases have edits that are not applied yet. Drafts are stored on the server (output/review_session.json) and survive a reload.' : 'Draft is stored on the server (output/review_session.json) and survives a reload. Click Save changes to apply it to the test case.',
      failed: 'Write error: ' + (s.error || '') + '. A copy is kept in this browser only.',
    }[s.state] || '';
    if (s.state === 'failed' && srv.state !== 'on') { el.className = 'savestate failed'; el.title = 'The server is not running. Your edits are kept in this browser and are saved automatically when the server is back.'; el.innerHTML = '<span class="ind" aria-hidden="true"></span><span>Server stopped · edits kept in browser</span>'; const sv0 = $('btn-save'); if (sv0) sv0.disabled = true; return; }
    el.className = 'savestate ' + (s.state === 'draft' ? 'unsaved' : s.state); el.title = tip;
    el.innerHTML = '<span class="ind" aria-hidden="true"></span><span>' + esc(label) + '</span>' + (s.state === 'failed' ? ' <button class="btn sm" data-act="retry-save">Retry</button>' : '');
    const sv = $('btn-save'); if (sv) sv.disabled = S.busy || !dirty();
  }
  const setSave = (state, extra) => { S.save = Object.assign({ state }, extra || {}); renderSaveState(); };

  // ---------------- Автосохранение черновика ----------------
  let autoTimer = null;
  function payload(i) {
    const w = peek(i);
    return { index: i, key: keyOf(i), base_fingerprint: w && w.base, case: caseDirty(i) ? L.normalizeCase(w.case) : null, comment: String((w && w.comment) ?? ''), auto: true };
  }
  function scheduleAutosave() { clearTimeout(autoTimer); const i = S.selected; autoTimer = setTimeout(() => autosave(i), 1200); }
  async function autosave(i = S.selected) {
    clearTimeout(autoTimer); autoTimer = null;
    if (!cases()[i]) return true;
    const k = keyOf(i);
    if (!dirty(i)) {
      if (S.drafts[k]) { try { await enqueue(() => api('autosave', { index: i, clear: true, auto: true })); delete S.drafts[k]; delete S.autosaved[k]; } catch (e) { /* черновик останется */ } }
      dropBackup(k); if (S.save.state === 'failed') S.save = { state: 'idle' }; renderSaveState(); renderList(); return true;
    }
    const p = payload(i), ps = JSON.stringify(p);
    if (S.autosaved[k] === ps) return true;
    setSave('saving');
    try {
      const r = await enqueue(() => api('autosave', p));
      S.drafts[k] = { case: p.case, comment: p.comment, saved_at: r.saved_at }; S.autosaved[k] = ps; dropBackup(k);
      S.save = { state: 'idle' }; renderSaveState(); markListItem();
      return true;
    } catch (e) {
      putBackup(k, p, L.caseHash(cases()[i]));
      setSave('failed', { error: e.message, retry: () => autosave(i) });
      return false;
    }
  }
  function onEdit() { renderSaveState(); scheduleAutosave(); markListItem(); renderValidation(); renderActions(); renderQuicknav(); qfSyncButton(); }

  // ---------------- Явное сохранение ----------------
  async function flush(i) {
    const k = keyOf(i), w = peek(i);
    let res = { changed: false };
    if (caseDirty(i)) res = await enqueue(() => api('save', { index: i, key: k, base_fingerprint: w.base, case: L.normalizeCase(w.case), comment: String(w.comment ?? '') }));
    else if (commentDirty(i)) await enqueue(() => api('comment', { index: i, key: k, comment: String(w.comment ?? '') }));
    delete S.ws[k]; delete S.drafts[k]; delete S.autosaved[k]; dropBackup(k);
    return res;
  }
  async function flushAll() { for (const i of dirtyIndexes()) await flush(i); }

  async function saveChanges() {
    if (S.busy) return;
    const i = S.selected;
    if (qfRunningHere(i)) { toast('Fix with AI is running for this test case. Wait until it finishes.', 'error'); return; }
    if (!dirty(i)) { toast('Nothing to save.'); return; }
    S.busy = true; clearTimeout(autoTimer); setSave('saving');
    try {
      const r = await flush(i);
      delete S.cmtOpen[keyOf(i)]; // сохранено — при Pending / Approved поле сворачивается и показывает текст
      await reload();
      S.save = { state: 'idle' };
      toast(r.changed ? 'Changes saved. The test case needs a new QA decision.' : 'Changes saved.', 'success');
    } catch (e) {
      const w = peek(i); if (w) putBackup(keyOf(i), payload(i), L.caseHash(cases()[i]));
      if (e.status === 409) { S.save = { state: 'idle' }; try { await reload(); } catch (e2) { /* */ } toast('Not saved. ' + e.message, 'error', 12000); }
      else {
        S.save = { state: 'failed', error: e.message, retry: saveChanges };
        toast('Save failed: ' + e.message + '. Your edits are kept.', 'error', 8000);
      }
    } finally { S.busy = false; render(); }
  }

  // ---------------- Решение QA ----------------
  async function decide(status, advance) {
    if (S.busy) return;
    const i = S.selected, k = keyOf(i), w = work(i);
    if (qfRunningHere(i)) { toast('Fix with AI is running for this test case. Approve or Needs Fix after it finishes.', 'error'); return; }
    const order = L.filterCases(cases(), reviews(), S.filters, baData());
    if (status === 'approved') {
      const errs = L.validCase(L.normalizeCase(w.case));
      if (errs.length) { toast('Cannot approve: ' + errs.join('; '), 'error', 8000); return; }
    }
    S.busy = true; clearTimeout(autoTimer); setSave('saving'); renderActions();
    try {
      // Решение относится к версии, которую видит QA: после своего Save — к сохранённой, иначе — к загруженной (Stage 5)
      let fp = fpOf(i);
      const seen = statusOf(i);
      if (caseDirty(i)) fp = (await enqueue(() => api('save', { index: i, key: k, base_fingerprint: w.base, case: L.normalizeCase(w.case), comment: String(w.comment ?? '') }))).fingerprint;
      await enqueue(() => api('decision', { index: i, key: k, fingerprint: fp, seen_status: caseDirty(i) ? undefined : seen, status, comment: String(w.comment ?? '') }));
      delete S.ws[k]; delete S.drafts[k]; delete S.autosaved[k]; dropBackup(k); delete S.cmtOpen[k];
      await reload();
      S.save = { state: 'idle' }; S.pausedView = false;
      const label = L.STATUS_LABEL[status];
      if (advance) {
        const n = L.neighbor(order, i, 1);
        if (n != null) { toast(label + ' saved. Next test case opened.', 'success', 2000, 'case-toasts'); openCase(n); resetScroll(); }
        else toast(label + ' saved. This is the last test case in the list.', 'success', 2000, 'case-toasts');
      } else toast(label + ' — QA decision saved.', 'success', 2000, 'case-toasts');
    } catch (e) {
      try { await reload(); } catch (e2) { /* сервер недоступен */ }
      if (e.status === 409) { S.save = { state: 'idle' }; toast('Decision not saved. ' + e.message, 'error', 12000); }
      else {
        S.save = { state: 'failed', error: e.message, retry: () => decide(status, advance) };
        toast('Decision not saved: ' + e.message + '. The test case was not switched.', 'error', 9000);
      }
    } finally { S.busy = false; render(); }
  }

  // ---------------- Навигация ----------------
  function openCase(i) {
    if (!cases()[i]) return;
    S.selected = i; S.tab = 'cases'; S.pausedView = false;
    const w = work(i);
    S.mode = w.restored && caseDirty(i) ? 'edit' : 'view';
    persistUi();
  }
  function resetScroll() { const sc = $('case-view'); if (sc) { ignoreScrollUntil = Date.now() + 300; sc.scrollTop = 0; } const sd = $('side'); if (sd) sd.scrollTop = 0; }
  async function selectCase(i, opts = {}) {
    if (!cases()[i]) return;
    { const s = L.suiteOf(cases()[i]); if (S.collapsedSuites[s]) { delete S.collapsedSuites[s]; persistUi(); renderList(); } } // переход к кейсу свёрнутого сьюта раскрывает его
    if (i === S.selected && S.tab === 'cases') return;
    const prev = S.selected;
    if (cases()[prev] && dirty(prev)) {
      const ok = await autosave(prev);
      if (!ok && !(await confirmDialog({ title: 'Switch test case?', icon: 'check', warn: 'The draft could not be stored on the server.', note: 'A copy is kept in this browser only.', confirmLabel: 'Switch anyway' }))) return;
    }
    openCase(i); render(); resetScroll();
    if (opts.focusMain) $('main').focus({ preventScroll: true });
    const item = document.querySelector('.case-item[data-i="' + i + '"]'); if (item) item.scrollIntoView({ block: 'nearest' });
  }
  function step(dir) {
    const order = L.filterCases(cases(), reviews(), S.filters, baData());
    const n = L.neighbor(order, S.selected, dir);
    if (n == null) { toast(dir > 0 ? 'This is the last test case in the list.' : 'This is the first test case in the list.'); return; }
    selectCase(n);
  }
  function setTab(t) {
    S.tab = t; persistUi(); renderTabs();
    if (t === 'questions') renderQuestions(); else { renderMain(); renderSide(); }
  }

  // ---------------- Render: header + overview ----------------
  const TABS = ['cases', 'questions']; // порядок = порядок вкладок в шапке (стрелки ← →)
  function renderTabs() {
    TABS.forEach(t => { $('view-' + t).hidden = S.tab !== t; $('tab-' + t).setAttribute('aria-selected', S.tab === t); $('tab-' + t).tabIndex = S.tab === t ? 0 : -1; });
    document.body.classList.toggle('tab-questions', S.tab === 'questions');
  }
  function renderOverview() {
    const cs = cases(), c = L.counts(cs, reviews()), meta = L.deriveMeta(S.data && S.data.draft, S.data && S.data.requirements);
    const pg = L.progress(cs, reviews()), ex = L.exportView(c, S.data.export);
    // Global Header: только Phase — название проекта показывается в центре объединённой панели (без дублирования)
    $('top-project').innerHTML = meta.subtitle ? '<span class="tp-phase">' + esc(meta.subtitle) + '</span>' : '';
    $('top-project').hidden = !meta.subtitle;
    const ids = [...meta.ba, ...meta.stories];
    const title = meta.title || 'Test case review';
    const w = n => (c.total ? (n / c.total) * 100 : 0).toFixed(2) + '%';
    const stat = (cls, label, n) => '<div class="sm-stat ' + cls + '"><small>' + label + '</small><b>' + n + '</b></div>';
    // Счётчики Total / Approved / Needs Fix / Pending и Review progress — в нижней панели (Single-row Footer); здесь не дублируются
    // V5: карточка фичи — иконка, название, число кейсов и счётчики статусов (кликабельны: фильтруют список).
    const f = S.filters.status;
    const chip = (v, label, n, ico) => '<button class="fc-chip ' + v + '" data-act="stat-filter" data-v="' + v + '" aria-pressed="' + (f === v) + '" title="' + label + ': ' + n + ' — show only ' + label + ' test cases" aria-label="' + label + ' ' + n + '"><span class="fc-ico" aria-hidden="true">' + ico + '</span><span class="fc-l">' + label + '</span> <b>' + n + '</b></button>';
    $('overview').innerHTML =
      '<span class="fc-logo" aria-hidden="true"><svg viewBox="0 0 24 24" width="22" height="22"><path d="M12 2 2 7l10 5 10-5-10-5Z" fill="currentColor" opacity=".95"/><path d="m2 12 10 5 10-5M2 17l10 5 10-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg></span>' +
      '<div class="sm-title"><h1 title="' + esc([title, meta.subtitle].filter(Boolean).join(' / ')) + '">' + esc(title) + '</h1>' +
        '<div class="sm-ids">' + (ids.length ? ids.map(esc).join(' · ') : '<span class="muted">No BA / US IDs in data</span>') + '</div></div>' +
      '<div class="fc-stats" role="group" aria-label="Review status">' +
        '<button class="fc-total" data-act="stat-filter" data-v="all" aria-pressed="' + (f === 'all') + '" title="Show all test cases">' + plural(c.total, 'test case') + '</button>' +
        chip('approved', 'Approved', c.approved, '✓') + chip('pending', 'Pending', c.pending, '◌') + chip('needs_fix', 'Needs Fix', c.needs_fix, '!') + '</div>' +
      '<div class="sm-export" id="export-box">' + exportHtml(c, ex) + '</div>';
    $('tab-cases-count').textContent = c.total;
    $('tab-questions-count').textContent = questions().length;
    renderWhere();
  }
  // Рабочая папка (job) ≠ suite_path ≠ папка в Qase; прогресс генерации порциями и причина, почему ревью/экспорт недоступны.
  function activeJobRow() { return ((S.data && S.data.jobs) || []).find(j => j.id === (S.data && S.data.active_job)) || null; }
  function currentQaseFolder() {
    const q = (S.data && S.data.qase_import) || {};
    return L.qaseFolder(activeJobRow(), defaultFeatureTitle(), (q.cases || []).length || q.state === 'running' || q.state === 'failed' ? q : null);
  }
  function renderWhere() {
    const el = $('where-strip'); if (!el) return;
    const job = activeJobRow(), wf = L.workingFolder(job, S.data && S.data.draft), qf = currentQaseFolder(), g = L.generationView(S.data && S.data.generation);
    const sp = wf.suitePath.join(' / ');
    const row1 = '<div class="ws-row">' +
      '<span title="The workspace on this computer (jobs/&lt;ID&gt;/). It is not a folder in Qase.">Working folder: <b>' + esc(wf.legacy ? 'legacy (work/ + output/)' : wf.id) + '</b>' +
        (wf.title && wf.title !== wf.id ? ' — ' + esc(wf.title) : '') + (wf.fromSuitePath ? ' <span class="ws-mark">(name taken from suite_path)</span>' : '') + '</span>' +
      (sp ? '<span title="suite_path names the working folder only. It is not created in Qase.">suite_path: ' + esc(sp) + ' <span class="ws-mark">(working folder only, not created in Qase)</span></span>' : '') +
      '<span>Qase folder: ' + (qf.url ? '<a href="' + esc(qf.url) + '" target="_blank" rel="noopener">' + esc(qf.path) + ' ↗</a>' : '<b>' + esc(qf.path) + '</b>') +
        (qf.planned ? ' <span class="ws-mark">(planned — the name is confirmed in Import to Qase)</span>' : '') + '</span></div>';
    let row2 = '';
    if (g) {
      row2 = '<div class="ws-row"><span class="gen ' + g.tone + '">' + esc(g.label) + '</span>' + g.parts.map(p => '<span>' + esc(p) + '</span>').join('') + '</div>' +
        (g.error ? '<div class="ws-row"><span class="gen error">' + esc(g.error) + '</span></div>' : '') +
        (g.reasons.length ? '<ul class="gen-reasons" aria-label="Why review, export or import is unavailable">' + g.reasons.map(r => '<li>' + esc(r) + '</li>').join('') + '</ul>' : '');
    }
    el.className = 'where-strip' + (g && g.tone !== 'ok' ? ' tone-' + g.tone : '');
    el.innerHTML = row1 + row2;
    el.hidden = false;
  }
  const questions = () => L.discrepancies(cases(), reqItems(), S.data && S.data.discrepancies);
  function exportHtml(c, ex) {
    const e = S.data.export || {}, n = c.approved, tr = L.translationView(S.data.translation), t = S.data.translation || {};
    const qi = L.qaseImportView(S.data.qase_import), q = S.data.qase_import || {};
    // Import to Qase: активна только когда ВСЕ кейсы Approved. Нажатие открывает окно: проект → перевод → подтверждение → импорт.
    // После импорта кнопка подсвечена и показывает уже загруженные кейсы (повторно ничего не отправляется).
    const busy = S.exporting || S.translating || tr.running || qi.running;
    const gate = S.data.requirements_gate || { blocked: false, reasons: [] };
    const ok = qi.imported || qi.changed || (ex.allApproved && !busy && !gate.blocked);
    const gtext = L.gateSummary(gate.reasons).map(g => g.label + ':\n  ' + g.items.join('\n  ')).join('\n');
    const tip = gate.blocked && !qi.imported && !qi.changed ? 'Export is blocked:\n' + gtext + '\nResolve these items first (Requirements Review, BA Update or Fix with AI in Review).'
      : qi.imported ? 'These test cases are in Qase: ' + (q.project || '') + ' / ' + (q.feature_title || '') + '. Click to see them.'
      : qi.changed ? 'Test cases changed after the import (' + reimportText(q) + '). The copy in Qase is outdated. ' + (ex.allApproved && !gate.blocked ? 'Click to import again: translate, then update the changed cases in Qase (Replace matching test cases) and create the new ones.' : 'Approve all test cases (and resolve the export gate), then import again.')
      : !ex.allApproved ? 'Approve all test cases first: ' + n + ' of ' + c.total + ' approved'
      : qi.running ? 'Importing to Qase…' : tr.running ? 'Translating to English…'
      : 'All ' + c.total + ' test cases are approved. Choose a Qase project, translate to English, confirm and import into ' + QI_ROOT + '.';
    const label = qi.running ? '<span class="spin" aria-hidden="true"></span>Importing…'
      : tr.running || S.translating ? '<span class="spin" aria-hidden="true"></span>Translating…'
      : S.exporting ? '<span class="spin" aria-hidden="true"></span>Building…'
      : qi.imported ? '✓ In Qase (' + (q.cases || []).length + ')' : qi.changed ? '⤒ Import to Qase again (' + reimportText(q) + ')'
      : '⤒ Import to Qase (' + n + '/' + c.total + ')';
    const btn = '<button class="btn ' + (qi.imported ? 'success' : qi.changed ? 'warn' : 'primary') + '" data-act="export"' + (ok ? '' : ' disabled') + ' title="' + esc(tip) + '">' + label + '</button>';
    const rd = L.readinessView(S.data.export_readiness, e), wtext = rd.warnings.map(w => w.text).join('\n');
    let st = '';
    if (S.exporting) st = '<span class="ex-st">Checking data and validating…</span>';
    else if (ex.ready && ex.withWarnings) st = '<span class="pill warn" title="' + esc('Built ' + (e.generated_at || '') + ' from ' + e.count + ' of ' + e.total + ' test cases. QA confirmed the export with ' + ex.acknowledged + ' unresolved item(s)' + (e.acknowledged.at ? ' at ' + e.acknowledged.at : '') + ':\n' + wtext) + '">✓ JSON ready · ⚠ ' + ex.acknowledged + ' confirmed' + (ex.partial ? ' · ' + e.count + '/' + e.total : '') + '</span><button class="btn sm" data-act="export-download" title="Download ' + esc(e.path || 'Qase JSON') + '">Download JSON</button>';
    else if (ex.ready) st = '<span class="pill approved" title="' + esc('Built ' + (e.generated_at || '') + ' from ' + e.count + ' of ' + e.total + ' test cases. Matches the current data and QA decisions; current lint passes.') + '">✓ JSON ready' + (ex.partial ? ' · ' + e.count + '/' + e.total : '') + '</span><button class="btn sm" data-act="export-download" title="Download ' + esc(e.path || 'Qase JSON') + '">Download JSON</button>';
    else if (ex.invalid) st = '<span class="pill err" title="' + esc('The JSON matches the cases, but the current checks fail:\n' + (e.errors || []).join('\n')) + '">JSON not valid now</span><button class="btn sm ghost" data-act="export-errors">Details</button>';
    else if (ex.unconfirmed) st = '<span class="pill warn" title="' + esc('New unresolved items appeared after the export and were not confirmed by QA:\n' + wtext) + '">JSON needs QA confirmation</span><button class="btn sm" data-act="export-confirm">Review & confirm</button>';
    else if (ex.stale) st = '<span class="pill warn" title="Test cases or QA decisions changed after the JSON was built. Build it again before importing.">JSON outdated</span>';
    else if (ex.failed) st = '<span class="pill err" title="' + esc((e.errors || []).join('\n')) + '">Validation failed</span><button class="btn sm ghost" data-act="export-errors">Details</button>';
    // Готовность (всегда видна, в т.ч. после перевода): ошибки текущих проверок и нерешённые пункты, требующие подтверждения QA.
    let rdy = '';
    if (!qi.imported && !qi.running && !ex.invalid && !ex.failed && rd.problems.length) rdy += '<button class="pill err" data-act="readiness" title="' + esc(rd.problems.join('\n')) + '">Checks fail (' + rd.problems.length + ')</button>';
    // Нерешённые пункты (блокирующие вопросы, недоступные источники) в шапке не показываются: QA подтверждает их списком при Import / Export.
    rdy += '<button class="btn sm" data-act="cases-download" title="Download the current test cases of this feature as JSON (output/draft/cases.json), as they are now — approved or not. Nothing is sent to Qase.">⤓ Download cases (JSON)</button>';
    let en = '';
    if (tr.running) en = '<span class="ex-st">' + esc(tr.step ? 'Translation: ' + tr.step : 'Translation started') + '…</span>';
    else if (tr.ready) en = '<span class="pill approved" title="' + esc('Translated ' + (t.finished_at || '') + ': ' + (t.count || '') + ' test cases. Structural, number and Qase checks passed; review the meaning before import.') + '">✓ EN ready</span><button class="btn sm" data-act="translate-download" title="Download ' + esc(t.path || 'English Qase JSON') + '">Download EN</button>';
    else if (tr.stale) en = '<span class="pill warn" title="Test cases or QA decisions changed after translation. Translate again.">EN outdated</span>';
    else if (tr.failed) en = '<span class="pill err" title="' + esc((t.errors || []).join('\n')) + '">Translation failed</span><button class="btn sm ghost" data-act="translate-errors">Details</button>';
    if (qi.failed) en = '<span class="pill err" title="' + esc((q.errors || []).join('\n')) + '">Import failed</span><button class="btn sm ghost" data-act="qi-errors">Details</button>';
    if (qi.imported || qi.changed || qi.running) en = '';
    if (gate.blocked && !qi.running) { const gs = L.gateSummary(gate.reasons); en = '<button class="pill warn rq-gate" data-act="goto-gate" title="' + esc(gtext) + '"><span class="gt">Export blocked<span class="gl">: ' + esc(gs[0] ? gs[0].label : 'review') + (gs.length > 1 ? ' +' + (gs.length - 1) : '') + '</span> (' + gate.reasons.length + ')</span></button>' + en; }
    // после перевода — статус EN/импорта (RU JSON промежуточный), но «не валиден сейчас» / «нужно подтверждение» видны всегда
    return btn + (tr.state === 'none' && qi.state === 'none' ? st : (ex.invalid || ex.unconfirmed) && !qi.imported ? st : '') + rdy + en;
  }

  // ---------------- Render: list ----------------
  function renderList() {
    const cs = cases(), order = L.filterCases(cs, reviews(), S.filters, baData());
    document.querySelectorAll('#overview [data-act=stat-filter]').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.filters.status)); // счётчики карточки фичи
    $('list-count').textContent = cs.length ? 'Showing ' + order.length + ' of ' + cs.length : '';
    $('clear-filters').hidden = !(S.filters.q || S.filters.status !== 'all' || S.filters.priority !== 'all' || (S.filters.ba || 'all') !== 'all');
    if (!cs.length) { $('case-list').innerHTML = '<div class="empty">No test cases yet.<br>Create <code>output/draft/cases.json</code> with Claude Code and click ↻.</div>'; return; }
    if (!order.length) { $('case-list').innerHTML = '<div class="empty">No test cases match the filters.</div>'; return; }
    $('case-list').innerHTML = L.withSuiteHeaders(cs, order, S.collapsedSuites).map(row => {
      if (row.i === undefined) { const qf = currentQaseFolder(), p = L.qaseGroupPath(qf.feature, row.suite);
        return '<button class="suite-head' + (row.collapsed ? ' collapsed' : '') + '" data-act="suite-toggle" data-suite="' + esc(row.suite) + '" aria-expanded="' + !row.collapsed + '" title="' + esc('Destination in Qase' + (qf.planned ? ' (planned)' : '') + ': ' + L.QASE_ROOT + ' / ' + p + ' — click to ' + (row.collapsed ? 'expand' : 'collapse')) + '">' +
          '<span class="sh-icon" aria-hidden="true">📁</span><span class="sh-name">' + esc(p) + '</span><span class="count">' + row.count + '</span><span class="sh-chevron" aria-hidden="true"></span></button>'; }
      const i = row.i, c = cs[i], st = statusOf(i), pr = String(c.priority || '').toLowerCase(), n = stepCount(peek(i) ? peek(i).case : c);
      return '<button class="case-item" data-act="select" data-i="' + i + '" aria-current="' + (i === S.selected) + '">' +
        '<div class="ci-top"><span>TC ' + (i + 1) + '</span><span aria-hidden="true">·</span><span class="ci-key">' + esc(c.case_key || '') + '</span><span class="ci-steps">' + plural(n, 'step') + '</span></div>' +
        '<div class="ci-title" title="' + esc(c.title || '') + '">' + esc(c.title || '(untitled)') + '</div>' +
        '<div class="ci-bottom"><span class="pill ' + st + '">' + L.STATUS_LABEL[st] + '</span>' + baPill(i) + qfPill(i) +
        (pr ? '<span class="pill outline"><span class="dot ' + esc(pr) + '"></span>' + esc(cap(pr)) + '</span>' : '') +
        '<span class="draftmark" data-draft="' + i + '">' + (dirty(i) || hasDraft(i) ? '✎ Draft' : '') + '</span></div></button>';
    }).join('') + removedList();
  }
  // ---------------- Stage 4: BA marker, Diff, history, removal ----------------
  const baData = () => (S.data && S.data.ba_changes) || {};
  const baOf = i => { const c = cases()[i]; return c ? L.baView(baData(), c, i, statusOf(i)) : null; };
  function baPill(i) {
    const v = baOf(i); if (!v) return '';
    const t = 'BA Update ' + v.issue + ' v' + v.version + ' — ' + v.label + (v.removal ? ' · removal proposed' : '') + '. QA: ' + L.STATUS_LABEL[v.status];
    return '<span class="pill ba-mark ba-' + v.kind + '" title="' + esc(t) + '">BA · ' + esc(v.kind === 'removal' ? (v.removal ? 'Removal' : 'Kept') : v.label) + '</span>' + (v.removal && v.kind !== 'removal' ? '<span class="pill ba-mark ba-removal" title="Removal proposed">Removal?</span>' : '');
  }
  function removedList() {
    const r = (S.data && S.data.removed_cases) || []; if (!r.length) return '';
    return '<details class="removed-list"><summary>Removed by QA (' + r.length + ')</summary><ul>' + r.map(x => '<li title="' + esc((x.reason || '') + (x.qa_comment ? '\nQA: ' + x.qa_comment : '')) + '"><code>' + esc(x.key) + '</code> ' + esc(x.title || '') +
      '<span class="muted small"> — ' + esc(x.issue || '') + ' v' + esc(x.decision_version ?? '') + ', ' + esc(String(x.removed_at || '').replace('T', ' ')) + (x.qase_id ? ', Qase ID ' + esc(x.qase_id) + ' (not deleted in Qase)' : '') + '</span></li>').join('') + '</ul></details>';
  }
  const DIFF_CLS = { added: 'd-add', removed: 'd-del', changed: 'd-chg', moved: 'd-mov', same: 'd-same' };
  const DIFF_TAG = { added: 'Added', removed: 'Removed', changed: 'Changed', moved: 'Moved', same: 'Unchanged' };
  const parts = ps => (ps || []).map(p => p.t === 'same' ? esc(p.s) : '<' + (p.t === 'add' ? 'ins' : 'del') + '>' + esc(p.s) + '</' + (p.t === 'add' ? 'ins' : 'del') + '>').join('');
  function diffField(f) {
    const tag = '<span class="d-tag">' + DIFF_TAG[f.kind] + '</span>';
    let v;
    if (f.kind === 'same') v = '<div class="d-val">' + (f.after ? esc(f.after) : '<span class="muted">Not set</span>') + '</div>';
    else if (f.items) v = '<div class="d-val d-items">' + f.items.map(x => x.t === 'same' ? '<span class="tag">' + esc(x.s) + '</span>' : '<' + (x.t === 'add' ? 'ins' : 'del') + ' class="tag">' + esc(x.s) + '</' + (x.t === 'add' ? 'ins' : 'del') + '>').join('') + '</div>';
    else if (f.parts) v = '<div class="d-val d-inline">' + parts(f.parts) + '</div>';
    else v = (f.before ? '<div class="d-val"><del>' + esc(f.before) + '</del></div>' : '') + (f.after ? '<div class="d-val"><ins>' + esc(f.after) + '</ins></div>' : '');
    return '<div class="d-row ' + DIFF_CLS[f.kind] + '"><div class="d-lbl">' + esc(f.label) + ' ' + tag + '</div>' + v + '</div>';
  }
  function diffStep(s) {
    const pos = s.kind === 'added' ? 'New step ' + s.to : s.kind === 'removed' ? 'Step ' + s.from + ' (removed)' : 'Step ' + s.to + (s.from !== s.to ? ' <span class="muted">(was ' + s.from + ')</span>' : '');
    const st = s.after || s.before || {};
    const cell = (f, label) => {
      const val = s.kind === 'changed' && s.parts[f] ? parts(s.parts[f]) : s.kind === 'removed' ? '<del>' + esc(st[f] || '') + '</del>' : s.kind === 'added' ? '<ins>' + esc(st[f] || '') + '</ins>' : esc(st[f] || '');
      return String(st[f] ?? '').trim() || (s.before && String(s.before[f] ?? '').trim()) ? '<div class="d-sc"><span class="d-sl">' + label + '</span><div class="d-inline">' + val + '</div></div>' : '';
    };
    return '<div class="d-step ' + DIFF_CLS[s.kind] + '"><div class="d-lbl">' + pos + ' <span class="d-tag">' + DIFF_TAG[s.kind] + (s.moved ? ' · moved' : '') + '</span></div>' +
      cell('action', 'Action') + cell('data', 'Test data') + cell('expected_result', 'Expected result') + '</div>';
  }
  function diffHtml(d, full) {
    const fields = d.fields.filter(f => full || f.kind !== 'same'), steps = d.steps.filter(s => full || s.kind !== 'same');
    const same = d.steps.length - d.steps.filter(s => s.kind !== 'same').length;
    if (!d.changed) return '<p class="muted small">No differences: the content is the same.</p>';
    return (fields.length ? '<div class="d-fields">' + fields.map(diffField).join('') + '</div>' : '') +
      '<div class="d-steps"><div class="d-sub">Steps &amp; Expected Results — ' + d.changedSteps + ' changed' + (!full && same ? ', ' + same + ' unchanged hidden' : '') + '</div>' + steps.map(diffStep).join('') + '</div>';
  }
  function baSection(i) {
    const v = baOf(i); if (!v) return '';
    const k = keyOf(i), mode = (S.baDiff || {})[k] ?? 'summary', full = !!S.baFull, content = v.events.filter(e => e.kind === 'updated' || e.kind === 'created');
    const dv = L.baDiffView(v, work(i).case, mode, F());
    const ev = mode === 'summary' ? content[content.length - 1] : content[mode];
    const head = '<div class="ba-head"><span class="pill ba-mark ba-' + v.kind + '">BA · ' + esc(v.label) + '</span>' +
      '<button class="tc-link mono" data-act="goto-issue" data-id="' + esc(v.issue) + '" title="Open the question in Requirements Review">' + esc(v.issue) + '</button>' +
      '<span class="pill outline" title="Decision version">v' + esc(v.version) + '</span><span class="pill ' + v.status + '" title="QA decision">QA: ' + L.STATUS_LABEL[v.status] + '</span>' +
      (v.changes > 1 ? '<span class="small muted">' + v.changes + ' BA updates</span>' : '') + '<span class="grow"></span>' +
      (v.kind !== 'removal' && !(v.kind === 'new' && v.changes === 1) ? '<div class="seg" role="group" aria-label="Diff view"><button data-act="ba-full" data-v="0" aria-pressed="' + !full + '">Changes only</button><button data-act="ba-full" data-v="1" aria-pressed="' + full + '">Full test case</button></div>' : '') + '</div>';
    const decision = ev ? '<div class="ba-dec"><span class="lbl">Agreed BA decision (' + esc(ev.issue) + ' v' + esc(ev.decision_version) + ')</span>' +
        (ev.decision ? '<p class="prose">' + esc(ev.decision) + '</p>' : '<p class="muted small">The text of this decision version is not stored with the update — see the question history in Requirements Review.</p>') +
        (ev.reason ? '<p class="small"><b>Why this case changed:</b> ' + esc(ev.reason) + '</p>' : '') +
        (ev.reviewer && ev.reviewer.verdict ? '<p class="small"><b>AI Reviewer:</b> <span class="pill ' + esc(ev.reviewer.verdict) + '">' + esc(L.AI_STATUSES[ev.reviewer.verdict] || ev.reviewer.verdict) + '</span> ' + esc(ev.reviewer.summary || '') + ' <span class="muted">(AI Pass is not QA approval)</span></p>' : '') +
        ((ev.notes || []).length ? '<div class="notice info ba-notes"><b>Reviewer notes for this change (not blocking):</b><ul>' + ev.notes.map(n => '<li>' + esc(n.comment || '') + '</li>').join('') + '</ul></div>' : '') + '</div>' : '';
    const sel = content.length ? '<div class="ba-sel"><span class="lbl">Compare</span><select class="select sm" id="ba-diff-sel">' +
        '<option value="summary"' + (mode === 'summary' ? ' selected' : '') + '>All BA changes since the last approved version</option>' +
        content.map((e, n) => '<option value="' + n + '"' + (mode === n ? ' selected' : '') + '>' + esc((n + 1) + '. ' + e.issue + ' v' + e.decision_version + ' — ' + (e.kind === 'created' ? 'created' : 'updated') + (e.applied_at ? ', ' + String(e.applied_at).replace('T', ' ') : '')) + '</option>').join('') + '</select></div>' : '';
    let body = '';
    if (dv && dv.state === 'diff') body = '<p class="ba-title small">' + esc(dv.title) + ' — <b>' + dv.diff.changed + '</b> difference(s)</p>' + diffHtml(dv.diff, full);
    else if (dv && dv.state === 'new') body = '<div class="notice info"><span class="grow"><b>' + esc(dv.title) + '</b></span></div>';
    else if (dv && dv.state === 'missing') body = '<div class="notice"><span class="grow">' + esc(dv.title) + '</span></div>';
    const rem = v.removal ? removalCard(i, v) : '';
    const hist = v.events.length > 1 || v.events.some(e => e.kind === 'remove_proposal' && e.status !== 'pending') ? '<details class="ba-hist"><summary class="small">BA history (' + v.events.length + ')</summary><ol>' + v.events.map(e => '<li><b>' + esc(e.issue) + ' v' + esc(e.decision_version) + '</b> — ' +
        esc(e.kind === 'created' ? 'created' : e.kind === 'updated' ? 'updated' : 'removal proposed (' + (e.status === 'pending' ? 'awaiting QA' : (e.status === 'kept' ? 'kept by QA' : e.status + ' by QA') + (e.decided_at ? ' ' + String(e.decided_at).replace('T', ' ') : '') + (e.comment ? ': ' + e.comment : '')) + ')') +
        (e.applied_at ? ' <span class="muted">' + esc(String(e.applied_at).replace('T', ' ')) + '</span>' : '') + (e.reason ? '<div class="small">' + esc(e.reason) + '</div>' : '') + '</li>').join('') + '</ol></details>' : '';
    return '<section class="ba-sec" id="sec-ba" aria-label="BA Update changes">' + head + rem + decision + sel + body + hist + '</section>';
  }
  function removalCard(i, v) {
    const r = v.removal, c = cases()[i];
    return '<div class="notice warn-n ba-rem"><div class="grow"><b>Removal proposed by BA Update.</b> The test case stays in the active suite until you decide. Export is blocked until then.' +
      '<dl class="ba-dl"><dt>Case ID</dt><dd class="mono">' + esc(c.case_key || '') + (v.qaseId ? ' · Qase ID ' + esc(v.qaseId) : '') + '</dd><dt>Title</dt><dd>' + esc(c.title || '') + '</dd><dt>Reason</dt><dd>' + esc(r.reason || '') + '</dd>' +
      '<dt>Question</dt><dd>' + esc(r.issue) + ' v' + esc(r.decision_version) + '</dd><dt>Current status</dt><dd>QA: ' + L.STATUS_LABEL[v.status] + '</dd></dl>' +
      '<div class="row"><button class="btn sm cdlg-go" data-act="ba-remove" data-i="' + i + '">Confirm removal</button><button class="btn sm" data-act="ba-keep" data-i="' + i + '">Keep test case</button></div></div></div>';
  }
  async function baRemoval(i, action) {
    const v = baOf(i), c = cases()[i]; if (!v || !v.removal) return;
    if (dirty(i) || hasDraft(i)) { toast('Save or discard your edits of this test case first.', 'error'); return; }
    const ok = await confirmDialog(action === 'confirm'
      ? { title: 'Remove ' + c.case_key + ' from the active test cases?', warn: 'It disappears from Test Cases, cases.json, cases_compact.json and the local export. A full copy, the reason and the history go to output/removed_cases.json. Nothing is deleted in Qase.', note: 'Reason: ' + (v.removal.reason || ''), confirmLabel: 'Confirm removal' }
      : { title: 'Keep ' + c.case_key + '?', icon: 'check', note: 'The removal proposal is closed and recorded in the history. The test case and its QA decision do not change.', check: 'I checked: this test case does not contradict the agreed resolution ' + v.removal.issue + ' v' + v.removal.decision_version + '. (If it does, edit the test case first.)', confirmLabel: 'Keep test case' });
    if (!ok) return;
    try {
      await api('ba_removal', { key: c.case_key, action, issue: v.removal.issue, decision_version: v.removal.decision_version, fingerprint: v.fingerprint, confirm: true });
      toast(action === 'confirm' ? c.case_key + ' removed from the active test cases (copy in output/removed_cases.json).' : c.case_key + ' kept; the removal proposal is closed.');
      await reload();
    } catch (e) { toast(e.message || String(e), 'error', 9000); await reload(); }
    render();
  }
  // ---------------- Fix with AI (QA FIX, Stage 6.2) ----------------
  // Состояние берётся только с сервера: /api/data → qa_fix {running, latest, history, gate}; полные запуски (before/after) — GET /api/qa_fix?key=.
  // Save + Fix: правки и комментарий сохраняет сам POST /api/qa_fix (save_case), отдельного Save нет. Diff — L.caseDiff(before, after).
  const qfData = () => (S.data && S.data.qa_fix) || {};
  const qfRun = () => qfData().running || null;
  const qfRunningHere = i => { const r = qfRun(); return !!(r && cases()[i] && r.key === keyOf(i)); };
  const qfHist = i => ((qfData().history || {})[keyOf(i)]) || [];
  const qfLatest = i => (qfData().latest || {})[keyOf(i)] || null;
  const qfUnresolved = i => { const h = qfHist(i), l = h[h.length - 1]; return l && (l.status === 'failed' || l.status === 'conflict') && !l.resolution ? l : null; };
  const baRunning = () => !!(S.data && S.data.ba_update && S.data.ba_update.running);
  function qfCheck(i) {
    const w = work(i), r = qfRun(), u = qfUnresolved(i);
    return L.qaFixCheck({ comment: w ? w.comment : '', runningHere: qfRunningHere(i), running: r && !qfRunningHere(i) ? r.key : null, baRunning: baRunning(),
      busy: S.busy || S.qf.starting, unresolved: u ? u.status : null, stale: stale(i) });
  }
  function qfPill(i) {
    const m = L.qaFixMarker(qfHist(i), statusOf(i), !!review(i).qa_fix); if (!m) return '';
    return '<span class="pill qf-mark ' + m.cls + '" title="' + esc(m.title) + '">' + esc(m.label) + '</span>';
  }
  function qfStartRow(i) {
    const c = qfCheck(i), here = qfRunningHere(i);
    return '<div class="qf-row"><button class="btn sm qf-btn" data-act="qf-start"' + (c.ok ? '' : ' disabled') + ' title="' + esc(c.reason) + '">' +
      (here || S.qf.starting ? '<span class="rq-spin" aria-hidden="true"></span>' : '<span aria-hidden="true">✦</span> ') + 'Fix with AI</button>' +
      '<span class="qf-hint">AI will update only the current test case. Manual changes will be saved first.</span></div>';
  }
  function qfSyncButton() {
    const b = document.querySelector('[data-act="qf-start"]'), i = S.selected; if (!b || !cases()[i]) return;
    const c = qfCheck(i); b.disabled = !c.ok; b.title = c.reason;
    if (qfUnresolved(i)) qfReplacePanel(i); // Retry: какой комментарий уйдёт и сохранён ли новый текст
  }
  function qfReplacePanel(i) {
    const p = $('qf-panel'); if (!p) return;
    const t = document.createElement('div'); t.innerHTML = qfPanel(i); const np = t.querySelector('#qf-panel'); if (np) p.replaceWith(np);
  }
  const fmtAt = v => String(v || '').replace('T', ' ');
  const fmtDur = s => (s == null ? '' : s < 60 ? Math.round(s) + ' s' : Math.floor(s / 60) + ' min ' + Math.round(s % 60) + ' s');
  function qfCounts(v) {
    if (!v.counts) return '';
    return '<span class="qf-cnt">' + esc(L.qaFixSummary(v.counts)) + '</span>' + (v.unapplied.length ? '<span class="pill warn" title="See Unapplied requests below">' + plural(v.unapplied.length, 'request') + ' not applied</span>' : '');
  }
  function qfReviewerLine(v) {
    if (!v.reviewer) return '';
    return '<p class="small qf-rv"><span class="pill ' + (v.reviewer.kind === 'skipped' ? '' : esc(v.reviewer.kind)) + '">' + (v.reviewer.kind === 'skipped' ? 'AI Review skipped' : 'AI Review') + '</span> ' +
      esc(v.reviewer.text) + (v.reviewer.kind === 'PASS' ? ' <span class="muted">(AI Pass is not QA approval)</span>' : '') + '</p>';
  }
  function qfLists(v) {
    const ap = v.applied.length ? '<div class="qf-list"><span class="lbl">Applied requests</span><ul>' + v.applied.map(a => '<li>✓ ' + esc(a.request) + (a.change ? ' <span class="muted">— ' + esc(a.change) + '</span>' : '') + '</li>').join('') + '</ul></div>' : '';
    const un = v.unapplied.length ? '<div class="qf-list qf-un"><span class="lbl">Unapplied requests — check before Approve</span><ul>' + v.unapplied.map(u => '<li>✗ ' + esc(u.request) + ' — <b>' + esc(u.text) + '</b>' + (u.detail ? '<div class="muted small">' + esc(u.detail) + '</div>' : '') + '</li>').join('') + '</ul></div>' : '';
    return ap + un;
  }
  const issueRef = src => { const q = L.findIssueRef(questions(), src); return q ? '<button class="tc-link mono" data-act="goto-issue" data-id="' + esc(q.id) + '" title="Open in Requirements Review">' + esc(src) + '</button>' : '<code>' + esc(src) + '</code>'; };
  function qfPanel(i) {
    const k = keyOf(i), latest = qfLatest(i);
    if (!latest || latest.status === 'cancelled' || S.qf.hide[latest.run_id]) return '<div id="qf-panel"></div>' + qfDiffBlock(i);
    const v = L.qaFixView(latest, F()), st = statusOf(i), run = latest;
    let body = '';
    if (v.running) {
      body = '<div class="qf-live" role="status" aria-live="polite"><span class="rq-spin" aria-hidden="true"></span><b>' + esc(v.phaseLabel || 'Starting') + '…</b>' +
        '<span class="muted small">Started ' + esc(fmtAt(run.started_at)) + '. The test case is locked until the result is saved; you can open other test cases.</span></div>';
    } else if (v.status === 'completed' || v.status === 'partial') {
      body = '<div class="qf-sum">' + qfCounts(v) + '<span class="pill ' + st + '">QA: ' + L.STATUS_LABEL[st] + '</span>' + (v.status === 'partial' && !v.unapplied.length ? '<span class="pill warn">Comment only partly done</span>' : '') + '</div>' +
        (v.rationale ? '<p class="small">' + esc(v.rationale) + '</p>' : '') + qfReviewerLine(v) + qfLists(v) +
        '<div class="row"><button class="btn sm" data-act="qf-view" data-run="' + esc(run.run_id) + '" aria-pressed="' + ((S.qf.view[k] || null) === run.run_id) + '">' + ((S.qf.view[k] || null) === run.run_id ? 'Hide changes' : 'View changes') + '</button></div>';
    } else if (v.status === 'no_changes') {
      body = '<p class="small">' + esc(v.rationale || 'The AI found nothing to change for this comment.') + '</p>' + qfLists(v) +
        '<p class="muted small">The test case was not changed, so there is no diff and the QA decision stays ' + L.STATUS_LABEL[st] + '.</p>';
    } else if (v.status === 'failed' || v.status === 'conflict') {
      const ri = L.qaFixRetryInfo(run, savedComment(i), work(i).comment);
      body = (v.errors.length ? '<p class="small"><b>What happened:</b> ' + esc(v.errors[0]) + (v.errors.length > 1 ? '<details class="small"><summary>' + (v.errors.length - 1) + ' more</summary><ul>' + v.errors.slice(1).map(e => '<li>' + esc(e) + '</li>').join('') + '</ul></details>' : '') + '</p>' : '') +
        (v.conflicts.length ? '<div class="qf-list"><span class="lbl">Conflicts with the sources</span><ul>' + v.conflicts.map(c => '<li>' + esc(c.request) + (c.source ? ' — ' + issueRef(c.source) : '') + (c.detail ? ': ' + esc(c.detail) : '') + '</li>').join('') + '</ul><p class="muted small">Fix with AI does not change requirements. Change the comment, or clarify the requirement in Requirements Review.</p></div>' : '') +
        (v.reviewer ? qfReviewerLine(v) : '') +
        '<ul class="qf-facts small"><li>Manual edits: ' + (v.manualSaved ? '<b>saved</b> before the AI call and kept' : 'none in this run (earlier saves are kept)') + '</li><li>AI changes: <b>not saved</b> — the test case is unchanged by this run</li></ul>' +
        (v.unresolved ? (ri.changed ? '<p class="small">Retry will send the saved comment <span class="pill warn">differs from the failed attempt</span>: <span class="qf-clamp" title="' + esc(ri.comment) + '">«' + esc(ri.comment) + '»</span></p>' : '<p class="small">Retry will send the same QA comment.</p>') +
          (ri.unsaved ? '<p class="small qf-warn">Your edited comment is not saved yet. Retry uses the saved comment above — or Cancel, then run Fix with AI with the new text.</p>' : '') +
          '<div class="row"><button class="btn sm primary" data-act="qf-retry" data-run="' + esc(run.run_id) + '"' + (qfRun() || baRunning() || caseDirty(i) ? ' disabled title="' + esc(caseDirty(i) ? 'Save or discard your edits first: Retry uses the saved version' : 'Another update is running') + '"' : '') + '>Retry</button>' +
          '<button class="btn sm" data-act="qf-cancel" data-run="' + esc(run.run_id) + '" title="Close this failed run. The test case, your manual edits and the QA decision are not changed.">Cancel</button></div>' : '');
    }
    const tone = { running: 'info', completed: 'ok', partial: 'warn', no_changes: 'info', failed: 'err', conflict: 'err' }[v.status] || 'info';
    const head = '<div class="qf-head"><span class="qf-src">QA FIX</span><b>' + esc(v.title) + '</b><span class="muted small">' + esc(v.running ? '' : fmtAt(run.finished_at) + (run.duration_s != null ? ' · ' + fmtDur(run.duration_s) : '')) + '</span><span class="grow"></span>' +
      (!v.running && !v.unresolved ? '<button class="btn sm icon ghost" data-act="qf-hide" data-run="' + esc(run.run_id) + '" aria-label="Hide this result" title="Hide (the history stays in Review Insights)">×</button>' : '') + '</div>';
    return '<div id="qf-panel" class="qf-panel qf-' + tone + '" aria-label="Fix with AI result">' + head + (run.comment ? '<p class="small qf-cmt qf-clamp" title="' + esc(run.comment) + '"><span class="lbl">QA comment</span> ' + esc(run.comment) + '</p>' : '') + body + '</div>' + qfDiffBlock(i);
  }
  /** Полный запуск (before/after) по run_id: последний — уже в /api/data, остальные — GET /api/qa_fix?key= (кэш, запуски неизменны). */
  function qfFullRun(i, id) {
    const l = qfLatest(i); if (l && l.run_id === id) return l;
    return (S.qf.runs[keyOf(i)] || []).find(r => r.run_id === id) || null;
  }
  async function qfLoadRuns(k) {
    if (S.qf.loading[k]) return; S.qf.loading[k] = true;
    try { const r = await api('qa_fix?key=' + encodeURIComponent(k)); S.qf.runs[k] = (r.runs || []).filter(x => x.status !== 'running'); }
    catch (e) { /* история покажется без Diff */ }
    finally { S.qf.loading[k] = false; }
    if (cases()[S.selected] && keyOf(S.selected) === k) { renderSide(); renderMain(true); }
  }
  function qfDiffBlock(i) {
    const k = keyOf(i), id = S.qf.view[k]; if (!id) return '';
    const run = qfFullRun(i, id);
    if (!run) { qfLoadRuns(k); return '<div class="qf-diff muted small">Loading changes…</div>'; }
    const v = L.qaFixView(run, F());
    if (!v.diff) return '<div class="qf-diff muted small">This run did not change the test case, so there is no diff.</div>';
    const full = !!S.qf.full;
    return '<div class="qf-diff" id="qf-diff"><div class="ba-head"><span class="qf-src">QA FIX</span><span class="small">Saved version before Fix with AI (' + esc(fmtAt(run.started_at)) + ') → after — <b>' + v.diff.changed + '</b> difference(s). Your manual edits saved before the run are not part of this diff.</span><span class="grow"></span>' +
      '<div class="seg" role="group" aria-label="Diff view"><button data-act="qf-full" data-v="0" aria-pressed="' + !full + '">Changes only</button><button data-act="qf-full" data-v="1" aria-pressed="' + full + '">Full test case</button></div></div>' + diffHtml(v.diff, full) + '</div>';
  }
  function qfView(id) {
    const i = S.selected, k = keyOf(i);
    S.qf.view[k] = S.qf.view[k] === id ? null : id;
    if (S.qf.view[k]) { const l = qfLatest(i); if (l && l.run_id === id) delete S.qf.hide[id]; }
    renderMain(true);
    if (S.qf.view[k]) { const d = $('qf-diff') || $('qf-panel'); if (d) d.scrollIntoView({ block: 'nearest' }); }
  }
  function qfHistoryCard(i) {
    const h = qfHist(i); if (!h.length) return '';
    const k = keyOf(i); if (!S.qf.runs[k] && h.some(r => r.has_diff)) qfLoadRuns(k);
    const items = h.slice().reverse().map(r => {
      const full = qfFullRun(i, r.run_id), v = L.qaFixView(full || r, F());
      const rv = v.reviewer ? (v.reviewer.kind === 'skipped' ? 'AI Review skipped' : 'AI Review: ' + (L.AI_STATUSES[v.reviewer.kind] || v.reviewer.kind)) : 'AI Review: not run';
      const u = r.usage || {}, tok = (u.input_tokens || u.output_tokens) ? (u.input_tokens || 0) + ' in / ' + (u.output_tokens || 0) + ' out' + (u.cache_read_input_tokens ? ' / ' + u.cache_read_input_tokens + ' cached' : '') : '—';
      return '<li class="qfh"><div class="qfh-top"><span class="pill qfs-' + esc(r.status) + '">' + esc(L.QF_SHORT[r.status] || r.status) + '</span><span class="muted small">' + esc(fmtAt(r.finished_at || r.started_at)) + (r.duration_s != null ? ' · ' + fmtDur(r.duration_s) : '') + '</span></div>' +
        '<div class="qfh-cmt qf-clamp" title="' + esc(r.comment || '') + '">«' + esc(r.comment || '') + '»</div>' +
        (r.status === 'running' ? '<div class="small">' + esc((L.QF_PHASE[r.phase] || 'Starting') + '…') + '</div>' :
        '<div class="small">' + (v.counts ? esc(L.qaFixSummary(v.counts)) : (r.changed_fields || []).length ? 'Changed: ' + esc(r.changed_fields.join(', ')) : 'No content changes') +
        ' · applied ' + (r.applied || []).length + ', unapplied ' + (r.unapplied || []).length + ' · ' + esc(rv) + '</div>') +
        (r.has_diff ? '<button class="link" data-act="qf-view" data-run="' + esc(r.run_id) + '">' + (S.qf.view[k] === r.run_id ? 'Hide changes' : 'View changes') + ' →</button>' : '') +
        '<details class="small qfh-det"><summary>Details</summary><dl class="ba-dl"><dt>Run</dt><dd class="mono">' + esc(r.run_id) + '</dd><dt>Attempt</dt><dd>' + esc(r.attempt || 1) + (r.retry_of ? ' (retry of ' + esc(r.retry_of) + ')' : '') + (r.forced ? ' · run again by QA' : '') + '</dd>' +
          '<dt>AI calls</dt><dd>' + esc(r.ai_calls ?? 0) + '</dd><dt>Tokens</dt><dd>' + esc(tok) + '</dd><dt>Cost</dt><dd>' + (r.cost_usd != null ? '$' + Number(r.cost_usd).toFixed(4) : '—') + '</dd>' +
          (r.resolution ? '<dt>Resolution</dt><dd>' + esc(r.resolution.action) + ' ' + esc(fmtAt(r.resolution.at)) + '</dd>' : '') + '</dl></details></li>';
    }).join('');
    return '<section class="card ins ins-qf" id="ins-qf" aria-label="QA Fix History"><h3><span class="ins-tag qf">QA Fix History</span><span class="grow"></span><span class="pill">' + h.length + '</span></h3>' +
      '<p class="hint">Source: QA comments → Fix with AI. BA Update changes are shown separately above the test case.</p><ol class="qf-hist">' + items + '</ol></section>';
  }
  const newRid = a => a + '-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8);
  async function qaFix(action, extra = {}) {
    if (S.busy || S.qf.starting) return; // двойное нажатие
    const i = S.selected, k = keyOf(i), w = work(i);
    if (action === 'start') { const c = qfCheck(i); if (!c.ok) { toast(c.reason, 'error', 7000); return; } }
    if (action === 'retry' && caseDirty(i)) { toast('Save or discard your edits first: Retry uses the saved version of the test case.', 'error', 8000); return; }
    // request_id живёт до определённого ответа сервера: повтор после сетевой ошибки не запускает AI второй раз
    const slot = k + ':' + action + ':' + (extra.run_id || '') + (extra.force ? ':force' : ''), rid = S.qf.req[slot] || (S.qf.req[slot] = newRid(action));
    const body = Object.assign({ action, index: i, key: k, base_fingerprint: (w && w.base) || fpOf(i), request_id: rid }, extra);
    if (action === 'start') { body.comment = String(w.comment ?? ''); if (caseDirty(i)) body.case = L.normalizeCase(w.case); }
    S.qf.starting = true; clearTimeout(autoTimer); autoTimer = null; qfSyncButton(); renderActions();
    try {
      const r = await enqueue(() => api('qa_fix', body));
      delete S.qf.req[slot];
      if (r.already && r.reason === 'same_comment') {
        S.qf.starting = false; render();
        const ok = await confirmDialog({ title: 'Run Fix with AI again?', icon: 'check', note: 'This comment was already processed for this version of the test case (' + (L.QF_SHORT[r.run.status] || r.run.status) + ', ' + fmtAt(r.run.finished_at) + '). A new run calls the AI again and may change the test case.', confirmLabel: 'Run again' });
        if (ok) await qaFix('start', { force: true });
        return;
      }
      // Сервер сохранил правки и комментарий (save_case): локальная копия, черновик и браузерная копия больше не нужны — никакого устаревшего autosave
      delete S.ws[k]; delete S.drafts[k]; delete S.autosaved[k]; dropBackup(k); delete S.cmtOpen[k];
      S.mode = 'view'; if (r.run) delete S.qf.hide[r.run.run_id];
      await reload();
      toast(r.already ? 'This request was already sent — showing its result.' : action === 'retry' ? 'Retry started: Fix with AI is updating ' + k + '…' : (r.saved ? 'Your edits and comment are saved. ' : 'Comment saved. ') + 'Fix with AI is updating ' + k + '…', 'success');
    } catch (e) {
      if (e.status) delete S.qf.req[slot];
      const w2 = peek(i); if (w2 && dirty(i)) putBackup(k, payload(i), L.caseHash(cases()[i]));
      if (e.status === 409 || e.status === 400 || e.status === 422) { try { await reload(); } catch (e2) { /* */ } toast('Fix with AI not started. ' + e.message + (e.data && e.data.saved === false ? '' : ''), 'error', 12000); }
      else toast('Fix with AI not started: ' + e.message + (e.status ? '' : ' (no answer from the server — click Fix with AI again; the same request will not run twice)'), 'error', 10000);
    } finally { S.qf.starting = false; render(); }
  }
  async function qaFixCancel(id) {
    const ok = await confirmDialog({ title: 'Cancel this failed Fix with AI?', icon: 'check', note: 'The run is closed and recorded in the history. The test case, your manual edits and the QA decision do not change (a previous approval is not restored).', confirmLabel: 'Cancel run' });
    if (!ok) return;
    try { await api('qa_fix', { action: 'cancel', run_id: id }); toast('Fix with AI run cancelled. The test case is unchanged.', 'success'); }
    catch (e) { toast(e.message, 'error', 9000); }
    try { await reload(); } catch (e) { /* */ }
    render();
  }
  let qfPollT = 0, qfWatch = null;
  function pollQaFix() {
    const r = qfRun();
    if (r) qfWatch = r;
    if (qfPollT || !r) return;
    qfPollT = setTimeout(async () => {
      qfPollT = 0;
      try { await reload(); } catch (e) { /* сервер недоступен — следующая попытка */ }
      if (qfRun()) { qfLive(); pollQaFix(); return; }
      const done = qfWatch; qfWatch = null;
      if (done && !qbData()) {
        const n = indexOfKey(done.key), l = n >= 0 ? qfLatest(n) : null, v = l && l.run_id === done.run_id ? L.qaFixView(l, F()) : null;
        if (v) toast(done.key + ': ' + v.title + (v.counts ? ' — ' + L.qaFixSummary(v.counts) + (v.unapplied.length ? ', ' + plural(v.unapplied.length, 'request') + ' not applied' : '') + '. Review and approve it.' : '.'), v.unresolved ? 'error' : 'success', 10000);
      }
      render();
    }, 1500);
  }
  // ---------------- Fix all with AI (пакетный QA FIX, 2026-12-09) ----------------
  // Кнопка заменяет Approve & Next, когда Pending = 0 и есть кейсы в Needs Fix. Сервер запускает Fix with AI по очереди
  // для каждого такого кейса (qa_fix_action), состояние пакета — /api/data → qa_fix.batch. Пока пакет идёт — оверлей с прогрессом
  // (редактирование закрыто); по окончании данные перезагружаются, список показывает кейсы в Pending, открыт первый исправленный.
  const qbData = () => qfData().batch || null;
  const qbRunning = () => { const b = qbData(); return !!(b && b.state === 'running'); };
  const QB_PHASE = { generating: 'AI is rewriting the test case', validating: 'Checking the change (lint)', reviewing: 'AI Reviewer is checking the change', saving: 'Saving the test case' };
  const QB_DONE = { completed: 'Fixed', partial: 'Partly fixed', no_changes: 'No changes needed', conflict: 'Conflict — not changed', failed: 'Failed — not changed', skipped: 'Skipped', cancelled: 'Cancelled' };
  const needsFixIdx = () => cases().map((_, i) => i).filter(i => statusOf(i) === 'needs_fix');
  const showFixAll = () => { const c = L.counts(cases(), reviews()); return !qbRunning() && c.pending === 0 && c.needs_fix > 0; };

  async function fixAll() {
    if (S.busy || qbRunning()) return;
    if (dirtyIndexes().length) { toast('Save or discard your unsaved edits first.', 'error', 8000); return; }
    const list = needsFixIdx();
    if (!list.length) return;
    const missing = list.filter(i => !savedComment(i).trim());
    if (missing.length) {
      const go = await confirmDialog({ title: 'Add QA comments first', icon: 'check', note: 'Fix with AI changes a test case by its QA comment. Write what to fix in Review → QA Comment and save it for:',
        items: missing.map(i => keyOf(i) + ' — ' + (cases()[i].title || '')), confirmLabel: 'Open ' + keyOf(missing[0]) });
      if (go) {
        await selectCase(missing[0]);
        const r = $('sec-review'); if (r) r.scrollIntoView({ block: 'center' });
        const t = $('qa-comment'); if (t) t.focus(); else { const b = document.querySelector('[data-act="cmt-open"]'); if (b) b.click(); }
      }
      return;
    }
    const ok = await confirmDialog({ title: 'Fix all with AI?', icon: 'check',
      note: 'AI updates ' + plural(list.length, 'test case') + ' in Needs Fix one by one, each by its QA comment. It can take a few minutes; the page shows the progress and updates by itself. Changed test cases return to Pending for your review — nothing is approved or sent to Qase.',
      items: list.map(i => keyOf(i) + ': ' + savedComment(i).trim().slice(0, 160)), confirmLabel: 'Fix all with AI' });
    if (!ok) return;
    S.busy = true; render();
    try { await api('qa_fix', { action: 'batch_start', keys: list.map(keyOf) }); qbSeen = null; }
    catch (e) { toast('Fix all with AI not started: ' + e.message, 'error', 12000); }
    finally { S.busy = false; }
    try { await reload(); } catch (e) { /* */ }
    render();
  }
  async function fixAllStop() {
    const b = qbData(); if (!b) return;
    try { await api('qa_fix', { action: 'batch_stop', batch_id: b.batch_id }); toast('Stopping after the current test case…', 'success'); } catch (e) { toast(e.message, 'error', 8000); }
    try { await reload(); } catch (e) { /* */ }
    render();
  }
  async function fixAllDismiss() {
    try { await api('qa_fix', { action: 'batch_dismiss' }); } catch (e) { /* только скрыть итог */ }
    if (S.data && S.data.qa_fix) S.data.qa_fix.batch = null;
    renderBatch();
  }
  /** Оверлей «Fix all with AI»: идёт — лоадер с прогрессом по кейсам; закончено — итог (не блокирует, закрывается). */
  function renderBatch() {
    let o = $('qb-overlay');
    const b = qbData();
    if (!b || !S.data) { if (o) o.remove(); return; }
    if (!o) { o = document.createElement('div'); o.id = 'qb-overlay'; document.body.append(o); }
    const running = b.state === 'running', res = b.results || {}, run = qfRun();
    const n = b.keys.length, done = Object.keys(res).length;
    const changed = b.keys.filter(k => ['completed', 'partial'].includes((res[k] || {}).status));
    const bad = b.keys.filter(k => ['failed', 'conflict'].includes((res[k] || {}).status));
    const row = k => {
      const r = res[k], cur = running && b.current === k, title = (cases()[indexOfKey(k)] || {}).title || '';
      const st = r ? r.status : cur ? 'running' : 'waiting';
      const ico = cur ? '<span class="rq-spin" aria-hidden="true"></span>' : r ? (['completed', 'partial'].includes(st) ? '✓' : st === 'no_changes' || st === 'skipped' ? '–' : '✗') : '○';
      const txt = cur ? (QB_PHASE[(run && run.key === k && run.phase) || 'generating'] || 'Working') + '…' : r ? (QB_DONE[st] || st) : 'Waiting';
      return '<li class="qb-row qb-' + esc(st) + '"><span class="qb-ico">' + ico + '</span><span class="qb-key mono">' + esc(k) + '</span><span class="qb-title">' + esc(title) + '</span><span class="qb-st">' + esc(txt) + '</span>' +
        (r && !['completed', 'partial'].includes(st) && qbReason(r) ? '<span class="qb-err' + (st === 'no_changes' ? ' qb-why' : '') + '">' + esc(qbReason(r)) + '</span>' : '') + '</li>';
    };
    const pct = Math.round((done / Math.max(1, n)) * 100);
    o.className = 'qb-overlay' + (running ? ' qb-blocking' : ' qb-summary');
    o.innerHTML = '<div class="qb-card" role="' + (running ? 'alertdialog' : 'status') + '" aria-live="polite" aria-label="Fix all with AI">' +
      '<div class="qb-head">' + (running ? '<span class="qb-spin" aria-hidden="true"></span>' : '<span class="qb-done-ico' + (bad.length || !changed.length ? ' qb-bad' : '') + '" aria-hidden="true">' + (bad.length || !changed.length ? '!' : '✓') + '</span>') +
        '<div class="qb-htext"><h2>' + (running ? 'Fix with AI is updating test cases' : b.state === 'stopped' ? 'Fix all with AI stopped' : 'Fix all with AI finished') + '</h2>' +
        '<p class="small">' + (running ? 'Test case ' + Math.min(done + 1, n) + ' of ' + n + ' · <span id="qb-elapsed"></span>. Editing is paused until it finishes — the page updates by itself.'
          : changed.length ? plural(changed.length, 'test case') + ' changed' + (n > changed.length ? ', ' + (n - changed.length) + ' not changed (see the reason below)' : '') + '. Changed test cases are in <b>Pending</b> — review and approve them.'
          : 'No test cases were changed — see the reason below. They stay in Needs Fix.') + '</p></div></div>' +
      '<div class="qb-bar" aria-hidden="true"><i style="width:' + pct + '%"></i></div>' +
      '<ol class="qb-list">' + b.keys.map(row).join('') + '</ol>' +
      '<div class="qb-foot">' + (running ? '<span class="small muted">Nothing is approved or sent to Qase.</span><span class="grow"></span><button class="btn sm" data-qb="stop"' + (b.stop ? ' disabled' : '') + '>' + (b.stop ? 'Stopping after this test case…' : 'Stop after this test case') + '</button>'
        : '<span class="grow"></span><button class="btn sm" data-qb="close">Close</button>' + (changed.length ? '<button class="btn sm primary" data-qb="review">Review ' + plural(changed.length, 'changed test case') + '</button>' : '')) + '</div></div>';
    o.querySelectorAll('[data-qb]').forEach(x => x.addEventListener('click', () => {
      const a = x.dataset.qb;
      if (a === 'stop') fixAllStop();
      else if (a === 'close') fixAllDismiss();
      else if (a === 'review') { const i = indexOfKey(changed[0]); fixAllDismiss(); S.filters.status = 'pending'; if (i >= 0) selectCase(i); render(); }
    }));
    qbTick();
  }
  /** Почему кейс не изменён: ошибка или объяснение AI (unapplied / rationale) из истории Fix with AI. */
  function qbReason(r) {
    if (r.error) return r.error;
    const run = (qfData().runs || []).find(x => x.run_id === r.run_id);
    if (!run) return '';
    const u = (run.unapplied || []).map(x => x.detail || x.request).filter(Boolean);
    return (u.length ? u.join(' ') : run.rationale || '') + (r.status === 'no_changes' ? ' Update the QA comment and run Fix with AI again.' : '');
  }
  function qbTick() { const e = $('qb-elapsed'), b = qbData(); if (e && b && b.started_at) e.textContent = fmtDur((Date.now() - Date.parse(b.started_at)) / 1000); }
  let qbPollT = 0, qbSeen = null;
  function pollQaBatch() {
    const b = qbData();
    if (b && b.state === 'running') qbSeen = b.batch_id;
    if (qbPollT || !qbRunning()) return;
    qbPollT = setTimeout(async () => {
      qbPollT = 0;
      try { await reload(); } catch (e) { /* сервер недоступен — следующая попытка */ }
      const nb = qbData();
      if (!qbRunning() && nb && nb.batch_id === qbSeen) {
        // Готово: показать кейсы, доступные для ревью — фильтр Pending, открыт первый исправленный
        qbSeen = null;
        const ch = nb.keys.filter(k => ['completed', 'partial'].includes(((nb.results || {})[k] || {}).status));
        if (ch.length) { S.filters.status = 'pending'; const i = indexOfKey(ch[0]); if (i >= 0) { S.selected = i; S.ws = {}; } }
        toast(ch.length ? 'Fix all with AI finished: ' + plural(ch.length, 'test case') + ' changed and ready for your review.'
          : 'Fix all with AI finished: no test cases changed. See the reason in the summary.', ch.length ? 'success' : 'warn', 10000);
        render(); return;
      }
      renderBatch(); renderList(); renderActions(); pollQaBatch();
    }, 1500);
  }
  setInterval(qbTick, 1000);

  /** Во время работы: обновить только панель, список и кнопки (без перерисовки полей, в которых QA может печатать). */
  function qfLive() {
    const i = S.selected, p = $('qf-panel');
    if (p && cases()[i] && S.tab === 'cases' && !S.pausedView) qfReplacePanel(i);
    renderList(); renderActions(); qfSyncButton();
  }
  function markListItem() { const m = document.querySelector('[data-draft="' + S.selected + '"]'); if (m) m.textContent = dirty() || hasDraft(S.selected) ? '✎ Draft' : ''; }
  const cap = s => String(s || '').charAt(0).toUpperCase() + String(s || '').slice(1);

  // ---------------- Render: quick navigation ----------------
  let activeSection = 'overview';
  function renderQuicknav() {
    const q = $('quicknav'), i = S.selected, c0 = cases()[i];
    if (!c0 || S.pausedView || S.loadError) { q.innerHTML = ''; q.hidden = true; return; }
    q.hidden = false;
    const w = work(i), n = stepCount(w.case), edit = S.mode === 'edit', st = statusOf(i);
    const sec = (id, label, extra, key) => '<button class="qn-btn" role="tab" data-act="goto-sec" data-sec="' + id + '" aria-selected="' + (activeSection === id) + '" title="' + label + ' (' + key + ')">' + label + extra + '</button>';
    q.innerHTML =
      '<div class="qn-left" role="tablist" aria-label="Test case sections">' + sec('overview', 'Overview', '', '1') + sec('steps', 'Steps', ' <span class="count">' + n + '</span>', '2') +
        sec('review', 'Review', ' <span class="dot st-dot ' + st + '" title="QA decision: ' + L.STATUS_LABEL[st] + '"></span>', '3') + '</div>' +
      '<div class="seg" role="group" aria-label="Mode"><button data-act="mode" data-mode="view" aria-pressed="' + !edit + '">View</button><button data-act="mode" data-mode="edit" aria-pressed="' + edit + '">Edit</button></div>';
  }
  function gotoSection(id) {
    const view = $('case-view'), el = $('sec-' + id); if (!view || !el) return;
    ignoreScrollUntil = 0;
    view.scrollTop = id === 'overview' ? 0 : relTop(view, el) - 8; // мгновенно: smooth не работает в фоновой вкладке
    if (window.innerWidth <= 1024) el.scrollIntoView({ block: 'start' });
    activeSection = id; renderQuicknav();
  }
  // Позиция элемента внутри прокручиваемого контейнера (offsetTop зависит от offsetParent, поэтому через rect).
  const relTop = (box, el) => box.scrollTop + el.getBoundingClientRect().top - box.getBoundingClientRect().top;
  function focusInsights() {
    if (S.panels.right) { S.panels.right = false; persistUi(); applyPanels(); }
    const target = $('ins-ai') || $('side');
    requestAnimationFrame(() => {
      if (window.innerWidth <= 1024) $('right').scrollIntoView({ block: 'start' }); else $('side').scrollTop = 0;
      if (target) { target.classList.remove('flash'); void target.offsetWidth; target.classList.add('flash'); }
      const c = $('qa-comment'); if (c) autosize(c);
    });
  }
  function updateActiveSection() {
    const view = $('case-view'), st = $('sec-steps'); if (!view || !st) return;
    const rv = $('sec-review'), y = view.scrollTop + 40;
    const atEnd = view.scrollTop + view.clientHeight >= view.scrollHeight - 4;
    const now = rv && (relTop(view, rv) <= y || (atEnd && view.scrollTop > 0)) ? 'review' : relTop(view, st) <= y ? 'steps' : 'overview';
    if (now !== activeSection) { activeSection = now; renderQuicknav(); }
  }

  // ---------------- Render: main ----------------
  function notices(i) {
    const out = [], w = peek(i), s = S.data.session && S.data.session.session;
    if (s && s.status === 'paused') out.push('<div class="notice"><span class="grow">⏸ Review was paused at ' + esc(s.paused_at) + ' (approved ' + ((s.counts || {}).approved ?? 0) + ', needs fix ' + ((s.counts || {}).needs_fix ?? 0) + ', pending ' + ((s.counts || {}).pending ?? 0) + ' of ' + (s.total ?? 0) + '). The session resumes with your next decision.</span><button class="btn sm" data-act="resume">Continue review</button></div>');
    if (w && w.restored && dirty(i)) out.push('<div class="notice info"><span class="grow">✎ <b>Unsaved draft restored</b> from ' + esc(w.restored.at) + (w.restored.origin === 'browser' ? ' — <b>browser-only copy</b>, not stored on the server' : ' (server autosave)') + '. Click <b>Save changes</b> to apply it.</span><button class="btn sm" data-act="discard">Discard draft</button></div>');
    if (stale(i)) out.push('<div class="notice err"><span class="grow"><b>This test case changed on the server after you started editing</b> (another tab, BA Update or a removal). Save is blocked so your edits do not overwrite the newer version. Copy what you need, then discard your draft to load the current version.</span><button class="btn sm" data-act="discard">Discard draft</button></div>');
    if (invalidated(i)) out.push('<div class="notice"><span class="grow">The test case changed after it was approved — a new QA decision is required.</span></div>');
    else if (review(i).edited && review(i).ba_update && statusOf(i) !== 'approved') out.push('<div class="notice"><span class="grow">Changed by BA Update ' + esc(review(i).ba_update.issue) + ' v' + esc(review(i).ba_update.decision_version) + ' — needs QA review. The changes are shown below; AI Reviewer Pass is not QA approval.</span></div>');
    else if (review(i).qa_fix && statusOf(i) !== 'approved') out.push('<div class="notice"><span class="grow">✦ Changed by <b>Fix with AI</b> — needs QA review. Check the changes in Review below; AI Reviewer Pass is not QA approval.</span></div>');
    else if (review(i).edited && statusOf(i) !== 'approved') out.push('<div class="notice"><span class="grow">✎ Edited in the Dashboard — needs another review. Use the QA comment to note what to take into account.</span></div>');
    return out.join('');
  }
  const prose = v => (String(v ?? '').trim() ? '<p class="prose">' + esc(v) + '</p>' : '<p class="prose none">Not specified</p>');

  function renderMain(keepScroll) {
    const view = $('case-view'), top = view.scrollTop;
    renderQuicknav();
    if (S.loadError) { view.innerHTML = '<div class="notice err"><span class="grow"><b>Could not load data:</b> ' + esc(S.loadError) + '. Make sure the server is running.</span><button class="btn sm" data-act="reload">Retry</button></div>'; renderActions(); return; }
    if (S.pausedView) { renderPaused(); renderActions(); return; }
    const i = S.selected, c0 = cases()[i];
    if (!c0) { view.innerHTML = '<div class="empty">No test cases yet. Create <code>output/draft/cases.json</code> with Claude Code.</div>'; renderActions(); return; }
    const w = work(i), c = w.case, st = statusOf(i), edit = S.mode === 'edit';
    const pr = String(c.priority || '').toLowerCase(), n = stepCount(c), level = L.levelOf(c);
    // Свойства кейса в View — одна компактная строка «ключ значение» (редактируются в Edit через qaseFieldsEdit).
    // Пустое значение — «Not set» (предупреждающим цветом: lint требует поле).
    const prop = (k, v, dot) => '<span class="prop"><span class="prop-k">' + k + '</span><span class="prop-v">' + (dot && v ? '<span class="dot ' + dot + '" aria-hidden="true"></span>' : '') + (v ? esc(v) : '<span class="warn-t">Not set</span>') + '</span></span>';
    const tags = (c.tags || []).filter(t => t !== level);
    const head =
      '<div class="case-head' + (edit ? '' : ' ch-compact') + '" id="sec-overview">' +
        '<div class="eyebrow"><span>TC ' + (i + 1) + ' of ' + cases().length + '</span><span aria-hidden="true">·</span><code>' + esc(c.case_key || '') + '</code>' +
          (edit ? '' : '<span class="pill ' + st + '" title="QA decision">' + L.STATUS_LABEL[st] + '</span>') + '</div>' +
        '<div class="ch-title">' + (edit ? '<label class="lbl" for="e-title">Title</label><textarea class="textarea auto" id="e-title" data-f="title" rows="1">' + esc(c.title) + '</textarea>'
              : '<h1 class="case-title">' + esc(c.title || '(untitled)') + '</h1>') + '</div>' +
        (edit ? '<div class="meta"><span class="pill ' + st + '" title="QA decision">' + L.STATUS_LABEL[st] + '</span></div>' : '<div class="props">' +
          prop('Status', c.status ? qLabel('status', c.status) : '', 's-draft') + prop('Priority', pr && pr !== 'undefined' ? cap(pr) : '', 'p-' + esc(pr)) +
          prop('Type', c.type ? qLabel('type', c.type) : '', 't-type') + prop('Level', level, 'l-level') + prop('Layer', c.layer ? qLabel('layer', c.layer) : '', 'y-layer') +
          prop('Automation', qLabel('automation', c.automation || 'is-not-automated'), '') + prop('Case Kind', L.caseKindOf(c, F().case_kind), '') + prop('Platform', L.customOf(c, F().platform), '') +
          (tags.length ? '<span class="prop ch-tags"><span class="prop-k">Tags</span><span class="tags">' + tags.map(t => '<span class="tag">' + esc(t) + '</span>').join('') + '</span></span>' : '') + '</div>') +
      '</div>';
    let body = '';
    if (edit) {
      body += qaseFieldsEdit(c) + tagsEdit(c);
      body += fieldEdit('description', 'Description', c.description, false);
      body += fieldEdit('preconditions', 'Preconditions', c.preconditions, true);
      body += fieldEdit('postconditions', 'Postconditions', c.postconditions, true);
      body += '<section class="field steps-sec" id="sec-steps">' + stepsHead(n) + '<div class="steps' + (S.showData ? ' with-data' : '') + '" id="steps">' + stepsEdit(c.steps || []) + '</div><button class="btn sm add-step" data-act="add-step">+ Add step</button></section>';
    } else {
      body += block('description', 'Description', c.description, false);
      body += block('preconditions', 'Preconditions', c.preconditions, true);
      if (String(c.postconditions ?? '').trim()) body += block('postconditions', 'Postconditions', c.postconditions, true); // пустой блок не занимает место
      body += '<section class="field steps-sec" id="sec-steps">' + stepsHead(n) + stepsView(c.steps || []) + '</section>';
    }
    view.innerHTML = notices(i) + head + (edit ? (baOf(i) ? '<div class="notice info"><span class="grow">BA Update ' + esc(baOf(i).issue) + ' v' + esc(baOf(i).version) + ' — ' + esc(baOf(i).label) + '. Switch to View to see the diff.</span></div>' : '') : baSection(i)) + body + reviewSection(i, w);
    const fit = () => view.querySelectorAll('textarea.auto').forEach(autosize); fit(); requestAnimationFrame(fit);
    if (keepScroll) view.scrollTop = top; else activeSection = 'overview';
    requestAnimationFrame(updateActiveSection);
    renderQuicknav();
    renderActions();
  }
  const stepsHead = n => '<div class="steps-hd"><h3>Steps &amp; Expected Results <span class="pill">' + plural(n, 'step') + '</span></h3>' +
    '<label class="check" title="Show the Test Data column. Hiding it does not change or remove data."><input type="checkbox" id="show-data"' + (S.showData ? ' checked' : '') + '> Show Test Data</label></div>';
  function block(f, label, v, counted) {
    const has = String(v ?? '').trim(), n = L.lineCount(v);
    return '<details class="sec" data-sec="' + f + '"' + (S.sections[f] !== false ? ' open' : '') + '><summary><span>' + label + '</span>' + (counted && has ? ' <span class="cnt">(' + n + ')</span>' : '') + '<span class="chev" aria-hidden="true"></span></summary>' + prose(v) + '</details>';
  }
  // Adaptive Review Block (вариант 3): вид поля QA Comment зависит от QA Status (L.commentExpanded).
  // Свернуть/раскрыть — только отображение: текст комментария хранится в рабочей копии кейса (S.ws) и автосохраняется как раньше.
  const RV_TIP = 'Comments are saved with Save changes, Needs Fix or Approve & Next. Comment-only changes preserve the current QA decision. AI Pass ≠ QA Approved.';
  function reviewSection(i, w) {
    const st = statusOf(i), k = keyOf(i), ai = (S.data.ai_reviews || {})[cases()[i].case_key];
    const open = L.commentExpanded(st, S.cmtOpen[k]), text = String(w.comment ?? ''), unsaved = commentDirty(i);
    const head = '<div class="rv-head"><h3>Review</h3><span class="pill ' + st + '" title="QA decision — changes only with Approve / Needs Fix">QA: ' + L.STATUS_LABEL[st] + '</span>' +
        (ai ? '<span class="pill ' + esc(ai.status) + '" title="AI recommendation. It does not change the QA decision.">AI: ' + esc(L.AI_STATUSES[ai.status] || ai.status) + '</span>' : '<span class="pill" title="No AI Reviewer result imported">AI: not imported</span>') +
        '<span class="info-tip" tabindex="0" role="button" aria-label="About QA comments" aria-describedby="rv-tip">i<span class="tip" role="tooltip" id="rv-tip">' + esc(RV_TIP) + '</span></span>' +
        '<span class="grow"></span><button class="btn sm ghost rv-ins" data-act="open-insights">Review Insights »</button></div>';
    const body = open
      ? '<div class="rv-lblrow"><label class="lbl" for="qa-comment">QA Comment</label>' + (unsaved ? '<span class="rv-unsaved">Unsaved</span>' : '') +
          (st !== 'needs_fix' ? '<button class="btn sm icon ghost rv-collapse" data-act="cmt-collapse" aria-label="Collapse QA comment" title="Collapse (the text is kept)">⌃</button>' : '') + '</div>' +
        '<textarea class="textarea auto" id="qa-comment" rows="2" maxlength="2000" placeholder="Describe what to fix or take into account…"' + (qfRunningHere(i) ? ' readonly title="Fix with AI is running — the comment is locked until it finishes"' : '') + '>' + esc(text) + '</textarea>'
      : '<button class="rv-row" data-act="cmt-open" aria-expanded="false" aria-controls="sec-review" title="' + (text.trim() ? 'Edit QA comment' : 'Add QA comment') + '">' +
          '<span class="rv-ico" aria-hidden="true">▤</span>' +
          (text.trim() ? '<span class="rv-text">' + esc(text) + '</span>' + (unsaved ? '<span class="rv-unsaved">Unsaved</span>' : '') + '<span class="rv-act" aria-hidden="true">✎</span>'
                       : '<span class="rv-text muted">Add QA comment</span><span class="rv-act" aria-hidden="true">+</span>') + '</button>';
    return '<section class="review-sec rv-' + st + (open ? ' open' : '') + '" id="sec-review" aria-label="Review">' + head + body + qfStartRow(i) + qfPanel(i) + '</section>';
  }
  function setCommentOpen(on, focus) {
    const k = keyOf(S.selected); S.cmtOpen[k] = !!on; renderMain(true);
    if (on && focus) { const c = $('qa-comment'); if (c) { c.focus({ preventScroll: true }); c.setSelectionRange(c.value.length, c.value.length); autosize(c); } }
    const r = $('sec-review'); if (r && on) { const v = $('case-view'); const b = r.getBoundingClientRect().bottom - v.getBoundingClientRect().bottom; if (b > 0) v.scrollTop += b + 8; }
  }
  // ---------------- Поля Qase и теги (Edit) ----------------
  // Справочник — S.data.fields (qa_config.json → review_fields). Значения по умолчанию ставит генератор; здесь их меняет QA.
  // Любое изменение — правка содержания: прежний Approve снимается (fingerprint), как и для текста кейса.
  const F = () => L.fieldsOr(S.data && S.data.fields);
  const qOpts = f => (F().options || {})[f] || [];
  const qLabel = (f, v) => L.optionLabel(qOpts(f), v);
  const UNVERIFIED_TIP = 'Qase value is not confirmed by a project export — check before import (validate_qase_cases.py warns).';
  function qSelect(f, label, value, opts) {
    const list = L.fieldOptions(opts || qOpts(f), value), cur = list.find(o => o.value === String(value ?? ''));
    return '<div class="qf"><label class="lbl" for="q-' + f + '">' + label + '</label><select class="select" id="q-' + f + '" data-qf="' + f + '">' +
      list.map(o => '<option value="' + esc(o.value) + '"' + (o.value === String(value ?? '') ? ' selected' : '') + '>' + esc(o.label) + (o.verified === false && !o.unknown ? ' *' : '') + '</option>').join('') +
      (cur ? '' : '<option value="" selected disabled>—</option>') + '</select>' +
      (cur && cur.verified === false ? '<span class="qf-note" title="' + esc(UNVERIFIED_TIP) + '">* not confirmed in Qase export</span>' : '') + '</div>';
  }
  function qaseFieldsEdit(c) {
    const fl = F(), lv = Object.values(fl.level_tags || {}).filter(Boolean);
    const levelOpts = lv.map(t => ({ value: t, label: t, verified: true }));
    return '<section class="field qfields" aria-label="Qase fields"><div class="qf-grid">' +
      qSelect('status', 'Status', c.status) + qSelect('priority', 'Priority', c.priority || 'undefined') + qSelect('type', 'Type', c.type) +
      qSelect('level', 'Level', L.levelOf(c) || lv.find(t => (c.tags || []).includes(t)) || '', levelOpts) +
      qSelect('layer', 'Layer', c.layer || '') + qSelect('automation', 'Automation status', c.automation || 'is-not-automated') + qSelect('case_kind', 'Case Kind', L.caseKindOf(c, fl.case_kind)) +
      qSelect('platform', 'Platform', L.customOf(c, fl.platform)) +
      '</div><p class="muted small">Level and Layer also set their tags. Changing Level does not change Priority / Type — set them yourself if needed.</p></section>';
  }
  function tagsEdit(c) {
    const fl = F(), free = L.freeTags(c, fl), sys = (c.tags || []).filter(t => !free.includes(t)), warn = L.tagWarnings(c, fl);
    const area = (fl.area_tags || []).filter(t => !(c.tags || []).some(x => x.toLowerCase() === t.toLowerCase()));
    return '<section class="field tags-edit" id="sec-tags"><label class="lbl" for="tag-input">Tags</label>' +
      '<div class="tag-box">' + sys.map(t => '<span class="tag sys" title="Set by Level / Layer">' + esc(t) + '</span>').join('') +
        free.map(t => '<span class="tag ed">' + esc(t) + '<button type="button" class="tag-x" data-act="tag-remove" data-tag="' + esc(t) + '" aria-label="Remove tag ' + esc(t) + '" title="Remove">×</button></span>').join('') +
        '<input class="tag-in" id="tag-input" placeholder="Add tag, Enter" autocomplete="off" maxlength="80"></div>' +
      (area.length ? '<div class="tag-sugg"><span class="muted small">Area:</span>' + area.map(t => '<button type="button" class="btn sm ghost" data-act="tag-add" data-tag="' + esc(t) + '">+ ' + esc(t) + '</button>').join('') + '</div>' : '') +
      (warn.length ? '<ul class="tag-warn">' + warn.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>' : '') + '</section>';
  }
  function editCase(fn, focusId) {
    const w = work(); if (!w) return; fn(w.case); onEdit();
    const top = $('case-view').scrollTop; renderMain(true); $('case-view').scrollTop = top;
    if (focusId) { const el = $(focusId); if (el) el.focus({ preventScroll: true }); }
  }
  function addTagText(text) {
    let r; editCase(c => { r = L.addTags(c, text, F()); }, 'tag-input');
    if (r && r.rejected.length) toast(r.rejected.map(x => '"' + x.tag + '" — ' + (x.reason === 'reserved' ? 'use Level / Layer' : 'already added')).join('; '), 'warn', 5000);
  }
  function fieldEdit(f, label, v, optional) {
    return '<section class="field"><label class="lbl" for="e-' + f + '">' + label + (optional ? ' <span class="opt">optional</span>' : '') + '</label>' +
      '<textarea class="textarea auto" id="e-' + f + '" data-f="' + f + '" rows="1">' + esc(v) + '</textarea></section>';
  }
  // Таблица шагов: колонки и ширины из L.stepColumns(showData). Пустое значение показывается как «—» только в интерфейсе — данные не меняются.
  function stepsView(steps) {
    if (!steps.length) return '<p class="prose none">No steps.</p>';
    const cols = L.stepColumns(S.showData), H = { num: '#', action: 'Action', data: 'Test Data', expected_result: 'Expected Result' };
    return '<table class="steps-tbl' + (S.showData ? ' with-data' : '') + '"><colgroup>' + cols.map(([k, p]) => '<col class="col-' + k + '" style="width:' + p + '%">').join('') + '</colgroup>' +
      '<thead><tr>' + cols.map(([k]) => '<th scope="col" class="c-' + k + '">' + H[k] + '</th>').join('') + '</tr></thead><tbody>' +
      steps.map((s, i) => '<tr>' + cols.map(([k]) => k === 'num' ? '<td class="c-num">' + (i + 1) + '</td>'
        : '<td class="c-' + k + (String(s[k] ?? '').trim() ? '' : ' empty-cell') + '"><span class="lbl-inline">' + H[k] + '</span>' + (String(s[k] ?? '').trim() ? esc(s[k]) : '—') + '</td>').join('') + '</tr>').join('') + '</tbody></table>';
  }
  function stepsEdit(steps) {
    if (!steps.length) return '<div class="empty">No steps — add at least one.</div>';
    return steps.map((s, i) => '<div class="step-edit" data-row="' + i + '">' +
      '<div class="step-side"><span class="num">' + (i + 1) + '</span><button class="handle" type="button" data-drag="' + i + '" title="Drag to reorder" aria-label="Drag step ' + (i + 1) + '">⠿</button></div>' +
      ta(i, 'action', 'Action', s.action) + (S.showData ? ta(i, 'data', 'Test Data', s.data) : '') + ta(i, 'expected_result', 'Expected Result', s.expected_result) +
      '<div class="step-tools"><button class="btn sm icon" data-act="step-move" data-i="' + i + '" data-d="-1" title="Move up" aria-label="Move step ' + (i + 1) + ' up"' + (i === 0 ? ' disabled' : '') + '>↑</button>' +
      '<button class="btn sm icon" data-act="step-move" data-i="' + i + '" data-d="1" title="Move down" aria-label="Move step ' + (i + 1) + ' down"' + (i === steps.length - 1 ? ' disabled' : '') + '>↓</button>' +
      '<button class="btn sm icon" data-act="step-insert" data-i="' + (i + 1) + '" title="Insert step below" aria-label="Insert step after ' + (i + 1) + '">＋</button>' +
      '<button class="btn sm icon danger" data-act="step-delete" data-i="' + i + '" title="Delete step" aria-label="Delete step ' + (i + 1) + '">✕</button></div></div>').join('');
  }
  const ta = (i, f, lbl, v) => '<div><label class="lbl" for="s' + i + '-' + f + '">' + lbl + '</label><textarea class="textarea auto" id="s' + i + '-' + f + '" data-step="' + i + '" data-field="' + f + '" rows="1">' + esc(v) + '</textarea></div>';
  function autosize(el) {
    if (!el || !el.offsetParent) return;
    const row = el.dataset && el.dataset.step != null ? el.closest('.step-edit') : null;
    if (row) return fitStepRow(row);
    el.style.height = 'auto'; el.style.height = (el.scrollHeight + 2) + 'px';
  }
  // Action / Test data / Expected result одного шага — одинаковой высоты (по самому длинному полю),
  // если колонки стоят в ряд; на узком экране (поля друг под другом) каждое поле по своему содержимому.
  function fitStepRow(row) {
    const tas = [...row.querySelectorAll('textarea[data-step]')];
    tas.forEach(t => { t.style.height = 'auto'; });
    // В ряд: № + Action + [Test Data] + Expected (3–4 колонки); на узком экране сетка в 2 колонки (№ + поле).
    const inline = getComputedStyle(row).gridTemplateColumns.split(' ').length > 2;
    if (inline) { const h = Math.max(...tas.map(t => t.scrollHeight)) + 2; tas.forEach(t => { t.style.height = h + 'px'; }); }
    else tas.forEach(t => { t.style.height = (t.scrollHeight + 2) + 'px'; });
  }
  const fitAll = () => { document.querySelectorAll('#case-view textarea.auto').forEach(autosize); autosize($('qa-comment')); };

  function editSteps(fn, focusSel) {
    const w = work(); w.case.steps = w.case.steps || [];
    fn(w.case.steps);
    w.case.steps.forEach((s, i) => { s.position = i + 1; });
    const box = $('steps'); if (box) { box.innerHTML = stepsEdit(w.case.steps); box.querySelectorAll('textarea.auto').forEach(autosize); }
    const h = box && box.closest('.field') && box.closest('.field').querySelector('h3 .pill'); if (h) h.textContent = plural(w.case.steps.length, 'step');
    if (focusSel) { const el = document.querySelector(focusSel); if (el) el.focus(); }
    onEdit(); renderList();
  }

  function renderPaused() {
    const s = (S.data.session && S.data.session.session) || {}, c = s.counts || {};
    $('case-view').innerHTML = '<div class="paused-box"><h2>Review session paused</h2><p>All edits and comments are saved (' + esc(s.paused_at) + '). <b>This does not mean the test cases are approved</b> — QA decisions were not changed.</p>' +
      '<div class="ov-stats" style="margin:16px 0"><span class="ov-stat approved"><b>' + (c.approved ?? 0) + '</b> Approved</span><span class="ov-stat needs_fix"><b>' + (c.needs_fix ?? 0) + '</b> Needs Fix</span><span class="ov-stat pending"><b>' + (c.pending ?? 0) + '</b> Pending</span><span class="ov-stat"><b>' + (s.total ?? 0) + '</b> Total</span></div>' +
      (S.stopped ? '<div class="notice"><span class="grow"><b>Server stopped.</b> Click <b>▶ Start server</b> to continue — the last test case opens automatically. If the server process has exited, run <code>python3 review/server.py</code>; the page reconnects by itself.</span><button class="btn sm primary" data-act="start">▶ Start server</button></div>'
                 : '<button class="btn primary" data-act="resume">▶ Continue review</button>') + '</div>';
  }

  // ---------------- Render: action bar ----------------
  function renderActions() {
    const bar = $('actionbar');
    const i = S.selected, has = !!cases()[i] && !S.pausedView && !S.loadError;
    if (!has) { bar.innerHTML = ''; return; }
    const st = statusOf(i), w = work(i), errs = L.validCase(L.normalizeCase(w.case));
    const order = L.filterCases(cases(), reviews(), S.filters, baData());
    const prev = L.neighbor(order, i, -1), next = L.neighbor(order, i, 1);
    const lock = qfRunningHere(i), b = S.busy || lock ? ' disabled' : '';
    bar.innerHTML =
      '<div class="ab-left"><span class="savestate" id="savestate" aria-live="polite"></span><span class="ab-sep" aria-hidden="true"></span>' + footerStats() + '</div>' +
      '<div class="ab-right"><button class="btn" data-act="prev"' + (prev == null || S.busy ? ' disabled' : '') + ' title="Previous (Alt+↑)" aria-label="Previous">←<span class="ab-t"> Previous</span></button>' +
      '<button class="btn" id="btn-save" data-act="save" title="' + (lock ? 'Fix with AI is running for this test case' : 'Ctrl/⌘+S') + '"' + (lock ? ' disabled' : '') + '>Save changes</button>' +
      '<span class="ab-gap"></span><button class="btn danger" data-act="needs-fix" aria-pressed="' + (st === 'needs_fix') + '"' + b + ' title="Mark: the test case needs rework">' + (st === 'needs_fix' ? '✗ Needs Fix' : 'Needs Fix') + '</button>' +
      '<button class="btn success" data-act="approve-next" aria-pressed="' + (st === 'approved') + '"' + (errs.length || S.busy || lock || qbRunning() ? ' disabled' : '') + ' title="' + esc(lock ? 'Fix with AI is running for this test case' : errs.length ? 'Fix validation errors first: ' + errs.join('; ') : 'Save the Approved decision and open the next test case') + '">' + (st === 'approved' ? '✓ Approved · Next' : 'Approve &amp; Next') + '</button>' +
      (showFixAll() && !dirty(i) ? '<button class="btn primary qb-btn" data-act="fix-all"' + (S.busy || baRunning() || qfRun() ? ' disabled' : '') + ' title="All test cases are reviewed. Let AI fix every Needs Fix test case by its QA comment; changed test cases return to Pending for your review.">✦ Fix all with AI (' + L.counts(cases(), reviews()).needs_fix + ')</button>' : '') +
      '<span class="ab-gap"></span><button class="btn" data-act="next"' + (next == null || S.busy ? ' disabled' : '') + ' title="Next (Alt+↓)" aria-label="Next"><span class="ab-t">Next </span>→</button></div>';
    renderSaveState();
  }

  // Единый footer (Single-row Footer): статистика ревью из реальных данных (L.counts / L.progress — расчёт не меняется).
  // Счётчики фильтруют список кейсов по статусу (Total — сброс фильтра статуса). При узком центре — компактный раскрываемый блок.
  function footerStats() {
    const c = L.counts(cases(), reviews()), pg = L.progress(cases(), reviews()), f = S.filters.status;
    const w = n => (c.total ? (n / c.total) * 100 : 0).toFixed(2) + '%';
    const stat = (v, label, n, cls) => '<button class="ab-stat ' + cls + '" data-act="stat-filter" data-v="' + v + '" aria-pressed="' + (f === v) + '" title="' + (v === 'all' ? 'Show all test cases' : 'Show only ' + label + ' test cases') + '">' + label + ' <b>' + n + '</b></button>';
    const tip = 'Review progress ' + pg.review + '%: reviewed ' + pg.reviewed + ' of ' + c.total + ' (Approved + Needs Fix) · approved ' + c.approved + ' of ' + c.total + ' (' + pg.approval + '%)';
    const body = stat('all', 'Total', c.total, '') + stat('approved', 'Approved', c.approved, 'approved') + stat('needs_fix', 'Needs Fix', c.needs_fix, 'needs_fix') + stat('pending', 'Pending', c.pending, 'pending') +
      '<span class="ab-prog" title="' + esc(tip) + '" role="img" aria-label="' + esc(tip) + '"><span class="bar"><i class="b-approved" style="width:' + w(c.approved) + '"></i><i class="b-needs_fix" style="width:' + w(c.needs_fix) + '"></i></span><b>' + pg.review + '%</b></span>';
    return '<div class="ab-stats" role="group" aria-label="Review status">' + body + '</div>' +
      '<details class="ab-stats-compact"><summary title="' + esc(tip) + '"><b>' + pg.reviewed + '/' + c.total + '</b><span class="ab-cw"> reviewed</span> · ' + pg.review + '%</summary><div class="ab-pop" role="group" aria-label="Review status">' + body + '</div></details>';
  }

  // ---------------- Render: Review Insights ----------------
  function renderSide() {
    const side = $('side'), i = S.selected, c0 = cases()[i];
    if (!c0 || S.loadError) { side.innerHTML = '<div class="empty">No test case selected.</div>'; $('insights-nav').innerHTML = ''; $('insights-ai').innerHTML = ''; $('rail-badges').innerHTML = ''; return; }
    const w = work(i), c = w.case, ai = (S.data.ai_reviews || {})[c0.case_key], st = statusOf(i);
    const oq = c.open_questions || [];
    const reqs = reqItems();
    const refs = [...new Set(String(c0.source_ref || '').match(/(?:[A-Z]+\d+-)?AC-\d+/g) || [])];
    const linked = reqs.filter(e => refs.includes(e.id));
    const missing = refs.filter(r => reqs.length && !reqs.some(e => e.id === r));
    const aiName = ai ? (L.AI_STATUSES[ai.status] || ai.status) : '';
    $('insights-ai').innerHTML = ai ? '<span class="pill ' + esc(ai.status) + '" title="AI recommendation">AI · ' + esc(aiName) + '</span>' : '<span class="pill" title="No AI Reviewer result">AI · —</span>';
    $('rail-badges').innerHTML = '<span class="rail-ai ' + (ai ? esc(ai.status) : 'none') + '" title="' + esc(ai ? 'AI Review: ' + aiName : 'AI Review: not imported') + '">AI</span>' +
      '<span class="pill ' + (oq.length ? 'warn' : '') + '" title="' + plural(oq.length, 'open question') + '">' + oq.length + '</span>';
    const MAXQ = 3;
    side.innerHTML =
      '<section class="card ins ins-ai" id="ins-ai" aria-label="AI Recommendation"><h3><span class="ins-tag">AI Recommendation</span><span class="grow"></span>' + (ai ? '<span class="pill ' + esc(ai.status) + '">' + esc(aiName) + '</span>' : '<span class="pill">Not imported</span>') + '</h3>' +
        (ai ? '<div class="kv">' + (ai.comment ? esc(ai.comment) : '<span class="prose none">No comment</span>') + '</div>' + (ai.evidence ? '<div class="kv ev"><small>Evidence</small><span class="mono">' + esc(ai.evidence) + '</span></div>' : '')
            : '<div class="kv prose none">No AI Reviewer result for this test case (work/ai_review.json → scripts/reviewer_to_dashboard.py).</div>') +
        '<div class="hint">AI recommends, QA decides. AI Pass ≠ QA Approved.</div></section>' +
      '<section class="card ins ins-val" aria-label="Validation" id="ins-val"></section>' + qfHistoryCard(i) +
      '<section class="card ins ins-oq" id="ins-oq" aria-label="Open Questions"><h3><span class="grow">Open Questions</span><span class="pill ' + (oq.length ? 'warn' : '') + '">' + oq.length + '</span></h3>' +
        (oq.length ? '<ul>' + oq.slice(0, MAXQ).map(q => '<li>' + esc(q) + '</li>').join('') + '</ul>' + '<button class="link" data-act="goto-oq">' + (oq.length > MAXQ ? 'Show all ' + oq.length + ' in Open Questions' : 'Open in Open Questions') + ' →</button>' : '<div class="kv prose none">No open questions.</div>') + '</section>' +
      '<section class="card ins ins-qa" id="ins-qa" aria-label="QA Decision"><h3><span class="ins-tag qa">QA Decision</span><span class="grow"></span><span class="pill ' + st + '">' + L.STATUS_LABEL[st] + '</span></h3>' +
        '<div class="kv">' + (savedComment(i) ? esc(savedComment(i)) : '<span class="prose none">No QA comment</span>') + '</div>' +
        '<button class="link" data-act="goto-sec" data-sec="review">Edit comment in Review →</button></section>' +
      '<section class="card ins" id="ins-req" aria-label="Evidence: linked requirements"><h3><span class="grow">Evidence · Linked requirements</span><span class="pill">' + linked.length + '</span></h3>' +
        (linked.length ? linked.map(e => '<div class="req"><code>' + esc(e.id) + '</code><span class="req-q">' + esc(e.quote) + '</span></div>').join('')
          : '<div class="kv prose none">' + (reqs.length ? 'No linked requirements found in work/ac.json.' : 'No requirements data (work/ac.json).') + '</div>') +
        (missing.length ? '<div class="hint">source_ref IDs missing from ac.json: ' + missing.map(esc).join(', ') + '</div>' : '') + '</section>';
    renderValidation();
  }
  function validationErrors() {
    const i = S.selected;
    return caseDirty(i) ? L.validCase(L.normalizeCase(work(i).case)) : ((S.data.validation || {})[String(i)] || []);
  }
  function renderInsightsNav() {
    const nav = $('insights-nav'), i = S.selected, c0 = cases()[i]; if (!nav || !c0) return;
    const w = work(i), ai = (S.data.ai_reviews || {})[c0.case_key], errs = validationErrors(), oq = (w.case.open_questions || []).length, st = statusOf(i);
    const b = (id, label, badge) => '<button class="in-btn" data-act="goto-ins" data-ins="' + id + '">' + label + badge + '</button>';
    nav.innerHTML =
      b('ins-ai', 'AI', ai ? ' <span class="dot ai-dot ' + esc(ai.status) + '"></span>' : '') +
      b('ins-val', 'Validation', ' <span class="pill ' + (errs.length ? 'err' : 'ok') + '">' + (errs.length || 'OK') + '</span>') +
      b('ins-oq', 'Questions', ' <span class="pill ' + (oq ? 'warn' : '') + '">' + oq + '</span>') +
      b('ins-qa', 'Decision', ' <span class="dot st-dot ' + st + '"></span>') + b('ins-req', 'Evidence', '');
  }
  function renderValidation() {
    const el = $('ins-val'); if (!el || !cases()[S.selected]) return;
    const isDirty = caseDirty(S.selected), errs = validationErrors();
    el.innerHTML = '<h3><span class="grow">Validation</span><span class="pill ' + (errs.length ? 'err' : 'ok') + '">' + (errs.length ? plural(errs.length, 'issue') : 'OK') + '</span></h3>' +
      (errs.length ? '<ul>' + errs.map(e => '<li>' + esc(e) + '</li>').join('') + '</ul>' : '<div class="kv">Required fields are filled. Semantics are checked by AI Reviewer and QA.</div>') +
      (isDirty ? '<div class="hint">Checks the current unsaved version; the server validates again on save.</div>' : '');
    renderInsightsNav();
  }
  const reqItems = () => (S.data && S.data.requirements && S.data.requirements.items) || [];

  // ---------------- Render: Discrepancy Registry ----------------
  function renderQuestions() {
    const root = $('view-questions'); if (!root) return;
    if (S.loadError) { root.innerHTML = '<div class="notice err">Data not loaded: ' + esc(S.loadError) + '</div>'; return; }
    const all = questions(), cnt = k => L.filterDiscrepancies(all, { kind: k }).length;
    // Нулевые чипы скрыты (кроме All / Open / Blocking и выбранного): числа те же, что в фильтре, без шума.
    const keep = k => ['all', 'open', 'blocking'].includes(k) || S.oq.kind === k || cnt(k) > 0;
    const chips = (label, list) => '<div class="rq-fgroup"><span class="rq-flabel" aria-hidden="true">' + label + '</span><div class="chips" role="group" aria-label="' + label + ' filter">' + list.filter(([k]) => keep(k)).map(([k, l]) =>
      '<button class="chip" data-act="oq-kind" data-v="' + k + '" aria-pressed="' + (S.oq.kind === k) + '">' + l + ' <b>' + cnt(k) + '</b></button>').join('') + '</div></div>';
    root.innerHTML =
      '<section class="oq-summary"><div class="rq-top"><h2><span title="Findings from comparing requirements and related sources. Test execution questions stay in Test Cases.">Requirements Review</span></h2>' + rqRunLine() +
        '<div class="row rq-actions"><button class="btn sm" data-act="req-copy">Copy questions</button><button class="btn sm primary" data-act="req-export">Export Questions</button></div></div>' +
        '<div class="rq-filters">' + chips('Status', L.REQ_STATUS_FILTERS) + chips('Type', L.REQ_TYPE_FILTERS) +
          '<div class="rq-search"><label class="sr-only" for="oq-q">Search requirements findings</label><input class="input" id="oq-q" type="search" placeholder="Search ID, question, source, AC or story" value="' + esc(S.oq.q) + '" autocomplete="off"><span class="list-meta" id="oq-count"></span></div></div>' +
        '</section>' +
      '<div class="oq-scroll" id="oq-scroll"></div>';
    renderQuestionTable();
  }
  /** One chip per source kind with a count (Wiki ×2), not a repeated chip per quoted fragment. */
  function srcChips(sources) {
    const n = new Map(); (sources || []).forEach(s => { const k = s.kind || 'unknown'; n.set(k, (n.get(k) || 0) + 1); });
    return [...n].map(([k, c]) => '<span class="ev-chip" title="' + esc((L.SOURCE_LABEL || {})[k] || k) + '">' + esc(SRC_SHORT[k] || (L.SOURCE_LABEL || {})[k] || k) + (c > 1 ? ' ×' + c : '') + '</span>').join('');
  }
  const SRC_SHORT = { story: 'US', acceptance_criteria: 'AC', business_analysis: 'BA', implementation: 'UI', document: 'Doc', unknown: '?' };
  const fmtStamp = v => { const s = String(v || ''), t = /T(\d{2}:\d{2})/.exec(s); return fmtDay(s) + (t ? ' ' + t[1] : ''); };
  const fmtDay = v => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v || '')); return m ? m[3] + '.' + m[2] + '.' + m[1] : String(v || ''); };
  /** «Was Requirements Review run for this feature?» — an empty list must not look the same as a run with zero findings. */
  function rqRunLine() {
    const r = L.reviewRun(S.data && S.data.discrepancies);
    if (!r.ran) return '<p class="rq-run warn-t small">Requirements Review not run for this feature. Findings appear after a Requirements Review run (Requirements Review Only or Full Analysis).</p>';
    return '<span class="rq-run small muted">Last run ' + esc(fmtDay(r.at) || '—') + (r.status && r.status !== 'completed' ? ' · ' + esc(r.status) : '') + '</span>';
  }
  function renderQuestionTable() {
    const sc = $('oq-scroll'); if (!sc) return;
    const all = questions(), list = L.filterDiscrepancies(all, S.oq);
    $('oq-count').textContent = list.length + ' of ' + all.length;
    if (!all.length) { sc.innerHTML = L.reviewRun(S.data && S.data.discrepancies).ran ? '<div class="empty"><b>No requirements findings.</b><br>The last Requirements Review run found no discrepancies, gaps or ambiguities.</div>'
      : '<div class="empty"><b>No requirements findings yet.</b><br>Run Requirements Review Only or Full Analysis; test cases are not required. Test case open questions stay in Test Cases.</div>'; return; }
    if (!list.length) { sc.innerHTML = '<div class="empty">No requirements findings match the search or filters.</div>'; return; }
    const st = g => { const t = g.status.replaceAll('_', ' '); return t.charAt(0).toUpperCase() + t.slice(1); };
    // Открытые блокирующие — первыми (стабильная сортировка сохраняет порядок внутри групп).
    const blk = g => !L.CLOSED_REQ_STATUS.includes(g.status) && (g.blocks_development || g.severity === 'blocking');
    const rows = list.map((g, i) => [g, i]).sort((a, b) => (blk(b[0]) - blk(a[0])) || (a[1] - b[1])).map(x => x[0]);
    const rowCls = g => blk(g) ? 'oq-blocking' : (g.blocks_development ? 'oq-conflict' : '');
    sc.innerHTML = '<table class="tm oq-tbl"><thead><tr><th scope="col" class="c-oid">ID</th><th scope="col" class="c-oq">Question / Title</th><th scope="col" class="c-otype">Type</th><th scope="col" class="c-osev">Severity</th><th scope="col" class="c-ost">Status</th><th scope="col" class="c-osrc">Sources</th></tr></thead><tbody>' +
      rows.map(g => '<tr class="' + rowCls(g) + '"><td class="c-oid"><b class="mono">' + esc(g.id) + '</b></td><td><details class="rq-detail" data-rq="' + esc(g.id) + '"' + (S.rqOpen[g.id] ? ' open' : '') + '><summary><b>' + esc(g.title || g.question || g.texts[0] || '—') + '</b></summary></details></td>' +
        '<td>' + esc(g.typeLabel || (L.ISSUE_TYPE_LABEL || {})[g.type] || g.type) + '</td><td>' + (g.severity ? '<span class="sev-pill dq-' + esc(g.severity) + '">' + esc(g.severity) + '</span>' : '<span class="dash" title="Not rated: set after a Requirements Review run">—</span>') + (g.blocks_development ? '<span class="sev-pill dq-blocking rq-blk">Blocking</span>' : '') + '</td><td>' + esc(st(g)) +
        (g.needs_reconfirmation ? '<small class="warn-t rq-flag">reconfirm</small>' : '') + (L.testUpdateView(g).pending ? '<small class="warn-t rq-flag">cases not updated</small>' : '') + '</td><td>' + srcChips(g.sources) + '</td></tr>' +
        (S.rqOpen[g.id] ? '<tr class="rq-card-row ' + rowCls(g) + '"><td></td><td colspan="5">' + reqCard(g) + '</td></tr>' : '')).join('') +
      '</tbody></table>' + (list.some(g => !g.explicit) ? '<p class="tbl-note">Rows without severity come from AC analysis notes (CONFLICT / NEEDS_CLARIFICATION); a Requirements Review run turns them into findings with sources.</p>' : '');
  }
  const safeUrl = u => /^https?:\/\//i.test(String(u || '').trim()) ? String(u).trim() : '';
  const marked = (text, values) => L.highlightParts(text, values).map(p => p.hit ? '<mark class="rq-val">' + esc(p.t) + '</mark>' : esc(p.t)).join('');
  const AI_LABEL = { implementation: ['AI description of screenshot', 'Written by the AI from a screenshot of the current build. Not a quote.'],
    figma: ['AI description of design', 'Written by the AI from the design. Not a quote.'] };
  /** Источник (или несколько с одинаковой цитатой): одна строка меты, ссылка-иконка, цитата или AI-описание. */
  function rqSource(grp) {
    const s = grp[0], kinds = [...new Set(grp.map(x => (L.SOURCE_LABEL || {})[x.kind] || x.kind || 'Source'))];
    // Дата версии не повторяется, если она уже есть в названии или ссылке источника (ISO или дд.мм.гггг).
    const hasDate = (x, v) => { const t = (x.label || '') + ' ' + (x.ref || ''); return t.includes(String(v).slice(0, 10)) || t.includes(fmtDay(v)); };
    const meta = grp.map(x => [x.label && !kinds.includes(x.label) ? x.label : '', x.ref && x.ref !== x.url ? x.ref : '', x.version && !hasDate(x, x.version) ? fmtDay(x.version) : ''].filter(Boolean).join(' · ')).filter(Boolean);
    const links = grp.map(x => safeUrl(x.url)).filter(Boolean).map((u, i, a) => '<a class="rq-open" href="' + esc(u) + '" target="_blank" rel="noopener noreferrer" title="Open source' + (a.length > 1 ? ' ' + (i + 1) : '') + '" aria-label="Open source">↗</a>').join('');
    const head = '<div class="rq-src-h"><b>' + esc(kinds.join(' + ')) + '</b>' + (grp.length > 1 ? '<span class="rq-same">same wording</span>' : '') + '<span class="rq-links">' + links + '</span></div>' +
      (meta.length ? '<div class="rq-src-m" title="' + esc(meta.join('\n')) + '">' + meta.map(esc).join('<br>') + '</div>' : '');
    const ai = AI_LABEL[s.kind] || ['AI description', 'Written by the AI. Not a quote.'];
    const body = s.quote ? '<blockquote>' + marked(s.quote, s.values) + '</blockquote>'
      : s.visual_description ? '<span class="rq-kind ai" title="' + ai[1] + '">' + ai[0] + '</span><p class="rq-ai">' + marked(s.visual_description, s.values) + '</p>'
      : '<p class="dash">No requirement text recorded for this source.</p>';
    return '<div class="rq-src">' + head + body + '</div>';
  }
  /** Источники с одинаковой цитатой (Wiki и User Story слово в слово) показываются одной карточкой. */
  function groupSources(list) {
    const out = [], by = new Map();
    list.forEach(s => { const k = s.quote ? String(s.quote).replace(/\s+/g, ' ').trim().toLowerCase() : ''; if (k && by.has(k)) by.get(k).push(s); else { const g = [s]; out.push(g); if (k) by.set(k, g); } });
    return out;
  }
  /** «Ожидаемо» (требования) vs «Фактически» (сборка), если есть обе стороны; иначе — обычная сетка. */
  function rqSources(list) {
    if (!list.length) return '';
    const act = list.filter(s => s.kind === 'implementation'), exp = list.filter(s => s.kind !== 'implementation');
    const col = (t, xs) => '<div class="rq-col"><span class="rq-col-h">' + t + '</span>' + groupSources(xs).map(rqSource).join('') + '</div>';
    return act.length && exp.length
      ? '<section aria-label="Source comparison"><div class="rq-vs">' + col('Expected', exp) + '<span class="rq-vs-sep" aria-hidden="true">vs</span>' + col('Actual', act) + '</div></section>'
      : '<section><small>Source comparison</small><div class="rq-sources">' + groupSources(list).map(rqSource).join('') + '</div></section>';
  }
  function reqCard(g) {
    const stories = L.issueStories(g), tu = L.testUpdateView(g), resolved = g.status === 'resolved' && !!String(g.decision || '').trim();
    const edit = S.rqEdit[g.id];
    const ctxLabel = { discrepancy: 'Difference', missing_requirement: 'What is missing', ambiguity: 'Why it is ambiguous', untestable_requirement: 'Why it cannot be verified' }[g.issue_type || g.type] || 'Context';
    // ID, тип, статус и заголовок уже в строке таблицы — в карточке только то, чего там нет.
    const flags = stories.map(x => '<span class="mono rq-us">' + esc(x) + '</span>').join('') +
      (g.needs_reconfirmation ? '<span class="pill warn">Needs reconfirmation</span>' : '') + (tu.label ? '<span class="pill ' + (tu.pending ? 'warn' : 'approved') + '">' + esc(tu.label) + '</span>' : '');
    const head = '<div class="rq-head">' + flags + rqCases(g) + rqTriage(g) + '</div>';
    const ctx = g.context ? '<section><small>' + ctxLabel + '</small><p>' + esc(g.context) + '</p></section>' : '';
    const q = '<section class="rq-q"><div class="rq-q-h"><small>Question to BA</small><button class="btn sm" data-act="rq-copy-one" data-id="' + esc(g.id) + '">⧉ Copy question</button></div><p>' + esc(g.question || g.title || '') + '</p>' +
      ((g.impact || []).length ? '<p class="muted small">Impact: ' + g.impact.map(esc).join(' · ') + '</p>' : '') + '</section>';
    const btn = '<button class="btn sm ghost rq-collapse" data-act="rq-collapse" data-id="' + esc(g.id) + '">▴ Collapse</button>';
    // Свёрнутая форма решения: Collapse в той же строке; иначе — отдельной строкой внизу.
    const inline = g.explicit && !edit && !resolved;
    return '<div class="req-card rq2">' + head + rqSources(g.sources || []) + ctx + q + rqResolution(g, resolved, edit, tu, inline ? btn : '') + (inline ? '' : '<div class="rq-foot">' + btn + '</div>') + '</div>';
  }
  function rqResolution(g, resolved, edit, tu, collapseBtn) {
    if (!g.explicit) return '<section class="rq-res"><p class="muted small">From AC analysis notes. A decision is recorded after a Requirements Review run adds this finding to the registry.</p></section>';
    const hist = L.decisionHistory(g).filter(h => h.from), histHtml = hist.length ? '<details class="rq-hist"><summary>Previous decisions (' + hist.length + ')</summary>' +
      hist.map(h => '<div><span class="muted small">Replaced ' + esc(fmtStamp(h.at)) + (h.version ? ' by v' + h.version : '') + '</span><p>' + esc(h.from) + '</p></div>').join('') + '</details>' : '';
    const reconf = g.needs_reconfirmation ? '<div class="notice warn-n">Sources changed after this decision. Reconfirm it with BA, then Edit resolution and apply it again. Export stays blocked until then; the current decision stays in force.</div>' : '';
    const id = esc(g.id), busy = !!(S.data && ((S.data.ba_update && S.data.ba_update.running) || (S.data.qa_fix && S.data.qa_fix.running)));
    if (resolved && !edit) {
      const ref = String(g.decision_ref || ''), url = safeUrl(ref);
      return '<section class="rq-res"><div class="rq-q-h"><small>Agreed Implementation' + (g.decision_version ? ' · v' + g.decision_version : '') + (g.decided_at ? ' · ' + esc(fmtStamp(g.decided_at)) : '') + '</small>' +
        (tu.running ? '' : '<button class="btn sm" data-act="rq-edit" data-id="' + id + '">Edit resolution</button>') + '</div>' + reconf +
        '<p class="rq-decision-text">' + esc(g.decision) + '</p>' + (ref ? '<p class="small">Decision reference: ' + (url ? '<a href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' + esc(ref) + '</a>' : esc(ref)) + '</p>' : '') +
        rqUpdate(g, tu, busy) + histHtml + '</section>';
    }
    // Пока BA не ответил, форма свёрнута в одну кнопку; черновик (S.rqEdit) раскрывает её.
    if (!edit && !resolved) return '<section class="rq-res rq-res-c">' + reconf + '<div class="row"><button class="btn sm" data-act="rq-edit" data-id="' + id + '" title="When BA / PO / Designer answers: record the agreed behavior and update the affected test cases.">Record BA decision ▸</button>' +
      (collapseBtn || '') + '</div>' + histHtml + '</section>';
    const d = edit || { decision: g.decision || '', ref: g.decision_ref || '' }, ok = L.validResolution(d.decision);
    const dis = (ok && !busy) ? '' : ' disabled title="' + (busy ? 'Another test case update is running' : 'Enter the agreed implementation first') + '"';
    return '<section class="rq-res rq-form" data-id="' + id + '"><small>Agreed Implementation</small>' + reconf +
      '<label class="sr-only" for="rq-dec-' + id + '">Agreed Implementation</label><textarea class="input rq-decision" id="rq-dec-' + id + '" data-id="' + id + '" rows="4" placeholder="What BA / PO / Designer agreed: expected behavior, rules, texts, states">' + esc(d.decision) + '</textarea>' +
      '<label class="rq-ref-l">Decision Reference <span class="muted">(optional)</span><input class="input rq-ref" data-id="' + id + '" value="' + esc(d.ref) + '" placeholder="Link to Azure DevOps comment, Wiki or chat message"></label>' +
      '<div class="row"><button class="btn primary sm" data-act="rq-apply" data-id="' + id + '"' + dis + '>Apply &amp; Update Test Cases</button>' +
      '<button class="btn sm" data-act="rq-save" data-id="' + id + '"' + (ok ? '' : ' disabled title="Enter the agreed implementation first"') + '>Save resolution only</button>' +
      '<button class="btn sm ghost" data-act="rq-cancel" data-id="' + id + '">Cancel</button>' +
      '<span class="rq-info" tabindex="0" role="note" title="Apply saves the decision (Resolved, new version) and updates the affected test cases with AI Generator → Python validation → AI Reviewer. Changed cases go back to QA review. Save resolution only does not touch test cases.">ⓘ</span></div>' + histHtml + '</section>';
  }
  /** Блок актуализации тест-кейсов (test_update): состояние, итог, ошибки, Retry. */
  function rqUpdate(g, tu, busy) {
    if (tu.state === 'none') return '';
    const id = esc(g.id), run = tu.run || {}, pill = (cls, t) => '<span class="pill ' + cls + '">' + esc(t) + '</span>';
    const apply = (label, primary) => '<button class="btn sm' + (primary ? ' primary' : '') + '" data-act="rq-apply" data-id="' + id + '"' + (busy ? ' disabled title="Another test case update is running"' : '') + '>' + label + '</button>';
    const noChange = label => '<button class="btn sm" data-act="rq-nochange" data-id="' + id + '">' + label + '</button>';
    const keyLink = k => { const i = cases().findIndex((c, n) => String(c.case_key || n) === String(k)); return i >= 0 ? '<button class="tc-link mono" data-act="open-case" data-i="' + i + '">' + esc(k) + '</button>' : '<span class="mono">' + esc(k) + '</span>'; };
    let body = '';
    const blockedNote = () => '<div class="notice err rq-err"><b>AI was not called — fix this first. The agreed resolution is saved.</b><ul>' + tu.errors.slice(0, 4).map(e => '<li>' + esc(e) + '</li>').join('') + '</ul>' +
      (tu.platformMissing.length ? '<p class="small">Test cases without Platform:</p><div class="rq-keys">' + tu.platformMissing.slice(0, 30).map(keyLink).join('') + '</div>' : '') + '</div>';
    if (tu.blocked) body = '<div class="rq-tu">' + pill('needs_fix', 'Update blocked') + '</div>' + blockedNote() + '<div class="row">' + apply('Apply &amp; Update Test Cases', true) + noChange('No test changes needed') + '</div>';
    else if (tu.running) body = '<div class="rq-tu">' + pill('warn', tu.label) + '<span class="rq-spin" aria-hidden="true"></span><span class="small">' + esc(tu.stepLabel || 'Working') + '…</span></div><p class="muted small">Test cases are not changed until every check passes. You can keep working; this card refreshes by itself.</p>';
    else if (tu.state === 'failed') body = '<div class="rq-tu">' + pill('needs_fix', tu.label) + '</div><div class="notice err rq-err"><b>Test cases were not changed.</b><ul>' + tu.errors.slice(0, 8).map(e => '<li>' + esc(e) + '</li>').join('') + '</ul></div>' +
      '<div class="row">' + apply('Retry Update', true) + noChange('No test changes needed') + '</div>';
    else if (tu.aiNoChanges) body = '<div class="rq-tu">' + pill('warn', tu.label) + '</div><p class="rq-ai-note"><b>AI Generator:</b> ' + esc(run.rationale || '') + '</p>' +
      '<div class="row">' + noChange('Confirm: no test changes needed') + apply('Run update again') + '</div>';
    else if (tu.state === 'not_started') body = '<div class="rq-tu">' + pill('warn', tu.label) + '</div><p class="muted small">Export to Qase stays blocked until the test cases are updated or you confirm that no changes are needed.</p>' +
      '<div class="row">' + apply('Apply &amp; Update Test Cases', true) + noChange('No test changes needed') + '</div>';
    else if (tu.state === 'updated') body = '<div class="rq-tu">' + pill('approved', tu.label + ' · by AI') + '<span class="small"><b>' + tu.changed.length + '</b> changed · <b>' + tu.created.length + '</b> new · <b>' + tu.removals.length + '</b> removal proposals</span></div>' +
      (run.rationale ? '<p class="rq-ai-note"><b>AI Generator:</b> ' + esc(run.rationale) + '</p>' : '') +
      (tu.changed.length ? '<p class="small">Changed: ' + tu.changed.map(keyLink).join(' ') + '</p>' : '') + (tu.created.length ? '<p class="small">New: ' + tu.created.map(keyLink).join(' ') + '</p>' : '') +
      (tu.removals.length ? '<div class="notice warn-n"><b>Removal proposed — the case stays in the suite until QA decides.</b> Open the test case to Confirm removal or Keep it. Export is blocked until then.<ul>' + tu.removals.map(r => '<li>' + keyLink(r.key) + ' — ' + esc(r.reason) + '</li>').join('') + '</ul></div>' : '') +
      (tu.notes.length ? '<details class="rq-notes"><summary class="small">Reviewer notes outside this update (not blocking): ' + tu.notes.length + '</summary><ul>' + tu.notes.slice(0, 10).map(n => '<li>' + (n.key ? keyLink(n.key) + ' — ' : '') + esc(n.comment || '') + '</li>').join('') + '</ul></details>' : '') +
      ((tu.changed.length || tu.created.length) ? '<p class="muted small">Changed and new cases are Pending: review and approve them in Test Cases.</p>' : '');
    else body = '<div class="rq-tu">' + pill('approved', tu.label + (tu.by === 'QA' ? ' · by QA' : '')) + '</div>';
    return '<div class="rq-update">' + body + '</div>';
  }
  function rqCases(g) {
    const list = L.affectedCases(g, cases(), reviews()), tu = L.testUpdateView(g), mark = new Map();
    tu.changed.forEach(k => mark.set(String(k), 'changed')); tu.created.forEach(k => mark.set(String(k), 'new')); tu.removals.forEach(r => mark.set(String(r.key), 'removal proposed'));
    cases().forEach((c, i) => { const k = String(c.case_key || i); if (mark.has(k) && !list.some(x => x.key === k)) list.push({ index: i, key: k, title: c.title || '', status: L.statusOf(reviews(), i), via: 'update' }); });
    if (!list.length) return '<span class="rq-cases-c muted small" title="This question has no AC or test case links. Apply &amp; Update still checks whether a new scenario is needed.">No linked test cases</span>';
    return '<span class="rq-cases-c"><span class="muted small">Cases:</span>' + list.map(x =>
      '<button class="rq-case-chip" data-act="open-case" data-i="' + x.index + '" title="' + esc(x.key + ' — ' + x.title) + '"><span class="mono">' + esc(x.key) + '</span>' +
      (mark.has(x.key) ? '<span class="pill warn">' + esc(mark.get(x.key)) + '</span>' : '') + '<span class="pill ' + esc(x.status) + '">' + esc(L.STATUS_LABEL[x.status] || x.status) + '</span></button>').join('') + '</span>';
  }
  function rqTriage(g) {
    if (!g.explicit) return '';
    const opts = (vals, cur) => vals.map(v => '<option value="' + esc(v) + '"' + (v === cur ? ' selected' : '') + '>' + esc(v.replaceAll('_', ' ')) + '</option>').join('');
    const statuses = (L.REQ_STATUS || []).filter(v => v !== 'resolved' || g.status === 'resolved');
    return '<details class="req-edit rq-triage"><summary>Severity &amp; status</summary><div class="row"><label>Severity<select class="select req-severity">' + opts(['blocking', 'major', 'minor'], g.severity) + '</select></label><label>Status<select class="select req-status">' + opts(statuses, g.status) + '</select></label></div>' +
      '<label>Rationale (required for Accepted Risk and Rejected)<textarea class="input req-decision" rows="2">' + esc(['accepted_risk', 'rejected'].includes(g.status) ? g.decision || '' : '') + '</textarea></label><button class="btn sm" data-act="req-save" data-id="' + esc(g.id) + '">Save triage</button></details>';
  }
  function refinementText() {
    const meta = L.deriveMeta((S.data || {}).draft, (S.data || {}).requirements);
    meta.date = new Date().toISOString().slice(0, 10);
    return L.refinementMarkdown(meta, L.filterDiscrepancies(questions(), { kind: 'open' }));
  }
  async function copyRequirementsQuestions() {
    try { await navigator.clipboard.writeText(refinementText()); toast('Open refinement questions copied'); }
    catch (_) { toast('Clipboard is unavailable in this browser', 'error'); }
  }
  function exportRequirementsQuestions() {
    const blob = new Blob([refinementText()], { type: 'text/markdown;charset=utf-8' }), a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = 'requirements-review.md'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  async function saveRequirementIssue(btn) {
    const g = questions().find(x => x.id === btn.dataset.id), box = btn.closest('.req-edit'); if (!g || !g.explicit || !box) return;
    const raw = (((S.data || {}).discrepancies || {}).items || []).find(x => String(x.id) === String(g.id)); if (!raw) return;
    const status = box.querySelector('.req-status').value, rationale = box.querySelector('.req-decision').value.trim();
    const issue = Object.assign({}, raw, { severity: box.querySelector('.req-severity').value, status }, ['accepted_risk', 'rejected'].includes(status) ? { decision: rationale } : {});
    btn.disabled = true;
    try { await api('requirements_issue', { issue }); await reload(); renderQuestions(); toast('Requirements issue saved', 'success'); }
    catch (err) { btn.disabled = false; toast((err.data && err.data.errors || [err.message]).join('\n'), 'error'); }
  }

  async function copyOneQuestion(id) {
    const g = questions().find(x => x.id === id); if (!g) return;
    const meta = L.deriveMeta((S.data || {}).draft, (S.data || {}).requirements);
    try { await navigator.clipboard.writeText(L.questionMessage(g, { title: meta.title })); toast('Question ' + id + ' copied', 'success'); }
    catch (_) { toast('Clipboard is unavailable in this browser', 'error'); }
  }
  async function saveResolution(btn) {
    const id = btn.dataset.id, g = questions().find(x => x.id === id), box = btn.closest('.rq-form'); if (!g || !box) return;
    const decision = box.querySelector('.rq-decision').value, ref = box.querySelector('.rq-ref').value.trim();
    if (!L.validResolution(decision)) { toast('Enter the agreed implementation first', 'error'); return; }
    btn.disabled = true;
    try {
      await api('requirements_resolution', { id, decision, decision_ref: ref, expected_version: g.decision_version || 0 });
      delete S.rqEdit[id]; S.rqOpen[id] = true; await reload(); renderOverview(); renderQuestions(); toast(id + ' resolved. Test cases were not changed.', 'success');
    } catch (err) { btn.disabled = false; toast((err.data && err.data.errors || [err.message]).join('\n'), 'error', 8000); }
  }
  async function markNoTestChanges(btn) {
    const id = btn.dataset.id, g = questions().find(x => x.id === id);
    const ok = await confirmDialog({ title: 'No test changes needed for ' + id + '?', icon: 'check', confirmLabel: 'Confirm',
      note: 'You confirm that agreed resolution v' + ((g && g.decision_version) || 1) + ' needs no changes in test cases. This is recorded in the question history and unblocks export for this question. Test cases are not changed.' });
    if (!ok) return;
    btn.disabled = true;
    try { await api('requirements_test_update', { id, state: 'no_changes', confirm: true }); S.rqOpen[id] = true; await reload(); renderOverview(); renderQuestions(); toast(id + ': no test changes needed (confirmed by QA)', 'success'); }
    catch (err) { btn.disabled = false; toast(err.message, 'error'); }
  }
  /** Apply & Update Test Cases: решение из формы (если открыта) сохраняется сервером, затем фоновое обновление кейсов. */
  async function applyUpdate(btn) {
    const id = btn.dataset.id, g = questions().find(x => x.id === id), box = btn.closest('.rq-form'); if (!g) return;
    const body = { id };
    if (box) {
      body.decision = box.querySelector('.rq-decision').value; body.decision_ref = box.querySelector('.rq-ref').value.trim(); body.expected_version = g.decision_version || 0;
      if (!L.validResolution(body.decision)) { toast('Enter the agreed implementation first', 'error'); return; }
    }
    btn.disabled = true;
    try {
      const r = await api('requirements_apply', body);
      delete S.rqEdit[id]; S.rqOpen[id] = true; await reload(); renderOverview(); renderQuestions(); renderBaOverlay();
      if (r.already) toast(id + ': this resolution is already applied to test cases.', 'success');
      pollBaUpdate();
    } catch (err) {
      btn.disabled = false;
      if (err.data && err.data.platform_missing) { delete S.rqEdit[id]; S.rqOpen[id] = true; await reload(); renderOverview(); renderQuestions(); } // решение сохранено, причина — в карточке
      toast((err.data && err.data.errors || [err.message]).join('\n'), 'error', 8000);
    }
  }
  // Лоадер Apply & Update Test Cases (2026-12-09): пока AI обновляет кейсы по решению BA — блокирующий оверлей с шагами;
  // по окончании — итог (изменённые / новые кейсы) и переход к ним в Test Cases (фильтр Pending).
  let baDone = null;
  const BA_STEPS = ['preparing', 'generating', 'validating', 'reviewing', 'saving'];
  function renderBaOverlay() {
    let o = $('ba-overlay');
    const run = S.data && S.data.ba_update && S.data.ba_update.running;
    if (!run && !baDone) { if (o) o.remove(); return; }
    if (!o) { o = document.createElement('div'); o.id = 'ba-overlay'; document.body.append(o); }
    let html;
    if (run) {
      const g = questions().find(x => x.id === run.issue), tu = g ? L.testUpdateView(g) : null, step = (tu && tu.step) || 'preparing';
      const at = BA_STEPS.indexOf(step), started = g && g.test_update && g.test_update.started_at;
      o.className = 'qb-overlay qb-blocking';
      html = '<div class="qb-card" role="alertdialog" aria-live="polite" aria-label="Updating test cases">' +
        '<div class="qb-head"><span class="qb-spin" aria-hidden="true"></span><div class="qb-htext"><h2>Updating test cases by ' + esc(run.issue) + '</h2>' +
        '<p class="small">' + esc(g ? g.title || '' : '') + '</p><p class="small">' + (started ? '<span id="ba-elapsed" data-since="' + esc(started) + '"></span> · ' : '') + 'Editing is paused until it finishes — the page updates by itself.</p></div></div>' +
        '<div class="qb-bar" aria-hidden="true"><i style="width:' + Math.round((Math.max(0, at) / BA_STEPS.length) * 100) + '%"></i></div>' +
        '<ol class="qb-list">' + BA_STEPS.map((s, n) => {
          const st = n < at ? 'completed' : n === at ? 'running' : 'waiting';
          return '<li class="qb-row qb-' + st + '"><span class="qb-ico">' + (st === 'running' ? '<span class="rq-spin" aria-hidden="true"></span>' : st === 'completed' ? '✓' : '○') + '</span><span class="qb-title">' + esc(L.BA_STEP_LABEL[s] || s) + '</span></li>';
        }).join('') + '</ol>' +
        '<div class="qb-foot"><span class="small muted">Changed test cases return to Pending. Nothing is approved or sent to Qase.</span></div></div>';
    } else {
      const d = baDone, keys = [...d.changed, ...d.created], bad = d.state === 'failed';
      o.className = 'qb-overlay qb-summary';
      const row = (k, kind) => '<li class="qb-row qb-completed"><span class="qb-ico">✓</span><span class="qb-key mono">' + esc(k) + '</span><span class="qb-title">' + esc((cases()[indexOfKey(k)] || {}).title || '') + '</span><span class="qb-st">' + kind + '</span></li>';
      html = '<div class="qb-card" role="status" aria-live="polite" aria-label="Test case update finished">' +
        '<div class="qb-head"><span class="qb-done-ico' + (bad ? ' qb-bad' : '') + '" aria-hidden="true">' + (bad ? '!' : '✓') + '</span><div class="qb-htext"><h2>' + esc(d.id) + ': ' +
        (bad ? 'test case update failed' : keys.length ? 'test cases updated' : 'no test case changes needed') + '</h2><p class="small">' +
        (bad ? 'Test cases were not changed. ' + esc((d.errors || []).slice(0, 2).join('; ')) : keys.length ? d.changed.length + ' changed, ' + d.created.length + ' new — they are in <b>Pending</b>, review and approve them.' : d.aiNoChanges ? 'AI found nothing to change. Confirm it in the Requirements Review card.' : 'See the Requirements Review card for details.') + '</p></div></div>' +
        (keys.length ? '<ol class="qb-list">' + d.changed.map(k => row(k, 'Changed')).join('') + d.created.map(k => row(k, 'New')).join('') + '</ol>' : '') +
        '<div class="qb-foot"><span class="grow"></span><button class="btn sm" data-bo="close">Close</button>' + (keys.length ? '<button class="btn sm primary" data-bo="review">Review ' + plural(keys.length, 'test case') + '</button>' : '') + '</div></div>';
    }
    o.innerHTML = html;
    o.querySelectorAll('[data-bo]').forEach(x => x.addEventListener('click', () => {
      const keys = baDone ? [...baDone.changed, ...baDone.created] : [];
      baDone = null;
      if (x.dataset.bo === 'review' && keys.length) { S.filters.status = 'pending'; const i = indexOfKey(keys[0]); if (i >= 0) openCase(i); }
      render();
    }));
    baTick();
  }
  function baTick() { const e = $('ba-elapsed'); if (e) e.textContent = fmtDur((Date.now() - Date.parse(e.dataset.since)) / 1000); }
  setInterval(baTick, 1000);
  let baPoll = 0, baWatch = null;
  function pollBaUpdate() {
    const run = S.data && S.data.ba_update && S.data.ba_update.running;
    if (run) baWatch = { id: run.issue, tries: 0 };
    if (baPoll || !baWatch) return;
    const id = baWatch.id;
    baPoll = setTimeout(async () => {
      baPoll = 0;
      try { await reload(); } catch (e) { /* сервер недоступен — следующая попытка */ }
      if (!(S.data.ba_update && S.data.ba_update.running)) {
        const g = questions().find(x => x.id === id), tu = g ? L.testUpdateView(g) : null;
        // Итог — только когда вопрос уже показывает результат (не «updating»); иначе ещё пара попыток
        if ((!tu || tu.state === 'updating') && ++baWatch.tries < 5) { pollBaUpdate(); return; }
        baWatch = null;
        const keys = tu && tu.state === 'updated' ? [...tu.changed, ...tu.created] : [];
        baDone = { id, title: g ? (g.title || '') : '', state: tu ? tu.state : 'unknown', aiNoChanges: !!(tu && tu.aiNoChanges), changed: tu ? tu.changed : [], created: tu ? tu.created : [], errors: tu ? tu.errors : [] };
        if (keys.length) {
          // Готово: открыть Test Cases с фильтром Pending и первым изменённым кейсом — они ждут ревью QA
          S.filters.status = 'pending'; const i = indexOfKey(keys[0]);
          if (i >= 0) { openCase(i); }
          toast(id + ': test cases updated — ' + tu.changed.length + ' changed, ' + tu.created.length + ' new. They are in Pending for your review.', 'success', 10000);
        }
        else if (tu && tu.aiNoChanges) toast(id + ': AI found no test case changes needed. Confirm it in the card.', 'success', 10000);
        else if (tu && tu.state === 'failed') toast(id + ': test case update failed. Test cases were not changed.', 'error', 10000);
      }
      render(); pollBaUpdate();
    }, 1500);
  }


  // ---------------- Display settings ----------------
  function applyPanels() {
    $('view-cases').classList.toggle('left-collapsed', !!S.panels.left);
    $('view-cases').classList.toggle('right-collapsed', !!S.panels.right);
    $('view-cases').style.setProperty('--lw-open', S.leftW + 'px');
    document.body.classList.toggle('density-compact', S.density === 'compact');
    document.querySelectorAll('[data-act="density"]').forEach(b => { b.setAttribute('aria-pressed', String(b.dataset.v === S.density)); b.setAttribute('aria-checked', String(b.dataset.v === S.density)); });
    const chk = (id, on) => { const el = $(id); if (el) { el.setAttribute('aria-checked', String(on)); el.classList.toggle('on', on); } };
    chk('mi-right', !S.panels.right); chk('mi-left', !S.panels.left); chk('mi-overview', !document.body.classList.contains('compact')); chk('mi-data', S.showData);
    document.body.classList.toggle('focus-mode', !!(S.panels.left && S.panels.right));
  }
  function render() {
    if (!S.data && !S.loadError) return;
    $('view-projects').hidden = !S.home;
    $('top-zone').hidden = S.home;
    if ($('where-strip')) $('where-strip').hidden = S.home || !S.data;
    if (S.home) {
      TABS.forEach(t => $('view-' + t).hidden = true);
      $('project-list').innerHTML = ((S.data && S.data.jobs) || []).map(j => {
        const stat = '<span class="project-stats">' +
          '<span class="project-stat approved">Approved <b>' + (j.approved || 0) + '</b></span>' +
          '<span class="project-stat needs_fix">Needs Fix <b>' + (j.needs_fix || 0) + '</b></span>' +
          '<span class="project-stat pending">Pending <b>' + (j.pending || 0) + '</b></span>' +
          (j.in_qase ? '<span class="project-stat qase">In Qase <b>' + j.in_qase + '</b></span>' : '') +
          (j.export === 'ready' ? '<span class="project-stat json">✓ JSON ready</span>' : j.export === 'stale' ? '<span class="project-stat stale">JSON outdated</span>'
            : j.export === 'invalid' ? '<span class="project-stat needs_fix" title="' + esc('The exported JSON no longer passes the current checks:\n' + (j.export_errors || []).join('\n')) + '">JSON not valid</span>'
            : j.export === 'unconfirmed' ? '<span class="project-stat stale" title="New unresolved items (blocking questions / unavailable sources) need QA confirmation">JSON needs confirmation</span>' : '') +
          (j.qase && j.qase.outdated ? '<span class="project-stat stale" title="Test cases or QA decisions changed after the import. The copy in Qase is NOT updated.">Qase copy outdated</span>' : '') +
          (j.qase && j.qase.state === 'failed' ? '<span class="project-stat needs_fix" title="The import into Qase stopped before all test cases were created. Open the feature and click Import to Qase to continue — created cases are kept.">Qase import incomplete (' + j.qase.count + ')</span>'
            : j.qase && j.qase.state === 'running' ? '<span class="project-stat stale">Importing to Qase…</span>' : '') + '</span>';
        const name = j.title || j.id;
        const gb = L.generationBadge(j.generation), wf = L.workingFolder(j, null);
        const gen = gb ? '<span class="project-gen ' + gb.tone + '" title="' + esc(gb.title) + '">' + esc(gb.text) + '</span>' : '';
        const where = '<span class="project-where">Working folder ' + esc(j.legacy ? 'legacy' : j.id) + (wf.fromSuitePath ? ' (name from suite_path)' : '') +
          ' · Qase: ' + esc(j.qase && j.qase.path ? j.qase.path : L.QASE_ROOT + ' / ' + (L.plannedFeatureTitle(j) || '<ID> | <Feature>') + ' (planned)') + '</span>';
        const del = j.legacy
          ? '<span class="project-del-spacer" aria-hidden="true"></span>'  // legacy (work/ + output/) не удаляется — без кнопки, место держим для ровной ширины карточек
          : '<button class="project-del" data-act="project-delete" data-job="' + esc(j.id) + '" title="Delete feature" aria-label="Delete feature ' + esc(name) + '">' + TRASH_ICO + '</button>';
        // Папка фичи в Qase (после Import to Qase); без импорта — пустое место той же ширины, чтобы карточки были ровными.
        const qase = j.qase && j.qase.url
          ? '<a class="project-qase" href="' + esc(j.qase.url) + '" target="_blank" rel="noopener" title="' + esc(j.qase.path + ' · ' + j.qase.count + ' test cases') + '">Open in Qase ↗</a>'
          : '<span class="project-qase-spacer" aria-hidden="true"></span>';
        return '<div class="project-row"><button class="project-link" data-act="project-open" data-job="' + esc(j.id) + '"><span class="project-info"><span class="project-name">' + esc(name) + '</span><span class="project-sub">' + gen + where + '</span></span>' + stat + '</button>' + qase + del + '</div>';
      }).join('') ||
        '<div class="empty">No features yet.</div>';
      $('top-project').hidden = true;
      return;
    }
    applyPanels(); renderTabs();
    if (S.data) { renderOverview(); renderList(); }
    $('f-status').value = S.filters.status; $('f-priority').value = S.filters.priority;
    if (S.tab === 'questions') renderQuestions();
    renderMain(); renderSide();
    maybeAutoExport(); pollTranslation(); pollBaUpdate(); pollQaFix(); renderBatch(); pollQaBatch(); renderBaOverlay();
  }

  // ---------------- Workspace menu ----------------
  function toggleMenu(open) {
    const m = $('ws-menu'), b = $('btn-menu'); const on = open == null ? m.hidden : open;
    m.hidden = !on; b.setAttribute('aria-expanded', String(on));
    if (on) { drawSrv(); const first = m.querySelector('button:not([disabled])'); if (first) first.focus(); }
  }
  document.addEventListener('mousedown', e => { document.querySelectorAll('details.ab-stats-compact[open]').forEach(d => { if (!d.contains(e.target)) d.open = false; }); });
  document.addEventListener('mousedown', e => { if (!$('ws-menu').hidden && !e.target.closest('.menu-wrap') && !e.target.closest('#srv')) toggleMenu(false); });

  // ---------------- Events ----------------
  document.addEventListener('click', async e => {
    // Requirements Review: вся строка находки (не только заголовок) раскрывает / сворачивает карточку.
    const rqRow = e.target.closest('.oq-tbl tbody tr:not(.rq-card-row)');
    if (rqRow && !e.target.closest('summary, a, button, input, select, textarea, label')) {
      const d = rqRow.querySelector('details.rq-detail[data-rq]'); if (d && !String(getSelection() || '')) { d.open = !d.open; return; }
    }
    const t = e.target.closest('[data-act]'); if (!t || t.disabled) return;
    const a = t.dataset.act;
    if (t.closest('#ws-menu') && !['density'].includes(a)) toggleMenu(false);
    switch (a) {
      case 'menu': toggleMenu(); break;
      case 'projects-home': S.home = true; persistUi(); render(); break;
      case 'project-open': await switchJob(t.dataset.job, true); break;
      case 'project-delete': await deleteJob(t.dataset.job); break;
      case 'select': selectCase(+t.dataset.i); break;
      case 'suite-toggle': { const s = t.dataset.suite || ''; if (S.collapsedSuites[s]) delete S.collapsedSuites[s]; else S.collapsedSuites[s] = true; persistUi(); renderList(); break; }
      case 'open-case': await selectCase(+t.dataset.i); break;
      case 'tab': setTab(t.dataset.tab); break;
      case 'mode': if (t.dataset.mode === 'edit' && qfRunningHere(S.selected)) { toast('Fix with AI is running for this test case. Edit it after it finishes.', 'error'); break; } S.mode = t.dataset.mode; renderMain(); if (S.mode === 'edit') { const f = $('e-title'); if (f) f.focus(); } break;
      case 'goto-sec': if (S.tab !== 'cases') setTab('cases'); gotoSection(t.dataset.sec); if (t.dataset.sec === 'review') { if (!$('qa-comment')) setCommentOpen(true, true); else $('qa-comment').focus({ preventScroll: true }); } break;
      case 'open-insights': focusInsights(); break;
      case 'cmt-open': setCommentOpen(true, true); break;
      case 'tag-remove': editCase(c => L.removeTag(c, t.dataset.tag), 'tag-input'); break;
      case 'tag-add': addTagText(t.dataset.tag); break;
      case 'cmt-collapse': setCommentOpen(false); { const b = document.querySelector('[data-act=cmt-open]'); if (b) b.focus({ preventScroll: true }); } break;
      case 'goto-oq': S.oq = { q: '', kind: 'all' }; setTab('questions'); { const k = cases()[S.selected] && cases()[S.selected].case_key; const r = k && [...document.querySelectorAll('#oq-scroll .tc-link')].find(b => b.textContent.includes(k)); if (r) { r.closest('tr').classList.add('flash'); r.scrollIntoView({ block: 'center' }); } } break;
      case 'oq-kind': S.oq.kind = t.dataset.v; persistUi(); document.querySelectorAll('#view-questions .chip').forEach(c => c.setAttribute('aria-pressed', String(c.dataset.v === S.oq.kind))); renderQuestionTable(); break;
      case 'req-copy': copyRequirementsQuestions(); break;
      case 'req-export': exportRequirementsQuestions(); break;
      case 'req-save': saveRequirementIssue(t); break;
      case 'rq-copy-one': copyOneQuestion(t.dataset.id); break;
      case 'rq-save': saveResolution(t); break;
      case 'rq-edit': { const g = questions().find(x => x.id === t.dataset.id); if (g) { S.rqEdit[g.id] = { decision: g.decision || '', ref: g.decision_ref || '' }; S.rqOpen[g.id] = true; renderQuestionTable(); const f = document.getElementById('rq-dec-' + g.id); if (f) { f.focus(); f.setSelectionRange(f.value.length, f.value.length); } } break; }
      case 'rq-collapse': { const id = t.dataset.id; delete S.rqOpen[id]; renderQuestionTable(); const d = document.querySelector('details.rq-detail[data-rq="' + CSS.escape(id) + '"]'); if (d) d.closest('tr').scrollIntoView({ block: 'nearest' }); break; }
      case 'rq-cancel': delete S.rqEdit[t.dataset.id]; renderQuestionTable(); break;
      case 'rq-nochange': markNoTestChanges(t); break;
      case 'rq-apply': applyUpdate(t); break;
      case 'goto-issue': S.oq = Object.assign({}, S.oq, { q: t.dataset.id, kind: 'all' }); persistUi(); setTab('questions'); break;
      case 'ba-full': S.baFull = t.dataset.v === '1'; renderMain(true); break;
      case 'qf-start': qaFix('start'); break;
      case 'qf-retry': qaFix('retry', { run_id: t.dataset.run }); break;
      case 'qf-cancel': qaFixCancel(t.dataset.run); break;
      case 'qf-view': qfView(t.dataset.run); break;
      case 'qf-full': S.qf.full = t.dataset.v === '1'; renderMain(true); break;
      case 'qf-hide': S.qf.hide[t.dataset.run] = true; delete S.qf.view[keyOf(S.selected)]; renderMain(true); break;
      case 'ba-remove': baRemoval(+t.dataset.i, 'confirm'); break;
      case 'ba-keep': baRemoval(+t.dataset.i, 'keep'); break;
      case 'goto-gate': {
        const g = L.gateSummary(((S.data && S.data.requirements_gate) || {}).reasons), qf = g.find(x => x.qaFix && x.keys.length), only = g.every(x => x.qaFix);
        if (qf && only) { const n = indexOfKey(qf.keys[0]); if (n >= 0) { await selectCase(n); if (S.tab !== 'cases') setTab('cases'); gotoSection('review'); } break; }
        S.oq = { q: '', kind: 'tests_pending' }; persistUi(); setTab('questions'); break;
      }
      case 'toggle-data': setShowData(!S.showData); break;
      case 'stat-filter': { S.filters.status = t.dataset.v; persistUi(); const d = t.closest('details'); if (d) d.open = false; $('f-status').value = S.filters.status; renderList(); renderActions(); break; }
      case 'export-download': downloadExport(); break;
      case 'cases-download': downloadFile('/api/cases/download', (activeJob() || 'feature') + '_cases.json', 'Downloaded {name}.'); break;
      case 'export-errors': toast('Qase JSON validation failed:\n' + ((S.data.export || {}).errors || []).join('\n'), 'error', 15000); break;
      case 'export-confirm': buildExport(false); break;
      case 'readiness': {
        const rd = L.readinessView(S.data.export_readiness, S.data.export);
        if (rd.problems.length) toast('Export is not ready — current checks fail:\n' + rd.problems.join('\n') + '\n' + (((S.data.export_readiness || {}).lint || {}).errors || []).slice(0, 10).join('\n'), 'error', 20000);
        else if (rd.warnings.length && L.counts(cases(), reviews()).approved) buildExport(false); // confirm() со списком → сборка с подтверждением QA
        else if (rd.warnings.length) { toast('Unresolved before export (needs QA confirmation):\n' + rd.warnings.map(w => w.text).join('\n'), 'warn', 20000); if (rd.blocking) { S.oq = { q: '', kind: 'blocking' }; persistUi(); setTab('questions'); } }
        break;
      }
      case 'goto-ins': { const el = $(t.dataset.ins); if (el) { $('side').scrollTop = relTop($('side'), el) - 8; el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); if (t.dataset.ins === 'ins-qa') { const c = $('qa-comment'); if (c) c.focus({ preventScroll: true }); } } break; }
      case 'prev': step(-1); break;
      case 'next': step(1); break;
      case 'save': saveChanges(); break;
      case 'retry-save': if (S.save.retry) S.save.retry(); break;
      case 'needs-fix': decide('needs_fix', false); break;
      case 'approve-next': decide('approved', true); break;
      case 'fix-all': fixAll(); break;
      case 'add-step': editSteps(st => st.push(L.emptyStep()), null); { const n = work().case.steps.length - 1; const el = $('s' + n + '-action'); if (el) el.focus(); } break;
      case 'step-insert': { const at = +t.dataset.i; editSteps(st => st.splice(at, 0, L.emptyStep()), '#s' + at + '-action'); break; }
      case 'step-move': { const i = +t.dataset.i, d = +t.dataset.d; editSteps(st => { const m = L.moveItem(st, i, i + d); st.splice(0, st.length, ...m); }, '[data-act="step-move"][data-i="' + (i + d) + '"][data-d="' + d + '"]'); break; }
      case 'step-delete': {
        const i = +t.dataset.i, s = work().case.steps[i];
        if ([s.action, s.data, s.expected_result].some(v => String(v ?? '').trim())) {
          const cut = v => { v = String(v ?? '').trim(); return v.length > 220 ? v.slice(0, 220) + '…' : v; };
          const ok = await confirmDialog({ title: 'Delete step ' + (i + 1) + '?', note: 'The step is removed from the draft. Until you save, Discard draft brings it back.',
            items: [['Action', s.action], ['Test data', s.data], ['Expected result', s.expected_result]].filter(x => String(x[1] ?? '').trim()).map(x => x[0] + ': ' + cut(x[1])),
            confirmLabel: 'Delete step' });
          if (!ok) return;
        }
        editSteps(st => st.splice(i, 1), null); break;
      }
      case 'discard': discardDraft(); break;
      case 'resume': try { await api('resume', {}); S.pausedView = false; await reload(); render(); } catch (err) { toast('Could not resume: ' + err.message, 'error'); } break;
      case 'export': openImport(); break;
      case 'qi-close': closeImport(); break;
      case 'qi-project': S.qi.project = t.dataset.code; S.qi.projectTitle = t.dataset.title; renderImport(); break;
      case 'qi-next': importNext(); break;
      case 'qi-back': S.qi.step = 'setup'; S.qi.error = ''; renderImport(); if (!S.qi.projects) loadProjects(); break;
      case 'qi-confirm': confirmImport(); break;
      case 'qi-retry-projects': loadProjects(); break;
      case 'qi-errors': toast('Qase import failed:\n' + ((S.data.qase_import || {}).errors || []).join('\n'), 'error', 20000); break;
      case 'translate-download': downloadFile('/api/translate/download', 'qase_import_en.json', 'Downloaded {name}. It is not imported into Qase yet.'); break;
      case 'translate-errors': toast('Translation failed:\n' + ((S.data.translation || {}).errors || []).join('\n'), 'error', 20000); break;
      case 'reload': reloadData(); break;
      case 'density': S.density = t.dataset.v; persistUi(); applyPanels(); requestAnimationFrame(fitAll); break;
      case 'toggle-left': S.panels.left = !S.panels.left; persistUi(); applyPanels(); requestAnimationFrame(fitAll); break;
      case 'toggle-right': S.panels.right = !S.panels.right; persistUi(); applyPanels(); requestAnimationFrame(fitAll); break;
      case 'clear-filters': S.filters = { q: '', status: 'all', priority: 'all', ba: 'all' }; persistUi(); render(); break;
      case 'restart': restartServer(); break;
      case 'pause': case 'stop': saveAndStop(); break;
      case 'start': startServer(); break;
      case 'copy-cmd': copyStartCmd(); break;
      case 'extend': extend(); break;
      case 'ping': ping(); break;
      case 'toggle-overview': { const hide = !document.body.classList.contains('compact'); S.overviewHidden = hide; persistUi(); setCompact(hide, true); break; }
      case 'hide-banner': $('srvbanner').className = 'banner'; break;
    }
  });

  document.addEventListener('input', e => {
    const t = e.target;
    if (t.id === 'oq-q') { S.oq.q = t.value; persistUi(); renderQuestionTable(); return; }
    if (t.classList && (t.classList.contains('rq-decision') || t.classList.contains('rq-ref'))) {
      // Черновик решения хранится в памяти страницы, пока QA не нажмёт Apply & Update или Save resolution only.
      const id = t.dataset.id, box = t.closest('.rq-form'), e = S.rqEdit[id] || (S.rqEdit[id] = { decision: '', ref: '' });
      e.decision = box.querySelector('.rq-decision').value; e.ref = box.querySelector('.rq-ref').value;
      const busy = !!(S.data && ((S.data.ba_update && S.data.ba_update.running) || (S.data.qa_fix && S.data.qa_fix.running)));
      box.querySelectorAll('[data-act=rq-save],[data-act=rq-apply]').forEach(b => {
        const off = !L.validResolution(e.decision) || (busy && b.dataset.act === 'rq-apply');
        b.disabled = off; b.title = !off ? '' : busy && L.validResolution(e.decision) ? 'Another test case update is running' : 'Enter the agreed implementation first';
      });
      return;
    }
    if (!S.data || !cases()[S.selected]) return;
    if (qfRunningHere(S.selected) && (t.id === 'qa-comment' || t.dataset.f || t.dataset.step != null)) return; // идёт Fix with AI: правки этого кейса не принимаются
    const w = work();
    if (t.id === 'qa-comment') { w.comment = t.value; autosize(t); onEdit(); return; }
    if (t.dataset.f) { w.case[t.dataset.f] = t.value; if (t.tagName === 'TEXTAREA') autosize(t); onEdit(); return; }
    if (t.dataset.step != null && t.dataset.field) { const s = w.case.steps[+t.dataset.step]; if (s) { s[t.dataset.field] = t.value; autosize(t); onEdit(); } }
  });
  document.addEventListener('change', e => {
    const t = e.target;
    if (t.id === 'ba-diff-sel') { S.baDiff = Object.assign({}, S.baDiff, { [keyOf(S.selected)]: t.value === 'summary' ? 'summary' : +t.value }); renderMain(true); return; }
    if (t.id === 'f-status' || t.id === 'f-priority') { S.filters[t.id === 'f-status' ? 'status' : 'priority'] = t.value; persistUi(); renderList(); renderActions(); }
    else if (t.dataset && t.dataset.qf) {
      const f = t.dataset.qf, v = t.value;
      editCase(c => {
        if (f === 'level') L.setLevel(c, v, F());
        else if (f === 'layer') L.setLayer(c, v, F());
        else if (f === 'case_kind') L.setCaseKind(c, v, F().case_kind);
        else if (f === 'platform') L.setCustom(c, v, F().platform);
        else c[f] = v;
      }, 'q-' + f);
    }
    else if (t.id === 'show-data') setShowData(t.checked);
  });
  document.addEventListener('keydown', e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
    if (document.querySelector('dialog[open]')) return; // модальное окно открыто — горячие клавиши Dashboard не срабатывают
    if (e.target.id === 'tag-input') {
      // Enter / запятая — добавить тег; Backspace в пустом поле — убрать последний свободный тег.
      if ((e.key === 'Enter' || e.key === ',') && e.target.value.trim()) { e.preventDefault(); addTagText(e.target.value); return; }
      if (e.key === 'Enter') { e.preventDefault(); return; }
      if (e.key === 'Backspace' && !e.target.value) { const free = L.freeTags(work().case, F()); if (free.length) { e.preventDefault(); editCase(c => L.removeTag(c, free[free.length - 1]), 'tag-input'); } return; }
    }
    if (e.key === 'Escape' && !$('ws-menu').hidden) { toggleMenu(false); $('btn-menu').focus(); return; }
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') { e.preventDefault(); if (S.tab === 'cases') saveChanges(); return; }
    if (e.altKey && (e.key === 'ArrowDown' || e.key === 'ArrowUp') && S.tab === 'cases') { e.preventDefault(); step(e.key === 'ArrowDown' ? 1 : -1); return; }
    if (e.target.closest && e.target.closest('#ws-menu') && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault(); const items = [...document.querySelectorAll('#ws-menu button:not([disabled])')]; const k = items.indexOf(document.activeElement);
      const n = items[(k + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length]; if (n) n.focus(); return;
    }
    if (e.target.closest && e.target.closest('#case-list') && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault(); const items = [...document.querySelectorAll('.case-item')]; const k = items.indexOf(document.activeElement);
      const n = items[Math.max(0, Math.min(items.length - 1, k + (e.key === 'ArrowDown' ? 1 : -1)))]; if (n) n.focus(); return;
    }
    if (e.target.getAttribute && e.target.getAttribute('role') === 'tab' && e.target.closest('.tabs') && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) { const k = TABS.indexOf(S.tab), t = TABS[(k + (e.key === 'ArrowRight' ? 1 : -1) + TABS.length) % TABS.length]; setTab(t); $('tab-' + t).focus(); return; }
    if (!typing && !e.metaKey && !e.ctrlKey && !e.altKey && S.tab === 'cases' && (e.key === '[' || e.key === ']')) { e.preventDefault(); const side = e.key === '[' ? 'left' : 'right'; S.panels[side] = !S.panels[side]; persistUi(); applyPanels(); requestAnimationFrame(fitAll); return; }
    if (!typing && !e.metaKey && !e.ctrlKey && !e.altKey && S.tab === 'cases' && cases()[S.selected] && !S.pausedView) {
      if ((e.key === 'e' || e.key === 'E' || e.key === 'у' || e.key === 'У') && qfRunningHere(S.selected) && S.mode !== 'edit') { e.preventDefault(); toast('Fix with AI is running for this test case. Edit it after it finishes.', 'error'); return; }
      if (e.key === 'e' || e.key === 'E' || e.key === 'у' || e.key === 'У') { e.preventDefault(); S.mode = S.mode === 'edit' ? 'view' : 'edit'; renderMain(); if (S.mode === 'edit') { const f = $('e-title'); if (f) f.focus(); } }
      else if (e.key === '1' || e.key === '2' || e.key === '3') { e.preventDefault(); gotoSection({ 1: 'overview', 2: 'steps', 3: 'review' }[e.key]); }
    }
    if (e.key === 'Escape' && S.mode === 'edit' && typing && !caseDirty()) { S.mode = 'view'; renderMain(); $('main').focus(); }
  });

  document.addEventListener('toggle', e => {
    const d = e.target; if (d && d.matches && d.matches('details.rq-detail[data-rq]')) { const id = d.dataset.rq; if (!!S.rqOpen[id] === d.open) return; if (d.open) S.rqOpen[id] = true; else delete S.rqOpen[id]; renderQuestionTable(); return; }
    if (!d || !d.matches || !d.matches('details.sec[data-sec]')) return;
    S.sections[d.dataset.sec] = d.open; persistUi();
  }, true);
  function setShowData(on) {
    S.showData = !!on; persistUi(); applyPanels();
    if (S.tab === 'cases' && cases()[S.selected]) renderMain(true);
  }

  // Ширина списка кейсов: перетаскивание разделителя (min 240, по умолчанию 300), стрелки ←/→, двойной клик — сброс.
  (function () {
    const r = $('left-resizer'); if (!r) return;
    const setW = w => { S.leftW = Math.round(Math.min(LEFT_W.max, Math.max(LEFT_W.min, w))); applyPanels(); };
    r.addEventListener('pointerdown', e => {
      e.preventDefault(); const x0 = e.clientX, w0 = S.leftW; r.setPointerCapture(e.pointerId); document.body.classList.add('resizing');
      const mv = ev => setW(w0 + ev.clientX - x0);
      const up = () => { r.removeEventListener('pointermove', mv); document.body.classList.remove('resizing'); persistUi(); fitAll(); };
      r.addEventListener('pointermove', mv); r.addEventListener('pointerup', up, { once: true }); r.addEventListener('pointercancel', up, { once: true });
    });
    r.addEventListener('dblclick', () => { setW(LEFT_W.def); persistUi(); fitAll(); });
    r.addEventListener('keydown', e => { if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); setW(S.leftW + (e.key === 'ArrowRight' ? 16 : -16)); persistUi(); } });
  })();

  // Drag & drop шагов (pointer events; кнопки ↑/↓ — доступная альтернатива)
  let drag = null;
  function rowAt(y) { const rows = [...document.querySelectorAll('#steps .step-edit')]; for (const r of rows) { const b = r.getBoundingClientRect(); if (y < b.bottom) return +r.dataset.row; } return rows.length - 1; }
  document.addEventListener('pointerdown', e => {
    const h = e.target.closest('[data-drag]'); if (!h) return;
    e.preventDefault(); const from = +h.dataset.drag; drag = { from, to: from };
    const row = document.querySelector('.step-edit[data-row="' + from + '"]'); if (row) row.classList.add('dragging');
    document.addEventListener('pointermove', dragMove); document.addEventListener('pointerup', dragEnd, { once: true });
  });
  function dragMove(e) { if (!drag) return; drag.to = rowAt(e.clientY); document.querySelectorAll('#steps .step-edit').forEach(r => r.classList.toggle('over', +r.dataset.row === drag.to && drag.to !== drag.from)); }
  function dragEnd(e) {
    document.removeEventListener('pointermove', dragMove); if (!drag) return;
    const from = drag.from, to = rowAt(e.clientY); drag = null;
    document.querySelectorAll('#steps .step-edit').forEach(r => r.classList.remove('dragging', 'over'));
    if (from !== to) editSteps(st => { const m = L.moveItem(st, from, to); st.splice(0, st.length, ...m); }, null);
  }
  window.addEventListener('resize', () => { clearTimeout(window.__rs); window.__rs = setTimeout(() => document.querySelectorAll('textarea.auto').forEach(autosize), 150); });

  // Защита от потери данных при закрытии/перезагрузке вкладки
  window.addEventListener('beforeunload', e => {
    const i = S.selected;
    if (S.data && cases()[i] && dirty(i)) {
      const p = payload(i);
      putBackup(keyOf(i), p, L.caseHash(cases()[i]));
      // fetch keepalive вместо sendBeacon: beacon не передаёт заголовки X-QA-CSRF / X-QA-Job и получал бы 403 (повторный аудит 2026-12-05)
      try { fetch('/api/autosave', { method: 'POST', keepalive: true, headers: apiHeaders(), body: JSON.stringify(p) }).catch(() => {}); } catch (_) { /* резервная копия уже в localStorage */ }
      if (S.autosaved[keyOf(i)] !== JSON.stringify(p)) { e.preventDefault(); e.returnValue = ''; }
    }
  });

  async function discardDraft() {
    if (!(await confirmDialog({ title: 'Discard the draft?', note: 'Unsaved edits of this test case will be lost. The last saved version stays.', confirmLabel: 'Discard draft' }))) return;
    const i = S.selected, k = keyOf(i);
    clearTimeout(autoTimer);
    try { await enqueue(() => api('autosave', { index: i, clear: true, auto: true })); } catch (e) { toast('Server draft not removed: ' + e.message, 'error'); }
    delete S.ws[k]; delete S.drafts[k]; delete S.autosaved[k]; dropBackup(k); S.mode = 'view'; S.save = { state: 'idle' };
    render();
  }
  async function reloadData() {
    try { if (dirty()) await autosave(); await reload(); S.loadError = ''; render(); toast('Data reloaded.'); }
    catch (e) { toast('Reload failed: ' + e.message, 'error'); }
  }
  // Удаление фичи: только после подтверждения. Сервер переносит jobs/<ID>/ в jobs/_trash/ — данные можно вернуть.
  const TRASH_ICO = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6M14 11v6"/></svg>';
  const CHECK_ICO = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>';
  // Модальное подтверждение опасного действия (вместо системного confirm). Возвращает Promise<boolean>; Esc / клик по фону = отмена.
  function confirmDialog(o) {
    return new Promise(resolve => {
      const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
      const d = el('dialog', 'cdlg'); d.setAttribute('aria-labelledby', 'cdlg-title');
      const box = el('div', 'cdlg-box');
      const head = el('div', 'cdlg-head');
      const ico = el('div', 'cdlg-ico' + (o.icon === 'check' ? ' ok' : '')); ico.innerHTML = o.icon === 'check' ? CHECK_ICO : TRASH_ICO;
      const ht = el('div', 'cdlg-htext'); const h = el('h2', 'cdlg-title', o.title); h.id = 'cdlg-title';
      ht.append(h, el('p', 'cdlg-sub', 'This action needs your confirmation.'));
      head.append(ico, ht); box.append(head);
      if (o.warn) box.append(el('div', 'cdlg-warn', o.warn));
      if (o.note) box.append(el('p', 'cdlg-note', o.note));
      if (Array.isArray(o.items) && o.items.length) { const ul = el('ul', 'cdlg-items'); o.items.forEach(x => ul.append(el('li', null, x))); box.append(ul); }
      const foot = el('div', 'cdlg-foot');
      const cancel = el('button', 'btn', 'Cancel'); cancel.type = 'button';
      const go = el('button', 'btn ' + (o.icon === 'check' ? 'primary' : 'cdlg-go'), o.confirmLabel || 'Confirm'); go.type = 'button';
      if (o.check) { // обязательное подтверждение QA галочкой (Keep test case)
        const lab = el('label', 'check cdlg-check'), cb = el('input'); cb.type = 'checkbox'; lab.append(cb, el('span', null, o.check)); box.append(lab);
        go.disabled = true; cb.addEventListener('change', () => { go.disabled = !cb.checked; });
      }
      foot.append(cancel, go); box.append(foot); d.append(box);
      let done = false;
      const close = v => { if (done) return; done = true; d.close(); d.remove(); resolve(v); };
      cancel.addEventListener('click', () => close(false));
      go.addEventListener('click', () => close(true));
      d.addEventListener('cancel', e => { e.preventDefault(); close(false); });
      d.addEventListener('click', e => { if (e.target === d) close(false); });
      document.body.append(d); d.showModal(); cancel.focus();
    });
  }
  /** Подтверждение экспорта с нерешёнными пунктами (2026-12-09): диалог Dashboard вместо confirm() браузера.
   *  Пункты сгруппированы (вопросы BA / источники), ссылки укорочены и кликабельны. true — QA подтвердил именно этот список. */
  function confirmWarnings(warnings) {
    return new Promise(resolve => {
      const ws = (warnings || []).map(w => typeof w === 'string' ? { text: w } : w);
      const url = s => (String(s).match(/https?:\/\/\S+/) || [''])[0];
      const short = u => { try { const x = new URL(u); return x.host + (x.pathname.length > 1 ? '/…' : ''); } catch (e) { return u; } };
      const item = w => {
        const u = url(w.text || ''), id = w.id || (String(w.text).match(/^(\S+?)[:\s]/) || ['', ''])[1];
        let body = String(w.text || '').replace(u, '').trim();
        if (id && body.startsWith(id)) body = body.slice(id.length).replace(/^[:\s]+/, '');
        body = body.replace(/^open blocking question —\s*/, '');
        body = body.replace(/^\(([^)]+)\)\s*(unavailable|not read yet):?\s*(not compared;\s*)?/, (m, ty, st) => (st === 'unavailable' ? 'Unavailable' : 'Not read yet') + ' (' + ty.replace(/_/g, ' ') + '). ');
        body = body.replace(/^(\S)/, c => c.toUpperCase());
        return '<li class="wdlg-item"><span class="wdlg-id mono">' + esc(id || '•') + '</span><div class="wdlg-text">' + esc(body) +
          (u ? ' <a href="' + esc(u) + '" target="_blank" rel="noopener noreferrer" title="' + esc(u) + '">' + esc(short(u)) + ' ↗</a>' : '') + '</div></li>';
      };
      const qs = ws.filter(w => w.kind === 'blocking_question'), src = ws.filter(w => w.kind !== 'blocking_question');
      const group = (title, hint, list) => list.length ? '<section class="wdlg-group"><h3>' + esc(title) + ' <span class="cnt">' + list.length + '</span></h3><p class="cdlg-note">' + esc(hint) + '</p><ul>' + list.map(item).join('') + '</ul></section>' : '';
      const d = document.createElement('dialog'); d.className = 'cdlg wdlg'; d.setAttribute('aria-labelledby', 'wdlg-title');
      d.innerHTML = '<div class="cdlg-box"><div class="cdlg-head"><div class="cdlg-ico warn" aria-hidden="true">!</div><div class="cdlg-htext">' +
        '<h2 class="cdlg-title" id="wdlg-title">Continue with unresolved items?</h2><p class="cdlg-sub">' + plural(ws.length, 'item') + ' still need attention. Your confirmation is recorded.</p></div></div>' +
        '<div class="wdlg-body">' +
        group('Open blocking questions to BA', 'BA has not answered yet — expected results that depend on them are not confirmed.', qs) +
        group('Sources not compared with the test cases', 'Behaviour described only in these sources is not checked.', src) + '</div>' +
        '<p class="cdlg-note">The Qase JSON is marked <b>“confirmed with warnings”</b>. Nothing is sent to Qase at this step.</p>' +
        '<div class="cdlg-foot"><button type="button" class="btn" data-w="0">Cancel</button><button type="button" class="btn primary" data-w="1">Continue with warnings</button></div></div>';
      let done = false;
      const close = v => { if (done) return; done = true; d.close(); d.remove(); resolve(v); };
      d.querySelectorAll('[data-w]').forEach(b => b.addEventListener('click', () => close(b.dataset.w === '1')));
      d.addEventListener('cancel', e => { e.preventDefault(); close(false); });
      d.addEventListener('click', e => { if (e.target === d) close(false); });
      document.body.append(d); d.showModal(); d.querySelector('[data-w="0"]').focus();
    });
  }
  async function deleteJob(id) {
    const j = ((S.data && S.data.jobs) || []).find(x => x.id === id);
    if (!j || j.legacy || S.busy) return;
    const decided = (j.approved || 0) + (j.needs_fix || 0);
    const ok = await confirmDialog({
      title: 'Delete feature?',
      note: 'The feature disappears from the Dashboard. Its folder is moved to jobs/_trash/ and can be restored from there.',
      warn: decided ? decided + ' test case(s) already have QA decisions.' : '',
      confirmLabel: 'Delete feature',
    });
    if (!ok) return;
    S.busy = true;
    try {
      if (id === (S.data && S.data.active_job)) { clearTimeout(autoTimer); await flushAll(); }
      const r = await api('job_delete', { id });
      S.ws = {}; S.drafts = {}; S.autosaved = {}; S.selected = 0; S.save = { state: 'idle' };
      await reload(); S.home = true; persistUi(); render();
      toast('Feature ' + id + ' deleted. Folder moved to ' + r.trash + '.');
    } catch (e) { toast('Could not delete feature: ' + e.message, 'error', 8000); }
    finally { S.busy = false; }
  }
  async function switchJob(id, openProject) {
    if (!id) return;
    if (id === (S.data && S.data.active_job)) { if (openProject) { S.home = false; persistUi(); render(); } return; }
    S.busy = true;
    try {
      clearTimeout(autoTimer); await flushAll(); await api('job_select', { id });
      S.ws = {}; S.drafts = {}; S.autosaved = {}; S.selected = 0; S.save = { state: 'idle' };
      await reload(); S.home = !openProject; persistUi(); render();
    } catch (e) { toast('Could not switch feature: ' + e.message, 'error', 8000); await reload(); render(); }
    finally { S.busy = false; }
  }
  // Нерешённые пункты (блокирующие вопросы, недоступные источники): сервер отвечает 409 needs_confirmation со списком и его отпечатком.
  // QA подтверждает именно этот список (confirm с перечнем) → повтор с acknowledge_warnings. auto (фоновый экспорт) — никогда не подтверждает
  // сам: возвращает null. Отказ QA — null, ничего не собрано.
  async function withConfirmation(path, body, auto) {
    try { return await api(path, body); }
    catch (e) {
      if (!(e.data && e.data.needs_confirmation)) throw e;
      if (auto || !(await confirmWarnings(e.data.warnings))) return null;
      return api(path, Object.assign({}, body, { acknowledge_warnings: e.data.warnings_sig }));
    }
  }
  // Экспорт Qase JSON: актуальные данные → существующая структурная валидация + dashboard_adapter.py + validate_qase_cases.py (сервер).
  // Только Approved. Ничего не отправляется в Qase. Решения QA не меняются.
  async function buildExport(auto) {
    if (S.exporting) return;
    if (dirtyIndexes().length) {
      if (auto) return; // автоматически — только когда все правки применены
      if (!(await confirmDialog({ title: 'Export with unsaved edits?', icon: 'check', warn: 'There are unsaved edits.', note: 'The export uses the last saved version of each test case.', confirmLabel: 'Continue' }))) return;
    }
    S.exporting = true; renderOverview();
    try {
      await reload(); // проверка актуальности данных перед сборкой
      const c = L.counts(cases(), reviews());
      if (!c.approved) throw new Error('No approved test cases');
      if (!auto && c.approved !== c.total) throw new Error('Not all test cases are approved (' + c.approved + ' of ' + c.total + ')');
      let r;
      try { r = await withConfirmation('export_qase', {}, auto); }
      catch (e) { await reload(); throw e; }
      await reload();
      if (!r) return; // нужно подтверждение QA: автоматически не подтверждаем, QA отказался — ничего не собрано
      toast((auto ? 'All test cases are approved — ' : '') + 'Qase JSON ready: ' + r.count + ' of ' + r.total + ' approved test case(s)' + (L.readinessView(S.data.export_readiness, S.data.export).acknowledged ? ', confirmed with unresolved items' : '') + '. Nothing was sent to Qase.', 'success', 8000);
    } catch (e) {
      toast('Qase JSON not built: ' + e.message + (e.data && e.data.errors && e.data.errors.length ? '\n' + e.data.errors.slice(0, 8).join('\n') : '') + '\nTest cases and QA decisions are unchanged.', 'error', 15000);
    } finally { S.exporting = false; render(); }
  }
  // ---------------- Import to Qase: модальное окно ----------------
  // Шаги: setup (проект, папка фичи, подпапки) → translating → confirm (явное подтверждение) → importing → result.
  // Импорт выполняет сервер (токен QASE_API_TOKEN только там); окно лишь показывает состояние из /api/data.
  const QI_ROOT = 'Feature Testing — In Progress';
  // Что уйдёт в Qase при повторном импорте: изменённые после импорта кейсы (правки по новым требованиям, ошибки, доработки) и новые.
  function reimportText(q) {
    const ch = (q.changed_keys || []).length, nw = (q.new_keys || []).length;
    return [ch ? ch + ' changed' : '', nw ? nw + ' new' : ''].filter(Boolean).join(', ') || 'QA decisions changed';
  }
  function defaultFeatureTitle() {
    const meta = L.deriveMeta(S.data && S.data.draft, S.data && S.data.requirements);
    const job = ((S.data && S.data.jobs) || []).find(j => j.id === (S.data && S.data.active_job));
    if (job && !job.legacy && /^\d+ \| /.test(job.title || '')) return job.title;
    const id = String(meta.ba[0] || meta.stories[0] || (job && !job.legacy ? job.id : '') || '').replace(/\D/g, '');
    return (id ? id + ' | ' : '') + (meta.title || '');
  }
  function openImport() {
    const q = S.data.qase_import || {}, qi = L.qaseImportView(q);
    const resume = qi.failed && (q.cases || []).length;
    // Повторный импорт (кейсы правились после импорта): та же папка в том же проекте; обновлять ли кейсы на месте — выбор QA (Replace matching).
    const again = qi.changed && L.progress(cases(), reviews()).allApproved && !(S.data.requirements_gate || {}).blocked;
    S.qi = { open: true, step: qi.imported || (qi.changed && !again) ? 'result' : qi.running ? 'importing' : 'setup', projects: null, error: '',
      project: q.project || '', projectTitle: q.project_title || '', feature: q.feature_title || defaultFeatureTitle(),
      groups: Object.assign({}, q.groups || {}), resume: resume || again, again, replace: resume ? q.replace === true : false }; // Replace matching выключен по умолчанию (2026-12-09); прерванный импорт продолжается с прежним выбором // подпапки пока не задаются в окне (отдельная фича); при продолжении — как в прерванном импорте
    let d = $('qdlg');
    if (!d) { d = document.createElement('dialog'); d.id = 'qdlg'; d.className = 'cdlg qdlg'; d.setAttribute('aria-labelledby', 'qdlg-title');
      d.addEventListener('cancel', e => { e.preventDefault(); closeImport(); });
      d.addEventListener('input', e => { const f = e.target;
        if (f.id === 'qi-feature') S.qi.feature = f.value;
        if (f.id === 'qi-replace') { S.qi.replace = f.checked; return renderImport(); }
        const p = $('qi-path'); if (p) p.textContent = pathText(); });
      document.body.append(d); }
    renderImport(); d.showModal();
    if (S.qi.step === 'setup') loadProjects();
  }
  function closeImport() { const d = $('qdlg'); if (d && d.open) d.close(); if (S.qi) S.qi.open = false; }
  async function loadProjects() {
    S.qi.projects = null; S.qi.projectsError = ''; renderImport();
    try { const r = await api('qase/projects'); S.qi.projects = r.projects || [];
      if (!S.qi.project && S.qi.projects.length === 1) { S.qi.project = S.qi.projects[0].code; S.qi.projectTitle = S.qi.projects[0].title; } }
    catch (e) { S.qi.projectsError = e.message; }
    renderImport();
  }
  const pathText = () => (S.qi.projectTitle || 'Project') + ' / ' + QI_ROOT + ' / ' + (S.qi.feature.trim() || '…');
  function syncImportStep() {
    const tr = L.translationView(S.data.translation), qi = L.qaseImportView(S.data.qase_import);
    if (S.qi.step === 'translating') { if (tr.ready) S.qi.step = 'confirm'; else if (tr.failed) { S.qi.step = 'setup'; S.qi.error = 'Translation failed: ' + ((S.data.translation || {}).errors || []).join(' '); } }
    if (S.qi.step === 'importing' && !qi.running) S.qi.step = 'result';
    renderImport();
  }
  async function importNext() {
    S.qi.feature = S.qi.feature.replace(/\s+/g, ' ').trim();
    if (!S.qi.project) { S.qi.error = 'Choose a Qase project.'; return renderImport(); }
    if (!S.qi.feature) { S.qi.error = 'Enter the feature folder name, e.g. 45957 | Compromised accounts.'; return renderImport(); }
    S.qi.error = '';
    if (L.translationView(S.data.translation).ready) { S.qi.step = 'confirm'; return renderImport(); }
    S.qi.step = 'translating'; renderImport();
    try { if (!(await withConfirmation('translate', {}, false))) { S.qi.step = 'setup'; S.qi.error = 'Not started: the export needs QA confirmation of the unresolved items.'; await reload(); render(); return renderImport(); } await reload(); render(); syncImportStep(); }
    catch (e) { S.qi.step = 'setup'; S.qi.error = 'Translation not started: ' + e.message; renderImport(); }
  }
  async function confirmImport() {
    S.qi.step = 'importing'; S.qi.error = ''; renderImport();
    try {
      await api('qase/import', { confirm: true, project: S.qi.project, project_title: S.qi.projectTitle, feature_title: S.qi.feature, groups: S.qi.groups, replace: S.qi.replace });
      await reload(); render(); syncImportStep();
    } catch (e) { S.qi.step = 'confirm'; S.qi.error = e.message; renderImport(); }
  }
  function renderImport() {
    const d = $('qdlg'); if (!d || !S.qi) return;
    const st = S.qi.step, cs = cases(), tr = S.data.translation || {}, q = S.data.qase_import || {}, qi = L.qaseImportView(q);
    const head = (title, sub) => '<div class="cdlg-head"><div class="cdlg-ico qdlg-ico" aria-hidden="true">⤒</div><div class="cdlg-htext"><h2 class="cdlg-title" id="qdlg-title">' + esc(title) + '</h2><p class="cdlg-sub">' + esc(sub) + '</p></div></div>';
    const err = S.qi.error ? '<div class="cdlg-warn qdlg-err" role="alert">' + esc(S.qi.error) + '</div>' : '';
    const loader = text => '<div class="qdlg-load"><span class="spin" aria-hidden="true"></span>' + esc(text) + '</div>';
    let body = '', foot = '';
    if (st === 'setup') {
      const ps = S.qi.projects;
      const plist = S.qi.projectsError ? '<div class="cdlg-warn qdlg-err">' + esc(S.qi.projectsError) + '</div><button class="btn sm" data-act="qi-retry-projects">Retry</button>'
        : !ps ? loader('Loading Qase projects…')
        : !ps.length ? '<div class="cdlg-warn">No Qase projects available for this token.</div>'
        : '<div class="qdlg-projects" role="radiogroup" aria-label="Qase project">' + ps.map(p => '<button type="button" role="radio" class="qdlg-proj" data-act="qi-project" data-code="' + esc(p.code) + '" data-title="' + esc(p.title) + '" aria-checked="' + (S.qi.project === p.code) + '"' + (S.qi.resume && S.qi.project !== p.code ? ' disabled' : '') + '><b>' + esc(p.title) + '</b><small>' + esc(p.code) + (p.cases != null ? ' · ' + p.cases + ' cases' : '') + '</small></button>').join('') + '</div>';
      body = head('Import to Qase', cs.length + ' approved test cases → ' + QI_ROOT) + err +
        '<section class="qdlg-sec"><h3>1. Qase project</h3>' + plist + '</section>' +
        '<section class="qdlg-sec"><h3>2. Feature folder</h3><input id="qi-feature" class="input" value="' + esc(S.qi.feature) + '" maxlength="255" placeholder="45957 | Compromised accounts"' + (S.qi.resume ? ' readonly' : '') + '>' +
          '<p class="cdlg-note">Format «ID | Feature». The ready feature folder is created inside ' + esc(QI_ROOT) + ' (the root folder is created if the project has none).</p>' +
          '<p class="qdlg-path" id="qi-path">' + esc(pathText()) + '</p></section>' +
        '<section class="qdlg-sec"><label class="qdlg-check"><input type="checkbox" id="qi-replace"' + (S.qi.replace ? ' checked' : '') + '> Replace matching test cases</label>' +
          '<p class="cdlg-note">' + (S.qi.replace ? 'Test cases already in Qase (imported before, or with a Qase ID) are updated in place — same Qase ID, new content. Unchanged ones are not sent.'
            : 'Changed test cases are created in Qase as NEW cases; the old ones stay in Qase unchanged. Unchanged ones are not sent.') + '</p>' +
          (S.qi.again ? '<p class="cdlg-note">Import again: ' + esc(reimportText(q)) + ' since the last import.</p>' : '') + '</section>';
      // Разбивка по подпапкам (логические сьюты) — отдельная будущая фича; сейчас все кейсы идут прямо в папку фичи.
      foot = '<button class="btn" data-act="qi-close">Cancel</button><button class="btn primary" data-act="qi-next"' + (ps && ps.length ? '' : ' disabled') + '>' + (L.translationView(tr).ready ? 'Next' : 'Translate to English') + '</button>';
    } else if (st === 'translating') {
      body = head('Translating to English', 'Claude Code translates the approved test cases. Usually 1–3 minutes.') + loader(tr.step ? 'Translation: ' + tr.step + '…' : 'Starting…') + '<p class="cdlg-note">Nothing is sent to Qase yet. You can close this window; the translation continues.</p>';
      foot = '<button class="btn" data-act="qi-close">Close</button>';
    } else if (st === 'confirm') {
      // Дерево сьютов фичи: путь из английского JSON (порядок обхода = порядок тестирования); старый формат — S.qi.groups.
      const titles = new Map((tr.titles || []).map(x => [x.case_key, x.title])), suiteOf = new Map((tr.titles || []).map(x => [x.case_key, x.suite || ''])), groups = {};
      const ordered = (tr.titles || []).length ? (tr.titles || []).map(x => cs.find(c => c.case_key === x.case_key)).filter(Boolean) : cs;
      ordered.forEach(c => { const g = ((S.qi.groups || {})[c.case_key] || suiteOf.get(c.case_key) || '').trim(); (groups[g] = groups[g] || []).push(c); });
      const order = Object.keys(groups);
      const done = new Set((q.cases || []).map(x => x.case_key)), chg = new Set(q.changed_keys || []);
      const act = k => !done.has(k) ? 'new' : chg.has(k) ? (S.qi.replace ? 'update' : 'new copy') : 'unchanged';
      const cnt = a => cs.filter(c => act(c.case_key) === a).length;
      const plan = done.size ? [['new', 'create'], ['update', 'update'], ['new copy', 'create as new'], ['unchanged', 'not sent']].filter(x => cnt(x[0])).map(x => cnt(x[0]) + ' ' + x[1]).join(' · ') : '';
      body = head(S.qi.again ? 'Confirm import again' : 'Confirm import', 'Check where the test cases go. This sends data to Qase.') + err +
        '<dl class="qdlg-sum"><dt>Project</dt><dd>' + esc(S.qi.projectTitle) + ' <small>' + esc(S.qi.project) + '</small></dd><dt>Folder</dt><dd>' + esc(QI_ROOT) + ' / <b>' + esc(S.qi.feature) + '</b></dd><dt>Test cases</dt><dd>' + cs.length + ' · English · status Draft</dd>' +
          '<dt>Replace matching</dt><dd>' + (S.qi.replace ? 'Yes — update in place' : 'No — changed cases are created as new') + '</dd>' + (plan ? '<dt>Changes</dt><dd>' + esc(plan) + '</dd>' : '') + '</dl>' +
        '<div class="qdlg-tree">' + order.map(g => '<div class="qdlg-g"><div class="qdlg-gname">' + '📁 ' + esc(g ? S.qi.feature + ' / ' + g : S.qi.feature) + '</div><ul>' +
          groups[g].map(c => '<li><span class="qdlg-key">' + esc(c.case_key) + '</span>' + esc(titles.get(c.case_key) || c.title || '') + (done.size ? ' <small class="qdlg-act">' + esc(act(c.case_key)) + '</small>' : '') + '</li>').join('') + '</ul></div>').join('') + '</div>' +
        '<p class="cdlg-note">Existing folders with the same names are reused. Unchanged test cases already in Qase are not sent again.</p>' +
        '<p class="cdlg-note"><a href="/api/translate/download?job=' + encodeURIComponent(activeJob() || '') + '" download>Download English JSON</a> to review the full text.</p>';
      const sendN = done.size ? cs.length - cnt('unchanged') : cs.length;
      foot = '<button class="btn" data-act="qi-back">Back</button><button class="btn primary" data-act="qi-confirm">' + (done.size ? 'Send ' + sendN + ' test case' + (sendN === 1 ? '' : 's') + ' to Qase' : 'Import ' + cs.length + ' test cases') + '</button>';
    } else if (st === 'importing') {
      body = head('Importing to Qase', S.qi.projectTitle + ' / ' + QI_ROOT + ' / ' + S.qi.feature) + loader(q.step ? 'Import: ' + q.step + '…' : 'Starting…') + '<p class="cdlg-note">Do not close Dashboard until the import finishes.</p>';
      foot = '<button class="btn" data-act="qi-close">Close</button>';
    } else {
      const list = q.cases || [], byG = {};
      list.forEach(x => (byG[x.suite || ''] = byG[x.suite || ''] || []).push(x));
      const ok = qi.imported || qi.changed;
      body = head(ok ? 'Test cases are in Qase' : 'Import failed', (q.project_title || q.project || '') + ' / ' + QI_ROOT + ' / ' + (q.feature_title || '')) +
        (qi.changed ? '<div class="cdlg-warn">Test cases changed after the import (' + esc(reimportText(q)) + '). Approve all test cases, then click Import to Qase again to update them.</div>' : '') +
        (qi.imported && q.last_run && (q.last_run.updated || q.last_run.created) ? '<p class="cdlg-note">Last run: ' + q.last_run.created + ' created, ' + q.last_run.updated + ' updated.</p>' : '') +
        ((q.removed_keys || []).length ? '<p class="cdlg-note">Removed locally but still in Qase (not deleted by import): ' + esc(q.removed_keys.join(', ')) + '.</p>' : '') +
        (qi.failed ? '<div class="cdlg-warn qdlg-err">' + esc((q.errors || []).join(' ')) + '</div><p class="cdlg-note">' + list.length + ' of ' + cs.length + ' test cases were created. Retry continues with the missing ones (same project and folder).</p>' : '') +
        (q.feature_suite_url ? '<p class="cdlg-note"><a href="' + esc(q.feature_suite_url) + '" target="_blank" rel="noopener">Open the feature folder in Qase ↗</a></p>' : '') +
        '<div class="qdlg-tree">' + Object.keys(byG).map(g => '<div class="qdlg-g"><div class="qdlg-gname">📁 ' + esc(g ? (q.feature_title || '') + ' / ' + g : q.feature_title || '') + '</div><ul>' +
          byG[g].map(x => '<li><a href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(q.project + '-' + x.qase_id) + '</a> ' + esc(x.title) + '</li>').join('') + '</ul></div>').join('') + '</div>';
      foot = qi.failed ? '<button class="btn" data-act="qi-close">Close</button><button class="btn primary" data-act="qi-back">Retry</button>' : '<button class="btn primary" data-act="qi-close">Close</button>';
    }
    d.innerHTML = '<div class="cdlg-box qdlg-box">' + body + '<div class="cdlg-foot">' + foot + '</div></div>';
    if (st === 'result' && qi.failed) { S.qi.resume = (q.cases || []).length > 0; }
  }

  // Import to Qase, шаг 1: перевод на английский. Сервер запускает фоновую задачу; Dashboard опрашивает /api/data, пока она идёт.
  let translatePoll = 0;
  async function startTranslation() {
    if (S.translating || S.exporting) return;
    if (dirtyIndexes().length) { toast('Save or discard unsaved edits before translating.', 'error', 8000); return; }
    S.translating = true; renderOverview();
    try {
      if (!(await withConfirmation('translate', {}, false))) { toast('Translation not started: the export needs QA confirmation of the unresolved items.', 'error', 8000); await reload(); return; }
      toast('Translation started — usually 1–3 minutes. You can keep working; nothing is sent to Qase.', 'success', 8000);
      await reload();
    } catch (e) {
      toast('Translation not started: ' + e.message, 'error', 15000);
      await reload();
    } finally { S.translating = false; render(); }
  }
  function pollTranslation() {
    const busyNow = () => L.translationView(S.data && S.data.translation).running || L.qaseImportView(S.data && S.data.qase_import).running;
    if (translatePoll || !busyNow()) return;
    translatePoll = setTimeout(async () => {
      translatePoll = 0;
      try { await reload(); } catch (e) { /* сервер недоступен — следующая попытка */ }
      const tr = L.translationView(S.data && S.data.translation), qi = L.qaseImportView(S.data && S.data.qase_import);
      if (S.qi && S.qi.open) syncImportStep();
      else if (tr.ready && !qi.running && qi.state === 'none') toast('English Qase JSON is ready. Nothing was sent to Qase.', 'success', 8000);
      else if (tr.failed) toast('Translation failed:\n' + ((S.data.translation || {}).errors || []).join('\n'), 'error', 20000);
      render(); pollTranslation();
    }, 3000);
  }
  // Все кейсы Approved и JSON отсутствует/устарел → сформировать автоматически (одна попытка на изменение данных).
  function maybeAutoExport() {
    if (!S.loaded || S.exporting || S.busy || S.stopping || srv.state !== 'on' || !S.data) return;
    const pg = L.progress(cases(), reviews()), st = (S.data.export || {}).state || 'none';
    if (!pg.allApproved || !(st === 'none' || st === 'stale') || dirtyIndexes().length || (S.data.requirements_gate || {}).blocked) return;
    const key = JSON.stringify(reviews()) + cases().map(c => L.caseHash(c)).join();
    if (S.autoExport === key) return;
    S.autoExport = key;
    setTimeout(() => buildExport(true), 0);
  }
  const downloadExport = () => downloadFile('/api/export/download', 'qase_approved_ru.json', 'Downloaded {name}. Import it into Qase manually — nothing is sent automatically.');
  async function downloadFile(url, fallback, msg) {
    try {
      const r = await fetch(url, { cache: 'no-store', headers: apiHeaders() });
      if (!r.ok) { let j = {}; try { j = await r.json(); } catch (e) { /* не JSON */ } await reload(); render(); throw new Error(j.error || 'HTTP ' + r.status); }
      const blob = await r.blob(), a = document.createElement('a');
      const name = (/filename="([^"]+)"/.exec(r.headers.get('Content-Disposition') || '') || [])[1] || fallback;
      a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      toast(msg.replace('{name}', name), 'success', 8000);
    } catch (e) { toast('Download failed: ' + e.message, 'error', 9000); }
  }

  // ---------------- Сервер: статус, таймер, restart, пауза ----------------
  let srv = { state: 'unknown', remaining: null, url: location.origin, timeout: 0 }, active = false, lastSync = Date.now(), wasOn = false, firstOn = true, idleFlushed = false;
  ['keydown', 'mousedown', 'input', 'wheel'].forEach(ev => document.addEventListener(ev, () => { active = true; }, { passive: true }));
  async function ping() {
    if (S.restarting) return;
    try {
      await ensureCsrf();
      const r = await fetch('/api/ping', { method: 'POST', headers: apiHeaders(), body: JSON.stringify({ active }) });
      if (r.status === 403) csrfToken = null; // сервер запущен заново — токен перечитается на следующем опросе
      if (!r.ok) throw new Error();
      const j = await r.json(); active = false;
      const prev = srv.state;
      srv = { state: j.standby ? 'standby' : 'on', remaining: j.remaining_s, url: j.url, timeout: j.idle_timeout_s, warnBefore: j.warn_before_s, startCmd: j.start_cmd || srv.startCmd }; lastSync = Date.now();
      if (srv.state === 'on' && (prev === 'off' || prev === 'standby') && S.loaded) onReconnected(prev);
    } catch (e) { srv.state = 'off'; }
    drawSrv();
  }
  // Сервер снова доступен (Start, ручной запуск после завершения процесса): данные перечитываются, правки из памяти и браузера не теряются.
  async function onReconnected(prev) {
    S.stopped = false; S.pausedView = false;
    try { await reload(); S.loadError = ''; render(); } catch (e) { return; }
    if (dirty()) await autosave();
    toast(prev === 'standby' ? 'Server started. Data reloaded — nothing was lost.' : 'Server is back online. Data reloaded — nothing was lost.', 'success');
  }
  async function startServer() {
    try { await api('start', {}); } catch (e) { toast('Could not start: ' + e.message, 'error'); return; }
    await ping();
  }
  async function copyStartCmd() {
    const cmd = srv.startCmd || 'python3 review/server.py';
    try { await navigator.clipboard.writeText(cmd); toast('Start command copied. Paste it into Terminal; the page reconnects automatically.', 'success', 8000); }
    catch (e) { prompt('Copy this command and run it in Terminal:', cmd); }
  }
  async function extend() { try { await api('extend', {}); await ping(); } catch (e) { srv.state = 'off'; drawSrv(); } }
  function drawSrv() {
    const el = $('srv'), b = $('srvbanner'), m = $('menu-srv');
    const rem = srv.remaining == null ? null : Math.max(0, srv.remaining - Math.floor((Date.now() - lastSync) / 1000));
    if (S.restarting) { el.innerHTML = '<span class="dot warn"></span><span>Restarting…</span>'; m.textContent = 'Restarting the server…'; b.className = 'banner warn show'; b.innerHTML = '<span class="grow">⟳ <b>Server is restarting.</b> Your data is saved; the page reconnects automatically.</span>'; return; }
    if (rem != null && rem <= 15 && dirtyIndexes().length && !idleFlushed) { idleFlushed = true; autosave(); }
    if (rem != null && rem > 15) idleFlushed = false;
    drawStatusbar();
    // Кнопка остановки есть вверху (шапка) и внизу (строка состояния) — состояние у обеих одинаковое.
    const setHb = (act, label, cls, title) => document.querySelectorAll('[data-stop-btn]').forEach(hb => { hb.dataset.act = act; hb.textContent = label; hb.className = 'btn sm stop-btn ' + cls; hb.title = title; hb.disabled = !!S.stopping; if (S.stopping && act === 'stop') hb.textContent = 'Saving & stopping…'; });
    if (srv.state === 'off') {
      el.className = 'srv-chip'; el.innerHTML = '<span class="dot off"></span><span>Offline</span>';
      m.innerHTML = '<span class="dot off"></span> Server process is not running · ' + esc(srv.url);
      setHb('copy-cmd', '⧉ Copy start command', 'is-start', 'The server process has exited. Copy the command, run it in Terminal — the page reconnects automatically.');
      b.className = 'banner off show';
      b.innerHTML = '<span class="grow"><b>Server process is not running.</b> All saved data is on disk; edits typed now are kept in this browser. Start it in Terminal: <code>' + esc(srv.startCmd || 'python3 review/server.py') + '</code> — the page reconnects automatically.</span><button class="btn sm" data-act="copy-cmd">⧉ Copy command</button><button class="btn sm" data-act="ping">Check again</button>';
      wasOn = false; $('btn-restart').disabled = true; return;
    }
    if (srv.state === 'standby') {
      el.className = 'srv-chip'; el.innerHTML = '<span class="dot off"></span><span>Stopped</span>';
      const left = rem == null ? '' : ' The process exits in ' + L.fmtTime(rem) + ' if not started.';
      m.innerHTML = '<span class="dot off"></span> Server stopped (standby) · ' + esc(srv.url) + '<br><span class="muted">' + esc(left.trim()) + '</span>';
      setHb('start', '▶ Start server', 'is-start', 'Start the server and continue the review. Nothing was lost.');
      b.className = 'banner off show';
      b.innerHTML = '<span class="grow"><b>Server stopped.</b> All changes are saved.' + esc(left) + '</span><button class="btn sm primary" data-act="start">▶ Start server</button><button class="btn sm" data-act="restart">⟳ Restart</button>';
      wasOn = false; $('btn-restart').disabled = false; return;
    }
    if (srv.state !== 'on') return;
    $('btn-restart').disabled = false;
    setHb('stop', '■ Save & stop server', '', 'Save all edits, comments and QA decisions, then stop the server. QA decisions are not changed.');
    const warn = rem != null && rem <= (srv.warnBefore || 300);
    const timer = rem == null ? 'No auto-stop' : 'Auto-stop in ' + L.fmtTime(rem);
    el.className = 'srv-chip' + (warn ? ' warn' : '');
    el.innerHTML = '<span class="dot ' + (warn ? 'warn' : 'on') + '"></span><span>' + (warn ? 'Stops in ' + L.fmtTime(rem) : 'Online') + '</span>';
    el.title = 'Server online · ' + srv.url + ' · ' + timer + ' — open workspace menu';
    m.innerHTML = '<span class="dot ' + (warn ? 'warn' : 'on') + '"></span> Online · <a href="' + esc(srv.url) + '">' + esc(srv.url) + '</a><br><span class="muted">' + timer + (srv.timeout ? ' (stops after ' + Math.round(srv.timeout / 60) + ' min of inactivity; any action extends it)' : '') + '</span>';
    if (warn) { b.className = 'banner warn show'; b.innerHTML = '<span class="grow">⚠ <b>Server stops in ' + L.fmtTime(rem) + '</b> due to inactivity' + (dirtyIndexes().length ? ' — <b>you have unsaved changes</b>; a draft is autosaved before it stops' : '') + '. Any action on the page extends it.</span><button class="btn sm primary" data-act="extend">Extend</button>'; }
    else if (!wasOn) { b.className = 'banner'; wasOn = true; firstOn = false; }
    else if (b.classList.contains('warn')) b.className = 'banner';
  }
  function drawStatusbar() {
    const a = $('sb-srv'); if (!a) return;
    const st = S.restarting ? ['warn', 'Restarting…'] : srv.state === 'on' ? ['on', 'Server online'] : srv.state === 'standby' ? ['off', 'Server stopped'] : srv.state === 'off' ? ['off', 'Server not running'] : ['warn', 'Connecting…'];
    a.innerHTML = '<span class="dot ' + st[0] + '"></span>' + esc(st[1]) + (srv.url ? ' · <span class="mono">' + esc(String(srv.url).replace(/^https?:\/\//, '')) + '</span>' : '');
  }
  async function restartServer() {
    if (S.restarting) return;
    try { await flushAll(); }
    catch (e) { if (!(await confirmDialog({ title: 'Restart anyway?', icon: 'check', warn: 'Could not save edits: ' + e.message, note: 'The draft stays in autosave.', confirmLabel: 'Restart' }))) return; await autosave(); }
    S.restarting = true; drawSrv();
    try { await api('restart', {}); }
    catch (e) {
      if (e.status === 409) { S.restarting = false; drawSrv(); toast('Not restarted: ' + e.message, 'error', 10000); return; } // идёт импорт / перевод / обновление кейсов
      /* иначе сервер уже закрывает соединение */
    }
    for (let t = 0; t < 40; t++) {
      await new Promise(r => setTimeout(r, 750));
      try {
        const r = await fetch('/api/status', { cache: 'no-store' });
        if (r.ok) {
          S.restarting = false; await ping(); await reload(); render();
          const b = $('srvbanner'); b.className = 'banner on show'; b.innerHTML = '<span class="grow">✓ <b>Server restarted.</b> All your data is saved.</span><button class="btn sm" data-act="hide-banner">Hide</button>';
          setTimeout(() => { if (b.classList.contains('on')) b.className = 'banner'; }, 6000);
          return;
        }
      } catch (e) { /* ещё не поднялся */ }
    }
    S.restarting = false; srv.state = 'off'; drawSrv();
  }
  // Save & stop server (только в header): блокировка повторного нажатия → сохранить все правки и комментарии → зафиксировать сессию
  // ревью с текущими QA Decisions (/api/pause, решения не меняются) → дождаться подтверждения → остановить сервер (/api/stop).
  // Любая ошибка сохранения — сервер НЕ останавливается, правки остаются в черновике/браузере.
  async function saveAndStop() {
    if (S.stopping) return;
    if (!(await confirmDialog({ title: 'Save and stop the server?', icon: 'check', note: 'All edits and comments are saved, then the server stops. QA decisions are not changed — this pauses the review, it is not Approve.', confirmLabel: 'Save & stop' }))) return;
    S.stopping = true; clearTimeout(autoTimer); drawSrv(); setSave('saving');
    try {
      await flushAll();
      await enqueue(() => api('pause', { index: S.selected }));
      await reload();
    } catch (e) {
      S.stopping = false;
      const i = S.selected; if (cases()[i] && dirty(i)) putBackup(keyOf(i), payload(i), L.caseHash(cases()[i]));
      S.save = { state: 'failed', error: e.message, retry: saveAndStop };
      toast('Save failed — the server was NOT stopped: ' + e.message + '. Your edits are kept.', 'error', 12000); render(); drawSrv(); return;
    }
    try { await api('stop', {}); }
    catch (e) { S.stopping = false; S.save = { state: 'idle' }; toast('All data is saved, but the server could not be stopped: ' + e.message, 'error', 10000); render(); drawSrv(); return; }
    S.stopping = false; S.stopped = true; S.pausedView = true; S.tab = 'cases'; S.save = { state: 'idle' }; render();
    await ping();
    toast('All changes saved. Server stopped. Use ▶ Start server to continue.', 'success', 8000);
  }

  // ---------------- Компактный режим: обзор уходит вверх при прокрутке ----------------
  let ignoreScrollUntil = 0, pinnedOpen = false; const lastTop = new WeakMap();
  function setCompact(on, manual) {
    if (manual) pinnedOpen = !on; // обзор развернули вручную — не сворачиваем автоматически, пока не вернутся к началу
    document.body.classList.toggle('compact', on);
    const b = $('btn-overview'); if (b) { b.textContent = on ? 'Overview ▾' : 'Overview ▴'; b.setAttribute('aria-expanded', String(!on)); }
    const mi = $('mi-overview'); if (mi) { mi.setAttribute('aria-checked', String(!on)); mi.classList.toggle('on', !on); }
  }
  document.addEventListener('scroll', e => {
    const el = e.target; if (!el || !el.id || !['case-view', 'case-list', 'side'].includes(el.id)) return;
    if (el.id === 'case-view') updateActiveSection();
    return; // V4: project summary не сворачивается автоматически (компактный, всегда виден); скрыть — меню Workspace
    const prev = lastTop.get(el) ?? 0, top = el.scrollTop; lastTop.set(el, top);
    if (Date.now() < ignoreScrollUntil || window.innerWidth <= 1024 || S.overviewHidden) return;
    const room = el.scrollHeight - el.clientHeight; // короткий контент не сворачиваем — иначе «дрожание»
    if (top > prev && top > 40 && room > 260) { if (!pinnedOpen) setCompact(true); }
    else if (top < prev && top <= 4) { pinnedOpen = false; setCompact(false); }
  }, true);

  // ---------------- Init ----------------
  async function init() {
    const u = restoreUi();
    applyPanels();
    if (S.overviewHidden) setCompact(true, false);
    try { await reload(); S.loadError = ''; }
    catch (e) { S.loadError = e.message; render(); return; }
    const s = S.data.session && S.data.session.session;
    const k = s && s.status === 'paused' && s.last_case_key ? s.last_case_key : u.selectedKey;
    if (['#cases', '#questions'].includes(location.hash)) S.tab = location.hash.slice(1); // прямая ссылка на вкладку
    const idx = k ? indexOfKey(k) : -1, tab = S.tab;
    openCase(idx >= 0 ? idx : 0);
    S.tab = tab; persistUi(); // openCase() записал tab='cases' — восстанавливаем сохранённую вкладку
    S.loaded = true; render();
  }
  ping(); setInterval(ping, 10000); setInterval(drawSrv, 1000);
  init();
  window.__qa = { S, L }; // для отладки и UI-тестов
})();
