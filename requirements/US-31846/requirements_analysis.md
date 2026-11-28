# Requirements Analysis — US-31846 (v3: Wiki + связанные work items из Azure)

**Story:** 31846 — Add Document Issuing Country Selector to Auto KYC Flow
**Статус:** v4 (связанные источники) ждёт подтверждения QA. v2 подтверждён, по нему сгенерированы 9 кейсов (KYC-DIC-001 одобрен). v3 (2026-10-22): C1 закрыт багом 39794, External KYC переведён в scope по решению QA на основе бага 39798; добавляются кейсы KYC-DIC-010+.

## v4 (2026-10-22): связанные источники User Story — дельта к v3
Реестр: `source_registry.json` (24 записи), отчёт: `source_report.md`, копии: `sources/`. Gate `source_links.py check`: **OK**.
- Прочитано 13 источников: Wiki 2244 (Requirements Link) + её изображение; Figma Web и App (поле Design links, прочитано визуально в Chrome, режим просмотра; Figma MCP не авторизован); Bug 39794/39798/39695, Issue 39799; BA task 31065 (изображение); US 36739; уровень 1 — Wiki [MA] Nodes, [MA] KYC Schemas list.
- **S11 SOURCE_UNAVAILABLE** — видео Refinement 01.07.2026 без транскрипта; решение QA Engineer: на AC не влияет (`--blocks NONE`).
- Пропущено: 10 нерелевантных (релиз 40038, 4 задачи без описания, URL тестового стенда, вложения), 4 ссылки уровня 2 (ограничение глубины).
- Объединённый файл требований дополнен разделом **E** (дословные выдержки и пометки «visual» для макетов).

### Новые конфликты и вопросы
- **C4 CONFLICT — подпись селектора в Web.** Figma Web (E1) и изображение Wiki (E3): «Please select the country by which the document is issued:». Текст Wiki (B) и Figma App (E2): «Country by which the document is issued». В US подпись не задана. Кейсы Web (001, 004, 005, 010, 013) сейчас проверяют подпись из Wiki. Предлагаю: Web — проверять подпись из Figma Web/изображения Wiki, App — из Wiki/Figma App; уточнить у BA, какая подпись финальная.
- **C5 NEEDS_CLARIFICATION — позиция.** AC2: «at the top of the first Object of Proof». На обоих макетах селектор стоит под выбором типа документа и над загрузкой (Bio page / Front side). Чем считать «верх Object of Proof» — блоком типа документа или самим полем? Пока ожидаемый результат — дословно по AC2, без привязки к соседним элементам.
- **Q9 (уточнён Figma).** У попапа есть заголовок «Change country» и крестик ✕ (Web и App). Поведение по ✕ (= Cancel?) источники не описывают → open_questions. Заголовок можно проверять как дизайн-факт (Figma), не как AC.
- **Q5 (частично закрыт S17).** Approval Type страны задаётся в Manager Area → Regions → Nodes → Node страны → KYC Settings → Individual KYC Schema Approval (None / Manual / Auto / External). Значение на уровне пользователя приоритетнее Node. Для воспроизводимости в предусловия: у пользователя не задан собственный Approval Type. Конкретные тестовые страны всё ещё нужно подтвердить на окружении.
- **Q13 NEW.** Для Client Type = Company Approval Type всегда Manual (US 36739, S18). Как ведёт себя смена страны для Company-пользователя (все страны → Manual)? Предлагаю OUT_OF_SCOPE для этой истории и предусловие «Client Type = Individual» во всех кейсах.
- **Q14 NEW.** Если у пользователя задан собственный Approval Type, применяется ли конфигурация страны после смены? Источники не описывают → вне scope, предусловие из Q5.

### Влияние на существующие кейсы (до решения QA ничего не меняется)
| Кейс | Изменение | Основание |
|---|---|---|
| KYC-DIC-001 (**одобрен**) | подпись Web по C4; позиция по C5; предусловия по Q5/Q13 | E1, E3, E5, E6. Правка снимет одобрение (fingerprint) |
| 004, 005, 010, 013 | подпись Web по C4 | E1, E3 |
| 007 | позиция по C5 (подпись App уже совпадает с Figma App) | E2 |
| 002, 003, 008, 009 | шаг с попапом: заголовок «Change country», наличие ✕; open_question по поведению ✕ | E1, E2 |
| 001–004, 007–013 | предусловия: путь настройки Approval Type страны, у пользователя нет собственного Approval Type, Client Type = Individual | E5, E6 |
Новых кейсов не требуется: новые факты — это уточнения проверок и предусловий в уже существующих сценариях.

