# EPIC-29799 · Партия 1 — Manager Area (Feature #29801 «[Manager area] Webinars - 1 step»)

Источник: Azure DevOps, проект Valetax, read-only через MCP. Выборка: 2026-10-30.
Эпик: #29799 Webinars (отчёт `requirements/EPIC-29799/29799_epic_report.md`).
Feature #29801: State In Development, Rev 13, Description пустой.
Текст AC приведён дословно (English, из поля Acceptance Criteria).

---

## US-29845 — [MA] Webinars — Webinars list
State: Ready For Testing · Rev 52 · Changed 2026-10-28 · Tags: BE; BE refined; Refined · Sprint 92
Requirements Link / Design link: Wiki «[MA] Webinars list»
https://dev.azure.com/valetax/74f77112-47f5-4b78-bd0c-c6dfb6d4dba5/_wiki/wikis/4858ec75-9734-4380-a514-41a701bb107d?pagePath=%2fBusiness%20Analysis%2fManager%20Area%2f%5bMA%5d%20Events%2f%5bMA%5d%20Webinars%2f%5bMA%5d%20Webinars%20list
Refinement meeting (video): https://valetax.sharepoint.com/:v:/s/ProductEngineering/IQA4hO2mvs4yQpbEmIFSgLm7AVDgOVobm1z9AkHEDQ-Ounw?e=KwBAhk

Description: Add the Webinars section in Manager Area Events, listing all Webinars across owners with review highlighting and management actions.

Acceptance Criteria:
1. A "Webinars" section is added under Manager Area → Events, listing all Webinars across all owners, sorted by ID descending.
2. In Review rows are highlighted, and the header shows a "N webinars awaiting review" counter that filters the list to In Review on click.
3. "Add Webinar" creates a Manager-owned Webinar auto-set to Approved.
4. Edit is available for all; Delete only for statuses New and Declined.
5. Search and filters by Owner, Type, Format, Webinar Kind and Status are available.

Comments (1): 2026-10-28 — сборки crm manager (build 94121), crm (build 94119); «webinars-backend - latest dev».

---

## US-29846 — [MA] Webinars — Webinar details
State: Ready For Testing · Rev 67 · Changed 2026-10-28 · Tags: BE; BE refined; Refined
Requirements Link: Wiki «[MA] Webinar details», «[MA] Review Webinar»
https://dev.azure.com/valetax/74f77112-47f5-4b78-bd0c-c6dfb6d4dba5/_wiki/wikis/4858ec75-9734-4380-a514-41a701bb107d?pagePath=%2fBusiness%20Analysis%2fManager%20Area%2f%5bMA%5d%20Events%2f%5bMA%5d%20Webinars%2f%5bMA%5d%20Webinar%20details
https://dev.azure.com/valetax/74f77112-47f5-4b78-bd0c-c6dfb6d4dba5/_wiki/wikis/4858ec75-9734-4380-a514-41a701bb107d?pagePath=%2fBusiness%20Analysis%2fManager%20Area%2f%5bMA%5d%20Events%2f%5bMA%5d%20Webinars%2f%5bMA%5d%20Review%20Webinar

Description: Webinar details page in Manager Area with tabs for configuration, conditions, participants, feedback, nodes and partners, plus review actions.

Acceptance Criteria:
1. The page shows tabs General / Webinar Configuration / Conditions / Participants / Feedback (Finished or Canceled with feedback) / Nodes / Partners.
2. General is editable (incl. Speaker block and Entry Fee) and shows a collapsible Review history (Submitted / Approved / Declined with actor, date, and reason/comment for Declined).
3. Webinar Configuration fields follow Format and Webinar Kind visibility rules; switching Format or Kind clears non-applicable fields after confirmation.
4. Certificate Template file upload is shown when Issue Certificate = true, with download / replace / delete; deleting reverts to the default template.
5. Conditions are editable for Online + Scheduled; for Offline and Broadcast a placeholder is shown instead of the form.
6. Save / Approve / Decline actions are available at the bottom of the General tab.

Comments (3):
- 2026-10-01: setup project mostly done except redis/service bus/grpc connectors; wiring with crm-manager UI done; 12–16 h left for business requirements.
- 2026-10-19: «waiting for devops work - when it will be done - add BE builds + dev recheck».
- 2026-10-28: сборки crm manager (94121), crm (94119); «webinars-backend - latest dev».

---

## US-29849 — [MA] Webinars — Participant details
State: In Development · Rev 32 · Changed 2026-10-30 · Tags: BE; BE refined; Refined
Requirements Link: Wiki «[MA] Webinar Participant details»
https://dev.azure.com/valetax/74f77112-47f5-4b78-bd0c-c6dfb6d4dba5/_wiki/wikis/4858ec75-9734-4380-a514-41a701bb107d?pagePath=%2fBusiness%20Analysis%2fManager%20Area%2f%5bMA%5d%20Events%2f%5bMA%5d%20Webinars%2f%5bMA%5d%20Webinar%20Participant%20details

Description: Webinar Participant details in Manager Area, with participant list, detail view, and disqualify / re-register / delete actions.

