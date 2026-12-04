# Requirements Review V2 — Stage 0: архитектура и план

Дата: 2026-12-04. Статус: **план, ждёт согласования**. Код не менялся.

Анализ выполнен по `main` @ `7014e3b` (Remove Requirements Coverage). Этот worktree стоит на `a233285` — на 8 коммитов позади (нет удаления Coverage, сьютов, Import to Qase, Platform). Перед реализацией его нужно перевести на `main` (fast-forward, worktree чистый).

---

## 1. Architecture Review — как устроено сейчас

**Данные фичи** (`work/` + `output/`, или `jobs/<ID>/…`):

| Файл | Кто пишет | Роль |
|---|---|---|
| `work/ac.json` | Generator | AC с дословными цитатами; lint проверяет цитаты и «AC без кейса» |
| `work/cases_compact.json` | Generator | Исходник кейсов (compact). Его проверяет `lint_cases.py` |
| `output/draft/cases.json` | `build_qase.py`, Dashboard `/api/save` | Кейсы в формате Qase + `case_key`, `source_ref`, `open_questions`, `suite`. **Рабочая копия для ревью** |
| `output/review_state.json` | Dashboard `/api/decision`, `/api/save`, `/api/comment` | Решения QA по `case_key`: `status`, `comment`, `fingerprint`, `edited` |
| `output/review_session.json` | Dashboard autosave / pause | Черновики, пауза. Не решения |
| `work/discrepancies.json` | `requirements_review.py` (агент), `/api/requirements_issue` (QA) | Реестр Requirements Review, схема v2 |
| `work/ai_review.json` → `ai_reviews` | Reviewer → `reviewer_to_dashboard.py` | Вердикт AI по кейсу, отдельно от решения QA |
| `output/approved/*` | `/api/export_qase`, translate, import | Qase JSON, перевод, состояние импорта |

**Requirements Review issues**: Generator (или режим Review Only) пишет `work/requirements_review_run.json` → `requirements_review.py` сливает в `discrepancies.json` по `stable_fingerprint` (источники + AC, иначе текст вопроса). Человеческие поля (`status, severity, blocks_development, decision, decided_by, decided_at, owner_roles`) при слиянии сохраняются, старые вопросы не удаляются. `prepare.py --job` переносит реестр в новый пакет.

**Вопросы и ответы**: ответ QA сохраняется в `issue.decision` через `/api/requirements_issue`; `server.py` валидирует (resolved/accepted_risk/rejected требуют decision) и пишет `history` с `from/to` по severity/status/owner/decision. Legacy-вопросы из `open_questions` кейсов (`C1…C11` у BA-45957) показываются, но редактировать их нельзя (`explicit:false`).

**Связь требований с кейсами**: `case.source_ref` = `US46000-AC-01: L047; …` (строит `build_qase.py` из compact `ac`), `issue.affected_requirements` (AC ID), `issue.affected_test_cases` (ключи), ID вопроса в тексте `open_questions` (`C6 …`). Coverage-матрицы в `main` уже нет.

**Сохранение кейсов**: `/api/save` заменяет кейс в `cases.json` целиком; если `case_fingerprint` изменился — запись в `review_state` становится `{status:'pending', edited:true}`.

**Content fingerprint**: `case_fingerprint(case)` = SHA-256 всего кейса без `case_key, ai_review, reviewer_notes`. `effective_review()` показывает Approved только при совпадении fingerprint, иначе Pending.

**Блокировка экспорта**: `/api/export_qase` собирает JSON только из Approved и валидных кейсов (частичный экспорт разрешён). Перевод (`/api/translate`) и Import to Qase требуют **все** кейсы Approved; устаревание определяется `export_fingerprint` (кейсы + решения). Импорт хранит Qase ID каждого кейса и не создаёт дублей при повторе.

