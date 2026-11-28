# Azure DevOps work items — Compromised accounts Phase 1 (read via MCP, read-only, 2026-11-27)

Root: https://dev.azure.com/valetax/Valetax/_workitems/edit/45957
Children: https://dev.azure.com/valetax/Valetax/_workitems/edit/46000 , https://dev.azure.com/valetax/Valetax/_workitems/edit/46075 , https://dev.azure.com/valetax/Valetax/_workitems/edit/46078
Related: https://dev.azure.com/valetax/Valetax/_workitems/edit/45956
Wiki: https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/3139/Compromised-Account-Password-Revocation-(Phase-1)

---

## BA task #45957 — Compromised accounts: flag client and force password reset (P1)
State: Done · Area: BA Team · Iteration: Kanban 2026-11 · Rev 13

Description:
Related task #45956

Add a "Mark as compromised" action to the client profile in the back office. When a manager uses it:
1. The client's Personal Area password is reset.
2. All active sessions and tokens are revoked, so the client is signed out everywhere.
3. The client receives an email saying their password was reset for security reasons and asking them to set a new one via Forgot password.

The manager must enter a comment. The action, the manager and the time are saved in the client's history.

Out of scope for this task: blocking deposits and withdrawals, identity check, bulk upload, the compromised accounts section. These are covered in the full spec (attached).

Acceptance criteria:
- After flagging, the client cannot sign in with the old password.
- All existing sessions and API tokens stop working immediately.
- The email is sent to the client's registered address and contains no links.
- The client can set a new password via Forgot password and sign in as usual.

---

## User Story #46000 — [MA] Client profile: Compromised button (password revocation and sign-out)
State: In Testing · Area: Product Hub · Tags: 03.12.2026; BE; FE; Refined · Parent: #45957

Description:
Add a Compromised toggle to the client profile in Manager Area. When a manager switches it ON, the client's Personal Area password is revoked, all sessions and tokens are signed out, and the client receives an email asking them to set a new password via Forgot password. The toggle switches OFF automatically once the client sets a new password.

Acceptance Criteria:

Manager Area: Button
1. The client profile in Manager Area displays the Mark as compromised button for users
2. When the manager clicks the button, the system displays a confirmation pop-up with the title "Mark as compromised", the text "Mark this client as compromised? The client's password will be reset, all sessions will be signed out and the client will receive an email." and Confirm / Cancel buttons. On Cancel, nothing changes.
3. On Confirm, the manager enters their MFA code. The client is marked only after a valid MFA code is entered.
4. While the client is marked, the Mark as compromised button is disabled. When the client sets a new password, the button becomes available again. Repeated clicks or simultaneous actions by several managers result in one marking and one email.
5. While the client is marked, the Force Password Change button is disabled. When the client sets a new password, the button becomes available again.

Manager Area: Compromised section
6. The client profile displays the Compromised section with: Status (Compromised / Resolved), Marked At, Marked By, Password Updated At. The section is displayed only if the client has been marked at least once.
7. The section shows the latest marking only. When the client sets a new password, Status changes to Resolved and Password Updated At is filled in.

Marking
8. After the MFA code is confirmed, the system marks the current Personal Area password as revoked. The old hash is kept, not replaced.
9. The system immediately revokes all client sessions and tokens, including "Remember me" tokens (web, mobile app, API tokens), and closes open real-time connections (WebSocket). API tokens are not regenerated automatically. Trading accounts, trading platform passwords and open positions are not affected.
10. All previously issued password reset links become invalid.
11. The system sends the client an email to the registered email address using the configured template. The email contains a Reset password button linking to the existing Member Area Reset Password page: [Reset Password page URL]. The link does not contain a reset token. No Member Area notification or push notification is sent.(only configure for email))
12. The system first revokes the password, sessions and tokens, then sends the email. If sending fails, the marking stays in effect, and the email is retried using the existing email retry logic, with the failure logged.

Sign In while marked
13. When the client enters the correct revoked password on Member Area Sign In, the system does not sign them in and replaces the sign-in form on the same page with the new Password reset for security screen: masked email, Reset password, Contact support, Back to sign in. The screen is shown right after the password check, before the MFA step; MFA is not requested in this case, and the client's MFA settings are not changed. Back to sign in or a page refresh shows the sign-in form.
14. For this case, the sign-in API returns a separate response, so the mobile app can show the same screen. The screen and the API response contain only the masked email, never the full email or tokens.
15. When the client enters an incorrect password, the system displays the existing sign-in error.

