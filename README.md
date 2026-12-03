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
3. Refresh в Dashboard → правка (шаги: добавить ＋, удалить ✕, переместить ↑/↓ или перетащить за ⠿; Preconditions/Postconditions необязательны), Approve / Needs Fix → «Экспортировать Approved JSON».
4. `python3 scripts/dashboard_adapter.py approved` → `output/approved/qase_approved_ru.json`.
5. Перевод (только после approval): `python3 scripts/translate.py extract` → Claude переводит `work/translate_in.json` в `work/translate_out.json` → `python3 scripts/translate.py merge` → `python3 scripts/validate_qase_cases.py output/approved/qase_import_en.json` (включает проверку структуры `scripts/qase_format.py` по эталону формата `examples/qase_import_format.json`; экспорты Qase — только образец формата, не содержания).

## Поток
source_links.py (ссылки User Story → чтение → gate) → prepare.py → generator (compact) → lint_cases.py → build_qase.py → reviewer → ≤1 раунд точечных правок + delta re-review → Dashboard → human → adapter → translate → validate.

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
- Новый интерфейс: View/Edit, 3 колонки, поиск и фильтры, закреплённые действия (Previous · Save changes · Needs Fix · Approve & Next · Next), явные статусы сохранения, отдельные карточки AI recommendation и QA decision, обновлённая страница Requirements Coverage.
- Исправлен расчёт покрытия: ID вида `US46000-AC-01` раньше обрезались до `AC-01`, поэтому было 0/N. Теперь показываются Generated и Approved coverage.
- Код: `review/index.html` + `review/static/{app.css,logic.js,app.js}`. API и форматы данных не изменены, только добавлены поля в ответе coverage.
- Тесты: `python3 -m unittest discover -s review/tests` и `node --test review/tests/`. Подробности, rollback и ограничения: `docs/QA_WORKSPACE.md`.
- После обновления перезапустите сервер.

## v2.2: связанные источники User Story
- `python3 scripts/source_links.py scan requirements/<TASK>/` → `source_registry.json`: ссылки из Requirements Link / Description / AC / Wiki / Related.
- Каждый релевантный документ читается доступными инструментами, копия — в `requirements/<TASK>/sources/`; обход вложенных ссылок — не глубже 1 уровня.
- Недоступный документ → `SOURCE_UNAVAILABLE`, запрос файла/текста у QA Engineer; `prepare.py` и `lint_cases.py` блокируют генерацию по зависящим от него AC.
