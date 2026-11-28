<!-- Копия Wiki-страницы из локального снимка (3b9732bbc 2026-11-21), путь: Member-Area/Copy-Trading/Investor/Connect-or-Disconnect-Strategy.md -->
As a user, I want to be able to connect to Strategy, so that I can trade following selected Strategy.

**Design**: 
- **Web**: https://www.figma.com/design/SdRWw1FxCDihD28pjHLXH5/Valetax-Design-?node-id=21210-16371&t=hmBFg5OBKExJBqgn-4
- **App**: https://www.figma.com/design/xcQ2OtMcNqukqhrgNRJDHF/Valetax-App-?node-id=21947-40689&p=f&t=SB5LqcHDcBNSuGtT-0

**Path**: /user/copy-trading/available-strategies/<strategy ID>?table-ptable=0-10

# Acceptance criteria:

## Connect Strategy

1. System should allow the user to connect to available Strategy.
1. Option is available from _Member Area_ -> _Copy Trading_ -> _Available Strategies_ -> [Strategy details](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/491/View-Strategy-details) page.
1. When the user initiates _Connect to strategy_ option, system should show popup with the following data:
-- _Strategy Name_
-- _Growth, %_
-- _Minimal investment_
-- _Entry Fee_ - shown if set for the Strategy
-- _Performance Fee_ - shown if set for the Strategy
-- _Subscription Fee_ - shown if set for the Strategy
-- _Risk with which the Strategy will be coppied_ - selection from the list
-- _Strategy Password_ - input field, shown if Strategy is protected with the password.
-- _Partner Code_ - input field, shown if Partner Code is enabled for the Account type and the user concidering his/her region/partner.
-- _Partner Code_ - input field, shown if Partner Code is enabled for the Account type and the user considering his/her region/partner.   
-- _Agent Code_ - optional input field, shown in the same section as Partner Code. The field should use the same format and validation rules as Partner Code
-- _Connect_ button
1. The Connect button is disabled when the Investor account profile (Account Type Profile of the account to be created on connect) requires a check the user has not passed. Requirements are read from the [Investor Account Type Profile](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/831/-MA-Account-Type-Profiles).
-- Precedence (checked top to bottom; first unmet condition wins):
---- Forbid Create Account = True → "You cannot connect to the strategy. For details, please contact the Customer Support." [Forbid Create Account](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/647/Client-SETTINGS-section)
---- Need Verification = True AND user Profile Verification not completed → "To connect, complete profile verification." 
---- Need KYC = True AND user KYC not completed → "To connect, complete KYC verification." 
-- When all conditions are met, Connect is enabled and no message is shown.
1. If _Allow view access to trading account_ = _True_ for Strategy, when the user Connects to the strategy, system should:
-- creates Investor account on MT5.
-- create **read only** access to trading account for the user.
-- includes access data (login, password) to the notifications.
1. If _Allow closing of open trades_ = _True_ for Strategy, when the user Connects to the strategy, system should:
-- provide access for closing open trades to the user.
1. _Risk with which the Strategy will be coppied_ values:
-- _Low Risk (0.25x risk of Master Strategy)_
-- _Low Risk (0.5x risk of Master Strategy)_
-- _Normal Risk (1x risk of Master Strategy)_
-- _High Risk (2х risk of Master Strategy)_
-- _High risk (3х risk of Master Strategy)_
-- _Very high risk (4х risk of Master Strategy)_
-- _Very high risk (5х risk of Master Strategy)_
1. When the user enters sum of deposit to the Strategy, system should validates that deposited amount is not less than sum of (_Minimual Investment_ + _Entry Fee_ + _Subscription Fee_).
-- if deposited amount is less, system shows error message: _The deposit amount should include the entry/subscription fee_
1. When the user connects to the Strategy, system should:
-- create _Investor_ account,
-- deposit money to the created account,
-- connect _Investor_ account to the Strategy.
-- withdraw the _Entry Fee_ and/or _Subscription Fee_ from the deposited amount (if set for the Strategy).

