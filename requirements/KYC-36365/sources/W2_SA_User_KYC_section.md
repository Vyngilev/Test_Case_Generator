# Wiki snapshot 2b6ec6f3b3 (2026-11-02). Page: /Business Analysis/Support Area/[SA] Users/[SA] KYC Verification Process/[SA] User KYC section (regular process) · modified 2026-08-28

As an Administrator, I want to be able to view KYC data for the user, so that I can review user's KYC settings.

**Design**: https://www.figma.com/design/SdRWw1FxCDihD28pjHLXH5/Valetax-Design-?node-id=24562-9384&t=n6zo9qwogylRjC11-4

**Path**: /support/<KYC>/profile

# Acceptance criteria:
1. _KYC_ data should be available from _Support Area_ -> _Users_ -> _User's details_ -> _KYC_ section.
1. System should show the following data in KYC section:
-- Verification statuses,
-- KYC parameters
-- _Objects of Prof_ - includes _Uploaded Documents_ and _Address_ section
-- _Questions_ section

3. Profile verification data
System should support **both manual and automatic verification reminders**.

  **Manual reminder**
  System should allow to **Send reminder for Verification**:
- Option should be disabled if Profile is verified
- Option should be disabled for the first hours after the client’s registration
- Number of hours should be defined in `VerificationReminderLockHours` setting
- When option is disabled, system shows tooltip:  
    `Will be available in <VerificationReminderLockHours> hours after the user registration.`

**Automatic reminder**
- System should automatically send a verification reminder:
    *   **7 days after user registration**
    *   if Profile verification is still **Not verified**
- Automatic reminder should be sent:
    *   even if manual reminders were already sent
    *   for both:
        *   new users reaching 7 days
        *   existing users who already exceeded 7 days at the moment of release

4. Reminder logs (Support Area)
System should display **separate logs** for reminders:
- **Manual** — `<N> reminders sent. Last sent on DD.MM.YYYY at HH:MM:SS`
- **Auto** — `<N> reminders sent. Last sent on DD.MM.YYYY at HH:MM:SS`
  * Additional rules:
    * Date/time should be shown in system’s timezone
    *   Manual and Auto counters should be stored separately
    *   If no reminders were sent, system shows:  
    `No reminders sent yet`

5. When the user confirmed _Send reminder for Verification_ option, system should send the following notifications:
-- Email notification,
-- Notification in top bar,
-- Push notification.

### Flow: 
1. User selects _Send reminder for Verification_ option.
1. System shows confirmation dialog:
-- Title: _Send reminder_
-- Text: _Are you sure you want to send reminder for verification?_ 
-- Buttons: _Send_ / _Cancel_
1. User confirms action.
1. System:
-- sends notifications to the user,
-- show success toast: _Verification reminder sent._

## KYC verification data
1. System should show the following KYC parameters:
-- _KYC Status_ - editable
-- _Comment_ section: - _Language_ selector - _Template_ selector - _Comment text_ - editable
-- _KYC Approval Type_ - read only
-- Deadline State - read only. Possible values: Not Started / Normal / Critical / Expired / Disabled.
-- Deadline End Date - read only. Date/time in system's timezone in format: DD.MM.YYYY HH:MM:SS.
Shown only when Deadline State is not Disabled.
-- _KYC Completed Date_ - Display the date when KYC Status became Verified. Display "—" while KYC is not completed.
-- _Bonus Program_ - not editable, set automatically with value: _<bonus name>_
-- _Face Comparison Percentage_ - not editable
-- _Full Name_ - editable
-- _DOB_  - editable
-- _Country_ - editable, selection from the list
-- _City_ - editable
-- _Address_ - editable
-- _ID Number_ - editable

