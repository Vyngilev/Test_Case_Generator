# Feature #36365 «KYC Rejection Template» — консолидированные требования

Источник: Azure DevOps, проект Valetax, read-only через MCP. Выборка: 2026-11-02.
Feature #36365: State In Development, Rev 61, Sprint 93, Area Product Hub. Дочерние стори: #36358, #30800, #36362.
Текст Description/AC приведён дословно (English, из полей work item; HTML-разметка снята).
Комментарии DEV — уточнения реализации, не AC (ссылки на билды опущены как нерелевантные требованиям).
Wiki (снимок 2b6ec6f3b3, 2026-11-02): W1 = `sources/W1_MA_KYC_Rejection_Templates.md`, W2 = `sources/W2_SA_User_KYC_section.md`. Wiki не заменяет AC стори.

---

## Feature #36365 — KYC Rejection Template
Description: Introduce multilingual KYC rejection comment templates managed in Manager Area and used by Support Area. Managers can create, enable, translate, edit, and delete reusable rejection templates. Support staff can select a language and template to populate the KYC rejection comment, edit it if needed, and view the latest sent comment for audit purposes.

Scope:
- D1. Add KYC Rejection Templates management under Manager Area → KYC.
- D2. Support template creation, editing, enabling/disabling, searching, filtering, and deletion.
- D3. Configure Template Name and Comment Text for English and supported languages.
- D4. Use English as the mandatory base language and fallback when a selected language translation is unavailable.
- D5. Add Language and Template selectors to the Support Area KYC tab and Reject popup for all KYC flows.
- D6. Populate the editable Comment field with the selected template text.
- D7. Send the final edited or custom comment through the existing rejection notification flow.
- D8. Add a read-only Latest sent comment block on the KYC tab with the latest sent text and relevant action metadata.

Tasks: #36358 [MA] KYC Rejection Templates; #30800 [SA] KYC Rejection Reason Templates with Localization; #36362 [SA] KYC template rejection history.

---

## US-36358 — [MA] KYC Rejection Templates
State: In Testing · Rev 39 · Changed 2026-11-02 · Tags: BE; BE refined; FE; Refined · Sprint 93

Description: Create a KYC Rejection Templates section in Manager Area under Support. It enables authorized users to manage reusable KYC rejection templates, including their enable status and localized Template Name and Comment Text for each supported language. Enabled templates will be available in Support Area.

Acceptance Criteria:
1. A new menu item, KYC Rejection Templates, is available under the Support section.
2. The KYC Rejection Templates list displays:
   2.1 Template Code
   2.2 Template Name
   2.3 English
   2.4 Translation count
   2.5 Enable
   2.6 Last Updated date
   2.7 Edit and Delete actions
3. Users can search templates by Template Code or Template Name.
4. Users can filter templates by Enable status and by configured language.
5. Users can create a template using + Add Template.
6. A new template contains:
   6.1 Enable toggle, enabled by default
   6.2 Unique Template Code
   6.3 Language tabs
   6.4 Template Name field per language
   6.5 Comment Text field per language
7. The supported language tabs are: English, Arabic, French, Indonesian, Malay, Portuguese, Russian, Spanish, Thai, Taiwanese, and Vietnamese.
8. English is selected by default and its Template Name and Comment Text are mandatory to save the template.
9. Template Code is mandatory, unique, and supports uppercase letters, numbers, and underscores only.
10. Other language versions are optional. A language counts as translated only when both Template Name and Comment Text are completed.
11. Users can edit an existing template, including its Enable status and content in every language tab.
12. Template Code is read-only on the Edit page.
13. Users can save changes or discard unsaved changes on the Edit page.
14. Users can delete a template only after confirming the deletion in the confirmation dialog.
15. Deleting a template removes all of its translations and makes it unavailable in Support Area.
16. Only templates with Enable set to Yes are available in Support Area.
17. Support Area uses the selected language version of the Template Name and Comment Text. If that language is not configured, it uses the English version as fallback.

