#!/usr/bin/env python3
"""Тесты-воспроизведения рисков из технического аудита (2026-12-05).

Каждый тест проверяет ЖЕЛАЕМОЕ (безопасное) поведение. Пока риск не закрыт, тест падает — это и есть воспроизведение.
После исправления тест должен проходить без изменений (кроме отмеченных мест).
Всё выполняется на временной копии проекта (ServerCase), Claude и Qase — подставные; реальные данные и внешние системы не трогаются.

  python3 -m unittest review.tests.test_audit_risks -v   (или discover -s review/tests -p 'test_audit_risks.py')
"""
import json, os, shutil, subprocess, sys, threading, time, unittest, urllib.request, urllib.error
from pathlib import Path

import test_server as T


def only_own(cls):
    """Отключить тесты, унаследованные от базовых классов test_server (там они уже выполняются)."""
    own = {k for k in vars(cls) if k.startswith('test_')}
    for name in dir(cls):
        if name.startswith('test_') and name not in own:
            setattr(cls, name, None)
    return cls


def post_raw(port, path, body, headers):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode(), method='POST', headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b'{}')
        except Exception: return e.code, {}
    except Exception as e:  # обрыв соединения сервером — тоже результат
        return 0, {'exception': repr(e)}


def server_tracebacks(case):
    """Остановить сервер теста и вернуть строки исключений из его вывода."""
    case.proc.terminate()
    try: out = case.proc.stdout.read()
    except Exception: out = ''
    return [l for l in out.splitlines() if 'Error' in l or 'Exception' in l][-8:]


def concurrent_posts(case, path, body, n):
    """n одновременных POST от «Dashboard» (токен и фича как у настоящей вкладки) → список (status, json)."""
    bar = threading.Barrier(n); out = [None] * n; hdr = case.api_headers(path, body)
    def go(i):
        bar.wait()
        out[i] = post_raw(case.port, path, body, hdr)
    ts = [threading.Thread(target=go, args=(i,)) for i in range(n)]
    for t in ts: t.start()
    for t in ts: t.join(60)
    return out


# ---------------------------------------------------------------- 1. CSRF
@only_own
class TestCsrf(T.ServerCase):
    """Посторонняя страница в браузере может отправить «простой» cross-origin POST (Content-Type: text/plain, без preflight).
    Желаемое: сервер отклоняет запрос (403) и ничего не меняет."""

    def test_cross_origin_text_plain_approve_is_rejected(self):
        before = self.read('output/review_state.json', {'reviews': {}})
        s, j = post_raw(self.port, '/api/decision', {'index': 0, 'status': 'approved', 'comment': ''},
                        {'Content-Type': 'text/plain;charset=UTF-8', 'Origin': 'http://evil.example'})
        after = self.read('output/review_state.json', {'reviews': {}})
        self.assertEqual(s, 403, f'cross-origin approve accepted: HTTP {s} {j}; review_state now {after}')
        self.assertEqual(after, before)

    def test_cross_origin_import_request_is_rejected_before_any_check(self):
        s, j = post_raw(self.port, '/api/qase/import', {'confirm': True, 'project': 'VALETAX', 'feature_title': '1 | X'},
                        {'Content-Type': 'text/plain;charset=UTF-8', 'Origin': 'http://evil.example'})
        self.assertEqual(s, 403, f'cross-origin import request reached business checks: HTTP {s} {j}')

    def test_same_origin_json_without_token_is_rejected(self):
        s, j = post_raw(self.port, '/api/decision', {'index': 0, 'status': 'approved', 'comment': ''}, {'Content-Type': 'application/json'})
        self.assertEqual((s, j.get('csrf')), (403, True), j)
        self.assertEqual(self.read('output/review_state.json', {'reviews': {}}).get('reviews'), {})

    def test_foreign_host_header_is_rejected(self):
        """DNS rebinding: страница чужого домена, указывающего на 127.0.0.1, присылает свой Host."""
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}/api/csrf', headers={'Host': f'evil.example:{self.port}'})
        try: s = urllib.request.urlopen(req, timeout=5).status
        except urllib.error.HTTPError as e: s = e.code
        self.assertEqual(s, 403)

    def test_status_stays_open_for_cli(self):
        self.assertTrue(self.get('/api/status')['ok'])  # curl из CLAUDE.md: без токена и Origin


