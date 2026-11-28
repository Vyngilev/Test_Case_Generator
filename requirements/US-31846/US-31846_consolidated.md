# US-31846 — consolidated requirement (for scripts/prepare.py)

Assembled 2026-10-22 from the files in this folder, without changes to the wording.
Section A is the authoritative User Story. Section B is the Wiki, used to clarify terms, statuses and reset details; it does not override AC.
Section C is the scope decision the human QA reviewer confirmed in chat on 2026-10-22. It is not product behaviour.

## C. Confirmed scope decisions (human QA, 2026-10-22)
- C1 (confirmed 2026-10-22 by closed Bug 39794, section D): follow the User Story: the popup is shown only when documents were uploaded or a document photo was taken; otherwise the country changes immediately. The Wiki's unconditional popup is not used for expected results.
- C2 (revised 2026-10-22 by human QA, based on closed Bug 39798, section D): External KYC is IN SCOPE: switching to the External KYC flow after a country change and no return to the previous regional scheme (Wiki "External KYC").
- C3: Resetting an unfinished Face Verification and Face Verification as a popup trigger are NEEDS_CLARIFICATION; no expected results are built on them.
- Platforms: Web Member Area and Valetax App; App builds exist for iOS and Android (story comments, section D).
- Open questions: default value of the selector; how "disabled" looks; same country re-selected; closing the popup without its buttons; uploaded-then-deleted file; documents of a previous Rejected attempt; persistence after reload; test countries with confirmed Auto and Manual configuration.

---
## A. User Story (source: US-31846_user_story.md)
## Description (beginning restored from Azure DevOps API, 2026-10-22)

Add the Country by which the document is issued selector to the Auto KYC flow in:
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

---
## B. Wiki (source: wiki_KYC_Changing_Document_Issuing_Country.md)
## Overview

During the KYC process, the user can specify the country that issued their document. The selected country determines which KYC scheme should be applied to the user.
The country change logic applies to all KYC flow types:

- Auto KYC;
- Manual KYC;
- External KYC.

## Country Selector

The country selector is displayed in the Documents section: Country by which the document is issued

The field is located at the top of the first Object of Proof and is displayed only once within the entire KYC flow.

The document issuing country may differ from the user's registration country. The system must use the selected document country to determine the applicable KYC configuration.

## How the KYC Flow Is Determined

After the user selects or changes the document issuing country, the system must determine the KYC configuration assigned to that country.

Depending on the configuration, a country may use one of the following KYC Approval Types:

- Manual;
- Auto;
- External.

After the country is changed, the system must:

1. Determine the KYC Approval Type for the newly selected country.
2. Apply the relevant KYC scheme.
3. Update the available document types.
4. Update the required KYC steps.
5. Display the relevant texts, requirements, and instructions for the selected scheme.

The user may move between Auto KYC and Manual KYC depending on the KYC configuration of the selected country.

### Example

A user starts KYC for Malaysia, where Auto KYC is applied.

Later, the user selects Indonesia as the document issuing country. If Indonesia uses Manual KYC, the system must change the KYC Approval Type to Manual and apply the Manual KYC flow for Indonesia.

Likewise, if the selected country uses Auto KYC, the user must proceed through the Auto KYC flow. If the selected country uses External KYC, the relevant External KYC flow must be applied.

## Changing the Country Before Document Submission

The user may change the country as long as the documents have not yet been submitted for review. The country can still be changed if the user has already:

- uploaded one or more documents;
- taken a photo of a document;
- started the Face Verification process.

As document requirements, available document types, and the KYC flow may differ by country, changing the country resets the current verification progress.

Before applying the new country, the system must display a confirmation popup:

`Changing the country will reset the uploaded documents and your current verification progress. Do you want to continue?`

After confirmation, the system must:

- remove all uploaded documents;
- remove all document photos;
- reset the selected document type;
- reset the current KYC progress;
- reset any unfinished Face Verification flow, if started;
- apply the relevant KYC scheme for the selected country.

## When the Country Can Be Changed

The country selector is editable only when KYC has one of the following statuses:

- Not Verified;
- Rejected.

This allows the user to change the country and restart the KYC process after a rejected verification attempt.

## When the Country Cannot Be Changed

The country selector must be disabled when:

- documents have already been submitted for review;
- KYC is in the In Review status;
- KYC has been approved;
- KYC is in any other final status except Rejected.

## External KYC

If the user selects a country that uses External KYC, the system must switch the user to the External KYC flow configured for that country.

For example, if the user selects Uruguay and Uruguay is configured to use External KYC, the user must continue verification through the External KYC flow for Uruguay.

For External/Internal KYC, returning the user to the previous regional KYC scheme is not supported within the current KYC session. Once a country with External KYC has been selected, the user must complete the corresponding External KYC flow.

---
## D. Related work items (Azure DevOps API, read 2026-10-22; quoted verbatim, test credentials omitted)
Closed/resolved defects of this story. They confirm the intended behaviour; they do not add new product rules beyond the User Story and Wiki.

