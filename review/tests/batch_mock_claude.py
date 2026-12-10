#!/usr/bin/env python3
"""Mock Claude CLI для тестов генерации порциями (review/tests/test_batch_gen.py). Платных вызовов нет.
Сценарий — JSON-файл в QA_MOCK_SCENARIO; счётчики и журнал вызовов — в QA_MOCK_STATE. Ключи сценария:
  suites (int) · truncate {batch: n} · wrong_key {batch: n} · sleep {batch: s} · dup_pair [k1, k2] · visual {AC: path}
  rename_on_feedback (AC) — при feedback переименовать пункт этого AC · plan_dup_once — первый ответ PLAN_ITEMS с дублем ·
  consolidate: same_suite | cross_suite — PLAN_CONSOLIDATE объединяет первые два пункта (одного сьюта / разных сьютов)."""
import json, os, sys, time
from pathlib import Path

args = sys.argv[1:]
system = args[args.index('--system-prompt') + 1]
mode = system.split('MODE: ', 1)[1].split('.', 1)[0]
payload = json.loads(sys.stdin.read() or '{}')
sc = json.loads(Path(os.environ['QA_MOCK_SCENARIO']).read_text()) if os.environ.get('QA_MOCK_SCENARIO') else {}
state_path = Path(os.environ.get('QA_MOCK_STATE', '/dev/null'))
state = json.loads(state_path.read_text()) if state_path.is_file() else {'counts': {}, 'calls': []}
SUITES = ['Configuration', 'Requests', 'History', 'Notifications', 'Reports', 'Limits']


def bump(name):
    state['counts'][name] = state['counts'].get(name, 0) + 1
    return state['counts'][name]


def log(**kw):
    state['calls'].append({'mode': mode, 'tools': '--restricted' in args, 'files': sorted(os.listdir('.')), **kw})
    if state_path.name != 'null':
        state_path.write_text(json.dumps(state, ensure_ascii=False))


