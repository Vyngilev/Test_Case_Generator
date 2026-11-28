# D1 — «CT config.drawio.png» (вложение US-30496, attachment 04468710-26ab-4bad-8e8f-afd713b9e991)
Прочитано 2026-11-22 через MCP wit_work_item_attachment (изображение + встроенный drawio XML). Подписи блоков дословно.

Дорожка «Manager Area Config»:
- Ромб: "Allow manage partner codes is hidden ?"
  - Yes → "Agent Code disabled =hidden then don't display on UI"
  - No → ромб: "Allow manage Partner codes is hidden ?" (вторая проверка; на диаграмме подпись совпадает с первой)
    - → "Agent Code field visible, can be filled"
    - → "Agent Code disabled =hidden , then don't display on UI"
Дорожка «Agent commission recipient»:
- Ромб: "Agent Code filled ?"
  - Yes → "Agent commission recipient = Agent from Agent Code."
  - No → "Agent commission recipient follows existing default partner structure (which may use Partner Code or registration partner"
Дорожка «Rebate recipient»:
- Ромб: "Is Partner Code filled?"
  - Yes → "Rebates → Partner Code partner"
  - No → "Rebates → registration partner"

Замечание: второй ромб конфигурации подписан так же, как первый ("Allow manage Partner codes is hidden ?"), хотя по смыслу (Wiki W1 «Diagram 1») это проверка Display Agent Code field — NEEDS_CLARIFICATION.
