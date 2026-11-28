# S03 — Wiki: Business Analysis / Manager Area / [MA] Events / [MA] Webinars / [MA] Webinar details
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
