# Wiki 674 — [MA] KYC Schemas list (уровень 1, из US 36739)

Source: https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/674/-MA-KYC-Schemas-list — read via azure-devops MCP 2026-10-22.
Страница прочитана полностью. Ниже дословно — разделы, относящиеся к выбору KYC Schema/Approval Type; разделы Export/Import/Delete и поля списка к истории не относятся.
Ссылки страницы (уровень 2, не открываются): https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/681/Schema-definition , https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/675/Schema-details

**Path**: /manager/questionnaire/schemas — Manager Area -> KYC -> KYC Schemas.

## Default for Individual logic
1. If a user selects _Individual_ as the client type during registration, System should search for an applicable KYC Schema in the following order:
   -- _Partner Network_
   -- _Nodes_: a. Country, b. Region, c. Company
   -- _Default for manual approval_
2. If no applicable Schema is found, System should assign the KYC Schema marked as _Default for manual approval_.
3. The _Approval Type_ for this Schema should always be _Manual_.

## Default for Company
3. If a user selects _Company_ as the client type during registration, System should search for an applicable KYC Schema in the following order:
   -- _Nodes_: a. Country (e.g. Malaysia), b. Region (e.g. Asia), c. Company
   -- _Default for Company_
4. If no applicable Schema is found for Country, Region, or Company, System should assign the KYC Schema marked as _Default for Company_.
5. The _Approval Type_ for Company users should always be _Manual_.

## Add KYC Schema (фрагмент)
System should create _KYC Schema_ in _Inactive_ status.
