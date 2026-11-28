# Feature #30700 «Add Agent Code in CT» — консолидированные требования (генерация недостающего покрытия)

Источники: Azure DevOps (MCP, read-only, 2026-11-22) — Feature #30700, US #30496, #30563, #30653, #32445, BA task #21873; Wiki — локальный снимок 3b9732bbc (2026-11-21), копии в `sources/W1…W7`; диаграммы US-30496 — `sources/D1`, `sources/D2`.
Недоступные источники S06–S09 (скриншоты в Description Feature, S3 403) и S19–S21 (картинки BA task 21873): решение QA Engineer 2026-11-22 — на AC не влияют.
Текст AC приведён дословно. Wiki не заменяет AC стори; расхождения — в разделе «Конфликты».

## ОБЛАСТЬ ГЕНЕРАЦИИ (только эти требования — существующие сьюты Qase 2406/2407 их не покрывают)

Существующее покрытие в Qase (НЕ генерировать повторно): сьют 2406 «30496 [MA] add Agent Code to CT strategy» (кейсы 10891–10922) покрывает все AC US-30496 для Member Area web; сьют 2407 «30563 Mobile | Add Agent Code to CT» (кейсы 10923–10945) покрывает AC 1–10, 12, 14, 16 US-30563.

В область генерации входят:
- G1. US-30653 — все AC 1–9 (Manager Area: хранение и отображение Agent Code / Agent recipient / Partner Code / Partner Recipient, Audit, автоподстановка Partner Code).
- G2. US-32445 — AC 1, 2, 4 и правила наследования/приоритета настройки из Wiki W3/W4 (Manager Area: настройка Agent Code на уровнях Node и User/Partner; значение Not specified; приоритет User над Node). AC 3 и 5 уже покрыты кейсами 10916–10919, 10944 — включать только как проверку в составе сценария настройки, без отдельного кейса.
- G3. US-30563 (Mobile) — AC 11 (PER fee остаётся у Master / MM), AC 13/15 (значение Allowed: поле показывается и используется), AC 6 по каждому типу комиссии (Entry / Subscription / Performance Fee) — в мобильном сьюте нет кейса PER fee, нет кейса Allowed, нет разбивки по типам комиссии.
- G4. Комментарий DEV к Feature: endpoint `user.agent.code.isEnabled` (без тела запроса, возвращает BOOL). Связь возвращаемого значения с настройкой в требованиях не описана.

---

## Feature #30700 — Add Agent Code in CT
State: In Development · Rev 11 · Sprint 93 · Area Product Hub · Tags: 03.12.2026; Refined
Children: #30496, #30563, #30653, #32445. Related: #21873.

Description:
Add optional Agent Code to the Copy Trading connection flow (web + mobile) and update commission routing so that all Agent commission (from Entry Fee / Subscription Fee / Performance Fee "Agent Reward") can be reassigned to a specific Agent without changing rebate logic or PER fee logic. Manager Area must provide full visibility of which Agent Code was used, which Agent receives the commission, and how fees were paid

Scope
1. Member Area (web) & Mobile app
- Extend Connect to Strategy popup/screen to include an optional Agent Code field under Partner Code.
- Validation:
  - Agent Code uses same format and "must exist in system" rule as Partner Code.
  - Field is optional; empty value keeps current behavior.
- Routing rules:
  - If Agent Code is filled and valid: all Agent commission from Entry / Subscription / Performance Agent Reward is assigned to the Agent resolved from this code.
  - If Agent Code is empty: existing partner-based Agent commission logic remains unchanged.
  - Rebates follow the existing Partner Code / registration partner rules.
  - PER fee remains with Master / Money Manager in all cases.
