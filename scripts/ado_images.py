#!/usr/bin/env python3
"""Скачать изображения из Azure DevOps (work item и Wiki) в файлы, чтобы агент мог открыть их через Read.

Зачем: MCP `wit_work_item` отдаёт картинки только как `<img src=".../_apis/wit/attachments/<GUID>">`,
а `wit_work_item_attachment` возвращает base64 текстом (агент видит строку, а не изображение), обрезает
ответ на лимите токенов и не может сохранить файл (рабочая папка MCP-сервера только для чтения).
Этот скрипт идёт в REST API напрямую по существующей сессии `az login` (только GET; токен не печатается
и не сохраняется) и пишет файлы + манифест.

  python3 scripts/ado_images.py wi 30653 --out requirements/<TASK>/sources/images
  python3 scripts/ado_images.py wi 30653 --from-json saved_work_item.json --out …   # поля из сохранённого JSON
  python3 scripts/ado_images.py wiki requirements/<TASK>/sources/W1_page.md --out …  # картинки страницы Wiki

wi:   все HTML-поля work item (Description, Acceptance Criteria, Design links, любые custom-поля),
      комментарии и вложения из вкладки Attachments (relations AttachedFile).
wiki: ссылки `/.attachments/…` в markdown страницы (из git-репозитория вики).
`blob:` ссылки (вставка из буфера, не сохранённая в Azure) скачать невозможно — они попадают в манифест
со статусом `unavailable`.

Результат: файлы `<prefix>_<field>_<n>.<ext>` и `<out>/images.json` (поле, alt, GUID, файл, размер,
ширина×высота, статус). Код выхода 0 — всё скачано; 3 — часть картинок недоступна (см. манифест).
Токен отправляется только на dev.azure.com/<org> и <org>.visualstudio.com; другие хосты не запрашиваются.
"""
import argparse
import hashlib
import html
import json
import re
import struct
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
from shared_data import ensure as _ensure_shared, to_rel as _to_rel  # noqa: E402  (одно место данных для worktree)
_ensure_shared(ROOT)
ORG, PROJECT, WIKI = 'valetax', 'Valetax', 'Valetax.wiki'
ADO_RESOURCE = '499b84ac-1321-427f-aa17-267ca6975798'
API = '7.1'

IMG_RE = re.compile(r'<img\b[^>]*>', re.I)
ATTR_RE = re.compile(r'''(\w[\w-]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))''')
WIT_ATT_RE = re.compile(r'/_apis/wit/attachments/([0-9a-fA-F-]{36})', re.I)
WIKI_ATT_RE = re.compile(r'''(?:\]\(|src=["'])\s*(/?\.attachments/[^)"'\s]+)''', re.I)
SAFE_RE = re.compile(r'[^A-Za-z0-9._-]+')


def allowed_host(url, org=ORG):
    """Токен уходит только в Azure DevOps этой организации."""
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or '').lower()
    if p.scheme != 'https':
        return False
    if host == 'dev.azure.com':
        return p.path.lower().startswith(f'/{org.lower()}/')
    return host == f'{org.lower()}.visualstudio.com'