Acceptance Criteria:
1. The Participants tab lists participants (ID, Email, Status, Registered at), sorted by Registered at descending.
2. For upcoming Webinars, a summary above the list shows Registered and Confirmed (participationConfirmed = true) as Expected attendance.
3. Participant details COMMON block shows Email (clickable → user details), Status (editable), Registered at, Participation Confirmed, Disqualified at, Disqualification Reason, Comment.
4. CERTIFICATE block is shown only if Issue Certificate = true and Webinar Kind ≠ Broadcast; Download Certificate only for Registered participants after the Webinar is Finished.
5. Disqualify sets Status to Disqualified with a reason (Manual Disqualification by Manager / Webinar Canceled) and optional comment; Re-Register restores Registered.
6. Delete removes the participant record after confirmation.

Comments: 0.

---

## US-29870 — [MA] Webinars — User Webinars tab
State: Backlog · Rev 33 · Changed 2026-10-30 · Tags: BE; BE refined; Refined
Requirements Link: Wiki «[MA] Webinar Participant details», «[MA] Webinars section» (Users)
https://dev.azure.com/valetax/74f77112-47f5-4b78-bd0c-c6dfb6d4dba5/_wiki/wikis/4858ec75-9734-4380-a514-41a701bb107d?pagePath=%2fBusiness%20Analysis%2fManager%20Area%2f%5bMA%5d%20Users%2f%5bMA%5d%20Webinars%20section

Description: Add the WEBINARS tab on the Manager Area User details page, showing the user's Webinar participation history with detail view and disqualify / re-register actions.

Acceptance Criteria:
1. The tab lists all Webinars the user is or was registered for, including Disqualified, with pagination.
2. Clicking a row opens the Webinar Participant details view (COMMON + CERTIFICATE blocks).
3. Disqualify and Re-Register actions are available with confirmation; Disqualification Reasons are limited to Manual Disqualification by Manager / Webinar Canceled.
4. Download Certificate is shown only if Issue Certificate = true, Webinar Kind ≠ Broadcast, and the user is Registered on a Finished Webinar.

Comments: 0.

---

# Решения QA Engineer (2026-10-30)
- Scope партии 1 (Manager Area, US-29845 / 29846 / 29849 / 29870, 21 AC) подтверждён; план — 12 кейсов (см. requirements_analysis.md §6).
- S02 (видео refinement) — SOURCE_UNAVAILABLE, `--blocks NONE`: на AC не влияет.
- Q1–Q4 (тестовые данные New/In Review/Declined, набор вкладок, условие Feedback, participationConfirmed) — не отвечены: остаются open_questions; ожидаемые результаты по спорным пунктам держатся по тексту User Story, расхождения с Wiki помечаются.
- Out of scope: Cancel Webinar, тексты уведомлений, функциональность вкладок NODES/PARTNERS, автодисквалификация Conditions Not Met.

# Связанные источники (дословно, уточняют AC; не переопределяют AC User Story)

---

## S01 — Wiki: Business Analysis / Manager Area / [MA] Events / [MA] Webinars / [MA] Webinars list
Прочитано: 2026-10-30, Azure DevOps MCP wiki get_page_content (read-only). Текст дословно; скриншоты (.attachments) не загружались.

As an Administrator, I want to be able to view list of all Webinars, so that I have access to Webinars view and management.

Path: /manager/webinars/

[Screenshot 2026-06-12 at 13.37.14.png — не загружался]

## Acceptance criteria

1. System should allow to view list of all Webinars across all owners (Manager-created and Partner-created).
1. Webinars list is available in Manager Area -> Webinars.
1. For each Webinar, the following data should be shown (see Webinar definition):
-- ID
-- Name
-- Owner — email or name of the creator (Manager or Partner).
-- Type — Open / Conditional. For Broadcast, always shown as Open.
-- Format — Online / Offline.
-- Webinar Kind — Scheduled / Broadcast. For Offline, always Scheduled.
-- Enabled
-- Status — see Webinar statuses. For Broadcast in status Running, a "Live" indicator is displayed alongside the status.
-- Participants — number of Registered participants.
-- Registration Start Date
-- Registration End Date
-- Webinar Start Date
-- Webinar End Date
-- Language
1. Data in the list is sorted by ID in descending order.
1. System should show pagination with N items per page (per system standard).

## "Needs approval" indicator

1. Webinars in status In Review should be visually highlighted in the list to draw the Manager's attention:
-- A "Needs approval" indicator should be displayed next to the Status column for In Review rows.
1. System should show a counter in the page header:
-- Counter format: "<N> webinars awaiting review"
-- Clicking the counter applies a filter showing only Webinars in status In Review.

## Search and filters

1. System should allow to search Webinars by:
-- ID (range From - To)
-- Name
-- Owner
-- Type
-- Format
-- Webinar Kind
-- Status
-- Language
-- Registration Start Date (range From - To)
-- Registration End Date (range From - To)
-- Webinar Start Date (range From - To)
-- Webinar End Date (range From - To)

## Actions

