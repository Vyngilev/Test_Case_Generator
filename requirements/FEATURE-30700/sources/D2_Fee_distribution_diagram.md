# D2 — «Fee calculation and distribution for EF _ SF _ PF.drawio (1).png» (вложение US-30496, attachment c64ae025-93a7-4db6-801b-192134a28d47)
Прочитано 2026-11-22 через MCP wit_work_item_attachment (изображение + встроенный drawio XML). Подписи блоков дословно.

- Заметка: "EF / SF / PF fee event"
- "Fee amount (EF / SF / PF) is calculated for Money Manager according to strategy configuration"
- Ромб: "Is Agent commission configured for this fee"
  - No → "Full fee amount is kept by Money Manager"
  - Yes → "Agent commission part = Fee amount × Agent percentage (for EF / SF / PF)"
    → "Agent commission part is paid to resolved Agent commission recipient"
      (заметка: "“Recipient resolved using Agent Code / default partner structure in Recipient diagram.”")
    → "Remaining part of fee = Fee amount − Agent commission part"
    → "Remaining part of fee is kept by Money Manager (strategy owner)"
- Параллельно: ромб "Is Partner Code filled?" → Yes: "Rebates → Partner Code partner"; No: "Rebates → registration partner"
  (заметка: "Rebate recipient (resolved independently)")
