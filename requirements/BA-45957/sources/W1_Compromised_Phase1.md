# /Business Analysis/Manager Area/[MA] Users/[MA] Profile section/Compromised Account: Password Revocation (Phase 1)
url: https://dev.azure.com/valetax/74f77112-47f5-4b78-bd0c-c6dfb6d4dba5/_wiki/wikis/4858ec75-9734-4380-a514-41a701bb107d?pagePath=%2FBusiness%20Analysis%2FManager%20Area%2F%5BMA%5D%20Users%2F%5BMA%5D%20Profile%20section%2FCompromised%20Account%3A%20Password%20Revocation%20%28Phase%201%29
изменено: 2026-11-18T14:24:42+00:00
источник: снимок вики 3b9732bbcf (2026-11-21), последний sync 2026-11-22T09:54:32+00:00

Introduction
------------

**Mark as compromised** lets a manager immediately lock an attacker out of a client's account when the account may be compromised (someone else knows the client's password).

Without it, an attacker who knows the password can stay signed in, keep using API tokens and act on the account while Support works out what to do.

When a manager marks a client as compromised, the client's Personal Area password is revoked, all sessions and tokens are revoked, and the client receives an email asking them to set a new password. Until the client sets a new password, the old one doesn't work. Once they do, the account returns to normal automatically.



* * *

User Story
----------

**As a manager,
I want to mark a client's account as compromised,
so that anyone who knows the client's password is immediately locked out and the client can safely set a new password.**

* * *

High-level Acceptance Criteria
------------------------------

**Mark as compromised action**

1.  The client profile in Manager Area has a **Mark as compromised** button for users with the required permission.
2.  The action requires a confirmation and the manager's MFA code.
3.  While the client is marked, the button is disabled and the profile shows **Marked as compromised**.
4.  The client profile shows the latest marking in the **Compromised** section.

**Marking**

5.  Marking revokes the client's password, all sessions and tokens, and all old password reset links.
6.  The client receives an email with a link to the Reset Password page. No Member Area or push notification is sent.
7.  Trading accounts, trading platform passwords, open positions and the client's MFA settings are not affected.

**Client side**

8.  While marked, sign-in with the correct old password shows the **Password reset for security** screen instead of signing in. A wrong password shows the standard error.
9.  While marked, the client can't set the old password again on the Set Password page.
10. When the client sets a new password, the account returns to normal automatically.

* * *

**1. Mark as Compromised Action**
=============================

**Path:** Manager Area → client profile → **Mark as compromised**.

Button
------

1.  The client profile displays the **Mark as compromised** button.
2.  While the client is marked:
    *   the button is disabled;
    *   the profile displays the label `Marked as compromised`.
3.  When the client sets a new password, the label disappears and the button becomes available again.

Confirmation
------------

1.  Clicking **Mark as compromised** opens a confirmation pop-up:
    *   Text: `Mark this client as compromised? The client's password will be reset, all sessions will be signed out and the client will receive an email.`
    *   Buttons: **Confirm** / **Cancel**
2.  **Cancel** closes the pop-up without changes.
3.  **Confirm** opens the MFA step.

MFA
---
The manager enters their MFA code. The client is marked only after a valid MFA code is entered (section 3)..

Double execution
----------------

1.  Repeated clicks or simultaneous actions by several managers result in one marking and one email.
2.  The check is done on the server. The disabled button alone isn't enough, because several managers can have the profile open at the same time.

* * *

**2. Compromised Section**
======================

1.  The client profile displays the **Compromised** section:

| Field | Data displayed |
| --- | --- |
| **Status** | `Compromised` / `Resolved` |
| **Marked At** | Date and time of marking |
| **Marked By** | Manager who marked the client |
| **Password Updated At** | Date and time when the client set a new password; empty while Status = Compromised |

2.  The section is displayed only if the client has been marked at least once.
3.  The section shows the **latest marking only**. A new marking overwrites the previous values.
4.  On marking: Status = `Compromised`, Marked At and Marked By are filled in, Password Updated At is cleared.
5.  When the client sets a new password: Status = `Resolved`, Password Updated At is filled in.

* * *

**3. Marking Logic**
================

What happens on marking
-----------------------

1.  The current Personal Area password is marked as **revoked**. The old password hash is kept, not replaced with a random password, so the system can recognise the correct old password at sign-in (section 5).
2.  The following are revoked immediately:

| Item | Result |
| --- | --- |
| Web sessions | Signed out |
| Mobile app sessions | Signed out |
| Access and refresh tokens | Invalid |
| "Remember me" tokens | Invalid |
| API tokens | Invalid; not regenerated automatically, the client creates new ones after recovery |
| Real-time connections (WebSocket) | Closed |
| Password reset links issued before marking | Invalid |

3.  The client receives the compromised account email (section 4).


Order of steps
--------------

1.  The system first revokes the password, sessions and tokens, then sends the email.
2.  If sending the email fails, the marking stays in effect, the failure is logged and the email is retried using the existing email retry logic.

* * *

**4. Email**
========

1.  The email is sent to the client's registered email address using the template configured in Manager Area Notification Configuration
2.  Only the email is sent. No Member Area notification and no push notification.
3.  The email contains a **Reset password** button that opens the Member Area **Reset Password** page: [Reset Password page URL].
4.  The link doesn't contain a reset token. The client requests the reset link themselves on the Reset Password page.


* * *

5. Sign In While Marked
=======================

When it's shown
---------------