1. For each Webinar, the following options are available:
-- Edit — opens [MA] Webinar details.
-- Delete — available only for Webinars in statuses New and Declined.

### Add Webinar

1. System should allow to add a Webinar via the "Add Webinar" button at the top of the list.
1. To add a Webinar, user should fill in the following parameters (see Webinar definition):
-- Name — required.
1. After save, system should open [MA] Webinar details for further editing.
1. For Manager-created Webinars, system should set the initial status to Approved (see Webinar statuses).

### Delete Webinar

1. User selects Delete option for a Webinar in status New or Declined.
1. System shows confirmation dialog:
-- Title: Delete
-- Text: Are you sure you want to delete Webinar "<webinar name>"?
-- Buttons: Delete / Cancel
1. User confirms action. System deletes the Webinar.
1. Delete is not available for Webinars in other statuses.

Ссылки внутри (уровень 1): Webinar definition (/Business Analysis/Data requirements/Webinar definition), Webinar statuses (wiki 2090).

---

## S03 — Wiki: Business Analysis / Manager Area / [MA] Events / [MA] Webinars / [MA] Webinar details
Прочитано: 2026-10-30, Azure DevOps MCP wiki get_page_content (read-only). Текст дословно; скриншоты не загружались.

As an Administrator, I want to be able to view and manage Webinar details, so that I can configure Webinars, review Partner submissions, manage participants and feedback.

Path: /manager/webinars/<webinar_id>

## Acceptance criteria

1. System should allow to view and manage Webinar details.
1. Data should be separated into tabs:
-- GENERAL
-- WEBINAR CONFIGURATION
-- SPEAKER
-- CONDITIONS
-- PARTICIPANTS
-- FEEDBACK
-- NODES
-- PARTNERS
1. Action buttons available at the bottom of GENERAL tab (visibility depends on Status, see Actions section):
-- Decline
-- Approve
-- Save

## GENERAL

The following parameters should be available (see Webinar definition):
-- Enabled
-- Canceled
-- Name
-- Status — not editable, see Webinar statuses. For Broadcast in status Running, a "Live" indicator is displayed alongside the status.
-- Display Name — Localizable.
-- Description — Localizable.
-- Content Preview — Localizable. Optional for Broadcast.
-- Registration Start Date — date and time selector.
-- Registration End Date — date and time selector.
-- Webinar Start Date — date and time selector.
-- Webinar End Date — date and time selector.
-- Language — single value selector.
-- Audience Scope — Own Network / All.
-- Level — Beginner / Intermediate / Advanced.
-- Entry Fee — positive decimal (USD), optional. 0 or empty = free. Charged from the user's wallet at registration and transferred to the Webinar owner's wallet. Non-refundable. Applies to all Formats and Types.
-- Show Rating Publicly — toggle.
-- Collect Feedback — toggle. When disabled, no feedback is collected and no rating is shown to users.
-- Show Rating Publicly is shown/editable only when Collect Feedback = True. When Collect Feedback = False, no rating is collected or displayed anywhere, and Show Rating Publicly does not apply.
-- Add image option — if Image is uploaded, system should show image preview.

### Review history

1. A collapsible Review history section should be displayed below the form on the GENERAL tab.
1. Review history shows all review actions for the Webinar in reverse chronological order.
1. For each entry, the following data should be shown:
-- Action — Submitted / Approved / Declined
-- Date — timestamp in the format: DD Month YYYY, HH:MM
-- Actor — email of the Manager (for Approve / Decline) or Owner (for Submitted)
-- Reason — Decline Reason, shown only for Declined entries
-- Comment — Manager's comment, shown only for Declined entries
1. For Submitted entries that follow a Decline (resubmission), system should mark the entry with note: "resubmitted after changes".

## WEBINAR CONFIGURATION

1. The following parameters should be available, with visibility depending on Format and Webinar Kind (see Webinar definition Visibility rules summary):
-- Format — Online / Offline.
-- Webinar Kind — Scheduled / Broadcast. Shown only if Format = Online. For Offline, hidden (always Scheduled).
-- Type — Open / Conditional. For Broadcast, always Open and not editable.
-- Streaming Type — Internal / External. Shown only if Format = Online.
-- Stream URL — Shown only if Format = Online and Streaming Type = External.
-- Password — Shown only if Format = Online.
-- Address — Shown only if Format = Offline.
-- City — Shown only if Format = Offline.
-- Country — Shown only if Format = Offline.
-- Additional Link.
-- Recording URL.
-- Save Recording — toggle. When enabled, the recording becomes available after the Webinar is Finished (requires Recording URL). Editable after Finished.
-- Recording Visibility — Participants only / Everyone. Shown only when Save Recording = True. Editable after Finished.
---- Everyone — the recording is published to the public Webinars Library, visible to all users in scope.
---- Participants only — the recording is available to registered participants in their My Webinars only and is NOT shown in the Webinars Library.
-- Issue Certificate — toggle. Hidden for Broadcast.
-- Certificate Template — PDF file upload, shown only if Issue Certificate = True. Optional. Uploading a custom template is not required — if no file is uploaded, the Certificate is generated using the default Valetax template. The uploaded file must be a ready-made template with placeholders prepared by the Valetax design team (see Webinar Certificate).
-- If a Certificate Template is uploaded, the file name is displayed with actions to download, replace and delete it. Deleting the file returns the Webinar to the default Valetax template.
1. When switching Format or Webinar Kind, system should show confirmation dialog:
-- Title: Change configuration
-- Text: Switching will clear fields that do not apply to the new configuration. Continue?
-- Buttons: Continue / Cancel
1. On confirm, system clears fields that are not applicable to the new configuration.

