#!/usr/bin/env python3
"""Детерминированные проверки компактных кейсов (без LLM). Заменяет механическую часть ревью.

  python3 scripts/lint_cases.py [--only KEY1,KEY2]   → work/lint.md, exit 1 при ERROR

Проверяет:
  ERROR  структура, обязательные поля, enum'ы, шаги, ≥1 проверяемый expected result;
  ERROR  AC: id существует, цитата AC дословно есть в требовании (защита от выдуманных требований),
         у каждого кейса ≥1 AC, у каждого AC ≥1 кейс или явная пометка uncovered_reason;
  ERROR  источники: реестр BLOCKED; недоступный документ (SOURCE_UNAVAILABLE с blocks) без записи
         uncovered с причиной SOURCE_UNAVAILABLE:<ID>; такой AC всё же покрыт кейсом;
  ERROR  язык до approval — русский (английские строки в preconditions/шагах);
  ERROR  реестр расхождений work/discrepancies.json: id/summary/kind/severity, conflict — ≥2 источника с quote,
         kind источника, ref/label, цитата User Story дословно есть в требовании (WARN: нет файла, status,
         неизвестные AC/кейсы);
  ERROR  layer из layer_forbidden (unit — слой DEV); нет work_item; у кейса нет тега фичи/области;
  WARN   описание 2–5 предложений и маркер «Ожидаемый результат»; размытые формулировки;
         неконкретные preconditions; возможные дубли; неподтверждённый layer;
         title: префикс «<Фича>: », длина, детали реализации; priority ≠ priority уровня (level_rules).
Семантику (бизнес-логика, полнота негативных/граничных сценариев) проверяет Reviewer.
"""
import argparse
import difflib
import re
import sys
from pathlib import Path
from _common import ROOT, PATHS, CONFIG, load, rel, sentences, english_lines, norm
import source_links

E = CONFIG['enums']
L = CONFIG['limits']
T = CONFIG['title_rules']
REQUIRED = ('key', 'title', 'description', 'priority', 'level', 'layer', 'tags', 'ac', 'steps')  # preconditions/postconditions — необязательные


def has_phrase(text, phrases):
    low = ' ' + norm(text) + ' '
    return [p for p in phrases if re.search(r'(?<![а-яa-z])' + re.escape(p.lower()) + r'(?![а-яa-z])', low)]


def lint_sources(registry, ac_doc, coverage):
    """Недоступные документы: генерация только по решению QA, зависящие AC — в uncovered, не в кейсах."""
    errs = []
    if not registry:
        return ['Источники: нет work/source_registry.json — запусти prepare.py с реестром (source_links.py)']
    verdict, problems, partial = source_links.gate(registry)
    errs += [f'Источники: {p}' for p in problems]
    unc = (ac_doc or {}).get('uncovered', [])
    for s in partial:
        tag = f'SOURCE_UNAVAILABLE:{s["id"]}'
        if not any(tag in str(u.get('reason', '')) for u in unc):
            errs.append(f'{s["id"]}: документ недоступен (зависят {", ".join(s["blocks"])}) — '
                        f'в ac.json.uncovered нет причины «{tag}»')
    for u in unc:
        if 'SOURCE_UNAVAILABLE' in str(u.get('reason', '')) and coverage.get(u.get('id')):
            errs.append(f'{u.get("id")}: зависит от недоступного источника, но покрыт кейсами {", ".join(coverage[u["id"]])}')
    return errs


