<!-- Копия Wiki-страницы из локального снимка (3b9732bbc 2026-11-21), путь: Member-Area/Copy-Trading/Strategy-Connection,-Fees-Charging,-and-Money-Manager-Payout-Flow/Copy-Trading%3A-Commission-Distribution-Logic-for-Partner-Code-and-Agent-Code.md -->

**Overview**
--------

This article describes how commission recipients are determined during and after Copy Trading strategy connection when **Partner Code** and/or **Agent Code** are used.
The purpose of this logic is to separate:
*   **Agent commission recipient**  controlled by **Agent Code**
    
*   **Rebate recipient**  controlled by **Partner Code**
    
*   **Money Manager payout**  unchanged
    
*   **PER / Performance Fee for Money Manager**  unchanged
- **Remaining part of Entry/Subscription/Performance Fee** that always stays with the **Money Manager (strategy owner)** after Agent commission is paid out.
    
The logic applies to the following fee types:
*   Entry Fee
    
*   Subscription Fee
    
*   Performance Fee
    

* * *

## **1. Definitions**


**1.1 Agent Code**
--------------

**Agent Code** is an optional value entered during strategy connection.
If Agent Code is provided and valid, it determines the **Agent recipient** for Agent commission.

**1.2 Agent recipient**
-------------------

**Agent recipient** is the actual Agent account that receives Agent commission for the strategy connection.
This recipient can be determined:
*   by **Agent Code**, if Agent Code is entered;
    
*   by the **existing partner structure**, if Agent Code is not entered.
    

**1.3 Partner Code**
----------------

**Partner Code** is an optional value entered during strategy connection.
If Partner Code is provided and valid, it determines the **Partner recipient** for rebates.

**1.4 Partner recipient**
---------------------

**Partner recipient** is the actual partner account that receives rebates.
This recipient can be determined:
*   by **Partner Code**, if Partner Code is entered;
    
*   by the user’s **registration partner**, if Partner Code is not entered.
    

**1.5 Money Manager payout**
------------------------

Money Manager payout logic is not changed by Agent Code or Partner Code.

**1.6 Performance Fee for Money Manager**
-------------------------------------

The **Money Manager (MM)** always keeps the MM part of Performance Fee.
Agent Code and Partner Code do not change the MM Performance Fee recipient.

**1.7 Remaining fee part**
------------------------------------- 
After Agent commission is calculated from Entry Fee, Subscription Fee, or Performance Fee, the **remaining part of that fee is always kept by the Money Manager (strategy owner)**.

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

Case 1: Agent Code is empty, Partner Code is empty
--------------------------------------------------

Input
-----

*   Agent Code: not provided
    
*   Partner Code: not provided
    

Result
------

*   Agent commission from Entry Fee, Subscription Fee, and Performance Fee follows the **existing default partner structure**
    
*   Rebates are assigned to the user’s **registration partner**
    
*  Money Manager receives and keeps the remaining part of Entry Fee, Subscription Fee, and Performance Fee after Agent commission is paid out.
    
*   Performance Fee for the Money Manager remains unchanged
    

Summary
-------

This is the default current behavior when no codes are used.

* * *

Case 2: Agent Code is empty, Partner Code is filled
---------------------------------------------------

Input
-----

*   Agent Code: not provided
    
*   Partner Code: provided and valid
    

Result
------

*   Agent commission from Entry Fee, Subscription Fee, and Performance Fee follows the **existing logic with Partner Code**
    
*   Rebates are assigned to the partner resolved from **Partner Code**
    
*   Money Manager receives and keeps the remaining part of Entry Fee, Subscription Fee, and Performance Fee after Agent commission is paid out.
    
*   Performance Fee for the Money Manager remains unchanged
    

Summary
-------

Partner Code affects rebates, while Agent commission still follows the existing structure because Agent Code is not used.

**Example – Performance Fee, Agent Code empty**
-------------------------------------------

Assume:
*   Profit: 100
    
*   Performance Fee: 30% → fee = 30
    
*   Agent commission: 25% of the Performance Fee
    
Flow:
1.  Fee for MM is calculated: **30**.
    
2.  Agent commission part = 25% of 30 = **7.5**.
    
3.  **Agent Code is empty** → agent commission **7.5** goes to the agent/partner from the existing partner structure (Partner Code / registration), not to MM.
    
4.  Remaining part of the fee = 30 − 7.5 = **22.5** → stays with the **Money Manager**.
    
So in “Agent Code empty” case:
*   Agent/partner still gets **7.5** via old logic.
    