**AI Fix**: в Dashboard **его нет**. Needs Fix — только статус и комментарий. Исправление делает Generator в FIX mode, запущенный оркестратором из чата (≤1 раунд). Единственный AI-вызов из Dashboard — перевод: фоновый поток → `claude -p` (CLI, `--tools ''`, `--strict-mcp-config`, JSON на вход/выход) → Python-проверки → состояние в `translate_meta.json`; прерывание при рестарте определяется как `failed`. Тесты подменяют CLI через `QA_CLAUDE_BIN` (fake claude).

**Зависимости после удаления Coverage** (в `main`): остались `/api/data.requirements` (AC для Evidence, BA/US ID в шапке, legacy-конфликты из `ac.json.uncovered`), lint ERROR «AC без кейса и без uncovered», `ac.json`. `trace.json` не пишется. Хвостов Coverage в UI/агентах `main` нет; в этом worktree они есть, пока он не переведён на `main`.

## 2. Что уже реализовано и не требует разработки

- Таблица Requirements Review: ID, Question, Type, Severity, Owner, Status, Sources; фильтры-чипы, поиск, счётчики (Total/Open/Blocking/Resolved).
- Раскрывающаяся карточка: Context, Evidence по источникам (тип, название, reference, версия, `quote` **или** `visual_description` — то есть разделение «цитата / описание дизайна» уже есть в схеме), Impact, Possible Options.
- Copy questions / Export Questions (Markdown, только открытые).
- Сохранение decision + статус, валидация пустого решения для Resolved, история изменений решения.
- Слияние прогонов без потери решений QA и без удаления вопросов; повторный прогон не создаёт уже известный вопрос заново (тот же fingerprint).
- Типы `discrepancy / missing_requirement / ambiguity / untestable_requirement` (+4 дополнительных), severity `blocking/major/minor` и отдельный флаг `blocks_development`.
- Approval по fingerprint, флаг `edited`, автосохранение, пауза, standby/restart, фоновый CLI-воркер с обработкой прерывания, fake-CLI в тестах.
- Ручной экспорт/импорт в Qase только по подтверждению; Qase ID сохраняются; Requirements Coverage уже удалён (в `main`).

## 3. Dependency Analysis — что затрагивает новая функция

1. **Два представления кейсов.** Lint работает по `cases_compact.json`, ревью — по `cases.json`. Правки Dashboard в compact не попадают, а `build_qase.py` перезаписывает `cases.json` (известное ограничение). BA Update, записанный только в `cases.json`, пропадёт при следующем `build_qase.py`.
2. **`/api/decision` перезаписывает запись решения целиком** (`status, comment, fingerprint, edited`) — новое поле «BA» потеряется без доработки.
3. **AI Reviewer и Generator — субагенты с инструментами**, вызываются из чата. Из Dashboard их можно вызвать только через CLI.
4. **Import to Qase не умеет обновлять кейсы**: кейс с `id` или изменённый после импорта — отказ («Updating imported cases is not supported yet»). `dashboard_adapter.py approved` сохраняет `id` только у ключей `QASE-<id>`; ID из `qase_import.json` в экспорт не подставляются.
5. **Удаления кейса в Dashboard нет** — механизм архивирования придётся добавить (минимальный, по образцу `_trash` у job).
6. **Реальные данные**: у BA-45957 реестр `work/discrepancies.json` пуст, вопросы C1–C11 живут в `open_questions` кейсов (legacy). Для проверки на реальных сценариях их нужно сначала перенести в реестр агентом (на изолированной копии).

## 4. Переиспользуемые компоненты

