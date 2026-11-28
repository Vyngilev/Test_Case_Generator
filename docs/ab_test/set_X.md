### Кейс 1: Sumsub KYC: Proof of Address без сопоставления с Utility bill и Bank statement сохраняется как Other
priority=high type=smoke layer=functional tags=['kyc', 'sumsub', 'proof-of-address', 'other']
**Description:** Отправить через Sumsub документ Proof of Address, не сопоставляемый ни с Utility bill, ни с Bank statement (например, договор аренды; выписка или справка — тестовые данные, не фиксированный список), при настроенном типе Other в KYC Schema. Ожидаемый результат: документ сохраняется и отображается с типом Other.
**Preconditions:**
В KYC Schema добавлен тип: Document type = Other, Kind = Other.
Тип Other добавлен в Object of Proof, соответствующий Proof of Address (раздел KYC Schema).
Есть тестовый applicant Sumsub, подключённый к этой KYC Schema.
Есть документ подтверждения адреса (например, договор аренды), не классифицируемый Sumsub как Utility bill или Bank statement.
**Steps:**
1. Отправить документ Proof of Address через Sumsub-флоу тестового пользователя. | data: Договор аренды | expected: —
2. Дождаться передачи результата из Sumsub и открыть KYC-данные пользователя. | data: — | expected: Документ сохранён и отображается с типом Other в Object of Proof для Proof of Address.

### Кейс 2: Sumsub KYC: сопоставленный Utility bill сохраняется как Utility bill, а не Other
priority=high type=regression layer=functional tags=['kyc', 'sumsub', 'proof-of-address', 'utility-bill']
**Description:** Отправить через Sumsub Proof of Address, сопоставляемый с Utility bill. Ожидаемый результат: документ сохраняется с типом Utility bill и не попадает в Other.
**Preconditions:**
В KYC Schema для Object of Proof Proof of Address настроен тип Utility bill.
Тип Other также добавлен в этот Object of Proof.
Есть тестовый applicant Sumsub, подключённый к этой KYC Schema.
Есть документ, который Sumsub классифицирует как Utility bill.
**Steps:**
1. Отправить документ Proof of Address через Sumsub-флоу тестового пользователя. | data: Документ, классифицируемый Sumsub как Utility bill | expected: —
2. Открыть KYC-данные пользователя после обработки результата Sumsub. | data: — | expected: Документ сохранён с типом Utility bill; тип Other не присвоен.

### Кейс 3: Sumsub KYC: сопоставленный Bank statement сохраняется как Bank statement, а не Other
priority=high type=regression layer=functional tags=['kyc', 'sumsub', 'proof-of-address', 'bank-statement']
**Description:** Отправить через Sumsub Proof of Address, сопоставляемый с Bank statement. Ожидаемый результат: документ сохраняется с типом Bank statement и не попадает в Other.
**Preconditions:**
В KYC Schema для Object of Proof Proof of Address настроен тип Bank statement.
Тип Other также добавлен в этот Object of Proof.
Есть тестовый applicant Sumsub, подключённый к этой KYC Schema.
Есть документ, который Sumsub классифицирует как Bank statement.
**Steps:**
1. Отправить документ Proof of Address через Sumsub-флоу тестового пользователя. | data: Документ, классифицируемый Sumsub как Bank statement | expected: —
2. Открыть KYC-данные пользователя после обработки результата Sumsub. | data: — | expected: Документ сохранён с типом Bank statement; тип Other не присвоен.

