#!/usr/bin/env python3
"""Dashboard → Qase (без LLM).

  python3 scripts/dashboard_adapter.py approved
     output/approved/approved_cases.json (экспорт кнопкой Dashboard) → output/approved/qase_approved_ru.json

  python3 scripts/dashboard_adapter.py from-qase <qase.json>
     любой Qase-экспорт → output/draft/cases.json (правка существующих кейсов в Dashboard;
     ключ QASE-<id> — при выгрузке approved кейс сохранит прежний id и обновится в Qase)
"""
import sys
from _common import CONFIG, PATHS, load, save, rel, iter_qase_cases, with_required_custom_fields, qase_id_from_key, case_suite, order_by_suite
from build_qase import envelope
from qase_format import STEP_FIELDS

ORDER = CONFIG['qase_case_field_order']


def approved():
    from _gate_check import require_current_export
    require_current_export('dashboard_adapter.py approved')  # Human Approval Gate и актуальность approved_cases.json (Stage 5)
    doc = load(PATHS['dashboard_approved'])
    draft = load(PATHS['dashboard_draft'], default={})
    suite_path = doc.get('suite_path') or draft.get('suite_path') or ['Approved']
    cases = []
    src = order_by_suite(doc['cases'])  # порядок дерева сьютов = порядок approved_keys.json при импорте
    for c in src:
        q = {k: c.get(k, CONFIG['qase_defaults'].get(k)) for k in ORDER}
        # Служебное поле Qase, не текст кейса: старые черновики без Case Kind получают Checklist.
        q['custom_fields'] = with_required_custom_fields(q.get('custom_fields'))
        # Статус Qase: выбор QA в Dashboard сохраняется; без значения — draft (агент сам Actual не ставит).
        q['status'] = c.get('status') or CONFIG['qase_defaults']['status']
        # Automation status: выбор QA в Dashboard (Manual / Automated); без значения — Manual (решение QA 2026-12-09).
        q['automation'] = c.get('automation') or CONFIG['qase_defaults']['automation']
        for i, s in enumerate(q['steps'] or [], 1):
            s['position'] = i
            # Test Data: заполненное значение — как есть, пустое (нет/None) — пустая строка (формат Qase, не null)
            for f in ('data', 'expected_result'):
                if s.get(f) is None:
                    s[f] = ''
            s.setdefault('steps', [])
        # Шаг, добавленный в Dashboard, может прийти с другим порядком ключей — приводим к порядку экспорта Qase.
        q['steps'] = [{k: s[k] for k in STEP_FIELDS if k in s} | {k: v for k, v in s.items() if k not in STEP_FIELDS}
                      for s in (q['steps'] or [])]
        # Кейс из Qase (ключ QASE-<id>) сохраняет прежний id → импорт обновит его, а не создаст дубль.
        # Новые кейсы id не получают: номер выдаёт Qase.
        qid = qase_id_from_key(c.get('case_key'))
        if c.get('id') is not None and c.get('id') != qid:
            raise SystemExit(f'{c.get("case_key")}: id={c.get("id")!r} не совпадает с ключом — '
                             'id ставится только кейсам, загруженным из Qase (QASE-<id>)')
        if qid is not None:
            q = {'id': qid, **q}
        cases.append(q)
    save(PATHS['qase_approved_ru'], envelope(suite_path, cases, [case_suite(c) for c in src]))
    keys = [c.get('case_key') for c in src]
    save(PATHS['work'] / 'approved_keys.json', keys)
    n_upd = sum(1 for c in cases if 'id' in c)
    print(f'OK: {len(cases)} approved → {rel(PATHS["qase_approved_ru"])} '
          f'(обновление существующих в Qase: {n_upd}, новых: {len(cases) - n_upd})')


def from_qase(path):
    doc = load(path)
    flat = []
    for n, (sp, c) in enumerate(iter_qase_cases(doc), 1):
        q = dict(c)
        q['case_key'] = f'QASE-{c["id"]}' if c.get('id') else f'IMPORTED-{n:03d}'
        q['source_ref'] = q.get('source_ref') or ' / '.join(sp)
        q['description'] = q.get('description') or ''
        q['preconditions'] = q.get('preconditions') or ''
        flat.append(q)
    save(PATHS['dashboard_draft'], {'project': '', 'suite_path': ['Imported'], 'cases': flat})
    print(f'OK: {len(flat)} кейсов → {rel(PATHS["dashboard_draft"])}')


if __name__ == '__main__':
    if len(sys.argv) >= 2 and sys.argv[1] == 'approved':
        approved()
    elif len(sys.argv) == 3 and sys.argv[1] == 'from-qase':
        from_qase(sys.argv[2])
    else:
        sys.exit(__doc__)
