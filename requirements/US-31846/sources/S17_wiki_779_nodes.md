# Wiki 779 — [MA] Nodes (уровень 1, из US 36739)

Source: https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/779/-MA-Nodes — read via azure-devops MCP 2026-10-22.
Страница прочитана полностью. Дословно перенесены только разделы KYC Settings / KYC Rules; Account Types, Copy Trading, Partnership, Digital Card, Deadline, PSP, Withdrawal Security, Default Language к истории не относятся.
Ссылки страницы (уровень 2, не открываются): https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/908/Node-definition , https://dev.azure.com/valetax/Valetax/_wiki/wikis/Valetax.wiki/1983/KYC-Deadline-Flow

**Path**: /manager/regions/nodes — Manager Area -> Regions -> Nodes; иерархия Company → Regions → Countries.

## Node details → Country
-- _Country_ -- _Regulation_ -- _Default Language_

## KYC Settings
-- _Individual KYC Schema_ - defines the KYC scheme used for users registered with **Client Type = Individual**.
-- _Individual KYC Schema Approval_ - defines how the Individual KYC scheme is approved. Possible values: **None / Manual / Auto / External**.
-- _Company KYC Schema_ - defines the KYC scheme used for users registered with **Client Type = Company**.
-- _Company KYC Schema Approval_ - defines how the Company KYC scheme is approved. Possible values: **None / Manual / Auto / External**.

## KYC Rules
1. System shall allow setting **KYC Schema Approval Type** on Node level.
2. Possible values of **KYC Schema Approval Type**:
   -- `None` :means the system shall use higher-level/default KYC approval logic according to the global KYC settings rules.
   -- `Manual`: means the legacy manual KYC flow is used for this node.
   -- `Auto`  : means the legacy automatic KYC flow with Regula is used for this node
   -- `External`:means KYC for this node is performed by an external provider according to the selected KYC Schema External processing settings (for example, Sumsub).
3. User-level KYC Schema Approval Type has higher priority than Node-level value.
4. If user-level value is not set, system uses the Node-level value; if Node-level value is also not set, default global KYC approval logic is used.
5. If Approval Type = `External`, system uses the selected KYC Schema external processing configuration instead of legacy Auto/Manual verification logic.
