# Lint: 7 кейсов, ERROR 0, WARN 3

## WARN
- AC-EXAMPLES: указан в uncovered, но на него ссылается кейс — убери из uncovered или из ac кейса
- AC-KIND-MISMATCH: указан в uncovered, но на него ссылается кейс — убери из uncovered или из ac кейса
- AC-NO-MATCH-RULES: указан в uncovered, но на него ссылается кейс — убери из uncovered или из ac кейса

## Покрытие AC
| AC | Кейсы |
|---|---|
| AC-01 | SUMSUB-POA-001 |
| AC-02 | SUMSUB-POA-003 |
| AC-03 | SUMSUB-POA-004 |
| AC-04 | SUMSUB-POA-001 |
| AC-05 | SUMSUB-POA-001 |
| AC-12 | SUMSUB-POA-001 |
| AC-13 | SUMSUB-POA-007 |
| AC-14 | SUMSUB-POA-007 |
| AC-15 | SUMSUB-POA-007 |
| AC-16 | — |
| AC-17 | — |
| AC-06 | SUMSUB-POA-001, SUMSUB-POA-005 |
| AC-07 | SUMSUB-POA-005 |
| AC-08 | SUMSUB-POA-005 |
| AC-09 | SUMSUB-POA-006 |
| AC-10 | SUMSUB-POA-007, SUMSUB-POA-008 |
| AC-11 | SUMSUB-POA-007 |
| AC-16 | не покрыт: Фактически проверяется в SUMSUB-POA-008 (NEEDS_CLARIFICATION, в этом раунде не правился); ссылку ac в 008 с AC-10 на AC-16/AC-17 нужно обновить при его доработке. |
| AC-17 | не покрыт: Фактически проверяется в SUMSUB-POA-008 (NEEDS_CLARIFICATION, в этом раунде не правился); ссылку ac в 008 с AC-10 на AC-16/AC-17 нужно обновить при его доработке. |
| AC-KIND-MISMATCH | не покрыт: Поведение при Document type = Other, но Kind != Other (и наоборот) в требовании не описано; Document type и Kind проверяются совместно в SUMSUB-POA-001. Вопрос аналитику. |
| AC-EXAMPLES | не покрыт: L024-L030 (примеры документов) — тестовые данные, не фиксированный список; используются как data в кейсах. Лимит 10 кейсов: отдельные кейсы на каждый пример не создаются. |
| AC-NO-MATCH-RULES | не покрыт: Критерии сопоставления Sumsub с Utility bill/Bank statement не описаны в требовании; поведение при частичном/неоднозначном совпадении не покрыто. |
