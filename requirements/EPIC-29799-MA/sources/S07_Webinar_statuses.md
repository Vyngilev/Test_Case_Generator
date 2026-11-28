# S07 — Wiki: Business Analysis / Data requirements / Webinar definition / Webinar statuses (уровень 1, родитель S01/S03/S04)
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
