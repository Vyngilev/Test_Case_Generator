# Translation semantic review (RU → EN), 20 cases

Date: 2026-12-02. Source: work/translate_in.json. Translation: work/translate_out.json.

## Verdict: PASS

Checked all 20 cases field by field (title, description, preconditions, postconditions, every step's action, data and expected result).

- Step count and order match in every case. Test data values (emails, passwords, names, paths, `3`, `mfa`) are unchanged.
- Negations kept: «неактивна», «нет», «без диалога подтверждения», «не появился», «не сменилась», «не происходит», «отсутствует», «не создан», «не принимается».
- Numbers and limits kept: 10 rows per page, 33 characters / 32 digits, 403 / 200, DESC / descending sorting.
- UI labels, toasts, dialog texts and error messages are verbatim (only «» changed to "").
- Titles match the RU titles. Case 4 «управлять permission status группы» became "manage a group's permission status". This is faithful, because the RU title itself says "permission status".

## Fixes applied
None needed. work/translate_out.json was not modified.

## Intentional source corrections (confirmed acceptable)
- Case 16: «ДД.ММ.ГГГ» → "DD.MM.YYYY" (typo fix).
- Case 15: doubled «под под» dropped.
- Case 6: the RU typo «Ест» was rendered correctly as "There are".

## Remaining doubts (non-blocking, wording only)
- Cases 18 S6 and 19 S4: «Текст выделяется и копируется» became "The text can be selected and copied". The modality changed slightly from "is" to "can be", but the check stays the same. Left as is.
- Case 10 S4: «Ошибка, авторизация не произошла» became "Error, sign-in did not happen". This is faithful but terse, as is the RU source.
