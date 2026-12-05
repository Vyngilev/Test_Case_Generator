# Review — PA-PERM-AUDIT (21 кейс)

## Итог
PASS 12 / NEEDS_FIX 4 / NEEDS_CLARIFICATION 5.
Количество кейсов (21) утверждено QA и обосновано в плане — не оценивается. Источники: 22/22 READ, SOURCE_UNAVAILABLE нет. Lint: ERROR 0, WARN 0.
Главное: (1) ac.json не содержит AC US 31237 (MFA), хотя PA-015 проверяет почти все его пункты; (2) PA-021 ожидает текст toast, противоречащий UI; (3) в PA-019/PA-020 нарушена трассировка AU-12 и отсутствует AC для содержимого Exception при ошибке; (4) ряд ожиданий молча разрешает конфликты C1/C2/C13/C14 в пользу UI.

## Замечания
| key | verdict | severity | evidence | concrete correction |
|---|---|---|---|---|
| PA-021 | NEEDS_FIX | high | Шаг 3: «Toast «Password successfully saved»»; S21 SCR-A26: «Password updated successfully»; C10 | Заменить на нейтральное «Toast «Success» об успешном обновлении пароля (в UI — «Password updated successfully»)»; C10 уже в open_questions. |
| PA-015 | NEEDS_FIX | high | S03 AC 1–6, 8, 9 (L248-L259); в ac.json только A-13 | Добавить AC в ac.json: статус/дата активации/Reset MFA (AC1), тумблер (AC2-3), видимость только для admin (AC4, AC8-9), Reset MFA очищает данные и статус Disabled (AC5), запрос MFA-кода (AC6); привязать к PA-015 (иначе кейс проверяет непрослеженные ожидания). |
| PA-015 | NEEDS_FIX | medium | 7 шагов, 3 пользователя/сессии, цели: статус+тумблер / Reset / свой флаг / роль без прав | Разделить: (а) Security: статус, тумблер, Reset MFA; (б) права доступа к MFA (свой флаг, пользователь без права). Слой functional допускает одну цель. Шаг 6 «зафиксировать фактическое» — неверифицируемый ожидаемый результат, вынести в open_questions или сформулировать проверяемо. |
| PA-014 | NEEDS_FIX | medium | AC A-10/A-11/G-14 и A-12 (S05) в одном functional-кейсе; шаг 7 — другая роль/сессия | Выделить проверку A-12 (вкладка Group под менеджером без членства в Administrators, без 500) в отдельный кейс или перенести шаг в кейс с ролевой матрицей; иначе functional с несколькими целями. |
| PA-019 | NEEDS_FIX | medium | AU-12 в ac.json (L439) проверяется шагом 6, но в `ac` PA-019 отсутствует; в шаге 6 «в UI неактивна» закрепляет UI-поведение при C14 | Добавить AU-12 в ac PA-019; шаг 6 сформулировать нейтрально: «вкладка Exception не содержит данных об ошибке (в UI наблюдается неактивной — C14)». |
| PA-019 | NEEDS_CLARIFICATION | medium | Шаг 3: формат «DD.MM.YYYY, HH:MM:SS» vs Wiki «YYYY-MM-DD HH:MM» (C13) | Не фиксировать формат как ожидаемый результат до решения аналитика; сравнивать значение со строкой списка. |
| PA-020 | NEEDS_CLARIFICATION | high | Q4; шаг 1: «есть запись для этого действия» и шаг 3: сообщение/тип/стек-трейс. Нигде в источниках не сказано, что неуспешные действия попадают в Audit | Кейс зависит от неподтверждённого поведения (логирование ошибок). Оставить до ответа BA; в ac заменить AU-12 на новый AU-16 («при ошибке Exception показывает Error Message, тип исключения и Stack Trace», S09 Details п.7, L440), AU-12 перенести в PA-019. Precondition дублирует шаг 1 — оставить одно. |
| PA-005 | NEEDS_CLARIFICATION | medium | Шаг 4: «итоговые значения зафиксировать»; C2 (Unset vs Not Specified) | G-11 не имеет проверяемого ожидаемого результата; оставить в ожидании согласование с BA, не принимать как PASS по существу. |
| PA-006 | NEEDS_CLARIFICATION | medium | G-13 (L121): «Cancel and confirm the Export»; шаг 1 ожидает немедленное скачивание (C1) | Ожидание закрепляет UI против AC. Формулировка нейтральная: «файл экспортируется (по AC — с возможностью Cancel/confirm; в UI диалога нет — C1)». |
| PA-016 | NEEDS_CLARIFICATION | medium | Q3; шаг 5 «изменение применено сразу» при open_question «что значит immediately»; шаг 5 «Войти как qa.admin+1» невозможен через Sign In as (у админа есть группа — C8) | Указать отдельную сессию с известным паролем (Set New Password), убрать «Sign In as»; ожидание шага 5/6 сделать нейтральным до ответа по Q3. Убрать лишнее право на Audit из precondition. |
| PA-017 | NEEDS_CLARIFICATION | medium | Шаг 3: формат даты как ожидаемый (C13); колонка «Admin ID» vs «User Id» (C14) | Ожидание не должно молча разрешать конфликт: формат/названия — как «наблюдаемое в UI», проверка = убывающий порядок Created At. |