## Visibility rules summary

| Field | Online + Scheduled | Online + Broadcast | Offline |
|---|---|---|---|
| Format | ✅ | ✅ (Online locked) | ✅ |
| Webinar Kind | ✅ | ✅ | ❌ (always Scheduled) |
| Type (Open / Conditional) | ✅ | ❌ (always Open) | ✅ |
| Entry Fee | ✅ | ✅| ✅ |
| Streaming Type | ✅ | ✅ | ❌ |
| Stream URL | ✅ (if External) | ✅ (if External) | ❌ |
| Password | ✅ | ✅ | ❌ |
| Address / City / Country | ❌ | ❌ | ✅ |
| Content Preview | ✅ | Optional | ✅ |
| Issue Certificate | ✅ | ❌ | ✅ |
| Certificate Template | ✅ | ❌ | ✅ |
| Conditions tab | ✅ | Shown with note "Conditions are not applicable for live broadcasts" | Shown with note "Conditions are not applicable for offline webinars" |
| Audience Scope | ✅ | ✅ | ✅ |
| Show Rating Publicly | ✅ | ✅ | ✅ |
| Collect Feedback | ✅ | ✅ | ✅ |
| Save Recording | ✅ | ✅ | ❌ |
| Recording Visibility | ✅ (if Save Recording) | ✅ (if Save Recording) | ❌ |

## SPEAKER

1. The following parameters should be available (see Webinar definition):
-- Speaker Name
-- Speaker Title
-- Speaker Bio — Localizable.
-- Speaker Specialization
-- Add Speaker Photo option — if Speaker Photo is uploaded, system should show image preview.

## CONDITIONS

1. For Webinars with Format = Online and Webinar Kind = Scheduled:
1. The following parameters should be available (see Webinar definition):
-- Min Participants
-- KYC required — toggle.
-- Minimum Balance — shown only for Type = Conditional.
-- Minimum Traded Lots — shown only for Type = Conditional.
-- Minimum Deposit — shown only for Type = Conditional.
1. For Webinars with Format = Offline:
System should show informational message instead of the form: "Conditions are not applicable for offline webinars".
1. For Webinars with Webinar Kind = Broadcast:
System should show informational message instead of the form: "Conditions are not applicable for live broadcasts".

### Conditions section is shown only for Webinars with Type = Conditional.

System should show the list of Conditions required to register, each with a visual indicator (met / not met):
-- Minimum Balance — shown if set. Indicator based on the user's total balance across all trading accounts (excluding bonuses and free margin).
-- Minimum Deposit — shown if set. Indicator based on the total deposits the user has made across all trading accounts.
-- Minimum Traded Lots — shown if set. Indicator based on the lots the user has traded from the Webinar's Registration Start Date up to the condition check (end of the registration period). Only lots traded within this window are counted; prior trading history is not included.
-- KYC required — shown if True. Indicator based on the user's KYC status.

### PARTICIPANTS - see [MA] Webinar Participant details

## FEEDBACK

FEEDBACK tab is available only for Webinars with Collect Feedback = True, in status Finished or Canceled.

### Summary
-- Average Rating — shown in the format: <N> stars (<M> ratings)
-- Response Rate — shown in the format: <M> of <N> Participants , where M is number of users who left a rating, N is total attendees.

### Rating distribution
-- 5 stars — <N> ratings
-- 4 stars — <N> ratings
-- 3 stars — <N> ratings
-- 2 stars — <N> ratings
-- 1 star — <N> ratings

## NODES

1. System should allow to assign the Webinar to selected Nodes:
-- enableNodeRefs — toggle. If disabled, the Webinar is available on all Nodes.
-- Nodes list — selectable list of Nodes (if enableNodeRefs = enabled).

## PARTNERS

1. System should allow to assign the Webinar to selected Partners:
-- enablePartnerRefs — toggle. If disabled, the Webinar is available for all Partners.
-- Partners list — selectable list of Partners (if enablePartnerRefs = enabled). Supports search, "Is multi" filter, "Only selected" filter.
-- Import Users option — allows to import a list of Partners by UserId or via file upload (Drag and Drop / Browse File). Provides Download Template option.

### Approve
1. User initiates Approve action.
1. System shows confirmation dialog: Title: Approve; Text: Do you want to approve Webinar "<webinar name>"?; Buttons: Approve / Cancel
1. User confirms action. System: Changes Webinar status to Approved; Sends notification to the Partner (owner); Adds entry to Review history.

