# S01 — Wiki: Business Analysis / Manager Area / [MA] Events / [MA] Webinars / [MA] Webinars list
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