*   MM keeps the **remaining 22.5**.

* * *

Case 3: Agent Code is filled, Partner Code is empty
---------------------------------------------------

Input
-----

*   Agent Code: provided and valid
    
*   Partner Code: not provided
    

Result
------

*   All Agent commission from Entry Fee, Subscription Fee, and Performance Fee is assigned to the Agent resolved from **Agent Code**
    
*   Rebates are assigned to the user’s **registration partner**
    
*   Money Manager receives and keeps the remaining part of Entry Fee, Subscription Fee, and Performance Fee after Agent commission is paid out.
    
*   Performance Fee for the Money Manager remains unchanged
    

Summary
-------

Agent Code overrides the default Agent commission recipient, while rebates still go to the registration partner because Partner Code is empty.

* * *

Case 4: Agent Code is filled, Partner Code is filled
----------------------------------------------------

Input
-----

*   Agent Code: provided and valid
    
*   Partner Code: provided and valid
    

Result
------

*   All Agent commission from Entry Fee, Subscription Fee, and Performance Fee is assigned to the Agent resolved from **Agent Code**
    
*   Rebates are assigned to the partner resolved from **Partner Code**
    
*   Money Manager receives and keeps the remaining part of Entry Fee, Subscription Fee, and Performance Fee after Agent commission is paid out.
    
*   Performance Fee for the Money Manager remains unchanged
    

Summary
-------

Agent Code controls Agent commission recipient, and Partner Code controls rebate recipient.
  

* * *

## **4. Acceptance Criteria**

1.   The system allows the user to enter optional **Agent Code** during strategy connection, when Agent Code is allowed by configuration for the relevant Node/Partner.
    
1.    If Agent Code is filled and valid, the system saves it for this strategy connection.
    
1.    If Agent Code is filled and valid, all Agent commission from Entry Fee, Subscription Fee, and Performance Fee is assigned to the Agent resolved from Agent Code.
    
1.    If Agent Code is empty, Agent commission follows the existing default partner structure.
    
1.   The system allows the user to enter optional **Partner Code** during strategy connection.
    
1.    If Partner Code is filled and valid, the system saves it for this strategy connection.
    
1.   If Partner Code is filled and valid, rebates are assigned to the partner resolved from Partner Code.
    
1.   If Partner Code is empty, rebates are assigned to the user’s registration partner.
    
1.   Money Manager payout logic remains unchanged.
    
1.   Performance Fee recipient for the Money Manager remains unchanged.
    
1.    The logic applies to Entry Fee, Subscription Fee, and Performance Fee.

1. If for a partner **Allow manage Partner Codes = Hidden**, the Agent Code field is not displayed and is not validated; Agent commission follows the existing default partner structure for this partner
    
1.    After Agent commission is calculated from Entry Fee, Subscription Fee, and Performance Fee, the remaining part of each fee is always kept by the Money Manager (strategy owner), regardless of Agent Code or Partner Code values.
    
1.  If for a partner **Allow manage Partner Codes = Hidden**, the Agent Code field must be hidden during strategy connection and must not be required or validated. In this case, Agent commission follows the existing default partner structure.
    
1.    The system must support all four distribution cases:
    
      *   Agent Code empty / Partner Code empty
        
       *   Agent Code empty / Partner Code filled
        
       *   Agent Code filled / Partner Code empty
        
       *   Agent Code filled / Partner Code filled

***
**Diagram 1**Copy Trading – Recipient Resolution and Manager Area Configuration

**Description:**  

This diagram shows how Manager Area configuration (Allow manage Partner Codes, Display Agent Code field) controls whether Agent Code can be used, and then how Agent commission recipient and rebate recipient are resolved using Agent Code, Partner Code, or the registration partner.

![CT config.drawio.png](/.attachments/CT%20config.drawio-3d1ae1d0-b1c2-4683-9be5-3298b2b17bea.png)

***
**Diagram 2**Fee Calculation and Distribution for Entry / Subscription / Performance Fee

**Description:**  

This diagram shows how each fee (Entry Fee, Subscription Fee, Performance Fee) is calculated for the Money Manager, how the Agent commission part is calculated and paid to the resolved Agent recipient, how the remaining part of the fee stays with the Money Manager, and how rebates are assigned independently using Partner Code or the registration partner.

![Fee calculation and distribution for EF _ SF _ PF.drawio (1).png](/.attachments/Fee%20calculation%20and%20distribution%20for%20EF%20_%20SF%20_%20PF.drawio%20(1)-297effce-a5f8-45f5-bc14-613dad6ad55c.png)

