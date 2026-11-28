<!-- Копия Wiki-страницы из локального снимка (3b9732bbc 2026-11-21), путь: Manager-Area/[MA]-Copy-Trading/[MA]-Manager-Reports.md -->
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

## Report details
1. The following data should be shown:
-- Closed profit calculated by plugin from database 
-- Use direct access
-- Closed profit 
-- Floating profit
-- new_closed_profit = closed_profit - previous_hwm
-- loss_control = profit + new_closed_profit / 2 
-- Current HWM 
-- Floating PnL 
-- Closed PnL 
-- New HWM 