### Decline
1. User initiates Decline action.
1. System shows dialog: Title: Decline; Decline Reason — required, single selection from predefined list (see [MA] Review Webinar); Comment — optional, free-form text; Buttons: Decline / Cancel
1. User confirms action. System: Changes Webinar status to Declined; Sends notification to the Partner (owner) with Decline Reason and Comment; Adds entry to Review history with reason and comment.

### Save
1. System saves changes to the Webinar without changing the status.

### Cancel Webinar
1. User initiates Cancel Webinar action.
System shows confirmation dialog: Title: Cancel Webinar; Text: Are you sure you want to cancel this Webinar? All registered participants will be notified. This action cannot be undone.; Buttons: Cancel Webinar / Keep
1. User confirms action. System: Changes Webinar status to Canceled; Sets Canceled flag to True; Disqualifies all Registered participants with reason "Webinar Canceled"; Sends notification "Webinar Canceled" to all participants.

Ссылки внутри (уровень 1): Webinar definition, Webinar statuses, [MA] Review Webinar (=S04), [MA] Webinar Participant details (=S05), Webinar Certificate.

---

## S04 — Wiki: Business Analysis / Manager Area / [MA] Events / [MA] Webinars / [MA] Review Webinar
Прочитано: 2026-10-30, Azure DevOps MCP wiki get_page_content (read-only). Текст дословно.

As an Administrator, I want to be able to review Partner-submitted Webinars, so that I can approve or decline them based on content quality and policy compliance.

## Acceptance criteria

1. System should allow to review Webinars in status In Review on [MA] Webinar details page.
1. Review actions (Approve / Decline) are available only for Webinars in status In Review.
1. When the Webinar is in status In Review:
-- Approve and Decline action buttons are displayed at the bottom of GENERAL tab.
-- The Webinar is highlighted as "Needs approval" in [MA] Webinars list.

## Auto-approval rules

1. Some Webinars bypass the review flow and are automatically set to status Approved on creation (see Webinar statuses):
-- Manager-created Webinars.
-- Partner-created Webinars with Audience Scope = Own Network.
1. Partner-created Webinars with Audience Scope = All require Manager review and are created with status In Review.

## Approve

1. User initiates Approve action on a Webinar in status In Review.
1. System shows confirmation dialog:
-- Title: Approve
-- Text: Do you want to approve Webinar "<webinar name>"?
-- Buttons: Approve / Cancel
1. User confirms action. System:
-- Changes Webinar status to Approved.
-- Sends notification to the Partner (owner): "Your Webinar has been approved".
-- Adds entry to Review history with Action = Approved, current date, Manager email.

## Decline

1. User initiates Decline action on a Webinar in status In Review.
1. System shows dialog:
-- Title: Decline
-- Decline Reason — required, single selection from predefined list (see Decline Reasons below).
-- Comment — optional, free-form text, max 512 characters.
-- Buttons: Decline / Cancel
1. User confirms action. System:
-- Changes Webinar status to Declined.
-- Sends notification to the Partner (owner): "Your Webinar has been declined" with Decline Reason and Comment.
-- Adds entry to Review history with Action = Declined, current date, Manager email, Decline Reason, and Comment.

## Decline Reasons

| Decline Reason | Description |
|---|---|
| Misleading financial claims | Webinar contains misleading or unsubstantiated financial claims (e.g. guaranteed returns). |
| Inappropriate content | Webinar contains inappropriate content (offensive language, harassment, etc.). |
| Insufficient information | Description, agenda, or other key fields lack sufficient information to assess the Webinar. |
| Language mismatch | Webinar Language does not match the target audience. |
| Unverified speaker | Speaker information cannot be verified or is misleading. |
| Duplicate content | Webinar duplicates existing content without added value. |
| Policy violation | Webinar violates Valetax content policy or applicable regulations. |
| Technical issues | Provided links, stream URL, or other technical details are invalid or non-functional. |
| Other | Other reason. Comment field becomes recommended. |

## Resubmission flow

1. After Decline, the Partner can edit and resubmit the Webinar:
-- Webinar is in status Declined.
-- Owner edits the Webinar.
-- Owner submits via "Submit for Review" action — status changes to In Review.
-- All previous review history is preserved.
-- New Submitted entry is added to Review history, marked with note "resubmitted after changes".
-- Manager receives the Webinar in their In Review queue again.
1. There is no limit on the number of resubmissions.

## Review history

1. Review history is displayed on [MA] Webinar details GENERAL tab in a collapsible section below the form.
1. System should keep history of all review actions for each Webinar. Entries are sorted by Date in descending order.
1. For each entry, the following data should be shown:
-- Action — Submitted / Approved / Declined.
-- Date — timestamp.
-- Actor — Manager (for Approve / Decline) or Owner (for Submitted).
-- Reason — Decline Reason (only for Declined entries).
-- Comment — Manager's comment (only for Declined entries).

---

## S05 — Wiki: Business Analysis / Manager Area / [MA] Events / [MA] Webinars / [MA] Webinar Participant details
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

---

## S06 — Wiki: Business Analysis / Manager Area / [MA] Users / [MA] Webinars section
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

---

