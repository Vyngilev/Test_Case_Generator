# Valetax QA Workspace: редизайн Dashboard

*Less routine. More quality. AI recommends. QA decides.*

**2026-12-04: Requirements Coverage удалена.** Вкладки — Test Cases и Requirements Review. `/api/data.requirements` = AC из `work/ac.json` (`id, story, lines, kind, quote, reason, conflict`) для Requirements Review, карточки Evidence · Linked requirements и BA/US ID в шапке; покрытие не считается. Полноту по AC проверяет `lint_cases.py` (AC без кейса и без `uncovered` → ERROR), сценарии — AI Reviewer. Разделы ниже про Coverage — история.

Аудит и обоснование решений: [REDESIGN_STAGE0.md](REDESIGN_STAGE0.md). Скриншоты: [qa_workspace_screenshots/](qa_workspace_screenshots/).

## Запуск
```bash
python3 review/server.py
```
Затем откройте http://127.0.0.1:8765. Порт, авто-остановка и браузер настраиваются как раньше: `QA_REVIEW_PORT`, `QA_REVIEW_IDLE_MIN`, `QA_REVIEW_NO_BROWSER`.
**После обновления файлов сервер нужно перезапустить.** Старый процесс не знает маршрута `/static/` и покажет страницу «Не удалось загрузить интерфейс».

## Что изменилось
| Область | Было | Стало |
|---|---|---|
| Структура | Весь UI inline в `review/index.html` | `index.html` (разметка) + `static/app.css` (design system) + `static/logic.js` (чистая логика, тестируется в Node) + `static/app.js` (UI) |
| Layout | 2 колонки, одна прокрутка | Header (статус и таймер сервера, Restart, пауза), Project Overview, вкладки, 3 колонки 24/52/24 с независимой прокруткой и сворачиванием |
| Кейс | Всегда форма | View (чтение, по умолчанию) / Edit, шаги 35/15/50 без обрезания, auto-height |
| Список | Только названия | Поиск по title/ID/«TC n», фильтры Status и Priority, счётчик, метка черновика |
| Действия | Save / Approve / Needs Fix / пауза | Закреплённая панель: Previous · Save changes · Needs Fix · Approve & Next · Next |
| Сохранение | «● есть несохранённые изменения» | Saving / All changes saved / Unsaved changes / Draft saved · not applied / Save failed + Повторить |
| Переключение кейса с правками | confirm и удаление черновика | Черновик автосохраняется на сервер, правки не теряются |
| AI Reviewer | Одна строка | Отдельная карточка «AI recommendation» (status, comment, evidence) отдельно от карточки «QA decision» |
| Coverage | 0/38 (дефект) | Generated 28/38 и Approved 12/38, Not covered, Conflict, Requires attention, матрица (List/Matrix), поиск, фильтры, группировка BA/US, раскрытие текста и причин, переход к кейсам |

### Backend (`review/server.py`): обратно совместимые изменения
1. `coverage()`: AC ID сопоставляются полностью (`US46000-AC-01`). Раньше регулярка `AC-\d+` обрезала ID до `AC-01`, поэтому покрытие всегда было 0/N. Ответ дополнен полями `items`, `summary` (`covered`, `approved`, `not_covered`, `conflict`, `attention`) и `unknown_refs`. Ключи `covered`/`disputed`/`uncovered` сохранены. Вердикт AI больше не вычитается из покрытия: он показывается как `attention`.
2. `GET /static/<file>`: только whitelist (`app.css`, `app.js`, `logic.js`), заголовки `no-store` и `nosniff`.

Остальной API, правила fingerprint/approval, автосохранение, пауза, restart, таймер и экспорт не менялись.

