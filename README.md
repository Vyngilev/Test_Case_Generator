# Valetax Test Case Generator + Local QA Review (v2)

v2 заменяет v1: кейсы на русском до human approval, формат Qase-экспорта, Python-слой для всех детерминированных шагов.

## Запуск (Mac)
1. `python3 review/server.py` → http://127.0.0.1:8765 (браузер откроется автоматически; `QA_REVIEW_NO_BROWSER=1` — не открывать).
   В шапке Dashboard — состояние сервера (работает / предупреждение / недоступен). Сервер останавливается после 30 мин бездействия
   (`QA_REVIEW_IDLE_MIN=<мин>`, `0` — никогда); за 5 мин до остановки Dashboard показывает предупреждение с кнопкой «Продлить».
   «⟳ Перезапустить сервер» (в шапке) сначала сохраняет все введённые правки и комментарий, затем перезапускает сервер; вкладка переподключится сама.
   Несохранённые правки автосохраняются как черновик в `output/review_session.json` (через ~1 с после ввода, при закрытии вкладки и перед авто-остановкой);
   при следующем открытии черновик восстанавливается — «Сохранить изменения» применяет его, «отбросить черновик» удаляет. В `cases.json` и решения QA черновик не попадает.
   «Сохранить правки и остановить сервер» (рядом с Approve / Needs Fix) сохраняет правки и комментарии, фиксирует паузу и останавливает сервер (счётчики, последний кейс). Решения по кейсам не меняются — это **не** Approve;
   при следующем запуске Dashboard откроется на последнем кейсе, пауза снимается первым решением или «Продолжить ревью».
   Комментарий без правки кейса сохраняется без сброса статуса; повторное сохранение без изменений не снимает Approve.
2. Во втором терминале в этой папке: `claude` → «Сгенерируй тест-кейсы по requirements/<file>.txt».
   Модель сессии и агентов — Sonnet (`.claude/settings.json`, frontmatter агентов). Opus — вручную `/model opus` только для сложных модулей.
3. Refresh в Dashboard → правка (шаги: добавить ＋, удалить ✕, переместить ↑/↓ или перетащить за ⠿; Preconditions/Postconditions необязательны), Approve / Needs Fix. Вопросы к BA — вкладка Requirements Review (см. «Поток»).
4. Qase JSON: кнопка экспорта в шапке Dashboard (или `python3 scripts/dashboard_adapter.py approved`) → `output/approved/qase_approved_ru.json`. Экспорт, скачивание, перевод и импорт заблокированы, пока Human Approval Gate не пройден.
5. Перевод (только после approval всех кейсов): кнопка в Dashboard или вручную `python3 scripts/translate.py extract` → Claude переводит `work/translate_in.json` в `work/translate_out.json` → `python3 scripts/translate.py merge` → `python3 scripts/validate_qase_cases.py output/approved/qase_import_en.json` (включает проверку структуры `scripts/qase_format.py` по эталону формата `examples/qase_import_format.json`; экспорты Qase — только образец формата, не содержания). Импорт в Qase — только по отдельному явному решению QA.

## Поток
source_links.py (ссылки User Story → чтение → gate) → prepare.py → **Requirements Analysis** (согласование scope с QA) → **Requirements Review** (`requirements_review.py`: Discrepancy / Missing Requirement / Ambiguity / Untestable, вопросы к BA) → generator (compact) → lint_cases.py → build_qase.py → reviewer → ≤1 раунд точечных правок → Dashboard: QA Review → **BA Resolution** (Agreed Implementation в карточке вопроса) → **BA Update** («Apply & Update Test Cases») → **Diff** (BA marker, Changes only / Full) → **QA Approval** (при необходимости — **Fix with AI** по QA Comment одного кейса → QA FIX Diff → QA Approval) → **Translation** → **Qase Export** (JSON; импорт — отдельное решение).

Human Approval Gate блокирует экспорт, скачивание, перевод и импорт, пока есть: решение BA, не применённое к кейсам (`not_started` / `updating` / `failed`); `needs_reconfirmation`; нерассмотренное предложение удалить кейс; изменённый или новый BA-кейс без Approve QA; Fix with AI выполняется, завершился failed / conflict без Retry / Cancel или изменил кейс без Approve QA. Неодобренные кейсы (Pending / Needs Fix / правка после Approve) не попадают в частичный JSON и блокируют перевод; ранее собранный JSON после любой правки считается устаревшим (409 при скачивании).

Восстановление: ошибка генератора / ревьюера / lint / записи → кейсы не меняются, `test_update=failed` с причиной, кнопка Retry Update; перезапуск сервера во время BA Update → обновление помечается failed («interrupted»), незавершённая запись откатывается по журналу `output/.ba_update_txn.json`; устаревшая вкладка → 409 без сохранения, Dashboard показывает актуальную версию. Подробно: `docs/QA_WORKSPACE.md` → «Requirements Review V2: рабочий процесс».

## Файлы
- `QA_AGENT_RULES.md` — единственный источник правил; `CLAUDE.md` импортирует его.
- `qa_config.json` — enum'ы, служебные поля Qase, лимиты; читают только скрипты.
- Правка существующих кейсов: `dashboard_adapter.py from-qase <export.json>` → ревью в Dashboard → `approved` вернёт прежний Qase `id` (ключ `QASE-<id>`); новые кейсы — без `id`. Импорт с «Replace matching test cases» обновит их, но перезапишет шаги и удалит вложения шагов.
- `samples/qase_export_sample.json` — реальный экспорт, только образец формата: `prepare.py` берёт из него структуру, не текст и не значения полей.
- `work/` — legacy-пакет. Для нескольких фич Dashboard создаёт независимые `jobs/<FEATURE-ID>/work/` и `jobs/<FEATURE-ID>/output/`; данные, решения и экспорт между ними не смешиваются.
- Статусы Dashboard хранятся по `case_key`, перегенерация не сбивает approvals.