## S07 — Wiki: Business Analysis / Data requirements / Webinar definition / Webinar statuses (уровень 1, родитель S01/S03/S04)
Прочитано: 2026-10-30, Azure DevOps MCP wiki get_page_content (read-only). Текст дословно.

## Statuses

The following statuses are applicable to all Webinars regardless of Format and Webinar Kind:

| Status | Description |
|---|---|
| New | Draft created by Partner. Not submitted for review yet. Editable by owner. |
| In Review | Submitted by Partner for Manager review. Pending Manager's decision. |
| Declined | Rejected by Manager with a reason. Editable by owner; can be resubmitted (returns to In Review). |
| Approved | Approved by Manager or auto-approved (Manager-created or Partner-created with Audience Scope = Own Network). Webinar is set up but registration has not opened yet. |
| Registration Open | Registration period has started. Users can register. |
| Coming Soon | Registration period has ended. Users who already registered are waiting for the Webinar to start. New registrations are not allowed (exception: see Broadcast-specific rules). |
| Running | Webinar is currently in progress. |
| Finished | Webinar has ended. |
| Canceled | Webinar was canceled by the owner or Manager. |

## Initial status on creation

| Creator | Audience Scope | Initial Status |
|---|---|---|
| Manager | Any | Approved |
| Partner | Own Network | Approved |
| Partner | All | In Review |

## Status transitions

### Manual transitions (triggered by user actions)

| From | To | Triggered by | Action |
|---|---|---|---|
| New | In Review | Partner (owner) | Submit for Review |
| In Review | Approved | Manager | Approve |
| In Review | Declined | Manager | Decline (with Decline Reason and optional Comment) |
| Declined | In Review | Partner (owner) | Edit and Resubmit |
| Any status (except Finished, Canceled) | Canceled | Manager / Partner (owner) | Cancel Webinar |

### Automated transitions (triggered by system)

| From | To | Trigger condition |
|---|---|---|
| Approved | Registration Open | Current time reaches Registration Start Date |
| Registration Open | Coming Soon | Current time reaches Registration End Date |
| Coming Soon | Running | Current time reaches Webinar Start Date |
| Running | Finished | Current time reaches Webinar End Date |

## Broadcast-specific rules

-- All 9 statuses and transitions work the same as for Scheduled.
-- Registration continues during Running status: users can register and join the Broadcast even after it has started.
-- In status Running, a "Live" indicator should be displayed in the UI alongside the status, on Webinar tiles, cards, and details pages.

## Visibility per status

| Status | Member Area | Landing Page | Partner (owner) | Manager |
|---|---|---|---|---|
| New | ❌ | ❌ | ✅ (own only) | ✅ |
| In Review | ❌ | ❌ | ✅ (own only) | ✅ (highlighted as "Needs approval") |
| Declined | ❌ | ❌ | ✅ (own only) | ✅ |
| Approved | ❌ | ✅ | ✅ | ✅ |
| Registration Open | ✅ | ✅ | ✅ | ✅ |
| Coming Soon | ✅ | ✅ | ✅ | ✅ |
| Running | ✅ | ✅ | ✅ | ✅ |
| Finished | ✅ (Past Webinars if Recording URL is set; My Webinars if user was Registered) | ✅ | ✅ | ✅ |
| Canceled | ✅ (My Webinars if user was Registered, with Canceled badge) | ❌ | ✅ | ✅ |

Notes:
-- A Webinar with Enabled = False is hidden from Member Area and Landing Page regardless of status.
-- Manager and Partner (owner) always see their own Webinars regardless of Enabled.

## Status side effects

| Transition | Side effect |
|---|---|
| → Registration Open | No automatic action. |
| → Coming Soon | For Conditional Webinars, system checks each Registered participant against the Webinar conditions (Minimum Balance, Minimum Traded Lots, KYC). Participants who do not meet the conditions are disqualified with reason "Conditions Not Met" and notified. Notifications "Reminder: Webinar tomorrow" (24h) and "Reminder: Webinar in 1 hour" (1h) are scheduled relative to Webinar Start Date — see Webinar Notifications. |
| → Running | Notification "Webinar Started" sent to Registered users. Live indicator activated for Broadcast. |
| → Finished | Certificates generated for eligible Registered participants (see Webinar Certificate). Feedback request triggered. Notification "Webinar Finished" sent. |
| → Canceled | All Registered participants are disqualified with reason "Webinar Canceled". Notification "Webinar Canceled" sent. |
| → Declined | Notification "Webinar Declined" sent to Partner (owner) with reason and comment. |
| → Approved | Notification "Webinar Approved" sent to Partner (owner) if applicable. |

## Resubmission after Decline

When a Webinar is in status Declined:
-- Owner can edit the Webinar.
-- Owner can resubmit via Submit for Review action — status changes back to In Review.
-- All previous review history is preserved and visible (see Review history section in [MA] Webinar details).

---

## S08 — Wiki: Business Analysis / Data requirements / Webinar definition / Webinar Participant definition (уровень 1, родитель S05/S06)
Прочитано: 2026-10-30, Azure DevOps MCP wiki get_page_content (read-only). Текст дословно.

