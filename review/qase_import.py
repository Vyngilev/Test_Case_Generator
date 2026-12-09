"""Импорт переведённых (EN) и одобренных кейсов в Qase через REST API v1 (Import to Qase, шаг 2).

Только stdlib. Токен — из переменной окружения QASE_API_TOKEN; он никогда не попадает в ответы, логи и файлы.
Структура в Qase: <корневая папка «Feature Testing — In Progress»> / <«ID | Фича»> / <логическая подпапка>?
Кейсы создаются по одному (POST /case/{code}) — так ID каждого кейса известен сразу, и прерванный импорт
дозагружает только недостающие. Значения полей сопоставляются по slug через /system_field и /custom_field;
неизвестное значение блокирует импорт (ничего не подставляется молча).
Контракт API сверен с developers.qase.io (create-case, bulk, create-suite, get-suites, get-projects), 2026-12-04.
"""
import json, os, urllib.request, urllib.error, urllib.parse

ROOT_SUITE = 'Feature Testing — In Progress'
WEB = 'https://app.qase.io'


class QaseError(Exception):
    pass


def token():
    t = os.environ.get('QASE_API_TOKEN', '').strip()
    if not t:
        raise QaseError('QASE_API_TOKEN is not set. Set your personal Qase API token in the terminal '
                        '(export QASE_API_TOKEN=...) and restart Dashboard. Nothing was sent to Qase.')
    return t


def base_url():
    return os.environ.get('QASE_API_URL', 'https://api.qase.io/v1').rstrip('/')


