# S04 — Wiki: Business Analysis / Manager Area / [MA] Events / [MA] Webinars / [MA] Review Webinar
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