## Webinar Participant parameters

| Parameter | Values | Required | Unique | Editable | Description |
|---|---|---|---|---|---|
| ID | Positive integers | Yes | Yes | No | Unique identifier of the Webinar Participant record. |
| User | User reference | Yes | No | No | User who registered for the Webinar. |
| Email | Email | Yes | No | No | User's email. |
| Webinar | Webinar reference | Yes | No | No | Webinar the user registered for. |
| Status | Registered / Disqualified | Yes | No | Yes | Current status of the participant. |
| Registered at | Date and time | Yes | No | No | Date and time when the user registered for the Webinar. |
| Disqualified at | Date and time | No | No | No | Date and time when the participant was disqualified. Set automatically when Status changes to Disqualified. |
| Disqualification Reasons | List, see below | No | No | Yes | Reasons for disqualification. Required if Status = Disqualified. |
| Comment | Text | No | No | Yes | Optional comment by Manager. |

## Disqualification Reasons

System allows to select one or more of the following reasons when Status is changed to Disqualified:
-- Manual Disqualification by Manager
-- Webinar Canceled
-- Conditions Not Met — set automatically when a participant of a Conditional Webinar has not met the required conditions by the end of the registration period.

## Status transitions

| From | To | Triggered by |
|---|---|---|
| Registered | Disqualified | Manager action; automatic on Webinar Canceled; automatic on registration close if Conditions not met (Conditional only) |

## Re-Register rules

When Manager re-registers a Disqualified participant:
-- Status changes to Registered.
-- Disqualified at is cleared.
-- Disqualification Reasons are cleared.
-- Comment is cleared.
-- System sends notification to the user: You have been Registered for the {webinar name} Webinar.

## Entry Fee handling

-- When a user registers for a Webinar with Entry Fee, the amount is charged from the user's wallet and transferred to the Webinar owner's wallet. Entry Fee Status is set to Paid.
-- Entry Fee is non-refundable. It is not returned on disqualification or Webinar cancellation.
-- Entry Fee Status values: Paid / N/A (N/A when the Webinar has no Entry Fee).

## Certificate eligibility

Participant is eligible to receive a Certificate of Attendance if all of the following conditions are met:
-- Webinar has Issue Certificate = True.
-- Webinar status is Finished.
-- Participant status is Registered (not Disqualified).
-- Webinar Kind is not Broadcast (Broadcasts do not issue certificates).

Certificate is auto-generated by the system using the Webinar Certificate template.

---

## S09 — Wiki: Business Analysis / Data requirements / Webinar definition (уровень 1, родитель S01/S03)
Прочитано: 2026-10-30, Azure DevOps MCP wiki get_page_content (read-only). Текст дословно.

## Webinar parameters

| Parameter | Values | Required | Unique | Editable | Description |
|---|---|---|---|---|---|
| ID | Positive integers | Yes | Yes | No | Unique identifier of the Webinar. |
| Enabled | True / False | No | No | Yes | Controls Webinar visibility in Member Area. When False, the Webinar is hidden from members regardless of status. |
| Canceled | True / False | No | No | Yes | Controls whether the Webinar is canceled. |
| Name | Text | Yes | No | Yes | Internal name of the Webinar, shown in Manager Area. |
| Status | Enum, see Webinar statuses | Yes | No | No | Current status of the Webinar. Changes via dedicated actions. |
| Format | Online / Offline | Yes | No | Yes | Format of the Webinar. Defines visibility of format-specific fields. |
| Webinar Kind | Scheduled / Broadcast | Yes | No | Yes | Kind of the Webinar. Shown and editable only if Format = Online. For Offline, Webinar Kind is always Scheduled. |
| Type | Open / Conditional | Yes | No | Yes | Type of the Webinar. For Broadcast, Type is always Open. |
| Entry Fee | Positive decimal (USD) | No | No | Yes | Cost of registration in USD. When set, charged from the user's wallet at the moment of registration and transferred to the Webinar owner's wallet. Non-refundable. If empty or 0, the Webinar is free. Applies to all Formats and Types. |
| Display Name | Text | Yes | No | Yes | Public name of the Webinar, shown to members. Localizable. |
| Description | Text | Yes | No | Yes | Description of the Webinar. Localizable. |
| Content Preview | Text | No | No | Yes | Ordered list of agenda items / what attendees will learn. Localizable. Optional for Broadcast. |
| Registration Start Date | Date and time | Yes | No | Yes | Start of the registration period. |
| Registration End Date | Date and time | Yes | No | Yes | End of the registration period. For Broadcast, registration may also continue during Running status (see Webinar statuses). |
| Webinar Start Date | Date and time | Yes | No | Yes | Planned start of the Webinar. |
| Webinar End Date | Date and time | Yes | No | Yes | Planned end of the Webinar. |
| Language | Single value selector | Yes | No | Yes | Language of the Webinar. |
| Level | Beginner / Intermediate / Advanced | Yes | No | Yes | Difficulty level of the Webinar. |
| Image | File (PNG / JPG / JPEG / WEBP) | No | No | Yes | Cover image of the Webinar, uploaded by the owner. |
| Audience Scope | Own Network / All | Yes | No | Yes | Audience scope. Affects review flow: when Scope = Own Network, Partner-created Webinars are auto-approved without Manager review. |
| Show Rating Publicly | True / False | No | No | Yes | Controls whether the Webinar's average rating and reviews are shown publicly to members and on the Landing page. Default: True. Does not affect visibility for the Webinar owner or Manager. |
| Collect Feedback | True / False | No | No | Yes | Whether feedback (star rating) is collected for this Webinar. When False, no feedback prompt is shown and no rating is displayed anywhere. Default: True. |

