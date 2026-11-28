<!-- Копия Wiki-страницы из локального снимка (3b9732bbc 2026-11-21), путь: Manager-Area/[MA]-Regions/[MA]-Nodes.md -->
As an Administrator, I want to be able to view list of Nodes, so that I have access to Nodes details and editing.

**Path**: /manager/regions/nodes

# Acceptance criteria:

## Nodes list
1. System should allow to view list of _Nodes_.
1. Nodes are available in _Manager Area_ -> _Regions_ -> _Nodes_ section.
1. Nodes list is shown in tree view with the following hierarchy:
-- _Company_ 
-- _Regions_ - grouped by parent Company.
-- _Countries_ - grouped by parent Regions.
1. For each entry, the following actions are shown:
-- _Add child_ - allows you to create an entry 1 level below, 
-- _Edit_ 
-- _Delete_
-- _Move_
1. When the user initiates _Edit_ option, system should show pop-up with the following parameters:
-- _Name_ 
1. When the user initiates _Add child_ option, system should show pop-up with the following parameters:
-- _Name_ 
1. When the user initiates _Delete_ option, system should show confirmation pop-up:
-- Title: _Delete_
-- Text: _Are you sure you want to delete <name>?_
-- Buttons: _Delete_ / _Cancel_

## Node details
1. System should allow to view _Node_ details.
1. For each Node, the following parameters should be shown in edit mode (see [Node definition](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/908/Node-definition)):
**Account Types**
-- _Account Type Category_ - logical account offering configured on Node level (for example: Bonus, Standard, Cent). 
-- _Platform sections_ - account type configuration is grouped by platform (for example: Meta4, Meta5). 
-- _Server_ - read-only value showing the Meta Server related to the configured Account Type. 
-- _Type of profile_ - selected profile / Account Type option used for that server. 
-- _Distribution %_ - numeric percentage used for routing new account creation across configured options. -- _Total_ - calculated total percentage per platform group.
1. System shall allow configuring _Account Types_ on Node level through _Account Type Categories_. 
2. Each _Account Type Category_ shall be displayed as a separate collapsible section. 
3. For each category, the system shall group configuration by platform. 
4. For each platform group, the system shall display the following columns: -- _Server_ -- _Type of profile_ -- _Distribution %_ 
5. _Server_ shall be displayed as read-only text. 
6. _Type of profile_ shall allow selecting the profile/account type option for the related server. 
7. _Distribution %_ shall allow entering a numeric value for each row. 
8. System shall calculate and display the total percentage for each platform group. 
9. System shall validate that the total percentage for active rows in each platform group equals exactly 100%. 
10. If the total percentage is not 100%, system shall block saving and display a validation error. 
11. Rows with _Not Specified_ profile or _0%_ distribution shall not participate in account routing. 
12. When a new account is created, the system shall use the configured percentages to select one server option using weighted random logic. 
13. The selected row shall resolve to a concrete _Account Type_, _Profile_, and _Meta Server_ for account creation.
_Note: Only new accounts use this routing configuration; existing accounts remain linked to their current Account Type and Meta Server._
**Auto Created Account Categories**
-- _Auto Created Demo Account Category_
-- _Auto Created Real Account Category_
**Partnership Programs**
-- _Profile of Valetax Partnership_
**Partnership Settings**
-- _Partnership Cashback_
-- _Display Partner Code field_ 
-- _Allow manage Partner Codes_ 
-- _Allow manage Agent Codes_ 
-- _Limit on custom Partner Codes_
-- _Allow manage Rebates_ - **TO DO**
-- _Show Deposits and Withdrawals in Networks_ - editable, possible values: _Not Specified_ / _Show_ / _Hide_
-- _Show Deposits and Withdrawals in Parental Tree_ - editable, possible values: _Not Specified_ / _Show_ / _Hide_
**Country**
-- _Country_
-- _Regulation_ 
-- _Default Language_
**Loyalty Program**
-- _Loyalty Program_ - single choice from the list of Loyalty Programs. Impossible to select _Loyalty 
Program_ that used or was used for other _Node_.
-- _Visibility_
-- _Terms and Conditions link_ - localizable.
-- _Enabled extension of coins expiration_ - editable, possible values: _Not Specified_ / _Enabled_ / _Disabled_. Defines whether Coins expiration extension is applied for users on the Node.
-- _Amount to extend Coins expiration period_ - editable, positive whole number, optional. Defines the number of claimed Coins that triggers the extension.
**GroupByParent**
-- _GroupByParent_
***Copy Trading*** (node.ct)
-- *Copy Trading Visibility* - editable, possible values: None / Visible / Not visible. Defines whether the Copy Trading section is available for users on the Node.
-- *Copy Trading Read Only* - editable, possible values: None / Enabled / Disabled. Defines whether actions inside the Copy Trading section are available for users on the Node.