### Правила, которые сохранены и проверены тестами
- Approve допустим только при пустой валидации. Правка после Approve переводит кейс в `pending` и ставит флаг `edited`.
- Комментарий без правки не сбрасывает статус. Повторное сохранение без изменений не снимает Approve.
- Approve & Next переходит к следующему кейсу только после успешного ответа `/api/decision`. При ошибке кейс не переключается и показывается «Save failed».
- Автосохранение пишет только в `output/review_session.json`. В `localStorage` хранятся удобства интерфейса и аварийная копия при ошибке записи; подтверждением сохранения это не считается.
- «Сохранить правки и остановить сервер» не меняет решения. Если сохранение не удалось, сервер не останавливается.
- Export Approved JSON берёт только approved и валидные кейсы, формат совместим с `dashboard_adapter.py approved`. В Qase ничего не отправляется.

## Клавиатура
`Alt+↑/↓`: предыдущий/следующий кейс · `Ctrl/⌘+S`: Save changes · `E`: View/Edit · `↑/↓` в списке: перемещение фокуса · `←/→` на вкладках · `Esc`: выйти из Edit, если нет правок. Все элементы управления доступны через Tab и имеют видимый focus ring.

## Тесты
```bash
python3 -m unittest discover -s review/tests -v
```
```bash
node --test review/tests/
```
- `review/tests/test_server.py`: 21 тест. Каждый поднимает сервер на временной копии проекта. Покрывают coverage (префиксные ID, AI ≠ покрытие, Approved coverage, регрессию на реальных данных), approval/fingerprint, комментарии, шаги, автосохранение, ошибки payload, экспорт + адаптер + `validate_qase_cases.py`, whitelist статики, паузу/shutdown, restart, idle-остановку, 150 кейсов, пустые данные.
- `review/tests/logic.test.mjs`: 12 тестов. XSS-экранирование, поиск RU/EN/ID, фильтры, счётчики и прогресс, навигация, нормализация и сравнение кейса, шаги, зеркало валидации, метаданные проекта, фильтры и группировка coverage, 1000 кейсов.
- `review/tests/ui_smoke.js`: 32 UI-проверки в браузере. **Только на dev-копии**: тест меняет решения. Покрывает навигацию, клавиатуру, поиск, фильтры, add/move/delete шагов, автосохранение, имитацию ошибки сохранения, блокировку Approve & Next при ошибке, комментарий, Needs Fix, Approve & Next, вкладки, coverage, экспорт, XSS и отсутствие горизонтальной прокрутки.

## Rollback
Проект локально под git: коммит `Baseline before QA Workspace redesign`, без push. Копия исходных файлов лежит также в `review/_backup_20261128_122606/`.
```bash
git checkout -- review/index.html review/server.py && rm -rf review/static review/tests
```
Без git: `cp review/_backup_20261128_122606/* review/`. Затем перезапустите сервер. Данные (`output/`, `work/`) редизайн не меняет, поэтому откат их не затрагивает.

## Ограничения и риски
- Если в данных нет BA/US ID, они не показываются: ID выводятся из `ac.json` (`source`, префиксы AC). Поля проекта в `cases.json` пустые.
- «Рекомендации AI» отдельным полем агент не выдаёт. Показываются только `status`, `comment` и `evidence` из `ai_reviews.json`.
- `scripts/build_qase.py` по-прежнему перезаписывает `output/draft/cases.json` (существующее поведение). Правки из Dashboard, не перенесённые в compact, при пересборке теряются.
- Конфликты определяются по маркерам `CONFLICT`/`NEEDS_CLARIFICATION`/«противореч» в `ac.json.uncovered.reason`. Конфликты из `open_questions` кейсов к AC автоматически не привязываются.
- E2E-тестов браузера в CI нет: playwright не установлен по решению QA. UI проверяется `ui_smoke.js` в браузере и вручную на 1920/1440/1280/1024/768.

## V2: UI/UX Polish (2026-11-28)
Снимок V1 для отката: `review/_backup_v1_20261128_134457/` (`index.html`, `server.py`, `static/`). Откат на V1: `cp -R review/_backup_v1_20261128_134457/static review/ && cp review/_backup_v1_20261128_134457/index.html review/`.
API и JSON-контракты не менялись: V2 затрагивает только `review/index.html`, `review/static/app.js` (переписан) и `review/static/app.css` (блок «V2 polish» в конце файла). Новых зависимостей нет.

