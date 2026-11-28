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
5. Перевод (только после approval): `python3 scripts/translate.py extract` → Claude переводит `work/translate_in.json` в `work/translate_out.json` → `python3 scripts/translate.py merge` → `python3 scripts/validate_qase_cases.py output/approved/qase_import_en.json`.

## Поток
source_links.py (ссылки User Story → чтение → gate) → prepare.py → generator (compact) → lint_cases.py → build_qase.py → reviewer → ≤1 раунд точечных правок + delta re-review → Dashboard → human → adapter → translate → validate.

## Файлы
- `QA_AGENT_RULES.md` — единственный источник правил; `CLAUDE.md` импортирует его.
- `qa_config.json` — enum'ы, служебные поля Qase, лимиты; читают только скрипты.
- `samples/qase_export_sample.json` — реальный экспорт (агенты его не читают, только `prepare.py`).
- `work/` — промежуточные файлы пакета (очищаются prepare.py), `work/trace.json` — трассировка кейс → AC.
- Статусы Dashboard хранятся по `case_key`, перегенерация не сбивает approvals.

## Важно
- Данные локальные, сервер слушает 127.0.0.1, в Qase ничего не отправляется.
- Значения `layer` кроме functional/e2e не подтверждены — согласовать по конфигурации Qase.
- Не коммить проприетарные данные и токены в публичные репозитории.

## v2.1 additions
- Approvals are invalidated when case content changes. Existing v2 approvals require renewed human confirmation.
- AI Reviewer output: `work/ai_review.json` → `python3 scripts/reviewer_to_dashboard.py` → displayed separately in Dashboard.
- Work backup before each `prepare.py`: `work_archive/<timestamp>/`. For concurrent projects, run separate copies.
- Translation merge runs `translation_quality.py` first. Human/AI semantic review remains mandatory.
- Back up your existing Mac project before replacing it; this archive does not update your Mac automatically.

## v2.2: связанные источники User Story
- `python3 scripts/source_links.py scan requirements/<TASK>/` → `source_registry.json`: ссылки из Requirements Link / Description / AC / Wiki / Related.
- Каждый релевантный документ читается доступными инструментами, копия — в `requirements/<TASK>/sources/`; обход вложенных ссылок — не глубже 1 уровня.
- Недоступный документ → `SOURCE_UNAVAILABLE`, запрос файла/текста у QA Engineer; `prepare.py` и `lint_cases.py` блокируют генерацию по зависящим от него AC.