| Нужно | Переиспользуем |
|---|---|
| Хранение BA Resolution | `issue.decision`, `decided_at`, `decided_by`, `history` в `discrepancies.json`; `/api/requirements_issue` и его валидация |
| Сохранность решений при повторном анализе | `requirements_review.py merge` + `HUMAN_FIELDS` (дополнить новыми полями) |
| AI-вызов из Dashboard | Паттерн перевода: поток + `claude_bin()` + `claude -p` без инструментов + JSON + meta-состояние + детекция прерывания. `_claude_translate` обобщается в `claude_json(system_prompt, payload)` |
| Правила обновления кейсов | `test-case-generator.md` — новый раздел **BA UPDATE** внутри FIX mode (один механизм исправления, источник: QA Feedback или BA Resolution). Тело файла передаётся как system prompt |
| AI Review после обновления | `test-case-reviewer.md` (режим `--only`), результат пишется в существующий `ai_reviews` |
| Валидация | `valid_case()` + `lint_cases.py --only <keys>` + `validate_qase_cases` (в экспорте, как сейчас) |
| Сброс Approval | `case_fingerprint` / `effective_review` — изменённый кейс сам становится Pending; незатронутые не трогаются |
| Affected Test Cases | `source_ref` × `affected_requirements`, `affected_test_cases`, ID вопроса в `open_questions`, BA-метки прошлых решений |
| Блокировка экспорта | `start_translation`, `start_qase_import`, `build_qase_export` — добавить одну функцию `ba_blockers()` |
| Тесты | `test_server.py` с fake CLI (`QA_CLAUDE_BIN`, `FAKE_CLAUDE_MODE`), `logic.test.mjs`, `ui_smoke.js` |

Новых агентов, сервисов, очередей нет.

## 5. Минимальная структура хранения

**BA Resolution — в существующем issue** (`discrepancies.json`), новые поля помечены ★:

```json
{
  "id": "REQ-006", "status": "resolved",
  "decision": "После успешного сброса пароля отображается Password changed. Через 10 секунд клиент перенаправляется на Sign In.",
  "decision_ref": "https://…/comment/123",           // ★ необязательно
  "decision_version": 2,                              // ★ +1 при каждом Apply с новым текстом
  "decided_at": "2026-12-04T15:10:00", "decided_by": "QA",
  "history": [ {"at": "…", "source": "qa", "changes": {"decision": {"from": "…", "to": "…"}}} ],
  "needs_reconfirmation": false,                      // ★ источники изменились после решения
  "test_update": {                                    // ★ отдельное техническое состояние
    "state": "not_started|updating|updated|no_changes|failed",
    "decision_version": 2, "decision_hash": "sha256…",
    "started_at": "…", "finished_at": "…", "error": null,
    "updated": ["COMP-E2E-005"], "created": [], "removal_suggested": ["COMP-MOB-010"], "unchanged": ["COMP-MGR-001"]
  }
}
```

Предыдущие версии решения уже сохраняются в `history` (from/to) — отдельная версионность не нужна.

**BA-метка и Diff кейса** — новый файл `output/ba_updates.json` (по job). Отдельный файл нужен, потому что любое поле внутри кейса меняет его fingerprint, а в `review_state.json` хранятся решения QA:

```json
{
  "cases": {
    "COMP-E2E-005": [
      {"issue": "REQ-006", "decision_version": 2, "at": "…", "kind": "updated",
       "reason": "Редирект на Sign In через 10 секунд (REQ-006)",
       "before": { …кейс до изменения… }, "after_fingerprint": "sha256…"}
    ]
  },
  "removals": [
    {"case_key": "COMP-MOB-010", "issue": "REQ-006", "reason": "…", "state": "pending|confirmed|rejected", "at": "…"}
  ]
}
```

- Diff = сравнение `before` с текущим кейсом (фактические данные, не текст AI). Чистая функция `caseDiff()` в `logic.js` (тестируется в Node): поля, добавленные/удалённые шаги, изменённые Expected Results.
- В `review_state.json` к записи кейса добавляется `ba: ["REQ-006"]`; `/api/decision` и `/api/save` переносят это поле, поэтому после Approve остаётся «Approved · BA».
- Удалённые по подтверждению QA кейсы переносятся в `output/removed_cases.json` (архив, без физического удаления, в Qase ничего не уходит).

## 6. Apply & Update Test Cases — поток

`POST /api/ba_apply {issue_id, decision, decision_ref, base_version}` (синхронная часть, мгновенно):

