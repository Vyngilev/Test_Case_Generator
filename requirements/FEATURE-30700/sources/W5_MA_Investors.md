<!-- Копия Wiki-страницы из локального снимка (3b9732bbc 2026-11-21), путь: Manager-Area/[MA]-Copy-Trading/[MA]-Investors.md -->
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
## DEBUG
1. System should allow to debug Investor's trades.
1. The following options are available on Debug details:
-- _EMULATE_
-- _DEBUG_
1. System should allow to select settings for the options:
-- _From date-time_
-- _To date-time_
-- _Time frame_ - values: _Hour_ / _Day_ / _Week_ / _Month_
-- _Cumulative_
