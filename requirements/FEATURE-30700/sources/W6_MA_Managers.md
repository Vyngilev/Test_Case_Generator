<!-- Копия Wiki-страницы из локального снимка (3b9732bbc 2026-11-21), путь: Manager-Area/[MA]-Copy-Trading/[MA]-Managers.md -->
As a User, I want to be able to view list of _Strategies_, so than I have access to _Strategies_ view and management.

**Path**: /manager/ct/managers

# Acceptance criteria:

![Screenshot 2026-09-02 at 12.32.25.png](/.attachments/Screenshot%202026-09-02%20at%2012.32.25-ada55c41-2a01-43fe-85e1-a4f095d7e3f7.png)
## Strategies list
1. System should allow to view list of _Strategies_.
1. Strategies list is available in _Manager Area_ -> _Copy Trading_ -> _Managers_ page.
1. For each Strategy, the following data should be shown (see [Strategy definition](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/494/Strategy-definition)):
-- _Id_ 
-- _User_ 
-- _Area_ 
-- _Access_ 
-- _Status_  
-- _Withdrawal Policy_ 
-- _Created At_ 
-- _Login_  
-- _Name_  
-- _Deleted_ - **TO DO**
-- _Description_ - includes icon, opens _Description_ on modal window.
-- _Started at_ 
-- _Min Investment_ 
-- _Avatar_  - includes icon, opens file on modal window.
1. Data in the list is sorted by _ID_ in descending order.
1. For each _Strategy_, the following options are available:
-- _View details_ 
1. System should allow to search data in the columns:
-- _Id_ - possible to search values From - To.
-- _User_ 
-- _Area_ 
-- _Access_ 
-- _Status_  
-- _Withdrawal Policy_ 
-- _Created At_ - possible to search values From - To.
-- _Login_ - possible to search values From - To. 
-- _Name_  
-- _Deleted_ - check-box
-- _Description_  
-- _Started at_ - possible to search values From - To.
-- _Min Investment_ - possible to search values From - To.

## Strategy detals
1. System should allow to view _Strategy_ details.
1. Data should be separated into tabs:
-- GENERAL
-- INVESTORS
-- PASSWORDS
-- HISTORY

![Screenshot 2026-10-29 at 15.59.51.png](/.attachments/Screenshot%202026-10-29%20at%2015.59.51-43a5d0c6-24be-40e7-b6f4-cbca661ca11e.png)
### GENERAL
1. The following parameters should be available (see [Strategy definition](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/494/Strategy-definition)):
-- _Area_ 
-- _Access_ 
-- _Status_
-- _Withdrawal Policy_ 
-- _Created at_
-- _Name_ 
-- _Avatar_
-- _Login_
-- _Min Investment_ 
-- _Coefficients_ 
-- _Allow closing of open trades_ 
-- _Show Open Trades for Investors_
-- _Started at_ 
-- _Description_ 
-- _Password Description_ 
-- _Deleted_ - **TO DO**
-- _Deleted at_ - **TO DO**
**Entry Fee**
-- _Type_ 
-- _Amount_ 
-- _Partner Share_ 
**Subscription Fee**
-- _Period_ 
-- _Amount_ 
-- _Partner Share_ 
**Performance Fee**
-- _Performance Fee_ 
-- _Partner Share_ 
**Yield Chart State**
-- _Rebuild_
-- _Last Deal ID_
-- _Last Deal Timestamp_
-- _Last Withdrawal_
-- _Balance_
-- _Rebuild Yield Chart_ option
**Stats**
-- _Additional number of Investord_
-- _Additional money in trust_
1. Edit _**Coefficients**_ rules:
-- if changed, new users should view updated values when connecting to the _Strategy_,
-- if changed, for already connected users "old" value selected when connecting to the _Strategy_ should be applied.
1. Edit _**Allow closing of open trades**_ rules:
-- changes should **NOT** be applied to already connected accounts.
1. The following options are available:
-- _Edit_
-- _Delete_
-- _Approve_ - allows to approve _Strategy_.
-- _Decline_ - allows to reject _Strategy_.