1. Проверка: decision не пустой после trim; issue explicit; для этого issue не идёт обновление (иначе 409).
2. Если `decision_hash` совпадает и `test_update.state ∈ {updated, no_changes}` — ничего не запускать («Already applied»). Защита от двойного клика и повторного запроса.
3. Сохранить решение (`status=resolved`, `decision_version+1`, `decided_at`, `decision_ref`, `history`) — **Resolved сразу**, до AI.
4. `test_update.state=updating`, в памяти `_ba['running']=(job, issue)`; запустить поток. Вернуть предварительный список Affected Test Cases.

Фоновый поток:

5. **Affected cases (детерминированно)**: `affected_test_cases` ∪ кейсы, у которых `source_ref` содержит AC из `affected_requirements` ∪ кейсы с BA-меткой этого issue ∪ кейсы, где ID вопроса встречается в `open_questions`. Запомнить fingerprint каждого.
6. **AI-вызов 1 (Generator, BA UPDATE)**: system prompt = `test-case-generator.md`; payload = новое решение, все действующие решения фичи (кратко), полные affected cases, индекс остальных кейсов (key, title, source_ref, suite), нужные AC с цитатами, правила формата. Ответ JSON: `{updated:{key:case}, created:[case], removal:[{key,reason}], unchanged:[key], also_affected:[key], conflicts:[{issue,explanation}], no_changes:bool}`. Если `also_affected` не пуст — один дополнительный вызов с полными кейсами (максимум один).
7. **Python-проверки до записи**: структура и `valid_case()`; ключи существующих кейсов неизменны, `id`/`QASE-<id>` и `suite` сохранены (смена suite — только с причиной); новые кейсы — уникальный ключ, `ac`/`source_ref`, ссылка на issue, проверка на дубль (сходство title+steps, как в lint); `conflicts` не пуст → **не применять**, Failed с текстом конфликта; затем `lint_cases.py --only <keys>` на временной копии compact.
8. **AI-вызов 2 (Reviewer, только изменённые/новые ключи)**: результат пишется в `ai_reviews` как обычный AI-вердикт. Не блокирует сохранение и не запускает авто-исправление (как сейчас: AI ≠ решение QA).
9. **Коммит одним шагом**: перед записью сверить fingerprint затронутых кейсов и наличие черновиков в `review_session.json`. Если QA изменил кейс во время обновления — ничего не записывать, Failed «Test case changed during update», Retry. Иначе записать `ba_updates.json` (before), `cases.json`, `cases_compact.json` (зеркало изменённых/новых кейсов, чтобы `build_qase.py` их не потерял), `review_state.json` (`pending`, `edited`, `ba`; комментарии QA и Needs Fix-замечания сохраняются), затем `test_update.state=updated|no_changes`.

Ошибки (CLI не найден / не авторизован / лимит токенов / не-JSON / валидация / конфликт) → `failed` + понятная причина, кейсы не тронуты, решение остаётся Resolved, кнопка **Retry Update**. Прерывание сервера → при следующем чтении `updating` без живого потока показывается как `failed: interrupted` (как у перевода), бесконечного Updating нет.

**Edit Resolution** — та же форма и тот же endpoint: старый текст уходит в `history`, `decision_version+1`, кейсы с BA-меткой этого issue автоматически попадают в affected. Отмена редактирования — ничего не отправляется.

**Пересмотр источников (§26)**: при слиянии нового прогона, если у resolved-вопроса совпал fingerprint, но изменился `content_hash`/цитата источника, ставится `needs_reconfirmation: true` — решение не отменяется, вопрос не открывается заново.

## 7. Human Approval и Qase Gate

| Было | BA Update | Стало |
|---|---|---|
| Approved | изменён | Pending + BA (fingerprint не совпал) |
| Pending | изменён | Pending + BA |
| Needs Fix | изменён | Pending + BA, комментарий QA сохранён |
| — | создан | Pending + BA |
| Pending/Approved + BA | Approve | Approved + BA (метка остаётся) |
| не затронут | — | без изменений |

`ba_blockers()` блокирует Export Qase JSON, Translate и Import to Qase, если есть: issue в `updating` или `failed`; resolved-issue с решением, ещё не применённым (`test_update.decision_hash ≠ hash(decision)`); незакрытое предложение удаления. Неодобренные BA-кейсы и так блокируют перевод/импорт (нужны все Approved). Метка BA в Qase tags не попадает.