## Непокрытые AC / пропущенные сценарии
В ac.json `uncovered` пуст, но фактически нет AC для:
- US 31237 (MFA): AC 1–6, 8, 9 (см. PA-015).
- Groups: удаление участника из группы и диалог «User Removal» (S07 Permissions п.3, Remove Flow) — проверяется в PA-007, но AC нет (G-14 только про список); колонки Email/Permission (п.2); пагинация 10 на вкладке Permissions.
- Administrators: создание permission (Name, Expiration; S08 п.4-5), таблица ID/Name/Expired at (п.2), пагинация 10, дублирование email (A-04 содержит только «ability to add»), Sign In as — переход на первую страницу и запрет Back (п.6-7), диалог удаления Sign In.
- Audit: содержимое Exception при ошибке (S09 Details п.7), прокрутка в вкладках (Details п.9, явно не проверяется) — внести в `uncovered` с причиной «не проверяется/вне покрытия» или покрыть.
- Не покрыто условно: пагинация 10 строк на страницах permissions/Group (в open_questions есть, в uncovered нет).

## Вопросы к аналитику
C1 (Export Cancel/confirm), C2 (Unset), C8 (Sign In as только без групп — нужно в Wiki), C10 (текст toast пароля), C12 (названия MFA-полей), C13 (формат даты Audit), C14 (User Id/Admin ID, From/To, Exception для успеха), Q1 (текст ошибки дубля email), Q2 (диалоги удаления администратора и группы из permission), Q3 (как проверяется «immediately» и эффект Denied), Q4 (логируются ли неуспешные действия в Audit и что показывают Result/Exception). Дополнительно: что делает Back после Sign In as (S21: не показано).

PASS: PA-001, PA-002, PA-003, PA-004, PA-007, PA-008, PA-009, PA-010, PA-011, PA-012, PA-013, PA-018

## Re-review (после fix round, 23 кейса)

### Итог
PASS 16 / NEEDS_FIX 0 / NEEDS_CLARIFICATION 7. Прочие ключи (PA-001-004, 008-010, 012, 018) не менялись, вердикт сохранён. Количество 23 — по плану подтверждено QA. Lint ERROR 0.

### Новые AC
Все 40+ новых AC (MFA-01…11, G-15…18, A-15…21, AU-16, AU-17) проверены: цитата дословно содержится в req_numbered.md, ссылки на строки верны.
`uncovered` G-17, A-18, A-19 (пагинация 10, нужны ≥11 записей) и AU-17 (прокрутка): причины приняты как явное сужение охвата, но это НЕ блокировка источником. Эти AC проверяемы при подготовке данных (config/extended); решение «не покрываем» подтверждает человек.

### Замечания (открытые)
| key | verdict | severity | evidence | correction |
|---|---|---|---|---|
| PA-005 | NEEDS_CLARIFICATION | medium | G-11 / C2 | Ответ BA: Unset = Not Specified? Что наследуется. |
| PA-006 | NEEDS_CLARIFICATION | medium | G-13 / C1 | Решение аналитика: AC Cancel/confirm Export vs UI без диалога. |
| PA-015 | NEEDS_CLARIFICATION | medium | MFA-02, MFA-07 / C12 | Названия/значения полей MFA; MFA-07 негатив (не admin) не покрыт. |
| PA-016 | NEEDS_CLARIFICATION | medium | A-14 / Q3 | Что значит «immediately», эффект Denied, конкретный метод API. |
| PA-020 | NEEDS_CLARIFICATION | high | AU-16 / Q4 | Логируются ли неуспешные действия в Audit. |
| PA-022 | NEEDS_CLARIFICATION | medium | A-12 | Как подготовить менеджера не из Administrators с правом getrange; навигация «Users». |
| PA-023 | NEEDS_CLARIFICATION | medium | A-13, MFA-10/11 | Шаг 1 «открывается или недоступен» неверифицируем; как выдать/отозвать MFA-право. |

PASS (re-review): PA-007, PA-011, PA-013, PA-014, PA-017, PA-019, PA-021.
PASS (без изменений): PA-001, PA-002, PA-003, PA-004, PA-008, PA-009, PA-010, PA-012, PA-018.

## Re-review 2 (QA decisions)
- PA-005: PASS. C2 (Unset = Not Specified) отражено корректно; наследование от родителя не имеет отдельного наблюдаемого результата в UI - остаётся в open_questions, доступ проверяется в PA-016.
- PA-006: PASS. C1: Export скачивает файл сразу без подтверждения (по UI), без выдуманных сообщений. Часть G-13 «Cancel/confirm Export» из Wiki/US не проверяется - расхождение Wiki ≠ UI передать аналитикам для правки Wiki.
