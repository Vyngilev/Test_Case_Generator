# US-31846 — дополнение из Azure DevOps API (2026-10-22)

Источник: work item 31846 (rev 164, ChangedDate 2026-10-22T13:06Z), его комментарии и связанные work items, прочитаны через Azure DevOps API.
Description и AC в Azure дословно совпадают с `US-31846_user_story.md`. Учётные данные тестовых пользователей из баг-репортов сюда намеренно не перенесены.

## 1. Начало Description (на скриншоте было обрезано)

> Add the Country by which the document is issued selector to the Auto KYC flow in:
> Web Member Area;
> Valetax App.

## 2. Комментарии к истории

- Билды приложения (Yauhen Makarevich): `ios: 48.0.1 (2053) / android: 60.0.1 (459)` (2026-09-23), затем `ios: 49.0.1 (2072) / android: 61.0.1 (472)` (2026-09-25). Значит, Valetax App = iOS и Android.
- Билд Web с фиксом: `#20260925.14-31846-document-issuing-country-selector`, «fix(kyc): #31846».

## 3. Связанные work items

| ID | Тип / State | Заголовок | Значение для тестирования |
|---|---|---|---|
| 39794 | Bug / Closed | [KYC] Country change confirmation popup is displayed when changing country without uploaded documents | Rejected → смена страны → Continue (сброс) → повторная смена **без новых документов** → попап показываться **не должен** (ссылка на AC). Подтверждает приоритет условия из US AC5/AC6 над Wiki (C1). |
| 39798 | Bug / Closed | [KYC] Incorrect KYC flow behavior when changing Document Issuing Country: External KYC is not applied and country change is allowed for In Review | Команда реализовала и тестировала: смена Auto-страны на External-страну (пример из бага: «Indonesia (Auto) → India (External / Sumsub)») переключает на External/Sumsub flow; в In Review смена запрещена. Ставит под вопрос OUT_OF_SCOPE для External (C2). |
| 39799 | Issue / Resolved | [KYC] Uploaded documents are not cleared after changing Document Issuing Country when both countries use the same KYC Scheme | Граничный случай: страны A и B с **одинаковой KYC Scheme** — после Continue документы и фото удаляются; проверить и после refresh / повторного входа (частично закрывает Q7). |
| 39695 | Bug / **Removed** | [KYC][BE] User cannot change Document Issuing Country when KYC status is Rejected | Баг снят (Removed), поэтому не является источником требований. Смена страны в Rejected разрешена по Wiki W1. |
| 31065 | BA task / Done | KYC \| Add country change option during auto KYC flow | Описание содержит только изображение, его **не удалось прочитать** (инструмент не сохраняет вложение). Нужна копия от пользователя. |
| 32600, 32601, 32786, 32787 | Task / Closed | Test env / Test dev WEB+App; FE / App — Add Document Issuing Country Selector | Подтверждают охват Web + App; требований не содержат. |
| 36739 | User Story / Done (Tested) | Add KYC Settings for Company Client Type | Отдельная история, к селектору страны не относится → OUT_OF_SCOPE. |
| 40038 | User Story | Release of the Sprint 90 | Релизная, требований не содержит. |