1.  The client is marked and enters the **correct old password** on the Member Area **Sign In** page, then clicks **Sign In**.
2.  The system doesn't sign the client in and replaces the sign-in form **on the same page** with the **Password reset for security** screen.
3.  It's not a pop-up and not a separate page. The page header (logo, language selector) stays.
4.  If the password is **incorrect**, the system displays the standard sign-in error, as today. The response (message, status code, timing) is the same as for any other wrong password, so it can't be used to find out that the account is marked.

Password reset for security screen
----------------------------------

| # | Element | Text / behaviour |
| --- | --- | --- |
| 1 | Icon | Shield |
| 2 | Title | `Password reset for security` |
| 3 | Text | `Unusual activity was detected on your account. Your Personal Area password has been reset and all sessions have been signed out.` |
| 4 | Info block | `Instructions were sent to` + masked email |
| 5 | Text | `Your trading accounts and open positions are not affected.` |
| 6 | Button **Reset password** | Opens the existing Reset Password page |
| 7 | Text + link | `No access to this email?` **Contact support** |
| 8 | Link **‹ Back to sign in** | Shows the empty sign-in form |

1.  A page refresh shows the sign-in form.
2.  **Masked email** format: first character of the name, `***`, `@`, first character of the domain, `***`, domain ending. Example: `a***@g***.com`. If Member Area already masks emails, the existing format is reused.
3.  The screen contains only the masked email. It never shows the full email, tokens or other account data.

Mobile app
----------

1.  For the correct old password, the sign-in API returns a separate response, so the mobile app can show the same screen.
2.  The API response contains only the masked email.
3.  The mobile app screen is a separate task.

* * *

**6. Reset Password and Set Password**
==================================

The client restores access through the existing pages:

| Page | Purpose | Change |
| --- | --- | --- |
| **Reset Password** | Client enters email and captcha and receives the reset email with a link | No change |
| **Set Password** | Opened from the reset email link; client sets a new password | New error for marked clients |

Set Password
------------

1.  While the client is marked, if they enter the revoked password and click **Set new Password**, the system:
    *   displays the error under the password field: `New password must be different from the previous one`;
    *   doesn't save the password.
2.  The old password passes all password rules, so the button is active; the error appears after the click.
3.  The check applies only to marked clients. For other clients, Set Password works as today.
4.  When the client sets a valid new password, the system:
    *   saves the new password;
    *   deletes the revoked password hash;
    *   sets Status = `Resolved` and Password Updated At in the Compromised section;
    *   makes the **Mark as compromised** button available again.
5.  After that, the old password gives the standard sign-in error.
6.  No additional MFA step is added. If the client has MFA enabled, it's required at sign-in as today.

* * *

7. Security Rules
=================

1.  The revoked password can't be used to authenticate in any flow: web, mobile app, API sign-in, or any action that re-checks the password.
2.  The revoked password hash is never returned by any API and is never written to logs.
3.  Passwords, password hashes, tokens and MFA codes are never written to logs.
4.  The permission check and the double-execution check are done on the server.
5.  The email link doesn't contain a reset token.

* * *

8. Business Flow
================

Main flow
---------

1.  Manager opens the client profile in Manager Area and clicks **Mark as compromised**.
2.  System shows the confirmation pop-up. Manager clicks **Confirm**.
3.  System requests the manager's MFA code. Manager enters it.
4.  System validates the code and:
    *   revokes the password, all sessions and tokens, and old reset links;
    *   sets Status = `Compromised`, Marked At, Marked By;
    *   disables the button and shows `Marked as compromised`;
    *   sends the email.
5.  Client is signed out everywhere and receives the email.
6.  Client opens the **Reset Password** page:
    *   via **Reset password** in the email; or
    *   via Sign In with the old password → **Password reset for security** screen → **Reset password**.
7.  Client enters email and captcha. System sends the standard reset email.
8.  Client opens the link and enters a new password on the **Set Password** page.
9.  System checks the password:
    *   equals the revoked password → shows the error, doesn't save;
    *   valid → saves it.
10. System deletes the revoked hash, sets Status = `Resolved` and Password Updated At, and makes the button available again.
11. Client signs in with the new password (with MFA, if enabled).

Alternative flows
-----------------

| Case | Flow |
| --- | --- |
| Manager clicks **Cancel** | Pop-up closes, nothing changes |
| Client signs in with the correct old password | Password reset for security screen → continues from step 6, or **Back to sign in** |
| Client enters a wrong password | Standard sign-in error |
| Email sending fails | Marking stays; email retried; client can still recover via Sign In → screen → Reset password |
| Client is marked again after Resolved | Main flow repeats; the Compromised section shows the new marking |


* * *

10. Edge Cases
==============

| # | Case | Expected behaviour |
| --- | --- | --- |
| 1 | Two managers mark the same client at the same time | One marking, one email |
| 2 | Manager opens a profile where the client is already marked | Button disabled; label `Marked as compromised` |
| 3 | Client requested a reset link before marking | Link invalid after marking |
| 4 | Client's browser autofills the old password | Password reset for security screen is shown |
| 5 | Client requested the reset link but tries the old password before setting a new one | Password reset for security screen is shown |
| 6 | Client sets a new password, then enters the old one | Standard sign-in error |
| 7 | Client enters the old password on Set Password | Error; password not saved |
| 8 | Attacker had enabled or changed MFA on the account | Client can't pass MFA after reset; Support resets MFA |
| 9 | Email sending fails | Marking stays; email retried; failure logged |
| 10 | Client had "Remember me" on | Token revoked; client signed out |
| 11 | Client used API tokens | Tokens revoked; client creates new ones after recovery |
| 12 | Client marked again after Resolved | New marking overwrites the Compromised section |
| 13 | Attacker also has access to the client's email, or changed it before marking | Not protected in Phase 1; covered by the identity check in #45956 |

* * *
