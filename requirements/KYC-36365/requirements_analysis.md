# Requirements Analysis — Feature #36365 «KYC Rejection Template»

Дата: 2026-11-02 · Источник AC: Azure DevOps (read-only), `KYC-36365_consolidated.md` · Wiki: снимок 2b6ec6f3b3 (2026-11-02).
Статус: **ожидает подтверждения QA Engineer** — генерация кейсов не запускалась.

## 1. Состав и полнота
| Стори | Название | State | AC | Область |
|---|---|---|---|---|
| US-36358 | [MA] KYC Rejection Templates | In Testing | 17 | Manager Area |
| US-30800 | [SA] KYC Rejection Reason Templates with Localization | In Testing | 14 | Support Area |
| US-36362 | [SA] KYC template rejection history | In Testing | 13 | Support Area |
Feature: D1–D8 (Scope), покрываются через AC стори. Итого 44 AC; список полный, дословно в consolidated.

## 2. Связанные источники (`source_report.md`)
| ID | Документ | Ур. | Статус | Вклад / расхождения |
|---|---|---|---|---|
| S01–S03 | Work items 36358 / 30800 / 36362 | 0 | READ | AC + комментарии DEV (API, валидации 50/200, раздельный лог по типу KYC) |
| S04 | Wiki [MA] KYC Rejection Templates | 0 | READ | Диалог Delete, success message, черновики без EN, Search только по EN-имени (C2, C4) |
| S05 | Wiki [SA] User KYC section (regular process) | 0 | READ | Блок Latest/History, «Template Code», xlsx как источник (C3, C5), сокращение длинных текстов |
| S06 | Figma: дизайн SA KYC section (ссылка Design на S05) | 1 | **SOURCE_UNAVAILABLE** | Figma MCP не авторизован. Нужно решение QA Engineer или экспорт/скриншоты |

## 3. Scope / Out of scope
- In: MA CRUD + поиск/фильтры/валидации; SA селекторы Language/Template, fallback, отправка, сохранение; блок Latest Sent Comment и Comment History.
- Out: изменение флоу уведомления клиенту (existing), Member Area / Mobile, импорт шаблонов из xlsx, API-кейсы (DEV-эндпоинты используются только как уточнение).
- Платформа: Web (MA/SA). Роли: пользователь MA с доступом к разделу (право не указано), Support Agent.

## 4. Конфликты, влияющие на ожидаемые результаты
| ID | Суть | Затронутые кейсы | Предложение |
|---|---|---|---|
| C1 | Меню MA: Support (36358 AC1) vs KYC (Feature D1, W1) | MA-01 | Ожидаемый результат по AC стори (Support) + open question |
| C2 | EN обязателен для сохранения (AC8) vs только для включения (DEV, W1) | MA-03 | Проверять только Enable=On; кейс Enable=Off без EN — NEEDS_CLARIFICATION |
| C3 | Template name (36362 AC5) vs Template Code (W2) | H-01, H-02 | Ожидаемый результат по AC стори (name) + open question |
| C4 | Поиск по имени на любом языке (DEV) vs только EN (W1) | MA-04 | Проверять Code и EN-имя; другие языки — open question |
| C5 | Источник шаблонов xlsx (W2) vs MA (30800 AC3) | — | Считать W2 устаревшим, источник — MA |
| C6 | Язык fallback: выбранный сотрудником (AC) vs язык клиента (W2) | SA-02 | По AC (сотрудник) |
| C7 | Список типов KYC для селекторов | SA-06 | main / additional / digitalCard по DEV + open question |

## 5. Предлагаемый план кейсов (Coverage Matrix)
| # | Кейс (черновое название) | AC | Тип/приоритет | Статус |
|---|---|---|---|---|
| MA-01 | KYC Rejection Templates: создать шаблон с переводами | 36358: 1, 2, 5–8, 10 | smoke / high | planned |
| MA-02 | KYC Rejection Templates: проверить валидацию Template Code | 36358: 9 | regression / medium | planned |
| MA-03 | KYC Rejection Templates: проверить валидацию English и неполного перевода | 36358: 8, 10 | regression / medium | planned (C2) |
| MA-04 | KYC Rejection Templates: найти и отфильтровать шаблоны | 36358: 3, 4, 10 | regression / medium | planned (C4) |
| MA-05 | KYC Rejection Templates: редактировать шаблон | 36358: 11–13 | regression / medium | planned |
| MA-06 | KYC Rejection Templates: удалить шаблон | 36358: 14, 15 | regression / medium | planned |
| SA-01 | KYC Rejection: отклонить KYC по шаблону с переводом | 30800: 1, 3, 5, 6, 8, 10–12, 14 | smoke / high | planned |
| SA-02 | KYC Rejection: выбрать шаблон без перевода (English fallback) | 30800: 7, 9, 12; 36358: 17 | regression / high | planned |
| SA-03 | KYC Rejection: отклонить KYC с ручным комментарием | 30800: 10, 13 | regression / medium | planned |
| SA-04 | KYC Rejection: обновить статус через Change status | 30800: 1, 11, 12 | regression / medium | planned |
| SA-05 | KYC Rejection: отобразить только включённые шаблоны (MA → SA) | 30800: 4; 36358: 15, 16 | regression / high, e2e | planned |
| SA-06 | KYC Rejection: выбрать шаблон для типов KYC | 30800: 2 | regression / medium | planned (C7) |
| H-01 | Latest Sent Comment: отобразить последний комментарий | 36362: 1–4, 8, 9 | smoke / high | planned (C3) |
| H-02 | Latest Sent Comment: отобразить Manual comment и English (fallback) | 36362: 5–7 | regression / medium | planned (C3) |
| H-03 | Comment History: отобразить историю с пагинацией | 36362: 10–13 | regression / medium | planned |

15 кейсов на 3 стори / 44 AC (~5 на стори, в пределах цели 5–8 на стори). Генерация двумя партиями: MA (6) и SA (9), ≤ 15 за вызов.

## 6. Вопросы BA/PO/DEV
Полный список — в чате 2026-11-02 (15 вопросов), ключевые: C1–C4, C7, показ селекторов в Change status для статусов ≠ Rejected, язык ручного комментария в истории, поведение при смене шаблона после правки текста, права доступа к разделу MA, «Taiwanese».
