# KYC: Changing the Document Issuing Country (Wiki)

Source: https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/2244/KYC-Changing-the-Document-Issuing-Country
Wiki path: Valetax.wiki > Business Analysis > Member Area > User Profile > KYC: Changing the Document Issuing Country
Author / last edit: Anna Zvankovich, 23 июн. (year not shown). Read via Claude in Chrome on 2026-10-22. Transcribed verbatim (page text, no images/tables on page).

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
