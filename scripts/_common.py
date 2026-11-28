"""Общие утилиты для скриптов QA-агента. Без внешних зависимостей."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'qa_config.json').read_text(encoding='utf-8'))
PATHS = {k: ROOT / v for k, v in CONFIG['paths'].items()}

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
    tmp = path.with_suffix(path.suffix + '.tmp')
    if compact:
        text = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    else:
        text = json.dumps(value, ensure_ascii=False, indent=2)
    tmp.write_text(text + '\n', encoding='utf-8')
    tmp.replace(path)


def rel(path):
    try:
        return str(Path(path).relative_to(ROOT))
    except ValueError:
        return str(path)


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


def iter_qase_cases(doc):
    def walk(suites, path):
        for s in suites or []:
            p = path + [s.get('title', '')]
            for c in s.get('cases', []) or []:
                yield p, c
            yield from walk(s.get('suites'), p)
    yield from walk(doc.get('suites'), [])