### Bug 39794 (Closed): [KYC] Country change confirmation popup is displayed when changing country without uploaded documents
After a rejected KYC attempt, the user changes the Document Issuing Country and confirms the country change.
As expected, the system resets the previous KYC progress, removes all previously uploaded documents/photos, and applies the KYC scheme for the newly selected country.
If there are no uploaded documents/photos after the previous KYC reset, the next country change must be applied immediately without displaying the confirmation popup.

### Bug 39798 (Closed): [KYC] Incorrect KYC flow behavior when changing Document Issuing Country: External KYC is not applied and country change is allowed for In Review
If the newly selected country uses External KYC, the system must switch the user to the External KYC flow configured for that country.
The Document Issuing Country must not be editable when documents have already been submitted for review or KYC is in the In Review status.
Defect example: changing the country from Indonesia (Auto) to India (External / Sumsub) does not switch the user to the Sumsub KYC flow.

### Issue 39799 (Resolved): [KYC] Uploaded documents are not cleared after changing Document Issuing Country when both countries use the same KYC Scheme
When a user with a rejected KYC changes the Document Issuing Country, all documents and document photos uploaded for the previous country must be removed.
Defect: when the newly selected country uses the same KYC Scheme as the previous country, the existing Object of Proof is reused and the previously uploaded documents remain associated with it.
Repro (shortened): Country A and Country B use the same KYC Scheme; start KYC with Country A, select a Document Type, upload documents, submit, reject the KYC Form, open KYC again, change the country to Country B, click Continue in the confirmation popup, check the Documents/Object of Proof, then refresh the page or log out and log in again and check the Documents/Object of Proof again.

### Story comments
App builds: ios: 49.0.1 (2072), android: 61.0.1 (472).

---
## E. Linked sources read 2026-10-22 by source_links.py workflow (registry: source_registry.json, report: source_report.md)
Section E adds what the linked sources contain beyond sections A, B and D. It does not override the User Story AC. Visual readings of designs are marked "(visual)": they are design facts, not AC; any difference from AC is a CONFLICT/NEEDS_CLARIFICATION, never silently used as an expected result.
S11 (Refinement meeting recording, 01.07.2026) is SOURCE_UNAVAILABLE (video, no transcript); QA Engineer decided in chat 2026-10-22 that it does not affect the AC.

### E1. Figma Web — node 60749-2494 "Change country popup" (S09, visual)
- Country selector label: Please select the country by which the document is issued:
- Selector position: below "Choose one of the following documents and upload it:" (Passport / National ID / Driving License), above "Bio page".
- Popup title: Change country
- Popup has a close icon (✕) in addition to the Cancel and Continue buttons.
- Popup text: Changing the country will reset the uploaded documents and your current verification progress. Do you want to continue?

### E2. Figma Valetax App — node 34997-44419 "Change country popup" (S10, visual)
- Country selector label: Country by which the document is issued
- Selector position: below the list of document types, above "Front side".
- Popup is a bottom sheet with title "Change country", a close icon (✕), the same text, and the Cancel and Continue buttons.

### E3. Wiki 2244 image (S08, visual)
- Web screenshot in the Wiki shows the label "Please select the country by which the document is issued:" with the selected value Italy, below the document type options.

### E4. BA task 31065 image (S05, visual)
- Web Profile KYC mock-up with an empty red frame to the right of the document type options (placeholder for the selector); no requirement text.

### E5. Wiki [MA] Nodes — KYC Settings and KYC Rules (S17, verbatim)
Path: /manager/regions/nodes — Manager Area -> Regions -> Nodes.
-- Individual KYC Schema Approval - defines how the Individual KYC scheme is approved. Possible values: None / Manual / Auto / External.
-- Company KYC Schema Approval - defines how the Company KYC scheme is approved. Possible values: None / Manual / Auto / External.
User-level KYC Schema Approval Type has higher priority than Node-level value.
If user-level value is not set, system uses the Node-level value; if Node-level value is also not set, default global KYC approval logic is used.
If Approval Type = External, system uses the selected KYC Schema external processing configuration instead of legacy Auto/Manual verification logic.

### E6. Wiki [MA] KYC Schemas list and US 36739 (S18, S06, verbatim)
If a user selects Individual as the client type during registration, System should search for an applicable KYC Schema in the following order: Partner Network; Nodes: a. Country, b. Region, c. Company; Default for manual approval.
Company users always use the Manual Approval Type.

### E7. Scope decisions v4 (human QA, confirmed in chat 2026-10-22; not product behaviour)
- C4: Web cases check the selector label from Figma Web and the Wiki image (E1, E3); App cases check the label from the Wiki text and Figma App (E2).
- C5: the selector position is checked verbatim by AC2 ("at the top of the first Object of Proof"), without relying on neighbouring elements from the designs.
- Q9: the popup title "Change country" and the close icon (✕) are checked as design facts; the behaviour of ✕ is an open question.
- Q5/Q13/Q14: preconditions configure the country Approval Type in Manager Area -> Regions -> Nodes -> KYC Settings (E5); the test user has Client Type = Individual and no user-level KYC Schema Approval Type. Company users and user-level overrides are out of scope.
