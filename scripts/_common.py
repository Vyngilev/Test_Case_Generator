"""Общие утилиты для скриптов QA-агента. Без внешних зависимостей."""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# В git worktree jobs/, output/, knowledge/, requirements/<TASK>/ — ссылки на основной checkout (одно место данных).
from shared_data import ensure as _ensure_shared, to_rel as _to_rel  # noqa: E402
_ensure_shared(ROOT)
CONFIG =json.loads((ROOT / 'qa_config.json').read_text(encoding='utf-8'))


def _job_from_args():
    """Global --job option for every deterministic script, without duplicating argparse wiring.

    The option is removed before the script's own argparse runs. QA_JOB provides the same selection
    for subprocesses and agent sessions. Missing job keeps the legacy work/ + output/ layout.
    """
    job = os.environ.get('QA_JOB', '').strip()
    if '--job' in sys.argv:
        i = sys.argv.index('--job')
        if i + 1 >= len(sys.argv):
            raise SystemExit('--job requires an ID')
        job = sys.argv[i + 1].strip()
        del sys.argv[i:i + 2]
    if job and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}', job):
        raise SystemExit('Invalid --job ID: use letters, numbers, dot, underscore or dash')
    return job


JOB = _job_from_args()
JOB_ROOT = ROOT / 'jobs' / JOB if JOB else ROOT


def _warn_dashboard_job():
    """CLI без --job работает с legacy work/ + output/. Если в Dashboard выбрана другая фича — предупредить:
    молча переключать каталог нельзя (скрипт, запущенный «как раньше», не должен писать в чужую фичу)."""
    if JOB:
        return
    try:
        active = json.loads((ROOT / 'jobs' / 'active.json').read_text(encoding='utf-8')).get('job', 'legacy')
    except (OSError, ValueError, AttributeError):
        return
    if active and active != 'legacy' and (ROOT / 'jobs' / str(active)).is_dir():
        print(f'WARNING: в Dashboard выбрана фича {active}, а скрипт работает с legacy work/ + output/. '
              f'Для этой фичи запусти с --job {active} (или QA_JOB={active}).', file=sys.stderr)


_warn_dashboard_job()


def _job_path(value):
    p = Path(value)
    # Only mutable package data is isolated. Shared config/examples/requirements remain at repository root.
    return JOB_ROOT / p if p.parts and p.parts[0] in ('work', 'output') else ROOT / p


PATHS = {k: _job_path(v) for k, v in CONFIG['paths'].items()}

_CYR = re.compile(r'[А-Яа-яЁё]')
_LAT = re.compile(r'[A-Za-z]')
_ABBR = re.compile(r'\b(т\.\s?е|т\.\s?к|т\.\s?д|т\.\s?п|напр|см|e\.g|i\.e|etc|vs|No|№)\.', re.I)


def load(path, default=None):
    path = Path(path)
    if not path.exists():
        if default is not None:
            return default
        raise SystemExit(f'Нет файла: {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}')
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value, compact=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        text = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    else:
        text = json.dumps(value, ensure_ascii=False, indent=2)
    # Уникальный временный файл: параллельные записи одного файла (Dashboard и CLI) не смешивают содержимое.
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text + '\n')
        os.replace(tmp, path)
    except BaseException:
        try: os.unlink(tmp)
        except OSError: pass
        raise


def rel(path):
    return _to_rel(path, ROOT)


def sentences(text):
    """Грубый подсчёт предложений с учётом частых сокращений. Человек — финальный арбитр."""
    text = (text or '').strip()
    if not text:
        return []
    masked = _ABBR.sub(lambda m: m.group(0).replace('.', '\u2024'), text)
    masked = re.sub(r'(\d)\.(\d)', '\\1\u2024\\2', masked)
    parts = re.split(r'(?<=[.!?])\s+|\n+', masked)
    return [p for p in parts if re.search(r'\w', p)]