**Ограничение Qase (§29)**: текущий Import to Qase не обновляет уже импортированные кейсы и отказывает, если кейсы изменились после импорта. Новый механизм обновления по Qase ID в эту задачу не входит без отдельного согласования. Для кейсов, загруженных через `from-qase` (`QASE-<id>`), ручной JSON с «Replace matching» по-прежнему обновляет их по ID.

## 8. UI (в существующей вкладке Requirements Review)

Таблица без изменений + один чип-фильтр «Update: Failed / Updating» в существующем ряду. В раскрытой карточке по порядку: Header → **Source Comparison** (карточки только реальных источников; бейдж «Quote» для `quote`, «AI description» для `visual_description`; ссылка, версия) + строка «Difference» (`context`) → **Question to BA** + Copy Question → Impact → **Agreed Implementation** (textarea) → **BA Decision Reference** → **Affected Test Cases** (ID, title, статус, переход) → **Apply & Update Test Cases** / Edit Resolution / Retry Update → **Update Result** (Updated / Created / Suggested for removal с Confirm/Reject / Pending Human Review / No changes / Failed). Пустые секции не показываются. Текущая форма «QA decision» (severity/status) остаётся, decision из неё переезжает в Agreed Implementation.

Test Cases: бейдж **BA** в списке и в мета-строке, ссылка «REQ-006», причина; в секции Review — блок Diff. Copy Question / Export убирают служебные поля («Preliminary readiness», внутренние ID) и включают сравнение источников и вопрос.

## 9. Улучшение анализа требований (Stage 1, только инструкции)

В `QA_AGENT_RULES.md`, `CLAUDE.md` §3, `test-case-generator.md` (шаг 1), `test-case-reviewer.md` (6b), `STORY_ANALYZER.md`:
- требование из одного источника без противоречия — дополнение, не issue; Figma — источник наравне с US/AC, без автоприоритета; Figma не целиком в scope; без issue на каждый отступ;
- фильтр вопросов (тест-организация, данные, окружения, DevOps, оформление кейсов → не в RR; пропущенные сценарии → AI Reviewer);
- один issue на одну проблему с несколькими источниками;
- вопрос — готовый к отправке текст простым языком, с вариантами, без внутренней кухни AI;
- severity по влиянию, `blocks_development` независимо; визуальные/текстовые различия по умолчанию не блокируют;
- для новых прогонов использовать 4 основных типа; `missing_scenario` — в AI Reviewer, не в RR (enum не меняем для совместимости);
- внутренний чек-лист аспектов анализа (без отдельного отчёта);
- `requirements_review.py`: новые поля в `HUMAN_FIELDS`, `needs_reconfirmation`; lint — WARN на явные вопросы организации тестирования.

## 10. Файлы для изменения

| Файл | Изменение |
|---|---|
| `QA_AGENT_RULES.md`, `CLAUDE.md`, `README.md`, `docs/QA_WORKSPACE.md`, `docs/STORY_ANALYZER.md` | Правила анализа, BA Resolution workflow, ограничения |
| `.claude/agents/test-case-generator.md` | RR-правила; раздел BA UPDATE в FIX mode (JSON-контракт) |
| `.claude/agents/test-case-reviewer.md` | Учёт BA Resolutions; режим проверки BA-изменений |
| `examples/discrepancies.example.json`, `qa_config.json` | Новые поля и состояния `test_update` |
| `scripts/requirements_review.py` | HUMAN_FIELDS, needs_reconfirmation |
| `scripts/lint_cases.py` | Новые поля реестра; WARN по фильтру вопросов |
| `review/server.py` | `/api/ba_apply`, `/api/ba_removal`, `ba_blockers()`, перенос `ba` в decision/save, обобщение CLI-вызова |
| `review/ba_update.py` (новый) | Чистые функции: affected cases, payload, проверка ответа AI, коммит. Отдельно, как `qase_import.py`, чтобы `server.py` не рос и логика тестировалась |
| `review/static/logic.js`, `app.js`, `app.css` | Карточка, Copy Question, Diff, BA-бейдж, фильтр |
| `review/tests/*` | Тесты (раздел 12) |