| Требование | Реализация |
|---|---|
| Компактные Header и Overview | Шапка 44 px (было ~58), обзор одной строкой 42 px (было ~100 + баннер ~50). Высота панели кейса на 1440×900: 756 px (V1 ≈ 460) |
| Управление сервером | Меню **Workspace ▾**: статус, URL, таймер авто-остановки, Restart server, Save & stop server, Density, панели, Reload data, клавиши. В шапке — индикатор Online/Offline; когда до остановки остаётся меньше 5 минут, на нём показывается «Stops in m:ss». Предупреждение об остановке и баннер «сервер недоступен» остаются на экране |
| Review Insights | Акцентный заголовок, AI-вердикт в шапке панели, навигация AI · Validation · Questions · Decision со счётчиками. Свёрнутая панель показывает AI-вердикт и число открытых вопросов. По умолчанию панель открыта, выбор сохраняется |
| Разделение секций | Отдельные карточки с цветной меткой: AI Reviewer (фиолетовая, «AI recommendation»), Validation, Open Questions, QA decision (тёмная, «QA decision»), Linked requirements |
| Быстрая навигация | Панель Overview · Steps (N) · Review над карточкой кейса (клавиши `1`/`2`/`3`), активная секция подсвечивается при прокрутке. Кейс по-прежнему виден целиком в одной прокрутке. Preconditions и Postconditions в режиме View стоят в две колонки |
| Количество шагов | В списке кейсов, в мета-строке кейса, в заголовке Steps и в быстрой навигации |
| Режимы плотности | Comfortable / Compact в меню Workspace, выбор сохраняется в localStorage |
| Английский интерфейс | Все системные тексты на английском (проверяется в `ui_smoke.js`); содержимое кейсов не переводится |

Проверено: 9 / 50 / 100 / 200 кейсов (выбор кейса 50–96 мс, поиск 3 мс, Coverage с матрицей на 202 колонки 59 мс; горизонтальной прокрутки страницы нет); разрешения 1280 / 1440 / 1920; `unittest` 21/21, `node --test` 12/12, `ui_smoke.js` 43/43 (с новыми проверками V2). Покрытие пересчитано независимым скриптом по файлам проекта и совпадает с интерфейсом.

## Stop / Start server (2026-11-28)
- **■ Stop server** (шапка) сначала сохраняет все правки и комментарии (при ошибке сервер не останавливается), затем вызывает `POST /api/stop`. Сервер переходит в **режим ожидания**: процесс жив, API данных отвечает `503`, решения QA не меняются. Кнопка в шапке становится **▶ Start server** (`POST /api/start`); в баннере есть также ⟳ Restart.
- В режиме ожидания действия пользователя не продлевают работу: после таймера бездействия (`QA_REVIEW_IDLE_MIN`) процесс завершается.
- Если процесс завершён (таймер, Ctrl+C, `/api/shutdown`), браузер не может запустить его сам. Кнопка в шапке — **⧉ Copy start command** (команда берётся из `/api/status → start_cmd`). После ручного запуска страница переподключается сама (опрос каждые 10 с) и перечитывает данные.
- Пока сервер недоступен, правки текущего кейса сохраняются в браузере (`localStorage`, индикатор «Server stopped · edits kept in browser»). После Start или переподключения черновик автоматически записывается на сервер. При восстановлении выбирается более свежая копия — серверный черновик или браузерная.
- `/api/stop`, `/api/start` и поле `standby` в `/api/status` добавлены, существующие контракты не менялись: `/api/shutdown` по-прежнему завершает процесс.
- «Save & stop server» (меню Workspace) делает то же, что Stop, и дополнительно фиксирует паузу ревью.

## Session 1: QA Workspace v2.1 redesign (2026-12-01)
Ветка `claude/infallible-shamir-919e12`. Baseline — копия рабочего дерева основного checkout (коммит 21dc4bf). Изменения Session 1 не закоммичены.
Скриншоты 1440×900: [qa_workspace_screenshots/session1/](qa_workspace_screenshots/session1/).