# ---------------------------------------------------------------- 2. Гонки запуска перевода и импорта, restart во время импорта
@only_own
class TestTranslateRace(T.TestTranslation):
    """RU JSON ещё не собран: start_translation между проверкой _translate['running'] и его установкой запускает
    build_qase_export (подпроцессы) — широкое окно гонки. Желаемое: ровно один запуск ok."""

    def test_parallel_translate_starts_once(self):
        self.approve_all()
        res = concurrent_posts(self, '/api/translate', {}, 4)
        oks = [j for s, j in res if s == 200 and j.get('ok')]
        self.wait_done()
        drops = [j['exception'] for s, j in res if s == 0]
        tb = server_tracebacks(self) if drops or len(oks) != 1 else []
        self.assertEqual(len(oks), 1, f'{len(oks)} translation runs started; statuses {[s for s, _ in res]}; dropped: {drops}; server: {tb}')


class SlowFakeQase(T.FakeQase):
    """FakeQase с режимами: delay — POST /case отвечает через delay секунд (кейс создаётся ПОСЛЕ паузы, как в реальном
    сервисе, который успел обработать запрос); drop_at — кейс с этим номером создаётся, но ответ не отправляется (обрыв)."""
    delay = 0.0
    drop_at = None

    def route(self, h, method, path, q, body):
        if path.startswith('/v1/case/') and method == 'POST':
            if self.delay: time.sleep(self.delay)
            if self.drop_at is not None and len(self.cases) == self.drop_at:
                self.drop_at = None
                self.next_id += 1; self.cases.append({'id': self.next_id, 'project': path.split('/')[3], **body})
                h.close_connection = True
                return  # кейс создан, ответ потерян
        return super().route(h, method, path, q, body)


@only_own
class QaseBase(T.TestQaseImport):
    delay = 0.0
    drop_at = None

    def extra_env(self):
        env = super().extra_env()
        self.qase.close()
        self.qase = SlowFakeQase(self.qase_suites, None); self.qase.delay = self.delay; self.qase.drop_at = self.drop_at
        env.update(QASE_API_URL=self.qase.url)
        return env


@only_own
class TestParallelImport(QaseBase):
    delay = 0.3

    def test_parallel_import_creates_each_case_once(self):
        self.translated()
        res = concurrent_posts(self, '/api/qase/import', self.body(), 8)
        oks = [j for s, j in res if s == 200 and j.get('ok')]
        self.wait_import(60); time.sleep(1.0)
        titles = [c['title'] for c in self.qase.cases]
        drops = [j['exception'] for s, j in res if s == 0]
        tb = server_tracebacks(self) if drops or len(oks) != 1 or len(titles) != 3 else []
        self.assertEqual((len(oks), len(titles)), (1, 3),
                         f'import runs started: {len(oks)}, cases in Qase: {len(titles)}; statuses {[s for s, _ in res]}; dropped: {drops}; server: {tb}')


@only_own
class TestLostQaseResponse(QaseBase):
    drop_at = 1  # второй кейс создан в Qase, но ответ потерян

    def test_resume_after_lost_response_creates_no_duplicate(self):
        self.translated(); self.post('/api/qase/import', self.body())
        q = self.wait_import(60)
        self.assertEqual(q['state'], 'failed', q)
        self.assertEqual(len(self.qase.cases), 2, 'precondition: 2 cases exist in Qase, journal knows only 1')
        self.post('/api/qase/import', self.body())
        q = self.wait_import(60)
        self.assertEqual(q['state'], 'done', q)
        titles = [c['title'] for c in self.qase.cases]
        self.assertEqual(len(titles), 3, f'{len(titles)} cases in Qase after resume (expected 3): {titles}')
        adopted = [c['case_key'] for c in q['cases'] if c.get('adopted')]
        self.assertEqual(adopted, ['K-002'], q['cases'])  # найденный в Qase кейс помечен и привязан к своему ключу


