# Source: requirements/PA-PERM-AUDIT/PA-PERM-AUDIT_requirements.md
# Ссылайся на строки как "PA-PERM-AUDIT_requirements.md#L012-L015".

L001: # PA-PERM-AUDIT — Consolidated requirement: Partnership Area → Permissions (Groups, Administrators) + Audit (regression)
L002: 
L003: Work items: US 18565 «[PA] - Permissions» (Catalyst Team, Sprint 74); US 17949 «[PA] Diagnostics / Audit» (Catalyst Team, Sprint 74); US 31237 «[PA] Web | MFA Authentication Configuration» (Catalyst Team, Sprint 85).
L004: Area: Partnership Area (web). Набор с нуля (регрессия раздела).
L005: Scope (подтверждён QA 2026-12-02): Groups, Administrators (+ MFA на вкладке Security), Audit, сквозные сценарии Permissions → доступ и Permissions → Audit.
L006: Out of scope: Journal; переименование Permissions → Settings и Notifications (US 43198, Backlog; S04, S10); MFA при логине (US 31235); права IB Transfer; визуальная сверка с Figma; бэкенд-логика FxNet.
L007: 
L008: ## QA decisions and planning rules (for Generator)
L009: - План подтверждён QA: 21 кейс по Coverage Matrix ниже (ключи PA-001…PA-021 в порядке матрицы). Причина >8: регрессия трёх подразделов из двух US + MFA; разрушающие действия (удаление, Sign In as, смена пароля) требуют отдельных начальных состояний.
L010: - work_item по кейсам: Groups и Administrators (кейсы 1–14, 16) → 18565; MFA (кейс 15) → 31237; Audit (кейсы 17–21) → 17949.
L011: - Feature-теги: «Permissions» (кейсы 1–16), «Audit» (кейсы 17–21). Area-тег не требуется (Partnership Area нет в area_tags).
L012: - UI-подписи (кнопки, заголовки модалок, toast, плейсхолдеры, колонки) брать из скриншотов S19–S22 — фактический UI тестового стенда.
L013: - Где Wiki/US и UI расходятся (C1–C15), ожидание по спорной части писать нейтрально и добавлять open_questions; поведение не выдумывать.
L014: - Тексты диалогов удаления администратора и удаления группы из permission в UI не показаны (Q2) — брать из Wiki S08 с пометкой «не подтверждено UI» в open_questions.
L015: - Пример записи Audit с ошибкой не показан (Q4) — ожидания кейса 20 нейтральные (по Wiki S09), с open_questions.
L016: - Персональные данные: в тестовых данных использовать только тестовые email вида qa.admin+<n>@test.local; реальные email/имена клиентов не использовать.
L017: 
L018: ## Analysis reference
L019: Полный анализ (AC inventory G-01…G-14, A-01…A-14, AU-01…AU-15; конфликты C1–C15; вопросы Q1–Q4; Coverage Matrix) — requirements/PA-PERM-AUDIT/requirements_analysis.md (включён ниже). Источники S01–S22 включены ниже дословно.
L020: 
L021: 
L022: =================== requirements_analysis.md ===================
L023: # Requirements Analysis — PA-PERM-AUDIT (на подтверждение QA)
L024: Partnership Area → Permissions (Groups, Administrators) + Audit. Регрессия, набор с нуля.
L025: 
L026: - **Work items:** US 18565 «[PA] - Permissions» и US 17949 «[PA] Diagnostics / Audit» — **Catalyst Team, Sprint 74**, Done (Tested); US 31237 «[PA] Web | MFA Authentication Configuration» — Catalyst Team, Sprint 85.
L027: - **Тег work item в кейсах (предложение):** Groups / Administrators → 18565; MFA-кейс → 31237; Audit → 17949.
L028: - **Feature-теги (предложение):** «Permissions» (Groups, Administrators, MFA), «Audit».
L029: - **Список AC полный:** да для Wiki S07/S08/S09 и AC обеих US; мокапы в US не открывались (картинки) — заменены скриншотами QA S19–S22.
L030: - **Test run (предложение):** `FT-18565 Permissions and Audit regression`.
L031: 
L032: ## Источники (source_report.md — OK, 22 записи, все READ)
L033: | ID | Источник | Что даёт / противоречит |
L034: |---|---|---|
L035: | S01 | US 18565 | Общие AC Groups/Administrators; «Group Name and ID» на деталях — в UI нет (C3) |
L036: | S02 | US 17949 | Общие AC Audit |
L037: | S03 | US 31237 | MFA-блок; названия полей отличаются от UI (C12) |
L038: | S04 / S10 | US 43198 (Backlog), Wiki [PA] Notifications | Переименование Permissions → Settings — OUT_OF_SCOPE |
L039: | S05 | Issue 46734 | Вкладка Group у permission для не-админа без 500 |
L040: | S06–S09 | Wiki [PA] Permissions / Groups / Adminstrators / Audit | Детальные AC (основной источник) |
L041: | S11–S18 | Баги/таски 21064, 21088, 21129, 21175, 21430, 21433, 21471, 21864 | Сортировка, ошибка дубля группы, телефон, toast пароля (≠ UI, C10), ссылка Admin ID |
L042: | S19 | Скриншоты Groups | Фактический UI |
L043: | S20 / S21 | Скриншоты Administrators ч.1/ч.2 | Фактический UI; правило Sign In as (C8) |
L044: | S22 | Скриншоты Audit | Фактический UI |
L045: 
L046: ## Scope / Out of scope
L047: **In:** Groups — список, создание (+дубль), удаление, Operations (дерево API, статусы методов, bulk «Set All Permissions for…», Unset, Update, Import/Export), вкладка Permissions (участники, удаление). Administrators — список, поиск, создание (+валидации), Set New Password, Sign In as, удаление, страница администратора (Permissions: создание/детали/удаление permission; Permission details Info/Group: Copy token, добавление/удаление группы), вкладка Security (MFA). Audit — список, фильтры, детали General/Arguments/Result/Exception, переход по Admin ID. Сквозные: права группы → доступ администратора; действия администратора → записи Audit.
L048: **Out:** Journal; переименование в Settings и Notifications (US 43198, Backlog); MFA при логине (US 31235); права IB Transfer; визуальная сверка с Figma; бэкенд-логика FxNet.
L049: 
L050: ## AC inventory (атомарно, с источником)
L051: **Groups** (S07, S01, S19): G-01 список ID/Name/Actions, ID и Name — ссылки на детали (S07 п.2, п.9); G-02 сортировка ID desc (S07 п.3, S13); G-03 создание группы, toast «Group created successfully», дубль → «An entry could not be added or updated…» (S07 п.5, S14, S19); G-04 удаление: «Remove» / «Do you want to remove [Name]?» / Remove–Cancel, toast «Group deleted successfully» (S07 Remove Flow, S19); G-05 Rows per page = 10 (S07 п.10); G-06 вкладки Operations / Permissions, переход без потери контекста (S07 п.8, S01); G-07 дерево API раскрывается без перезагрузки страницы (S07 Ops п.1–2); G-08 выбор узла → «Set All Permissions for [Selected API ]» (Ops п.3); G-09 таблица Path/Method/Note/Status, статусы Not Specified/Allowed/Denied (Ops п.4–5); G-10 bulk-статус для узла (Ops п.6); G-11 «Unset» → наследование от ближайшего родителя (Ops п.7); G-12 Update сохраняет изменения (Ops п.8); G-13 Import / Export (Ops п.9); G-14 вкладка Permissions: пользователи группы (Email, Permission), удаление «User Removal» / «Do you want to remove [User email]?», пагинация 10 (S07 Permissions tab, Remove Flow).
L052: **Administrators** (S08, S01, S20, S21): A-01 список ID/Email/First Name/Last Name, действия (открыть, Set New Password, Sign In as, Delete) (S08 п.1–3); A-02 сортировка ID desc, 10 rows (п.9, п.12); A-03 поиск (п.8); A-04 создание Email/Password/First Name/Last Name/Phone, проверка дубля (п.10–11), обязательность и формат email/телефона (S20), телефон «+» и ≤32 символа (S12); A-05 Set New Password (п.4), toast (S16 vs S21); A-06 Sign In as: переход на первую страницу пользователя, возврат кнопкой Back запрещён (п.5–7); A-07 удаление «User Removal» / «Do you want to remove [First Name ]||[Last Name] user?» (Removal Flow); A-08 страница администратора: заголовок ФИО, список permissions ID/Name/Expired at, детали и удаление, создание (Name, Expiration Date), 10 rows (Administrator's Permissions п.1–6); A-09 удаление permission «Delete Permission» / «Do you want to delete [Name] Permission?» (Delete Flow); A-10 Permission details: Info (Expiration date, Copy Token), Group (ID, Name, удаление), 10 rows (Permission Details п.1–5); A-11 удаление группы из permission «Permssion Removal» / «Do you want to remove the permission from Administration Group?» (Removal Flow GROUP tab); A-12 вкладка Group открывается у не-админа без ошибки (S05); A-13 MFA: статус, дата активации, Reset MFA с запросом MFA-кода, тумблер MFA Required, только для Partnership admin, нельзя менять свой флаг, без прав скрыто (S03); A-14 изменения прав применяются сразу (S01 B3).
L053: **Audit** (S09, S02, S22): AU-01 таблица Id/Path/User Id (ссылка)/Created At/Details (S09 п.1); AU-02 сортировка Created At desc (п.2); AU-03 поиск по Path (п.3); AU-04 поиск по User ID (п.4); AU-05 фильтр дат From/To (п.5); AU-06 Details → страница записи (п.6); AU-07 пагинация, 10 rows (п.7); AU-08 вкладки General (по умолчанию)/Arguments/Result/Exception (Details п.1–2); AU-09 General: ID, Path, User ID, Created at (п.3); AU-10 Arguments — payload (п.4); AU-11 Result — данные или «No results found» (п.5); AU-12 Exception пустая при успехе, при ошибке — message, тип, stack trace (п.6–7); AU-13 копирование текста и скролл (п.8–9); AU-14 логирование действий администратора (US 17949 story, S22); AU-15 Admin ID → страница администратора (S18/21864, S22).
L054: 
L055: ## Конфликты (CONFLICT) и вопросы к BA/PO/DEV
L056: - C1 Export скачивает файл сразу — Wiki требует Cancel/confirm (S07 Ops п.9 vs S19).
L057: - C2 «Unset» есть только в bulk-dropdown; у метода — Not Specified/Allowed/Denied. Unset = Not Specified? Что именно наследуется? (S07 п.5–7 vs S19)
L058: - C3 На странице группы нет Group Name и ID (S01 AC vs S19).
L059: - C4 Редактирование группы («Update the Group») — переименования в UI нет, Update сохраняет только статусы.
L060: - C5 Колонка «Permission» во вкладке группы — по-видимому, имя permission пользователя (не подтверждено).
L061: - C6 Поиск администраторов: placeholder «Enter Email» — Wiki: ID/Email/First Name/Last Name.
L062: - C7 Действие «Edit» — в UI открывает страницу администратора (Permissions/Security), редактирования данных нет.
L063: - C8 Sign In as разрешён только для пользователей без групп («SignInAs is only allowed for users without groups (clients)») — в Wiki нет.
L064: - C9 Правила пароля не описаны (пароль «123» принят).
L065: - C10 Toast смены пароля: UI «Password updated successfully» ≠ баг 21471 «Password successfully saved».
L066: - C11 Expired at у permission без имени/даты меняется со временем; время истечения при выборе даты — неочевидно (08:40:01). Что означает Expiration, что происходит после истечения?
L067: - C12 Названия MFA-полей в UI (MFA Required / MFA Enabled / MFA Activated At / Reset MFA) ≠ S03.
L068: - C13 Формат даты Audit: UI «DD.MM.YYYY, HH:MM:SS» ≠ Wiki «YYYY‑MM‑DD HH:MM».
L069: - C14 Audit: «Admin ID» / «Administrator ID» ≠ «User Id»; один date range ≠ From/To; Admin ID в General не ссылка; Exception для успеха неактивна, а не пустая.
L070: - C15 Заголовок error toast «Secure» (дубль группы, Sign In as).
L071: - Q1 Текст ошибки при дубле email администратора не показан.
L072: - Q2 Диалоги удаления администратора и удаления группы из permission не показаны — тексты из Wiki (не подтверждены UI).
L073: - Q3 Как проверить «права применяются сразу» (S01 B3): какой эффект у администратора при Denied (ошибка/скрытый раздел)?
L074: - Q4 Что показывает Exception/Result у неуспешной записи Audit — пример записи с ошибкой не показан.
L075: 
L076: Спорные ожидания в кейсах пишутся нейтрально, с open_questions; поведение не выдумывается.
L077: 
L078: ## Coverage Matrix (план — 21 кейс)
L079: Почему больше 8: регрессия трёх подразделов из двух US + MFA; разрушающие действия (удаление, Sign In as, смена пароля) требуют отдельных начальных состояний.
L080: 
L081: | # | Кейс (план) | AC | Уровень / слой | Статус |
L082: |---|---|---|---|---|
L083: | 1 | Groups: отобразить список групп | G-01, G-02, G-05 | smoke / functional | planned |
L084: | 2 | Groups: создать группу | G-03 | critical_path / functional | planned |
L085: | 3 | Groups: удалить группу | G-04 | critical_path / functional | planned |
L086: | 4 | Groups: управлять статусами операций группы | G-06, G-07, G-08, G-09, G-12 | critical_path / functional | planned |
L087: | 5 | Groups: установить статус для узла API (bulk, Unset) | G-10, G-11 | extended / functional | planned (C2) |
L088: | 6 | Groups: экспортировать и импортировать операции | G-13 | extended / functional | planned (C1) |
L089: | 7 | Groups: управлять участниками группы | G-14 | critical_path / functional | planned (C5) |
L090: | 8 | Administrators: отобразить и найти администраторов | A-01, A-02, A-03 | smoke / functional | planned (C6) |
L091: | 9 | Administrators: создать администратора | A-04 | critical_path / functional | planned (Q1) |
L092: | 10 | Administrators: обновить пароль администратора | A-05 | critical_path / functional | planned (C9, C10) |
L093: | 11 | Administrators: войти под пользователем (Sign In as) | A-06 | critical_path / functional | planned (C8) |
L094: | 12 | Administrators: удалить администратора | A-07 | critical_path / functional | planned (Q2) |
L095: | 13 | Administrators: управлять permissions администратора | A-08, A-09, A-10 (Info) | critical_path / functional | planned (C11) |
L096: | 14 | Administrators: управлять группами permission | A-10 (Group), A-11, A-12, G-14 | critical_path / functional | planned (Q2) |
L097: | 15 | Administrators: управлять настройками MFA | A-13 | critical_path / functional | planned (C12), WI 31237 |
L098: | 16 | Permissions: права группы определяют доступ администратора | A-14, G-09, G-12, A-10 | critical_path / e2e | planned (Q3) |
L099: | 17 | Audit: отобразить список записей | AU-01, AU-02, AU-07 | smoke / functional | planned (C13, C14) |
L100: | 18 | Audit: отфильтровать записи | AU-03, AU-04, AU-05 | extended / functional | planned (C14) |
L101: | 19 | Audit: просмотреть детали успешной записи | AU-06, AU-08–AU-11, AU-13, AU-15 | critical_path / functional | planned (C14) |
L102: | 20 | Audit: просмотреть детали записи с ошибкой | AU-12, AU-11 | critical_path / functional | planned (Q4) |
L103: | 21 | Audit: зафиксировать действия администратора в Permissions | AU-14, G-03, G-04, A-05 | critical_path / e2e | planned |
L104: 
L105: Out of scope: S04/S10 (Settings/Notifications).
L106: 
L107: 
L108: =================== sources/S01_US18565_PA_Permissions.md ===================
L109: # S01 — User Story 18565 «[PA] - Permissions» (Azure DevOps, read 2026-12-02)
L110: Area: Valetax\Catalyst Team; Iteration: Sprint 74; State: Done (Tested). Requirements link: [PA] Permissions - Overview (Wiki page 1585).
L111: Mockups (10 inline images in Description) — not opened (attachments); see SCR requests.
L112: 
L113: --- System.Description
L114: In Partnership Area Add New Tab Permissions : which contains Two Pages Groups , Administrators  
L115: A-For Groups Page we need to do the following :  
L116: -Create Group List View Page :this is the primary landing page where users view and manage all existing groups 
L117: -Create for Group Details  Two tabs :  
L118: -(OPERATIONS Tab) : this tab defines the API level access for the selected group and set up the needed status  
L119: -Create in this tab :  
L120:   IMPORT functionality  : import file from local source with data  
L121:  EXPORT functionality  : export data as a file with the ability of Cancel and confirm the Export 
L122: - (PERMISSIONS Tab) :This tab manages the relationship between groups and administrators. 
L123: B-For Administrators Page we need to do the following :   
L124: -Create Administrators List View Page : 
L125: this page displays all Users that we want to add as administrators with all specified permissions 
L126: -Create Administrator's Permissions page : 
L127: This page displays for each administration detailed permissions panel to view and manage all permissions , the user can reach this page when choosing more details on the view page 
L128: -Create Permission Details Page  :
L129: This page displays for each permission all the details to view and manage by User , the user can reach this page when choosing more details for the specific administrator's permission list 
L130: -Create a Search bar for Administrators List View Page  
L131: -Create (Add Functionality) for adding new Users for Administrators List View Page   
L132: -Create (Create Permission Functionality) for creating new permissions in  Administrator's Permissions page  
L133: -Create (Add the Permission to a group) in Permission Details Page   
L134: MockUps :  
L135: 1-Groups Main Page :  
L136: [mockup image]
L137: 2-Administrators main page :  
L138: [mockup image]  
L139: 3-Create User :  
L140: [mockup image]
L141: 4-Set New Password :  
L142: [mockup image]
L143: 5-Log in as User :  
L144: [mockup image]
L145: 6-Administrators' permissions details page :  
L146: [mockup image]
L147: 7-Create permission :  
L148: [mockup image]
L149: 8-INFO tab :  
L150: [mockup image]
L151: 9-Groups Tab:  
L152: [mockup image]
L153: 10-Add the permission to Group :  
L154: [mockup image]
L155: --- Microsoft.VSTS.Common.AcceptanceCriteria
L156: A-Groups :  
L157: -Groups List View Page :  
L158: 1.The Group List View must display a table containing all existing user groups. 
L159: 2.The system must allow users to create a new group from the Group List View. 
L160: 3.The system must allow users to update an existing group and its permissions. 
L161: 4.The system must allow users to delete any group from the list. 
L162: Group Details Page (General) 
L163: 1.The system must display a Group Details page for the selected group. 
L164: 2.The system must clearly display the Group Name and ID on the Group Details page. 
L165: 3.The Group Details page must be divided into two tabs: 
L166: OPERATIONS 
L167: PERMISSIONS 
L168: 4.The system must allow users to navigate between the OPERATIONS and PERMISSIONS tabs without losing context 
L169: B-Administrators :  
L170: 1.The system must provide a centralized area for managing platform administrators and their permissions. 
L171: 2.The system must allow creating, viewing, updating, and removing administrators in accordance with defined permissions. 
L172: 3.Administrator permission changes must be applied immediately and reflected across the platform. 
L173: 4.Destructive administrator actions must require explicit user confirmation. 
L174: 5.The system must provide consistent navigation, search, and pagination across all administrator management pages. 
L175: 6.All administrator management actions must comply with platform security and access‑control standards
L176: 7.Administrators Main View List Page  must contain all the needed data for the User that added to this List  
L177: 8.Administrator's Permissions page should be  provided to each user in the list should contain all data about the permissions of this user  
L178: 9.Permission Details  page  should be provided for each permission to add the permission groups to the user
L179: 
L180: 
L181: =================== sources/S02_US17949_PA_Audit.md ===================
L182: # S02 — User Story 17949 «[PA] Diagnostics / Audit» (Azure DevOps, read 2026-12-02)
L183: Area: Valetax\Catalyst Team; Iteration: Sprint 74; State: Done (Tested). Requirements link: [PA] Audit - Overview (Wiki page 1607). Parent Feature 17948 «[PA] System Control & Monitoring».
L184: Mockups (5 inline images) — not opened.
L185: 
L186: --- System.Description
L187: In Partnership Area Add New Tab Diagnostic : which contains two Pages :  Journal , Audit  
L188: Audit:  
L189: For Audit Record Page we need to do the following :  
L190: -Create the main Audit page with all details about the historical administrative logs for the system  
L191: -Create two Search bars :  
L192:  -Path Search field : which allows filtering the audit list by specific system endpoints 
L193:  -User ID Search field: Which allows filtering the logs by a specific administrator’s ID 
L194: -Create  Date Range Filter with two parameters : From , To (date picker)  
L195: -For each Record create  Details link which is  dedicated record page showing exactly what was changed. 
L196: -Create the Journal Details page a  tabbed navigation interface with the following sections: 
L197: a - GENERAL 
L198: b - ARGUMENTS 
L199: c - RESULT 
L200: d - EXCEPTION 
L201: Mock ups :  
L202: 1-Audit Main page :  
L203: [mockup image]
L204: 2-Details Page :  
L205: -General Tab :  
L206: [mockup image]
L207: -Arguments Tab :  
L208: [mockup image]
L209: -Result Tab: 
L210: [mockup image]
L211: -Exception Tab: 
L212: [mockup image]
L213: --- Microsoft.VSTS.Common.AcceptanceCriteria
L214: Audit Record Main Page :  
L215: The system must provide a centralized Audit Record Main Page to review all historical administrative actions. 
L216: The Audit Record Main Page must present audit records in a structured list suitable for investigation and review. 
L217: The system must allow users to search and filter audit records to efficiently locate specific actions. 
L218: The system must allow users to open a detailed view of an audit record from the main list. 
L219:  Audit Record Detailed Page : 
L220: GENERAL Tab 
L221: The system must display a GENERAL tab containing high‑level information for the selected audit record. 
L222: The GENERAL tab must clearly identify the audit record being viewed. 
L223: The GENERAL tab must present audit metadata in a clear and readable format. 
L224: ARGUMENTS Tab 
L225: The system must provide an ARGUMENTS tab for reviewing input or request data related to the audit record. 
L226: The ARGUMENTS tab must present technical payload data in a structured and readable format. 
L227: The ARGUMENTS tab must remain usable and readable even when displaying large data payloads. 
L228:  RESULT Tab 
L229: The system must provide a RESULT tab displaying the system outcome of the audited action. 
L230: The RESULT tab must clearly indicate whether the action resulted in returned data or no result. 
L231: The RESULT tab must present result data in a readable and structured manner. 
L232:  EXCEPTION Tab 
L233: The system must provide an EXCEPTION tab for reviewing error information related to failed actions. 
L234: The EXCEPTION tab must display error details only when an audit record represents a failed action. 
L235: The EXCEPTION tab must preserve technical formatting to support troubleshooting and investigation. 
L236:  General AC for all Tabs :  
L237: The system must allow users to freely navigate between tabs without losing context. 
L238: Information displayed in any tab must be selectable and copyable. 
L239: The Audit Record Details Page must remain performant and readable regardless of record complexity. 
L240:  !
L241: 
L242: 
L243: =================== sources/S03_US31237_PA_MFA_Configuration.md ===================
L244: # S03 — User Story 31237 «[PA] Web | MFA Authentication Configuration» (Sprint 85, Done (Tested), read 2026-12-02)
L245: Description: Add an MFA configuration section to the Partnership  Permisssions - Admintrators  so that authorized Partnership admins can see whether MFA is enabled for a partner user, require MFA for that user, and reset MFA if needed, using a simple “Security / MFA” block similar to Manager Area
L246: 
L247: Acceptance Criteria:
L248: 1. On the Partnership Area → Permisssions - Admintrators page, below existing “Settings”, the UI shows a Security with
L249:    - Status: Enabled/Disabled and
L250:    - MFA activated at (when enabled).
L251:    - reset MFA (when enabled)
L252: 2. The card has a toggle “Required multi‑factor authentication”.
L253: 3. Switching this toggle updates the MFA‑required flag for that partner user in the backend
L254: 4. This toggle is visible and editable only for users with Partnership admin role
L255: 5. When MFA is reset via a “Reset MFA” action in this card, the system clears the user’s MFA secret and activation time, updates status back to Disabled, and requires the user to go through MFA setup again before using MFA‑protected Partnership Area actions.
L256: 6. when clicking on reset MFA the system asks for MFA authentication code
L257: 7. Partnership users cannot change their own MFA required flag from Partnership Area.
L258: 8. MFA settings for a Partnership user can be viewed/edited only by other users who have the appropriate Partnership permissions (similar to Manager Area permission sets).
L259: 9. For users without this permission, the MFA configuration for that partner user is not shown and cannot be changed.
L260: 
L261: 
L262: =================== sources/S04_US43198.md ===================
L263: # S04 — User Story 43198 «[PA] Rename Permissions to Settings and add Notifications management» — State: Backlog (read 2026-12-02)
L264: Description: Rename Permissions section to Settings and add Notifications subsection to manage localized texts of Partnership Area emails.
L265: Relevance: not implemented yet → OUT_OF_SCOPE for current regression (see S10).
L266: 
L267: 
L268: =================== sources/S05_Issue46734.md ===================
L269: # S05 — Issue 46734 «bug [PA] Permissions: Group tab returns 500 for non-admin managers» (Sprint 94, Done (Tested), read 2026-12-02)
L270: Pre-conditions: 1. Manager is not a member of the Administrators group (e.g. IT permission set). 2. Manager has /def/manager/permission/group/getrange allowed.
L271: Steps: 1. Partnership Area → Permissions → Users → open any permission 2. Open the Group tab
L272: Root cause: for non-admin callers ApiManagerPermissionGroup.GetRange filters groups by !x.IsAdmin (IsAdmin = Name == "Administrators"); EF projectables were not enabled → 500.
L273: Fix: UseProjectables() added; regression test added. (Expected after fix: Group tab opens without error for a non-admin manager.)
L274: 
L275: 
L276: =================== sources/S06_Wiki_PA_Permissions_overview.md ===================
L277: # S06 — Wiki «[PA] Permissions» (overview, page 1585, read 2026-12-02)
L278: URL: https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/1585/-PA-Permissions
L279: 
L280: Specifications
L281: 1. [PA] Groups (/Business-Analysis/Partnership-Area/[PA]-Permissions/[PA]-Groups) → S07
L282: 2. [PA] Adminstrators (/Business-Analysis/Partnership-Area/[PA]-Permissions/[PA]-Adminstrators) → S08
L283: (Sibling page [PA] Notifications — S10.)
L284: 
L285: 
L286: =================== sources/S07_Wiki_PA_Groups.md ===================
L287: # S07 — Wiki «[PA] Groups» (read 2026-12-02)
L288: Path: /Business Analysis/Partnership Area/[PA] Permissions/[PA] Groups
L289: 
L290: as a User I want to view , create and configure permissions so that I can maintain , manage and secure organized access for the partnership area
L291: 
L292: Path: /partnership/permissions/groups
L293: 
L294: **Acceptance Criteria :**
L295: 
L296: **Group List View :**
L297: this is the primary landing page where users view and manage all existing groups
L298: 1. Group view : the system must display a table of all existing user groups
L299: 2. The Table will be consists of the following columns : ID , Name ,Actions
L300:    * ID : each group must show a unique ID hyperlinked to the group detailed tab
L301:    * Name: each group must show a Name (text) hyperlinked to the group detailed tab
L302: 3. Group Sorting : the Group list must be sorted by ID in descending order by default
L303: 5. System should provide the ability to create a New Group in the List
L304: 6. system should provide the ability to delete any group from the list
L305: 7. System should provide the ability to Update the Group and its permissions
L306: 8. Group details page should divided into tow tabs :
L307:    -- OPERATIONS
L308:    -- PERMISSIONS
L309: 9. to access the details of the group , the system should display the name/ID of the group as a hyperlink to access the details' page of each group
L310: 10. System should support Rows per page = 10
L311: 
L312: **Group Details (OPERATIONS Tab):**
L313: this tab defines the API level access for the selected group and set up the needed status
L314: 1. API rendering : the Left side of panel must render a nested , expandable API tree (EX: api > partnership > account).
L315: 2. Dynamic Interaction: expanding or collapsing branches must not refresh the entire page
L316: 3. selecting a path in the API tree must update the right panel side label to “Set All Permissions for [Selected API ]”
L317: 4. Right Panel Table : in the right panel side a table should be displayed with columns : --Path --Method --Note --Status
L318: 5. Individual Status : each API method listed need to have a status with the options : --Not Specified -- Allowed --Denied
L319: 6. Bulk Status: below the table for the “Set All Permissions for [Selected API ]” a drop down must exist to set the status for the entire folder with the same statuses ("Not Specified", "Allowed", and "Denied")
L320: 7. Inheritance Rules : Selecting “Unset” must force the methods to inherit the status from the nearest parent folder in the tree
L321: 8. Update Data : system must provide the ability to Update and save the changes
L322: 9. File Operations: system should provide with the following :
L323:    --IMPORT : import file from local source with data
L324:    -- EXPORT : export data as a file with the ability of Cancel and confirm the Export
L325: 
L326: **Group Details (PERMISSIONS Tab):**
L327: This tab manages the relationship between groups and administrators.
L328: 1. Member Display: The tab must list all users currently assigned to the selected group.
L329: 2. User Identification: The table must display the User's Email and their Permission status.
L330: 3. System must provide with ability to remove the user from this list
L331: 4. System supports pagination 10 items per page by default
L332: 
L333: **Remove Flow (Group View List ) :**
L334: 1. User execute Remove Group option on the Group List view page
L335: 2. System provides confirmation dialog: -- Title: Remove -- Text: Do you want to remove [Name]? -- Buttons: Remove / Cancel
L336: 3. User confirms removal
L337: 4. System Removes Group
L338: 
L339: **Remove Flow (Group Detailed page - Permissions ) :**
L340: 1. User execute Remove User option on the Group Detailed page in the permission tab
L341: 2. System provides confirmation dialog: -- Title: User Removal -- Text: Do you want to remove [User email]? -- Buttons: Remove / Cancel
L342: 3. User confirms removal
L343: 4. System Removes User
L344: 
L345: 
L346: =================== sources/S08_Wiki_PA_Administrators.md ===================
L347: # S08 — Wiki «[PA] Adminstrators» (read 2026-12-02)
L348: Path: /Business Analysis/Partnership Area/[PA] Permissions/[PA] Adminstrators
L349: 
L350: as a user I want to view , search and manage administrative users , so that I can assign them to specific permission groups and control their individual access to the platform
L351: 
L352: **Path:** /partnership/permissions/users
L353: 
L354: **Acceptance Criteria :**
L355: 
L356: **Administrators List View :**
L357: this page displays all Users that we want to add as administrators with all specified permissions
L358: 1. System should allow the view of the list of all platform administrators
L359: 2. System Display: for each administrator in the list the following data need to be displayed (as table with columns) : ID : the unique numveric ID for each user; Email : the email of the user that was added; First Name : the user’s first name; Last Name : the user’s Last name
L360: 3. For each Administrator, the following options are available: -- Edit -- Set New Password -- Sign In as -- Delete
L361: 4. system provide the ability to set new password for each administrator in the view list , the User should provide the new password for chosen administrator
L362: 5. system provides the ability to switch users and let the user to sign in as the selected user from administrator list
L363: 6. when user signing in as another user , the page refreshes and lands on the first main page for the new switched user
L364: 7. system shouldn’t allow user to switch back users by (back button) , user should sign out and sign in again
L365: 8. Search Functionality: system must provide search bar to filter results based on user data (ID , Email , First Name , Last Name)
L366: 9. Data in the list must be sorted by ID in descending order by default
L367: 10. Add New User : system provide the ability to add new administrative user to the system , the user should first enter the needed following data to add this user to list : -- Email -- Password -- First Name -- Last Name -- Phone
L368: 11. Duplication validation : system must check the user added if it already exists in the system
L369: 12. System support pagination : rows per page 10
L370: 
L371: **Administrator's Permissions :**
L372: This page displays each admistration detailed permissions panel to view and manage all permssions
L373: 1. Header : The Page must display the full name of the administrator at the top of the page
L374: 2. Permission list : the system must display a table of all permissions assigned to the administrator as following : -- ID : the unique ID numeration of the permission -- Name : the name of the permission -- Expired at : the expiration date of the assignment
L375: 3. Adminstrators Option : the system should provide with ability to View permission details and Remove the permission from the administrator's list
L376: 4. Assignment Creation : The system must provide with the ability to create a new permission in the administrator's list
L377: 5. the user should define the following to create new permission -- Name (Permission’s Name) -- Expiration Date
L378: 6. the page must support pagination Rows per page = 10
L379: 
L380: **Permission Details :**
L381: This page displays for each permission all the details to view and manage by User
L382: 1. The Permission details page is divided into two tabs : -- INFO -- GROUPS
L383: 2. The following data should be shown on the INFO tab: -- Expiration date. -- Copy Token option.
L384: 3. The following data should be shown on the GROUPS tab: -- List of user Groups the Permission is included to.
L385: 4. The following data should be shown for each group: -- ID -- Name -- Delete option - allows to delete Permission from the Group.
L386: 5. The page must support pagination Rows per page = 10
L387: 
L388: **Removal Flow (Administrators List Page) :**
L389: 1. User execute Remove option for a specific User from the list
L390: 2. System provides confirmation dialog: Title : User Removal; Text : Do you want to remove [First Name ]||[Last Name] user?; Buttons : Remove / Cancel
L391: 3. User confirms removal
L392: 4. System Removes User
L393: 
L394: **Delete Flow (Permissions Page) :**
L395: 1. User execute Delete option for a specific permission from the list
L396: 2. System provides confirmation dialog: Title : Delete Permission; Text : Do you want to delete [Name] Permission?; Buttons : Delete / Cancel
L397: 3. User confirms Delete
L398: 4. System Delete Permission
L399: 
L400: **Removal Flow (Permissions Page GROUP tab) :**
L401: 1. User execute Remove option for a Permission in administration group from the list
L402: 2. System provides confirmation dialog: Title : Permssion Removal; Text : Do you want to remove the permission from Administration Group?; Buttons : Remove / Cancel
L403: 3. User confirms removal
L404: 4. System Removes Permission
L405: 
L406: 
L407: =================== sources/S09_Wiki_PA_Audit.md ===================
L408: # S09 — Wiki «[PA] Audit» (page 1607, read 2026-12-02)
L409: URL: https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/1607/-PA-Audit
L410: 
L411: As a User
L412: I want to access a historical log of all administrative actions and system changes,
L413: So that I can ensure accountability, perform security reviews, and track exactly who modified specific platform data and when.
L414: 
L415: **Path:** /partnership/diagnostics/audit
L416: 
L417: **Acceptance Criteria**
L418: 
L419: **Audit Record Main Page:**
L420: 1. The system must display a comprehensive data table containing all historical administrative logs, the table consists of:
L421:    a - **Id :** Numeric value
L422:    b - **Path :** Specific API endpoint or system path where the action occurred
L423:    c - **User Id :** Hyperlinked ID of the administrator who performed the action
L424:    d - **Created At :** Timestamp of the recorded action (Format: YYYY‑MM‑DD HH:MM)
L425:    e - **Details :** Contains a Details hyperlink it opens the full payload of the audit record
L426: 2. Logs must be sorted by **Created At** in descending order by default.
L427: 3. The System must include a **Path Search field** which allows filtering the audit list by specific system endpoints.
L428: 4. The System must include a **User ID Search field** which allows filtering the logs by a specific administrator’s ID
L429: 5. The system must include a Date Range Filter at the top of the table: a - The **From field** must be a date picker. b - The **To field** must be a date picker.
L430: 6. Clicking the Details link must open a dedicated record page showing exactly what was changed.
L431: 7. The table must support pagination and a Rows‑per‑page selector must be provided with a default value : 10.
L432: 
L433: **Details Options Page:**
L434: 1. The system must provide a tabbed navigation interface with the following sections: a - GENERAL b - ARGUMENTS c - RESULT d - EXCEPTION
L435: 2. The **GENERAL tab** must be the default active view when opening an audit record.
L436: 3. The system must display the following summary fields in the **GENERAL tab** in a clean list format: a - **ID :** Unique numeric identifier of the audit entry b - **Path :** Full API endpoint or internal system path triggered c - **User ID :** Hyperlinked ID of the administrator who performed the action d - **Created at :** Exact date and time the action was recorded
L437: 4. The **ARGUMENTS tab** must display the raw input data (Request Payload) that was sent to the system during the action and it must include specific technical details when applicable (EX: Key, Value ...)
L438: 5. The **RESULT tab** must display the data returned by the system after the action is successfully processed. a - If no data was returned, the system must display a message such as: No results found.
L439: 6. The **EXCEPTION tab** must remain empty if the action was successful.
L440: 7. If the action failed, the **EXCEPTION tab** must display: a - The Error Message and the exception type b - The Technical Stack Trace
L441: 8. Users must be able to highlight and copy text from any tab.
L442: 9. The System must support vertical/Horizontal scrolling in all tabs if the list exceeds the screen height.
L443: 
L444: 
L445: =================== sources/S10_Wiki_PA_Notifications_and_US43198_rename.md ===================
L446: # S10 — Wiki «[PA] Notifications» + US 43198 (read 2026-12-02) — relevance: OUT_OF_SCOPE (future change)
L447: Wiki excerpt: "Settings section — Permissions section of Partnership Area is renamed to Settings. Existing subsections of Permissions (Groups, Administrators) are kept inside Settings without changes in logic." "Every saved change of a notification is logged in Audit."
L448: US 43198 «[PA] Rename Permissions to Settings and add Notifications management» — State: Backlog (not implemented). Current regression targets the existing «Permissions» section.
L449: 
L450: 
L451: =================== sources/S11_Bugs_tasks_Permissions_Audit.md ===================
L452: # S11 — Child/related bugs and tasks of US18565 / US17949 (Azure DevOps, read 2026-12-02)
L453: Status: all Closed / Done (Tested). Used only as clarification of implemented behavior, not as AC.
L454: 
L455: - 21064 «20514 UI bugs» (Groups main page, Sprint 73): 1) add DESC ordering by ID; 2) Create modal window size 440x174 and close button "Х" in the top right corner; 3) change Action column location.
L456: - 21088 «20518, 20519 UI bugs» (Administrators main page / Create User, Sprint 73): 1) Permissions -> Administrators shows administrators for Partnership Area (def/manager/users/getRange); 2) move Actions column to the right side; 3) phone field supports symbol "+" and symbols limit=32.
L457: - 21129 «Incorrect ordering» (Sprint 73): add default DESC ordering by ID (group GetRange, user GetRange).
L458: - 21175 «Showing of error message» (Sprint 73): group Create — if response contains "An entry could not be added or updated because another entry already exists with the same unique parameters. Please check the entry parameters." it should be shown for user.
L459: - 21430 «to change parameters name» (Sprint 74): group GetOperations statuses in camel case: Allowed - allowed; NotScecified - notSpecified; Denied - denied.
L460: - 21433 «Group - Ui bugs» (Sprint 74): font 16px -> 14px; block placement (images only).
L461: - 21471 «Administators: to add success message» (Sprint 74): Administrators → set new password → after Update clicking add success message 'Password successfully saved'.
L462: - 21864 «PA Audit UI bugs» (Sprint 74): 2) clicking administrator ID (User Id link) — expected result: administrators page opens.
L463: - 46734 «bug [PA] Permissions: Group tab returns 500 for non-admin managers» (Issue, Sprint 94, hotfix): Pre-conditions: manager is not a member of the Administrators group; has /def/manager/permission/group/getrange allowed. Steps: Partnership Area → Permissions → Users → open any permission → open the Group tab. Fixed (500 error no longer returned).
L464: - 20033 «be - [PA] - Permissions - synch user crm account» (Sprint 72): title only.
L465: 
L466: 
L467: =================== sources/S19_UI_screenshots_Groups.md ===================
L468: # S19 — Скриншоты UI Partnership Area → Permissions → Groups (предоставлены QA 2026-12-02)
L469: Источник: 12 скриншотов тестового стенда (замена недоступного Figma/мокапов). Фактическое поведение сборки, НЕ требование; расхождения с Wiki/US — CONFLICT. Email-адреса со скриншотов замаскированы.
L470: 
L471: ## SCR-G1 Список групп
L472: - Верхнее меню PA: Users, IB Transfer, Configurations, Partnership Operations, Custom Profile, Permissions (активно), Audit — Audit отдельный пункт верхнего меню (не подменю Diagnostics).
L473: - Заголовок «Groups», кнопка «Create».
L474: - Колонки: ID, Name, Actions. ID и Name — ссылки (синие). Actions — иконка удаления (корзина), есть и у группы «Administrators».
L475: - Строки: 21 developers, 2 test, 1 Administrators — сортировка по ID по убыванию. Пагинация на 3 строках не видна.
L476: 
L477: ## SCR-G2 Модалка «Create New Group»
L478: - Поле с placeholder «Group»; кнопки «Cancel» / «Create» (Create серая при пустом поле); крестик закрытия.
L479: 
L480: ## SCR-G3 Дубль имени группы
L481: - Error toast: заголовок «Secure», текст «An entry could not be added or updated because another entry already exists with the same unique parameters. Please check the entry parameters.»
L482: 
L483: ## SCR-G4 Успешное создание
L484: - Toast «Success» / «Group created successfully»; новая группа (ID 45, «123») первой строкой списка.
L485: 
L486: ## SCR-G5 Удаление группы
L487: - Диалог: заголовок «Remove», текст «Do you want to remove 123?» (имя группы жирным), кнопки «Cancel» / «Remove».
L488: 
L489: ## SCR-G6 Успешное удаление
L490: - Toast «Success» / «Group deleted successfully»; группа исчезла из списка.
L491: 
L492: ## SCR-G7 Детали группы — вкладка «Operations»
L493: - Вкладки «Operations» (активна) и «Permissions». Имя и ID группы на странице НЕ отображаются.
L494: - Кнопка «Update» слева сверху; «Import» и «Export» справа сверху.
L495: - Слева дерево API: «def» → «manager»; «manager» → custom, main, markupgroup, meta, mfa, nodes, partner, rebate, referrals, transfer, user, users. Узлы окрашены (def/manager — красным, users — зелёным); значение цвета не описано.
L496: - Справа: «Set All Permissions for /manager/*» и dropdown со значением «Unset».
L497: - Таблица: Path, Method, Note, Status. Строки вида «/manager/custom/profile/getrange» — getrange; Status — dropdown «Not Specified».
L498: 
L499: ## SCR-G8 Bulk-статус для узла
L500: - Выбран узел «users» (раскрыт «user» → markupgroup, rebate): «Set All Permissions for /manager/users/*», dropdown = «Allowed» → у всех 4 методов (getrange, getuser, getuserpersonalinformation, update) Status = «Allowed».
L501: 
L502: ## SCR-G9 Export
L503: - По «Export» браузер сразу скачивает файл «partnership-test-env4.valetax.internal_test_operations.json» (11,1 КБ). Диалога Cancel / подтверждения нет.
L504: 
L505: ## SCR-G10 Модалка «Import»
L506: - Поле «File», placeholder «Import file», иконка «+»; кнопки «Cancel» / «Import» (Import серая без файла); крестик.
L507: 
L508: ## SCR-G11 Детали группы — вкладка «Permissions»
L509: - Колонки: Email, Permission, Actions (корзина). У пользователя колонка Permission пустая. Пагинация на 1 строке не видна.
L510: 
L511: ## SCR-G12 Удаление пользователя из группы
L512: - Диалог: заголовок «User Removal», текст «Do you want to remove <email>?» (email жирным), кнопки «Cancel» / «Remove».
L513: 
L514: ## Отличия от Wiki/US (CONFLICT)
L515: - Export без диалога Cancel/confirm (S07 Operations п.9).
L516: - На странице деталей нет Group Name и ID (S01 AC Group Details 2).
L517: - Заголовок error toast «Secure».
L518: - Редактирования имени группы в UI не видно («Update the Group», S07 п.7) — «Update» сохраняет статусы операций.
L519: - Колонка «Permission» во вкладке Permissions пустая (S07 «Permission status»).
L520: 
L521: 
L522: =================== sources/S20_UI_screenshots_Administrators_part1.md ===================
L523: # S20 — Скриншоты UI Partnership Area → Permissions → Administrators, часть 1 (предоставлены QA 2026-12-02)
L524: 20 скриншотов тестового стенда. Фактическое поведение сборки, НЕ требование; расхождения с Wiki/US — CONFLICT. Email и имена сотрудников замаскированы (<email>, <name>).
L525: 
L526: ## SCR-A1 Список администраторов
L527: - Заголовок «Administrators», кнопка «Create Administrator», поле поиска справа с placeholder «Enter Email» (иконка лупы).
L528: - Колонки: ID, Email, First Name, Last Name, Actions.
L529: - Actions — 4 иконки: открыть (иконка «внешняя ссылка»), ключ (Set New Password), стрелка-выход (Sign In as), корзина (Delete).
L530: - Сортировка ID по убыванию (5, 4, 3, 2, 1). Пагинация на 5 строках не видна.
L531: 
L532: ## SCR-A2 Поиск
L533: - В поиск введён полный email → в таблице одна строка с этим email.
L534: 
L535: ## SCR-A3 Модалка «Create Administrator»
L536: - Поля: «Email» (Enter email), «Password» (Enter password), «First name» (Enter first name), «Last name» (Enter last name), «Phone» (Enter phone); кнопки «Cancel» / «Create»; крестик.
L537: 
L538: ## SCR-A4 Пустая форма → ошибки
L539: - «Email is required», «Password is required», «First name is required», «Last name is required», «Phone is required» (все поля обязательны).
L540: 
L541: ## SCR-A5 Невалидные значения
L542: - Email «123test.com» → «Invalid email address». Phone «def» → «Invalid phone: only + at the start and digits allowed». Пароль «123» ошибок не вызвал.
L543: 
L544: ## SCR-A6 Валидная форма
L545: - Email «123@test.com», Password «123», First name «f», Last name «d», Phone «+6012356767» → «Create» активна.
L546: 
L547: ## SCR-A7 Успешное создание
L548: - Toast «Success» / «Administrator added successfully»; новая строка ID 6 первой в списке.
L549: 
L550: ## SCR-A8/A9 Иконка «открыть» → страница администратора
L551: - Заголовок «f d» (First Name + Last Name), breadcrumbs «Permissions > Administrators > f d».
L552: - Вкладки «Permissions» (активна) и «Security». Формы редактирования данных администратора (Edit) и блока «Settings» нет.
L553: - Кнопка «Create»; таблица: ID, Name, Expired at, Options («…» и корзина). Строка: 7, Name пустое, «02.12.2026, 09:37:58».
L554: 
L555: ## SCR-A10/A11 «…» → Permission details, вкладка «Info»
L556: - Вкладки «Info» (активна) и «Group». Текст «Expires at 02.12.2026, 09:38:39», кнопка «Copy token». Заголовка и breadcrumbs нет.
L557: 
L558: ## SCR-A12 Вкладка «Group»
L559: - Кнопка «Add»; колонки ID, Name, Options; пустое состояние «No data to show».
L560: 
L561: ## SCR-A13/A14 Модалка «Add the Permission to a group»
L562: - Поле «Group *» (dropdown, placeholder «Group»), в списке поиск «Search...» и группы Administrators, developers, test; кнопки «Cancel» / «Add»; крестик.
L563: 
L564: ## SCR-A15 Группа добавлена
L565: - Toast «Success» / «Permission group added successfully»; строка «2 test» с корзиной в Options.
L566: 
L567: ## SCR-A16/A17 Создание permission
L568: - Кнопка «Create» → модалка «Create»: «Name» (placeholder Name), «Expiration» (date picker, по умолчанию сегодняшняя дата 02.12.2026); кнопки «Cancel» / «Create»; крестик.
L569: 
L570: ## SCR-A18 Пустое имя
L571: - «Name is required».
L572: 
L573: ## SCR-A19 Permission создан
L574: - Toast «Success» / «Permission created successfully»; строки: 7 (Name пустое, «02.12.2026, 09:40:27») и 8 «123» («02.12.2026, 08:40:01») — новая запись внизу (сортировка ID по возрастанию).
L575: - Наблюдение: Expired at записи 7 меняется между скриншотами (09:37:58 → 09:38:39 → 09:40:27); у новой записи с датой «сегодня» время 08:40:01.
L576: 
L577: ## SCR-A20 Удаление permission
L578: - Диалог «Delete Permission» / «Do you want to delete 123 Permission?» (имя жирным) / «Cancel» / «Delete».
L579: 
L580: ## Отличия от Wiki/US (CONFLICT / вопрос)
L581: - Поиск: placeholder «Enter Email»; Wiki — поиск по ID, Email, First Name, Last Name.
L582: - Действие «Edit» (Wiki) в UI — иконка открытия страницы администратора (Permissions / Security); редактирования полей администратора нет.
L583: - Блока «Settings» (S03: Security «below existing Settings») нет — MFA, вероятно, во вкладке «Security».
L584: - Все поля Create Administrator обязательны; правил пароля не видно (пароль «123» принят).
L585: - Список permissions администратора отсортирован по ID по возрастанию (Wiki не задаёт).
L586: - Формат дат «DD.MM.YYYY, HH:MM:SS».
L587: - Expired at permission без имени меняется со временем; время истечения при выборе даты «сегодня» — 08:40:01 (смысл времени/часового пояса не описан).
L588: - Вкладка группы «Permissions» (S19) показывает колонку «Permission» — вероятно, имя permission пользователя (у permission 7 имя пустое) — не подтверждено.
L589: 
L590: 
L591: =================== sources/S21_UI_screenshots_Administrators_part2.md ===================
L592: # S21 — Скриншоты UI Partnership Area → Permissions → Administrators, часть 2 (предоставлены QA 2026-12-02)
L593: 10 скриншотов тестового стенда. Фактическое поведение сборки, НЕ требование. Email/имена сотрудников замаскированы; данные клиентов со скриншота страницы Users не переносились.
L594: 
L595: ## SCR-A21 Permission удалён
L596: - Toast «Success» / «Permission deleted successfully»; в списке осталась запись 7 (Expired at «02.12.2026, 09:40:57» — снова другое время).
L597: 
L598: ## SCR-A22 Вкладка «Security», MFA не настроена
L599: - «MFA Required» — тумблер выключен; «MFA Enabled» — «No». Строк «MFA Activated At» и «Reset MFA» нет.
L600: 
L601: ## SCR-A23 Вкладка «Security», MFA настроена
L602: - «MFA Required» — тумблер включён; «MFA Enabled» — «Yes»; «MFA Activated At» — «02.12.2026, 08:43:01»; «Reset MFA» — кнопка «Reset MFA».
L603: 
L604: ## SCR-A24/A25 Set New Password (иконка ключа)
L605: - Модалка «Set new password»: поле «Password» (placeholder «Enter new password»); кнопки «Cancel» / «Update»; крестик.
L606: 
L607: ## SCR-A26 Пароль обновлён
L608: - Toast «Success» / «Password updated successfully».
L609: 
L610: ## SCR-A27/A28 Sign In as (иконка стрелки)
L611: - Диалог «Sign In» / «Do you want to sign in as under f d user?» (имя жирным) / «Cancel» / «Sign In».
L612: 
L613: ## SCR-A29 Sign In as для пользователя с группами
L614: - Error toast «Secure» / «SignInAs is only allowed for users without groups (clients)».
L615: 
L616: ## SCR-A30 Успешный Sign In as
L617: - Toast «Success» / «Signed successfully as <email>»; открыта страница «Users» (первый пункт меню, активен «Users»); буква аватара в шапке сменилась.
L618: 
L619: ## Отличия от Wiki/US/багов (CONFLICT / вопрос)
L620: - Текст toast после смены пароля «Password updated successfully» ≠ «Password successfully saved» (баг 21471).
L621: - Sign In as разрешён только для пользователей без групп (toast «SignInAs is only allowed for users without groups (clients)») — правило в Wiki не описано.
L622: - Названия полей MFA в UI: «MFA Required» / «MFA Enabled» / «MFA Activated At» / «Reset MFA» ≠ S03 («Required multi‑factor authentication», «Status: Enabled/Disabled», «MFA activated at»).
L623: - Не показаны: диалог удаления администратора, диалог удаления группы из permission (вкладка Group), запрос MFA-кода при Reset MFA, поведение кнопки Back после Sign In as.
L624: 
L625: 
L626: =================== sources/S22_UI_screenshots_Audit.md ===================
L627: # S22 — Скриншоты UI Partnership Area → Audit (предоставлены QA 2026-12-02)
L628: 8 скриншотов тестового стенда. Фактическое поведение сборки, НЕ требование; расхождения с Wiki/US — CONFLICT.
L629: 
L630: ## SCR-AU1 Список
L631: - Пункт верхнего меню «Audit», заголовок «Audit».
L632: - Фильтры: «Path» (placeholder «Enter path», иконка лупы), «Administrator ID» (placeholder «Enter Administrator ID», лупа), «Created At» (одно поле «Select date range» с иконкой календаря).
L633: - Колонки: ID, Path, Admin ID (ссылка, синий), Created At, Details (иконка открытия).
L634: - Created At в формате «02.12.2026, 08:45:37» (DD.MM.YYYY, HH:MM:SS). Сортировка по убыванию (ID 1049 → 1040, время убывает).
L635: - Пагинация: «10 rows», страницы 1 2 3 4 5 … 104, стрелки.
L636: - Примеры Path: /def/manager/permission/group/RemovePermissionFromGroup, /def/manager/user/SetPassword, /manager/mfa/setrequired, /manager/mfa/status, /manager/mfa/reset.
L637: 
L638: ## SCR-AU2/AU3 Ссылка Admin ID
L639: - Клик по Admin ID «2» → открыта страница администратора (URL …/permissions/users/2?permissions=1-10), заголовок с именем, breadcrumbs «Permissions > Administrators > <имя>», вкладки Permissions / Security.
L640: 
L641: ## SCR-AU4 Фильтр по Administrator ID
L642: - «Administrator ID» = 3 → все строки с Admin ID 3; пагинация до 19 страниц.
L643: - Примеры Path: /def/manager/group/Delete, /def/manager/group/Create, /manager/rebate/profile/securities/CopySecurity, /manager/rebate/profile/CopySecurities, /manager/rebate/profile/securities/Update.
L644: 
L645: ## SCR-AU5 Детали записи — вкладка «General»
L646: - Заголовок «Audit Record 1027», breadcrumbs «Diagnostic > Audit > Audit Record 1027».
L647: - Вкладки «General» (активна по умолчанию), «Arguments», «Result», «Exception» (серая/неактивная для успешной записи).
L648: - Поля: ID 1027; Path /manager/rebate/profile/securities/Update; Admin ID 3 (обычный текст, не ссылка); Created At 02.12.2026, 07:34:59.
L649: 
L650: ## SCR-AU6 Вкладка «Arguments»
L651: - Блок с текстом «?securityId=85».
L652: 
L653: ## SCR-AU7 Вкладка «Result»
L654: - Блок с JSON-ответом (массив объектов section / isValid / markupGroupTotal / mismatches …), переносы строк.
L655: 
L656: ## SCR-AU8 Комбинированный фильтр
L657: - «Path» = «mfa» и «Administrator ID» = 3 → только записи с «mfa» в Path (частичное совпадение) и Admin ID 3; 2 страницы.
L658: 
L659: ## Отличия от Wiki/US (CONFLICT / вопрос)
L660: - Формат Created At «DD.MM.YYYY, HH:MM:SS» ≠ Wiki «YYYY‑MM‑DD HH:MM».
L661: - Названия: колонка «Admin ID» и фильтр «Administrator ID» ≠ Wiki «User Id» / «User ID Search field».
L662: - Date range — одно поле «Select date range», а не два поля From / To.
L663: - В General поле Admin ID — не ссылка (Wiki: «Hyperlinked ID»).
L664: - Вкладка Exception для успешной записи неактивна (Wiki: «must remain empty»).
L665: - Audit — пункт верхнего меню, breadcrumbs «Diagnostic > Audit».
L666: - В Audit логируются и операции чтения (например /manager/mfa/status).
L667: - Не показаны: открытый date picker, запись с ошибкой (Exception), пустой Result («No results found»).
