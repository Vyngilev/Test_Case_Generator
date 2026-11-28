<!-- Копия Wiki-страницы из локального снимка (3b9732bbc 2026-11-21), путь: Manager-Area/[MA]-Users/[MA]-Partnership-section.md -->
As an Administrator, I want to be able to view user details,`so that I can view the user settings and edit access-related settings

**Path**: /manager/users/<user_id>?tab=4

![Screenshot 2026-09-03 at 15.47.56.png](/.attachments/Screenshot%202026-09-03%20at%2015.47.56-c25b41ff-02bd-4550-b65f-f03957543574.png)

# Acceptance criteria:
1. System should allow to view user's _Partnership_ data.
1. Settings should be available in _Manager Area_ -> _Users_ -> _User details_ -> _Partnership_ tab.
1. Settings are devided into the sections (see [User definition](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/374/User-definition)):
-- _Info_
-- _Account Types_
-- _Partnership Program_
-- _Partner Codes_ - see [Partnership -> Partner Codes](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/1121/Partnership-Partner-Codes)


## Info
1. The following parameters should be shown in the section:  
-- _IB Code_
-- _Main IB_ - read-only. The value is configured in Partnership Area and displayed in Manager Area for information only.
-- _Partnership Cashback_ - read-only. The value is configured in Partnership Area and displayed in Manager Area for information only.
-- _Display Partner Code field_
-- _Forbid registration with Partner Code_ 
-- _Allow manage Partner Codes_ - see flows in [Partnership -> Partner Codes](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/1121/Partnership-Partner-Codes)
-- _Allow manage Agent Codes_ - used in logic [Copy Trading: Commission Distribution Logic for Partner Code and Agent Code](/Business-Analysis/Member-Area/Copy-Trading/Strategy-Connection,-Fees-Charging,-and-Money-Manager-Payout-Flow/Copy-Trading:-Commission-Distribution-Logic-for-Partner-Code-and-Agent-Code)
-- _Limit on additional Partner Codes_
-- _Allow manage Self-Rebates for Partner Codes_
-- _Strategy Visibility_
-- _Auto Created Demo Account Category_ 
-- _Auto Created Real Account Categorye_

### _Display Partner Code field_ setting
1. System should allow to set the following values for _**Display Partner Code field**_:
-- _Not specified_ - system should apply setting specified for the Partner above (_Not specified_ = _Display_).
-- _Display_ - Partner Code should be displayed for the user and Partners above (if not overridden for the user level below).
-- _Hide_ - Partner Code should be hidden for the user and Partners above (if not overridden for the user level below).
1. _**Partner Code**_ setting can be set on _User_ and _Node_ levels.
1. Setting value that set on the User's level should have a higher priority than setting set at the _Node_ level. 
1. `System should allow to select _Account Type Categories_ in _Auto Created Demo Account Category_ and _Auto Created Real Account Category_ fields instead of direct Account Types.

***Forbid registration with Partner Code setting***

1. System should allow to enable or disable *Forbid registration with Partner Code* for the user.
1. If *Forbid registration with Partner Code* is enabled, the user's Referral Codes get the validation result *blocked* — see Referral Codes -> Registration logic.
1. Setting can be enabled:
-- manually by a manager,
-- automatically by the system — see Automatic blocking for search engine traffic.
1. When the setting is enabled (manually or automatically), system should send the *Partner Code Registration Suspended* notification — see Partner Code Registration notifications.
1. When the setting is disabled, system should send the *Partner Code Registration Restored* notification — see Partner Code Registration notifications.

***Automatic blocking for search engine traffic***

1. On the first detection of the user's referral link in search engine traffic (see Referral Codes -> Referral link from search engine traffic), system should automatically enable *Forbid registration with Partner Code* for the user.
1. Blocking is triggered by any of the user's Referral Codes: Default or Custom.
1. If *Forbid registration with Partner Code* is already enabled for the user, system should not create a new blocking record and should not send the notification again.
1. If a manager disables *Forbid registration with Partner Code*, the next detection should block the user again:
-- enable *Forbid registration with Partner Code*,
-- create a new blocking record.
1. For each automatic blocking, system should save the blocking record (see [SA] Blocked IBs).

