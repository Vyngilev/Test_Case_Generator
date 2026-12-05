"""Human Approval Gate для ручного (CLI) пути экспорта и перевода — Requirements Review V2, Stage 5.

dashboard_adapter.py approved и translate.py extract/merge работают с файлами, которые собирает Dashboard. Без проверки ручной
запуск мог выпустить устаревший JSON (собранный до BA Update, правки QA или Confirm removal) в обход Human Approval Gate.
Правила берутся из review/server.py (тот же gate, что у кнопок Dashboard), без копии логики; HTTP-сервер не запускается.
"""
import os
import sys
from _common import ROOT, JOB


def _server():
    sys.path.insert(0, str(ROOT / 'review'))
    os.environ.setdefault('QA_REVIEW_NO_BROWSER', '1')
    import server  # HTTP-сервер стартует только под __main__
    server.set_active_job(JOB or 'legacy', persist=False)
    return server


def require_current_export(step, need_ru_json=False):
    """Останавливает CLI-шаг, если экспорт заблокирован Requirements Review или approved_cases.json не соответствует
    текущим кейсам и решениям QA (что-то изменили, удалили или сняли Approve после экспорта)."""
    S = _server()
    err = S.gate_error()
    if err:
        raise SystemExit(f'{step}: {err}')
    draft = S.load(S.DRAFT, {'cases': []}); rv = S.load(S.STATE, {'reviews': {}}).get('reviews', {})
    current = [(S.ckey(c, i), S.case_fingerprint(c)) for i, c in enumerate(draft.get('cases', []))
               if S.effective_review(c, rv.get(S.ckey(c, i), {})).get('status') == 'approved' and not S.valid_case(c)]
    exported = [(str(c.get('case_key')), S.case_fingerprint(c)) for c in (S.load(S.APPROVED, {}).get('cases') or [])]
    if exported != current:
        raise SystemExit(f'{step}: {S.APPROVED.relative_to(ROOT)} is outdated — test cases or QA decisions changed after it was '
                         'exported. Export again from the Dashboard (Qase JSON), then repeat this step.')
    # Те же проверки готовности, что у кнопок Dashboard: текущий lint и один набор кейсов; нерешённые блокирующие вопросы и
    # недоступные / неизученные источники — только если QA подтвердил именно этот список для именно этих кейсов (журнал подтверждений).
    rd = S.export_readiness(S.ACTIVE_JOB, draft)
    if rd['problems']:
        raise SystemExit(f'{step}: the current test cases fail checks — ' + '; '.join(rd['problems'][:3]) +
                         '. Fix them, export again from the Dashboard, then repeat this step.')
    if not S.warnings_confirmed(S.ACTIVE_JOB, rd, S.export_fingerprint(draft, S.load(S.STATE, {'reviews': {}}))):
        raise SystemExit(f'{step}: {len(rd["warnings"])} unresolved item(s) were not confirmed by QA for the current test cases ('
                         + ', '.join(w['id'] for w in rd['warnings']) + '). Export from the Dashboard and confirm them there, then repeat this step.')
    if need_ru_json and (not S.QASE_JSON.exists() or S.QASE_JSON.stat().st_mtime < S.APPROVED.stat().st_mtime):
        raise SystemExit(f'{step}: {S.QASE_JSON.relative_to(ROOT)} is older than the approved export — '
                         'run python3 scripts/dashboard_adapter.py approved first.')
    if need_ru_json:  # перевод — только с RU JSON, который Dashboard считает готовым: текущий lint, один набор кейсов, подтверждение QA
        ex = S.export_status(draft, S.load(S.STATE, {'reviews': {}}))
        if ex['state'] != 'ready':
            why = {'invalid': 'current checks fail: ' + '; '.join((ex.get('errors') or [])[:3]),
                   'unconfirmed': 'unresolved items (blocking questions / unavailable sources) were not confirmed by QA'}.get(ex['state'], ex['state'])
            raise SystemExit(f'{step}: the Qase JSON is not ready ({why}). Build it again from the Dashboard, then repeat this step.')