**Coins expiration extension rules:**

1. System shall allow setting *Enabled extension of coins expiration* and *Amount to extend Coins expiration period* on Node level. Extension logic is described in [[Expire Coins](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/848/Expire-Coins)].
1. Possible values of *Enabled extension of coins expiration*:
-- _Not Specified_ - system should apply the value specified for the parent Node.
-- _Enabled_ - extension is applied for the Node and child Nodes (if not overridden on the level below).
-- _Disabled_ - extension is not applied for the Node and child Nodes (if not overridden on the level below).
1. If no Node in the hierarchy has _Enabled_ or _Disabled_ set, extension is not applied.
1. *Amount to extend Coins expiration period*:
-- accepts only a positive whole number; otherwise saving is blocked with the error: _Enter a positive whole number._
-- if empty, the value of the parent Node is used,
-- if *Enabled extension of coins expiration* = _Enabled_ and no Amount is set on the Node or any parent Node, saving is blocked with the error: _Set Amount to extend Coins expiration period._
-- is ignored when the resolved *Enabled extension of coins expiration* = _Disabled_.
1. The settings are set on Node level only, user-level override is not supported.
1. Changes apply from the user's next Claim. Existing Expiration Dates are not recalculated.
1. When the resolved value is _Disabled_:
-- claimed Coins are not counted towards the extension progress; the accumulated progress is kept,
-- the extension progress is hidden in the Coins Expiration popup (see [View Coins Dashboard]).
1. When the user is moved to another Node, the accumulated progress is kept and compared with the Amount resolved for the new Node.
1. After release all existing Nodes have *Enabled extension of coins expiration* = _Not Specified_ and an empty *Amount to extend Coins expiration period*, current behaviour is not changed.

**Copy Trading Rules:**

1. System shall allow setting *Copy Trading Visibility* and *Copy Trading Read Only* on Node level.

1. Possible values of *Copy Trading Visibility*:
-- None - system should apply setting specified for the parent Node.
-- Visible - Copy Trading section is displayed for the Node and child Nodes (if not overridden on the level below).
-- Not visible - Copy Trading section is hidden for the Node and child Nodes (if not overridden on the level below).

1. Possible values of *Copy Trading Read Only*:
-- None - system should apply setting specified for the parent Node.
-- Enabled - Copy Trading section is available for viewing, Connect to strategy and Create Strategy are blocked.
-- Disabled - all actions inside the Copy Trading section are available.

1. *Copy Trading Read Only* is applied only when the Copy Trading section is visible for the user.

| Copy Trading Visibility | Copy Trading Read Only | Result |
| --- | --- | --- |
| Not visible | any value | Copy Trading section is hidden, Copy Trading Read Only is ignored |
| Visible | None / Disabled | Copy Trading section and all its actions are available |
| Visible | Enabled | Copy Trading section is available for viewing, Connect to strategy and Create Strategy are blocked |

1. When *Copy Trading Read Only* = Enabled, the following actions are blocked:
-- Connect to strategy on the strategy details screen,
-- Create Strategy on the For Money Manager tab.

1. When *Copy Trading Read Only* = Enabled, the following stay available: section navigation, tabs, strategy list, strategy details, performance charts, Investment results.

1. When an action is blocked, the button is displayed in disabled state with an info block under it explaining the reason.

1. Blocked actions shall be validated on API level. A request to connect to a strategy or to create a strategy is rejected when the resolved value is Enabled, regardless of the client state.