## 11. Риски и блокеры

1. **Worktree устарел** — перевести на `main` перед Stage 1 (блокер, решается одной командой).
2. **compact ↔ cases.json**: зеркалирование изменённых кейсов в compact — обратное преобразование (steps, `ac` из `source_ref`, level из тегов). Возможны потери нестандартных полей; покрыть тестами. Альтернатива — проверять только `valid_case` и формат Qase без `lint_cases.py` (проще, но слабее и противоречит §16.10).
3. **Headless CLI**: нужен установленный и авторизованный `claude`; обновление занимает минуты; стоимость — 2 вызова на Apply (иногда 3). Без CLI кнопка показывает понятную ошибку, решение сохраняется.
4. **AI Reviewer без инструментов** получает контекст в JSON, а не читает файлы сам — качество может отличаться от проверки из чата. Альтернатива: `claude -p --agent test-case-reviewer` с инструментами чтения (больше токенов и меньше контроля).
5. **Конфликт между решениями (§25)** определяет AI — может пропустить. Детерминированно ловится только пересечение одних и тех же кейсов/AC (показываем предупреждение).
6. **Атомарность по нескольким файлам**: запись через tmp+replace у каждого файла; порядок записи и состояние `committing` в meta позволяют обнаружить прерывание. Полной транзакции на файловой системе нет.
7. **Qase update** не поддерживается (раздел 7) — нужно решение, нужен ли он в этой задаче.
8. **Реальные данные BA-45957** — вопросы только в legacy `open_questions`; для проверки по §37 перенести их в реестр на изолированной копии.
9. **Prompt injection** через тексты требований: CLI без инструментов и MCP, ответ только JSON и проверяется Python.

## 12. Минимальный план по этапам

- **Stage 0.5**: fast-forward worktree на `main`; прогнать существующие тесты как baseline.
- **Stage 1** — инструкции анализа + `requirements_review.py` (поля, reconfirmation) + lint. Тесты: `test_requirements_review.py`, `test_lint_discrepancies.py`.
- **Stage 2** — карточка RR (Source Comparison, Question, Copy Question, Agreed Implementation, Reference, Resolved, Edit Resolution) + сохранение решения (без AI). Тесты сервера и `logic.test.mjs`.
- **Stage 3** — `ba_update.py`, `/api/ba_apply`, CLI-вызов, BA UPDATE в агенте, ошибки/Retry/прерывание/конкурентная правка, создание кейсов, предложения удаления. Тесты с fake CLI (режимы: ok, no_changes, invalid JSON, auth, token limit, conflict, slow).
- **Stage 4** — BA-метка, Diff, перенос `ba` в decision/save, `ba_blockers()` в экспорте/переводе/импорте, архив удалённых кейсов.
- **Stage 5** — регрессия (`unittest`, `node --test`, `ui_smoke.js` на копии на порту 8766), проверка на изолированной копии сценариев §37, документация.

После каждого этапа — отчёт по формату §39 и остановка до согласования.

## 13. Вопросы на согласование

1. Валидация BA Update: зеркалировать кейсы в `cases_compact.json` и прогонять `lint_cases.py --only` (рекомендую) или только `valid_case` + формат Qase?
2. AI Review после BA Update: tool-less вызов с правилами `test-case-reviewer.md` (рекомендую, дешевле и контролируемо) или `claude -p --agent test-case-reviewer` с инструментами?
3. `ba_blockers()` блокирует и частичный Export Qase JSON (рекомендую — это тоже путь в Qase) или только Translate/Import?
4. Обновление уже импортированных в Qase кейсов — оставить ограничением (рекомендую) или отдельная задача?
5. Типы `missing_scenario / scope_clarification / dependency / risk`: оставить в enum для совместимости, но запретить агенту для новых прогонов (рекомендую) или удалить?
