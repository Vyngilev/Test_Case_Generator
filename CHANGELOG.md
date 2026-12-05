# Change log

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
- Requirements Review: только находки анализа требований (2026-12-05) — `open_questions` кейсов больше не показываются как находки; строка последнего прогона / «not run»; блок Source coverage (`/api/data.source_coverage`); фильтры Status / Type; WARN в `lint_cases.py`, если кейсы есть без прогона Review. Подробности: `docs/QA_WORKSPACE.md`.
- Код: `review/index.html` + `review/static/{app.css,logic.js,app.js}`. `/api/data.requirements` — AC из `work/ac.json` (без расчёта покрытия) для Requirements Review, Evidence кейса и BA/US ID в шапке.
- Тесты: `python3 -m unittest discover -s review/tests` и `node --test review/tests/*.test.mjs` (Node 22 не принимает каталог); UI smoke (`review/tests/ui_smoke.js`, `review/tests/qf_smoke.js`) — только в Dashboard свежей копии проекта. Подробности, rollback и ограничения: `docs/QA_WORKSPACE.md`.
- После обновления перезапустите сервер.

## v2.2: связанные источники User Story
- `python3 scripts/source_links.py scan requirements/<TASK>/` → `source_registry.json`: ссылки из Requirements Link / Description / AC / Wiki / Related.
- Каждый релевантный документ читается доступными инструментами, копия — в `requirements/<TASK>/sources/`; обход вложенных ссылок — не глубже 1 уровня.
- Недоступный документ → `SOURCE_UNAVAILABLE`, запрос файла/текста у QA Engineer; `prepare.py` и `lint_cases.py` блокируют генерацию по зависящим от него AC.
