#!/usr/bin/env python3
"""BA Update (Requirements Review V2, Stage 3): детерминированная часть Apply & Update Test Cases. Без LLM, ничего не пишет.

Вызывается сервером Dashboard (review/server.py) как подпроцесс с QA_JOB; вход — JSON в stdin, выход — JSON в stdout:

  python3 scripts/ba_update.py to_compact   {"cases":[<draft case>], "compact":{...}}  → {"cases":[<compact case>], "lossy":{key:[fields]}}
  python3 scripts/ba_update.py to_draft     {"compact":{...}, "keys":[...], "old":{key:<draft case>}} → {"cases":{key:<draft case>}}
  python3 scripts/ba_update.py lint         {"base":{compact}, "cand":{compact}, "only":[keys]} → {"new_errors":[...], "errors":[...], "warnings":[...]}

to_compact / to_draft — те же правила, что build_qase.py (to_qase_case): компактный кейс ↔ кейс Dashboard. Поля Qase, которые
генератор не ведёт (status, severity, behavior, automation, custom_fields — Case Kind, Platform …), у обновлённого кейса
берутся из старого кейса Dashboard: решения QA в Dashboard не теряются. lossy — поля кейса Dashboard, которые нельзя
восстановить из компактного вида (обновление такого кейса запрещается, чтобы не потерять ручные правки QA).
lint — существующий lint_cases.lint() (как lint_cases.py --only) для базового и нового набора кейсов: new_errors — ошибки,
которых не было до BA Update (старые ошибки не исправляются и не блокируют несвязанный BA Update).
"""
import json
import re
import sys
from _common import ROOT, PATHS, CONFIG, load, suite_problems, PLATFORM_FIELD
import build_qase
import lint_cases

LEVEL_BY_TAG = {r['tag'].lower(): lvl for lvl, r in CONFIG['level_rules'].items()}
LAYER_TAGS = {v.lower() for v in CONFIG['layer_tags'].values()}
# Поля кейса Dashboard, которых нет в компактном формате (их ведёт только QA в Dashboard): при сборке из compact берутся из
# прежнего кейса Dashboard. custom_fields — кроме Platform: Platform хранится в compact (platform) и берётся оттуда.
KEEP_FROM_DASHBOARD = ('status', 'severity', 'behavior', 'automation', 'is_flaky', 'is_muted', 'params', 'milestone')
PLATFORM_SLUG = {o['value']: o['slug'] for o in (CONFIG.get('review_fields') or {}).get('platform', []) if o.get('slug')}
COMPACT_FIELDS = ('key', 'ac', 'title', 'description', 'preconditions', 'postconditions', 'priority', 'level', 'layer', 'tags',
                  'open_questions', 'steps', 'suite', 'platform', 'work_item')
AC_TOKEN = re.compile(r'^[A-Za-z][A-Za-z0-9]*-AC-\d+$|^AC-\d+$')


def fingerprint_content(c):
    return json.dumps({k: v for k, v in c.items() if k not in ('case_key', 'ai_review', 'reviewer_notes')}, sort_keys=True, ensure_ascii=False)


def ac_ids(source_ref):
    out = []
    for part in str(source_ref or '').split(';'):
        tok = part.split(':', 1)[0].strip()
        if tok and AC_TOKEN.match(tok) and tok not in out:
            out.append(tok)
    return out


def to_compact(d, base, root):
    """Кейс Dashboard → компактный кейс (основа — запись из cases_compact.json, содержание — из Dashboard)."""
    c = {k: v for k, v in (base or {}).items() if k in COMPACT_FIELDS}
    c['key'] = d.get('case_key') or c.get('key')
    wi = str(c.get('work_item') or root.get('work_item') or '')
    level = next((LEVEL_BY_TAG[str(t).lower()] for t in d.get('tags') or [] if str(t).lower() in LEVEL_BY_TAG), c.get('level'))
    if level:
        c['level'] = level
    c.update(title=d.get('title') or '', description=d.get('description') or '', preconditions=d.get('preconditions') or '',
             priority=d.get('priority'), layer=d.get('layer'),
             steps=[[s.get('action') or '', s.get('data') or '', s.get('expected_result') or ''] for s in d.get('steps') or []],
             open_questions=list(d.get('open_questions') or []))
    if d.get('postconditions'):
        c['postconditions'] = d['postconditions']
    else:
        c.pop('postconditions', None)
    ids = ac_ids(d.get('source_ref'))
    if ids and set(ids) != set(c.get('ac') or []):
        c['ac'] = ids
    c['tags'] = [t for t in d.get('tags') or [] if str(t).lower() not in LEVEL_BY_TAG and str(t).lower() not in LAYER_TAGS and str(t) != wi]
    if d.get('suite'):
        c['suite'] = list(d['suite'])
    else:
        c.pop('suite', None)
    plat = next((f for f in d.get('custom_fields') or [] if isinstance(f, dict) and f.get('id') == PLATFORM_FIELD['id']), None)
    val = (plat.get('value') or [None])[0] if plat and isinstance(plat.get('value'), list) else None
    if val in PLATFORM_SLUG and (PLATFORM_SLUG[val] != root.get('platform') or 'platform' in c):
        c['platform'] = PLATFORM_SLUG[val]  # Platform, выбранная QA в Dashboard, хранится в compact
    return c