@only_own
class TestRestartDuringImport(QaseBase):
    delay = 2.0

    def test_restart_while_import_runs_is_rejected(self):
        self.translated(); self.post('/api/qase/import', self.body())
        end = time.time() + 20
        while time.time() < end and 'creating cases' not in str(self.get('/api/data')['qase_import'].get('step')): time.sleep(0.1)
        s, j = post_raw(self.port, '/api/restart', {}, self.api_headers('/api/restart', {}))
        if s == 409: return
        # Сервер перезапустился посреди импорта: измеряем последствие для сообщения об ошибке.
        time.sleep(3); self.wait_up(20)
        q1 = self.get('/api/data')['qase_import']
        self.qase.delay = 0
        self.post('/api/qase/import', self.body(), ok=False); q2 = self.wait_import(60)
        titles = [c['title'] for c in self.qase.cases]
        self.fail(f'/api/restart accepted during import (HTTP {s}); after restart: state={q1["state"]}, journal={len(q1["cases"])}; '
                  f'after resume: state={q2["state"]}, cases in Qase={len(titles)} (expected 3): {titles}')


# ---------------------------------------------------------------- 3. Привязка запроса к фиче
@only_own
class TestJobBinding(T.ServerCase):
    """Две вкладки: вкладка 1 открыла фичу A, вкладка 2 переключила сервер на B. Запрос вкладки 1 несёт job=A.
    Желаемое: сервер отвечает 409, ничего не собирает для B."""

    def setUp(self):
        super().setUp()
        for jid in ('FEAT-A', 'FEAT-B'):
            self.post('/api/job_create', {'id': jid, 'title': jid})
            self.write(f'jobs/{jid}/output/draft/cases.json', {'project': jid, 'suite_path': [jid],
                       'cases': [T.make_case(f'{jid}-1', 'BA1-AC-1: L1'), T.make_case(f'{jid}-2', 'US2-AC-01: L2')]})
            for i in range(2): self.post('/api/decision', {'index': i, 'status': 'approved', 'comment': ''})
        # активна FEAT-B (последняя созданная) — «вторая вкладка»

    def test_export_for_other_job_is_rejected(self):
        s, j = self.post('/api/export_qase', {'job': 'FEAT-A'}, ok=False)
        built_b = (self.tmp / 'jobs/FEAT-B/output/approved/qase_approved_ru.json').exists()
        self.assertEqual(s, 409, f'request for FEAT-A was executed on the active job (HTTP {s}); FEAT-B export written: {built_b}')

    def test_export_without_feature_id_is_rejected(self):
        s, j = post_raw(self.port, '/api/export_qase', {}, {'Content-Type': 'application/json', 'X-QA-CSRF': self.get('/api/csrf')['token']})
        self.assertEqual(s, 409, j); self.assertIn('Feature ID', j['error'])

    def test_download_for_other_job_is_rejected(self):
        s, _, b = self.raw('/api/export/download?job=FEAT-A')
        self.assertEqual(s, 409, b)

    def test_decision_from_other_tab_is_already_protected(self):
        """Контроль: решение со старым key/fingerprint уже отклоняется (stale_check) — этот путь защищён."""
        d = self.get('/api/data')
        s, j = self.post('/api/decision', {'index': 0, 'status': 'needs_fix', 'comment': '', 'key': 'FEAT-A-1',
                                           'fingerprint': d['fingerprints']['0']}, ok=False)
        self.assertEqual(s, 409, j)


