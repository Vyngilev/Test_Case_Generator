# Requirements Analysis — EPIC-29799 «Webinars», партия 1: Manager Area (Feature #29801)

Дата: 2026-10-30 · Источник AC: Azure DevOps (read-only), `EPIC-29799-MA_consolidated.md` · Wiki прочитана вживую 2026-10-30 (KB snapshot 2026-10-24).
Статус: **ожидает подтверждения QA Engineer** — генерация кейсов не запускалась.

## 1. Контекст и границы
- #29799 — **Epic** без Description/AC: 4 Feature, 33 стори, 179 AC (Web MA / Web Member / Web Creator / Mobile / BE). Полный обзор: `requirements/EPIC-29799/29799_epic_report.md`.
- Генерация идёт партиями (≤ 15 кейсов на вызов). **Партия 1 = Feature #29801 [Manager area] Webinars - 1 step**: 4 стори, 21 AC.

| Стори | Название | State | AC |
|---|---|---|---|
| US-29845 | [MA] Webinars — Webinars list | Ready For Testing | 5 |
| US-29846 | [MA] Webinars — Webinar details | Ready For Testing | 6 |
| US-29849 | [MA] Webinars — Participant details | In Development | 6 |
| US-29870 | [MA] Webinars — User Webinars tab | Backlog | 4 |

AC-список полный (21/21, дословно в consolidated). У стори нет D-пунктов, кроме Description.