1. Investments created before *Copy Trading Read Only* was set to Enabled remain active and can be disconnected by the user. 

1. *Copy Trading Read Only* is set on Node level only, user-level override is not supported. 

1. After release all existing Nodes have *Copy Trading Read Only* = None, current behaviour is not changed.

1. To display the section in read-only mode on a Node where *Copy Trading Visibility* = Not visible, Visibility shall be switched to Visible and *Copy Trading Read Only* shall be set to Enabled.

**KYC Settings**
-- _Individual KYC Schema_ - defines the KYC scheme used for users registered with **Client Type = Individual**.
-- _Individual KYC Schema Approval_ - defines how the Individual KYC scheme is approved. Possible values: **None / Manual / Auto / External**.
-- _Company KYC Schema_ - defines the KYC scheme used for users registered with **Client Type = Company**.
-- _Company KYC Schema Approval_ - defines how the Company KYC scheme is approved. Possible values: **None / Manual / Auto / External**.
-- _Additional KYC Schema_
-- _Enable deadline_ - **TO DO**
-- _Deadline (days)_ - **TO DO**
-- _KYC for Bonus_ 
-- _KYC for Bonus Schema_ 
-- _KYC for Bonus Schema Approval_ 
-- _KYC for Digital Card Approval_ — editable, possible values: _None_ / _Manual_ / _Auto_ / _External_. Defines how Digital Card KYC is verified for users on the Node. When _External_ is selected, verification is performed via SumSub using a dedicated Digital Card scheme. 
-- _KYC for Digital Card Schema_ — editable, selection of the SumSub verification scheme used for Digital Card activation. This is a dedicated scheme that mirrors the required fields, questions and documents of the Digital Card provider (iPay), and is separate from the main KYC schema. Can be overridden on user level in the _KYC for Digital Card_ tab. 



**KYC Rules :** 
1.  System shall allow setting **KYC Schema Approval Type** on Node level.
    
2.  Possible values of **KYC Schema Approval Type**:  
    -- `None` :means the system shall use higher-level/default KYC approval logic according to the global KYC settings rules.
    -- `Manual`: means the legacy manual KYC flow is used for this node. 
    -- `Auto`  : means the legacy automatic KYC flow with Regula is used for this node
    -- `External`:means KYC for this node is performed by an external provider according to the selected KYC Schema External processing settings (for example, Sumsub).

1. User-level KYC Schema Approval Type has higher priority than Node-level value.
    
1. If user-level value is not set, system uses the Node-level value; if Node-level value is also not set, default global KYC approval logic is used.
    
1. If Approval Type = `External`, system uses the selected KYC Schema external processing configuration instead of legacy Auto/Manual verification logic.

**KYC for Digital Card Rules:**

1. System shall allow setting KYC for Digital Card Approval Type on Node level.
2. Possible values of KYC for Digital Card Approval Type:
   -- None: means KYC for Digital Card is not required for Digital Card activation.
   -- Manual: means manual KYC for Digital Card flow is used for this node.
   -- Auto: means automatic KYC for Digital Card flow is used for this node.
   -- External: means KYC for Digital Card is performed by an external provider according to the selected KYC for Digital Card Schema External processing settings (SumSub).
3. User-level KYC for Digital Card Approval Type has higher priority 
   than Node-level value.
4. If user-level value is not set, system uses the Node-level value; 
   if Node-level value is also None — system falls back to the user's 
   main KYC status. If main KYC = Verified, Digital Card activation 
   is allowed. If main KYC is not Verified, activation is blocked.
5. If Approval Type = External, system uses the selected KYC for Digital Card 
   Schema external processing configuration (SumSub) instead of legacy 
   Auto/Manual verification logic.
**Note:** For iPay provider, KYC for Digital Card Approval must be set 
to **External**. Other values (None/Manual/Auto) are reserved for future 
providers that may not require SumSub verification.
6. Configuration validation: 
   If Digital Card Provider assigned to the Node requires External KYC verification (e.g., iPay), KYC for Digital Card Approval must be set to External on Node or User level. 
   If set to None — Digital Card activation will be blocked for users on this Node with error: "Digital Card activation is not available. Please contact support."