# ---------------------------------------------------------------- 4. Восстановление txn_write после фиксации
@only_own
class TestTxnRecoveryAfterCommit(T.ServerCase):
    """Эмуляция падения в txn_write ПОСЛЕ всех os.replace, во время очистки бэкапов: tmp-файлов уже нет (все записаны),
    журнал остался, у cases.json бэкап ещё есть, у review_state.json уже удалён.
    Желаемое: перезапуск не откатывает зафиксированную транзакцию. (После исправления с явным флагом committed
    эмуляция должна добавить этот флаг в журнал — так поступит исправленный txn_write.)"""

    def test_committed_transaction_is_not_rolled_back(self):
        draft = self.read('output/draft/cases.json')
        old = json.loads(json.dumps(draft)); new = json.loads(json.dumps(draft))
        new['cases'][0]['title'] = 'Фича: НОВАЯ ВЕРСИЯ после транзакции'
        state_new = {'reviews': {'K-001': {'status': 'pending', 'comment': 'from txn', 'edited': True}}}
        self.write('output/draft/cases.json', new); self.write('output/review_state.json', state_new)
        self.write('output/draft/cases.json.ba-bak', old)
        out = self.tmp / 'output'
        self.write('output/.ba_update_txn.json', {'run_id': 'emulated', 'started_at': '2026-12-05T00:00:00', 'files': [
            {'path': str(out / 'draft/cases.json'), 'tmp': str(out / 'draft/cases.json.ba-new'), 'backup': str(out / 'draft/cases.json.ba-bak')},
            {'path': str(out / 'review_state.json'), 'tmp': str(out / 'review_state.json.ba-new'), 'backup': str(out / 'review_state.json.ba-bak')}]})
        self.get('/api/data')  # recover_ba_updates() вызывается при каждом /api/data
        title = self.read('output/draft/cases.json')['cases'][0]['title']
        st = self.read('output/review_state.json')
        self.assertEqual(title, new['cases'][0]['title'],
                         f'committed cases.json rolled back to the old version; review_state.json kept the new one: {st == state_new} → files out of sync')


# ---------------------------------------------------------------- 5. Готовность экспорта после prepare.py
@only_own
class TestReadinessAfterPrepare(T.ServerCase):
    """После prepare.py (новый пакет требований: work/ очищен) старый экспорт не должен оставаться «JSON ready»."""

    def test_new_package_invalidates_old_export(self):
        for i in range(2): self.post('/api/decision', {'index': i, 'status': 'approved', 'comment': ''})
        _, j = self.post('/api/export_qase', {}); self.assertEqual(j['export']['state'], 'ready', j)
        req = self.tmp / 'requirements/NEW-1/NEW-1_consolidated.md'; req.parent.mkdir(parents=True)
        req.write_text('# NEW-1\nAC-1: другое требование\n', encoding='utf-8')
        reg = req.parent / 'source_registry.json'; reg.write_text(json.dumps({'story': 'NEW-1', 'sources': []}), encoding='utf-8')
        env = {k: v for k, v in os.environ.items() if k != 'QA_JOB'}
        r = subprocess.run([sys.executable, 'scripts/prepare.py', str(req), '--sources', str(reg)], cwd=self.tmp, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.tmp / 'work/ac.json').exists(), 'precondition: prepare.py cleared work/')
        ex = self.get('/api/data')['export']
        self.assertNotEqual(ex['state'], 'ready', f'export of the previous package is still "ready" after prepare.py: {ex}')



# ================================================================ Повторный аудит 2026-12-05 (после 54d0ea0)
class GhostSuiteQase(SlowFakeQase):
    """Qase, который игнорирует фильтр suite_id в GET /case и к каждому кейсу добавляет «двойника» из другой папки
    (тот же заголовок, описание и шаги). Двойник не хранится в self.cases — он только виден при поиске."""

    def route(self, h, method, path, q, body):
        if path.startswith('/v1/case/') and method == 'GET':
            ents = []
            for c in self.cases:
                e = {'id': c['id'], 'title': c['title'], 'description': c.get('description'), 'suite_id': c.get('suite_id'), 'steps': c.get('steps') or []}
                ents += [e, {**e, 'id': c['id'] + 100000, 'suite_id': (c.get('suite_id') or 0) + 100000}]
            off, lim = int(q.get('offset', 0)), min(int(q.get('limit', 10)), 100)
            return h.send({'status': True, 'result': {'total': len(ents), 'filtered': len(ents), 'count': len(ents[off:off + lim]), 'entities': ents[off:off + lim]}})
        return super().route(h, method, path, q, body)


