# S06 — Wiki: Business Analysis / Manager Area / [MA] Users / [MA] Webinars section
Прочитано: 2026-10-30, Azure DevOps MCP wiki get_page_content (read-only). Текст дословно; скриншот не загружался.

As an Administrator, I want to be able to view user's Webinars, so that I know the user's participation history and have access to participation management.

Path: /manager/users/<user_id>?tab=<n>

[Screenshot 2026-06-16 at 13.51.25.png — не загружался]

## Acceptance criteria

### Webinars list

1. System should allow to view list of Webinars the user has registered for.
1. Webinars details should be available in Manager Area -> Users -> User details -> WEBINARS tab.
1. WEBINARS tab should include list of user's Webinars (all Webinars including those where the user has Status = Disqualified).
1. For each Webinar, the following data should be shown:
-- ID
-- Webinar — name of the Webinar.
-- Webinar Status — see Webinar statuses.
-- Type — Open / Conditional.
-- Format — Online / Offline.
-- Status — user status (Registered / Disqualified).
-- Registered at
-- Start Date — Webinar Start Date.
-- End Date — Webinar End Date.
1. Data in the list is sorted by Webinar Start Date in descending order.
1. System should show pagination with 10 items per page.
1. For each Webinar, the following options are available:
-- View — opens Webinar Participant details for this user.

### Webinar Participant details

1. System should allow to view Webinar Participant details from the User context.
1. The Webinar Name and Webinar Status are shown in the page header (the page is accessed from the User details, so the Webinar context needs to be shown explicitly).
1. The following parameters should be available (see Webinar Participant definition):
1. Details
-- Webinar — Webinar Name, not editable, clickable, opens [MA] Webinar details.
-- Webinar Status — not editable.
-- Email — not editable.
-- Type — Open / Conditional.
-- Format — Online / Offline.
-- Webinar Kind — Scheduled / Broadcast.
-- Download Certificate — shown only if Issue Certificate = True for the Webinar and the user has Status = Registered after Webinar is Finished.
1. Participation
-- Status — editable, Registered / Disqualified.
-- Registered at — not editable.
-- Participation Confirmed
-- Disqualified at — not editable, set automatically when Status changes to Disqualified.
-- Disqualification Reasons — editable, required if Status = Disqualified.
-- Comment — editable.

### Disqualification Reasons

1. System allows to select one or more of the following reasons when Status is changed to Disqualified:
-- Manual Disqualification by Manager
-- Webinar Canceled
1. When user changes Status to Disqualified, system should show Disqualification Reasons block.
1. When user saves Disqualified Status, system should check that at least one Disqualification Reason is selected:
-- If no reason selected, system shows error message: "Select at least one disqualification reason".

## FLOWS

### Edit
1. User makes changes and clicks Save.
2. System shows confirmation dialog: Title: Edit; Text: Are you sure you want to update participant?; Buttons: Save / Cancel
3. User confirms action. System saves changes.

### Disqualify Participant
1. User changes Status to Disqualified, selects Disqualification Reasons, optionally leaves Comment, and clicks Save.
2. System shows confirmation dialog: Title: Edit; Text: Are you sure you want to update participant?; Buttons: Save / Cancel
3. User confirms action. System:
-- Sets Status = Disqualified.
-- Sets Disqualified at to current date and time.
-- Saves Disqualification Reasons and Comment.
-- Sends notification: "You have been Disqualified from the Webinar".

### Re-Register Participant
1. User selects a participant in status Disqualified, changes Status to Registered, and clicks Save.
2. System shows confirmation dialog: Title: Edit; Text: Are you sure you want to update participant?; Buttons: Save / Cancel
3. User confirms action. System:
-- Sets Status = Registered.
-- Clears Disqualified at.
-- Clears Disqualification Reasons.
-- Clears Comment.
-- Sends notification: "You have been Registered for the {webinar name} Webinar".