_Display Agent Code field_ setting
----------------------------------

1.  System should allow to set the following values for **Display Agent Code field**:  
    -- _Not specified_ – system should apply setting specified for the level above (_Not specified_ = _Display_).  
    -- _Display_ – Agent Code should be displayed for the user and Partners below (if not overridden for the user level below).  
    -- _Hide_ – Agent Code should be hidden for the user and Partners below (if not overridden for the user level below).
    
2.  **Display Agent Code field** setting can be set on **User** and **Node** levels.
    
3.  Setting value that is set on the **User** level should have a higher priority than setting set at the **Node** level.

_Note: Manager area must respect the existing **Allow manage Partner Codes** setting: when this setting is **Hidden** for a partner, Agent Code is automatically disabled for that partner (field hidden, not validated, not used in routing), regardless of Agent Code display settings._

-----
![image.png](/.attachments/image-179f2192-a580-4f76-9d4c-f29adceaa7b2.png)

### Regulator Settings for Partnership

1.  The system should allow managers to configure the **Regulator** in the user’s **Partnership** section.
    
2.  The **Regulator** section should be displayed before **KYC Settings**, following the existing page style, and contain a full-width dropdown with **None** (default) and the available system regulators.
    
3.  For new user registrations, the system should apply the regulator according to the following priority:
    *   **Partner Network** — the regulator configured for the partner network has the highest priority.
    *   **Country Node** — the country node’s regulator should be applied when the partner network’s **Regulator** is set to **None**.
    *   **Default** — the default regulator should be applied when no regulator is configured for either the partner network or the user’s country node.
        
4.  If a regulator is configured for the partner network, all new users registering within that network should be assigned that regulator, regardless of the country node’s setting.
    
5.  Changes to the **Regulator** setting should apply only to subsequent registrations. Existing users’ regulators should remain unchanged.

-----

### KYC Settings for Partnership

1.  The system should allow managers to configure **KYC Schema Approval Type** and **KYC Schema** in the user’s **Partnership** section.
2.  **KYC settings** can be configured on the **User**, **Partner**, and **Region** levels.
3.  The system should apply the settings according to the following priority:
    -- **User** — individual KYC settings have the highest priority.  
    -- **Partner** — Partnership-level settings should be applied when no individual User-level settings are specified.  
    -- **Region** — regional settings should be applied when neither User-level nor Partner-level settings are specified.
    
4.   When searching for a KYC setting within the partner network, the system should start from the user’s direct partner and move upward through the partnership chain toward the **MIB**. The first configured KYC setting found in this chain should be applied.
5.   For example, if the user belongs to a partner on Level 5 and no setting is configured for the direct partner, but a KYC setting is found on Level 3, the Level 3 setting should be applied. The system should stop searching after the first applicable setting is found.
6.   If no KYC setting is found anywhere in the partnership chain, including the top-level **MIB**, the system should apply the KYC settings configured for the user’s **Region**.

----

##  Account Types

1.    System should allow to configure account settings by **Account Type Category** instead of a flat Account Type list.
    
1.    Each Category should be displayed as a separate block.
    
1.    Inside each Category block, settings should be grouped into **Meta4** and **Meta5** sections.
    
1.    Each platform section should contain a table with the following columns:  
    -- _Server_  
    -- _Type of profile_
    
1.    The _Server_ column should be read-only and should show the servers linked to the selected Category for that platform.
    
1.    The _Type of profile_ column should allow the manager to select a profile value for each server row, including _Not Specified_.
1.    Partnership must not contain **Distribution %** fields. Percentage-based routing is configured only in Nodes.
    
1.    If Partnership contains a valid server/profile mapping for the selected Category and platform, this mapping must be used first during account creation.
    
1.    If Partnership does not contain a valid mapping for the selected Category and platform, the system must use the **Node** configuration for the same Category and platform.
    
