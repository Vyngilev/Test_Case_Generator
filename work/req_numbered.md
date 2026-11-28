# Source: requirements/BA-45957/BA-45957_consolidated.md
# Ссылайся на строки как "BA-45957_consolidated.md#L012-L015".

L001: # BA task #45957 «Compromised accounts: flag client and force password reset (P1)» — консолидированные требования
L002: 
L003: Источники: Azure DevOps (MCP, read-only, 2026-11-27) — BA task #45957, US #46000, US #46075, BA task #45956 (копия: `BA-45957_azure.md`); Wiki «Compromised Account: Password Revocation (Phase 1)» (изменено 2026-11-18, копия `sources/W1_Compromised_Phase1.md`); Wiki «Reset Password» (изменено 2026-11-13, `sources/W2_Reset_Password.md`); макеты 1–15 из чата (`sources/M1_Mockups.md`, `mockups/*.png`).
L004: Недоступно: #46078 (другой проект Azure DevOps) — решение QA Engineer 2026-11-27: на AC не влияет (blocks NONE).
L005: Текст AC приведён дословно. Wiki и макеты не заменяют AC стори; расхождения — в разделе «Конфликты».
L006: 
L007: ## ОБЛАСТЬ ГЕНЕРАЦИИ (решение QA Engineer в чате 2026-11-27: «46000 + 1 Mobile-кейс»)
L008: 
L009: - G1. US-46000 — все AC 1–22 (Manager Area, бэкенд, Member Area web). Основной источник для кейсов.
L010: - G2. US-46075 — **один** мобильный кейс только на уникальные AC 1 (выход из открытого приложения по логике истёкшей сессии), AC 6 (Back to sign in / системная кнопка или жест «назад» / повторное открытие приложения → пустой Sign In), AC 12 (Reset password из письма на телефоне: с приложением → экран приложения, без приложения → веб-страница).
L011: - Остальные AC US-46075 (2, 3, 4, 5, 7, 8, 9, 10, 11) **не генерировать**: повторяют сценарии US-46000 на Mobile (дизайн идентичен, со слов QA Engineer). В `ac.json.uncovered` с причиной «Покрыто веб-кейсами US-46000; повторить на Mobile — решение QA Engineer 2026-11-27».
L012: - BA task #45957 — постановка BA (State Done), заменена детализацией US-46000. Её AC 1, 2, 4 покрываются кейсами US-46000; AC 3 и требование о комментарии — конфликты C1, C2 (в uncovered, без кейсов).
L013: - #45956 — Phase 2 (блокировка финансовых операций, проверка личности, массовая пометка, раздел Compromised accounts) — OUT_OF_SCOPE.
L014: 
L015: ## Правила для конфликтных мест
L016: - В ожидаемых результатах использовать формулировки US-46000 / US-46075. Не утверждать то, что спорно (см. C1–C10): проверять нейтрально и добавлять `open_questions`.
L017: - Тексты UI брать дословно из AC / Wiki W1 / макетов M1; при расхождении — open_questions.
L018: 
L019: ---
L020: 
L021: ## BA task #45957 — Compromised accounts: flag client and force password reset (P1)
L022: 
L023: Description:
L024: Add a "Mark as compromised" action to the client profile in the back office. When a manager uses it:
L025: 1. The client's Personal Area password is reset.
L026: 2. All active sessions and tokens are revoked, so the client is signed out everywhere.
L027: 3. The client receives an email saying their password was reset for security reasons and asking them to set a new one via Forgot password.
L028: 
L029: The manager must enter a comment. The action, the manager and the time are saved in the client's history.
L030: 
L031: Out of scope for this task: blocking deposits and withdrawals, identity check, bulk upload, the compromised accounts section. These are covered in the full spec (attached).
L032: 
L033: Acceptance criteria (BA-45957):
L034: - BA-45957 AC-1. After flagging, the client cannot sign in with the old password.
L035: - BA-45957 AC-2. All existing sessions and API tokens stop working immediately.
L036: - BA-45957 AC-3. The email is sent to the client's registered address and contains no links.
L037: - BA-45957 AC-4. The client can set a new password via Forgot password and sign in as usual.
L038: 
L039: ---
L040: 
L041: ## US-46000 — [MA] Client profile: Compromised button (password revocation and sign-out)
L042: 
L043: Description:
L044: Add a Compromised toggle to the client profile in Manager Area. When a manager switches it ON, the client's Personal Area password is revoked, all sessions and tokens are signed out, and the client receives an email asking them to set a new password via Forgot password. The toggle switches OFF automatically once the client sets a new password.
L045: 
L046: Manager Area: Button
L047: - US-46000 AC-1. The client profile in Manager Area displays the Mark as compromised button for users
L048: - US-46000 AC-2. When the manager clicks the button, the system displays a confirmation pop-up with the title "Mark as compromised", the text "Mark this client as compromised? The client's password will be reset, all sessions will be signed out and the client will receive an email." and Confirm / Cancel buttons. On Cancel, nothing changes.
L049: - US-46000 AC-3. On Confirm, the manager enters their MFA code. The client is marked only after a valid MFA code is entered.
L050: - US-46000 AC-4. While the client is marked, the Mark as compromised button is disabled. When the client sets a new password, the button becomes available again. Repeated clicks or simultaneous actions by several managers result in one marking and one email.
L051: - US-46000 AC-5. While the client is marked, the Force Password Change button is disabled. When the client sets a new password, the button becomes available again.
L052: 
L053: Manager Area: Compromised section
L054: - US-46000 AC-6. The client profile displays the Compromised section with: Status (Compromised / Resolved), Marked At, Marked By, Password Updated At. The section is displayed only if the client has been marked at least once.
L055: - US-46000 AC-7. The section shows the latest marking only. When the client sets a new password, Status changes to Resolved and Password Updated At is filled in.
L056: 
L057: Marking
L058: - US-46000 AC-8. After the MFA code is confirmed, the system marks the current Personal Area password as revoked. The old hash is kept, not replaced.
L059: - US-46000 AC-9. The system immediately revokes all client sessions and tokens, including "Remember me" tokens (web, mobile app, API tokens), and closes open real-time connections (WebSocket). API tokens are not regenerated automatically. Trading accounts, trading platform passwords and open positions are not affected.
L060: - US-46000 AC-10. All previously issued password reset links become invalid.
L061: - US-46000 AC-11. The system sends the client an email to the registered email address using the configured template. The email contains a Reset password button linking to the existing Member Area Reset Password page: [Reset Password page URL]. The link does not contain a reset token. No Member Area notification or push notification is sent.(only configure for email))
L062: - US-46000 AC-12. The system first revokes the password, sessions and tokens, then sends the email. If sending fails, the marking stays in effect, and the email is retried using the existing email retry logic, with the failure logged.
L063: 
L064: Sign In while marked
L065: - US-46000 AC-13. When the client enters the correct revoked password on Member Area Sign In, the system does not sign them in and replaces the sign-in form on the same page with the new Password reset for security screen: masked email, Reset password, Contact support, Back to sign in. The screen is shown right after the password check, before the MFA step; MFA is not requested in this case, and the client's MFA settings are not changed. Back to sign in or a page refresh shows the sign-in form.
L066: - US-46000 AC-14. For this case, the sign-in API returns a separate response, so the mobile app can show the same screen. The screen and the API response contain only the masked email, never the full email or tokens.
L067: - US-46000 AC-15. When the client enters an incorrect password, the system displays the existing sign-in error.
L068: 
L069: Recovery (existing Forgot password functionality)
L070: - US-46000 AC-16. The Reset password button on the Password reset for security screen and in the email reuses the existing Forgot password functionality: it works the same as the "Forgot password?" link on Sign In and opens the existing Reset Password page with the Email field and captcha. No new page or logic is created for this.
L071: - US-46000 AC-17. On the Reset Password page, the client enters their email and captcha and clicks Reset Password; the system sends the standard reset email with a link to the existing Set Password page. The Reset Password page, the reset email and the Set Password page are not changed, except for AC 18.
L072: - US-46000 AC-18. On the Set Password page, if a marked client enters the revoked password and clicks Set new Password, the system displays "New password must be different from the previous one" under the password field and does not save it. This check applies only while the client is marked.
L073: - US-46000 AC-19. When the client sets a valid new password on the Set Password page, the account returns to normal, the revoked password hash is deleted, and the old password then gives the existing sign-in error.
L074: - US-46000 AC-20. No additional MFA step is added to recovery. If the client has MFA enabled, it is required at sign-in as today.
L075: 
L076: Security
L077: - US-46000 AC-21. The revoked password cannot be used to authenticate in any flow: web, mobile app, API sign-in, or any action that re-checks the password.
L078: - US-46000 AC-22. Marking does not change the client's MFA settings. Any MFA reset is handled by Support through the existing flow.
L079: 
L080: ---
L081: 
L082: ## US-46075 — [MA] : Mobile app: Password reset for security screen (compromised account)
L083: 
L084: Description: When a client is marked as compromised, they're signed out of the app. If they sign in with the old password, the app shows the Password reset for security screen instead, the same as on web, and leads them to the app's existing Reset Password and Set Password screens.
L085: 
L086: Alternative start: the client taps Reset password in the compromise email on their phone, and the existing Reset Password screen opens in the app (step 3).
L087: 
L088: - US-46075 AC-1. When the client is marked as compromised in Manager Area, the app session ends; if the app is open, it shows the existing Sign In screen using the existing expired-session behaviour.
L089: - US-46075 AC-2. When the client enters the correct old password on Sign In, the app doesn't sign them in and opens the new Password reset for security screen with the same texts as on web. The screen is shown right after the password check, before the MFA step; MFA is not requested in this case, and the client's MFA settings are not changed.
L090: - US-46075 AC-3. The screen shows only the masked email from the API response.
L091: - US-46075 AC-4. Reset password reuses the existing Forgot password functionality: it works the same as "Forgot password?" on Sign In and opens the app's existing Reset Password screen.
L092: - US-46075 AC-5. Contact support opens the app's existing support entry point.
L093: - US-46075 AC-6. Back to sign in, the system back button or gesture, and reopening the app open the empty Sign In screen.
L094: - US-46075 AC-7. When the client enters an incorrect password, the app shows the existing sign-in error.
L095: - US-46075 AC-8. On the existing Reset Password screen, the client enters their email and receives the standard reset email; the screen and the email are not changed.
L096: - US-46075 AC-9. The link in the reset email opens the app's existing Set Password screen; the screen and its password rules are not changed, except for AC 10.
L097: - US-46075 AC-10. On Set Password, if the client enters the old password and taps Set new Password, the app shows "New password must be different from the previous one" under the field and doesn't save the password.
L098: - US-46075 AC-11. After a valid new password is saved, the app opens the Sign In screen (existing behaviour), and the client signs in with the new password, with MFA if enabled.
L099: - US-46075 AC-12. When the client taps Reset password in the compromise email on a phone with the app installed, the link opens the app's existing Reset Password screen; without the app, it opens the existing web Reset Password page.
L100: 
L101: ---
L102: 
L103: ## Wiki W1 — уточняющие фрагменты (дословно, «Compromised Account: Password Revocation (Phase 1)», 2026-11-18)
L104: 
L105: W1-1 (§1 Button). While the client is marked: the button is disabled; the profile displays the label `Marked as compromised`. When the client sets a new password, the label disappears and the button becomes available again.
L106: W1-2 (§1 Double execution). The check is done on the server. The disabled button alone isn't enough, because several managers can have the profile open at the same time.
L107: W1-3 (§2 Compromised Section). On marking: Status = `Compromised`, Marked At and Marked By are filled in, Password Updated At is cleared. A new marking overwrites the previous values. Password Updated At — empty while Status = Compromised.
L108: W1-4 (§3 table). Web sessions — Signed out; Mobile app sessions — Signed out; Access and refresh tokens — Invalid; "Remember me" tokens — Invalid; API tokens — Invalid; not regenerated automatically, the client creates new ones after recovery; Real-time connections (WebSocket) — Closed; Password reset links issued before marking — Invalid.
L109: W1-5 (§5 Sign In While Marked). It's not a pop-up and not a separate page. The page header (logo, language selector) stays. If the password is incorrect, the system displays the standard sign-in error, as today. The response (message, status code, timing) is the same as for any other wrong password, so it can't be used to find out that the account is marked.
L110: W1-6 (§5 screen table). 1 Icon — Shield; 2 Title — `Password reset for security`; 3 Text — `Unusual activity was detected on your account. Your Personal Area password has been reset and all sessions have been signed out.`; 4 Info block — `Instructions were sent to` + masked email; 5 Text — `Your trading accounts and open positions are not affected.`; 6 Button Reset password — Opens the existing Reset Password page; 7 Text + link — `No access to this email?` Contact support; 8 Link ‹ Back to sign in — Shows the empty sign-in form.
L111: W1-7 (§5). A page refresh shows the sign-in form. Masked email format: first character of the name, `***`, `@`, first character of the domain, `***`, domain ending. Example: `a***@g***.com`. The screen contains only the masked email. It never shows the full email, tokens or other account data.
L112: W1-8 (§6). The old password passes all password rules, so the button is active; the error appears after the click. The check applies only to marked clients. For other clients, Set Password works as today.
L113: W1-9 (§7). The revoked password hash is never returned by any API and is never written to logs. Passwords, password hashes, tokens and MFA codes are never written to logs. The permission check and the double-execution check are done on the server.
L114: W1-10 (§10 Edge cases). 4 Client's browser autofills the old password — Password reset for security screen is shown. 5 Client requested the reset link but tries the old password before setting a new one — Password reset for security screen is shown. 8 Attacker had enabled or changed MFA on the account — Client can't pass MFA after reset; Support resets MFA. 12 Client marked again after Resolved — New marking overwrites the Compromised section. 13 Attacker also has access to the client's email, or changed it before marking — Not protected in Phase 1; covered by the identity check in #45956.
L115: 
L116: ## Wiki W2 — существующий Reset Password (дословно, фрагменты, 2026-11-13)
L117: 
L118: W2-1. _Resend_ email option: Option should be available 20 seconds after sending the previous email. While this option is unavailable, the system should display a timer for 20 seconds that is updated online.
L119: W2-2. URL should active for 24 hours from the time it was requested. number of requests should be not more than 10 per email per day and 10 per IP address per day. URL should be not available, if it was used to change the password.
L120: W2-3. When the user optns invalid (expired link), system should show _Send the link again_ option. When the user initiates _Send the link again_ option, system should open Reset password form.
L121: W2-4. Password rules: consists of 12 to 25 characters, contains at least one uppercase and one lowercase English letter (A–Z, a–z), contains at least one number (0–9), contains at least one special character from the supported list. Supported special characters: ! @ # $ % ^ & * ( ) .
L122: W2-5. When the user confirmed new Password, system should: Redirecte the user to Main Dashboard in 5 secs. show a timer for 5 seconds that is updated online. show link to the Main Dashboard.
L123: 
L124: ## Макеты M1 (ключевое, см. `sources/M1_Mockups.md`)
L125: - M1-2: при Status Compromised кнопки FORCE PASSWORD CHANGE и Mark as compromised серые; SET PASSWORD и SIGN AS активны; блок назван «Compromised Info»; метки «Marked as compromised» нет.
L126: - M1-6: экран Password reset for security; ссылка внизу — «Sign In».
L127: - M1-13: ошибка «New password must be different from the previous one», все 4 требования к паролю выполнены (зелёные), кнопка Set new Password.
L128: - M1-14: «Password changed», «Your password has been changed successfully», кнопка «Sign In (00:10)».
L129: - M1-15: «Invalid reset password link», кнопка «Send the link again» → аннотация «Redirect to Login».
L130: 
L131: ---
L132: 
L133: ## Конфликты и открытые вопросы (не выдумывать ожидаемый результат)
L134: 
L135: - C1. Ссылка в письме: BA-45957 AC-3 «contains no links» vs US-46000 AC-11 / Wiki §4 «Reset password button… link does not contain a reset token». Кейсы следуют US-46000 AC-11; BA-45957 AC-3 → uncovered (CONFLICT C1).
L136: - C2. Комментарий менеджера и запись в историю клиента (BA-45957 Description) отсутствуют в US-46000 и Wiki (вместо этого MFA). Без кейса; open question.
L137: - C3. Toggle (Description US-46000) vs кнопка Mark as compromised (AC US-46000, Wiki, макет). Кейсы — по AC (кнопка).
L138: - C4. Метка `Marked as compromised` (Wiki W1-1) отсутствует в US-46000 и на макете M1-2. Не включать в ожидаемый результат как обязательную; open question. Название секции: «Compromised» (AC-6) vs «Compromised Info» (макет).
L139: - C5. Ссылка на экране: «Back to sign in» (AC-13, W1-6 «‹ Back to sign in») vs «Sign In» (макет M1-6). Указывать как «Back to sign in» с open question о подписи.
L140: - C6. После успешного Set Password на web: W2-5 (Main Dashboard через 5 с) vs M1-14 (Password changed + Sign In 00:10). US-46000 не определяет → проверять нейтрально («отображается существующее подтверждение успешной смены пароля»), open question.
L141: - C7. «Send the link again» на Invalid reset password link: W2-3 (форма Reset password) vs M1-15 («Redirect to Login») — open question; в кейсе проверять только, что старая ссылка невалидна.
L142: - C8. Существующая ошибка «New password cannot be the same as your current password.» (Wiki Reset Password Errors) vs новая «New password must be different from the previous one» — какая ошибка у непомеченного клиента при вводе текущего пароля — open question.
L143: - C9. SET PASSWORD и SIGN AS в Manager Area при Status Compromised — поведение не определено; open question, без кейса.
L144: - C10. Permission для Mark as compromised — название не определено (AC-1 обрывается: «for users»). Кейс на отсутствие права — не генерировать до ответа; open question. AC-1 покрывается позитивной проверкой наличия кнопки у менеджера с доступом.
L145: - C11. AC-12 (ретрай письма) и W1-9 (логи, хеши) — проверяемы только с DEV/доступом к логам; если кейс создаётся, явно указать необходимость DEV/логов в предусловиях.
