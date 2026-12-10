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
  ERROR  реестр Requirements Review work/discrepancies.json (схема v2): id/type/question/severity/status/owner_roles,
         закрытый статус без decision, discrepancy — ≥2 источника с quote/visual_description, источник без reference,
         цитата User Story/AC не найдена дословно (WARN: нет файла, запись v1, тип источника, неизвестные AC/кейсы,
         качество открытого вопроса — title, вопрос к BA фразой, не вопрос организации тестирования, values из цитаты);
  ERROR  layer из layer_forbidden (unit — слой DEV); нет work_item; у кейса нет тега фичи/области;
  WARN   описание 2–5 предложений и маркер «Ожидаемый результат»; размытые формулировки;
         неконкретные preconditions; возможные дубли; неподтверждённый layer;
         title: префикс «<Фича>: », длина, детали реализации; priority ≠ priority уровня (level_rules).
  ERROR  сьюты (suite_rules): suite — массив; пустой сегмент; > max_depth уровней под фичей; кириллица, нумерация,
         папки Positive/Negative/Smoke/Regression; дубли узлов на одном уровне; нет «Suite Structure Rationale» в test_plan.md;
  WARN   сьют с одним кейсом; лишний уровень Area; порядок Area; Web/Mobile не по platform.
Семантику (бизнес-логика, полнота негативных/граничных сценариев) проверяет Reviewer.
"""
import argparse
import difflib
import re
import sys
from pathlib import Path
from _common import ROOT, PATHS, CONFIG, load, rel, sentences, english_lines, norm, suite_problems
import redundancy
import source_links
import requirements_review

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


def review_run_warnings(doc, case_keys):
    """Test cases exist, but no Requirements Review run was merged (no `analysis` block in discrepancies.json).
    WARN, not ERROR: older workspaces predate the block. An empty items list after a real run is fine."""
    if not case_keys or doc is None:  # missing file is reported by lint_discrepancies
        return []
    if isinstance(doc, dict) and isinstance(doc.get('analysis'), dict) and doc['analysis']:
        return []
    return ['Requirements Review: кейсы есть, но прогон Requirements Review не выполнялся (в discrepancies.json нет блока analysis) — '
            'запусти requirements_review.py с файлом прогона; open_questions кейсов не заменяют анализ требований']


def lint_discrepancies(doc, ac_doc, req_text, case_keys):
    """Реестр Requirements Review work/discrepancies.json (схема v2): структура, решения закрытых вопросов,
    обе стороны расхождения, дословность цитат User Story/AC. Записи схемы v1 (kind/summary) — WARN."""
    errs, warns = [], []
    if doc is None:
        return [], ['Расхождения: нет work/discrepancies.json — запусти scripts/requirements_review.py (пустой items, если вопросов нет)']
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
        did = str(d.get('id') or '').strip()
        if not did:
            errs.append(f'Расхождение #{n}: нет id')
            did = f'#{n}'
        elif did in seen:
            errs.append(f'Расхождение {did}: дублирующийся id')
        seen.add(did)
        if 'question' not in d and ('kind' in d or 'summary' in d):
            warns.append(f'Расхождение {did}: запись схемы v1 (kind/summary) — перенеси в v2 через requirements_review.py; '
                         f'в Dashboard её нельзя сохранить без type/question')
            continue
        if d.get('type') not in R['type']:
            errs.append(f'Расхождение {did}: type={d.get("type")!r} ∉ {R["type"]}')
        if not str(d.get('question') or '').strip():
            errs.append(f'Расхождение {did}: нет question')
        if d.get('severity') not in R['severity']:
            errs.append(f'Расхождение {did}: severity={d.get("severity")!r} ∉ {R["severity"]}')
        st = d.get('status', 'new')
        if st not in R['status']:
            errs.append(f'Расхождение {did}: status={st!r} ∉ {R["status"]}')
        elif st in R['closed_status_requires_decision'] and not str(d.get('decision') or '').strip():
            errs.append(f'Расхождение {did}: status={st} без decision — закрытие требует решения человека')
        owners = d.get('owner_roles', [])
        if not isinstance(owners, list) or any(o not in R['owner_roles'] for o in owners):
            errs.append(f'Расхождение {did}: owner_roles={owners!r} ∉ {R["owner_roles"]}')
        sources = d.get('sources', [])
        if not isinstance(sources, list):
            errs.append(f'Расхождение {did}: sources должен быть списком')
            sources = []
        evidenced = 0
        for j, src in enumerate(sources, 1):
            if not isinstance(src, dict):
                errs.append(f'Расхождение {did}: источник {j} должен быть объектом')
                continue
            stype = src.get('type') or src.get('kind')
            if stype not in R['source_type']:
                warns.append(f'Расхождение {did}: источник {j} type={stype!r} ∉ {R["source_type"]}')
            if not (src.get('reference') or src.get('url') or src.get('title') or src.get('source_id')):
                errs.append(f'Расхождение {did}: источник {j} без reference/url/title — нельзя проверить')
            quote = str(src.get('quote') or '').strip()
            if quote or str(src.get('visual_description') or '').strip():
                evidenced += 1
            if stype in R['story_source_types'] and quote and req_norm.strip() and norm(quote) not in req_norm:
                errs.append(f'Расхождение {did}: цитата User Story/AC не найдена дословно в требовании: "{quote[:80]}"')
        if d.get('type') == 'discrepancy' and evidenced < 2:
            errs.append(f'Расхождение {did}: discrepancy требует ≥2 источников с quote или visual_description — сейчас {evidenced}')
        if st not in R['closed_status_requires_decision']:
            # Качество открытого вопроса (QA_AGENT_RULES.md → «Requirements Review quality»): для старых записей — WARN;
            # новые прогоны с такими проблемами отклоняет requirements_review.py.
            warns += [f'Расхождение {did}: {p}' for p in requirements_review.quality_problems(d) if not p.startswith('discrepancy needs')]
        for r in d.get('affected_requirements') or []:
            if ac_ids and r not in ac_ids:
                warns.append(f'Расхождение {did}: требование {r} нет в ac.json')
        for k in d.get('affected_test_cases') or []:
            if k not in case_keys:
                warns.append(f'Расхождение {did}: кейс {k} не найден')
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
    root_platform = compact.get('platform')  # Platform фичи; кейс может переопределить
    platform_slugs = {o.get('slug') for o in (CONFIG.get('review_fields') or {}).get('platform', [])}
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
        plat = c.get('platform') or root_platform
        if not plat:
            errs.append(f'{k}: нет platform — укажи platform фичи в корне (all-web-mobile / web / mobile) или у кейса')
        elif plat not in platform_slugs:
            errs.append(f'{k}: platform={plat!r} ∉ {sorted(platform_slugs)}')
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
        if not isinstance(d, str):
            d = ''
        n = len(sentences(d))
        if d and not L['description_sentences_min'] <= n <= L['description_sentences_max']:
            warns.append(f'{k}: description — {n} предл. (норма {L["description_sentences_min"]}–{L["description_sentences_max"]})')
        if d and CONFIG['description_expected_marker'].lower() not in d.lower():
            warns.append(f'{k}: в description нет «{CONFIG["description_expected_marker"]}: …»')
        elif d and not re.search(r'(^|\n)[ \t]*' + re.escape(CONFIG['description_expected_marker']), d, re.I):
            warns.append(f'{k}: в description «{CONFIG["description_expected_marker"]}» должен начинаться с новой строки')
        texts = [('title', c.get('title')), ('description', c.get('description')), ('preconditions', c.get('preconditions')), ('postconditions', c.get('postconditions'))]
        texts += [(f'шаг {j}', ' / '.join(map(str, s))) for j, s in enumerate(steps, 1) if isinstance(s, list)]
        for name, t in texts:
            if t is not None and not isinstance(t, str):
                errs.append(f'{k}: {name} должно быть строкой, получено {type(t).__name__}')
                continue
            for line in english_lines(t, min_words=4):
                errs.append(f'{k}: {name} — строка на английском до approval: "{line[:70]}"')
        pre = c.get('preconditions')
        for phrase in has_phrase(pre if isinstance(pre, str) else '', CONFIG['vague_precondition_phrases']):
            warns.append(f'{k}: preconditions — неконкретно («{phrase}»): укажи, как именно подготовить состояние')
    # дубли
    items = list(keys.items())
    dup_pairs = set()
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
                dup_pairs.add((ka, kb))
    # избыточность: варианты одного правила отдельными кейсами (QA_AGENT_RULES «Parameterize, do not multiply») — сигнал, не ошибка
    entries = [{'ref': k, 'suite': c.get('suite') if isinstance(c.get('suite'), list) else [], 'ac': c.get('ac') if isinstance(c.get('ac'), list) else [],
                'title': c.get('title') if isinstance(c.get('title'), str) else '', 'platform': c.get('platform')} for k, c in items]
    pairs = [p for p in redundancy.candidates(entries, compact.get('platform'))
             if (p[0], p[1]) not in dup_pairs and (not only or p[0] in only or p[1] in only)]
    grp = redundancy.groups(pairs, [k for k, _ in items])
    for refs, sigs in grp[:redundancy.R['max_listed']]:
        warns.append(f'{" ~ ".join(refs)}: возможная избыточность — {"; ".join(sigs[:2])}{" …" if len(sigs) > 2 else ""}; '
                     'если это варианты одного правила, объедините в один кейс с наборами данных')
    if len(grp) > redundancy.R['max_listed']:
        warns.append(f'возможная избыточность: ещё {len(grp) - redundancy.R["max_listed"]} групп не показано')
    if not only:
        ratio_warn = redundancy.cases_per_ac(len(items), sum(1 for ks in coverage.values() if ks))
        if ratio_warn:
            warns.append('Набор: ' + ratio_warn)
    uncovered = {aid for aid, ks in coverage.items() if not ks}
    declared = {u.get('id') for u in (ac_doc or {}).get('uncovered', [])}
    for aid in sorted(declared - uncovered):
        warns.append(f'{aid}: указан в uncovered, но на него ссылается кейс — убери из uncovered или из ac кейса')
    for aid in sorted(uncovered - declared):
        errs.append(f'{aid}: не покрыт ни одним кейсом и не указан в ac.json → uncovered[] с причиной')
    return errs, warns, coverage


def generation_plan_problems(compact, compact_path):
    """Набор, собранный драйвером порций (scripts/batch_gen.py): каждый пункт утверждённого плана ↔ ровно один кейс (ключ, suite,
    AC ⊇ пункта), нет кейсов вне плана (кроме добавленных BA Update и удалённых QA). Старые наборы без генерации — не проверяются."""
    import generation as gen
    m = gen.load_manifest()
    plan = gen.opt(gen.PLAN)
    if not m or not plan:
        return []
    assembling = compact_path.resolve() != PATHS['compact'].resolve()  # временный файл сборки
    a = m.get('assembly') or {}
    if not assembling and not a.get('driver_sha256'):
        return []  # набор не создан драйвером (новая генерация ещё не собрана) — его не сверяем с новым планом
    if not assembling and a.get('plan_sha256') != gen.plan_sha(plan):
        return ['План: набор собран по прежней версии плана — подтвердите новый план и выполните batch_gen.py run']
    cases = [c for c in compact.get('cases') or [] if isinstance(c, dict)]
    return ['План: ' + e for e in gen.plan_case_problems(plan, cases, gen.ba_created_keys(), gen.removed_keys())]


def report(errs, warns, n_cases):
    out = [f'# Lint: {n_cases} кейсов, ERROR {len(errs)}, WARN {len(warns)}', '']
    if errs:
        out += ['## ERROR'] + [f'- {e}' for e in errs] + ['']
    if warns:
        out += ['## WARN'] + [f'- {w}' for w in warns] + ['']
    return '\n'.join(out) + '\n'

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--compact', default=str(PATHS['compact']))
    ap.add_argument('--ac', default=str(PATHS['ac']))
    ap.add_argument('--only', default='')
    # --check: не перезаписывать work/lint.md (Dashboard проверяет текущее состояние, отчёт QA не трогает);
    # --json: одна строка JSON {"cases", "errors", "warnings"} вместо текстового вывода.
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    compact = load(a.compact)
    ac_doc = load(a.ac, default={'items': []})
    src = ac_doc.get('source')
    req = (ROOT / src).read_text(encoding='utf-8') if src and (ROOT / src).exists() else ''
    if not req and not a.json:
        print('WARN: в ac.json нет source или файл не найден — проверка цитат AC пропущена')
    only = set(x for x in a.only.split(',') if x) or None
    errs, warns, cov = lint(compact, ac_doc, req or ' '.join(x.get('quote', '') for x in ac_doc.get('items', [])), only)
    errs += lint_sources(load(PATHS['sources'], default={}), ac_doc, cov)
    case_keys = {c.get('key') for c in compact.get('cases') or [] if isinstance(c, dict)}
    plan = PATHS['compact'].parent / 'test_plan.md'
    s_errs, s_warns = suite_problems([c for c in compact.get('cases') or [] if isinstance(c, dict)], compact.get('platform'),
                                     plan.read_text(encoding='utf-8') if plan.exists() else None)
    errs += s_errs + generation_plan_problems(compact, Path(a.compact))
    warns += s_warns + ([] if plan.exists() else [f'{rel(plan)} не найден — Test Case Plan с разделом «Suite Structure Rationale» обязателен'])
    disc = load(PATHS['discrepancies']) if PATHS['discrepancies'].exists() else None
    d_errs, d_warns = lint_discrepancies(disc, ac_doc, req, case_keys)
    errs += d_errs
    warns += d_warns + review_run_warnings(disc, case_keys)
    if not a.check:
        PATHS['lint'].parent.mkdir(parents=True, exist_ok=True)
        PATHS['lint'].write_text(report(errs, warns, len(compact.get('cases') or [])), encoding='utf-8')
    if a.json:
        import json
        print(json.dumps({'cases': len(compact.get('cases') or []), 'errors': errs, 'warnings': warns}, ensure_ascii=False))
    else:
        print(f'{rel(PATHS["lint"])}: ERROR {len(errs)}, WARN {len(warns)}')
        for e in errs[:15]:
            print(' -', e)
    sys.exit(1 if errs else 0)