def call(method, path, body=None, query=None, timeout=30):
    url = base_url() + path + ('?' + urllib.parse.urlencode(query) if query else '')
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={'Token': token(), 'Accept': 'application/json', 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: msg = json.loads(e.read() or b'{}')
        except Exception: msg = {}
        detail = msg.get('errorMessage') or msg.get('message') or ''
        if msg.get('errorFields'): detail += ' ' + json.dumps(msg['errorFields'], ensure_ascii=False)[:500]
        hint = ' (check QASE_API_TOKEN)' if e.code in (401, 403) else ''
        raise QaseError(f'Qase API {method} {path}: HTTP {e.code}{hint} {detail}'.strip())
    except urllib.error.URLError as e:
        raise QaseError(f'Qase API is not reachable: {e.reason}')
    if not data.get('status'):
        raise QaseError(f'Qase API {method} {path}: {data.get("errorMessage") or data}')
    return data.get('result')


def projects(hidden):
    res = call('GET', '/project', query={'limit': 100})
    return [{'code': p['code'], 'title': p['title'], 'cases': (p.get('counts') or {}).get('cases')}
            for p in res.get('entities', []) if p['code'] not in hidden]


def field_maps():
    """slug → id для системных полей (общие для воркспейса)."""
    out = {}
    for f in call('GET', '/system_field') or []:
        if f.get('options'): out[f['slug']] = {o['slug']: o['id'] for o in f['options']}
    return out


def custom_field_options(title):
    """internal_id и {заголовок опции → id} пользовательского поля (например, Case Kind)."""
    res = call('GET', '/custom_field', query={'limit': 100, 'entity': 'case'})
    for f in res.get('entities', []):
        if f.get('title') == title:
            opts = f.get('value')
            opts = json.loads(opts) if isinstance(opts, str) else (opts or [])
            return {'id': f.get('internal_id') or f['id'], 'options': {o['title']: o['id'] for o in opts},
                    'projects': f.get('projects_codes') or [], 'all': f.get('is_enabled_for_all_projects')}
    return None


def find_suite(code, title, parent_id):
    """Папка с точным названием и родителем; фильтра по родителю в API нет — сверяем сами."""
    off = 0
    while True:
        res = call('GET', f'/suite/{code}', query={'search': title, 'limit': 100, 'offset': off})
        for s in res.get('entities', []):
            if s.get('title') == title and s.get('parent_id') == parent_id: return s['id']
        off += 100
        if off >= (res.get('filtered') or 0): return None


def ensure_suite(code, title, parent_id, description=''):
    sid = find_suite(code, title, parent_id)
    if sid: return sid, False
    body = {'title': title, 'parent_id': parent_id}
    if description: body['description'] = description
    return call('POST', f'/suite/{code}', body)['id'], True



def suite_cases(code, suite_id):
    """Все кейсы папки (GET /case/{code}?suite_id=…; limit ≤ 100, постранично) — для защиты от дублей при продолжении импорта."""
    out, off = [], 0
    while True:
        res = call('GET', f'/case/{code}', query={'suite_id': suite_id, 'limit': 100, 'offset': off})
        ents = res.get('entities') or []
        out += ents
        if len(ents) < 100: return out
        off += 100


def same_case(existing, body):
    """Кейс в Qase — тот, что импорт создал раньше: совпадают заголовок, описание и действия шагов (папка проверяется вызывающим)."""
    norm = lambda v: str(v or '').strip()
    if norm(existing.get('title')) != norm(body.get('title')) or norm(existing.get('description')) != norm(body.get('description')):
        return False
    return [norm(s.get('action')) for s in existing.get('steps') or []] == [norm(s.get('action')) for s in body.get('steps') or []]

# Кастомные поля-списки, которые переносит импорт. Обязательное (Case Kind) без поля в проекте блокирует импорт;
# необязательное (Platform — сейчас только в VALETAX) в проекте без такого поля просто не передаётся.
CUSTOM_FIELDS = ('Case Kind', 'Platform')
REQUIRED_CUSTOM = ('Case Kind',)


def project_custom_fields(code):
    """{название поля: описание или None, если в проекте code поле не включено}."""
    out = {}
    for t in CUSTOM_FIELDS:
        f = custom_field_options(t)
        out[t] = f if f and (f['all'] or code in f['projects']) else None
    return out


def case_payload(c, maps, customs, suite_id):
    """Кейс формата Qase JSON (slug-значения) → тело POST /case/{code}. Неизвестный slug — ошибка.
    customs — {название кастомного поля: описание из project_custom_fields() или None}."""
    def opt(field, value):
        m = maps.get(field) or {}
        if value not in m: raise QaseError(f'Qase has no {field} value "{value}" (available: {", ".join(m)})')
        return m[value]
    body = {'title': c['title'], 'description': c.get('description') or '', 'preconditions': c.get('preconditions') or '',
            'postconditions': c.get('postconditions') or '', 'suite_id': suite_id, 'steps_type': 'classic',
            'tags': list(c.get('tags') or []),
            'steps': [{'action': s.get('action') or '', 'expected_result': s.get('expected_result') or '', 'data': s.get('data') or ''}
                      for s in c.get('steps') or []]}
    for f in ('severity', 'priority', 'type', 'behavior', 'layer', 'is_flaky', 'status'):
        if c.get(f) is not None: body[f] = opt(f, c[f])
    # Automation status: Manual по умолчанию, Automated — только если QA выбрал его в Dashboard (решение QA 2026-12-09).
    # Qase принимает isManual только как 0 или 1 (JSON true/false → HTTP 422 «Allowed values: 0, 1», проверено импортом 2026-12-08)
    # и хранит boolean: 1 = Manual, 0 = Automated. Не id опции из /system_field (там manual = 0).
    body['isManual'] = 0 if c.get('automation') == 'automated' else 1
    cf = {}
    for f in c.get('custom_fields') or []:
        t = f.get('title')
        if t not in CUSTOM_FIELDS: continue
        val = (f.get('value') or [None])[0]
        d = (customs or {}).get(t)
        if not d:
            if t in REQUIRED_CUSTOM: raise QaseError(f'Custom field "{t}" is not available in this Qase project')
            continue  # необязательное поле, в проекте его нет — не передаём
        if val not in d['options']: raise QaseError(f'{t} has no option "{val}" (available: {", ".join(d["options"])})')
        cf[str(d['id'])] = str(d['options'][val])
    if cf: body['custom_field'] = cf
    return body


def case_url(code, qid): return f'{WEB}/case/{code}-{qid}'
def suite_url(code, sid): return f'{WEB}/project/{code}?suite={sid}'
