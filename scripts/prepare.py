#!/usr/bin/env python3
"""Шаг 0 (без LLM): подготовить компактный вход для Generator и Reviewer.

  python3 scripts/prepare.py requirements/<file>.txt [--job FEATURE-ID] [--sample samples/qase_export_sample.json] [--keep] [--keep-registry] [--sources <registry>]

Gate: перед подготовкой проверяет реестр связанных источников (scripts/source_links.py check).
Нет реестра или вердикт BLOCKED (не изученные / недоступные документы без решения QA) → exit 2, work/ не трогается.

Создаёт:
  work/req_numbered.md   — требование с номерами строк (L001…), для точных ссылок на источник;
  work/source_registry.json — копия реестра источников (Generator/lint/Reviewer видят SOURCE_UNAVAILABLE);
  work/qase_skeleton.json — только структура кейса Qase (ключи/порядок), без текста и значений образца
                            (вместо чтения всего экспорта, ~18k токенов → ~0.4k).
Без --keep очищает work/ (кроме этих файлов), чтобы не смешивать пакеты.
"""
import argparse
import collections
import shutil
import os
import re
from pathlib import Path
from _common import ROOT, PATHS, CONFIG, JOB, load, save, rel, iter_qase_cases
import source_links


def number_requirement(src):
    lines = Path(src).read_text(encoding='utf-8').splitlines()
    body = '\n'.join(f'L{i:03d}: {line}' for i, line in enumerate(lines, 1))
    return f'# Source: {rel(src)}\n# Ссылайся на строки как "{Path(src).name}#L012-L015".\n\n{body}\n'


def skeleton(sample_path):
    """Только СТРУКТУРА кейса Qase (ключи, порядок, типы) — без текста и значений из образца.
    Образец-экспорт задаёт формат, а не содержание: его заголовки, шаги и значения полей
    генератору не передаются. Значения полей берутся из qa_config.json (build_qase.py)."""
    doc = load(sample_path)
    if not any(True for _ in iter_qase_cases(doc)):
        raise SystemExit('В образце нет кейсов')
    step = {'position': 1, 'action': '<действие>', 'expected_result': '<ожидаемый результат>', 'data': '', 'steps': []}
    one = {k: f'<{k}>' for k in CONFIG['qase_case_field_order']}
    one.update({'postconditions': None, 'milestone': None, 'custom_fields': ['<из qa_config.json>'],
                'steps': [step], 'tags': ['<тег>'], 'params': []})
    return {
        'note': 'Только структура кейса Qase (образец задаёт формат, не содержание). Служебные поля заполняет '
                'scripts/build_qase.py из qa_config.json — Generator пишет только компактный формат '
                '(examples/case.compact.example.json).',
        'envelope': {'suites': [{'title': '<suite>', 'description': '', 'preconditions': '', 'suites': [], 'cases': ['<case>']}]},
        'case_structure': one,
    }

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('requirement')
    ap.add_argument('--sample', default=str(ROOT / 'samples/qase_export_sample.json'))
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--keep-registry', action='store_true',
                    help='перенести work/discrepancies.json (решения QA) в новый пакет; с --job переносится всегда')
    ap.add_argument('--sources', help='реестр источников (по умолчанию ищется рядом с требованием)')
    a = ap.parse_args()
    import generation
    try:  # данные фичи не трогаются, пока их держит другая операция (драйвер генерации, Dashboard); своя аренда — до выхода
        lease = generation.cli_lease('prepare.py')
    except generation.LeaseBusy as e:
        raise SystemExit(f'BLOCKED: {e}')
    import atexit
    atexit.register(lease.__exit__, None, None, None)
    if generation.exists() and not a.keep:
        m = generation.load_manifest() or {}
        print(f'BLOCKED: в {rel(generation.GEN)} есть генерация порциями ({m.get("run_id")}, состояние {m.get("state")}) — '
              'prepare.py не очищает её данные. Продолжить: batch_gen.py run. Начать заново: batch_gen.py discard --archive '
              '(копия work/ в work_archive/), затем prepare.py. Обновить только требование без очистки: prepare.py --keep.')
        raise SystemExit(2)
    reg_file = Path(a.sources).resolve() if a.sources else source_links.find_registry(a.requirement)
    if not reg_file or not reg_file.exists():
        raise SystemExit('BLOCKED: нет реестра связанных источников. Сначала: '
                         'python3 scripts/source_links.py scan <папка задачи или файл требования>')
    reg = load(reg_file)
    verdict, problems, partial = source_links.gate(reg)
    if verdict == 'BLOCKED':
        print(f'BLOCKED: {rel(reg_file)} — генерация запрещена до решения:', *problems, sep='\n - ')
        raise SystemExit(2)
    work = PATHS['work']
    if work.exists() and not a.keep and any(work.iterdir()):
        archive = work.parent / "work_archive" / __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        archive.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(work, archive)
        print(f"INFO: previous work archived to {rel(archive)}")
    # Реестр Requirements Review хранит решения людей — не терять его при пересоздании пакета.
    registry, registry_doc = PATHS['discrepancies'], None
    if registry.exists() and not a.keep:
        doc = load(registry)
        if JOB or a.keep_registry:
            registry_doc = doc
        elif any(isinstance(x, dict) and (x.get('decision') or x.get('status') not in (None, 'new')) for x in doc.get('items', [])):
            print(f'WARNING: {rel(registry)} с решениями QA не перенесён (он в архиве). Для той же фичи запусти с --keep-registry или --job <ID>.')
    if work.exists() and not a.keep:
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)
    if registry_doc is not None:
        save(registry, registry_doc)
        print(f'INFO: {rel(registry)} перенесён — решения QA сохранены')
    PATHS['req_numbered'].write_text(number_requirement(a.requirement), encoding='utf-8')
    save(PATHS['sources'], reg)
    if partial:
        print('PARTIAL: AC, зависящие от недоступных источников, → ac.json.uncovered с причиной SOURCE_UNAVAILABLE:<ID>:')
        for s in partial:
            print(f'  - {s["id"]}: {", ".join(s["blocks"])}')
    if Path(a.sample).exists():
        save(PATHS['skeleton'], skeleton(a.sample))
    else:
        print(f'WARN: нет образца {a.sample}; skeleton не создан')
    print(f'OK: {rel(PATHS["req_numbered"])}, {rel(PATHS["skeleton"])}')