def lint_discrepancies(doc, ac_doc, req_text, case_keys):
    """Реестр расхождений work/discrepancies.json: структура, обе стороны конфликта, дословность цитат User Story."""
    errs, warns = [], []
    if doc is None:
        return [], ['Расхождения: нет work/discrepancies.json — Generator создаёт его всегда (пустой items, если расхождений нет)']
    items = doc.get('items') if isinstance(doc, dict) else None
    if not isinstance(items, list):
        return ['Расхождения: discrepancies.json должен быть объектом с массивом items'], []
    R = CONFIG['discrepancy_rules']
    ac_ids = {a.get('id') for a in (ac_doc or {}).get('items', [])} | {u.get('id') for u in (ac_doc or {}).get('uncovered', [])}
    req_norm, seen = norm(req_text), set()
    for n, d in enumerate(items, 1):
        if not isinstance(d, dict):
            errs.append(f'Расхождение #{n}: запись должна быть объектом')
            continue
        did = str(d.get('id') or '').strip() or f'#{n}'
        if did.startswith('#'):
            errs.append(f'Расхождение {did}: нет id')
        elif did in seen:
            errs.append(f'Расхождение {did}: дублирующийся id')
        seen.add(did)
        if not str(d.get('summary') or '').strip():
            errs.append(f'Расхождение {did}: нет summary')
        kind = d.get('kind')
        if kind not in R['kind']:
            errs.append(f'Расхождение {did}: kind={kind!r} ∉ {R["kind"]}')
        if d.get('severity') not in R['severity']:
            errs.append(f'Расхождение {did}: severity={d.get("severity")!r} ∉ {R["severity"]}')
        if d.get('status') not in R['status']:
            warns.append(f'Расхождение {did}: status={d.get("status")!r} ∉ {R["status"]}')
        sources = d.get('sources') or []
        if not isinstance(sources, list):
            errs.append(f'Расхождение {did}: sources должен быть списком')
            sources = []
        quoted = [s for s in sources if isinstance(s, dict) and str(s.get('quote') or '').strip()]
        if kind == 'conflict' and len(quoted) < 2:
            errs.append(f'Расхождение {did}: conflict требует ≥2 источников с точной цитатой (quote) — сейчас {len(quoted)}')
        if kind in ('missing', 'clarification') and not sources:
            warns.append(f'Расхождение {did}: нет sources — укажи, где поведение не описано')
        for j, s in enumerate(sources, 1):
            if not isinstance(s, dict):
                errs.append(f'Расхождение {did}: источник {j} должен быть объектом')
                continue
            if s.get('kind') not in R['source_kind']:
                errs.append(f'Расхождение {did}: источник {j} kind={s.get("kind")!r} ∉ {R["source_kind"]}')
            if not (s.get('ref') or s.get('label')):
                errs.append(f'Расхождение {did}: источник {j} без ref/label — нельзя проверить')
            q = norm(s.get('quote'))
            if s.get('kind') == 'story' and q and req_norm.strip() and q not in req_norm:
                errs.append(f'Расхождение {did}: цитата User Story не найдена дословно в требовании: "{str(s.get("quote"))[:80]}"')
        for r in d.get('requirements') or []:
            rid = r.get('id') if isinstance(r, dict) else r
            if ac_ids and rid not in ac_ids:
                warns.append(f'Расхождение {did}: требование {rid} нет в ac.json')
        for k in d.get('cases') or []:
            kk = k.get('key') if isinstance(k, dict) else k
            if kk not in case_keys:
                warns.append(f'Расхождение {did}: кейс {kk} не найден')
    return errs, warns