def english_lines(text, min_words=3):
    """Строки, в которых есть латиница и нет кириллицы (и они длиннее min_words слов)."""
    out = []
    for line in (text or '').splitlines():
        s = line.strip()
        if not s or _CYR.search(s) or not _LAT.search(s):
            continue
        if len(re.findall(r'[A-Za-z]{2,}', s)) >= min_words:
            out.append(s)
    return out


def norm(text):
    return re.sub(r'\s+', ' ', (text or '').replace('**', '').replace('`', '')).strip().lower()


REQUIRED_CUSTOM_FIELDS = CONFIG['qase_defaults'].get('custom_fields') or []


def with_required_custom_fields(fields):
    """Кастомные поля кейса + обязательные из qa_config.json (Case Kind, по умолчанию Checklist).

    Если у кейса уже есть обязательное поле с допустимым значением (выбор QA в Dashboard, например
    Case Kind = Test case) — оно сохраняется; отсутствующее или недопустимое — заменяется значением
    по умолчанию. Прочие поля кейса сохраняются.
    """
    import copy
    have = {f.get('id'): f for f in (fields or []) if isinstance(f, dict)}
    out = []
    for f in REQUIRED_CUSTOM_FIELDS:
        got = have.get(f['id'])
        if got is not None and _custom_value_allowed(f, got.get('value')):
            out.append(copy.deepcopy({**f, 'value': got.get('value')}))
        else:
            out.append(copy.deepcopy(f))
    req_ids = {f['id'] for f in REQUIRED_CUSTOM_FIELDS}
    return out + [f for f in (fields or []) if isinstance(f, dict) and f.get('id') not in req_ids]


# Кастомное поле Qase → ключ списка допустимых значений в review_fields (выбор QA в Dashboard).
CUSTOM_FIELD_OPTIONS = {3: 'case_kind', 4: 'platform'}

# Platform (Qase custom field id 4) — необязательное поле, фильтр регресс-рана: All (Web + Mobile) / Web / Mobile.
PLATFORM_FIELD = CONFIG.get('platform_field') or {'id': 4, 'internal_id': 4, 'title': 'Platform', 'type': 3}


def platform_value(slug):
    """slug компактного кейса (all-web-mobile / web / mobile) → значение Qase («All (Web + Mobile)» / «Web» / «Mobile»)."""
    for o in (CONFIG.get('review_fields') or {}).get('platform', []):
        if slug in (o.get('slug'), o.get('value')):
            return o['value']
    return None


def with_platform(fields, slug):
    """Кастомные поля + Platform. Уже выбранная QA Platform (в Dashboard) сохраняется; slug от генератора — по умолчанию."""
    import copy
    fields = list(fields or [])
    if any(isinstance(f, dict) and f.get('id') == PLATFORM_FIELD['id'] for f in fields) or not slug:
        return fields
    val = platform_value(slug)
    if not val:
        raise ValueError(f'platform={slug!r}: ожидается один из {[o.get("slug") for o in review_options("platform").values()]}')
    return fields + [copy.deepcopy({**PLATFORM_FIELD, 'value': [val]})]


def review_options(field):
    """Допустимые значения поля из qa_config.json → review_fields: {value: option}."""
    return {o['value']: o for o in (CONFIG.get('review_fields') or {}).get(field, [])}


def _custom_value_allowed(req, value):
    opts = review_options(CUSTOM_FIELD_OPTIONS.get(req['id'], ''))
    if not opts:
        return value == req['value']
    return isinstance(value, list) and len(value) == 1 and value[0] in opts