**KYC for Digital Card status mapping (SumSub):**

System shall map verification status in one direction only — from KYC for Digital Card to main KYC:
-- If KYC for Digital Card is passed via SumSub → main KYC is automatically set to Verified.
-- Main KYC passed via SumSub does NOT set KYC for Digital Card to Verified — the user must pass the Digital Card scheme separately, regardless of how the main KYC was completed.
-- If main KYC is passed via Manual or Auto (Regula), or is not passed → the user must pass KYC for Digital Card via SumSub before activation.

Note: In SumSub there is a single applicant per user, and the verification level switches to the last opened iframe. A passed main KYC therefore does not guarantee approval on the Digital Card level — the share token sent to the provider would be rejected. Digital Card verification is always passed separately.


**KYC Deadline Rules :**

System shall allow setting KYC Deadline on Node level.

KYC Deadline parameters:
-- _Enable deadline_ — toggle, default off.
-- _Deadline (days)_ — numeric field, in days. Shown only when Enable deadline = on. Required when toggle is on.

User-level KYC Deadline override has higher priority than Node-level value.

Deadline resolution order for a user:
-- If Enable deadline = on at user level, user's Deadline (days) value is applied.
-- If Enable deadline = off at user level (default), Node-level value is used:
   -- if Enable deadline = on at Node level, Node's Deadline (days) value is applied;
   -- if Enable deadline = off at Node level, no deadline is applied for the user.

Region change should not affect the timer — deadline settings are captured at the moment of timer start and stay with the user.

Detailed timer logic, states and restrictions are described in [KYC Deadline Flow.](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/1983/KYC-Deadline-Flow)
    

**Local depositor**
-- _Payment confirmation_

**PSP**
-- _Default PSP Category_
-- _Allow Digital Cards_ - True/False, enables Digital Card section for users on this Node. **TO DO**
-- _Digital Cards Limit_ — max number of Digital Cards a user can activate. **TO DO**
-- _Monthly Top-Up Limit_ - max deposit amount to Digital Card per calendar month **TO DO**

**Withdrawal Security**
-- _Withdrawal Security_
-- _PSP Categories_
-- _Minimum Withdrawal Amount_
-- _Total Withdrawal Amount_
-- _Withdrawal Cooldown_
-- _Cooldown Duration_
-- _Withdrawal Confirmation Flow_
-- _Users notified_

| Parameter | Type | Values / Description |
| --- | --- | --- |
| Withdrawal Cooldown | Drop-down | Not Specified / Enabled / Disabled |
| Cooldown Duration | Numeric field | Duration of the cooldown period in minutes|

*   The Node details page must contain **Withdrawal Cooldown** and **Cooldown Duration** in the existing **Withdrawal Security** section.
*   `Withdrawal Cooldown` must support `Not Specified`, `Enabled`, and `Disabled`.
*   When `Withdrawal Cooldown = Enabled`, `Cooldown Duration` must be displayed and required.
*   `Cooldown Duration` must accept only a positive whole number.
*   When `Withdrawal Cooldown = Disabled`, cooldown must not be applied based on the Node configuration.
*   When `Withdrawal Cooldown = Not Specified`, the existing configuration inheritance logic must apply.
*   A user-level cooldown configuration, when available, has higher priority than the Node-level configuration.
*   Changes to the Node configuration apply only to withdrawals submitted after the change and do not modify existing withdrawals.


**Withdrawal Confirmation Flow Rules:**

1. System shall allow setting *Withdrawal Confirmation Flow* on Node level. Defines which withdrawal confirmation flow is applied for users on the Node.
1. Possible values:
-- _Not Specified_ - system should apply the value specified for the parent Node.
-- _Enabled_ - the new Withdrawal Confirmation Flow is applied. See [Withdrawal Confirmation Logic].
-- _Disabled_ - the existing Email OTP confirmation flow is applied.
1. The setting applies only to users of this Node. It is not inherited by child Nodes and is not taken from parent Nodes; each Node is enabled individually.
1. If no Node in the hierarchy has _Enabled_ or _Disabled_ set, the existing Email OTP confirmation flow is applied.
1. The setting is set on Node level only, user-level override is not supported.
1. The resolved value is checked at the moment of withdrawal initiation. Changes apply only to withdrawals initiated after the change; an already created Mobile App confirmation request remains valid until its 5-minute expiration.
1. After release all existing Nodes have *Withdrawal Confirmation Flow* = _Not Specified_, current behaviour is not changed.