1. Language and Template selectors should be displayed for all KYC types on the KYC tab, including Manual, Auto, and External KYC. 
1. Template options should be provided from CS Team KYC Templates.xlsx. 
1.  When a support agent selects a language, the system should display templates available for the selected language. 
1.  When a support agent selects a template, the system should populate the Comment text field with the corresponding template text.
1. Support agent should be able to edit, replace, or clear the template text and enter a custom comment. 
1.  If a template translation exists in the user’s selected language, the system should use this translation. 
1.  If a translation does not exist in the user’s selected language, the system should use the English template text as fallback.
1. system should fill the field "KYC Approval Type" automatically based on backend logic to distinguish whether this KYC was Manual approved, Auto Approved or verified via External provider (SumSub), and it displays one of three values: **Manual / Auto / External**
1.  System should show _Support Agent_ - name of support team member who is working on the _KYC_ request.
1. System should save _Support Agent_ value, when user with _Support Agent_= _True_ **first** changed _KYC Status_.
1. System should allow to _Send reminder for KYC_.
-- Option should be disabled, if KYC is verified. 
-- Option should be disabled for the first hours after the client’s registration and until the user passes the profile verification, 
-- Number of hours should be defined in _KycReminderLockHours_ setting set in _Manager Area_ → _Settings_ → _Global_ section. 
-- When option disabled, system shows tooltip: _Will be available in <KycReminderLockHours> hours after the user registration and profile verification._
-- System should show number of sent notifications in the format: _<N> reminders sent._ 
-- System should show last sent data - date/time in user’s timezone in the format: _Last sent on DD.MM.YYYY at HH:MM:SS_  
-- If no reminder has been sent yet, system shows text: _No reminders sent yet._
1. When the user confirmed  _Send reminder for KYC_ option, system should send the following notifications:
-- Email notification,
-- Notification in top bar,
-- Push notification.

## **Latest Sent Comment and Comment History**

1.  The **Latest Sent Comment** block appears on the KYC tab after the first rejection comment is submitted.
2.  The block stays hidden when no rejection comment exists.
3.  The block shows the latest submitted rejection comment only. It does not represent the user’s current KYC status.
4.  The block contains:
    *   **Status** — `Rejected`;
    *   **Submitted At** — submission date and time;
    *   **Support Agent** — staff member who submitted the rejection;
    *   **Comment** — exact final text sent to the user;
    *   **Template** — saved Template Code or `Manual comment`;
    *   **Language** — language used when submitting the comment.
5.  If an English template was used because the selected language was unavailable, the Language value appears as `English (fallback)`.
6.  For a manually entered comment, the Template value appears as `Manual comment`. The Language value shows the language selected during submission.
7.  Long comments display a shortened preview in the block.
8.  Clicking **Show more** opens the **Comment History** pop-up.
9.  The Comment History contains all submitted rejection comments, ordered from newest to oldest.
10.  The history table contains:
*   **Status**;
*   **Date**;
*   **Comment**;
*   **Template**;
*   **Language**.
11.  All history entries have the `Rejected` status.
12.  Long comments in the table display a shortened preview with **Show more / Show less**.
13.  The pop-up displays five comments per page.
14.  Pagination contains:
*   displayed range and total number of comments;
*   page numbers;
*   **Previous**;
*   **Next**.
15.  Selecting another page replaces the currently displayed entries without increasing the page length.
16.  The Latest Sent Comment block and Comment History are read-only.
17.  Previously submitted comments cannot be edited.
18.  Saved comment information does not change if the related template is later edited, disabled, or deleted.

### Flow

1.  The Support Agent selects the `Rejected` status and submits a comment.
2.  The system saves the final comment text, submission date/time, Support Agent, Template Code or `Manual comment`, and language.
3.  The submitted comment appears in the **Latest Sent Comment** block.
4.  If another rejection comment is submitted, it replaces the previous comment in the latest block.
5.  All submitted rejection comments remain available in **Comment History**.
6.  The Support Agent clicks **Show more** to open the history pop-up.
7.  The Support Agent uses pagination to view older rejection comments.
### Flow: 
1. User selects _Send reminder for KYC_ option.
1. System shows confirmation dialog:
-- Title: _Send reminder_
-- Text: _Are you sure you want to send reminder for KYC?_ 
-- Buttons: _Send_ / _Cancel_
1. User confirms action.
1. System:
-- sends notifications to the user,
-- show success toast: _KYC reminder sent._