- **Палитра.** Header #202940, Primary #6251C4, Background #F4F5F9, Border #E2E6EF, Success #147D59, Danger #C43D3D. Warning #D68A2D используется для заливок, рамок и индикаторов. Текст warning темнее (#9A5A14): так контраст на светлом фоне не ниже 4.5.
- **Header** (48 px, закреплён). Feature / Phase, Online/Offline, **Save & stop server** (только здесь, из footer и меню убрана), меню Workspace.
- **Save & stop** проходит по шагам: блокировка повторного нажатия → `flushAll` (правки и комментарии) → `/api/pause` (сессия с текущими QA Decisions) → `/api/stop`. Если сохранение не удалось, сервер не останавливается, правки остаются, показывается «Save failed».
- **Summary.** Total / Approved / Needs Fix / Pending. Review progress = (Approved+Needs Fix)/Total, Approval progress = Approved/Total. Кнопка **Import to Qase (N/T)** активна только когда все T кейсов Approved; нажатие открывает окно импорта (см. «Импорт в Qase»). После импорта кнопка зелёная «✓ In Qase (N)» и показывает уже загруженные кейсы.
- **Вкладки:** Test Cases · **Open Questions** (позже — Requirements Review).
- **Список кейсов.** Ширина регулируется (по умолчанию 300, min 240, max 480, двойной клик — сброс), в свёрнутом виде 44 px. Выбранный кейс подсвечен фиолетовым акцентом.
- **Центр.** Вкладки Overview / Steps / Review прокручивают к секции. View/Edit. Description, Preconditions и Postconditions — сворачиваемые блоки, состояние запоминается. Пустой Postconditions в View скрыт. QA comment вынесен в секцию Review в центре.
- **Steps.** «Show Test Data» по умолчанию выключен. Колонки без Test Data: 5/47/48, с Test Data: 5/37/18/40. Настройка хранится в localStorage `vqa-ui-v2`. Данные и экспорт от неё не зависят.
- **Review Insights.** При первом открытии свёрнута (44 px: AI-статус и число вопросов), в раскрытом виде 340 px. Карточки: AI Recommendation (+Evidence), Validation, Open Questions (3 вопроса + переход на вкладку), QA Decision, Evidence · Linked requirements.
- **Footer:** статус и адрес сервера, All changes saved / Unsaved changes / Saving / Save failed.
- **Экспорт Qase JSON** (`POST /api/export_qase`). Только Approved: существующая `valid_case` → `approved_cases.json` → `dashboard_adapter.py approved` → `validate_qase_cases.py`. В `output/approved/export_meta.json` пишется отпечаток всех кейсов и решений. `/api/data.export.state` принимает значения none / ready / stale / failed. `GET /api/export/download` отдаёт файл только в состоянии ready, иначе 409. Когда все кейсы Approved, JSON собирается автоматически, если нет несохранённых правок. В Qase ничего не отправляется.
- **Перевод на английский** (`POST /api/translate`, кнопка Import to Qase). Только когда все кейсы Approved; RU JSON пересобирается, если не актуален. Фоновая задача: `translate.py extract` → локальный Claude Code CLI (`claude -p --tools "" --strict-mcp-config`, модель `QA_TRANSLATE_MODEL`, по умолчанию sonnet; во временном каталоге, без инструментов; правила — `scripts/translate_prompt.md`; по 8 кейсов за вызов) → `work/translate_out.json` → `translate.py merge` (`translation_quality.py`) → `validate_qase_cases.py`. Состояние — `output/approved/translate_meta.json`, `/api/data.translation.state`: none / running / ready / stale / failed (отпечаток тот же, что у RU-экспорта). `GET /api/translate/download` отдаёт `qase_import_en.json` только в состоянии ready. CLI ищется в `QA_CLAUDE_BIN`, PATH, `~/.local/bin/claude`; если вход в CLI не выполнен — ошибка с подсказкой `claude` → `/login`. Запасной путь — перевод в чате по `QA_AGENT_RULES.md`. Смысловую проверку перевода делает человек до импорта. Сам перевод в Qase ничего не отправляет.
- **Импорт в Qase** (`review/qase_import.py`, `GET /api/qase/projects`, `POST /api/qase/import` c `confirm: true`). Окно: (1) проект Qase — список из API без `qa_config.json → qase_import.hidden_projects` (DEMO, AUTOMATION; для тестов — `QA_QASE_HIDDEN`); (2) папка фичи `«<ID> | <Фича>»` (по умолчанию из BA/US ID и названия) → перевод (если EN не готов) → подтверждение с деревом папок и EN-заголовками → импорт. Структура в Qase: `Feature Testing — In Progress` (создаётся в корне, если нет) / `<ID> | <Фича>` (описание — ссылка на work item); внутри — дерево сьютов фичи из `case.suite` (путь массивом, до 3 уровней; без `suite` — кейс прямо в папке фичи; правила — `QA_AGENT_RULES.md` → «Suite structure»). Путь берётся из английского JSON (`dashboard_adapter.py approved` строит вложенные suites в порядке `order_by_suite`: Area в порядке тестирования, затем порядок плана; `approved_keys.json` — в том же порядке), папки создаются в этом порядке; окно подтверждения и итог показывают `<фича> / <путь>`. Старый формат `groups` {case_key: подпапка} ещё принимается и имеет приоритет. В списке Test Cases кейсы фичи со сьютами сгруппированы заголовками `📁 <путь>` (`logic.js withSuiteHeaders`); перенос кейса между сьютами в Dashboard не поддерживается (v1). Существующие папки с тем же названием и родителем переиспользуются. Поля: slug → id через `/system_field` (Automation status всегда Manual: `isManual` = 0 — опция, не boolean, иначе HTTP 422; Dashboard его не меняет), Case Kind и Platform через `/custom_field` (internal_id, опция по названию); неизвестное значение блокирует импорт до первой записи. Platform (All (Web + Mobile) / Web / Mobile) необязателен: в проекте, где поле не включено (сейчас есть только в VALETAX), он не передаётся. В редакторе Dashboard Platform меняется рядом с Case Kind. Кейсы создаются по одному (`POST /case/{code}`), Qase ID сохраняется сразу в `output/approved/qase_import.json`; сбой → повтор дозагружает недостающие (тот же проект и папка). Состояние `/api/data.qase_import.state`: none / running / done / changed (кейсы или решения изменились после импорта; обновление уже загруженных кейсов не поддерживается — повторная отправка заблокирована) / failed. После импорта на странице Features справа от карточки фичи — кнопка «Open in Qase ↗» (папка фичи в Qase; `jobs[].qase` в `/api/data`). Токен — только `QASE_API_TOKEN` в окружении сервера (никогда в ответах, логах, файлах); `QASE_API_URL` — для тестов с поддельным Qase.
- `dashboard_adapter.py`: пустое значение `data`/`expected_result` (None) экспортируется как `""`. Заполненные значения не меняются.