def custom_field_problems(case, warnings=None):
    """Список ошибок обязательных кастомных полей (пусто — всё верно).

    Значение, не подтверждённое экспортом Qase (verified=false), — предупреждение в `warnings`, если список передан.
    """
    have = {f.get('id'): f for f in (case.get('custom_fields') or []) if isinstance(f, dict)}
    out = []
    for f in REQUIRED_CUSTOM_FIELDS:
        got = have.get(f['id'])
        if got is None:
            out.append(f'missing custom field {f["title"]!r}')
        elif not _custom_value_allowed(f, got.get('value')):
            allowed = [[v] for v in review_options(CUSTOM_FIELD_OPTIONS.get(f['id'], ''))] or [f['value']]
            out.append(f'custom field {f["title"]!r}={got.get("value")!r}, expected one of {allowed}')
        elif warnings is not None:
            opt = review_options(CUSTOM_FIELD_OPTIONS.get(f['id'], '')).get((got.get('value') or [None])[0])
            if opt and not opt.get('verified'):
                warnings.append(f'custom field {f["title"]!r}={got.get("value")!r}: значение не подтверждено экспортом Qase — сверить перед импортом')
    plat = have.get(PLATFORM_FIELD['id'])
    if plat is None:
        if warnings is not None:
            warnings.append('custom field \'Platform\' не задан — кейс не попадёт в фильтр регресс-рана по платформе')
    elif not _custom_value_allowed(PLATFORM_FIELD, plat.get('value')):
        out.append(f'custom field \'Platform\'={plat.get("value")!r}, expected one of {[[v] for v in review_options("platform")]}')
    return out


def iter_qase_cases(doc):
    def walk(suites, path):
        for s in suites or []:
            p = path + [s.get('title', '')]
            for c in s.get('cases', []) or []:
                yield p, c
            yield from walk(s.get('suites'), p)
    yield from walk(doc.get('suites'), [])


def qase_id_from_key(key):
    """QASE-<id> (кейс загружен из Qase на правку) → int id; иначе None. Новые кейсы id не имеют."""
    m = re.fullmatch(r'QASE-(\d+)', str(key or ''))
    return int(m.group(1)) if m else None


def approved_qase_ids():
    """id кейсов из Qase, прошедших approval (work/approved_keys.json пишет dashboard_adapter.py approved)."""
    path = PATHS['work'] / 'approved_keys.json'
    keys = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    return {i for i in (qase_id_from_key(k) for k in keys) if i is not None}


# ── Сьюты внутри папки фичи (QA_AGENT_RULES.md → «Suite structure») ──────────────────────────
SUITE_RULES = CONFIG.get('suite_rules') or {}
AREA_ORDER = SUITE_RULES.get('area_order') or []
_AREA_RANK = {a.lower(): i for i, a in enumerate(AREA_ORDER)}


def case_suite(c):
    """Путь сьюта кейса относительно папки фичи: список названий; [] — кейс прямо в папке фичи."""
    s = c.get('suite') if isinstance(c, dict) else None
    return [str(x).strip() for x in s] if isinstance(s, list) else []


def _top_rank(name):
    """Верхний уровень: известные Area — по порядку тестирования; функциональные блоки фичи без Area — перед End-to-End."""
    key = name.lower()
    if key in _AREA_RANK:
        return _AREA_RANK[key]
    return _AREA_RANK.get('end-to-end', len(AREA_ORDER)) - 0.5


def order_by_suite(items, suite_of=case_suite):
    """Кейсы в порядке дерева сьютов: собственные кейсы узла → дочерние сьюты. Верхний уровень — по area_order,
    остальные узлы и кейсы внутри — в порядке первого появления (= порядок Test Case Plan). Сортировка устойчивая."""
    root = {'cases': [], 'kids': {}}
    for it in items:
        node = root
        for seg in suite_of(it):
            node = node['kids'].setdefault(seg, {'cases': [], 'kids': {}})
        node['cases'].append(it)
    out = []

    def walk(node, top):
        out.extend(node['cases'])
        kids = list(node['kids'].items())
        if top:
            kids.sort(key=lambda kv: _top_rank(kv[0]))
        for _, k in kids:
            walk(k, False)
    walk(root, True)
    return out


