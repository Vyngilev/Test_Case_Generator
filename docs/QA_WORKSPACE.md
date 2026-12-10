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
| Coverage | 0/38 (дефект) | Была добавлена в 2026-11-28 и **удалена 2026-12-04** (см. начало документа); полноту по AC проверяет `lint_cases.py` |

### Backend (`review/server.py`): обратно совместимые изменения
1. `coverage()` (исправление ID AC) — исторический пункт: модуль Coverage удалён 2026-12-04.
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
node --test review/tests/*.test.mjs
```
- `review/tests/test_server.py`: каждый тест поднимает сервер на временной копии проекта — approval/fingerprint, сохранение, экспорт, Requirements Review, BA Update (подставной AI), Diff/BA marker, удаление, Human Approval Gate, защита от устаревшей версии, CLI-путь экспорта.
- `review/tests/test_batch_gen.py` (драйвер генерации порциями, подставной Claude CLI `batch_mock_claude.py`) и `review/tests/test_batch_server.py` (аренда в Dashboard, состояние генерации, готовность экспорта, импорт 80 кейсов на FakeQase).
- `review/tests/logic.test.mjs`: чистая логика UI в Node (поиск, фильтры, Diff шагов и текста, BA marker, Requirements Review).
- `review/tests/ui_smoke.js`: UI-проверки в браузере (81 на 2026-12-04). **Только на dev-копии**: тест меняет решения. Порядок: `localStorage.clear()` → перезагрузка → открыть фичу → в консоли `await eval(await (await fetch('/static/ui_smoke.js')).text())` (файл предварительно кладётся в `review/static/` копии и добавляется в `STATIC` её `server.py`). Проверки раскладки учитывают режим ≤ 1024 px (одна прокрутка страницы, Review Insights под кейсом).

## Rollback
Проект локально под git: коммит `Baseline before QA Workspace redesign`, без push. Копия исходных файлов лежит также в `review/_backup_20261128_122606/`.
```bash
git checkout -- review/index.html review/server.py && rm -rf review/static review/tests
```
Без git: `cp review/_backup_20261128_122606/* review/`. Затем перезапустите сервер. Данные (`output/`, `work/`) редизайн не меняет, поэтому откат их не затрагивает.

## Ограничения и риски
- Если в данных нет BA/US ID, они не показываются: ID выводятся из `ac.json` (`source`, префиксы AC). Поля проекта в `cases.json` пустые.
- «Рекомендации AI» отдельным полем агент не выдаёт. Показываются только `status`, `comment` и `evidence` из `ai_reviews.json`.
- `scripts/build_qase.py` перезаписывает `output/draft/cases.json` из `work/cases_compact.json`. Save в Dashboard и BA Update пишут правку и в compact (одной транзакцией), поэтому пересборка её не теряет; ручная правка `cases.json` в обход Dashboard при пересборке теряется.
- Конфликты определяются по маркерам `CONFLICT`/`NEEDS_CLARIFICATION`/«противореч» в `ac.json.uncovered.reason`. Конфликты из `open_questions` кейсов к AC автоматически не привязываются.
- **Готовность экспорта** (`/api/data.export_readiness`: `lint`, `problems`, `warnings`, `warnings_sig`, `open_questions`). Состояния `export.state`: `ready` (можно `acknowledged: {count, at}` — подтверждено с предупреждениями), `invalid` (JSON актуален по отпечатку, но текущий lint / сверка наборов кейсов не проходят — например, правила изменились после экспорта), `unconfirmed` (появились неподтверждённые предупреждения), `stale`, `failed`, `none`. Скачивание RU/EN JSON и импорт в Qase — только при `ready`. Lint запускается с `--check` (без записи `work/lint.md`), кэш по mtime входных файлов; без `cases_compact.json` lint не применим (`skipped`). Правило обновления `ac.json` при Confirm removal единственного кейса AC не определено: экспорт остаётся заблокирован lint, пока QA не укажет AC в `uncovered` с причиной. Подтверждения QA — журнал `output/approved/export_confirmations.json` (`confirmations[]`: `at`, `via`, `warnings_sig`, `export_fingerprint`, `approved_count`, `items[]`), не перезаписывается сборкой; `export_meta.json` — последнее (`acknowledged_items`); `qase_import.json.confirmed_warnings` — что было подтверждено для импортированного набора. CLI (`dashboard_adapter.py approved`, `translate.py extract/merge`) применяет те же проверки и принимает подтверждение только для текущего `export_fingerprint`. `sha256` RU JSON (`export_meta`) и EN JSON (`translate_meta`): файл, изменённый вне Dashboard (вручную или `translate.py merge` вручную), — `stale` до пересборки / перевода в Dashboard. `jobs[].qase.state`: `done` / `changed` / `failed` (карточка «Qase import incomplete (N)») / `running`.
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

Проверено: 9 / 50 / 100 / 200 кейсов (выбор кейса 50–96 мс, поиск 3 мс, Coverage с матрицей на 202 колонки 59 мс — модуль удалён 2026-12-04; горизонтальной прокрутки страницы нет); разрешения 1280 / 1440 / 1920; `unittest` 21/21, `node --test` 12/12, `ui_smoke.js` 43/43 (с новыми проверками V2). Покрытие пересчитано независимым скриптом по файлам проекта и совпадает с интерфейсом.

## Stop / Start server (2026-11-28)
- **■ Stop server** (шапка) сначала сохраняет все правки и комментарии (при ошибке сервер не останавливается), затем вызывает `POST /api/stop`. Сервер переходит в **режим ожидания**: процесс жив, API данных отвечает `503`, решения QA не меняются. Кнопка в шапке становится **▶ Start server** (`POST /api/start`); в баннере есть также ⟳ Restart.
- В режиме ожидания действия пользователя не продлевают работу: после таймера бездействия (`QA_REVIEW_IDLE_MIN`) процесс завершается.
- Если процесс завершён (таймер, Ctrl+C, `/api/shutdown`), браузер не может запустить его сам. Кнопка в шапке — **⧉ Copy start command** (команда берётся из `/api/status → start_cmd`). После ручного запуска страница переподключается сама (опрос каждые 10 с) и перечитывает данные.
- Пока сервер недоступен, правки текущего кейса сохраняются в браузере (`localStorage`, индикатор «Server stopped · edits kept in browser»). После Start или переподключения черновик автоматически записывается на сервер. При восстановлении выбирается более свежая копия — серверный черновик или браузерная.
- `/api/stop`, `/api/start` и поле `standby` в `/api/status` добавлены, существующие контракты не менялись: `/api/shutdown` по-прежнему завершает процесс.
  - **Обновление 2026-12-05 (аудит):** все POST к `/api/*` теперь требуют `Content-Type: application/json` и заголовок `X-QA-CSRF` (токен из `GET /api/csrf`), запросы с чужим Host/Origin отклоняются (403). Экспорт, перевод, импорт и скачивания требуют ID фичи (`X-QA-Job` или `?job=`), иначе 409. `/api/restart` и `/api/shutdown` отклоняются (409), пока идёт импорт в Qase, перевод или Fix with AI / Apply. Ручной вызов `/api/shutdown` — команда в `CLAUDE.md` → «Dashboard server reminders».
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
- **Импорт в Qase** (`review/qase_import.py`, `GET /api/qase/projects`, `POST /api/qase/import` c `confirm: true`). Окно: (1) проект Qase — список из API без `qa_config.json → qase_import.hidden_projects` (DEMO, AUTOMATION; для тестов — `QA_QASE_HIDDEN`); (2) папка фичи `«<ID> | <Фича>»` (по умолчанию из BA/US ID и названия) → перевод (если EN не готов) → подтверждение с деревом папок и EN-заголовками → импорт. Структура в Qase: `Feature Testing — In Progress` (создаётся в корне, если нет) / `<ID> | <Фича>` (описание — ссылка на work item); внутри — дерево сьютов фичи из `case.suite` (путь массивом, до 3 уровней; без `suite` — кейс прямо в папке фичи; правила — `QA_AGENT_RULES.md` → «Suite structure»). Путь берётся из английского JSON (`dashboard_adapter.py approved` строит вложенные suites в порядке `order_by_suite`: Area в порядке тестирования, затем порядок плана; `approved_keys.json` — в том же порядке), папки создаются в этом порядке; окно подтверждения и итог показывают `<фича> / <путь>`. Старый формат `groups` {case_key: подпапка} ещё принимается и имеет приоритет. В списке Test Cases кейсы фичи со сьютами сгруппированы заголовками `📁 <путь>` (`logic.js withSuiteHeaders`); перенос кейса между сьютами в Dashboard не поддерживается (v1). Существующие папки с тем же названием и родителем переиспользуются. Поля: slug → id через `/system_field` (Automation status всегда Manual: `isManual: true` — boolean по API Qase; id опции `0` Qase читает как `false` и ставит Automated — исправлено 2026-12-08; Dashboard его не меняет), Case Kind и Platform через `/custom_field` (internal_id, опция по названию); неизвестное значение блокирует импорт до первой записи. Platform (All (Web + Mobile) / Web / Mobile) необязателен: в проекте, где поле не включено (сейчас есть только в VALETAX), он не передаётся. В редакторе Dashboard Platform меняется рядом с Case Kind. Кейсы создаются по одному (`POST /case/{code}`), Qase ID сохраняется сразу в `output/approved/qase_import.json`; сбой → повтор дозагружает недостающие (тот же проект и папка). Состояние `/api/data.qase_import.state`: none / running / done / changed (кейсы или решения изменились после импорта; обновление уже загруженных кейсов не поддерживается — повторная отправка заблокирована) / failed. После импорта на странице Features справа от карточки фичи — кнопка «Open in Qase ↗» (папка фичи в Qase; `jobs[].qase` в `/api/data`). Токен — только `QASE_API_TOKEN` в окружении сервера (никогда в ответах, логах, файлах); `QASE_API_URL` — для тестов с поддельным Qase.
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

## Requirements Review V2 — Stage 1: качество вопросов (2026-12-04)
План всех этапов: [REQUIREMENTS_REVIEW_V2_STAGE0.md](REQUIREMENTS_REVIEW_V2_STAGE0.md). Правила: `QA_AGENT_RULES.md` → «Requirements Review quality».
- `scripts/requirements_review.py` отклоняет новый прогон целиком (все ошибки сразу, без записи), если у вопроса: нет `title` или он совпадает с вопросом; вопрос — набор ID, а не фраза (`question_min_words`); вопрос про организацию тестирования, тестовые данные, окружения, DevOps или кейсы (`not_requirement_patterns` в `qa_config.json`); тип `missing_scenario` / `scope_clarification` / `dependency` / `risk` (оставлены только для старых записей); у источника одновременно `quote` и `visual_description`; значение из `values` не встречается в цитате/описании; у `discrepancy` меньше двух источников с цитатой/описанием, у остальных — нет источника с reference.
- Агент не может записать решение: `decision`, `decided_*`, `decision_ref`, `decision_version`, `test_update`, `needs_reconfirmation` из прогона отбрасываются; при слиянии они берутся только из реестра.
- Согласованный вопрос (resolved / accepted_risk / rejected) повторно не создаётся. Если у него изменились цитаты источников, ставится `needs_reconfirmation: true` и запись в `history` (было/стало); решение остаётся в силе.
- `lint_cases.py`: те же проверки качества для открытых записей реестра — WARN (старые записи не ломают lint).
- Copy questions / Export Questions: каждый вопрос — готовое сообщение аналитику (`L.questionMessage`): источники с цитатой или пометкой «описание макета», конфликтующие значения выделены `**…**`, ссылки, «Разница», «Вопрос», варианты («можно предложить другой»), влияние. Severity, owner, статус, fingerprint и пути к файлам не выводятся; блокирующие вопросы идут первыми.
- Ограничение: фильтр вопросов организации тестирования работает по шаблонам. Смысловую фильтрацию выполняют агент и AI Reviewer по правилам, а шаблоны ловят только явные формулировки.

## Requirements Review V2 — Stage 2: карточка вопроса и Agreed Implementation (2026-12-04)
- **Карточка** (вкладка Requirements Review → клик по строке; раскрывается отдельной строкой на всю ширину таблицы): Issue ID, User Story ID (из ID AC), тип, статус, заголовок; **Source comparison** — только источники из записи: тип, название, раздел/ID, ссылка «Open ↗» (только http/https), текст с пометкой **Quote** (дословно) или **AI description of design** (описание макета агентом, не цитата); значения из `values` выделены. Ниже — разница / чего не хватает / что неоднозначно / почему нельзя проверить (по типу), Question to BA с **⧉ Copy question** (одно готовое сообщение), Impact.
- **Agreed Implementation**: многострочное поле (пустое или из пробелов не сохраняется — кнопка неактивна, сервер отвечает 400), необязательный **Decision Reference** (ссылка или текст). **Save resolution** → `POST /api/requirements_resolution` → статус `resolved`. Сервер сам ведёт `decision_version` (+1 только при изменении текста решения; правка одной ссылки версию не меняет), `decided_at`, `decided_by: QA`, `history` (было/стало), `expected_version` защищает от перезаписи из устаревшей вкладки (409). Тест-кейсы, `review_state.json` и `cases_compact.json` не меняются.
- **Edit resolution** открывает форму с текущим решением; предыдущие версии — в «Previous decisions». Решение не удаляется при смене источников; `needs_reconfirmation` (Stage 1) снимается повторным сохранением. Правка только форматирования цитат (кавычки, пунктуация, регистр, пробелы) переподтверждения не требует.
- **test_update** — отдельное от статуса вопроса состояние применения решения к кейсам: `not_started` после нового/изменённого решения; `no_changes` — QA подтвердил кнопкой «No test changes needed» (`POST /api/requirements_test_update`, только это значение); `updating` / `updated` / `failed` зарезервированы для Stage 3 (Apply & Update Test Cases). Клиент не может выставить `test_update` / `decision_version` через `/api/requirements_issue`.
- **Human Approval Gate**: пока есть resolved-вопрос с `test_update` `not_started` / `updating` / `failed` (или хэш решения не совпадает), заблокированы Export Qase JSON (в т.ч. частичный), скачивание JSON, перевод и его скачивание, Import to Qase (сервер: 422/409). В шапке — «Blocked by Requirements Review (n)» → фильтр «Cases not updated». Старые решения без `test_update` гейт не блокируют. Кейс, изменённый после импорта, помечается «⚠ Qase copy outdated» — обновление уже импортированных кейсов не поддерживается (решение 4).
- **Affected Test Cases**: только существующие связи — `affected_test_cases` (ключи кейсов), ссылки legacy-вопроса и точное совпадение ID AC из `affected_requirements` с `source_ref` кейса (`AC-11` ≠ `AC-110`). Ключ, название, статус ревью, переход к кейсу; при отсутствии связей — пустое состояние.
- **Исправление только невалидных вопросов** (Stage 1 follow-up): `python3 scripts/requirements_review.py --input <run.json> --check` выводит все отклонённые записи сразу; достаточно исправить их в run-файле и повторить слияние — оно идемпотентно (совпавшие вопросы не дублируются, решения QA сохраняются), полный повторный анализ не нужен.
- **UI smoke baseline** (изолированная копия, данные BA-45957): Stage 1 — 9 известных падений (те же на `main`), «Footer: does not cover the end of the case» падает только при 1024 px. Stage 2 при 1440×900 — 71 passed / 6 failed, все 6 из списка Stage 1 (Import to Qase N/T, partial export, Open Questions count, Approved compact, Needs Fix available, Header counters); новых падений нет. Скриншоты карточки: `docs/screenshots/rr-v2-stage2/`.

## Requirements Review V2 — Stage 3: Apply & Update Test Cases (2026-12-04)
- **Кнопка** «Apply & Update Test Cases» в карточке (основная; «Save resolution only» осталась). Отдельный Save не нужен: решение из формы сохраняется (`save_resolution`, новая версия, статус Resolved), затем `test_update` = `updating`. Уже сохранённое решение применяется той же кнопкой. `POST /api/requirements_apply {id, decision?, decision_ref?, expected_version?}`.
- **Pipeline** (фоновый поток сервера, один запуск за раз): контекст → AI Generator (`claude -p`, без инструментов, режим BA UPDATE из `.claude/agents/test-case-generator.md` + выдержки `QA_AGENT_RULES.md`) → Python-валидация ответа (`ba_validate_generation`) → `scripts/ba_update.py lint` (как `lint_cases.py --only` по изменённым/новым; блокируют только **новые** ошибки) → AI Reviewer (отдельный tool-less вызов, BA UPDATE REVIEW из `test-case-reviewer.md`; только PASS разрешает запись) → проверка конфликтов → транзакционная запись. Цикла Generator↔Reviewer нет; при ошибке — `failed`, причина и Retry Update.
- **Контекст генератора**: вопрос с источниками, решение и его версия, связанные кейсы (issue → AC → `source_ref` → кейс; ключи `affected_test_cases`) целиком, остальные кейсы — только key/title/ac/level/suite, AC (≤300), связанные вопросы (закрытые с решениями, открытые — не решать молча). Без Coverage и `trace.json`, без регенерации набора.
- **Генератор может**: изменить кейсы, создать новые (новый ключ по шаблону фичи, не Qase ID), предложить удаление, ответить `no_changes` с обоснованием. Не может: удалять, менять ключи/AC без причины, лишние поля (`id`, `type`, `status`, поля Qase), менять решение/статусы/approval.
- **Запись** (`txn_write`): `cases_compact.json`, `output/draft/cases.json`, `review_state.json`, `output/ba_updates.json`, `work/discrepancies.json`, `output/ai_reviews.json` — сначала `*.ba-new`, копии `*.ba-bak`, журнал `output/.ba_update_txn.json`, затем `os.replace`. Сбой/падение посередине → откат (сразу или при следующем `/api/data` после перезапуска). Запуск, оставшийся в `updating` без живого потока, после рестарта становится `failed` («Update was interrupted…»).
- **Конфликты** (перед записью, под блокировкой данных): решение/версия изменились, другой `run_id`, изменились связанные вопросы, отпечатки связанных/изменяемых/предложенных к удалению кейсов, несохранённые черновики (`review_session.json`) этих кейсов, ключ нового кейса уже есть, `cases_compact.json` перегенерирован. При конфликте ничего не пишется — Retry.
- **Approval**: сбрасывается только у реально изменённых кейсов (`pending`, комментарий QA сохранён, `ba_update {issue, decision_version, run_id}`); новые — Pending; неизменённые сохраняют статус. Поля Qase, которые генератор не ведёт (status, severity, custom_fields — Case Kind, Platform …, type при том же level), берутся из старого кейса Dashboard; ключ (Qase ID) не меняется. Прежний AI-вердикт изменённых/новых кейсов заменяется вердиктом BA Update Reviewer (`source: ba_update`). `ba_updates.json` хранит before-снимок, отпечатки до/после, issue и `decision_version` для diff в Stage 4.
- **Идемпотентность**: повторный Apply для уже применённой версии (`updated`/`no_changes` с тем же хэшем решения) ничего не делает (`already: true`). Параллельные запуски → 409; во время запуска смена Workspace и `/api/requirements_test_update` для этого вопроса → 409.
- **No changes**: если AI ответил `no_changes`, карточка показывает обоснование и «Confirm: no test changes needed» (диалог подтверждения, `confirm: true`, запись в истории); до подтверждения экспорт заблокирован.
- **Удаление**: только предложение (`remove_proposals`, статус pending, причина, ссылка на вопрос и версию). Кейс остаётся в наборе; непросмотренное предложение блокирует все пути экспорта. Подтверждение/архивирование — Stage 4.
- **Gate** (Stage 2 follow-ups): блокируют `needs_reconfirmation`, `updating`, `failed`, `not_started`, предложения удаления — для export, Download, translate, `export_qase`, Qase import. Блокировка gate не помечает `export_meta` как failed. Счётчик Blocking — только открытые блокирующие вопросы.
- **Qase**: синхронизации нет; изменённые после импорта кейсы — «Qase copy outdated».
- **Переменные**: `QA_BA_TIMEOUT_S` (900), `QA_BA_MODEL` (sonnet), `QA_CLAUDE_BIN` (тесты подставляют поддельный CLI).
- **Ограничения**: Python-валидация и lint идут до Reviewer (Reviewer не тратится на невалидный ответ); предложение только удаления Reviewer не проверяет (ничего не меняется, решает QA в Stage 4); `/api/save` по-прежнему меняет только `cases.json`, поэтому `build_qase.py` затирает ручные правки Dashboard, сделанные не через BA Update (как и раньше); у BA-45957 в `cases_compact.json` нет `platform` — новый кейс без `platform` не пройдёт lint.
- **Проверка**: Python 130 + Node 35 тестов (поддельный AI: успех, новый кейс, нет связей, no_changes, неверные ответы, Reviewer/lint fail + Retry, повтор, смена решения и ручная правка во время запуска, параллельность, сбой записи, падение процесса и рестарт, `build_qase.py`, удаление и все пути экспорта). UI smoke на копии — 71/6, как Stage 2. Скриншоты: `docs/screenshots/rr-v2-stage3/`.

### Stage 3.1 — Stabilization & Data Integrity (2026-12-04)
- **Ручные правки QA**: `/api/save` пишет `output/draft/cases.json` и `work/cases_compact.json` одной транзакцией (`txn_write`, тот же `_data_lock`), конвертация — `ba_update.to_compact`. Если поле нельзя сохранить в compact без потерь → 422 «Not saved…», ничего не записано, правки остаются в форме. Сбой записи → откат обоих файлов, 500.
- **`build_qase.py`** собирает draft через `ba_update.to_draft` с прежним draft: поля только Dashboard (status, severity, Case Kind и др. custom fields, Platform) не затираются. На реальных данных BA-45957 результат идентичен текущему draft. `output/review_pending/qase_candidates.json` — служебный файл генератора, его не читает ни один путь экспорта; экспорт идёт из Dashboard draft.
- **Platform pre-check (D1)**: если у фичи нет корневого `platform` и у части кейсов нет Platform, Apply возвращает 409 до вызова AI; решение сохранено, карточка «Update blocked» со ссылками на кейсы → Test Cases → Edit → Platform. Существующие кейсы автоматически не меняются. Новый кейс без корневого platform должен взять platform существующих кейсов.
- **Reviewer scope (D2)**: findings с `blocking: false` — заметки вне обновления (старый план, другие кейсы, несвязанные документы); не блокируют, показываются в карточке «Reviewer notes outside this update». Вердикт определяют только blocking findings.
- **Impact analysis (D3)**: кандидаты = общие AC (`affected_requirements` + AC из references источников) + кейсы связанных BA-решений + совпадения терминов (≥3, без слишком общих). До 5 кандидатов идут AI целиком, остальные — компактно. AI меняет только кейсы, полученные целиком; иначе отвечает `needs_context` → один дополнительный раунд с запрошенными кейсами, затем понятная ошибка.
- **Проверка**: Python 139 / Node 36; UI smoke 71/6 (как baseline); реальный AI на изолированной копии — `docs/REQUIREMENTS_REVIEW_V2_STAGE3_REAL_AI.md` → «Stage 3.1».

### Stage 4 — QA Review, Diff & Removal Management (2026-12-04)
- **Источник данных**: только `output/ba_updates.json` (+ `work/discrepancies.json` для текста решения). `/api/data` → `ba_changes` (по ключу кейса: события `updated` / `created` / `remove_proposal`, база Diff, fingerprint, Qase ID) и `removed_cases`. В кейс ничего не пишется — fingerprint и Qase ID не меняются. Новые записи BA Update хранят `decision`, `decision_ref`, `before_approved`, `after` (у новых кейсов — `case`); старые записи Stage 3 читаются без них.
- **BA marker**: в списке (`BA · Updated / New / Removal / Kept`) и в карточке кейса (Issue ID → ссылка в Requirements Review, версия решения, QA-статус, число BA-обновлений). После Approve пометка остаётся как источник изменения.
- **Фильтр BA Changes** (`#f-ba`): All / BA changes / updated / new / awaiting QA approval / removal proposed; работает вместе с поиском, Status и Priority (`L.filterCases(..., ba)`). Фильтров Suite и Platform в списке нет и в Stage 4 не добавлялись.
- **Diff** (`logic.js`: `caseDiff`, `stepsDiff`, `textDiff`, `baDiffView`; без AI): Title, Description, Preconditions, Postconditions (пословно), Priority, Severity, Status, Type, Layer, Behavior, Automation, Flaky, Milestone, Steps type, Source / AC, Suite, Platform, Case Kind и прочие custom fields, Tags, Open questions, любые прочие поля. Шаги: added / removed / changed (пословно) / moved (перестановка через наибольшую возрастающую подпоследовательность). Переключатель Changes only / Full test case. Сравнение по умолчанию — «все BA-изменения с последней согласованной версии» (`before` последнего обновления, заставшего Approved; иначе `before` первого обновления с пояснением); в списке Compare — каждое обновление отдельно (before → after). Новый кейс — «New test case» без искусственного Before; нет снимка — понятное сообщение без Diff.
- **Карточка BA**: текст решения и версия, причина изменения, вердикт AI Reviewer (с пометкой «AI Pass is not QA approval»), неблокирующие замечания Reviewer к этому кейсу, история BA (включая решения по удалению).
- **Removal**: карточка предложения (Case ID, Qase ID, название, причина, вопрос и версия, QA-статус) → Confirm removal (диалог; `/api/ba_removal` action=confirm: draft + compact + review_state + ai_reviews + ba_updates + discrepancies history + `output/removed_cases.json` одной транзакцией `txn_write`) или Keep test case (обязательная галочка «не противоречит решению»; кейс и Approval не меняются, предложение закрыто, запись в истории). Устаревшая вкладка (другой fingerprint), несохранённый черновик кейса, идущий BA Update, повторное решение → 409. Удалённый ключ не восстанавливает `build_qase.py` (WARN) и не может быть создан BA Update заново. Массового удаления нет; в Qase ничего не удаляется. В списке — «Removed by QA (N)».
- **Gate**: дополнительно блокируют изменённые и новые кейсы BA Update без QA Approve (Needs Fix тоже блокирует). Все пути (Export Qase JSON, partial export, Download, Translation, Download Translation, Import to Qase, `/api/export`) используют один `gate_error()`.
- **Reviewer**: правило о техническом значении в Expected Result (HTTP status, WebSocket close code, состояние в БД, значение события) — способ наблюдения только из источников/контекста; не определён → вопрос организации тестирования, а не дефект кейса.
- **Проверка**: Python 147, Node 39, UI smoke 71/6 (как baseline). Скриншоты: `docs/screenshots/rr-v2-stage4/`.

## Requirements Review V2: рабочий процесс (итог Stage 5, 2026-12-04)
**Порядок.** Requirements Analysis (чат, согласование scope) → Requirements Review (`requirements_review.py --input <run.json>`; типы Discrepancy / Missing Requirement / Ambiguity / Untestable; источники User Story, Wiki и Figma равноправны, вопрос — только если источники описывают одно поведение по-разному или требования нет/оно неоднозначно/непроверяемо; вопросы об организации тестирования и окружении отклоняются) → генерация и AI-ревью кейсов → QA Review → **BA Resolution**: в карточке вопроса Copy question → ответ BA → Agreed Implementation (+ Decision Reference), версия решения и история → **BA Update**: Apply & Update Test Cases → **Diff**: BA marker, фильтр BA Changes, Changes only / Full, история обновлений → **QA Approval** изменённых и новых кейсов; Confirm removal / Keep для предложений удаления → **Translation** → **Qase Export** (JSON; импорт — отдельное решение QA).

**Human Approval Gate** (сервер, все пути: Qase JSON, Export approved, частичный экспорт, Download, Translation, Download translation, Import; CLI `dashboard_adapter.py approved` и `translate.py extract/merge`): блокирует решение BA не применённое к кейсам (`not_started` / `updating` / `failed` / другой хэш решения), `needs_reconfirmation`, нерассмотренное предложение удаления, изменённый или новый BA-кейс без Approve QA. Pending / Needs Fix / правка после Approve: кейс не входит в частичный JSON, перевод требует Approve всех кейсов, ранее собранный JSON становится устаревшим (409 при скачивании; CLI сообщает «outdated»).

**Защита от устаревшей версии.** Approve / Needs Fix передают fingerprint версии, которую видел QA, и Review Status (если правок нет); Save — base fingerprint черновика; Confirm removal / Keep — fingerprint кейса. Расхождение → 409, ничего не записано, Dashboard загружает актуальную версию; собственные несохранённые правки QA остаются в браузере с уведомлением и кнопкой Discard draft.

**Восстановление после ошибок.**
- Генератор / ревьюер / lint / Python-валидация / запись → кейсы не меняются, `test_update=failed` с причиной → Retry Update.
- Перезапуск сервера во время BA Update → обновление помечается failed («interrupted»), незавершённая запись откатывается по журналу `output/.ba_update_txn.json`.
- Ошибка записи при Save / решении / удалении → транзакция откатывается целиком, правка остаётся в форме.
- Legacy-данные без Platform → Apply блокируется до вызова AI; задать Platform в Edit → Save, затем Apply.
- AI ответил «изменений не нужно» → QA подтверждает «No test changes needed» (AI сам не закрывает решение).

**Ограничения.**
- Qase не синхронизируется: Confirm removal ничего не удаляет в Qase (Qase ID сохраняется в архиве, в том числе из журнала импорта `output/approved/qase_import.json`); обновление уже импортированных кейсов — вручную.
- Одна BA Update-задача на сервер; один проект — одна генерация.
- `output/review_pending/qase_candidates.json` пишет только `build_qase.py` (промежуточный файл генератора); ни экспорт, ни перевод, ни импорт его не читают.
- Real AI в регрессии не вызывается: сценарии BA Update проверяются подставным CLI (`QA_CLAUDE_BIN`); качество ответов реальной модели проверено в Stage 3 / 3.1.

### Stage 5 — Final Integration, Regression & Acceptance (2026-12-04)
- Защита от согласования устаревшей версии (`stale_check`, 409) для Approve / Needs Fix / Save / comment / autosave.
- Исправлено: после отклонённого Approve рабочая копия старой версии выглядела как «Unsaved changes» QA и автосохранялась как черновик — `reload()` теперь отличает собственные правки QA от устаревшей копии.
- Исправлено: Qase ID кейса, импортированного через Dashboard, не попадал в архив удаления и BA marker — `qase_id_of()` читает `output/approved/qase_import.json`.
- Исправлено: ручной путь `dashboard_adapter.py approved` / `translate.py` обходил Human Approval Gate и мог выпустить устаревший JSON (в том числе с удалённым кейсом) — `scripts/_gate_check.py` применяет правила сервера.
- Исправлено: пометка `NEEDS_CLARIFICATION` / `CONFLICT` из `ac.json.uncovered` дублировала явный вопрос Requirements Review как отдельный «Discrepancy» — скрывается, если все её AC уже в явных вопросах.
- Исправлено: при 1024 px счётчик «N/T reviewed · P%» заходил под кнопку «← Previous».
- UI smoke: разобраны 6 старых падений (устаревшие проверки и предусловия, не дефекты продукта) и 3 падения при 1024 px (проверки рассчитаны только на 3-колоночный режим); итог 81/0 на 1440×900, 1280×800, 1024×768.
- Скриншоты: `docs/screenshots/rr-v2-stage5/` (синтетическая задача SYN-90001 и копия BA-45957).

## V5: Feature card + Case properties (2026-12-04)
Только `review/static/app.js` (`renderOverview`, шапка кейса в `renderMain`, синхронизация чипов в `renderList`) и `review/static/app.css` (блок «V5 redesign» в конце). API, JSON-контракты, `server.py`, `logic.js`, Import to Qase и Requirements Review не менялись. Откат: `git revert` коммита «Dashboard V5».

| Область | Стало |
|---|---|
| Обзор фичи | Карточка: иконка, `# <название>`, «N test cases», чипы Approved / Pending / Needs Fix (клик = фильтр списка), справа Import to Qase / JSON ready / Download JSON. Подписи чипов скрываются ≤1500 px, чипы целиком ≤1366 px (счётчики остаются в нижней панели) |
| Шапка кейса (View) | Поле Title, бейдж решения QA, сетка свойств Status · Priority · Type · Level · Layer · Automation · Case Kind · Platform, теги чипами |
| Шапка кейса (Edit) | Без изменений: поля Qase и теги редактируются в `qaseFieldsEdit` / `tagsEdit` |
| Список | Выбранный кейс — акцентная рамка |

## Stage 6.1 — Fix with AI: Backend & Data Integrity (2026-12-04)

Только backend; кнопки в Dashboard — Stage 6.2. Код: `review/server.py` (блок «QA FIX»), `scripts/qa_fix.py` (контекст, проверки, промпты), тесты `review/tests/test_qa_fix.py`, `review/tests/test_qa_fix_server.py`.

**API.** `POST /api/qa_fix`:
- `{"action":"start","index","key","base_fingerprint","comment","case"?,"request_id"?}` — Save + Fix with AI. Сначала `save_case` (тот же код, что `/api/save`) сохраняет правки и комментарий; ошибка Save → AI не вызывается (`saved:false, ai_called:false`).
- `{"action":"retry","index","key","base_fingerprint","run_id"}` — новая попытка failed / conflict-запуска на текущей сохранённой версии и текущем комментарии QA (`attempt`+1, `retry_of`).
- `{"action":"cancel","run_id"}` — закрыть failed / conflict (`cancelled`): кейс, ручные правки и Approval не меняются.
- `GET /api/qa_fix[?key=K]` → `{running, latest{key:run}, unresolved[], gate[], runs[]}`; `/api/data` → `qa_fix` (без `runs`). `ba_update.running` запуск QA FIX не показывает.

**Статусы** (`status` + отдельная `phase`; не QA Review Status и не Qase Status): `running` (phase `generating` → `validating` → `reviewing` → `saving`), `completed`, `partial` (часть комментария в `unapplied`, валидная часть записана), `no_changes` (ничего не пишется, Approval не сбрасывается), `conflict` (ничего не пишется, причина в `errors`), `failed` (Retry / Cancel), `cancelled`.

**Поток.** save_case → `qa_fix.py context` (кейс, его AC, строки требования, решения BA, заголовки других кейсов) → Generator `QA_FIX` → `qa_fix.py validate` (scope, защищённые key / ac / suite / work_item, enum, open questions) → `ba_update.py lint` только этого кейса (старые ошибки других кейсов не блокируют) → Reviewer `QA_FIX_REVIEW`, если изменилось что-то кроме Priority / тегов → под `_data_lock` повторная проверка (fingerprint кейса, черновик в сессии, комментарий QA, подпись решений Requirements Review по тем же AC / кейсу, хэши `work/ac.json` / `req_numbered.md`, запись кейса в `cases_compact.json`, `removed_cases.json`) → `txn_write` (cases.json, cases_compact.json, review_state.json, ai_reviews.json, qa_fixes.json). Изменённый кейс → Pending + пометка `review_state.qa_fix` (снимает только Approve; Save и Needs Fix её сохраняют).

**Блокировки.** Один слот с BA Update: два QA FIX одновременно и QA FIX во время BA Update (и наоборот) → 409; переключение фичи заблокировано. Повтор запроса с тем же `request_id` или повторный Fix с тем же комментарием на уже обработанной версии возвращает прежний запуск без вызова AI.

**Gate** (`requirements_gate()` → все пути: `/api/export`, `/api/export_qase`, `/api/export/download`, `/api/translate`, `/api/translate/download`, `/api/qase/import`, CLI `dashboard_adapter.py approved`, `translate.py extract/merge`): идёт Fix with AI; failed / conflict без Retry / Cancel; кейс изменён AI и не Approved (включая Needs Fix). `no_changes` и `cancelled` не блокируют. Ранее собранный экспорт после изменения кейса считается устаревшим (`outdated`).

**История** `output/qa_fixes.json` → `runs[]`: run_id, key, comment, before / after (кейс Dashboard), base / after fingerprint, changed_fields, applied / unapplied / closed_questions / conflicts, generator, reviewer (или `skipped`), status, phase / error_phase, started / finished, duration_s, ai_calls, usage (токены) и cost_usd — если CLI их вернул, errors (без сырого вывода CLI), attempt / retry_of / resolution. Хранится до 500 запусков.

**Перезапуск.** При старте сервера и на `/api/data`: незавершённая транзакция откатывается по журналу, запуск `running` → `failed` (`interrupted: true`, Retry / Cancel). AI автоматически повторно не вызывается.

**Промпты.** `scripts/qa_fix.py prompt` (BA Update и QA FIX): общие правила агента + раздел только выбранного режима + выдержка QA_AGENT_RULES.md; блоки файлового режима (Workspace / Read / review.md / «Reply ≤10 lines») не передаются. Размер системного промпта: BA_UPDATE_GENERATOR 27 737 → 18 119 симв., BA_UPDATE_REVIEWER 25 148 → 17 103, QA_FIX 27 721 → 18 743, QA_FIX_REVIEW 25 147 → 16 681.

**Ограничения.** Cancel только после ошибки (не прерывает идущий вызов AI). Retry берёт текущий сохранённый комментарий QA. Тот же комментарий на уже исправленной версии повторно не отправляется — для нового прохода измените комментарий. `qa_fixes.json` растёт до 500 записей (ротация по старым).

Тесты: `unittest` 214/214, `node --test` 41/41, `ui_smoke.js` 81/81 (копия данных, порт 8768, AI — заглушка).


## Stage 6.2 — Fix with AI: Dashboard UI (2026-12-04)

UI поверх backend Stage 6.1; новых страниц, сервисов и агентов нет. Код: `review/static/app.js` (блок «Fix with AI»), `review/static/logic.js` (`qaFixCheck`, `qaFixView`, `qaFixRetryInfo`, `qaFixMarker`, `gateSummary` — без DOM, тесты в `logic.test.mjs`), `review/static/app.css` (`.qf-*`). Backend: `force` для осознанного повторного запуска с тем же комментарием, `already.reason` (`request_id` / `same_comment`), `history` в `/api/data → qa_fix` — краткие строки без before/after (полные запуски: `GET /api/qa_fix?key=`).

**Сценарий QA.** Review → QA Comment → **Fix with AI** (подсказка «AI will update only the current test case. Manual changes will be saved first.»). Один запрос `POST /api/qa_fix` сам сохраняет ручные правки и комментарий (отдельного Save нет), затем AI. После запроса локальная копия, серверный черновик и браузерная копия кейса удаляются — устаревшего autosave нет. Кнопка доступна только при непустом комментарии ≤ 2000 символов и без конфликтующих операций (Fix with AI / BA Update, незакрытый failed/conflict этого кейса, устаревшая версия).

**Во время работы** — только реальные фазы backend (Generating changes → Validating test case → AI Review → Saving result), без процентов. Для этого кейса заблокированы Save, Needs Fix, Approve, Edit, ввод комментария и повторный запуск; другие кейсы открываются, Fix with AI для них недоступен. Состояние берётся с сервера — переживает переход между кейсами и обновление страницы (опрос каждые 1,5 с, обновляются только панель, список и кнопки).

**Результаты** (панель под QA Comment): completed — число изменённых полей и шагов (changed / added / removed / moved), Reviewer или «AI Reviewer not required», QA-статус Pending, **View changes**; partial — Applied / Unapplied с причинами; no_changes — причина от backend, без Diff и без сброса Approval; failed / conflict — что случилось (без traceback), сохранены ли ручные правки и изменения AI (AI — нет), конфликты с AC, **Retry** (показывает комментарий, который уйдёт, и что он отличается от прошлой попытки; при несохранённом новом тексте предупреждает) и **Cancel** (закрывает запуск; кейс, правки и QA-решение не меняются, прежний Approve не восстанавливается).

**Diff** — `caseDiff(before, after)` существующим рендером (Changes only / Full test case). `before` — версия после ручного сохранения, поэтому ручные правки в Diff AI не попадают.

**QA Fix History** — карточка в Review Insights: дата, комментарий, результат, поля/шаги, applied/unapplied, Reviewer, длительность, View changes; в Details — run, попытка, AI calls, tokens, cost. Отдельно от BA Update.

**Отметка в списке** — из истории: `AI fixing…`, `AI Fix · Failed` / `AI Fix · Conflict`, `AI Fixed · Pending Review` (пометка `review_state.qa_fix`, до Approve), `AI Fixed` (после Approve). Fingerprint и Qase ID не меняются.

**Gate** — pill «Export blocked: <первая группа> +N (n)» (≤ 1280 px — «Export blocked (n)»); в подсказке причины по группам: AI fix in progress, Requirements conflict, AI fix failed, QA approval required, BA Update review, Requirements Review. Клик ведёт к кейсу, если причины только QA FIX, иначе — в Requirements Review.

**Проверка UI (только изолированная копия, mock AI).** `review/tests/qf_smoke.js` (81 проверка; кейсы 3–9) запускается в Dashboard копии с `QA_CLAUDE_BIN=<копия>/review/tests/qf_mock_claude.py` — mock выбирает сценарий по метке в комментарии: `[fail]`, `[conflict]`, `[none]`, `[partial]`, `[prio]`, `[slow]`, иначе completed. `qf_smoke.js` и `ui_smoke.js` запускать каждый на **свежей** копии: оба меняют решения и данные, остатки одного ломают ожидания другого. Реальный AI в 6.2 не вызывался — проверка качества реальных ответов отложена на 6.4.


## Stage 6.3 — Fix with AI: Final Regression & Integration (2026-12-04)

Новой функциональности нет: интеграционная проверка, исправление найденных дефектов, стабилизация тестов. Реальный AI и Qase API не вызывались.

**Исправленные дефекты.**
- High: Approve / Needs Fix (`POST /api/decision`) для кейса, по которому идёт Fix with AI, теперь → 409. Раньше результат AI молча заменял решение QA на Pending.
- Medium: таймаут Claude CLI (`QA_BA_TIMEOUT_S`) возвращал в ошибке полную команду с системным промптом. Теперь — короткое `... did not answer within N s (timeout)`; ничего не записывается, доступны Retry / Cancel.
- Low: в футере при 1024 px длинный текст save-state налезал на кнопки (`.ab-left` в `app.css`); длинный комментарий QA дублировался в панели failed (теперь обрезан до 3 строк с полным текстом в подсказке, Retry пишет «Retry will send the same QA comment», если комментарий не менялся).

**UI.** Итог запуска — `qaFixSummary()` в `logic.js`: только ненулевые счётчики (`1 step updated · 1 step added`), иначе «No changes required». Для partial — отдельная pill «N request(s) not applied» и блок Unapplied.

**Совместимость BA Update ↔ QA FIX** (`review/tests/test_qa_fix_integration.py`): каждое изменение берёт текущую версию кейса; BA после QA и QA после BA на одном шаге не теряют правок; открытый вопрос BA — только контекст (AI не может его закрыть); согласованное решение BA попадает в контекст; комментарий QA, противоречащий решению BA, ничего не меняет (conflict / no_changes); изменение требований или решения BA во время запуска → `conflict`, ничего не записывается. Истории BA Update и QA FIX раздельны.

**Gate.** Несколько причин одновременно; снятие одной (Cancel, Keep removal, Approve) оставляет остальные; AI Reviewer PASS ≠ QA Approval; ранее собранный экспорт после изменения кейса — `outdated`.

**Восстановление.** Mock-сценарии: invalid JSON, пустой ответ, ошибка CLI Generator / Reviewer, Reviewer NEEDS_FIX, lint, изменение защищённых полей (key / ac), таймаут, перезапуск сервера во время Generator / Reviewer / записи (откат по журналу, `failed` + `interrupted`, ручные правки сохранены, Retry / Cancel, AI повторно сам не вызывается).

**Тесты.**
- `review/tests/test_qa_fix_integration.py` — полный цикл из 18 шагов (генерация → RR → BA Update → Diff → Approve → ручная правка → Fix with AI → BA Update v2 → повторный Fix → Approve → перевод → Qase JSON RU/EN → `validate_qase_cases.py` → CLI adapter) и матрица BA/QA, gate, ошибки.
- Синхронизация «во время запуска» детерминированная: заглушка CLI в `test_qa_fix_server.py` ждёт файл `hold_<role>` и пишет `held_<role>` (`self.hold()`, `self.held()`, `self.release()`); фиксированных `sleep` нет.
- `qf_smoke.js` (83 проверки) и `ui_smoke.js` (81) проверены при 1440×900, 1280×800, 1024×768 — каждый прогон на свежей копии.

Запуск: `python3 -m unittest discover -s review/tests`, `node --test review/tests/*.test.mjs` (Node 22 не принимает каталог); Dashboard — `python3 review/server.py` (UI-smoke — только на копии, порт 8768).

**Ограничения, остающиеся на 6.4.** Качество реальных ответов AI, время и стоимость реального вызова не измерены; Cancel не прерывает идущий вызов AI; `qa_fixes.json` хранит до 500 запусков.


## Stage 6.4 — Fix with AI: Real AI Pilot (2026-12-04)

Пилот с реальным Claude CLI (`sonnet`) на изолированной копии проекта (отдельный порт), реальные `work/` и `output/` не использовались. Данные **полностью синтетические**: требование «Proof of Address → Other» в духе Sumsub KYC, 5 кейсов и 2 решения BA написаны для пилота (реальные требования Sumsub не отправлялись — нет подтверждённого разрешения на их обработку внешним AI). Лимит — 12 реальных вызовов (обёртка над CLI прерывала бы 13-й), бюджет $1.50.

**Результат:** 5 сценариев + no_changes + дубль `request_id` + перевод; 12 вызовов, **$0.352** по `total_cost_usd` CLI (Fix with AI $0.312, перевод EN $0.040). Средняя длительность Fix with AI 15.0 с (медиана 18.9 с); без Reviewer ~6–9 с, с Reviewer ~19–23 с. Средняя стоимость исправления $0.045.

| Сценарий | Итог | Вызовы | Комментарий |
|---|---|---|---|
| Priority → High | completed | 1 | только Priority, Reviewer пропущен |
| Разделить сложный шаг | completed | 2 | 2 шага → 5, данные и проверки сохранены, Reviewer PASS |
| Уточнить ER по AC и решению BA | failed → Retry → completed | 2 + 2 | 1-я попытка: AI перенёс из решения BA ненаблюдаемую проверку логов, Reviewer NEEDS_FIX, ничего не записано; после уточнения комментария — PASS |
| Partial (шаг + Severity + текст ошибки) | partial | 2 | Severity → unsupported_field, текст ошибки → missing_information, ничего не выдумано |
| Комментарий против решения BA | conflict | 1 | ссылка на AC и REQ, кейс и Approve не изменены |
| no_changes | no_changes | 1 | Approve и fingerprint сохранены |
| Тот же `request_id` | прежний запуск | 0 | AI не вызывался |

**Исправлено:** токены в истории QA FIX считались только по полю `usage` (основная модель), а CLI в каждом вызове использует ещё вспомогательную модель — теперь токены суммируются по `modelUsage` (как и `total_cost_usd`), при его отсутствии — прежнее поле `usage`. Тест: `test_tokens_count_every_model_of_the_cli_call`.

**Наблюдения (не дефекты Fix with AI):** Qase ID в черновиках не хранится (появляется только при импорте) — проверка Qase ID в пилоте N/A. Блок Evidence · Linked requirements распознаёт только AC вида `…AC-NN`; при ID вида `G-01` / `SK-05` показывает 0 (существовало до Stage 6). Пословный Diff длинного Action читается тяжело, но корректен.

**Ограничения:** качество измерено на одном синтетическом наборе из 5 кейсов; сравнения со старым (полным) системным промптом не проводилось; Fix with AI требует входа в отдельный Claude CLI (`claude` → `/login`; `claude auth status` → `loggedIn: true`) — вход приложения Claude на него не распространяется.

## Requirements Review: только находки анализа требований (2026-12-05)

**Проблема.** Для фичи без прогона Requirements Review страница показывала `open_questions` тест-кейсов как находки: тип угадывался по тексту (почти всегда Ambiguity), severity — minor, источники — регуляркой по тексту (обычно пусто). На US-44378 так получилось 24 «находки» из 29 заметок кейсов при пустом `discrepancies.json`.

**Что показывает страница теперь.**
- Находки = записи `work/discrepancies.json` + пометки `CONFLICT` / `NEEDS_CLARIFICATION` из `ac.json.uncovered`. Тип такой пометки — из маркера (CONFLICT → Discrepancy, иначе Ambiguity), severity не назначается («—»). `open_questions` кейсов остаются в кейсах (счётчик Questions) и не попадают ни в список, ни в счётчик вкладки, ни в Copy / Export Questions.
- Строка прогона из `discrepancies.json → analysis`: «Last run DD.MM.YYYY · N findings» или «Requirements Review not run for this feature». Прогон с нулём находок отличается от отсутствия прогона.
- **Source coverage** (`/api/data.source_coverage` ← `work/source_registry.json`, только чтение): Read / Unavailable / Skipped; недоступные источники — ограничения анализа с причиной и решением QA, не находки.
- Фильтры двумя группами Status / Type (один сохраняемый ключ `kind` — старые значения работают). Подпись `Blocking` вместо `blocks development`. Один чип источника на тип со счётчиком (Wiki ×3). У записей из `ac.json` вместо блока решения — пояснение, что решение фиксируется после прогона Review.
- Ссылка на находку в блоке Fix with AI ищется по точному ID (`REQ-001` ≠ `REQ-0010`).
- `lint_cases.py`: WARN, если кейсы есть, а в `discrepancies.json` нет блока `analysis` (прогон не выполнялся). Отсутствие файла по-прежнему сообщается отдельной строкой.

**Не меняется:** схема `discrepancies.json`, `requirements_review.py`, карточка явной находки, Agreed Implementation, Human Approval Gate (он и раньше учитывал только записи реестра).

**Проверено:** `node --test` 52/52, `unittest` 235/235. Браузер, копии данных (порт 8768): US-44378 с 6 находками и с пустым реестром; старая задача (архив RP-47491, без прогона, 1 CONFLICT в `ac.json`) — плашка «not run», C7 как Discrepancy «—», заметки кейсов не показываются; 1024 px без горизонтальной прокрутки. `ui_smoke.js` на свежей копии US-44378: 63 прошли, 2 упали (`Review: Pending without comment is compact`, затем исключение `no [data-act=cmt-open]`) — **так же на коде до изменения** (коммит 84547f2), т. е. существующий дефект теста/блока QA Comment; проверки после исключения (Header V2 counters, XSS) в этом прогоне не выполнились.

**Отложено:** происхождение AC (`origin` в `ac.json`: Story AC / Story TODO / Wiki-раздел) — меняет контракт генератора, отдельная задача.


## Генерация полного набора порциями (2026-12-06)

Полная спецификация — `docs/BATCH_GENERATION_SPEC.md`. Коротко для работы с Dashboard:

- **Количество кейсов не ограничено.** Правила «5–8 кейсов» и порога `flat_max_cases` больше нет: число кейсов определяется покрытием AC, потоков, рисков и состояний; кейс = одна самостоятельная цель, завершённый сценарий. `limits.batch_size` — только размер внутренней порции одного вызова модели.
- **Поток:** анализ требований (как раньше) → `scripts/batch_gen.py plan` → QA один раз подтверждает весь план в чате (`approve --via chat --quote …`) → `run` (порции, сборка, lint, `build_qase.py`, ревью проходами, один раунд исправлений) → ревью в Dashboard → экспорт → перевод → импорт. Между порциями вопросов нет. Прерванный `run` продолжается повторным `run`; принятые порции не перегенерируются.
- **Аренда данных фичи** (`work/generation/lease.json`): пока драйвер работает, Dashboard не пишет данные этой фичи — Save, Approve/Needs Fix, комментарий, BA Update, Fix with AI, экспорт, перевод, импорт и удаление фичи получают отказ 409 с причиной («The feature data is in use by batch test case generation…»), данные не меняются. Обратно: пока в Dashboard идёт BA Update, Fix with AI, перевод или импорт, драйвер, `build_qase.py`, `requirements_review.py` и `prepare.py` отказываются работать. Автосохранение черновика не блокируется (оно пишет только `review_session.json`). Аренда упавшего драйвера сама не снимается: `batch_gen.py lease status` / `lease recover`; аренду упавшего Dashboard сервер снимает сам при следующем запросе, если процесс-владелец точно завершён.
- **Что видно в Dashboard:**
  - строка под шапкой фичи: **Working folder** (ID рабочей папки и её название; пометка, если название взято из `suite_path`), **suite_path** с пометкой «working folder only, not created in Qase», **Qase folder** — планируемая `Feature Testing — In Progress / <ID> | <Фича>` (название подтверждается в окне Import to Qase) или фактическая со ссылкой после импорта;
  - там же прогресс генерации: состояние, подтверждение плана (время и способ, или «устарело»), пункты, порции (готово / идёт / ошибка / заблокировано), что выполняется сейчас, и список причин, почему ревью, экспорт, перевод и импорт недоступны;
  - заголовки групп в списке кейсов — путь назначения в Qase: `<папка фичи> / <case.suite>` (полный путь — в подсказке);
  - карточка на странице Features: значок генерации (Generated n/n, Generating, Plan awaits approval, Generation failed/blocked) и строка «Working folder · Qase: …».
- **Экспорт** набора, собранного драйвером, готов только если генерация в `ready`, подтверждение плана действительно и `cases_compact.json` собран драйвером или изменён только через Dashboard (Save, BA Update, Fix with AI — такие записи отмечаются в `work/generation/compact_edits.json` той же транзакцией). Изменение файла вручную делает экспорт недоступным с причиной.
- Фичи без `work/generation/` (созданные раньше) работают как прежде.
- Не проверено реальной моделью: качество плана и кейсов, подбор `batch_size`. Чтение изображений через `--restricted --tools Read` проверено одним вызовом на простом тестовом изображении (P-14, 2026-12-06). Тесты используют подставной Claude CLI и FakeQase.

## Общие данные для git worktree (2026-12-09)

Проблема: `jobs/`, `output/`, `knowledge/`, `requirements/<TASK>/` не хранятся в git. Фича, созданная в worktree (`.claude/worktrees/...`), оставалась только там: Dashboard из основной папки её не видел, Dashboard из worktree не видел прежние фичи, а при слиянии в main данные не переносились.

Решение: `scripts/shared_data.py`. В linked worktree эти папки (и не отслеживаемые git папки задач `requirements/<TASK>/`) заменяются символическими ссылками на папки основного checkout. Запускается автоматически: хук SessionStart (`.claude/settings.json`), импорт `scripts/_common.py`, старт `review/server.py`, `requirements_review.py`, `wiki_kb.py`, `kb_extract.py`, `ado_images.py`. В основном checkout ничего не делает.

- Данные, уже созданные в worktree, переносятся в основную папку без потерь: отсутствующие там файлы переносятся, одинаковые удаляются, отличающиеся остаются в версии основной папки, а версия worktree сохраняется в `_backups/worktree-merge-<время>/`.
- Папки задач `requirements/<TASK>/` с файлами в git не трогаются (остаются в ветке).
- Ссылки игнорируются git (`.gitignore`: `/jobs`, `/output`, `/knowledge`, `/work_archive`, `requirements/*`).
- Проверка: `python3 scripts/shared_data.py --check`; отключение: `QA_SHARED_DATA=0`; другая папка данных: `QA_SHARED_ROOT=<путь>`.
- Dashboard можно запускать из любой рабочей копии — список фич один и тот же. Одновременно работает только один сервер (порт 8765).

Тесты: `python3 -m unittest discover -s review/tests -p 'test_shared_data.py'` (временный git-репозиторий с worktree).

## Инварианты при изменении кода Dashboard

- `review/static/logic.js` содержит чистую логику без DOM. Функция `validCase()` в ней должна совпадать с `valid_case()` в `review/server.py`; меняйте обе реализации в одном изменении.
- `review/server.py` не должен импортировать `qa_fix` в свой процесс. Запускайте `scripts/qa_fix.py` как отдельный CLI: импортируемый `_common` разбирает аргументы процесса и `--job`.
- Не переименовывайте заголовки режимов в `.claude/agents/*.md` вида `<NAME> mode (`. Сборщик промпта находит эти секции по такому формату.
- Политика изменения Dashboard, изолированного запуска UI smoke-тестов и защиты от устаревших версий описана выше в разделах «Тесты» и «Ограничения и риски».


## Fix all with AI и лоадер обновления кейсов (2026-12-09)
- **Когда видна кнопка.** Pending = 0 и есть кейсы в Needs Fix → в панели действий после Approve & Next появляется кнопка «✦ Fix all with AI (N)» (Approve & Next остаётся). Пока у текущего кейса есть несохранённые правки, остаётся Approve & Next.
- **Запуск.** Несохранённые правки нужно сохранить. У каждого кейса Needs Fix должен быть сохранённый QA-комментарий — иначе диалог покажет список и откроет первый кейс без комментария. Подтверждение показывает кейсы и их комментарии.
- **Сервер.** `qa_batch_start` (review/server.py) проверяет: нет другой операции (BA Update, Fix with AI, перевод, импорт), Pending = 0, список ключей совпадает с вкладкой (`stale`), комментарии есть (`missing_comment`). Поток `_qa_batch_worker` вызывает для каждого кейса обычный `qa_fix_action(start)` с `request_id=<batch_id>:<key>` и ждёт окончания. Пока пакет идёт, `busy_operation()` = «Fix all with AI» (смена фичи, Stop, Restart запрещены), ручной Fix with AI отклоняется, Gate содержит «Fix all with AI is running».
- **Лоадер.** `#qb-overlay` блокирует страницу: кейс X из N, фаза текущего кейса, статус каждого, время, «Stop after this test case». Для Apply & Update Test Cases — `#ba-overlay` с шагами Preparing → Generator → Validation → Reviewer → Saving.
- **После окончания.** Страница перезагружает данные, ставит фильтр Pending и открывает первый изменённый кейс (для Apply & Update — переключается на Test Cases). Итог-карточка: изменённые / без изменений / ошибки, кнопки Close и Review. Решения QA не меняются автоматически: изменённые кейсы в Pending до Approve.
- Тесты: `python3 -m unittest discover -s review/tests -p 'test_qa_fix_batch.py'`.
