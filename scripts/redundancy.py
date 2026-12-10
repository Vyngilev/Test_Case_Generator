"""Сигналы избыточности набора (QA_AGENT_RULES.md → «Case granularity» → «Parameterize, do not multiply»).

Детерминированно ищет пары пунктов плана / кейсов, которые могут быть вариантами одного правила или фрагментами одного
сценария. Это подсказки для модели (PLAN CONSOLIDATE) и предупреждения для QA (test_plan.md, lint WARN) — не лимит
и не ошибка: решение об объединении принимает модель при проверке плана или QA.

Пара — кандидат, только если у пунктов один и тот же suite и одна платформа, и при этом:
  • одинаковый набор AC и хоть немного похожие заголовки (≥ same_ac_title_ratio: «открыть» и «удалить» с одним широким AC — не кандидаты), или
  • общие AC (доля ≥ ac_overlap) и похожие заголовки (≥ title_ratio), или
  • очень похожие заголовки (≥ title_ratio_alone).
Заголовки сравниваются без префикса «<Фича>: », общего для всех кейсов фичи.
"""
import difflib

from _common import CONFIG, norm

R = {'title_ratio': 0.6, 'same_ac_title_ratio': 0.5, 'ac_overlap': 0.5, 'title_ratio_alone': 0.8, 'cases_per_ac_warn': 1.5, 'cases_per_ac_min_ac': 5,
     'max_listed': 15, **((CONFIG.get('limits') or {}).get('redundancy') or {})}


def scenario(title):
    """Заголовок без префикса «<Фича>: »."""
    t = norm(title)
    return t.split(': ', 1)[1] if ': ' in t else t


def title_ratio(a, b):
    return difflib.SequenceMatcher(None, scenario(a), scenario(b)).ratio()


def candidates(entries, platform=None):
    """entries: [{'ref', 'suite', 'ac', 'title', 'platform'?}] → [(ref_a, ref_b, сигнал по-русски)], по порядку entries."""
    out = []
    for i, a in enumerate(entries):
        for b in entries[i + 1:]:
            if tuple(a.get('suite') or []) != tuple(b.get('suite') or []):
                continue
            if (a.get('platform') or platform) != (b.get('platform') or platform):
                continue
            sa, sb = set(a.get('ac') or []), set(b.get('ac') or [])
            rt = title_ratio(a.get('title'), b.get('title'))
            if sa and sa == sb and rt >= R['same_ac_title_ratio']:
                sig = f'тот же набор AC ({", ".join(sorted(sa))})'
            elif sa & sb and len(sa & sb) / len(sa | sb) >= R['ac_overlap'] and rt >= R['title_ratio']:
                sig = f'общие AC ({", ".join(sorted(sa & sb))}), похожие заголовки ({rt:.2f})'
            elif rt >= R['title_ratio_alone']:
                sig = f'очень похожие заголовки ({rt:.2f})'
            else:
                continue
            out.append((a['ref'], b['ref'], sig))
    return out


def groups(pairs, order=None):
    """Пары → группы связанных ссылок с перечнем сигналов: 6 кейсов одного правила — одна строка. Ссылки и группы — в порядке
    `order` (как в плане / наборе), без него — в порядке первого появления."""
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            x = parent[x]
        return x
    seen = []
    for a, b, _ in pairs:
        for x in (a, b):
            if x not in parent:
                seen.append(x)
        parent[find(a)] = find(b)
    out = {}
    for x in seen:
        out.setdefault(find(x), {'refs': [], 'signals': []})['refs'].append(x)
    for a, _, s in pairs:
        g = out[find(a)]['signals']
        if s not in g:
            g.append(s)
    if order:
        pos = {r: n for n, r in enumerate(order)}
        for g in out.values():
            g['refs'].sort(key=lambda r: pos.get(r, len(pos)))
        return sorted(((g['refs'], g['signals']) for g in out.values()), key=lambda x: pos.get(x[0][0], len(pos)))
    return [(g['refs'], g['signals']) for g in out.values()]


def describe(refs, signals, titles=None):
    names = ', '.join(f'{r} «{titles[r]}»' if titles else r for r in refs)
    more = f' и ещё {len(signals) - 2}' if len(signals) > 2 else ''
    return f'{names}: ' + '; '.join(signals[:2]) + more


def cases_per_ac(n_cases, n_covered_ac):
    """→ текст предупреждения, если кейсов на покрытый AC заметно больше нормы, иначе None."""
    if n_covered_ac < R['cases_per_ac_min_ac'] or not n_covered_ac:
        return None
    ratio = n_cases / n_covered_ac
    if ratio <= R['cases_per_ac_warn']:
        return None
    return (f'в среднем {ratio:.1f} кейса на покрытый AC ({n_cases} кейсов / {n_covered_ac} AC, порог {R["cases_per_ac_warn"]}) — '
            'проверьте, нет ли кейсов-вариантов одного правила, которые стоит объединить в один кейс с наборами данных')