@only_own
class TestDedupChecksSuite(QaseBase):
    """Если Qase не применит фильтр suite_id, одинаковый кейс из ДРУГОЙ папки не должен ни «приниматься», ни блокировать импорт."""
    drop_at = 1

    def extra_env(self):
        env = super().extra_env()
        self.qase.close()
        self.qase = GhostSuiteQase(self.qase_suites, None); self.qase.drop_at = self.drop_at
        env.update(QASE_API_URL=self.qase.url)
        return env

    def test_twin_in_other_suite_is_not_adopted(self):
        self.translated(); self.post('/api/qase/import', self.body())
        self.assertEqual(self.wait_import(60)['state'], 'failed')
        self.post('/api/qase/import', self.body())
        q = self.wait_import(60)
        self.assertEqual(q['state'], 'done', q)
        self.assertEqual(len(self.qase.cases), 3, [c['title'] for c in self.qase.cases])
        by_key = {c['case_key']: c for c in q['cases']}
        self.assertEqual([k for k, c in by_key.items() if c.get('adopted')], ['K-002'], q['cases'])
        self.assertLess(by_key['K-002']['qase_id'], 100000, 'adopted the twin from another suite')


@only_own
class TestRestartRaceWithImport(QaseBase):
    """Одновременные /api/restart и /api/qase/import: оба не могут быть приняты (импорт убил бы перезапуск)."""
    delay = 1.0

    def test_restart_and_import_are_not_both_accepted(self):
        self.translated()
        imp_body = self.body(); imp_h = self.api_headers('/api/qase/import', imp_body); rs_h = self.api_headers('/api/restart', {})
        bar = threading.Barrier(2); out = {}
        def go(name, path, body, h):
            bar.wait(); out[name] = post_raw(self.port, path, body, h)
        ts = [threading.Thread(target=go, args=('import', '/api/qase/import', imp_body, imp_h)),
              threading.Thread(target=go, args=('restart', '/api/restart', {}, rs_h))]
        for t in ts: t.start()
        for t in ts: t.join(30)
        imp_ok = out['import'][0] == 200 and out['import'][1].get('ok')
        self.assertFalse(imp_ok and out['restart'][0] == 200, f'both accepted: {out}')
        if out['restart'][0] == 200: time.sleep(2); self.wait_up(20)


@only_own
class TestBaEndpointsJobBinding(TestJobBinding):
    """qa_fix / requirements_apply / requirements_test_update / ba_removal: запрос вкладки другой фичи → 409, ничего не делается."""

    def test_ba_endpoints_reject_other_job(self):
        for path, body in (('/api/qa_fix', {'action': 'start', 'index': 0, 'comment': 'x'}),
                           ('/api/requirements_apply', {'id': 'RR-1'}),
                           ('/api/requirements_test_update', {'id': 'RR-1', 'state': 'no_changes'}),
                           ('/api/ba_removal', {'id': 'RR-1'})):
            s, j = self.post(path, {**body, 'job': 'FEAT-A'}, ok=False)
            self.assertEqual((s, j.get('job_mismatch')), (409, True), f'{path}: {s} {j}')


class TestBeaconAutosave(unittest.TestCase):
    """Автосохранение при закрытии вкладки должно передавать CSRF-токен и фичу (sendBeacon заголовки не передаёт → 403)."""

    def test_unload_autosave_sends_api_headers(self):
        js = (Path(__file__).resolve().parents[1] / 'static/app.js').read_text(encoding='utf-8')
        self.assertNotIn('sendBeacon(', js)
        self.assertRegex(js, r"fetch\('/api/autosave', \{ method: 'POST', keepalive: true, headers: apiHeaders\(\)")


if __name__ == '__main__':
    unittest.main()