Recovery (existing Forgot password functionality)
16. The Reset password button on the Password reset for security screen and in the email reuses the existing Forgot password functionality: it works the same as the "Forgot password?" link on Sign In and opens the existing Reset Password page with the Email field and captcha. No new page or logic is created for this.
17. On the Reset Password page, the client enters their email and captcha and clicks Reset Password; the system sends the standard reset email with a link to the existing Set Password page. The Reset Password page, the reset email and the Set Password page are not changed, except for AC 18.
18. On the Set Password page, if a marked client enters the revoked password and clicks Set new Password, the system displays "New password must be different from the previous one" under the password field and does not save it. This check applies only while the client is marked.
19. When the client sets a valid new password on the Set Password page, the account returns to normal, the revoked password hash is deleted, and the old password then gives the existing sign-in error.
20. No additional MFA step is added to recovery. If the client has MFA enabled, it is required at sign-in as today.

Security
21. The revoked password cannot be used to authenticate in any flow: web, mobile app, API sign-in, or any action that re-checks the password.
22. Marking does not change the client's MFA settings. Any MFA reset is handled by Support through the existing flow.

---

## User Story #46075 — [MA] : Mobile app: Password reset for security screen (compromised account)
State: In Testing · Area: Product Hub · Tags: 03.12.2026; Mobile · Parent: #45957

Description (Short Description):
When a client is marked as compromised, they're signed out of the app. If they sign in with the old password, the app shows the Password reset for security screen instead, the same as on web, and leads them to the app's existing Reset Password and Set Password screens.

Flow
1. The client is signed out and sees the existing Sign In screen.
2. The client enters the old password and sees the new Password reset for security screen.
3. The client taps Reset password and sees the existing Reset Password screen, the same screen that opens from "Forgot password?" on Sign In.
4. The client enters their email and receives the existing standard reset email.
5. The client opens the link from the email and sees the existing Set Password screen in the app.
6. The client sets a new password and returns to the existing Sign In screen (existing success behaviour).
7. The client signs in with the new password.

Alternative start: the client taps Reset password in the compromise email on their phone, and the existing Reset Password screen opens in the app (step 3).

Acceptance Criteria

Sign-out
1. When the client is marked as compromised in Manager Area, the app session ends; if the app is open, it shows the existing Sign In screen using the existing expired-session behaviour.

Password reset for security screen (new)
2. When the client enters the correct old password on Sign In, the app doesn't sign them in and opens the new Password reset for security screen with the same texts as on web. The screen is shown right after the password check, before the MFA step; MFA is not requested in this case, and the client's MFA settings are not changed.
3. The screen shows only the masked email from the API response.
4. Reset password reuses the existing Forgot password functionality: it works the same as "Forgot password?" on Sign In and opens the app's existing Reset Password screen.
5. Contact support opens the app's existing support entry point.
6. Back to sign in, the system back button or gesture, and reopening the app open the empty Sign In screen.
7. When the client enters an incorrect password, the app shows the existing sign-in error.

Reset Password and Set Password (existing Forgot password functionality)
8. On the existing Reset Password screen, the client enters their email and receives the standard reset email; the screen and the email are not changed.
9. The link in the reset email opens the app's existing Set Password screen; the screen and its password rules are not changed, except for AC 10.
10. On Set Password, if the client enters the old password and taps Set new Password, the app shows "New password must be different from the previous one" under the field and doesn't save the password.
11. After a valid new password is saved, the app opens the Sign In screen (existing behaviour), and the client signs in with the new password, with MFA if enabled.
12. When the client taps Reset password in the compromise email on a phone with the app installed, the link opens the app's existing Reset Password screen; without the app, it opens the existing web Reset Password page.

---

## BA task #45956 (related) — Compromised accounts: automatic blocking and self-service access recovery
State: In Progress · Area: BA Team

Description:
Replace the manual process for handling compromised accounts. The risk team flags a client in the back office, either individually or via file upload. The system immediately revokes the Personal Area password and all sessions, blocks financial operations and sends a security email. The client restores access on their own via Forgot password and an identity check. Restrictions are then lifted automatically or after risk team approval. Full flow, open questions and mockups are attached.
Attachment: New flow - risk clients.docx (SharePoint) — Phase 2 scope.

---

## Child #46078 — NOT RETRIEVED
`wit_work_item get 46078` returned null (item is in another Azure DevOps project, GUID 3d5a28d4-fe7a-47f1-bd8b-3b72252aa7fc).