## 2. Связанные источники (`source_report.md`)
| ID | Документ | Ур. | Статус | Что даёт / с чем расходится |
|---|---|---|---|---|
| S01 | Wiki [MA] Webinars list | 0 | READ | Колонки, пагинация, «Needs approval», 12 фильтров, диалог Delete, Add → только Name, после сохранения открывается details |
| S02 | SharePoint: видео refinement (#29845) | 0 | **SOURCE_UNAVAILABLE** | Видео за авторизацией; не читается |
| S03 | Wiki [MA] Webinar details | 0 | READ | 8 вкладок (отдельная SPEAKER), поля GENERAL, правила видимости, диалог Change configuration, Certificate Template, Conditions, Feedback, Approve/Decline/Save, Cancel Webinar |
| S04 | Wiki [MA] Review Webinar | 0 | READ | Auto-approval, диалоги Approve/Decline, 9 Decline Reasons, Comment ≤ 512, Resubmission, Review history |
| S05 | Wiki [MA] Webinar Participant details | 0 | READ | Список участников, поиск, сводка (только Registered), причины (мультивыбор, ошибка), диалоги Edit/Delete |
| S06 | Wiki [MA] Users / Webinars section | 0 | READ | Вкладка WEBINARS: колонки, сорт. по Start Date desc, 10 на странице, блоки Details / Participation |
| S07 | Wiki Webinar statuses | 1 | READ | 9 статусов, начальный статус (Manager → Approved), переходы, side effects |
| S08 | Wiki Webinar Participant definition | 1 | READ | Re-Register очищает поля; eligibility сертификата (Finished + Registered + Issue Certificate + Kind ≠ Broadcast) |
| S09 | Wiki Webinar definition | 1 | READ | Обязательность полей, значения по умолчанию, Visibility rules, Creation rules |
| S10 | Wiki Webinar Certificate | 1 | SKIPPED_IRRELEVANT | Макет PDF вне AC MA |
| S11 | Wiki Webinar Notifications | 2 | SKIPPED_DEPTH_LIMIT | — |

**Запрос по S02:** пришлите текст/конспект встречи, либо решите, какие AC от него зависят (`--blocks`). Предложение: `NONE` — все AC #29845 однозначно описаны в стори и S01.

## 3. Scope / Out of Scope
**In scope:** раздел Events → Webinars (список, счётчик ревью, фильтры, Add/Edit/Delete); Webinar details (вкладки, GENERAL + Review history, Configuration и видимость, Certificate Template, Conditions, Approve/Decline/Save); Participants (список, сводка, детали, Disqualify/Re-Register/Delete); вкладка WEBINARS в User details.
Роль: Manager (Manager Area). Платформа: Web (crm manager). Интеграции: webinars-backend.

**Out of Scope (партия 1):**
- Cancel Webinar — только в Wiki S03, AC нет (OUT_OF_SCOPE, вопрос к BA).
- Содержимое уведомлений Partner/Member (Approve/Decline/Disqualify/Re-Register) — партия Shared (#29814). В кейсах MA не проверяются.
- Функциональность вкладок NODES / PARTNERS (импорт, фильтры) — AC #29846 только перечисляет вкладки; проверяется наличие.
- Автоматическая дисквалификация «Conditions Not Met», генерация сертификата и его макет — BE/Member-партии.
- Member/Creator/Mobile стори — следующие партии.

## 4. Инвентарь AC
| # | AC (суть) | Источник |
|---|---|---|
| L1 | Раздел Webinars в Events, все вебинары всех владельцев, сорт. ID desc | US-29845 AC1 |
| L2 | In Review подсвечены; счётчик «N webinars awaiting review» → фильтр In Review | US-29845 AC2 |
| L3 | «Add Webinar» создаёт вебинар Manager со статусом Approved | US-29845 AC3 |
| L4 | Edit — для всех; Delete — только New и Declined | US-29845 AC4 |
| L5 | Поиск и фильтры: Owner, Type, Format, Webinar Kind, Status | US-29845 AC5 |
| D1 | Вкладки General / Webinar Configuration / Conditions / Participants / Feedback (Finished или Canceled с отзывами) / Nodes / Partners | US-29846 AC1 |
| D2 | General редактируем (вкл. Speaker и Entry Fee); сворачиваемая Review history (Submitted/Approved/Declined, actor, date, reason/comment для Declined) | US-29846 AC2 |
| D3 | Поля Configuration по правилам видимости Format/Kind; смена Format/Kind очищает лишнее после подтверждения | US-29846 AC3 |
| D4 | Certificate Template при Issue Certificate = true: download/replace/delete; удаление → шаблон по умолчанию | US-29846 AC4 |
| D5 | Conditions редактируемы для Online + Scheduled; для Offline и Broadcast — плейсхолдер | US-29846 AC5 |
| D6 | Save / Approve / Decline внизу General | US-29846 AC6 |
| P1 | Вкладка Participants: ID, Email, Status, Registered at; сорт. Registered at desc | US-29849 AC1 |
| P2 | Для предстоящих: сводка Registered и Confirmed (participationConfirmed = true) как Expected attendance | US-29849 AC2 |
| P3 | Блок COMMON: Email (ссылка → user details), Status (ред.), Registered at, Participation Confirmed, Disqualified at, Disqualification Reason, Comment | US-29849 AC3 |
| P4 | CERTIFICATE — только Issue Certificate = true и Kind ≠ Broadcast; Download — только Registered после Finished | US-29849 AC4 |
| P5 | Disqualify → Disqualified + причина (Manual… / Webinar Canceled) + опц. комментарий; Re-Register → Registered | US-29849 AC5 |
| P6 | Delete удаляет участника после подтверждения | US-29849 AC6 |
| U1 | Вкладка перечисляет все вебинары пользователя, вкл. Disqualified, с пагинацией | US-29870 AC1 |
| U2 | Клик по строке → Participant details (COMMON + CERTIFICATE) | US-29870 AC2 |
| U3 | Disqualify / Re-Register с подтверждением; причины только Manual… / Webinar Canceled | US-29870 AC3 |
| U4 | Download Certificate — только Issue Certificate = true, Kind ≠ Broadcast, Registered на Finished | US-29870 AC4 |

## 5. Конфликты и вопросы
| # | Тема | Стори | Wiki | Статус | Влияние |
|---|---|---|---|---|---|
| Q1 | **Тестовые данные New / In Review / Declined** | L2, L4, D2, D6 требуют вебинаров Partner | Manager-вебинар сразу Approved (S07); New/In Review/Declined создаёт только Partner, а Creator-стори #29835/#29842 в Backlog | **BLOCKER-RISK** | Как получить такие вебинары на dev/test: через API, seed в БД или Partner UI (включён ли Allow Create Webinars)? Без ответа кейсы 1, 4, 5 будут с предусловием «подготовлено DEV» |
| Q2 | Набор вкладок | D1: 7 вкладок, Speaker в General | S03: 8 вкладок, отдельная SPEAKER | CONFLICT | Ожидаемый результат по вкладкам держим по стори, расхождение помечаем в кейсе; нужно подтверждение BA |
| Q3 | Видимость Feedback | D1: «Finished or Canceled with feedback» | S03: Collect Feedback = True + Finished/Canceled | NEEDS_CLARIFICATION | Условие: наличие отзывов или флаг Collect Feedback? |
| Q4 | Сводка Expected attendance | P2: Registered + Confirmed | S05: только Registered; как ставится participationConfirmed — не описано в MA | MISSING_IN_WIKI | Как на тесте получить participant с participationConfirmed = true? |
| Q5 | Причины дисквалификации | P5/U3: «a reason» | S05/S06/S08: мультивыбор, ≥ 1, ошибка «Select at least one disqualification reason»; Conditions Not Met — не выбирается вручную | детали MISSING_IN_STORY | Берём из Wiki как уточнение, помечаем источник |
| Q6 | Названия блоков в User context | U2: COMMON + CERTIFICATE | S06: Details / Participation (Download внутри Details) | CONFLICT (UI-лейблы) | Проверяем состав полей, не точные заголовки, до ответа BA |
| Q7 | Фильтры списка | L5: 5 фильтров | S01: 12 (ID, Name, Language, даты) | MISSING_IN_STORY | Покрываем 5 по AC; остальные — опционально, если подтвердите |
| Q8 | Пагинация User tab | U1: «with pagination» | S06: 10 на странице, сорт. Start Date desc | детали MISSING_IN_STORY | Используем 10 из Wiki (граница 10/11) — подтвердить |
| Q9 | Cancel Webinar | — | S03: диалог, Canceled, дисквалификация всех | OUT_OF_SCOPE | Нужна ли отдельная стори? |
| Q10 | Comment при Decline | D2 | S04: ≤ 512; S03: без лимита | детали | Граница 512/513 — включать? |
| Q11 | Готовность стори | #29849 In Development, #29870 Backlog | — | INFO | Кейсы можно написать заранее; прогон — после готовности |

## 6. Coverage Matrix (предложение — 12 кейсов)
Превышение 8: 4 стори / 21 AC / 4 разных экрана (список, details, участник, user details) с несовместимыми начальными состояниями (Approved, In Review, Finished, Broadcast/Offline).

| TC | Сценарий (план) | AC | Источник | Статус |
|---|---|---|---|---|
| 1 | Список вебинаров: колонки, сортировка, подсветка In Review и фильтр по счётчику | L1, L2 | US-29845, S01 | planned (Q1) |
| 2 | Поиск и фильтры по Owner / Type / Format / Webinar Kind / Status | L5 | US-29845, S01 | planned |
| 3 | Добавление вебинара Manager → Approved, открытие details, Edit из списка | L3, L4 (Edit) | US-29845, S01, S07 | planned |
| 4 | Удаление: доступно для New/Declined с подтверждением, недоступно для остальных | L4 | US-29845, S01 | planned (Q1) |
| 5 | Ревью: Approve и Decline вебинара In Review, записи Review history, счётчик | D2 (history), D6, L2 | US-29846, S03, S04 | planned (Q1) |
| 6 | Details: состав вкладок, редактирование General (Speaker, Entry Fee) и Save, вкладка Feedback только для Finished/Canceled | D1, D2, D6 (Save) | US-29846, S03 | planned (Q2, Q3) |
| 7 | Configuration: видимость полей Online+Scheduled / Online+Broadcast / Offline, диалог смены Format/Kind и очистка полей | D3 | US-29846, S03, S09 | planned |
| 8 | Certificate Template: загрузка, скачивание, замена, удаление → шаблон по умолчанию | D4 | US-29846, S03 | planned |
| 9 | Conditions: форма для Online+Scheduled (Conditional-поля), плейсхолдеры для Offline и Broadcast | D5 | US-29846, S03 | planned |
| 10 | Участники вебинара: список, сортировка, сводка, блок COMMON, видимость CERTIFICATE/Download | P1–P4 | US-29849, S05, S08 | planned (Q4) |
| 11 | Управление участником: Disqualify (вкл. валидацию причины), Re-Register, Delete | P5, P6 | US-29849, S05, S08 | planned (Q5) |
| 12 | Вкладка WEBINARS у пользователя: список вкл. Disqualified, пагинация, детали, Disqualify/Re-Register, Download Certificate | U1–U4 | US-29870, S06, S08 | planned (Q6, Q8) |

Покрытие: 21/21 AC запланированы; blocked — 0 (если S02 → `NONE`); out-of-scope — Cancel Webinar, уведомления, Nodes/Partners функционал.