Agent commission routing
------------------------

1.  System should allow the user to enter optional _Agent Code_ when connecting to Strategy.
    
2.  If _Agent Code_ is filled:  
    -- Agent commission from _Performance Fee Agent Reward_, _Subscription Fee Agent Reward_, and _Entry Fee Agent Reward_ should be assigned to the Agent specified in _Agent Code_.  
    -- _Performance Fee_ of the Master / MM remains unchanged.  
    -- Rebates should remain unchanged. 
    -- Rebates should go either to the user’s registration partner or to the partner specified in _Partner Code_ if it is filled.
    
3.  If _Agent Code_ is not filled:  
    -- current logic remains unchanged  
    -- Agent commission should be routed according to existing partner structure  
    -- _Performance Fee_ of the Master / MM remains unchanged  
    -- rebates should remain unchanged

## FLOWS:

**CASE-1:** _Allow view access to trading account_ = _False_
1. User opens Strategy details page and selects _Connect to strategy_ option.
1. System provides popup with Strategy settings.
1. User selects _Risk_, enters _Password_ (if Strategy protected with password), enters _Partner Code_ (if available), enters optional _Agent Code_ (if needed), and confirms.
1. System validates provided password and opens _Deposit_ page.
1. User selects payment method or Wallet.
1. System opens form with details and _Deposit Amount_ field.
1. User enters amount.
1. System validates that entered amount is not less than the minimual investment + fees.
1. User confirms connecting to the Strategy.
1. System:
-- creates account with _Investor_ type,
-- connects _Investor_ account to the Strategy,
-- deposit money to the created account,
-- withdraws the _Entry Fee_ (if activated for the Strategy),
-- withdraws the _Subscription Fee_ (if activated for the Strategy),
-- shows message: _Transfer successfully created._
-- sends notifications.

**CASE-2:** _Allow view access to trading account_ = _True_
1. User opens Strategy details page and selects _Connect to strategy_ option.
1. System provides popup with Strategy settings.
1. User selects _Risk_, enters _Password_ (if Strategy protected with password) and confirms.
1. System validates provided password and opens _Deposit_ page.
1. User selects payment method or Wallet.
1. System opens form with details and _Deposit Amount_ field.
1. User enters amount.
1. System validates that entered amount is not less than the minimual investment + fees.
1. User confirms connecting to the Strategy.
1. System:
-- creates account with _Investor_ type **on MT5**,
-- connects _Investor_ account to the Strategy,
-- deposit money to the created account,
-- creates **read only** access to trading account (if _Allow closing of open trades_ = _False_) OR **trade** access to trading account (if _Allow closing of open trades_ = _True_).
-- withdraws the _Entry Fee_ (if activated for the Strategy),
-- withdraws the _Subscription Fee_ (if activated for the Strategy),
-- shows message: _Transfer successfully created._
-- sends notifications with access data (login, password) to the trading account.

## Errors

|Validation|Error message|
|--|--|
|Minimual investment|_The Entry Fee should be included to the deposit amount_|
|  |_The deposit amount should include the entry/subscription fee_|
|  |_Minimal investment: <amount>_|
|Password validation|_Invalid password_|
|Partner code validation|_Wrong partner code_|
|_Forbid Create Account_ = true for the user|_You cannot connect to the strategy. For details, please contact the Customer Support._|
| Agent code validation | _Wrong agent code_ |

  

## Disconnect from Strategy

1. System should allow the user to disconnect from _Strategy_ he/she is connected.

**FLOW:**
1. User initiated _Disconnect Strategy_ option.
1. System chows confirmation pop-up:
-- Title: _Disconnect Strategy_
-- Text: _Are you sure you want to disconnect from the strategy? Your opened trades wil be closed and Perfomance fee will be paid on unpaid orders._
-- Buttons: _Disconnect_ / _Cancel_
1. User confirms action.
1. System:
-- disconnects account from the _Strategy_,
-- move _Strategy_ to the _Past_ section,
-- send notifications.