def out(obj, truncate=False):
    text = '```json\n' + json.dumps(obj, ensure_ascii=False) + '\n```'
    if truncate:
        text = text[:len(text) // 2]
    print(json.dumps({'type': 'result', 'is_error': False, 'result': text, 'total_cost_usd': 0.001,
                      'usage': {'input_tokens': 100, 'output_tokens': 50}}))
    sys.exit(0)


def tag(p): return (p.get('feature') or {}).get('feature_tag') or 'Тестовая фича'


if mode == 'PLAN_STRUCTURE':
    log()
    ids = [a['id'] for a in payload['acceptance_criteria'] if a['id'] not in {u['id'] for u in payload.get('uncovered') or []}]
    n = max(1, min(int(sc.get('suites', 4)), len(ids)))
    q, r = divmod(len(ids), n)
    bounds = [sum(q + (j < r) for j in range(i)) for i in range(n + 1)]
    out({'feature_tag': 'Тестовая фича', 'platform': 'web', 'platform_question': None, 'suite_rationale': 'Блоки независимы по бизнес-логике.',
         'suites': [{'suite': [] if n == 1 else [SUITES[i]], 'ac': ids[bounds[i]:bounds[i + 1]], 'focus': f'Блок {i + 1}'} for i in range(n)],
         'uncovered': []})

if mode == 'PLAN_ITEMS':
    log(suite=payload['suite'])
    prev = {tuple(it['ac']): it['id'] for it in payload.get('previous_items') or []}
    items = []
    for ac in payload['suite_ac']:
        title = f'Тестовая фича: проверить правило {ac}'
        if payload.get('feedback') and sc.get('rename_on_feedback') == ac:
            title = f'Тестовая фича: проверить уточнённое правило {ac}'
        items.append({'id': prev.get((ac,)), 'title': title, 'ac': [ac], 'level': 'critical_path', 'layer': 'functional', 'platform': None,
                      'goal': f'Проверить правило {ac}', 'initial_state': 'Админ авторизован', 'reason': f'Отдельное правило {ac}',
                      'visual_refs': [sc['visual'][ac]] if ac in (sc.get('visual') or {}) else []})
    if sc.get('plan_dup_once') and not payload.get('errors') and items:
        items.append(dict(items[0], id=None))
    out({'items': items, 'merges': '', 'removed_duplicates': ''})


if mode == 'PLAN_CONSOLIDATE':
    items = payload['items']
    log(candidates=len(payload.get('candidates') or []))
    how = sc.get('consolidate')
    pair = None
    if how == 'same_suite':
        pair = next(((a, b) for i, a in enumerate(items) for b in items[i + 1:] if a['suite'] == b['suite']), None)
    elif how == 'cross_suite':
        pair = next(((a, b) for i, a in enumerate(items) for b in items[i + 1:] if a['suite'] != b['suite']), None)
    if not pair:
        out({'merges': [], 'note': 'Объединять нечего.'})
    a, b = pair
    out({'merges': [{'keep': a['ref'], 'absorb': [b['ref']], 'title': f'Тестовая фича: проверить правила {a["ac"][0]} и {b["ac"][0]}',
                     'goal': 'Проверить оба правила как варианты данных', 'initial_state': 'Админ авторизован',
                     'reason': 'Варианты одного правила', 'level': 'critical_path', 'layer': 'functional'}], 'note': ''})


def case(it, p, extra_step=False):
    ac = ', '.join(it['ac'])
    steps = [['Открыть раздел фичи в Manager Area.', '', 'Раздел открыт, таблица отображается.'],
             [f'Выполнить действие по правилу {ac}.', '', f'Результат соответствует правилу {ac}.'],
             ['Обновить страницу.', '', 'Результат сохранился после обновления.']]
    if extra_step:
        steps.append(['Открыть историю изменений.', '', 'Изменение отражено в истории.'])
    return {'key': it['key'], 'ac': it['ac'], 'title': it['title'],
            'description': f'Открыть раздел фичи и выполнить сценарий по правилу {ac}. Ожидаемый результат: правило {ac} выполняется, данные отображаются по требованию.',
            'preconditions': 'Пользователь с ролью Admin авторизован в Manager Area.', 'priority': 'medium', 'level': 'critical_path',
            'layer': 'functional', 'tags': [tag(p)], 'suite': it['suite'], 'open_questions': [], 'steps': steps}


if mode == 'BATCH':
    b = payload.get('batch')
    n = bump('BATCH:' + b)
    log(batch=b, keys=[it['key'] for it in payload['items']], images=payload.get('images'))
    if (sc.get('sleep') or {}).get(b):
        time.sleep(sc['sleep'][b])
    cases = [case(it, payload) for it in payload['items']]
    if n <= (sc.get('wrong_key') or {}).get(b, 0):
        cases[0] = dict(cases[0], key='ZZZ-999')
    out({'cases': cases}, truncate=n <= (sc.get('truncate') or {}).get(b, 0))

if mode == 'BATCH_FIX':
    log(keys=[c['key'] for c in payload['cases']])
    its = {it['key']: it for it in payload['items']}
    out({'cases': [case(its[c['key']], {'feature': {'feature_tag': c['tags'][0]}}, extra_step=True) for c in payload['cases']], 'unresolved': []})

if mode == 'REVIEW_PASS':
    keys = [c['key'] for c in payload['cases']]
    log(keys=keys)
    others = {c['key'] for c in payload['other_cases']}
    pair = sc.get('dup_pair') or []
    fixed = {c['key'] for c in payload['cases'] if len(c['steps']) > 3}
    cands = [{'keys': pair, 'reason': 'похожие сценарии'}] if len(pair) == 2 and pair[0] in keys and pair[1] in others else []
    out({'findings': {k: {'status': 'PASS', 'severity': 'low', 'comment': '', 'evidence': ''} for k in keys},
         'missing_scenarios': [], 'registry_notes': [], 'analyst_questions': [], 'duplicate_candidates': cands, 'conflict_candidates': []})

if mode == 'DUPLICATE_CHECK':
    log(pairs=[p['keys'] for p in payload['pairs']])
    out({'results': [{'keys': p['keys'], 'verdict': 'duplicate', 'comment': 'одинаковая цель'} for p in payload['pairs']]})

log()
out({})