def lint(compact, ac_doc, req_text, only=None):
    errs, warns = [], []
    cases = compact.get('cases')
    if not isinstance(cases, list) or not cases:
        return ['Файл: нет cases'], [], {}
    if not compact.get('suite_path'):
        errs.append('Файл: нет suite_path')
    if not re.fullmatch(r'\d+', str(compact.get('work_item') or '')):
        errs.append('Файл: нет work_item (ID User Story/Feature, только цифры) — нужен для обязательного тега')
    system = {r['tag'].lower() for r in CONFIG['level_rules'].values()} | {v.lower() for v in CONFIG['layer_tags'].values()}
    ac_items = {a.get('id'): a for a in (ac_doc or {}).get('items', [])}
    req_norm = norm(req_text)
    for aid, a in ac_items.items():
        q = norm(a.get('quote'))
        if not q:
            errs.append(f'{aid}: нет quote')
        elif q not in req_norm:
            errs.append(f'{aid}: цитата не найдена дословно в требовании → возможное выдуманное требование: "{a.get("quote")[:80]}"')
    keys = {}
    coverage = {aid: [] for aid in ac_items}
    for i, c in enumerate(cases, 1):
        k = c.get('key') or f'#{i}'
        if k in keys:
            errs.append(f'{k}: дублирующийся key')
        keys[k] = c
        for aid in c.get('ac') or []:
            if aid in coverage:
                coverage[aid].append(k)
        if only and k not in only:
            continue
        for f in REQUIRED:
            v = c.get(f)
            if v in (None, '', []):
                errs.append(f'{k}: пустое поле {f}')
        if c.get('priority') not in E['priority']:
            errs.append(f'{k}: priority={c.get("priority")!r} ∉ {E["priority"]}')
        lvl = c.get('level')
        if lvl not in E['level']:
            errs.append(f'{k}: level={lvl!r} ∉ {E["level"]} (Smoke / Critical Path / Extended)')
        else:
            want = CONFIG['level_rules'][lvl]['priority']
            if c.get('priority') != want:
                warns.append(f'{k}: level={lvl!r} → по умолчанию priority={want!r}; отклонение обоснуй риском в test_plan.md')
        if 'type' in c:
            warns.append(f'{k}: поле type не нужно — Qase type выводится из level в build_qase.py')
        own = [x for x in c.get('tags') or [] if str(x).lower() not in system and not re.fullmatch(r'\d+', str(x))]
        areas = {a.lower() for a in CONFIG.get('area_tags', [])}
        if c.get('work_item') is not None and not re.fullmatch(r'\d+', str(c.get('work_item'))):
            errs.append(f'{k}: work_item кейса должен быть ID (только цифры)')
        for x in c.get('tags') or []:
            xl = str(x).lower()
            if xl in system or xl in {t.lower() for t in E['type']}:
                errs.append(f'{k}: тег {x!r} дублирует системный (уровень/слой/Qase type) — Python ставит его сам')
            elif re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', str(x)) and not re.fullmatch(r'\d+', str(x)):
                errs.append(f'{k}: тег {x!r} — свободный slug; нужен тег фичи (точное название из источника) или области {CONFIG.get("area_tags")}')
        if not [x for x in own if str(x).lower() not in areas]:
            errs.append(f'{k}: нет тега фичи — уровень, слой и ID задачи Python ставит сам; нужен тег фичи = точное название фичи из источника (одно на все кейсы истории)')
        lay = c.get('layer')
        if lay in E['layer_forbidden']:
            errs.append(f'{k}: layer={lay!r} — слой DEV, ручные кейсы QA его не используют')
        elif lay in E['layer_unconfirmed']:
            warns.append(f'{k}: layer={lay!r} не подтверждён в Qase — согласовать перед импортом')
        elif lay not in E['layer_confirmed']:
            errs.append(f'{k}: layer={lay!r} неизвестен')
        t = str(c.get('title') or '')
        if t and not re.match(T['feature_prefix_regex'], t):
            warns.append(f'{k}: title — нет префикса «<Фича>: <сценарий>»')
        if len(t) > T['max_length']:
            warns.append(f'{k}: title — {len(t)} симв. (> {T["max_length"]}): детали результата перенеси в description/шаги')
        for p in [p for p in T['implementation_patterns'] if p in t.lower()]:
            warns.append(f'{k}: title — деталь реализации («{p}»): опиши поведение бизнес-языком')
        for aid in c.get('ac') or []:
            if aid not in ac_items:
                errs.append(f'{k}: ссылка на несуществующий {aid}')
        steps = c.get('steps') or []
        if not isinstance(steps, list):
            errs.append(f'{k}: steps не список')
            steps = []
        for j, s in enumerate(steps, 1):
            if not (isinstance(s, list) and len(s) == 3):
                errs.append(f'{k}: шаг {j} должен быть [action, data, expected_result]')
                continue
            if not str(s[0]).strip():
                errs.append(f'{k}: шаг {j} без action')
            for phrase in has_phrase(s[2], CONFIG['vague_phrases']):
                warns.append(f'{k}: шаг {j} — размытый expected result («{phrase}»)')
        if steps and not any(isinstance(s, list) and len(s) == 3 and str(s[2]).strip() for s in steps):
            errs.append(f'{k}: нет ни одного expected result')
        d = c.get('description') or ''
        n = len(sentences(d))
        if d and not L['description_sentences_min'] <= n <= L['description_sentences_max']:
            warns.append(f'{k}: description — {n} предл. (норма {L["description_sentences_min"]}–{L["description_sentences_max"]})')
        if d and CONFIG['description_expected_marker'].lower() not in d.lower():
            warns.append(f'{k}: в description нет «{CONFIG["description_expected_marker"]}: …»')
        texts = [('title', c.get('title')), ('description', d), ('preconditions', c.get('preconditions')), ('postconditions', c.get('postconditions'))]
        texts += [(f'шаг {j}', ' / '.join(map(str, s))) for j, s in enumerate(steps, 1) if isinstance(s, list)]
        for name, t in texts:
            for line in english_lines(t, min_words=4):
                errs.append(f'{k}: {name} — строка на английском до approval: "{line[:70]}"')
        for phrase in has_phrase(c.get('preconditions'), CONFIG['vague_precondition_phrases']):
            warns.append(f'{k}: preconditions — неконкретно («{phrase}»): укажи, как именно подготовить состояние')
    # дубли
    items = list(keys.items())
    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            (ka, ca), (kb, cb) = items[a], items[b]
            if only and ka not in only and kb not in only:
                continue
            rt = difflib.SequenceMatcher(None, norm(ca.get('title')), norm(cb.get('title'))).ratio()
            sa = norm(' '.join(' '.join(map(str, s)) for s in ca.get('steps') or []))
            sb = norm(' '.join(' '.join(map(str, s)) for s in cb.get('steps') or []))
            rs = difflib.SequenceMatcher(None, sa, sb).ratio()
            if rt >= L['duplicate_title_ratio'] and rs >= L['duplicate_steps_ratio']:
                warns.append(f'{ka} ~ {kb}: возможный дубль (title {rt:.2f}, steps {rs:.2f})')
    uncovered = {aid for aid, ks in coverage.items() if not ks}
    declared = {u.get('id') for u in (ac_doc or {}).get('uncovered', [])}
    for aid in sorted(declared - uncovered):
        warns.append(f'{aid}: указан в uncovered, но на него ссылается кейс — убери из uncovered или из ac кейса')
    for aid in sorted(uncovered - declared):
        errs.append(f'{aid}: не покрыт ни одним кейсом и не указан в ac.json → uncovered[] с причиной')
    return errs, warns, coverage


