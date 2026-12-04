# Requirements Review V2 — итоговый отчёт (2026-12-04)

Статус: **Development Completed · Ready for Final QA · Release pending manual acceptance.**
Подробности по этапам: `docs/REQUIREMENTS_REVIEW_V2_STAGE0.md` (план), `docs/REQUIREMENTS_REVIEW_V2_STAGE3_REAL_AI.md` (реальный AI), `docs/QA_WORKSPACE.md` (рабочий процесс, Stage 5), `README.md` (запуск).

## 1. Что реализовано
- **Requirements Review → BA Resolution.** Карточка проблемы (Discrepancy / Missing Requirement / Ambiguity / Untestable) с цитатами источников и готовым вопросом BA; решение BA (Agreed Implementation) с версией и историей; объединение прогонов через `scripts/requirements_review.py` с сохранением решений человека.
- **Apply & Update Test Cases.** Генератор без инструментов → Python-валидация и lint → независимый ревьюер без инструментов → одна атомарная транзакция (`cases.json` + `cases_compact.json` + `ba_updates.json`). Approval сбрасывается только у изменённых кейсов; кейсы не удаляются автоматически.
- **Diff и BA-маркер.** Changes only / Full; Confirm removal (архив в `output/removed_cases.json` со снимком, Qase ID, причиной) или Keep test case.
- **Human Approval Gate.** Блокирует Export, перевод и импорт, пока есть непримененное решение, `needs_reconfirmation`, неподтверждённое удаление или неодобренный BA-изменённый/новый кейс. Работает и в Dashboard, и в CLI (`dashboard_adapter.py approved`, `translate.py extract/merge`).
- **Защита от устаревшей версии.** Approve / Needs Fix / Save / Confirm removal / Keep передают fingerprint; если кейс изменился, сервер отвечает 409 и ничего не сохраняет.

## 2. Результаты этапов
| Этап | Содержание | Тесты |
|---|---|---|
| 1 | Правила качества RR, валидация, lint WARN, Copy/Export | — |
| 2 | Карточка RR, решение BA, gate экспорта | — |
| 3 | Apply & Update (BA worker, `ba_update.py`, режимы BA UPDATE агентов) | реальный AI: 10 вызовов ≈ $0.64, 4/5 сценариев |
| 3.1 | Синхронизация compact, `build_qase` без потери правок, Platform pre-check (D1), блокирующие замечания ревьюера (D2), impact candidates (D3) | Python 139, Node 36; реальный AI: 5 вызовов ≈ $0.43, всё OK |
| 4 | BA-маркер, фильтр, Diff, Confirm removal / Keep, gate по BA-изменённым кейсам | Python 147, Node 39 |
| 5 | Защита от устаревшей версии, регрессия, приёмка | см. §3 |

## 3. Итоговые результаты тестов (Stage 5, mock AI)
Python 152/152 · Node 40/40 · UI Smoke 81/81 (1440 / 1280 / 1024) · Synthetic E2E (SYN-90001) 61/61 · Legacy E2E (копия BA-45957) 27/27 · Qase JSON validation — 0 ошибок. Реальные AI-вызовы на Stage 5 не выполнялись.

## 4. Исправленные дефекты (Stage 5)
Найдено и исправлено **5 дефектов**. Защита от устаревшей версии (409) — это требование Stage 5, а не найденный дефект, поэтому в счёт не входит.

| # | Дефект | Severity |
|---|---|---|
| 1 | Обход gate через CLI: `translate.py` / `dashboard_adapter.py` выпускали устаревший JSON (в т.ч. с удалённым кейсом) | High |
| 2 | «Фантомный» черновик после ответа 409 | Medium |
| 3 | Нет Qase ID в архиве удалений и BA-маркере для кейсов, импортированных из Dashboard | Medium |
| 4 | Дубль проблемы в RR из-за непокрытого AC (`ac.json.uncovered`) | Medium |
| 5 | Перекрытие элементов футера при ширине 1024 px | Low |

## 5. Известные ограничения
- Изменения не синхронизируются с Qase: уже импортированная копия только помечается как устаревшая.
- Ответ генератора без Platform отклоняется lint — это безопасное поведение, но для legacy-задач (BA-45957) Platform нужно задать вручную: Edit → Save.
- Эвристика D3 (поиск затронутых кейсов) слаба на общих словах; это компенсирует дополнительный раунд `needs_context`.
- Одновременно выполняется один BA Update на сервер.
- Старые типы RR (`missing_scenario`, `scope_clarification`, `dependency`, `risk`) поддерживаются только для существующих записей.

## 6. Технический долг
- `validCase()` (`logic.js`) и `valid_case()` (`server.py`) — дублированная логика, менять синхронно.
- `ui_smoke.js` меняет решения — запускать только на копии.
- Оптимизация D3 и AI-промптов, фильтры Suite и Platform — отложены, вне объёма.

## 7. Запуск
```bash
python3 review/server.py            # http://127.0.0.1:8765
QA_REVIEW_PORT=8766 python3 review/server.py   # копия / тест
python3 -m unittest discover -s review/tests && node --test review/tests/*.test.mjs
```

## 8. Как пользоваться Requirements Review
1. Requirements Analysis → `requirements_review.py --input <run.json> [--job ID]`.
2. Dashboard → Requirements Review: открыть карточку, скопировать вопрос BA.
3. Получив ответ, записать решение: Save resolution.
4. Дальше один из двух путей:
   - **Apply & Update Test Cases** — обновить кейсы по решению;
   - **No test changes needed** — подтвердить, что кейсы менять не нужно.
5. Test Cases → фильтр BA → Diff → Approve / Needs Fix, а для удаления — Confirm removal / Keep.
6. Export → перевод → импорт (импорт в Qase — только по отдельному разрешению).

## 9. Восстановление после ошибок
- **Apply & Update завершился `failed`:** кейсы не изменены, транзакция не применена. Исправьте причину из сообщения, например Platform (Edit → Save), и повторите Apply & Update.
- **Прерванный Apply & Update** (перезапуск или остановка процесса): при старте сервер откатывает частичную запись по журналу `output/.ba_update_txn.json` и переводит обновление в `failed`. Кейсы остаются прежними; нажмите Retry Update.
- **409 «кейс изменился»:** Dashboard показывает текущую версию; проверьте её и повторите решение.
- **CLI сообщает «outdated» / «older than the approved export»:** заново выполните Export Qase JSON в Dashboard, затем `dashboard_adapter.py approved`.

## 10. Чек-лист ручной приёмки (на изолированной копии)
- [ ] Dashboard открывается без ошибок консоли на 1440 / 1280 / 1024; футер не перекрывается.
- [ ] RR: видны 4 типа, вопрос BA копируется, дублей от непокрытых AC нет.
- [ ] Save resolution → версия и история решения; Export заблокирован с понятной причиной.
- [ ] No test changes needed → gate снят.
- [ ] Apply & Update (mock или с разрешения — реальный AI) → BA-маркер, Diff Changes only / Full, Approve сброшен только у изменённых.
- [ ] Confirm removal → кейс в `removed_cases.json` с Qase ID и не возвращается после `build_qase.py`; Keep → approval не меняется.
- [ ] Две вкладки: Approve в устаревшей вкладке → 409, показана текущая версия, лишнего черновика нет.
- [ ] Export / `translate.py` при открытом gate или устаревшем экспорте → отказ.
- [ ] Реальные `output/` и `work/` основного репозитория не изменились.