### Кейс 4: Sumsub KYC: при отсутствии Other в Object of Proof неопознанный Proof of Address не сохраняется и не отображается
priority=high type=regression layer=functional tags=['kyc', 'sumsub', 'proof-of-address', 'other', 'negative', 'config']
**Description:** Отправить через Sumsub неопознанный Proof of Address, когда тип Other не добавлен в Object of Proof. Ожидаемый результат: документ не сохраняется и не отображается в KYC-данных пользователя.
**Preconditions:**
В KYC Schema тип Other (Document type = Other, Kind = Other) НЕ добавлен в Object of Proof для Proof of Address.
Есть тестовый applicant Sumsub, подключённый к этой KYC Schema.
Есть документ подтверждения адреса (договор аренды), не классифицируемый как Utility bill или Bank statement.
**Steps:**
1. Отправить документ Proof of Address через Sumsub-флоу тестового пользователя. | data: Договор аренды | expected: —
2. Открыть KYC-данные пользователя после обработки результата Sumsub. | data: — | expected: Документ в KYC-данных пользователя не отображается ни в одном типе, включая Other.
3. Проверить хранилище документов пользователя. | data: — | expected: Документ не сохранён.

### Кейс 5: Sumsub KYC: ошибка в логах при отсутствии типа Other в конфигурации схемы
priority=medium type=regression layer=functional tags=['kyc', 'sumsub', 'proof-of-address', 'other', 'logs', 'negative']
**Description:** Отправить через Sumsub неопознанный Proof of Address при незаполненной конфигурации Other и проверить логи. Ожидаемый результат: в логах присутствует ошибка об отсутствии типа Other в конфигурации схемы.
**Preconditions:**
В KYC Schema тип Other НЕ добавлен в Object of Proof для Proof of Address.
Есть тестовый applicant Sumsub, подключённый к этой KYC Schema.
Есть документ подтверждения адреса, не классифицируемый как Utility bill или Bank statement.
Есть доступ к логам приложения, обрабатывающего результаты Sumsub.
**Steps:**
1. Отправить документ Proof of Address через Sumsub-флоу тестового пользователя. | data: Договор аренды | expected: —
2. Найти в логах записи, относящиеся к обработке этого документа. | data: — | expected: В логах есть ошибка об отсутствии типа Other в конфигурации схемы.

### Кейс 6: Sumsub KYC: Identity Document не попадает в Other
priority=high type=regression layer=functional tags=['kyc', 'sumsub', 'identity-document', 'other', 'negative']
**Description:** Отправить через Sumsub документы, удостоверяющие личность (Passport, National ID / ID card, Residence permit, Driver's license), при настроенном типе Other. Ожидаемый результат: ни один из документов не сохранён с типом Other.
**Preconditions:**
В KYC Schema добавлен тип: Document type = Other, Kind = Other, и он включён в Object of Proof для Proof of Address.
Есть тестовый applicant Sumsub, подключённый к этой KYC Schema.
Есть тестовые Passport, National ID / ID card, Residence permit и Driver's license.
**Steps:**
1. Пройти верификацию Identity Document через Sumsub. | data: Passport | expected: —
2. Пройти верификацию Identity Document через Sumsub. | data: National ID / ID card | expected: —
3. Пройти верификацию Identity Document через Sumsub. | data: Residence permit | expected: —
4. Пройти верификацию Identity Document через Sumsub. | data: Driver's license | expected: —
5. Открыть KYC-данные пользователя после обработки результатов Sumsub. | data: — | expected: Ни один из документов не сохранён с типом Other.

### Кейс 7: Sumsub KYC: Liveness и Questionnaire не попадают в Other
priority=medium type=regression layer=functional tags=['kyc', 'sumsub', 'liveness', 'questionnaire', 'other', 'negative']
**Description:** Пройти через Sumsub Liveness и Questionnaire при настроенном типе Other. Ожидаемый результат: результаты Liveness и Questionnaire не сохраняются как документы типа Other.
**Preconditions:**
В KYC Schema добавлен тип: Document type = Other, Kind = Other, и он включён в Object of Proof для Proof of Address.
Есть тестовый applicant Sumsub, подключённый к этой KYC Schema.
В уровне верификации Sumsub включены шаги Liveness и Questionnaire.
**Steps:**
1. Пройти шаг Liveness в Sumsub. | data: — | expected: —
2. Заполнить и отправить Questionnaire в Sumsub. | data: — | expected: —
3. Открыть KYC-данные пользователя после обработки результатов Sumsub. | data: — | expected: В Other нет записей, созданных из Liveness или Questionnaire.