## Objects of Prof
1. System should show _Objects of Prof_, configured for the KYC Scheme.
1. For each _Object of Prof_, the following data should be shown:
-- _Document type_
-- _Status_ - possible values: _In Review_ / _Verified_ / _Rejected_
-- _Created At_
-- _Modified At_
-- _Document preview_
-- Options
1. The following options are shown for each _Object of Prof_:
-- _Approve_ - allows to approve _Object of Prof_.
-- _Reject_ - allows to reject _Object of Prof_.
-- _Change status_ - allows to edit _Status_ and leave _Comment_.
-- _Delete object of prof_ - allows to delete _Object of Prof_.
1. The following actions are shown for each _Document_:
-- _Download_
-- _Zoom in_ 
-- _Zoom out_ 
-- _Rotate_

## Questions
1. System should show the following data:
-- _Status_ - possible values: _In Review_ / _Verified_ / _Rejected_
-- _Created At_
-- _Modified At_
-- _Questions_ list
-- _Answers_ - list of answers to the Question.
-- Actions 
1. The following actions are shown for **_Questions_ section**:
-- _Approve_ - allows to approve Questions.
-- _Reject_ - allows to reject Questions.
-- _Change status_ - allows to edit section _Status_ and leave _Comment_.
-- _Delete object of prof_ - allows to delete Questions.
1. For each _Question_, the following data is shown:
-- _Queation_
-- _Required_ - shown for required questions.
-- _Answers_ - list of possible answers to the _Question_ and user's choice / own ansrew.
1. _Answers_ should be colored:
-- _Correct_ answers - coloded in green,
-- _Incorrect_ **user's** answers - colored in red.
1. The following actions are shown for **_Questions_ section**:
-- _Approve_ - allows to approve Questions.
-- _Reject_ - allows to reject Questions.
-- _Change status_ - allows to edit section _Status_ and leave _Comment_.
-- _Delete object of prof_ - allows to delete Questions.

## FLOWS

### Edit KYC **verification** Status
1. User initiates change _KYC Status_ option.
1. User makes changes and saves.
1. System:
status was changed **In Review -> Verified**:
-- changes _KYC Status_ to _Verified_, 
-- allow the user to create new Account.  
-- allow Withdrawals for the user.  
-- allow Deposits for the user.  
-- sends notifications to the user: _Your documents have been successfully verified!_
status was changed **In Review -> Rejected**:
-- changes _KYC Status_ to _Rejected_, 
-- changes _KYC Status_ to _Rejected_, 
-- uses the final value of the Comment text field as the rejection reason, 
-- sends the rejection reason through the existing user notification flow, 
-- saves the final comment text, selected template, and language used, when applicable, 
-- displays the saved result in the Latest sent comment block, 
-- sends notifications to the user: _Your Verification process is unsuccessful._

#### Approve _Object of Prof_
1. User initiates _Approve_ option for the _Object of Prof_.
1. System changes _Object of Prof_ status to _Approved_.

#### Reject _Object of Prof_
1. User initiates _Reject_ option for the _Object of Prof_.
1. System displays a pop-up with: -- _Language_ selector. -- _Template_ selector. -- _Comment text_ field — editable and required.
 1. When the support agent selects a language, the system displays templates available for that language.
 1. When the support agent selects a template, the system fills the Comment text field with the selected template text. 
1. Support agent can edit the inserted text, replace it with a custom comment, or enter a manual comment without selecting a template. 
1. User confirms the action. 
1. System: 
-- changes _Object of Prof_ status to _Rejected_,
 -- uses the final Comment text value as the rejection reason, 
-- sends the final rejection reason through the existing user notification flow,
 -- saves the final comment text, selected template, and language used, when applicable,
 -- updates the Latest sent comment block.

#### Edit _Object of Prof_
1. User initiates _Edit_ option for the _Object of Prof_ section.
1. System shows pop-up with fields:
-- _Comment_ - editable, required
-- _Status_ - editable, required
1. User provides required data and confirms action.
1. System changes _Object of Prof_ _Status_ and saves comment.

#### Delete _Object of Prof_
1. User selects _Delete object of prof_ option.
1. System shows confirmation dialog:
-- Title: _Delete_
-- Text: _Are you sure you want to delete object of prof?_ 
-- Buttons: _Delete_ / _Cancel_
1. User confirms action.
1. System deletes _Object of Prof_.
