#!/usr/bin/env python3
"""Структурная проверка JSON для импорта в Qase — по образцу реальных экспортов проекта VALETAX.

  python3 scripts/qase_format.py <file.json> [<file.json> ...]

Эталон структуры (сверено 2026-11-28 по трём экспортам VALETAX-2026-11-28*.json,
эталон без содержания — examples/qase_import_format.json).
Экспорты задают только ФОРМАТ, содержание и значения полей из них не берутся:
  {"suites": [suite]}
  suite = {id?, title, description, preconditions, suites: [suite], cases: [case]}
  case  = {id?, <qa_config.qase_case_field_order в этом порядке>}
  step  = {position, action, expected_result, data, steps: []}
  custom_field = {id, internal_id, title, type, value: [...]}

`id` (docs.qase.io/en/articles/12514198: при «Replace matching test cases» Qase сопоставляет кейсы
по id и перезаписывает найденный):
  - новые кейсы — БЕЗ id, номер выдаёт Qase; придуманный id перезаписал бы чужой кейс → ERROR;
  - кейсы, загруженные из Qase на правку (`dashboard_adapter.py from-qase`, ключ QASE-<id>), —
    с прежним id, чтобы обновить кейс, а не создать дубль. Разрешённые id передаются в
    allowed_case_ids (validate_qase_cases.py берёт их из work/approved_keys.json);
  - id у suite в нашем файле не ставится никогда.

Значения enum здесь не проверяются (это делает validate_qase_cases.py): только ключи,
порядок, типы и служебные поля, которые Qase не знает (case_key, source_ref, ...).
"""
import sys
from _common import CONFIG, load

CASE_FIELDS = CONFIG['qase_case_field_order']
SUITE_FIELDS = ['id', 'title', 'description', 'preconditions', 'suites', 'cases']
STEP_FIELDS = ['position', 'action', 'expected_result', 'data', 'steps']
CF_FIELDS = ['id', 'internal_id', 'title', 'type', 'value']

STR = (str,)
STR_OR_NULL = (str, type(None))
CASE_TYPES = {
    'title': STR, 'description': STR_OR_NULL, 'preconditions': STR_OR_NULL, 'postconditions': STR_OR_NULL,
    'priority': STR, 'severity': STR, 'type': STR, 'behavior': STR, 'automation': STR, 'status': STR,
    'is_flaky': STR, 'layer': STR, 'milestone': (int, type(None)), 'custom_fields': (list,),
    'steps_type': STR, 'steps': (list,), 'tags': (list,), 'params': (list,), 'is_muted': STR,
}


def _keys(obj, expected, label, errors, allow_id):
    if not isinstance(obj, dict):
        errors.append(f'{label}: должен быть объектом, получено {type(obj).__name__}')
        return False
    keys = list(obj.keys())
    extra = [k for k in keys if k not in expected]
    if extra:
        errors.append(f'{label}: лишние поля, которых нет в формате Qase: {extra}')
    if not allow_id and 'id' in obj:
        errors.append(f'{label}: поле id в сгенерированном файле запрещено (риск перезаписи кейса в Qase)')
    want = [k for k in expected if k != 'id' or (allow_id and 'id' in obj)]
    missing = [k for k in want if k not in obj]
    if missing:
        errors.append(f'{label}: нет обязательных полей {missing}')
    present = [k for k in keys if k in expected and (k != 'id' or allow_id)]
    if not missing and present != [k for k in want if k in present]:
        errors.append(f'{label}: порядок полей не как в экспорте Qase: {present}')
    return True


def _case(c, label, errors, allow_id, allowed_ids, seen_ids):
    cid = c.get('id') if isinstance(c, dict) else None
    known = cid is not None and isinstance(cid, int) and not isinstance(cid, bool) and cid in allowed_ids
    if cid is not None and not allow_id and not known:
        errors.append(f'{label}: id={cid!r} не из Qase (нет ключа QASE-{cid}) — у новых кейсов id не ставится, '
                      'иначе импорт перезапишет чужой кейс')
    if cid is not None and (allow_id or known):
        if cid in seen_ids:
            errors.append(f'{label}: id={cid} повторяется в файле')
        seen_ids.add(cid)
    if not _keys(c, ['id'] + CASE_FIELDS, label, errors, True):
        return
    for k, types in CASE_TYPES.items():
        if k in c and not isinstance(c[k], types):
            errors.append(f'{label}: {k} должен быть {"/".join(t.__name__ for t in types)}, получено {type(c[k]).__name__}')
    if not all(isinstance(t, str) for t in c.get('tags') or []):
        errors.append(f'{label}: tags — только строки')
    for i, cf in enumerate(c.get('custom_fields') or [], 1):
        if _keys(cf, CF_FIELDS, f'{label} custom_field {i}', errors, True) and not isinstance(cf.get('value'), list):
            errors.append(f'{label} custom_field {i}: value должен быть списком')
    for i, s in enumerate(c.get('steps') or [], 1):
        sl = f'{label} step {i}'
        if not _keys(s, STEP_FIELDS, sl, errors, True):
            continue
        if not isinstance(s.get('position'), int):
            errors.append(f'{sl}: position должен быть int')
        for k in ('action', 'expected_result', 'data'):
            if k in s and not isinstance(s[k], str):
                errors.append(f'{sl}: {k} должен быть строкой (пустая строка, не null)')
        if not isinstance(s.get('steps'), list):
            errors.append(f'{sl}: steps должен быть списком')


def format_problems(doc, allow_id=False, allowed_case_ids=()):
    """Список ошибок структуры. allow_id=True — для реальных экспортов Qase;
    allowed_case_ids — id кейсов, загруженных из Qase на правку (ключ QASE-<id>)."""
    errors, seen_ids, allowed = [], set(), set(allowed_case_ids or ())
    if not isinstance(doc, dict) or list(doc.keys()) != ['suites'] or not isinstance(doc.get('suites'), list):
        return ['корень должен быть {"suites": [...]} без других полей']

    def walk(suites, path):
        for s in suites:
            label = 'suite ' + ' / '.join(path + [str(s.get('title', '?')) if isinstance(s, dict) else '?'])
            if not _keys(s, SUITE_FIELDS, label, errors, allow_id):
                continue
            if not isinstance(s.get('title'), str) or not s.get('title'):
                errors.append(f'{label}: пустой title')
            for k in ('description', 'preconditions'):
                if k in s and not isinstance(s[k], STR_OR_NULL):
                    errors.append(f'{label}: {k} должен быть строкой или null')
            for k in ('suites', 'cases'):
                if not isinstance(s.get(k), list):
                    errors.append(f'{label}: {k} должен быть списком')
            for n, c in enumerate(s.get('cases') or [], 1):
                title = c.get('title') if isinstance(c, dict) else None
                _case(c, f'{label} → case {n} «{title}»', errors, allow_id, allowed, seen_ids)
            walk(s.get('suites') or [], path + [s['title']])

    walk(doc['suites'], [])
    return errors


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('Usage: python3 scripts/qase_format.py [--export] file.json [...]')
    args = sys.argv[1:]
    allow_id = '--export' in args
    bad = False
    for p in [a for a in args if a != '--export']:
        errs = format_problems(load(p), allow_id=allow_id)
        print(f'{p}: {"OK" if not errs else f"{len(errs)} ошибок формата"}')
        for e in errs:
            print(' - ERROR', e)
        bad |= bool(errs)
    sys.exit(1 if bad else 0)
