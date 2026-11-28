#!/usr/bin/env python3
"""Dashboard → Qase (без LLM).

  python3 scripts/dashboard_adapter.py approved
     output/approved/approved_cases.json (экспорт кнопкой Dashboard) → output/approved/qase_approved_ru.json

  python3 scripts/dashboard_adapter.py from-qase <qase.json>
     любой Qase-экспорт → output/draft/cases.json (просмотр существующих кейсов в Dashboard)
"""
import sys
from _common import CONFIG, PATHS, load, save, rel, iter_qase_cases
from build_qase import envelope

ORDER = CONFIG['qase_case_field_order']


def approved():
    doc = load(PATHS['dashboard_approved'])
    draft = load(PATHS['dashboard_draft'], default={})
    suite_path = doc.get('suite_path') or draft.get('suite_path') or ['Approved']
    cases = []
    for c in doc['cases']:
        q = {k: c.get(k, CONFIG['qase_defaults'].get(k)) for k in ORDER}
        for i, s in enumerate(q['steps'] or [], 1):
            s['position'] = i
            s.setdefault('data', '')
            s.setdefault('expected_result', '')
            s.setdefault('steps', [])
        cases.append(q)
    save(PATHS['qase_approved_ru'], envelope(suite_path, cases))
    keys = [c.get('case_key') for c in doc['cases']]
    save(PATHS['work'] / 'approved_keys.json', keys)
    print(f'OK: {len(cases)} approved → {rel(PATHS["qase_approved_ru"])}')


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