DEV comments (2026-10-22, 2026-10-27, Aliaksei Kazlou):
- New keys for manager area: common.property.disabled = Disabled; common.property.code = Code; support.kycRejectionTemplate.addTitle = Add KYC rejection template; support.kycRejectionTemplate.editTitle = Edit KYC rejection template; support.kycRejectionTemplate.translations = Translations; support.kycRejectionTemplate.translationsCount = {0} of {1}; support.kycRejectionTemplate.codeInvalid = Only A-Z, 0-9 and _ are allowed; support.kycRejectionTemplate.englishRequired = English {0} is required to enable the template; support.kycRejectionTemplate.discardChanges = Discard changes; layout.sideMenu.support.kycRejectionTemplates = KYC Rejection Templates.
- manager.kyc.rejectionTemplate.getRange(int skip, int take, filter) - list of KYC rejection templates (sorted by 'ModifiedAt' desc). Filter model has fields: 'Search' (by Code or Name in any language), 'Enabled' (Boolean?), 'LanguageId' (Long?, only templates fully translated to this language). Returned models: 'Id', 'Code', 'Name' (English), 'HasEnglish', 'FilledTranslationCount', 'TotalTranslationCount', 'Enabled', 'ModifiedAt'.
- getSingle(long id), create(dto), update(long id, dto) ('Code' can't be changed), delete(long id).
- VALIDATION: 'Code' is required, unique, max 50 characters, uppercase letters, numbers and underscores only; 'Name' max 200 characters; English 'Name' and 'CommentText' are required to enable the template; Each language can be specified only once in 'Translations'; A translation counts as filled only when both 'Name' and 'CommentText' are set.

---

## US-30800 — [SA] KYC Rejection Reason Templates with Localization
State: In Testing · Rev 77 · Changed 2026-11-02 · Tags: BE; BE refined; FE; Refined · Sprint 93

Description: Support Area ->KYC. Enhance the manual KYC review screen by adding predefined rejection reason templates to speed up the process. Staff must be able to select a template (which auto-fills the comment) or type a custom comment manually.

Acceptance Criteria:
1. The system displays Language and Template selectors above the existing Comment field on the KYC tab , in the Reject and Change status popup.(when change to reject)
2. The selectors are available for all KYC types and flows, including manual KYC and external KYC flows.
3. The system retrieves rejection templates, translated Template Names, and Comment Texts from Manager Area → KYC Rejection Templates.
4. Only templates enabled in Manager Area are available for selection in Support Area.
5. The Language selector displays all supported template languages: English, Arabic, French, Indonesian, Malay, Portuguese, Russian, Spanish, Thai, Taiwanese, and Vietnamese.
6. After the staff member selects a language, the Template selector displays enabled templates using the Template Name configured for that language.
7. If an enabled template does not have a complete translation for the selected language, the Template selector displays its English Template Name as fallback.
8. After the staff member selects a template, the system fills the Comment field with the Comment Text configured in Manager Area for the selected language.
9. If the selected template does not have a complete translation for the selected language, the system fills the Comment field with the English Comment Text and identifies the language as English (fallback).
10. The Comment field remains editable. Staff can edit the loaded template text, replace it with a custom comment, or submit a rejection using only a custom comment.
11. When staff confirms Reject or Update status, the system sends the final value of the Comment field through the existing user rejection notification flow.
12. When staff confirms the action, the system saves:
    - The final sent comment text.
    - The selected template, when a template was selected.
    - The requested language.
    - The language actually used, including English (fallback) where applicable.
    - The submission date/time.
    - The staff member who submitted the action.
13. User can just ad a comment as in old logic without choosing language and template selector ,in this case the selectors will be empty
14. After the staff member selects a Language, the system displays the available templates in that language, but the staff member must manually select the required Template before its text is added to the Comment field.

DEV comments (2026-10-27, 2026-10-29, Aliaksei Kazlou; 2026-10-29 Andrei Khouryn):
- New endpoint: support.kyc.rejectionTemplate.getEnabled(long? languageId) - list of enabled KYC rejection templates in the selected language (sorted by 'Name'). If the template isn't fully translated (Name + CommentText) to the selected language, the English version is returned; 'LanguageId' is the language actually used. If 'languageId' isn't passed or doesn't exist, English is used.
- Endpoint support.qform.reject (also support.qform.additional.reject, support.qform.digitalcard.reject): Now accepts 2 optional params: 'templateId' and 'languageId'; The rejection is saved to the rejection comment log.
- Endpoint support.qform.updateStatus (also additional / digitalcard): Now accepts 2 optional params; The rejection is saved to the rejection comment log only when status = rejected.
- Endpoint support.qform.object.of.proof.reject (also additional / digitalcard): Now accepts 2 optional params; The document rejection is saved to the rejection comment log, linked to the document.
- Endpoint support.qform.object.of.proof.update (also additional / digitalcard): now accepts 2 optional params; the document rejection is saved to the rejection comment log only when status = rejected.
- BEHAVIOR: New params are optional: existing calls work as before. The comment text actually sent to the client is always saved. Template 'Code' and 'Name' are saved at the moment of rejection: later editing or deleting the template doesn't change them in the log.
- «waiting for the second task - check together then» (30800 проверяется вместе с 36362).

---

## US-36362 — [SA] KYC template rejection history
State: In Testing · Rev 45 · Changed 2026-11-02 · Tags: BE; BE refined; FE; Refined · Sprint 93

Description: Add a read-only Latest Sent Comment block to the KYC tab showing the latest submitted rejection comment. Staff can open a paginated Comment History pop-up to view all previous rejection comments and their related template and language information.

Acceptance Criteria:
1. The Latest Sent Comment block appears after the first KYC rejection comment is submitted.
2. The block stays hidden when the user has no rejection comments.
3. The block shows the latest Rejected comment only.
4. The block shows the submission date/time, staff member, and exact comment sent to the user.
5. For a template-based comment, the block shows the Template name and language used.
6. If English fallback was used, the language appears as English (fallback).
7. For a manual comment, the Template value appears as Manual comment.
8. A new rejection comment replaces the information shown in the Latest Sent Comment block.
9. The block is read-only. Staff cannot edit previously submitted comments.
10. Clicking Show more opens the Comment History pop-up.
11. The history contains all submitted rejection comments, ordered from newest to oldest.
12. The history table includes Status, Date, Comment, Template, and Language.
13. The pop-up shows five comments per page with the result count, page numbers, Previous, and Next.

DEV comments (2026-10-27, Aliaksei Kazlou; 2026-11-02 Sergei Omelchuk):
- support.kyc.rejectionComment.getLatest(long userId, kind) - Latest Sent Comment block: the last rejection comment for the user and KYC type, or null if there are none. Fields: 'Id', 'CreatedAt', 'CommentText', 'QFormObjectOfProofId', 'TemplateId', 'TemplateCode', 'TemplateName', 'RequestedLanguageId', 'RequestedLanguageTitle', 'UsedLanguageId', 'UsedLanguageTitle', 'IsFallback', 'ByUserId', 'ByUserEmail'. 'kind' is enum: main / additional / digitalCard.
- support.kyc.rejectionComment.getRange(long userId, kind, int skip, int take) - Comment History with paging (sorted by 'CreatedAt' desc); 'Count' is the total number of records.
- BEHAVIOR: Latest Sent Comment and Comment History are separate for each KYC type (main / additional / digitalCard). 'TemplateId', 'TemplateCode', 'TemplateName' are empty for manual comments; 'TemplateId' is empty if the template was deleted, while 'TemplateCode' and 'TemplateName' keep the values saved at the moment of rejection. 'RequestedLanguage*' is the language selected by the agent, 'UsedLanguage*' is the language actually sent; 'IsFallback' = true when they differ.
- «its one build for two tasks» (одна сборка для 30800 и 36362).

---

## Wiki (уточнения, не AC) — дословные фрагменты
W1 ([MA] KYC Rejection Templates, 2026-09-02):
- «A new page named KYC Rejection Templates is available under the KYC menu in Manager Area.»
- «The English column displays Yes only when both English Template Name and English Comment Text are saved.»
- «The page provides a search field that finds templates by Template Code or English Template Name.»
- «An Enable filter: All, Yes, No.» / «When a language is selected in the Language filter, the list displays only templates with a completed translation for that language.»
- «The system shows a validation message if the Template Code is invalid or already exists.»
- «If a non-English tab has only one field completed, the system must not count it as a translation and must show validation when the user tries to save that language content.»
- «After a successful save, the system returns the user to the template list and displays a success message.» / «Clicking Cancel returns the user to the template list without creating a template.»
- «If the user clears both English fields, the system must require the template to be disabled before allowing Save Changes.» / «Disabled templates can be saved as drafts without complete English content and are not available in Support Area.» / «When enabling an incomplete template, the system displays a validation error.»
- «Clicking Save Changes saves all valid changes and updates Last Updated date/time.»
- Delete dialog: «Are you sure you want to delete this template {Template Name}?» with Delete and Cancel; «After deletion, the template is removed from the list and a success message is displayed.»

W2 ([SA] User KYC section (regular process), 2026-08-28):
- «Language and Template selectors should be displayed for all KYC types on the KYC tab, including Manual, Auto, and External KYC.»
- «Template options should be provided from CS Team KYC Templates.xlsx.» (расходится с US-30800 AC3)
- «Template — saved Template Code or Manual comment» (расходится с US-36362 AC5 «Template name»)
- «For a manually entered comment, the Template value appears as Manual comment. The Language value shows the language selected during submission.»
- «Long comments display a shortened preview in the block.» / «Long comments in the table display a shortened preview with Show more / Show less.»
- «Pagination contains: displayed range and total number of comments; page numbers; Previous; Next.»
- «Saved comment information does not change if the related template is later edited, disabled, or deleted.»
