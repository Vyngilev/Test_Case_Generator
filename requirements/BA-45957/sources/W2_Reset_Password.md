# /Business Analysis/Member Area/User Profile/Reset Password
url: https://dev.azure.com/valetax/74f77112-47f5-4b78-bd0c-c6dfb6d4dba5/_wiki/wikis/4858ec75-9734-4380-a514-41a701bb107d?pagePath=%2FBusiness%20Analysis%2FMember%20Area%2FUser%20Profile%2FReset%20Password
изменено: 2026-11-13T08:36:40+00:00
источник: снимок вики 3b9732bbcf (2026-11-21), последний sync 2026-11-22T09:54:32+00:00

As a user, I want to be able to reset my password, so that I can recover access to my Valetaxx account.

**Design**: 
- **Web**: https://www.figma.com/design/SdRWw1FxCDihD28pjHLXH5/Valetax-Design-?node-id=321-5239&t=bLrMEN0NPmgkbckR-4
- **App**: https://www.figma.com/design/xcQ2OtMcNqukqhrgNRJDHF/Valetax-App-?node-id=21845-18565&p=f&t=SB5LqcHDcBNSuGtT-0

**Path**: /guest/forgot-password

# Acceptance criteria
1. System should allow the user to request Reset Password.
1. _Forgot Password_ option is available from the login page.
1. When the user initiates _Forgot Password_ option, system should provide the form for entering user's email.
1. When the user enters the email and confirms password reset, the system should validate that the user with such email exists.
1. When the user enters valid email and confirms password reset, the system should:
-- send email with _Password Change URL_,
-- shows _Resend_ email option.
1. _Resend_ email option:
-- Option should be available 20 seconds after sending the previous email.
-- While this option is unavailable, the system should display a timer for 20 seconds that is updated online.
1. Expiration rules for _Change Password URL_:
-- URL should active for 24 hours from the time it was requested.
-- number of requests should be not more than 10 per email per day and 10 per IP address per day.
-- URL should be not available, if it was used to change the password.
1. When the user optns invalid (expired link), system should show _Send the link again_ option.
1. When the user initiates _Send the link again_ option, system should open Reset password form.

## Change password URL
1. When the user opens _Password Change URL_, system should open change password form.
1. To set new password, user should provide:
-- _Password_ - input field, required.
1. When the user enters a new password, system should check that the password:
-- consists of 12 to 25 characters,
-- contains at least one uppercase and one lowercase English letter (A–Z, a–z),
-- contains at least one number (0–9),
-- contains at least one special character from the supported list.
1. Supported special characters: ! @ # $ % ^ & * ( ) .
1. The password may contain only English letters, numbers and supported special characters. Spaces, non-English letters and emoji are not allowed.
1. The password is case-sensitive. The entered value is not trimmed or truncated: when it is longer than 25 characters, the length requirement is shown as not met.
1. The password is validated on the frontend and on the backend.
1. The requirements list is shown under the _Password_ field:
-- Use from 12 to 25 characters,
-- Use both uppercase and lowercase English letters,
-- Use at least one number,
-- Use at least one special character (! @ # $ % etc.).
1. Each requirement is validated in real time while the user types: a met requirement is shown in green, an unmet one in red.
1. When the password contains a non-English letter, the requirement Use both uppercase and lowercase English letters is shown as not met.
1. When the password contains a space, an emoji or a special character outside the supported list, the requirement Use at least one special character is shown as not met.
1. **Password complexity** logic:
-- the bar consists of 4 parts (lines), one per requirement, grayed out by default,
-- each met requirement colors one more line red,
-- when all requirements are met, all lines are colored green.
1. System should check that the new password differs from the user's current password. The comparison is case-sensitive.
1. When the user confirmed new Password, system should:
-- Redirecte the user to Main Dashboard in 5 secs.
-- show a timer for 5 seconds that is updated online.
-- show link to the Main Dashboard.
1. System should update the last password set date. The password expiration date is recalculated according to the applicable policy (see [Password Policy](https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/2516/-MA-Password-Policy)).

### FLOW
1. User initiates _Forgot Password_ option.
1. System provides Reset Password form.
1. User fills in email and confirms.
1. System validates that the user with entered email exists.
-- sends _Password change request_ email,
-- shows message: _Please follow the instruction we sent you on your email <email>_
-- shows _Resend_ option.
1. User clicks link from _Password change request_ email.
1. System opens Reset Password form.
1. User fills in Password and cinfirms.
1. System validates provided Password and:
-- saves new Password for the user.
-- redirectes the user to Main Dashboard in 5 secs

### Errors

|Validation|Message|
|--|--|
|Empty Password field|_The field is required_|
|Not existing email|_A user with this email address was not found_|
|Not valid email format|_Invalid email_|
|Password does not meet the password requirements|_Invalid password_|
|New password is equal to the current password|_New password cannot be the same as your current password._|