## Важно
- Данные локальные, сервер слушает 127.0.0.1, в Qase ничего не отправляется.
- Значения `layer` кроме functional/e2e не подтверждены — согласовать по конфигурации Qase.
- Не коммить проприетарные данные и токены в публичные репозитории.

## v2.1 additions
- Approvals are invalidated when case content changes. Existing v2 approvals require renewed human confirmation.
- AI Reviewer output: `work/ai_review.json` → `python3 scripts/reviewer_to_dashboard.py` → displayed separately in Dashboard.
- Multiple features: choose or create a feature in Dashboard, then run any deterministic script with `--job FEATURE-ID` (or `QA_JOB=FEATURE-ID`). Example: `python3 scripts/prepare.py requirements/FEATURE/story.md --job FEATURE-ID`; all mutable files go to `jobs/FEATURE-ID/`.
- Work backup before each `prepare.py`: `work_archive/<timestamp>/` for legacy or `jobs/<FEATURE-ID>/work_archive/<timestamp>/` for a feature.
- Translation merge runs `translation_quality.py` first. Human/AI semantic review remains mandatory.
- Back up your existing Mac project before replacing it; this archive does not update your Mac automatically.

## v2.3: Valetax QA Workspace (редизайн Dashboard)
- Новый интерфейс: View/Edit, 3 колонки, поиск и фильтры, закреплённые действия (Previous · Save changes · Needs Fix · Approve & Next · Next), явные статусы сохранения, отдельные карточки AI recommendation и QA decision. Вкладки: Test Cases и Requirements Review (Requirements Coverage удалена 2026-12-04).
- Requirements Review V2 (Stage 1, 2026-12-04): правила качества вопросов в `QA_AGENT_RULES.md` → «Requirements Review quality»; `requirements_review.py` отклоняет вопросы без конкретного заголовка, без цитат/описания макета, про организацию тестирования; Copy/Export Questions — готовые сообщения аналитику. Подробности: `docs/QA_WORKSPACE.md`.
- Requirements Review V2 (Stage 2, 2026-12-04): карточка вопроса (источники, Copy question, Agreed Implementation с версиями и историей, связанные кейсы); сохранённое, но не применённое к кейсам решение блокирует все пути экспорта до обновления кейсов или «No test changes needed». Подробности: `docs/QA_WORKSPACE.md`.
- Requirements Review V2 (Stage 3, 2026-12-04): «Apply & Update Test Cases» в карточке — AI Generator (BA UPDATE) → Python-валидация и lint → AI Reviewer → транзакционная запись; approval сбрасывается только у изменённых кейсов, удаление — только предложение, Qase не вызывается. Подробности: `docs/QA_WORKSPACE.md`.
- Requirements Review V2 (Stage 4–5, 2026-12-04): BA marker, фильтр BA Changes, Diff (Changes only / Full, история обновлений), повторное согласование изменённых кейсов, Confirm removal / Keep (архив `output/removed_cases.json` с Qase ID, `build_qase.py` не восстанавливает); защита от согласования устаревшей версии (409); финальная регрессия и приёмка.
- Fix with AI (Stage 6.1–6.4, 2026-12-04): кнопка в блоке Review рядом с QA Comment — сохраняет ручные правки и комментарий, затем AI меняет **только этот кейс** (поля и шаги; Case ID, Qase ID, Severity, Status, Type, Automation, Case Kind, Platform, Suite, AC-привязки не меняет); результат — Pending Review, Diff, история `output/qa_fixes.json`, Retry / Cancel. Использует тот же локальный Claude Code CLI, что BA Update; CLI должен быть авторизован отдельно от приложения Claude (`claude` → `/login`, проверка: `claude auth status`). Пилот на реальном AI: ~6–23 с и ~$0.015–0.08 за исправление. Подробности: `docs/QA_WORKSPACE.md` → «Stage 6.1»–«Stage 6.4».
- Код: `review/index.html` + `review/static/{app.css,logic.js,app.js}`. `/api/data.requirements` — AC из `work/ac.json` (без расчёта покрытия) для Requirements Review, Evidence кейса и BA/US ID в шапке.
- Тесты: `python3 -m unittest discover -s review/tests` и `node --test review/tests/*.test.mjs` (Node 22 не принимает каталог); UI smoke (`review/tests/ui_smoke.js`, `review/tests/qf_smoke.js`) — только в Dashboard свежей копии проекта. Подробности, rollback и ограничения: `docs/QA_WORKSPACE.md`.
- После обновления перезапустите сервер.

## v2.2: связанные источники User Story
- `python3 scripts/source_links.py scan requirements/<TASK>/` → `source_registry.json`: ссылки из Requirements Link / Description / AC / Wiki / Related.
- Каждый релевантный документ читается доступными инструментами, копия — в `requirements/<TASK>/sources/`; обход вложенных ссылок — не глубже 1 уровня.
- Недоступный документ → `SOURCE_UNAVAILABLE`, запрос файла/текста у QA Engineer; `prepare.py` и `lint_cases.py` блокируют генерацию по зависящим от него AC.