2. Backend / data model
- On creation of a CT investor connection, store:
  - Agent Code used (nullable).
  - Agent recipient (Agent ID/login) who receives Agent commission for this connection, resolved from Agent Code or default logic. [image link: https://ppl-ai-file-upload.s3.amazonaws.com/web/direct-files/attachments/images/163339466/abcd8cd6-42a4-4511-8fbf-064ea23179b7/image-2.jpg]
3. Manager Area – Investors
- Copy Trading → Investors (list):
  - Add columns Agent Code and Agent recipient. [image link: https://ppl-ai-file-upload.s3.amazonaws.com/web/direct-files/attachments/images/163339466/ae72c55a-695b-45cb-9b7c-b2604aaf12e4/image-2.jpg]
- Copy Trading → Investors → Investor details → General tab:
  - Add read-only fields Agent Code and Agent recipient. [image link: https://ppl-ai-file-upload.s3.amazonaws.com/web/direct-files/attachments/images/163339466/3aa94e4b-cc2d-4d50-ba29-37a27e8c2b30/image-3.jpg]
- Copy Trading → Investors → Investor details → Audit tab:
  - On strategy connection creation, write an audit record with:
    - Agent Code used (or "Not set"),
    - Agent recipient,
    - Connection creation date/time.
4. Manager Area – Managers
- Copy Trading → Managers → Manager details → Investors tab:
  - Add columns Agent Code and Agent recipient for each investor row under that manager.
- Managers list and Manager details → General tab remain unchanged (no new Agent Code fields).
5. Manager Area – Manager Reports
- Copy Trading → Manager Reports:
  - Keep existing columns (Commission, Commission in USD, Agent Commission in USD, Paid to Agent, etc.). [image link: https://ppl-ai-file-upload.s3.amazonaws.com/web/direct-files/attachments/images/163339466/4c519650-af24-4726-bda5-2fb196910734/image.jpg]
  - Add columns Agent Code and Agent recipient for all CT fee rows.
  - Values must be consistent with Agent Commission in USD and Paid to Agent.

Comments (DEV, 2026-11-16):
- "added new endpoint: + user.agent.code.isEnabled (no request-body required) returns BOOL"
- "Active CRM build: <ссылка на билд опущена — не требование>"

---

## US-30496 — [MA] add Agent Code to CT strategy
State: Ready For Testing · Rev 49 · Tags: 03.12.2026; BE; BE refined; Refined
Description: Add optional Agent Code field to the existing Connect to Strategy modal and update copy-trading commission routing logic so Agent commission can be assigned to another Agent without changing rebate logic.
Attachments (diagrams): `CT config.drawio.png`, `Fee calculation and distribution for EF _ SF _ PF.drawio (1).png` → `sources/D1_CT_config_diagram.md`, `sources/D2_Fee_distribution_diagram.md`.

Acceptance Criteria:
1. The Connect to Strategy modal must contain a new optional Agent Code field placed directly under Partner Code.
2. Agent Code must use the same format, length, and existence validation rules as Partner Code.
3. If Agent Code is filled and valid, the system must allow submission and save Agent Code for the strategy connection.
4. If Agent Code is filled and invalid, the system must block submission and display a validation error.
5. If Agent Code is empty, the system must allow submission and apply the existing default partner logic.
6. Agent Code must affect only Agent commission recipient logic. It must not affect rebate routing or PER fee routing.
7. If Agent Code is filled, the Agent Reward part of Entry Fee, Subscription Fee, and Performance Fee must be assigned to the Agent resolved from Agent Code, regardless of whether Partner Code is filled or empty.
8. If Agent Code is empty, the Agent Reward part of Entry Fee, Subscription Fee, and Performance Fee must follow the existing logic:
   - if Partner Code is filled, use the partner resolved from Partner Code;
   - if Partner Code is empty, use the default registration partner structure.
9. For Entry Fee, Subscription Fee, and Performance Fee, the remaining part of the fee must always stay with the Money Manager.
10. Rebate routing must continue to work as before:
   - if Partner Code is filled, rebates go to the partner resolved from Partner Code;
   - if Partner Code is empty, rebates go to the user's registration partner.
11. PER fee for the Money Manager must remain unchanged and must not be affected by Agent Code or Partner Code.
12. The system must support all four combinations of Agent Code and Partner Code values:
   - Agent Code filled / Partner Code filled
   - Agent Code filled / Partner Code empty
   - Agent Code empty / Partner Code filled
   - Agent Code empty / Partner Code empty
13. The implemented logic must be reflected in:
   - Copy Trading – Recipient Resolution and Manager Area Configuration
   - Fee Calculation and Distribution for Entry / Subscription / Performance Fee
14. System must provide configuration on Node and Partner level to control Agent Code visibility and usage (Hidden / Allowed).
15. If for a Partner Allow manage Partner Codes = Hidden or Agent Code config is Hidden for that Node/Partner, Agent Code must not be shown, validated, or used; Agent commission must follow the existing default partner logic.

---

## US-30563 — Mobile | Add Agent Code to CT
State: Ready For Testing · Rev 42 · Tags: 03.12.2026; Mobile; Refined
Description: Add a new optional Agent Code field to the existing Connect to Strategy flow in the mobile application and update commission distribution logic so Agent commission can be reassigned to another Agent during strategy connection. This change must not affect rebate logic, and PER fee must continue to remain with the Master / MM

Acceptance Criteria:
1. Mobile app must show a new optional Agent Code field in the existing Connect to Strategy flow, directly below Partner Code.
2. Agent Code must use the same format, length, and existence validation rules as Partner Code.
3. If Agent Code is filled and valid, the mobile app must allow submission, save Agent Code for the strategy connection, and use it to resolve the Agent commission recipient.
4. If Agent Code is filled and invalid, the mobile app must block submission and show a validation error.
5. If Agent Code is empty, the mobile app must allow submission and apply the existing default Agent commission logic.
6. If Agent Code is filled, the Agent Reward part of Entry Fee, Subscription Fee, and Performance Fee must be assigned to the Agent resolved from Agent Code.
7. If Agent Code is empty and Partner Code is filled, the Agent Reward part of Entry Fee, Subscription Fee, and Performance Fee must follow the current logic for Partner Code.
8. If both Agent Code and Partner Code are empty, the Agent Reward part of Entry Fee, Subscription Fee, and Performance Fee must follow the current default partner structure.
9. Rebate logic must remain unchanged:
   - if Partner Code is filled, rebates go to the partner specified in Partner Code;
   - if Partner Code is empty, rebates go to the user's registration partner.
10. The remaining part of Entry Fee, Subscription Fee, and Performance Fee must always remain with Master / Money Manager.
11. PER fee must always remain with Master / Money Manager and must not be affected by Agent Code or Partner Code.
12. Agent Code must affect only Agent commission recipient logic and must not change rebate routing or PER fee routing.
13. System must provide configuration on Node and Partner level to control Agent Code visibility and usage (Hidden / Allowed).
14. If Agent Code is Hidden for a Node/Partner (including when Display Partner Code field = Hidden), Agent Code must not be shown, validated, or used; Agent commission must follow the existing default partner logic.
15. System must provide configuration on Node and Partner level to control Agent Code visibility and usage (Hidden / Allowed).
16. If for a Partner Display Partner Code field= Hidden or Agent Code config is Hidden for that Node/Partner, Agent Code must not be shown, validated, or used; Agent commission must follow the existing default partner logic.

---

## US-30653 — Manager Area : Track Agent Code routing
State: Ready For Testing · Rev 53 · Tags: 03.12.2026; BE; BE refined; Refined
Description: Add Agent Code , Partner Code tracking to Manager Area for Copy Trading investor connections. Internal users must be able to see which Agent Code was used, which Agent receives Agent commission,Partner code and partner code recipient and whether routing follows default logic or Agent Code logic

Scope
- Store Agent Code , resolved Agent recipient,Partner Code, Partner Recipient on CT investor connection.
- Show this data in Copy Trading → Investors and Investor details.
- Show this data in Copy Trading → Managers → Manager details → Investors tab.
- Show this data in Copy Trading → Manager Reports.
- Do not change Managers list or Manager General strategy screens.

Acceptance Criteria:
1. System must store for each Copy Trading investor connection:
   1. Agent Code value used during connection (can be empty).
   2. Agent recipient (Agent ID/email) who receives Agent commission for this connection.
   3. Partner Code
   4. Partner Recipient
2. In Copy Trading → Investors → list, system must add and display:
   1. Agent Code column.
   2. Agent recipient column.
   3. Partner Code
   4. Partner Recipient
3. In Copy Trading → Investors → Investor details → General tab, system must add and display read-only fields:
   1. Agent Code (empty / "Not set" if not used).
   2. Agent recipient (Agent name/email or ID).
   3. Partner Code
   4. Partner Recipient
4. In Copy Trading → Managers → Manager details → Investors tab, system must add and display for each investor row:
   1. Agent Code column.
   2. Agent recipient column.
   3. Partner Code
   4. Partner Recipient
5. In Copy Trading → Manager Reports, system must add and display for each row in Data (details pop up (data) :
   1. Agent Code used for the investor connection.
   2. Agent recipient
   3. Partner Code
   4. Partner Recipient
6. Copy Trading → Managers list and Manager details → General tab must remain unchanged. No new Agent Code fields or columns are added there.
7. In Copy Trading → Investors → Investor details → Audit tab, system must store and display history for strategy connection creation, including:
   1. Agent Code used during connection.
   2. Agent recipient who receives Agent commission for this connection.
   3. Partner Code
   4. Partner Recipient
   5. Date/time when the connection was created.
   (Note: check if it is possible , if it is hard to get and display the data here we can ignore this part)
8. If, at the moment of creating a Copy Trading investor connection, Partner Code is empty in the data coming from the Member Area, the system must automatically resolve and store the investor's real default Partner Code (according to the existing "registration partner / default partner" logic) as the Partner Code for this connection.
9. All places introduced by this task (stored fields, Investors list, Investor details, Manager Investors tab, Manager Reports data popup, Audit tab) must show this resolved Partner Code and Partner Recipient as if they were explicitly provided during connection creation.

---

## US-32445 — Manager Area : Add Agent Code configuration Rule
State: Ready For Testing · Rev 53 · Tags: 03.12.2026; BE; FE; Refined
Description: Add in Manger Area -> Users-> Partnership a configuration for Agent Code enabling. Add in Manager Area -.Nodes -> Partnership Settings a configuration for Agent Code enabling

Acceptance Criteria:
1. Manager area must provide a configuration that controls Agent Code visibility and usage ( Hidden / Allowed/Not specified) per Node and Partner.
2. If Agent Code is Allowed, the field is shown in user flows (such as strategy connection) and participates in Agent commission routing.
3. If Agent Code is Hidden, the field is not shown and is excluded from validation; Agent commission follows the existing default partner structure.
4. Existing Partner Code management in the Manager area must remain unchanged, and Agent Code configuration must not affect current Partner Code behavior.
5. Manager area must respect the existing Display Partner Code field setting: when this setting is Hidden for a partner, Agent Code is automatically disabled for that partner (field hidden, not validated, not used in routing), regardless of Agent Code display settings.

---

## BA task #21873 (Related, Done) — Add "Agent Code" field in Copy Trading connection flow with updated commission logic
Business Goal: Increase flexibility of commission distribution in Copy Trading by allowing reassignment of Agent commission (part from performance, subscription, entry fees) to another Agent without affecting rebate logic.
Scope of Changes: 1. UI changes — Add new optional field Agent Code (text input); The value format = same format as Partner Code; Field is optional; Validation same as Partner Code (must exist in system); The modal will contain: Partner Code (existing), Agent Code (new). 2. Commission Logic (New Rules) — A. If Agent Code IS filled: Agent commission → goes to Agent specified in Agent Code; PER fee (Performance Fee) → remains with Master (MM); Rebates → unchanged logic (Go to the user's registration partner OR to partner specified in Partner Code (if filled)). B. If Agent Code is NOT filled: Current logic remains unchanged: Agent commission goes according to existing partner structure; PER fee → MM; Rebates → existing logic.
Target Audience / Users: users who promote strategies. Products Affected: Manager Area, Mobile App, Member Area.
Attachments: 3 изображения (image.png) — см. реестр источников.

---

## Wiki (дословные выдержки; Wiki уточняет термины, не заменяет AC)

### W1 — Copy Trading: Commission Distribution Logic for Partner Code and Agent Code (sources/W1_CT_Commission_Distribution_Logic.md)
**1.8 Agent Code visibility**
-------------------------------------
Agent Code field visibility and usage are not enabled by default.  
Visibility of Agent Code must be controlled by configuration on Node level and Partner level, with values **Hidden / Allowed**, similar to the existing **Allow manage Partner Codes** setting.
* * *

## **2. General Rules**

2.1 Agent commission logic
--------------------------

Agent commission is the agent part of:
*   Entry Fee
    
*   Subscription Fee
    
*   Performance Fee
    
If **Agent Code is filled and valid**, all Agent commission for these fee types is assigned to the Agent resolved from Agent Code.
If **Agent Code is empty**, Agent commission follows the existing default partner structure.

2.2 Rebate logic
----------------

Rebate logic remains unchanged.
If **Partner Code is filled and valid**, rebates are assigned to the partner resolved from Partner Code.
If **Partner Code is empty**, rebates are assigned to the user’s registration partner.

2.3 Money Manager logic
-----------------------

The Money Manager always keeps the remaining part of Entry Fee, Subscription Fee, and Performance Fee after Agent commission is calculated from these fees. Agent Code and Partner Code do not change this remaining part; they only control who receives the Agent commission and rebates.

2.4 Performance Fee logic
-------------------------

The Money Manager Performance Fee recipient is not changed by Agent Code or Partner Code.

**2.5 Agent Code field visibility logic**  

- Agent Code field is displayed and can be used during strategy connection only if it is **Allowed** by configuration for the relevant Node and Partner.
If for a partner the setting **Allow manage Partner Codes = Hidden**, Agent Code field must also be hidden during strategy connection and excluded from validation checks

- If for the relevant partner **Allow manage Partner Codes = Hidden**, the system must hide the **Agent Code** field in user flows (such as account creation and strategy connection) and exclude Agent Code from validation and commission routing. In this case, Agent commission follows the existing default partner structure.
* * *

## **3. Distribution Cases**

### W3 — [MA] Partnership section (sources/W3_MA_Partnership_section.md)
-- _IB Code_
-- _Main IB_ - read-only. The value is configured in Partnership Area and displayed in Manager Area for information only.
-- _Partnership Cashback_ - read-only. The value is configured in Partnership Area and displayed in Manager Area for information only.
-- _Display Partner Code field_
-- _Forbid registration with Partner Code_ 
-- _Allow manage Partner Codes_ - see flows in [Partnership -> Partner Codes](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/1121/Partnership-Partner-Codes)
-- _Allow manage Agent Codes_ - used in logic [Copy Trading: Commission Distribution Logic for Partner Code and Agent Code](/Business-Analysis/Member-Area/Copy-Trading/Strategy-Connection,-Fees-Charging,-and-Money-Manager-Payout-Flow/Copy-Trading:-Commission-Distribution-Logic-for-Partner-Code-and-Agent-Code)
-- _Limit on additional Partner Codes_

_Display Agent Code field_ setting
----------------------------------

1.  System should allow to set the following values for **Display Agent Code field**:  
    -- _Not specified_ – system should apply setting specified for the level above (_Not specified_ = _Display_).  
    -- _Display_ – Agent Code should be displayed for the user and Partners below (if not overridden for the user level below).  
    -- _Hide_ – Agent Code should be hidden for the user and Partners below (if not overridden for the user level below).
    
2.  **Display Agent Code field** setting can be set on **User** and **Node** levels.
    
3.  Setting value that is set on the **User** level should have a higher priority than setting set at the **Node** level.

_Note: Manager area must respect the existing **Allow manage Partner Codes** setting: when this setting is **Hidden** for a partner, Agent Code is automatically disabled for that partner (field hidden, not validated, not used in routing), regardless of Agent Code display settings._

### W4 — [MA] Nodes (sources/W4_MA_Nodes.md)
**Partnership Settings**
-- _Partnership Cashback_
-- _Display Partner Code field_ 
-- _Allow manage Partner Codes_ 
-- _Allow manage Agent Codes_ 
-- _Limit on custom Partner Codes_

_Agent Code setting_
--------------------

System should apply **Agent Code** setting according to the rule:
**VALUES:**  
-- _Not specified_ – system should apply setting specified for the parent Node (_Not specified_ = _Display_).  
-- _Display_ – Agent Code should be displayed for the Node and child Nodes (if not overridden on the level below).  
-- _Hide_ – Agent Code should be hidden for the Node and child Nodes (if not overridden on the level below).
**PRIORITY:**  
-- **Agent Code** setting can be set on User and Node levels.  
-- Setting value that is set on the User’s level should have a higher priority than setting set at the Node level.

### W5 — [MA] Investors (sources/W5_MA_Investors.md)
As a User, I want to be able to view list of _Investors_, so than I have access to _Investors_ detailsview.

**Path**: /manager/ct/investors

# Acceptance criteria:

1. System should allow to view list of _Investors_.
1. Investors list is available in _Manager Area_ -> _Copy Trading_ -> _Investors_ section.
1. For each Investor, the following data should be shown:
-- _Id_ 
-- _User_ - clickable, opens user's details page.
-- _Master_ - Account Number of the _Strategy_ owner.
-- _Investor_ - Account Number of Investor who connected to the _Strategy_.
-- _Coefficient_ - _Coefficient_ with that _Investor_ connected to the _Strategy_.
-- _HWM_ 
-- _Agent Code_
-- _Agent Commission, USD_ 
-- _Commission, USD_ 
-- _Realized Profit, USD_
1. Data in the list is sorted by _ID_ in descending order.
1. System should allow to search data in the table.
1. For each Investors, the following options are available:
-- _View_ 
1. Investor's details devided into the tabs:
-- GENERAL
-- AUDIT
-- DEBUG

## GENERAL
1. The following data should be shown on GENERAL section:
-- _User_ - clickable, opens user's details page.
-- _Master_ 
-- _Allow closing of open trades_ 
-- _Coefficient_ 
-- _HWM_ 
-- _Agent recipient_ (Agent ID/email) who receives Agent commission for this connection.
-- _Agent Code_
-- _Agent Commission, USD_ 
-- _Commission, USD_ 
-- _Realized Profit, USD_
**Yield Chart State**
-- _Rebuild_
-- _Last Deal ID_
-- _Last Deal Timestamp_
-- _Last Withdrawal_
-- _Initial Balance_
-- _Balance_
-- _Rebuild Yield Chart_ option

## AUDIT
1. System should allow to view Audit logs for the Investor.
1. For each entry, the following data should be shown:
-- _Id_ 
-- _Created at_ 
-- _Actor_ 
-- _Reason_ 
-- _IP address_ 
-- _User Agent_ 
-- _Comment_ 
1.   system must store and display history for strategy connection creation, including:
    --  Agent Code used during connection.
    --  Agent recipient who receives Agent commission for this connection.
    --  Date/time when the connection was created.

### W6 — [MA] Managers, вкладка Investors (sources/W6_MA_Managers.md)

### INVESTORS
1. System should allow to view Manager's investors list.
1. For each Investor the following data should be shown:
-- _Id_ 
-- _User_ 
-- _Area_ 
-- _Master_ 
-- _Investor_  
-- _Coefficient_ 
-- _HWM_ 
-- _Agent Code_
-- _Agent recipient_ (Agent ID/email) who receives Agent commission for this connection.
-- _Agent Commission, USD_  
-- _Commission, USD_  
-- _Realized Profit, USD_  
-- _Actions_ 

### W7 — [MA] Manager Reports (sources/W7_MA_Manager_Reports.md)
As a User, I want to be able to view list of Manager Reports, so than I have access to Managers view and management.

**Path**: /manager/ct/Manager-reports

## Acceptance criteria:

1. System should allow to view list of Manager Reports.
1. Partner Programs list is available in _Manager Area_ -> _Partnership_ -> _Manager Reports_ page.
1. For each Manager Report, the following data should be shown:
-- _Id_ 
-- _User_ 
-- _Master_ - Account Number of the selected Strategy.  
-- _Investor_ - Investor's Account Nimber, that connected to the Strategy.
-- _Type_ - commition type: _Entry Fee_ / _Subscription Fee_ / _Performance Fee_
-- _From_ - from date and time
-- _To_ - to date and time
-- _Realized Profit_  
-- _Realized Profit In Usd_  
-- _Commission_  
-- _Commission In Usd_ 
-- _Agent Code_
-- _Agent recipient_ (Agent ID/email) who receives Agent commission for this connection.
-- _Agent Commission In Usd_  
-- _Paid to Manager_  
-- _Paid to Agent_ 
-- _View data_ option
1. Data in the list is sorted by _ID_ in descending order.
1. System should allow to search data by:
-- _Manager Login_
-- _Investor Login_
-- _From date_
-- _To date_

### W2 — Connect or Disconnect Strategy (sources/W2_Connect_or_Disconnect_Strategy.md), сообщения об ошибках
| Agent code validation | _Wrong agent code_ |

### D1/D2 — диаграммы US-30496 (sources/D1_CT_config_diagram.md, sources/D2_Fee_distribution_diagram.md)
- D2: "Is Agent commission configured for this fee" — No → "Full fee amount is kept by Money Manager"; Yes → "Agent commission part = Fee amount × Agent percentage (for EF / SF / PF)" → "Agent commission part is paid to resolved Agent commission recipient" → "Remaining part of fee = Fee amount − Agent commission part" → "Remaining part of fee is kept by Money Manager (strategy owner)".

---

## Конфликты и вопросы (для open_questions; не придумывать поведение)
- C1 (CONFLICT): Manager Reports — US-30653 AC-5 требует поля «for each row in Data (details pop up (data)»; Feature (п.5) и Wiki W7 — колонки Agent Code / Agent recipient в списке Manager Reports. Partner Code / Partner Recipient в Wiki W7 отсутствуют.
- C2 (CONFLICT): Значения настройки — US-32445 AC-1 «Hidden / Allowed/Not specified»; Wiki W3/W4 — «Not specified / Display / Hide» (поле «Display Agent Code field», в списке настроек — «Allow manage Agent Codes»).
- C3 (CONFLICT): Зависимость от настроек Partner Code — US-30496 AC-15 и Wiki W1/W3 — «Allow manage Partner Codes = Hidden»; US-30563 AC-14/16 и US-32445 AC-5 — «Display Partner Code field = Hidden».
- C4 (NEEDS_CLARIFICATION): Уровни настройки — US-32445 «per Node and Partner»; Wiki W3/W4 — «User and Node levels», приоритет User над Node. Наследование по цепочке партнёров (Partner above) в Wiki W3 описано для Display Partner Code field, для Agent Code — «level above».
- C5 (NEEDS_CLARIFICATION): Endpoint `user.agent.code.isEnabled` — не описано, при каких условиях возвращается true/false.
- C6 (NEEDS_CLARIFICATION): US-30653 AC-7 (Audit) помечен «check if it is possible, if it is hard ... we can ignore this part».
- C7 (NEEDS_CLARIFICATION): Формат Agent recipient — AC-1.2 «Agent ID/email», AC-3.2 «Agent name/email or ID»; формат Partner Recipient не описан.
- C8 (NEEDS_CLARIFICATION): Wiki W5 (список Investors) и W6 (Managers → Investors) не содержат Partner Code / Partner Recipient, которые требует US-30653.
- C9 (CONFLICT): Значение по умолчанию — Wiki W1 п.1.8 «Agent Code field visibility and usage are not enabled by default»; Wiki W3/W4 — «Not specified = Display».
