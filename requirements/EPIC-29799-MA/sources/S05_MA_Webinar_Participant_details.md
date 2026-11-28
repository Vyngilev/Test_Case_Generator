# S05 — Wiki: Business Analysis / Manager Area / [MA] Events / [MA] Webinars / [MA] Webinar Participant details
Прочитано: 2026-10-30, Azure DevOps MCP wiki get_page_content (read-only). Текст дословно; скриншот не загружался.

As an Administrator, I want to be able to view and manage Webinar Participant details, so that I can manage participant status, handle disqualifications, and access certificates.

Path: /manager/webinars/<webinar_id>/participants/<participant_id>

[Screenshot 2026-08-20 at 10.34.39.png — не загружался]

## Acceptance criteria

1. System should allow to view and manage Webinar Participant details.
1. The Webinar Name and Webinar Status are shown in the page header (the page is accessed from within a Webinar context).

## PARTICIPANTS LIST

1. System should show list of participants registered for the Webinar.
1. For each Participant, the following data should be shown (see Webinar Participant definition):
-- ID
-- Email
-- Status — Registered / Disqualified.
-- Registered at
1. Data is sorted by Registered at in descending order.
1. System should show pagination with N items per page.
1. System should allow to search Participants by ID, Email, Status, Registered at (range).
1. For each Participant, the following options are available:
-- Edit — opens [MA] Webinar Participant details.
-- Delete
1. Clicking a Participant row opens [MA] Webinar Participant details.
1. For upcoming Webinars, a summary should be displayed above the participant list:
-- _Registered_ — total number of participants.

## PARTISIPAND DETAILS

1. The following parameters should be available (see Webinar Participant definition):
-- Email — not editable.
-- Status — editable, Registered / Disqualified.
-- Registered at — not editable.
-- Disqualified at — not editable, set automatically when Status changes to Disqualified.
-- Disqualification Reasons — editable, required if Status = Disqualified.
-- Comment — editable.

## CERTIFICATE

1. CERTIFICATE block is shown only if Issue Certificate = True for the Webinar.
-- Download Certificate — shown only for Participants with Status = Registered after Webinar is Finished. Allows to download the auto-generated PDF certificate.

## Disqualification Reasons

1. System allows to select one or more of the following reasons when Status is changed to Disqualified:
-- Manual Disqualification by Manager
-- Webinar Canceled
-- Conditions Not Met (automatic, not manually selectable)
1. When user changes Status to Disqualified, system should show Disqualification Reasons block.
1. When user saves Disqualified Status, system should check that at least one Disqualification Reason is selected:
-- If no reason selected, system shows error message: "Select at least one disqualification reason".

## Actions

1. The following actions are available at the bottom of the page:
-- Save

### Edit (Save)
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
1. User selects a Participant in status Disqualified, changes Status to Registered, and clicks Save.
2. System shows confirmation dialog: Title: Edit; Text: Are you sure you want to update participant?; Buttons: Save / Cancel
3. User confirms action. System:
-- Sets Status = Registered.
-- Clears Disqualified at.
-- Clears Disqualification Reasons.
-- Clears Comment.
-- Sends notification: "You have been Registered for the {webinar name} Webinar".

### Delete Participant (in participant list)
1. User initiates Delete action.
2. System shows confirmation dialog: Title: Delete; Text: Are you sure you want to delete this participant? This action cannot be undone.; Buttons: Delete / Cancel
3. User confirms action. System removes the Participant record.
