# Wiki snapshot 2b6ec6f3b3 (2026-11-02). Page: /Business Analysis/Manager Area/[MA] Support/[MA] KYC Rejection Templates · modified 2026-09-02
URL: https://dev.azure.com/valetax/74f77112-47f5-4b78-bd0c-c6dfb6d4dba5/_wiki/wikis/4858ec75-9734-4380-a514-41a701bb107d?pagePath=%2FBusiness%20Analysis%2FManager%20Area%2F%5BMA%5D%20Support%2F%5BMA%5D%20KYC%20Rejection%20Templates

**As a Manager Area user,**  
I want to create and manage multilingual KYC rejection templates,  
so that Support Area users can quickly select a standardized rejection reason and send the correct comment in the customer’s language.

**Detailed Acceptance Criteria**
----------------------------

**1. Access and template list**
---------------------------

1.  A new page named **KYC Rejection Templates** is available under the **KYC** menu in Manager Area.
    
2.  The page displays all created templates in a table.
    
3.  Each template row displays:
    *   Template Code
        
    *   English Template Name
        
    *   English status: `Yes` or `No`
        
    *   Translation count, for example `6 of 11`
        
    *   Enable status: `Yes` or `No`
        
    *   Last Updated date and time
        
    *   Edit action
        
    *   Delete action
        
4.  The **English** column displays `Yes` only when both English Template Name and English Comment Text are saved.
    
5.  The **Translations** column counts a language only when both Template Name and Comment Text are completed for that language.
    
6.  The page provides a search field that finds templates by Template Code or English Template Name.
    
7.  The page provides:
    *   An Enable filter: `All`, `Yes`, `No`.
        
    *   A Language filter: `All` and all supported languages.
        
8.  When a language is selected in the Language filter, the list displays only templates with a completed translation for that language.
    
9.  The page includes an **+ Add Template** button.
    

**2. Create template**
------------------

1.  Clicking **+ Add Template** opens the **Add KYC Rejection Templates** page.
    
2.  The page contains:
    *   Enable toggle
        
    *   Template Code field
        
    *   Language tabs
        
    *   Template Name field
        
    *   Comment Text field
        
    *   Save Template button
        
    *   Cancel button
        
3.  The Enable toggle is set to enabled by default.
    
4.  The Template Code is required.
    
5.  Template Code must be unique across all KYC rejection templates.
    
6.  Template Code accepts only uppercase letters, numbers, and underscores. For example: `DOCUMENT_IS_NOT_CLEAR`.
    
7.  The system shows a validation message if the Template Code is invalid or already exists.
    
8.  The available language tabs are:
    *   English
        
    *   Arabic
        
    *   French
        
    *   Indonesian
        
    *   Malay
        
    *   Portuguese
        
    *   Russian
        
    *   Spanish
        
    *   Thai
        
    *   Taiwanese
        
    *   Vietnamese
        
9.  English is selected when the page first opens.
    
10.  On every language tab, the user can enter:
 
      *   Template Name
        
      *   Comment Text
        
11.  English Template Name and English Comment Text are required before the template can be saved.
    
12.  Template Name and Comment Text are optional for all non-English languages.
    
13.  A non-English language is treated as configured only when both Template Name and Comment Text have values.
    
14.  If a non-English tab has only one field completed, the system must not count it as a translation and must show validation when the user tries to save that language content.
    
15.  Clicking **Save Template** creates the template, its saved translations, and its selected Enable status.
    
16.  After a successful save, the system returns the user to the template list and displays a success message.
    
17.  Clicking **Cancel** returns the user to the template list without creating a template.
    

**3. Edit template**
----------------

1.  Clicking Edit opens the **Edit KYC Rejection Templates** page for the selected template.
    
2.  The page displays the template’s existing Enable status, Template Code, and language content.
    
3.  Template Code is read-only on the Edit page.
    
4.  The user can:
    *   Change the Enable status.
        
    *   Update Template Name and Comment Text for any language.
        
    *   Add a new translation for an empty language tab.
        
    *   Remove a non-English translation by clearing both fields.
        
5.  If the template remains enabled, English Template Name and English Comment Text must remain completed.
    
6.  If the user clears both English fields, the system must require the template to be disabled before allowing Save Changes.
    
7.  Clicking **Save Changes** saves all valid changes and updates Last Updated date/time.
    
8.  Clicking **Discard Changes** returns to the template list without applying unsaved changes.
    
*   Enabled templates require both English **Template Name** and **Comment Text**.
*   Disabled templates can be saved as drafts without complete English content and are not available in Support Area.
*   When enabling an incomplete template, the system displays a validation error.

**4. Delete template**
------------------

1.  Clicking Delete opens a confirmation dialog.
    
2.  The dialog displays:
    

text

`Are you sure you want to delete this template {Template Name}?`

3.  The dialog provides **Delete** and **Cancel** actions.
    
4.  Clicking Cancel closes the dialog without changing the template.
    
5.  Clicking Delete removes the template and all language translations.
    
6.  After deletion, the template is removed from the list and a success message is displayed.
    
7.  A deleted template must not be available in Support Area.
    

**Support Area Logic**
------------------

Manager Area is the source of the KYC rejection templates. Support Area reads the enabled templates and their translations from this configuration.

Available templates
-------------------

1.  Support Area displays only templates where Enable is set to `Yes`.
    
2.  A newly created enabled template becomes available in Support Area after it is saved.
    
3.  If a template is disabled, it must no longer appear in the Support Area Template dropdown.
    
4.  If a template is deleted, it must no longer appear in the Support Area Template dropdown.
    

Language and template selection
-------------------------------

1.  Support Area contains:
    *   A Language selector.
        
    *   A Template selector.
        
    *   An editable Comment Text field.
        
2.  The Language selector contains the same 11 supported languages configured in Manager Area.
    
3.  After the supporter selects a language, the Template selector displays template names in that selected language.
    
4.  When the supporter selects a template, Support Area loads the Comment Text for:
    *   The selected template.
        
    *   The selected language.
        
5.  The loaded Comment Text is inserted into the Comment Text field and remains editable before the supporter submits the KYC action.
    

English fallback
----------------

1.  If the selected template does not have a completed translation for the selected language, Support Area must use the English version.
    
2.  The English fallback includes both:
    *   English Template Name in the Template dropdown.
        
    *   English Comment Text in the Comment Text field.