**User notification:**

1. When *Withdrawal Confirmation Flow* is changed to _Enabled_ and saved, the confirmation pop-up is shown:
-- Title: _Enable Withdrawal Confirmation Flow_
-- Text: _The new withdrawal confirmation flow will be applied to all users of this Node._
-- Checkbox: _Notify users by email, push and Member Area notification_ - checked by default.
-- Buttons: _Save_ / _Cancel_
1. If the checkbox is checked, an email and a Member Area notification are sent to all users whose Node resolves to _Enabled_; a push notification is sent to those of them with the App installed tag.
1. If the checkbox is unchecked, the setting is saved and notifications are not sent.
1. Notifications are sent on each saving of _Enabled_ with the checkbox checked, to all users whose Node resolves to _Enabled_, including users notified earlier.
1. Notifications are sent only at the moment of saving; users who join the Node later are not notified automatically.
1.  _Users notified_ displays the notification status regardless of the current _Withdrawal Confirmation Flow_ value:
    *   **Not sent** — notifications have not been sent yet.
    *   **Pending** — notifications are being sent. This status remains until the last notification in the batch has been successfully sent.
    *   **Sent + date and time** — all notifications in the batch have been successfully sent. The date and time are recorded upon completion and reflect the latest successfully completed batch.
1. Changing *Withdrawal Confirmation Flow* to _Disabled_ or _Not Specified_ does not reset _Users notified_.

**Registration**
-- _Telegram bot_ 
-- _Registration Block_ 
-- _Registration Modal_ 

## Default Language
1.  _Default Language_ can be set to _Not Specified_ or selected from the system Languages list.
-- If _Not Specified_ is selected, the system language is determined by the Member Area language.    
1.  For users registered on the Node, the selected _Default Language_ is applied: 
-- as the system interface language on first login;
-- as the default language for notifications until the user manually changes notification language.
1. _Default Language_ should be applied to:
-- existing users on the Node (after update),
-- newly registered users on the Node.

## Partner Code setting
1. System should apply _**Partner Code**_ setting according to the rule:
**VALUES:**
-- _Not specified_ - system should apply setting specified for the parent node (_Not specified_ = _Display_).
-- _Display_ - Promo Code should be displayed for the Node and child Nodes (if not overridden on the level below).
-- _Hide_ - Promo Code should be hidden for the Node and child Nodes (if not overridden on the level below).
**PRIORITY:**
-- _**Partner Code**_ setting can be set on User and Node levels.
-- Setting value that set on the User's level should have a higher priority than setting up at the Node level. 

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


## FLow
## Withdrawal Security: 
- The manager defines the security standards for a specific geographic node (e.g., Malaysia or Vietnam).  
- **Baseline Configuration:** The manager sets the primary triggers that will affect the majority of the user base:  
_**- Withdrawal Security option:** This acts as the master "ON/OFF" switch for the entire region._  
- **PSP Category Selection:** The manager identifies which specific payment channels are considered high-risk for this region and require protection.  
- **Threshold Establishment:** The manager defines the financial limits for the node:  
   1. Minimum Withdrawal Amount: Sets the standard single-transaction limit for the region.  
   1. Total Withdrawal Amount: Sets the lifetime cumulative volume limit that, once breached, permanently changes the client's status to "Verification Required" for all future requests.  
- **System Enforcement:** When a withdrawal is made, the system checks if the client belongs to this Node. If no Partnership override exists, these Node parameters are applied directly to the transaction.  
- **Result:** If the transaction matches the selected categories and exceeds either the single or lifetime threshold, the Bank Account Confirmation prompt is triggered in the Member Area. 