def token():
    r = subprocess.run(['az', 'account', 'get-access-token', '--resource', ADO_RESOURCE,
                        '--query', 'accessToken', '-o', 'tsv'], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        sys.exit('Нет токена Azure DevOps: выполните `az login` (токен в файлы не пишется).')
    return r.stdout.strip()


def get(url, tok, org=ORG):
    if not allowed_host(url, org):
        raise ValueError(f'хост не Azure DevOps организации {org}: {url}')
    req = urllib.request.Request(url, headers={'Authorization': f'Bearer {tok}'})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def sniff(data):
    """(расширение, ширина, высота) по сигнатуре файла; None — не изображение."""
    if data[:8] == b'\x89PNG\r\n\x1a\n' and len(data) >= 24:
        w, h = struct.unpack('>II', data[16:24])
        return 'png', w, h
    if data[:6] in (b'GIF87a', b'GIF89a'):
        w, h = struct.unpack('<HH', data[6:10])
        return 'gif', w, h
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp', None, None
    if data[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack('>HH', data[i + 5:i + 9])
                return 'jpg', w, h
            seg = struct.unpack('>H', data[i + 2:i + 4])[0]
            i += 2 + seg
        return 'jpg', None, None
    head = data[:200].lstrip().lower()
    if head.startswith(b'<svg') or (head.startswith(b'<?xml') and b'<svg' in data[:1000].lower()):
        return 'svg', None, None
    return None


def img_tags(text):
    """[(src, alt)] из HTML: все <img>, порядок сохранён."""
    out = []
    for tag in IMG_RE.findall(text or ''):
        attrs = {m.group(1).lower(): html.unescape(m.group(2) or m.group(3) or m.group(4) or '')
                 for m in ATTR_RE.finditer(tag)}
        if attrs.get('src'):
            out.append((attrs['src'], attrs.get('alt', '')))
    return out


def field_label(name):
    short = name.split('.')[-1]
    return SAFE_RE.sub('', short) or 'field'


def collect_wi(item, comments=()):
    """Найти все картинки work item: HTML-поля, комментарии, вкладка Attachments. Без сети."""
    found, seen = [], set()

    def add(where, src, alt='', name=''):
        m = WIT_ATT_RE.search(src)
        key = m.group(1).lower() if m else src
        if key in seen:
            return
        seen.add(key)
        found.append({'where': where, 'src': src, 'alt': alt, 'name': name,
                      'guid': m.group(1).lower() if m else None})

    for fname, value in (item.get('fields') or {}).items():
        if isinstance(value, str) and '<img' in value.lower():
            for src, alt in img_tags(value):
                add(field_label(fname), src, alt)
    for c in comments:
        for src, alt in img_tags(c.get('text', '')):
            add(f"comment{c.get('id', '')}", src, alt)
    for rel in item.get('relations') or []:
        if rel.get('rel') == 'AttachedFile':
            name = (rel.get('attributes') or {}).get('name', '')
            if re.search(r'\.(png|jpe?g|gif|webp|svg|bmp)$', name, re.I):
                add('attachments', rel.get('url', ''), name=name)
    return found


def collect_wiki(md_text):
    out, seen = [], set()
    for path in WIKI_ATT_RE.findall(md_text or ''):
        path = '/' + path.lstrip('/')
        if path not in seen:
            seen.add(path)
            out.append({'where': 'wiki', 'src': path, 'alt': '', 'name': Path(urllib.parse.unquote(path)).name,
                        'guid': None})
    for src, alt in img_tags(md_text):
        if src.startswith('blob:') and src not in seen:
            seen.add(src)
            out.append({'where': 'wiki', 'src': src, 'alt': alt, 'name': '', 'guid': None})
    return out


def download_url(entry, org, project):
    src = entry['src']
    if src.startswith('blob:') or src.startswith('data:'):
        return None
    if entry.get('guid'):
        return (f'https://dev.azure.com/{org}/{project}/_apis/wit/attachments/{entry["guid"]}'
                f'?api-version={API}')
    if entry['where'] == 'wiki':
        q = urllib.parse.urlencode({'path': urllib.parse.unquote(src), 'download': 'true',
                                    'api-version': API})
        return f'https://dev.azure.com/{org}/{project}/_apis/git/repositories/{urllib.parse.quote(WIKI)}/items?{q}'
    return src if allowed_host(src, org) else None


def fetch_all(entries, out, prefix, tok, org, project):
    out.mkdir(parents=True, exist_ok=True)
    counters, manifest = {}, []
    for e in entries:
        n = counters[e['where']] = counters.get(e['where'], 0) + 1
        rec = {k: e[k] for k in ('where', 'alt', 'name', 'guid') if e.get(k)}
        rec['src'] = e['src'] if not e['src'].startswith('data:') else 'data:…'
        url = download_url(e, org, project)
        if not url:
            rec.update(status='unavailable', reason='blob:/внешняя ссылка — файл не сохранён в Azure DevOps'
                       if e['src'].startswith('blob:') else 'ссылка вне Azure DevOps организации — не запрашивалась')
            manifest.append(rec)
            continue
        try:
            data = get(url, tok, org)
        except (urllib.error.URLError, ValueError, TimeoutError) as ex:
            code = getattr(ex, 'code', '')
            rec.update(status='unavailable', reason=f'HTTP {code}'.strip() if code else str(ex)[:200])
            manifest.append(rec)
            continue
        kind = sniff(data)
        if not kind:
            rec.update(status='unavailable', reason='ответ не является изображением')
            manifest.append(rec)
            continue
        ext, w, h = kind
        path = out / f'{prefix}_{SAFE_RE.sub("", e["where"])}_{n}.{ext}'
        path.write_bytes(data)
        rec.update(status='saved', file=_rel(path), bytes=len(data), sha256=hashlib.sha256(data).hexdigest()[:16])
        if w and h:
            rec['size'] = f'{w}x{h}'
        manifest.append(rec)
    return manifest


def _rel(p):
    try:
        return _to_rel(p.resolve(), ROOT)
    except ValueError:
        return str(p)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    w = sub.add_parser('wi', help='картинки work item')
    w.add_argument('id', type=int)
    w.add_argument('--from-json', help='сохранённый JSON work item (fields/relations) вместо запроса полей')
    w.add_argument('--no-comments', action='store_true', help='не читать комментарии')
    k = sub.add_parser('wiki', help='картинки страницы Wiki из markdown')
    k.add_argument('md')
    for p in (w, k):
        p.add_argument('--out', required=True, help='папка для файлов, обычно requirements/<TASK>/sources/images')
        p.add_argument('--org', default=ORG)
        p.add_argument('--project', default=PROJECT)
    a = ap.parse_args(argv)
    out = Path(a.out)

    tok = token()
    if a.cmd == 'wi':
        base = f'https://dev.azure.com/{a.org}/{a.project}/_apis/wit'
        if a.from_json:
            item = json.loads(Path(a.from_json).read_text(encoding='utf-8'))
        else:
            item = json.loads(get(f'{base}/workitems/{a.id}?$expand=all&api-version={API}', tok, a.org))
        comments = []
        if not a.no_comments:
            try:
                comments = json.loads(get(f'{base}/workItems/{a.id}/comments?api-version={API}-preview.4',
                                          tok, a.org)).get('comments', [])
            except (urllib.error.URLError, ValueError) as ex:
                print(f'WARNING: комментарии не прочитаны: {ex}', file=sys.stderr)
        entries, prefix = collect_wi(item, comments), f'WI{a.id}'
    else:
        md = Path(a.md)
        entries, prefix = collect_wiki(md.read_text(encoding='utf-8')), SAFE_RE.sub('_', md.stem)[:40]

    manifest = fetch_all(entries, out, prefix, tok, a.org, a.project) if entries else []
    mpath = out / 'images.json'
    out.mkdir(parents=True, exist_ok=True)
    old = json.loads(mpath.read_text(encoding='utf-8')) if mpath.exists() else {}
    old[prefix] = manifest
    mpath.write_text(json.dumps(old, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    saved = [m for m in manifest if m['status'] == 'saved']
    bad = [m for m in manifest if m['status'] != 'saved']
    print(f'{prefix}: найдено {len(manifest)}, сохранено {len(saved)}, недоступно {len(bad)} → {_rel(mpath)}')
    for m in saved:
        print(f"  OK   {m['file']}  [{m['where']}{' · ' + m['alt'] if m.get('alt') else ''}] {m.get('size', '')}")
    for m in bad:
        print(f"  FAIL [{m['where']}] {m['src'][:90]} — {m['reason']}")
    if saved:
        print('Дальше: открыть КАЖДЫЙ файл через Read и описать, что на нём (это часть требований).')
    return 3 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