def merge_custom_fields(built, old):
    """custom_fields из compact (Case Kind по умолчанию, Platform) + выбор QA из прежнего кейса Dashboard для всех полей,
    кроме Platform (её актуальное значение — в compact)."""
    out = [dict(f) for f in built or []]
    for f in old or []:
        if not isinstance(f, dict) or f.get('id') == PLATFORM_FIELD['id']:
            continue
        i = next((n for n, x in enumerate(out) if x.get('id') == f.get('id')), None)
        if i is None:
            out.append(dict(f))
        else:
            out[i] = dict(f)
    return out


def to_draft(c, root, ac_items, old=None, keep_ref=True):
    """Компактный кейс → кейс Dashboard (как build_qase.py). Содержание — из compact; поля, которых в compact нет (Status,
    Severity, Case Kind …), — из прежнего кейса Dashboard old. keep_ref=False — source_ref всегда заново из work/ac.json."""
    q = build_qase.to_qase_case(c, root.get('work_item'), root.get('platform'))
    q['case_key'] = c['key']
    q['source_ref'] = build_qase.source_ref(c, ac_items)
    q['open_questions'] = c.get('open_questions', [])
    if build_qase.case_suite(c):
        q['suite'] = build_qase.case_suite(c)
    if old:
        for f in KEEP_FROM_DASHBOARD:
            if f in old:
                q[f] = old[f]
        q['custom_fields'] = merge_custom_fields(q.get('custom_fields'), old.get('custom_fields'))
        if old.get('type') and c.get('level') == to_compact(old, {}, root).get('level'):
            q['type'] = old['type']  # уровень не менялся — Qase type, выбранный QA в Dashboard, остаётся
        if keep_ref and old.get('source_ref') and set(ac_ids(old['source_ref'])) == set(c.get('ac') or []):
            q['source_ref'] = old['source_ref']  # те же AC — строка ссылок (с номерами строк) не переписывается
    return q


def lossy_fields(d, base, root, ac_items):
    """Поля, которые не переживают круг Dashboard → compact → Dashboard (ручные правки, которые генератор не умеет хранить)."""
    back = to_draft(to_compact(d, base, root), root, ac_items, d)
    return sorted(k for k in set(d) | set(back) if k not in ('case_key', 'ai_review', 'reviewer_notes')
                  and json.dumps(d.get(k), sort_keys=True, ensure_ascii=False) != json.dumps(back.get(k), sort_keys=True, ensure_ascii=False))


def requirement_text(ac_doc):
    src = ac_doc.get('source')
    p = ROOT / src if src else None
    if p and p.exists():
        return p.read_text(encoding='utf-8')
    return ' '.join(x.get('quote', '') for x in ac_doc.get('items', []))


def run_lint(compact, ac_doc, only):
    req = requirement_text(ac_doc)
    errs, warns, _ = lint_cases.lint(compact, ac_doc, req, only)
    plan = PATHS['compact'].parent / 'test_plan.md'
    s_errs, s_warns = suite_problems([c for c in compact.get('cases') or [] if isinstance(c, dict)], compact.get('platform'),
                                     plan.read_text(encoding='utf-8') if plan.exists() else None)
    return errs + s_errs, warns + s_warns


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    data = json.loads(sys.stdin.read() or '{}')
    ac_doc = load(PATHS['ac'], default={'items': []})
    ac_items = {a['id']: a for a in ac_doc.get('items', []) if isinstance(a, dict) and a.get('id')}
    if cmd == 'to_compact':
        root = data.get('compact') or {}
        by_key = {c.get('key'): c for c in root.get('cases') or [] if isinstance(c, dict)}
        out, lossy = [], {}
        for d in data.get('cases') or []:
            base = by_key.get(d.get('case_key'), {})
            out.append(to_compact(d, base, root))
            bad = lossy_fields(d, base, root, ac_items)
            if bad:
                lossy[d.get('case_key')] = bad
        print(json.dumps({'cases': out, 'lossy': lossy}, ensure_ascii=False))
    elif cmd == 'to_draft':
        root = data.get('compact') or {}
        by_key = {c.get('key'): c for c in root.get('cases') or [] if isinstance(c, dict)}
        old = data.get('old') or {}
        print(json.dumps({'cases': {k: to_draft(by_key[k], root, ac_items, old.get(k)) for k in data.get('keys') or [] if k in by_key}}, ensure_ascii=False))
    elif cmd == 'lint':
        only = set(data.get('only') or []) or None
        b_errs, _ = run_lint(data.get('base') or {}, ac_doc, only)
        c_errs, c_warns = run_lint(data.get('cand') or {}, ac_doc, only)
        print(json.dumps({'new_errors': [e for e in c_errs if e not in set(b_errs)], 'errors': c_errs, 'warnings': c_warns}, ensure_ascii=False))
    else:
        raise SystemExit('usage: ba_update.py to_compact|to_draft|lint < input.json')


if __name__ == '__main__':
    main()
