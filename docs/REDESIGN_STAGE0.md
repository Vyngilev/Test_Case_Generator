# Valetax QA Workspace — Stage 0: аудит и план редизайна

Дата аудита: 2026-11-28. Код не изменялся. Прототип: `~/Downloads/Valetax_QA_Workspace.zip` (index.html, style.css, app.js, README, IMPLEMENTATION_PROMPT) — визуальный ориентир, данные в нём демонстрационные (9 названий, 1 кейс, 7 из 38 AC).

## 1. Архитектура (факт)

| Компонент | Файл | Роль |
|---|---|---|
| Backend | `review/server.py` (257 строк, stdlib `ThreadingHTTPServer`, 127.0.0.1) | API, валидация, fingerprint approval, coverage, таймер, restart/shutdown |
| Frontend | `review/index.html` (100 строк, ~29 КБ, CSS+JS inline, без сборки) | Весь Dashboard; сервер отдаёт только `/` |
| Данные | `output/draft/cases.json` | Кейсы в формате Qase (поля ниже) |
| Решения QA | `output/review_state.json` | `reviews[case_key] = {status, comment, fingerprint, edited}` |
| Черновики/пауза | `output/review_session.json` | `drafts[case_key]`, `session` (paused/active), `history` |
| AI Reviewer | `work/ai_review.json` → `scripts/reviewer_to_dashboard.py` → `output/ai_reviews.json` | `{case_key: {status: PASS/NEEDS_FIX/NEEDS_CLARIFICATION, comment, evidence}}` |
| Требования | `work/ac.json` | `items[] {id, lines, quote, kind}`, `uncovered[] {id, reason}`, `source` |
| Трассировка | `work/trace.json`, `source_ref` в кейсе | case_key → AC |
| Экспорт | `POST /api/export` → `output/approved/approved_cases.json` → `scripts/dashboard_adapter.py approved` → `qase_approved_ru.json` | Только effective-approved и валидные |
| Запуск | `.claude/launch.json` (порты 8766/8767), README | `python3 review/server.py` |

### API-контракт (сохраняется без изменений)
`GET /api/status`, `GET /api/data`, `POST /api/{ping, autosave, comment, pause, resume, restart, shutdown, extend, save, decision, export}`.

Ключевые правила, которые нельзя нарушить:
- Approve допустим только при пустой валидации; approval привязан к SHA-256 fingerprint содержимого; изменение кейса → `pending` + `edited`.
- Комментарий без правки не сбрасывает статус; повторное сохранение без изменений не снимает Approve.
- Автосохранение пишет только в `review_session.json`, не в `cases.json` и не в решения.
- «Сохранить правки и остановить сервер» = пауза, не Approve; при ошибке сохранения сервер не останавливается.
- Таймер: 30 мин бездействия (`QA_REVIEW_IDLE_MIN`), предупреждение за 5 мин, фоновый ping активностью не считается.

### Поля кейса (cases.json)
`title, description, preconditions, postconditions, priority, severity, type, behavior, automation, status, is_flaky, layer, milestone, custom_fields, steps_type, steps[{position, action, data, expected_result, steps}], tags, params, is_muted, case_key, source_ref, open_questions`.
Отдельного поля «Test Data» уровня кейса нет — это колонка `steps[].data`. Полей «BA ID / User Story ID / название задачи» в данных нет: их можно вывести из `ac.json.source` (`requirements/BA-45957/…`), префиксов AC (`BA45957`, `US46000`, `US46075`) и `suite_path[0]`; `project` пустой.

## 2. Baseline (запуск на изолированной копии проекта)

| Проверка | Результат |
|---|---|
| Автотесты (pytest/unittest/node) | **Отсутствуют** в проекте |
| `lint_cases.py` | ERROR 0, WARN 0 |
| `build_qase.py` | OK, 9 кейсов |
| `validate_qase_cases.py qase_approved_ru.json` | 14 кейсов, 0/0 |
| `validate_qase_cases.py qase_import_en.json` | 13 кейсов, 0/0 |
| `source_links.py check` | OK |
| `py_compile` server + scripts; парсинг JS index.html | OK |
| Git | **Проект не является git-репозиторием** — rollback только через резервные копии |
| Окружение | Python 3.14, Node (есть), pytest/playwright — нет |

Наблюдения:
- `build_qase.py` перезаписывает `output/draft/cases.json` — правки из Dashboard, не сохранённые в compact, теряются при пересборке (существующее поведение, не в scope редизайна, но риск).
- `output/approved/approved_cases.json` содержит 14 кейсов KYC (прошлый пакет), а не Compromised accounts — устаревший экспорт.
- `review_state.json` по текущему пакету: эффективно approved 3 (COMP-MGR-001/002, COMP-ACC-003), needs_fix 1 (COMP-MEM-004), остальные pending.

