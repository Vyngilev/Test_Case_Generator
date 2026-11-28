# M1 — Макеты (переданы QA Engineer в чате 2026-11-27), файлы: requirements/BA-45957/mockups/1.png … 15.png

QA Engineer: «на мобильной версии абсолютно такой же флоу по дизайну».
Примерные email/телефоны на макетах — тестовые данные макета, в копию не перенесены (заменены на <email>, <phone>).
Ниже — расшифровка текстов и состояний, видимых на макетах (без интерпретации).

## 1.png — Manager Area, профиль клиента, вкладка PROFILE, клиент Resolved (wireframe)
- Вкладки: PROFILE, KYC, Additional KYC, ACCOUNTS, TICKETS, PARTNERSHIP, WALLETS, SETTINGS, CONTESTS.
- Блок Security: кнопки SET PASSWORD, SIGN AS, FORCE PASSWORD CHANGE, Mark as compromised — все активны.
- MFA Required: toggle (вкл); MFA enabled: N; Password last changed: 03 Apr 2026, 09:15; Password expires at: 03 Oct 2026.
- Блок «Compromised Info»: Status : Resolved; Marked By : <manager email>; Marked At: 2026-09-11 14:08; Password Updated At : 2026-09-11 18:08.

## 2.png — Manager Area, профиль клиента, клиент Compromised (wireframe)
- Кнопки SET PASSWORD и SIGN AS активны; FORCE PASSWORD CHANGE и Mark as compromised — серые (недоступны).
- Блок «Compromised Info»: Status : Compomised [так на макете]; Marked By : <manager email>; Marked At: 2026-09-11 14:08; Password Updated At : (пусто).
- Ниже блок Contacts (Email, Phone, Save) — без изменений.
- Метки «Marked as compromised» на макете нет.

## 3.png — Pop-up подтверждения
- Заголовок: Mark as compromised
- Текст: «Mark this client as compromised? The client's password will be reset, all sessions will be signed out and the client will receive an email.»
- Кнопки: Confirm, Cancel.

## 4.png — Member Area, Sign In (существующий)
- Поля Email, Password, чекбокс Remember me, ссылка Forgot password?, капча «Please enter this number» + поле Number, кнопка Sign In, «Not registered yet? Create account».

## 5.png — Member Area, Sign In → pop-up MFA (существующий)
- «Additional Verification Required», «Please enter the 6-digit code from your authenticator app», 6 ячеек, ссылка Use Recovery Code.

## 6.png — «Password Reset for Security / Desktop» (новый экран, вместо формы входа на той же странице)
- Шапка: логотип Valetax, переключатель языка English.
- Иконка щита; заголовок «Password reset for security».
- Текст: «Unusual activity was detected on your account. Your Personal Area password has been reset and all sessions have been signed out.»
- Инфо-блок с иконкой конверта: «Instructions were sent to» + «a***@g***.com».
- Текст: «Your trading accounts and open positions are not affected.»
- «No access to this email? Contact support» (Contact support — ссылка).
- Кнопка «Reset password».
- Ссылка «Sign In» (на макете — «Sign In», не «‹ Back to sign in»).
- Стикер (Petya): «Этот экран появляется только в случае, когда аккаунт Compromised».

## 7.png — «Reset Password / Empty / Desktop» (существующий)
- Заголовок «Reset Password»; текст «Please enter the email that you used during registration. We will send instructions for resetting your password to this email address.»
- Поле Email (placeholder Enter email); капча «Please enter this number» + поле Number; кнопка «Reset Password» (неактивна); ссылка «Sign In».
- Стикер (Petya): «На этот экран можно попасть и из email, который отправляется в случае аккаунт скомпрометирован».

## 8.png — «Reset Password / Typing / Desktop» — ввод email, кнопка Reset Password неактивна.

## 9.png — «Reset Password / Filled / Desktop» — email заполнен, кнопка Reset Password активна.

## 10.png — «Reset Password / Errors / Desktop»
- Под Email: «This email is not registered»; под капчей: «Number is invalid»; кнопка Reset Password неактивна.

## 11.png — «Check Email / Resend timer / Desktop»
- Иконка самолётика; «Check your email»; «Please follow the instruction we sent you on <email>»; кнопка «Send the link again (00:20)» (неактивна, с таймером); ссылка «Sign In».

## 12.png — «Check Email / Resend available / Desktop» — кнопка «Send the link again» активна.

## 13.png — «Set Password / On submit · Same as previous / Desktop»
- «Set Password», «Please enter your new password»; поле пароля с красной рамкой; полоса сложности из 4 зелёных сегментов.
- Ошибка под полем: «New password must be different from the previous one».
- Требования (все выполнены, зелёные): Use from 12 to 25 characters; Use both uppercase and lowercase English letters; Use at least one number; Use at least one special character (! @ # $ % etc.).
- Кнопка «Set new Password»; ссылка «Sign In».
- Стикер (Petya): «Этот экран с проверкой нового пароля появляется только в случае, когда аккаунт Compromised».

## 14.png — «Password Changed / Desktop»
- Иконка-галочка; «Password changed»; «Your password has been changed successfully»; кнопка «Sign In (00:10)» с таймером.

## 15.png — «Invalid Reset Link / Desktop»
- Иконка «!»; «Invalid reset password link»; «Something wrong with your link. Try to reset your password again and get a new link.»; кнопка «Send the link again»; ссылка «Sign In».
- Аннотация «Note / Redirect to Sign In»: стрелка от кнопки «Send the link again» к блоку «Redirect to Login».