## Format-specific parameters

| Parameter | Values | Required | Editable | Description |
|---|---|---|---|---|
| Streaming Type | Internal / External | Yes (if Format = Online) | Yes | Where the stream is hosted. Internal = Valetax-hosted (Cloudflare). External = third-party platform (TikTok, etc.). Shown only if Format = Online. |
| Stream URL | URL | Yes (if Streaming Type = External) | Yes | Link to the live stream on the external platform. Shown only if Format = Online and Streaming Type = External. |
| Password | Text | No | Yes | Optional password to protect the stream. Shown only if Format = Online. |
| Address | Text | Yes (if Format = Offline) | Yes | Physical address of the venue. Shown only if Format = Offline. |
| City | Text | Yes (if Format = Offline) | Yes | City of the venue. Shown only if Format = Offline. |
| Country | Text | Yes (if Format = Offline) | Yes | Country of the venue. Shown only if Format = Offline. |
| Additional Link | URL | No | Yes | Optional supplementary link (materials, slides, directions, agenda PDF, etc.). |
| Recording URL | URL | No | Yes | Link to the recorded session. Set after the Webinar is finished. Triggers visibility on Past Webinars tab. |
| Save Recording | True / False | No | Yes | When True, the recording is published to the Webinars Library after the Webinar is Finished (requires Recording URL). Remains editable after Finished. Default: False. |
| Recording Visibility | Participants only / Everyone | No | Yes | Who can see the recording in the Webinars Library. Shown only when Save Recording = True. Remains editable after Finished. Default: Participants only. |
| Issue Certificate | True / False | No | Yes | Whether to issue Certificate of Attendance to Registered participants after the Webinar is Finished. Not applicable for Broadcast. |
| Certificate Template | File (PDF) | No | Yes | Custom Certificate template for the Webinar. Shown only if Issue Certificate = True. Optional — if not uploaded, Certificates are generated using the default Valetax template. The file is a ready-made template with placeholders, prepared by the Valetax design team. |

## Speaker parameters

| Parameter | Values | Required | Editable | Description |
|---|---|---|---|---|
| Speaker Name | Text | Yes | Yes | Speaker's full name. |
| Speaker Title | Text | No | Yes | Speaker's title or role. |
| Speaker Bio | Text | No | Yes | Short biography. Localizable. |
| Speaker Specialization | Text | No | Yes | Speaker's areas of expertise. |
| Speaker Photo | File (PNG / JPG / JPEG / WEBP) | No | Yes | Speaker's photo. |

## Conditions parameters

| Parameter | Values | Required | Editable | Description |
|---|---|---|---|---|
| Min Participants | Positive integer | No | Yes | Minimum number of participants for the Webinar. Motivational counter, does not block the Webinar from starting. |
| KYC required | True / False | No | Yes | Whether KYC verification is required to register. |
| Minimum Balance | Positive decimal (USD) | No | Yes | Minimum sum of user's own funds across all trading accounts, excluding bonuses and free margin. Applies only to Type = Conditional. |
| Minimum Traded Lots | Positive decimal | No | Yes | Min number of lots the user must trade from the Webinar's Registration Start Date until the condition check (end of the registration period). Only lots traded within this window are counted; historical trading is not included. The window is the same for all participants. Applies only to Type = Conditional. |
| Minimum Deposit | Integer | No | Yes | Min total deposits the user should have made across their trading accounts to qualify. Applies only to Type = Conditional. |

Notes:
-- Min Participants, KYC required apply to all Webinar Types.
-- Minimum Balance, Minimum Traded Lots, Minimum Deposit apply only to Webinars with Type = Conditional.
-- Conditional parameters (Minimum Balance / Minimum Traded Lots / Minimum Deposit) are not applicable for Webinars with Format = Offline or Webinar Kind = Broadcast.

## Nodes
-- enableNodeRefs — True / False. If False, the Webinar is available on all Nodes.
-- Nodes list — selected Nodes (if enableNodeRefs = True).

## Partners
-- enablePartnerRefs — True / False. If False, the Webinar is available for all Partners.
-- Partners list — selected Partners (if enablePartnerRefs = True).
-- Import Users option — allows to import a list of Partners (UserId or file upload).

## Visibility rules summary
(Таблица идентична S03 «Visibility rules summary».)

## Creation rules

| Creator | Audience Scope | Initial Status |
|---|---|---|
| Manager | Any | Approved |
| Partner | Own Network | Approved (bypasses Manager review) |
| Partner | All | In Review (requires Manager approval) |
