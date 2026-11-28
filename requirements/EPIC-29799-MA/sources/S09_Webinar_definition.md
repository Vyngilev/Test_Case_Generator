# S09 — Wiki: Business Analysis / Data requirements / Webinar definition (уровень 1, родитель S01/S03)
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
