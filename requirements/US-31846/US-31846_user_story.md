# User Story 31846 — Add Document Issuing Country Selector to Auto KYC Flow

Source: Azure DevOps work item 31846 (screenshots provided in chat 2026-10-22:
`screenshot_description.webp`, `screenshot_ac.png`). Transcribed verbatim.
State: Done (Tested). Area: Valetax\Product Hub. Iteration: Valetax\Sprint 90.
Tags: 08.10.2026, BE, FE, Mobile, Refined, reln… (truncated in screenshot).
Wiki: https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/2244/KYC-Changing-the-Document-Issuing-Country — NOT READ (requires sign-in).

NOTE: the top of the Description is cut off in the screenshot; text starts mid-list.

## Description (partial)

[...beginning not visible...]
- Web Member Area;
- Valetax App.

The field must be displayed in the **Documents** section, at the top of the first Object of Proof.

The user must be able to select or change the document issuing country while KYC is still editable. When the country is changed, the system must apply the KYC configuration relevant to the newly selected country.

The confirmation popup must be implemented for both:
- Auto KYC flow;
- Manual KYC flow.

### Confirmation Popup

The popup must be shown only when the user has already uploaded or taken at least one document photo.

Text:
`Changing the country will reset the uploaded documents and your current verification progress. Do you want to continue?`

Buttons:
- Cancel
- Continue

If the user has not uploaded any documents or taken any document photos yet, the country must be changed immediately without showing the popup.

## Acceptance Criteria

1. The country selector is added to the Auto KYC flow in Web Member Area and Valetax App.
2. The field is displayed in the Documents section, at the top of the first Object of Proof.
3. The field is shown only once within the KYC flow.
4. The country change confirmation popup is added to both Auto KYC and Manual KYC flows.
5. The popup is shown only when the user has uploaded documents or taken at least one document photo.
6. If the user has not uploaded or taken any documents yet, the selected country is changed immediately without a popup.
7. When the user confirms the popup, the system resets the current verification progress and uploaded documents, then applies the KYC configuration for the newly selected country.
8. When the user cancels the popup, the selected country and current KYC progress remain unchanged.