## 3. Расследование: покрытие 0/38

**Причина — дефект backend, не данных.** `server.py → coverage()` извлекает ID регуляркой `AC-\d+`. В `source_ref` ID имеют префикс истории (`US46000-AC-01`), в `ac.json` — тоже (`US46000-AC-01`). Регулярка возвращает `AC-01`, что не совпадает ни с одним ID → ни один AC не связан с кейсом. Единственный «Conflict» — BA45957-AC-3, попавший туда по маркеру `CONFLICT` в `uncovered.reason`, а не по связи.

Расчёт на тех же данных при сопоставлении полных ID (`(?:[A-Z]+\d+-)?AC-\d+`):

| Показатель | Сейчас | После исправления |
|---|---|---|
| AC, на которые ссылается ≥1 кейс (Generated Coverage) | 0/38 | **28/38** |
| AC, на которые ссылается ≥1 effective-approved кейс (Approved Coverage) | — | **12/38** |
| Группы текущей логики: covered / disputed / uncovered | 0 / 1 / 37 | 19 / 10 / 9 |
| Неизвестные ссылки в source_ref | — | 0 |
| Не покрыты без причины | — | 0 (все 10 непокрытых имеют `reason` в ac.json) |

Уточнение по логике: текущая функция помечает AC как «спорный», если любой связанный кейс имеет AI-статус NEEDS_FIX/NEEDS_CLARIFICATION (COMP-ACC-003, COMP-API-008 → 9 AC). Это смешивает покрытие и вердикт AI. Предложение: считать покрытие только по связям, а AI-статус и конфликты показывать отдельными признаками («Requires attention»), не вычитая из покрытых.

## 4. Что переиспользуется

- Весь `server.py`: API, валидация, fingerprint, автосохранение, пауза, таймер, restart — без изменения контрактов.
- Логика фронтенда: `collect()`, операции над шагами (add/insert/move/delete/drag), `flushAll`, `restartServer`, ping/таймер, `beforeunload` → `sendBeacon`, экранирование `esc()`.
- Адаптер экспорта и скрипты не трогаются.

## 5. План реализации

**Stage 1 — UI Redesign.** Design system (токены из ТЗ, Inter/system, focus-visible, контраст AA), Header (продукт, проект, статус сервера, таймер, restart, «локальный режим»), Project Overview (задача, BA/US ID из данных, Total/Approved/Needs Fix/Pending, прогресс), вкладки с сохранением состояния, 3 колонки 24/52/24 со сворачиванием и независимой прокруткой.

**Stage 2 — UX.** Поиск по title/key, фильтры статус/priority; режимы View (по умолчанию) / Edit; шаги 35/15/50, auto-height, add/delete/move/drag, вертикально на узких экранах; закреплённая панель Previous / Save changes / Needs Fix / Approve & Next / Next (переход только после успешного ответа API); индикатор Saving / All changes saved / Unsaved changes / Save failed (ошибки автосохранения больше не глотаются); восстановление позиции.

**Stage 3 — AI & Coverage.** Панель AI Reviewer (только status/comment/evidence из ai_reviews.json), Validation, Open Questions, QA Comment, связанные AC — визуально отделены от QA Decision. Coverage: исправление сопоставления ID в `coverage()`, поля Generated/Approved Coverage, обзор, матрица с поиском, фильтром, группировкой по BA/US, раскрытием текста, причинами и переходом к кейсам. Read-only.

**Stage 4 — Export & Server.** Сохранение `/api/export` и адаптера как есть; проверка совместимости на копии; restart/shutdown/pause/таймер без изменения семантики.

**Stage 5 — QA.** Тесты, responsive 1920/1440/1280/1024/768, клавиатура, XSS, длинные RU/EN тексты, 100+ кейсов, пустые данные; полный regression скриптов; скриншоты; документация, rollback.

### Изменения backend (минимальные, обратно совместимые)
1. `coverage()`: сопоставление полных AC ID; добавить в ответ `generated`/`approved` (новые поля, старые сохраняются).
2. Статика: whitelist-маршруты `/static/app.css`, `/static/app.js` (если выбрано разделение файлов).
Остальной API — без изменений.

### Rollback
Перед правками — снимок `review/` в `review/_backup_<timestamp>/` (+ по желанию `git init` с исходным коммитом). Откат = копирование `index.html`/`server.py` обратно; данные (`output/`, `work/`) редизайн не меняет.
