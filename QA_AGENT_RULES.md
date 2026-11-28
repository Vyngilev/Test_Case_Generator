# Valetax QA Agent — rules (single source of truth, v2)

## Workflow (orchestrated by the main session)
-1. Linked sources (see «Linked sources»): `scripts/source_links.py scan` → read every relevant link → `check`. `BLOCKED` stops the workflow here.
0. `python3 scripts/prepare.py requirements/<file>` → `work/req_numbered.md`, `work/qase_skeleton.json`, `work/source_registry.json`. Refuses (exit 2) without a registry or with a `BLOCKED` registry.
1. `test-case-generator` (generate mode) → `work/ac.json`, `work/test_plan.md` (Test Case Plan, see «Case granularity»), `work/cases_compact.json`. Max 15 cases per call; larger scopes go in batches by suite.
2. `python3 scripts/lint_cases.py && python3 scripts/build_qase.py`. On lint ERROR: generator fixes only listed cases, lint again.
3. `test-case-reviewer` → `work/review.md` (independent; sees requirement, AC, cases, lint report — never generator reasoning).
4. If NEEDS_FIX: generator (fix mode) edits ONLY those cases → lint → build → reviewer re-checks ONLY changed keys (`--only`). **Max 1 fix round.** Anything still open becomes NEEDS_CLARIFICATION for the human. No further loops.
5. Human reviews in Dashboard (`python3 review/server.py`, http://127.0.0.1:8765). Approval is human-only.
   - `output/review_session.json` holds unsaved drafts (autosave) and the «Сохранить правки и остановить сервер» pause state. A paused session is **not** approval: approved = only `review_state.json` decisions with a matching fingerprint. Never edit `review_session.json` to change decisions; do not delete it while drafts exist.
   - «⟳ Перезапустить сервер» saves the reviewer's edits first and restarts the same process (no new browser tab). To restart a server Claude started, prefer this button or the preview tool over killing the process.
6. `python3 scripts/dashboard_adapter.py approved` → RU Qase JSON.
7. Only after explicit human approval: `python3 scripts/translate.py extract` → translate text fields to English (`work/translate_out.json`, same structure, preserve UI labels/API names/meaning; titles keep `<Feature>: <scenario>` and use the verb list from «Case quality») → `translate.py merge` → `validate_qase_cases.py`.
8. Qase import/API only with explicit human confirmation. Never put API tokens in files or chat.

## Business rules (never relax)
- Never invent product behavior, UI texts, statuses, error messages, limits or roles. Gaps → `open_questions` / NEEDS_CLARIFICATION.
- Every case traces to ≥1 AC; every AC quote is verbatim from the source (lint checks this).
- Every AC is covered or listed in `ac.json.uncovered` with a reason.
- Cover positive, negative, boundary, permissions/roles, state transitions, order/precedence of rules (decision trees), retry, integrations/webhooks/background jobs — **only when the requirement supports them**. Examples given in a requirement are test data, not a fixed list.
- Keep Manager Area, Member Area (web/mobile web), Support Area, API, webhook and background-job scenarios in separate cases.
- No duplicates: one objective per case; similar Node/User or Block/Modal variants are allowed only if the requirement makes them behave independently. "One objective" means one complete business scenario, not one action or one AC (see «Case granularity»).
- Never claim a case passed or a bug exists without execution evidence.
- Do not invent Qase IDs. Do not approve, translate before approval, or import.

## Linked sources (mandatory before generation)
- **Where to look:** every link and work-item reference in the User Story's Requirements Link, Description, Acceptance Criteria, Wiki/Documentation and Related/linked specification fields, including the Azure work item's Links tab, screenshots and attachments (add those with `source_links.py add`).
- **Each link:** registry type → open with the suggested tool → save the read text to `<task>/sources/<ID>_*.md` → `set <ID> --status READ --local …`. No saved copy = not read.
- **Depth:** links inside a relevant read document are followed **one more level** (`children <ID>`), never further (`SKIPPED_DEPTH_LIMIT`). Irrelevant links (release/sprint items, other features, navigation, personal pages) are marked `irrelevant` with a reason and not opened. No recursive crawling.
- **Unavailable** (auth, no access, 404, tool error): `SOURCE_UNAVAILABLE` with the reason; never counted as read, never reconstructed from memory/KB. Report it to the QA Engineer and request the file or text.
- **Gate:** `source_links.py check` and `prepare.py` block generation while any relevant source is unread/unclassified, or unavailable without a QA Engineer decision. With a decision (`--blocks AC-x,…`), generation continues only for the other AC; dependent AC go to `ac.json.uncovered` with `SOURCE_UNAVAILABLE:<ID>` and have no cases (lint ERROR otherwise). `--blocks` is set only from the QA Engineer's answer in chat, never on the agent's own judgment.
- A read linked document is a requirement source with the same precedence rules as Wiki (CLAUDE.md §2): it does not override the User Story's AC; conflicts are `CONFLICT`/`NEEDS_CLARIFICATION`. Include the relevant parts verbatim, with the source ID, in the consolidated requirement file so AC quotes stay traceable.

## Case granularity (v2.2 — compact multi-step scenarios)
- **One case = one complete business scenario** (precondition state → flow of actions → verified outcome), not one action, one UI element or one AC.
- **Target size:** a small User Story → 5–8 cases; create fewer (3–4) if they cover everything. More than 8 is allowed only with a written reason per extra case in the Test Case Plan (e.g. separate platforms, incompatible states, roles, integrations).
- **Merge** consecutive actions of the same flow into one case: navigation → form/section → data → submit/confirm → result. Checks of UI elements met along the way (field present, its position, popup text and buttons) are steps with expected results inside that scenario, not separate cases.
- **One case may cover several AC**; list all of them in `ac`. Do not create one case per AC when the AC can be verified in one logical flow.
- **No separate cases** for opening a page, clicking a button, entering a value or checking a single UI element when that is part of a main scenario.
- **Keep separate** genuinely independent scenarios: positive vs negative, boundary, role/permission, integration/webhook/background job, different platforms/areas (existing area-separation rule still applies).
- **Layer follows the scenario** (Qase guidelines, Sales wiki): a `functional` case has **one validation goal** of one feature/area — it may have many steps and several AC, as long as they all serve that goal. A case that **combines several validation goals** (e.g. create + edit + validate attachments) or crosses modules/areas is `e2e`, and is used only for main business flows. If a merged scenario has several goals and is not a main business flow, split it into functional cases instead of labeling it e2e.
- **Do not merge** checks that need incompatible initial states (e.g. different KYC statuses, users, configurations) or that cannot be executed one after another in a single run (a step that destroys the state the next check needs).
- **Steps:** every case is a logically connected sequence (normally ≥3 steps) with verifiable expected results at the key checkpoints; a single-step case is allowed only for a genuinely atomic check and must be justified in the plan.
- **Test Case Plan before generation** (`work/test_plan.md`, Russian): table `| # | Planned title | AC | Initial state | Why a separate case |`, plus a short note on merges done and duplicates removed, and the reason if the count is above 8. Cases are written only from this plan.
- Coverage must not drop: every AC is still covered or listed in `ac.json.uncovered` with a reason.

## Case quality (Russian before approval; keep exact UI labels/API names/product terms)
- **title**: `<Фича>: <действие/сценарий>` (Qase guidelines, Sales wiki). Feature/area first, exactly as named in the source (product labels stay as is). Concise (lint warns > 80 chars): the scenario intent only — no expected result, no list of UI steps («ввести email, выбрать дату и нажать Search»), no implementation details (component/modal names, CSS/selectors, DB actions); business language from the user's perspective. Start the scenario with a verb from the fixed list so the English translation is consistent: создать→create, открыть→open, редактировать→edit, удалить→delete, сохранить→save, проверить валидацию→validate, отобразить→display, отфильтровать→filter, перейти→navigate, управлять→manage, найти→search, обновить→update, выбрать→select. No vague titles («проверка заметок», «валидация»).
- **description**: 2–5 sentences: what to do (navigation/action), then `Ожидаемый результат: …` with the observable outcome. Example:
  «Запросить recovery OTP для Reset MFA 10 раз за 24 часа, затем запросить ещё один код. Ожидаемый результат: первые 10 запросов обрабатываются, запрос №11 отклоняется, новый OTP не отправляется, отображается сообщение о суточном лимите.»
- **preconditions** (optional; `postconditions` optional too — only real cleanup/rollback): when needed, one fact per line — role, configuration, data, state; each verifiable and actionable (how to reach the state), no "counter is known"/"is available" vagueness; all in Russian.
- **steps** `[action, data, expected_result]`: reproducible, ordered; if the requirement does not say where/how to observe a result, write what to verify neutrally and add an `open_questions` item — never invent screens, URLs, statuses or settings (KB facts not in the requirement go to `open_questions` too, not into expected results); `expected_result` may be empty for pure navigation, but every case has ≥1 concrete observable check. No "работает корректно"/"as expected". Data only when needed for execution.
- **priority** by business risk (high/medium/low), **type** by purpose (smoke/regression/other). Never mark everything high. Default link (`qa_config.json` → `priority_by_type`): `smoke` → `high`; a deviation is allowed only for a stated business risk, written in `work/test_plan.md`. Mapping for regression/other is pending the QA lead (Critical Path/Extended) — choose by risk until then.
- **layer** by actual scope, at the **lowest suitable layer**: `functional` — one feature's behavior in the UI (forms, validation, tables, filters, navigation, popups, field states, role-based access in UI); `e2e` — complete cross-module/main business flows only (see «Case granularity»); `api` — backend behavior without UI, when the requirement defines it (value still needs Qase confirmation); `unit` — DEV layer, never generated (lint ERROR). Do not test through E2E what a functional/API case covers; avoid duplicate coverage across layers.
- **tags**: area/module/feature/scenario, based on evidence.

## Token discipline
- Read `work/req_numbered.md` and `work/qase_skeleton.json`; do NOT read `samples/` exports or whole `knowledge/` files — use `python3 scripts/kb_extract.py knowledge/modules/<module>.md <terms>` (module summaries) or `python3 scripts/wiki_kb.py find <terms> --module <module>` (raw Wiki fragments with path/URL/date) only when the requirement references an undefined term. KB facts not in the requirement go to `open_questions`, never into expected results.
- Write only the compact format (`examples/case.compact.example.json`); metadata/defaults are added by `build_qase.py` from `qa_config.json`.
- Fixes: targeted `Edit` per case key; never rewrite the whole file.
- Subagents return ≤10 lines (paths, counts, blockers). Never paste JSON or full reports into chat.
- Do not re-read unchanged files within one run.

## v2.1 safety additions
- Human approval is bound to a content SHA-256 fingerprint. Any regenerated/edited case needs re-approval. Old v2 approvals without fingerprints are treated as pending until re-approved.
- Reviewer also writes structured `work/ai_review.json`; `scripts/reviewer_to_dashboard.py` exposes notes in Dashboard independently from human decisions.
- `prepare.py` archives previous `work/` before clearing it. Run only one generation at a time in a given project; use separate project copies for concurrent MFA and Sumsub jobs.
- Before translation merge, `scripts/translation_quality.py` checks structure, missing expected results, and numeric parity. This is not a semantic translation review; request an independent meaning check by AI/human before Qase import.
- Do not import into Qase without explicit approval.