### FLOWS
#### Approve Strategy
1. User initiates _Approve_ Strategy option.
1. System shows confirmation dialog:
-- Title: _Approve_
-- Text: _Do you want to approve manager <strategy name>?_ 
-- Buttons: _Approve_ / _Cancel_
1. User confirms action.
1. Before changing status to Approved, system re-validates the Strategy Name against existing Approved strategies  and In Review strategies (see *Strategy Name validation* on the [Create Strategy page](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/492/Create-Strategy)). 
-- If another strategy with the same name is already Approved, approval is blocked and the error is shown. Approval is possible only after the name is changed. - _"A strategy with this name already exists. Please choose another name."_
1. System:
-- changes _Strategy_ status to _Approved_.
-- sends corresponding notifications to _Strategy_ owner.

#### Reject Strategy

1. User initiates Reject Strategy option (icon on the GENERAL tab of Strategy details).
2. System shows the *Reject strategy* modal with the following fields:
-- *Reason* - mandatory, free-text. Hint shown under the field: "The reason will be shown to the client. Please enter a relevant reason in the client's language." The entered reason is displayed to the Money Manager (strategy details banner, email, push) — see reject reason display.
-- *Reject type* - single choice:
---- *Reject with possibility to resubmit*
---- *Final rejection*
-- Buttons: *Cancel* / *Reject*
3. *Reject* button is disabled until *Reason* is filled AND *Reject type* is selected.
4. User fills *Reason*, selects *Reject type*, and confirms (*Reject*).
5. System:
-- changes Strategy status to Rejected. 
-- stores the reject *Reason* and *Reject type*.
-- adds a record to the *HISTORY* log (see HISTORY section).
-- sends notification to the Strategy owner with the reason. 

Reject type behaviour:

| Reject type | MM sees reason | MM can edit | MM can resubmit | Status after resubmit |
|---|---|---|---|---|
| Reject with possibility to resubmit | Yes | Yes | Yes | In Review |
| Final rejection | Yes | No | No | — (final) |

NOTE: The Money Manager does NOT distinguish the two reject types by status - both are shown as a single Rejected status. The difference (resubmit vs final) is stored internally and shown only in the *HISTORY* log. The client-side difference is the availability of the resubmit action only.

Errors:

| Validation | Error message |
|---|---|
| Empty Reason | The field is required |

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

![Screenshot 2026-09-02 at 12.32.57.png](/.attachments/Screenshot%202026-09-02%20at%2012.32.57-83ad8635-3d38-41b8-9ed8-973ec94b7ae7.png)

### PASSWORDS
1. System should allow to view Manager's passwords list.
1. For each Password the following data should be shown:
-- _Id_ 
-- _Created at_ 
-- _Modified at_ 
-- _Password_ 
-- _Max Number Of Usages_  
-- _Number Of Usages_ 
-- _HWM_ 
1. The following options are available:
-- _Edit_
-- _View_
-- _Delete_
1. There is the possibility to add new password.
1. To add new Password, the following parameters should be provided:
-- _Password_ 
-- _Max Number Of Usages_  

![Screenshot 2026-09-02 at 12.33.09.png](/.attachments/Screenshot%202026-09-02%20at%2012.33.09-aa54b6e0-43c6-4fad-bb66-d28ead266ad2.png)

### HISTORY 

1. System shows the moderation history of the Strategy.
2. For each record the following data is shown:
-- *Created At* - date and time of the action.
-- *Actor* - email of the person who performed the action. 
-- *Action* - one of: Approved / Rejected · resubmit / Rejected · final / Resubmitted. 
-- *Reason* - reject reason (free text); empty for non-reject actions.
3. Records are sorted by *Created At* in descending order.
4. Pagination - 10 records per page. 