## Источники
| ID | Источник | Путь | Статус / авторитетность |
|---|---|---|---|
| US | User Story: Description (частично), AC 1–8 | `US-31846_user_story.md`, `screenshot_description.webp`, `screenshot_ac.png` | **Авторитетный** для scope истории. Верх Description обрезан. Sprint 90, тег 08.10.2026 |
| WIKI | «KYC: Changing the Document Issuing Country» (Anna Zvankovich, 23 июн., год не указан) | `wiki_KYC_Changing_Document_Issuing_Country.md` | Прочитана полностью. Описывает функцию шире истории. Используется для уточнения терминов и статусов; **не заменяет AC** |
| AZURE | Work item 31846 через API: полный Description, комментарии; Bug 39794, Bug 39798, Issue 39799 | `US-31846_azure_addendum.md`, секция D в `US-31846_consolidated.md` | Закрытые дефекты подтверждают ожидаемое поведение; новых правил сверх US/Wiki не вводят. Bug 39695 (Removed) не используется. Картинка BA task 31065 не прочитана |
| — | `requirements/Sumsub_KYC_Integration.txt`, `knowledge/manager_kyc_psp.md` | — | Не относятся к истории |

Список AC: 8 пунктов, выглядит полным.

## Scope (по US)
- Селектор страны выдачи документа в **Auto KYC**: Web Member Area и Valetax App. Название поля по Wiki: «Country by which the document is issued».
- Расположение: раздел **Documents**, вверху первого Object of Proof; поле показывается один раз за KYC flow.
- Попап подтверждения смены страны в **Auto KYC и Manual KYC**. Текст попапа, кнопки Cancel / Continue.
- Условие показа попапа, сброс по Continue (с детализацией из Wiki), сохранение состояния по Cancel.
- Применение KYC-конфигурации новой страны, включая переход Auto ↔ Manual (Wiki).
- Редактируемость селектора по статусу KYC (Description: «while KYC is still editable»; конкретные статусы — Wiki).

## Out of Scope (предлагается)
- External KYC — **перенесён в scope** (v3, см. C2).
- Manager/Support Area, API, webhooks — источники не описывают.
- Настройка KYC-конфигурации стран (где и как задаётся Approval Type) — не описана; используется как предусловие тестового окружения.

## AC inventory
| # | Требование | Источник |
|---|---|---|
| AC1 | The country selector is added to the Auto KYC flow in Web Member Area and Valetax App. | US AC1 |
| AC2 | The field is displayed in the Documents section, at the top of the first Object of Proof. | US AC2; WIKI «Country Selector» |
| AC3 | The field is shown only once within the KYC flow. | US AC3; WIKI «Country Selector» |
| AC4 | The country change confirmation popup is added to both Auto KYC and Manual KYC flows. | US AC4 |
| AC5 | The popup is shown only when the user has uploaded documents or taken at least one document photo. | US AC5 |
| AC6 | If the user has not uploaded or taken any documents yet, the selected country is changed immediately without a popup. | US AC6 |
| AC7 | When the user confirms the popup, the system resets the current verification progress and uploaded documents, then applies the KYC configuration for the newly selected country. | US AC7 |
| AC8 | When the user cancels the popup, the selected country and current KYC progress remain unchanged. | US AC8 |
| D1 | Popup text «Changing the country will reset the uploaded documents and your current verification progress. Do you want to continue?», кнопки Cancel / Continue | US Description «Confirmation Popup»; текст совпадает с WIKI |
| D2 | Select or change the country while KYC is still editable | US Description |
| W1 | Editable only in Not Verified, Rejected; disabled when documents submitted, In Review, Approved, other final status except Rejected | WIKI «When the Country Can/Cannot Be Changed» |
| W2 | После Continue: remove all uploaded documents; remove all document photos; reset the selected document type; reset the current KYC progress; reset any unfinished Face Verification flow, if started; apply the relevant KYC scheme | WIKI «Changing the Country Before Document Submission» |
| W3 | Новая страна → свой Approval Type (Manual/Auto/External), available document types, required KYC steps, texts/requirements/instructions; пользователь может переходить между Auto и Manual KYC | WIKI «How the KYC Flow Is Determined» |
| W4 | Document country may differ from the user's registration country; KYC-конфигурация определяется по выбранной стране документа | WIKI «Country Selector» |

## Conflicts / Needs clarification

### Конфликты
- **C1 — ЗАКРЫТ (v3, Bug 39794).** Закрытый баг явно ссылается на AC: попап только при наличии загруженных документов или фото; после сброса повторная смена страны без новых документов применяется сразу. Wiki нужно поправить (вопрос к BA). Исходная формулировка: US (AC5/AC6): попап только если есть загруженные документы или фото, иначе смена сразу. WIKI: «Before applying the new country, the system must display a confirmation popup» — без условия. Предлагаю следовать US (AC выше Wiki по приоритету для этой истории). Нужно подтверждение и правка Wiki.
- **C2 — В SCOPE (v3, решение QA на основе Bug 39798).** Команда реализовала и тестировала переход на External KYC (пример бага: Indonesia (Auto) → India (External / Sumsub)). Покрываются переход в External flow и невозможность вернуться к прежней региональной схеме. Как выглядит External flow в UI, источники не описывают → open_questions. Исходная формулировка: WIKI: логика смены страны применяется и к External KYC; после выбора External-страны вернуться назад нельзя. В US External не упоминается. Предлагаю External не покрывать. Нужно подтверждение.
- **C3 CONFLICT — Face Verification.** WIKI: смену можно делать после «started the Face Verification process», и Continue сбрасывает незавершённую Face Verification. В US AC5 триггер попапа — только документы и фото. Если пользователь начал Face Verification, но документов нет, — показывается ли попап (AC6 говорит «нет»)? Без ответа кейс со сбросом Face Verification держу как NEEDS_CLARIFICATION.