def suite_problems(cases, root_platform=None, plan_text=None):
    """Suite lint → (errors, warnings). cases — компактные кейсы (key, suite, platform)."""
    errs, warns = [], []
    max_depth = SUITE_RULES.get('max_depth', 3)
    flat_max = SUITE_RULES.get('flat_max_cases', 8)
    forbidden = {x.lower() for x in SUITE_RULES.get('forbidden_names', [])}
    count = {}  # путь (tuple) → число кейсов в узле и ниже
    siblings = {}  # путь родителя → {нормализованное имя: исходное}
    for i, c in enumerate(cases, 1):
        k = c.get('key') or f'#{i}'
        raw = c.get('suite', [])
        if raw is not None and not isinstance(raw, list):
            errs.append(f'{k}: suite должен быть массивом названий (пустой — кейс прямо в папке фичи)')
            continue
        path = case_suite(c)
        if any(not s for s in path):
            errs.append(f'{k}: suite — пустой сегмент пути {raw!r}')
            continue
        if len(path) > max_depth:
            errs.append(f'{k}: suite — {len(path)} уровня под фичей (максимум {max_depth}): {" / ".join(path)}')
        for s in path:
            if re.search(r'[А-Яа-яЁё]', s):
                errs.append(f'{k}: suite «{s}» — названия сьютов только на английском')
            if s.lower() in forbidden:
                errs.append(f'{k}: suite «{s}» — Positive/Negative и Smoke/Regression не выносятся в папки (теги и уровень кейса)')
            if re.match(r'^\s*\d+[.)]\s', s) or re.match(r'^\s*\d{3,}\s*\|', s):
                errs.append(f'{k}: suite «{s}» — без нумерации и номера work item (он только в папке фичи)')
        for d in range(len(path)):
            norm_name = re.sub(r'\s+', ' ', path[d]).lower()
            seen = siblings.setdefault(tuple(path[:d]), {})
            if norm_name in seen and seen[norm_name] != path[d]:
                errs.append(f'{k}: suite «{path[d]}» дублирует «{seen[norm_name]}» на том же уровне — одно название для одной папки')
            seen.setdefault(norm_name, path[d])
            count[tuple(path[:d + 1])] = count.get(tuple(path[:d + 1]), 0) + 1
    paths = [case_suite(c) for c in cases]
    if count:
        for p, n in count.items():
            if n == 1:
                warns.append(f'Suite «{" / ".join(p)}» содержит один кейс — объедини с соседним блоком, если нет самостоятельной логики')
        if len(cases) <= flat_max:
            warns.append(f'Фича из {len(cases)} кейсов (≤ {flat_max}) разбита на сьюты — обычно хватает одной папки фичи')
        tops = {p[0] for p in paths if p}
        areas = {t for t in tops if t.lower() in _AREA_RANK and t.lower() != 'end-to-end'}
        if len(areas) == 1 and not (tops - areas - {t for t in tops if t.lower() == 'end-to-end'}):
            warns.append(f'Лишний уровень Area: все кейсы в «{next(iter(areas))}» — блоки кладутся прямо в папку фичи')
        seq = [_top_rank(p[0]) for p in paths if p]
        if seq != sorted(seq):
            warns.append('Порядок сьютов: ' + ' → '.join(dict.fromkeys(p[0] for p in paths if p))
                         + f' — ожидается {" → ".join(AREA_ORDER)} (build_qase.py упорядочит сам)')
        mobile_suite = any(t.lower() == 'mobile' for t in tops)
        for c, p in zip(cases, paths):
            plat = c.get('platform') or root_platform
            in_mobile = bool(p) and p[0].lower() == 'mobile'
            if in_mobile and plat and plat != 'mobile':
                warns.append(f'{c.get("key")}: в сьюте Mobile, но platform={plat!r} — общий клиентский сценарий кладётся в Member Area')
            if mobile_suite and not in_mobile and c.get('platform') == 'mobile':
                warns.append(f'{c.get("key")}: platform=mobile вне сьюта Mobile')
    heading = SUITE_RULES.get('plan_rationale_heading', 'Suite Structure Rationale')
    if plan_text is not None and heading.lower() not in plan_text.lower():
        errs.append(f'test_plan.md: нет раздела «{heading}» — обоснуй структуру сьютов (или почему фича не разбита)')
    return errs, warns