1.   If Node contains multiple active options, the backend must use **Distribution %** to resolve the final server by weighted random.
    
1.    Regardless of whether the mapping comes from Partnership or Nodes, the final result of account creation must always be one concrete **Account Type**, one **Profile**, and one **Meta Server**.
1. When _Auto Created Demo Account Category_ or _Auto Created Real Account Category_ is set for a user, backend must use the same Partnership category configuration logic as in manual Partnership account creation to determine the final _Profile_, _technical Account Type_, and _Meta Server_ for the auto-created account.

## Partnership Program
1. System should allow to select default _Profile of Partnership Program_ for the user.
1. System should apply selected Profile for all user's Partners.

## Withdrawal Security
1. System should allow to set the following _Withdrawal Security_ settings:
-- _Withdrawal Security_
-- _PSP Categories_
-- _Minimum Withdrawal Amount_
-- _Total Withdrawal Amount_
-- _Withdrawal Cooldown_
-- _Cooldown Duration_
1. System should apply selected settings for all user's Partners.
1.  The Partnership tab must contain **Withdrawal Cooldown** and **Cooldown Duration** in the existing **Withdrawal Security** section.
2.  `Withdrawal Cooldown` must support:
*   `Not specified`
*   `Disabled`
*   `Enabled`
3.  When `Withdrawal Cooldown = Enabled`, `Cooldown Duration` must be displayed and required.
4.  `Cooldown Duration` must accept only a positive whole number.minjutes 
5.  When `Withdrawal Cooldown = Not specified`, the system must use the Node-level cooldown configuration.
6.  When `Withdrawal Cooldown = Disabled`, cooldown must not be applied to users covered by this Partnership configuration.
7.  When `Withdrawal Cooldown = Enabled`, the Partnership-level cooldown configuration must override the Node-level configuration.
8.  Partnership-level cooldown settings must be applied to the Partnership’s users according to the existing Partnership assignment logic.
9.  Changes to Partnership cooldown settings must apply only to withdrawals submitted after the change and must not update already created withdrawals.

## FLOWS:

### Edit _Profile of Partnership Program_ for the user
1. User initiates edit _Profile of Partnership Program_ option and selects new Partnership Profile.
1. System shows confirmation dialog:
-- Title: _Edit_
-- Text: _Are you sure you want to change Partnership Profile for the user?_ 
-- Buttons: _Save_ / _Cancel_
1. User confirms action.
1. System:
-- changes _Partnership Profile_ for the user.
-- apply new _Partnership Profile_ to all user's assigned to default _Partnership Profile_.


* * * 
### withdraw security :
**Priority Assessment:** When a withdrawal is initiated, the system first looks at the Partnership level before checking the Node.
  
1. Mode Selection: The manager chooses the operational mode:  
   - not specified (Inherit): The system ignores all fields in this section and pulls the configuration directly from the regional Node.  
   - Disable: The system terminates all security checks for this partner’s clients immediately, regardless of the amount.  
   - Enabled: The system activates the local override fields below:  
-Parameter Overriding: If "Enabled" is selected, the manager must define the specific logic for this partner:  
      1. Custom PSP Categories: The manager can select a different set of payment methods than those defined at the Node level.  
      1. Custom Minimum Amount: The manager can set a higher or lower threshold for single transactions specifically for this partner's clients.  
     1. Custom Total Amount: The manager defines a specific cumulative lifetime volume for this partner's clients to trigger permanent security.  

**Result Enforcement:** The system applies these specific amounts and categories to the user's withdrawal request. If the request meets these partner-specific criteria, the Bank Account Confirmation is triggered in the Member Area.

### Withdrawal Cooldown priority

When a withdrawal is submitted, the system resolves cooldown configuration in this order:
1.  **Partnership level**
    *   `Not specified` — use the Node configuration.
    *   `Disabled` — do not apply cooldown.
    *   `Enabled` — apply the Partnership cooldown configuration and duration.
2.  **Node level**
    *   Used only when the Partnership value is `Not specified`.