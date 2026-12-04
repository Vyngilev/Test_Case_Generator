#!/usr/bin/env python3
"""Mock Claude CLI для UI smoke Fix with AI (review/tests/qf_smoke.js) — ТОЛЬКО изолированная копия: QA_CLAUDE_BIN=<копия>/review/tests/qf_mock_claude.py. Платных вызовов нет.
Сценарий — по метке в QA Comment: [fail] невалидный ответ · [conflict] конфликт с AC · [none] no_changes · [partial] частично · [prio] только Priority (Reviewer не нужен) · [slow] генерация 15 с · иначе completed."""
import json, sys, time
args = sys.argv[1:]; system = args[args.index('--system-prompt') + 1]; ctx = json.loads(sys.stdin.read() or '{}')
def out(obj): print(json.dumps({'type': 'result', 'is_error': False, 'result': '```json\n' + json.dumps(obj, ensure_ascii=False) + '\n```',
                                'total_cost_usd': 0.0125, 'usage': {'input_tokens': 900, 'output_tokens': 300, 'cache_read_input_tokens': 7000}})); sys.exit(0)
if 'MODE: QA_FIX_REVIEW' in system:
    time.sleep(2); out({'verdict': 'PASS', 'summary': 'Изменение соответствует комментарию QA', 'comment_check': 'addressed', 'findings': []})
if 'MODE: QA_FIX.' not in system:
    out({'verdict': 'PASS', 'summary': 'ok', 'findings': []})
time.sleep(15 if '[slow]' in ctx.get('comment', '') else 3)
cm = ctx.get('comment', ''); case = json.loads(json.dumps(ctx['case'])); ac = (ctx.get('acceptance_criteria') or [{}])[0].get('id', 'AC')
base = {'rationale': 'Mock: обработан комментарий QA.', 'applied': [], 'unapplied': [], 'closed_questions': [], 'conflicts': []}
if '[fail]' in cm: out({'outcome': 'maybe'})
if '[conflict]' in cm: out({**base, 'outcome': 'conflict', 'rationale': 'Комментарий противоречит AC.', 'conflicts': [{'request': 'Изменить лимит', 'source': ac, 'detail': 'В AC указан другой лимит'}]})
if '[none]' in cm: out({**base, 'outcome': 'no_changes', 'rationale': 'Проверка уже есть в шаге 1 — менять нечего.'})
if '[prio]' in cm:
    case['priority'] = 'medium' if case.get('priority') != 'medium' else 'low'
    out({**base, 'outcome': 'changes', 'case': case, 'applied': [{'request': 'Понизить приоритет', 'change': 'Priority изменён'}]})
case['steps'][0][2] = case['steps'][0][2] + ' Показано уведомление об успехе.'
case['steps'].append(['Обновить страницу.', '', 'Изменения сохранились после обновления.'])
res = {**base, 'outcome': 'changes', 'case': case, 'applied': [{'request': 'Уточнить шаг 1', 'change': 'Добавлено уведомление'}, {'request': 'Проверить сохранение', 'change': 'Добавлен шаг 3'}]}
if '[partial]' in cm: res['unapplied'] = [{'request': 'Добавить точный текст ошибки', 'reason': 'missing_information', 'detail': 'Текста нет в AC и Wiki'}]
out(res)