### Вопросы
- **Q1 (закрыт v3).** Полный Description получен через API. Исходно: Верх Description обрезан. Wiki закрывает основной контекст, но полный текст US всё равно нужен для проверки.
- **Q2 (закрыт Wiki).** Редактируемость: Not Verified / Rejected. Остаётся вопрос, как выглядит «disabled» — поле видно, но неактивно? (Wiki говорит именно «disabled».)
- **Q3 (частично закрыт v3).** По комментариям есть билды iOS и Android. Открыто: Попап в Manual KYC — и в Web, и в App?
- **Q4.** Значение по умолчанию у селектора — страна регистрации или пусто? (Wiki: страна документа может отличаться от страны регистрации, но дефолт не указан.)
- **Q5 (частично закрыт Wiki).** Для проверки AC7 и W3 нужны тестовые страны с известной конфигурацией на тестовом окружении: одна с Auto, одна с Manual. Malaysia / Indonesia в Wiki — это примеры с оговоркой «If», а не подтверждённая конфигурация.
- **Q6 (закрыт Wiki).** Состав сброса — см. W2.
- **Q7 (частично закрыт v3, Issue 39799 — для удаления документов после Continue).** Сохраняется ли выбранная страна и прогресс после перезагрузки страницы / перезапуска приложения?
- **Q8.** Выбор той же страны повторно — показывается ли попап?
- **Q9.** Закрытие попапа не кнопкой (крестик, клик вне попапа, Back на Android) — это то же, что Cancel?
- **Q10.** Считается ли «uploaded» файл, загруженный, но не отправленный? Если файл загрузили и удалили — попап показывается?
- **Q11 (закрыт v3, Bug 39794/Issue 39799).** Документы прошлой Rejected-попытки есть → попап показывается; после Continue они удаляются. Исходно: Status Rejected: при повторном прохождении остаются ли документы прошлой попытки и показывается ли попап при смене страны?
- **Q12.** C1 по Manual KYC (из v1) снят Wiki: селектор — часть общего KYC flow, Manual KYC достигается и сменой страны. Нужно подтвердить, что в Manual KYC селектор есть и на Web, и в App.

## Coverage Matrix (предлагаемая)
Платформы: **W** = Web Member Area, **A** = Valetax App.

| Req | Предлагаемые кейсы | Источник | Статус |
|---|---|---|---|
| AC1 | Селектор «Country by which the document is issued» отображается в Auto KYC (W, A) | AC1, WIKI | planned |
| AC2 | Поле в Documents, вверху первого Object of Proof (W, A) | AC2 | planned |
| AC3 | Поле не повторяется в следующих Object of Proof (W, A) | AC3 | planned |
| AC4 + D1 | Текст попапа и кнопки Cancel / Continue — Auto KYC (W, A), Manual KYC (W, A) | AC4, D1 | planned (Manual App — Q3/Q12) |
| AC5 | Попап после загрузки файла (W); после фото документа (A) | AC5 | planned |
| AC6 | Смена страны без попапа, документов нет (W, A) | AC6 | planned (C1) |
| AC7 + W2 | Continue: документы и фото удалены, тип документа и прогресс сброшены, применена конфигурация новой страны (W, A) | AC7, WIKI | planned (Q5) |
| W3 | Смена страны Auto → Manual: применён Manual KYC flow (W, A); Manual → Auto (W) | WIKI | planned (Q5) |
| AC8 | Cancel: страна, документы и прогресс без изменений (W, A) | AC8 | planned |
| W1 | Селектор доступен в Not Verified и Rejected (W) | D2, WIKI | planned |
| W1 | Селектор disabled в In Review и Approved (W) | D2, WIKI | planned (Q2 — вид disabled) |
| W2 | Сброс незавершённой Face Verification | WIKI | blocked (C3) |
| W4 | Конфигурация по стране документа, а не по стране регистрации (W) | WIKI | planned |
| External (Wiki «External KYC»; Bug 39798) | Смена Auto → External: применён External KYC flow; вернуться к прежней схеме нельзя | WIKI, D | planned (v3) |
| D / Bug 39794 | Rejected → смена страны → Continue → повторная смена без новых документов: без попапа | AC5/AC6, D | planned (v3) |
| D / Issue 39799 | Страны с одинаковой KYC Scheme: после Continue документы удалены, в том числе после refresh / повторного входа | AC7, W2, D | planned (v3) |

Ориентировочно **~22–24 кейса**, 2 батча: Web Member Area (~13) и Valetax App (~10). Негативные и граничные случаи из Q7–Q11 — только после ответов.