Тесты: `unittest` 30/30 (+6 TestQaseJsonExport), `node --test` 21/21 (+6), `ui_smoke.js` 92/92 (проверялся на копии данных).

### Single-row Footer (2026-12-01)
- Отдельная нижняя строка Status Bar удалена. Нижняя панель действий (`#actionbar`) собрана в одну строку высотой 50 px. Слева: Saved / Unsaved changes, разделитель, Total · Approved · Needs Fix · Pending и мини-полоса Review progress с процентом. Справа: Previous · Save changes · Needs Fix · Approve & Next · Next.
- Счётчики кликабельны и задают фильтр статуса списка (Total — все). При наведении на полосу прогресса показывается, сколько кейсов reviewed и approved. Значения считаются через `L.counts` / `L.progress`; правила расчёта не менялись. После каждого QA Decision счётчики перерисовываются из данных сервера.
- Узкий центр (container query):
  - ≤1200 px — Previous/Next только стрелками;
  - ≤990 px — статистика сворачивается в «3/9 reviewed · 33%» с раскрывающимся блоком;
  - ≤640 px — кнопки компактнее.
  Основные кнопки не скрываются, горизонтальной прокрутки нет.
- Статус сервера: индикатор Online/Stopped/Offline в header, в подсказке — адрес. Адрес и таймер — в меню Workspace. Баннер при остановке сервера сохранён.
- Project Summary: на вкладке Test Cases счётчики и прогресс показываются только в footer. На вкладке Requirements Review (там footer нет) они остаются в summary.
- Высота области редактора (`#case-view`), список раскрыт, Review Insights свёрнута:

| Экран | До, px | После, px | Прирост |
|---|---|---|---|
| 1280×720 | 420 | 460 | +40 |
| 1440×900 | 600 | 640 | +40 |
| 1920×1080 | 780 | 820 | +40 |

- Скриншоты: `session1/10_footer_before_1440.jpg`, `11_footer_after_1440.jpg`, `12_footer_compact_stats_1280.jpg`.

### Header Optimization, Variant 2 (2026-12-01)
- Project Header и строка вкладок объединены в одну панель `#top-zone.navbar` высотой 52 px. Слева вкладки Test Cases / Requirements Review со счётчиками из данных. Затем нейтральный разделитель, название проекта и BA/US ID второй строкой. Справа Import to Qase (N/T), а также JSON ready / Download, если JSON уже собран; после запуска перевода вместо них — статус EN (Translating… / EN ready + Download EN / EN outdated / Translation failed + Details).
- В Global Header остались логотип, Valetax QA Workspace, Phase, Online, Save & stop server и меню Workspace. Название проекта из него убрано, чтобы не дублировалось.
- Счётчики и Review progress показываются только в нижней панели. На вкладке Requirements Review нижней панели нет, у неё своя сводка.
- Адаптивность:
  - при ≤1180 px вкладки становятся плотнее;
  - если названию проекта остаётся меньше 170 px (например, 1024 px вместе с «JSON ready · Download»), блок экспорта переносится на вторую строку той же панели;
  - при ≤900 px информация о проекте переходит на отдельную строку.
- Меню Workspace → Project summary скрывает информацию о проекте и экспорт; вкладки остаются.
- Высота области редактора (`#case-view`), список раскрыт, Review Insights свёрнута:

| Экран | До, px | После, px | Прирост |
|---|---|---|---|
| 1280×720 | 460 | 505 | +45 |
| 1366×768 | 508 | 553 | +45 |
| 1440×900 | 640 | 685 | +45 |
| 1920×1080 | 820 | 865 | +45 |
| 2560×1440 | 1180 | 1225 | +45 |

- Скриншоты: `session1/13_header_before_1440.jpg`, `14_header_after_1440.jpg`, `15_header_1024_json_ready_wrap.png`.

### Adaptive Review Block, вариант 3 (2026-12-01)
- Заголовок блока Review в одну строку: REVIEW · QA: <статус> · AI: <статус> · (i) · справа «Review Insights »». Пояснение о сохранении комментариев перенесено из постоянного текста под блоком во всплывающую подсказку (i).
- Поле QA Comment зависит от QA Status (`L.commentExpanded`):
  - **Pending / Approved без комментария** — компактная строка «Add QA comment +», по клику раскрывается textarea (2 строки, растёт при вводе);
  - **с комментарием** — текст комментария и значок ✎;
  - **раскрытое поле** можно свернуть кнопкой ⌃; несохранённый текст остаётся и помечается «Unsaved»;
  - **Needs Fix** — поле раскрыто всегда, без кнопки сворачивания.
- После успешного Save changes, Needs Fix или Approve & Next поле снова сворачивается (кроме Needs Fix).
- Свёрнуто или раскрыто поле — хранится только в памяти страницы, по каждому кейсу отдельно. Текст комментария лежит в рабочей копии кейса и автосохраняется, как раньше.
- Backend, API, правила сохранения и решений QA не менялись. Изменение одного комментария по-прежнему сохраняет текущий QA Status.
- Скриншоты 1440×900: `session1/16_review_pending_empty_1440.jpg`, `17_review_approved_empty_1440.jpg`, `18_review_approved_comment_1440.jpg`, `19_review_needs_fix_1440.jpg`.