def report(errs, warns, coverage, ac_doc, n_cases):
    out = [f'# Lint: {n_cases} кейсов, ERROR {len(errs)}, WARN {len(warns)}', '']
    if errs:
        out += ['## ERROR'] + [f'- {e}' for e in errs] + ['']
    if warns:
        out += ['## WARN'] + [f'- {w}' for w in warns] + ['']
    out += ['## Покрытие AC', '| AC | Кейсы |', '|---|---|']
    for aid, ks in coverage.items():
        out.append(f'| {aid} | {", ".join(ks) or "—"} |')
    for u in (ac_doc or {}).get('uncovered', []):
        out.append(f'| {u.get("id")} | не покрыт: {u.get("reason", "")} |')
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--compact', default=str(PATHS['compact']))
    ap.add_argument('--ac', default=str(PATHS['ac']))
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    compact = load(a.compact)
    ac_doc = load(a.ac, default={'items': []})
    src = ac_doc.get('source')
    req = (ROOT / src).read_text(encoding='utf-8') if src and (ROOT / src).exists() else ''
    if not req:
        print('WARN: в ac.json нет source или файл не найден — проверка цитат AC пропущена')
    only = set(x for x in a.only.split(',') if x) or None
    errs, warns, cov = lint(compact, ac_doc, req or ' '.join(x.get('quote', '') for x in ac_doc.get('items', [])), only)
    errs += lint_sources(load(PATHS['sources'], default={}), ac_doc, cov)
    case_keys = {c.get('key') for c in compact.get('cases') or [] if isinstance(c, dict)}
    disc = load(PATHS['discrepancies']) if PATHS['discrepancies'].exists() else None
    d_errs, d_warns = lint_discrepancies(disc, ac_doc, req, case_keys)
    errs += d_errs
    warns += d_warns
    PATHS['lint'].parent.mkdir(parents=True, exist_ok=True)
    PATHS['lint'].write_text(report(errs, warns, cov, ac_doc, len(compact.get('cases') or [])), encoding='utf-8')
    print(f'{rel(PATHS["lint"])}: ERROR {len(errs)}, WARN {len(warns)}')
    for e in errs[:15]:
        print(' -', e)
    sys.exit(1 if errs else 0)
