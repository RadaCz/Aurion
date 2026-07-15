<!-- MIRROR — auto-copied from .agents/fable/STUDIO_STATE.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/STUDIO_STATE.md (gitignored) -->

# STUDIO STATE — Agent Service MVP (A1 Client Intake Agent)

Datum: 2026-07-05. Fáze: AGENT_SERVICE_MVP. Repo root = `Aurion/` (git master, worktree silně dirty ~233 souborů, převážně game/web).

## P0 — Ověřená fakta z repa

### Co skutečně existuje (Studio)
- **Order authority (SSOT)**: file-based workdir. `workdir/orders/<oid>.json` (status NEW → PAYMENT_REQUIRED → FULL_READY, viz `studio/pipeline.py` + `studio/machine.py`). Vytváření: `studio/intake.py:create_order_from_template` (deterministic order_id, catalog snapshot, validate_order).
- **Runtime lifecycle (kanonická state machine)**: `studio/order_lifecycle.py` — monotonic stages `CREATED → PAID → BUILT → VERIFIED → DOWNLOADED` v `.aurion/status/orders_status.json`, emituje ops eventy. TOTO je kanonické názvosloví; agent fáze v repu neexistují.
- **HTTP API (produkční)**: `studio/http_api.py` (~1560 řádků, BaseHTTPRequestHandler). POST `/intake`, `/pay`, `/stripe/webhook`, `/auth/*`; GET `/orders`, `/orders/<id>`, `/orders/<id>/download|export` (entitlement gate 402 + trust-gate verify 403 + audit JSONL), `/catalog`, `/products`, `/studio/order/status`, `/ui/*`. **DIRTY**: cizí hunky v `/pay` větvi (pay_status handling, řádky ~1412–1449) — nedotýkat, stage-ovat jen vlastní.
- **Auth**: `studio/auth.py` — volitelná (aktivní když `<base_workdir>/_auth/users.json` existuje), bearer token, role admin/user, **per-user workdir izolace** (`resolve_user_workdir`) → ownership model. První registrace = admin.
- **Entitlements**: `.aurion/status/studio_entitlements.json`, FULL vyžaduje paid; `_check_entitlement_for_stage` → 402.
- **Katalog**: `studio/catalog.py` (templates + options schema, strict normalize_options) + `studio/catalog_v1.json` (products; verifikace `tools/studio_catalog_verify.py` je schema-based, počet NENÍ zmražen — přidání produktu bezpečné). Testy vyžadují: každý template v template_ids() má generator v `studio/generators.py:GENERATORS` a každý product.allowed_templates ⊆ template_ids().
- **Generators**: `studio/generators.py` — deterministické, `ensure_project_generated`, custom_ai s `ai_mode.json` markerem (`deterministic_fallback|live_ai|config_error`), NO FALLBACKS registry.
- **Bundle/delivery vzory**: `studio/receipt_bundle_v1.py` (deterministic ZIP, `_FIXED_ZIP_DT=(2020,1,1,0,0,0)`, external_attr 0o644, sorted files, manifest se sha256), `studio/api.py:export_run_bundle`, `studio/bundle_verify.py` (authority na validitu ZIPu), trust gate `tools/studio_trust_gate_proof.py`.
- **Audit vzory**: append-only JSONL (`.aurion/logs/studio_trust_audit.jsonl`) + monotonic counter (`.aurion/status/*_counter.json`), žádné timestampy nikde (repo pravidlo "no timestamps").
- **AI mode surface**: `studio/ai_mode_status.py` čte `outputs/<oid>/project/ai_mode.json` → UI badge.
- **Customer UI**: `studio/ui/customer.html` — JEDINÝ customer frontend (template select → intake → pay → download). **DIRTY**: cizí hunky (stripe adapter option + pay()). Žádná i18n vrstva ve Studio UI neexistuje (i18n má jen game `aurion_web/i18n/`), EN default.
- **Testy**: `tests/test_studio_*.py` (~60 souborů) — HTTP e2e vzor: `serve()` v threadu + `tests/_helpers/http_client.http_json_url`, free port. Gate vzor: `tools/studio_*_gate_v1.py` + tenký pytest wrapper.
- **Playwright** dostupný (browser gaty v tools/ ho používají).

### Legacy / duplicitní
- `studio/contracts.py` (2 funkce, NIKDO neimportuje — grep 0 výskytů) vs. adresář `studio/contracts/` (jen order_export_contract_v1.json, bez __init__.py). Modul stíní adresář → `studio.contracts.agent_contract_v1` by nešel importovat. Řešení: přesun obsahu do `studio/contracts/__init__.py`, smazat contracts.py (bez rizika).
- `studio/flow.py`, `studio/e2e.py`, `studio/machine*.py` — historické vrstvy nad stejným order storem; authority je pipeline+machine+order_lifecycle.
- `docs/studio/` NEEXISTUJE; studio docs jsou v `docs/product/STUDIO_SCOPE.md` (dirty, cizí).

### Produkčně zapojené UI/endpointy
- serve() přes `studio/http_api_cli.py` / production_cli; UI `/ui/customer.html`, `/ui/orders.html`, `/ui/index.html` (admin), `/ui/product.html`.

### Nejmenší bezpečný diff (rozhodnutí)
- ŽÁDNÝ nový order store. Agent slice jede na existujícím: nový template `client_intake_agent` + product `client_intake_agent_v1` + generator; agent artefakty do `workdir/agent/<oid>/`; fáze jako NOVÁ monotonic machine (stejný vzor jako order_lifecycle) v `.aurion/status/agent_orders_status.json`; approval v `.aurion/status/agent_approvals.json`; run log append-only JSONL + atomic marker (O_EXCL) pro idempotenci.
- Mixed-file edity: pouze `studio/http_api.py` (nové routy), `studio/catalog.py` (+1 template), `studio/generators.py` (+1 generator), `studio/catalog_v1.json` (+1 product), `studio/ui/customer.html` (+agent karta). Vše ostatní = nové soubory.

## Aktuální stav (2026-07-05, po implementaci)
- P0–P10 IMPLEMENTOVÁNO. Gate `python -m tools.studio_agent_service_mvp_gate_v1` → **STUDIO_AGENT_SERVICE_MVP_PASS (47/47 checků)**.
- Nové soubory: docs/studio/STUDIO_PRODUCT_TRUTH.md; studio/schemas/agent_contract_v1.json (rendered z SSOT); studio/contracts/agent_contract_v1.py (+ contracts.py→contracts/__init__.py move); studio/discovery/{workflow_discovery_v1,scope_document_v1}.py; studio/risk/agent_risk_classifier_v1.py; studio/templates/client_intake_agent_v1/ (9 souborů, expected_output generován reálným runem); studio/agents/{client_intake_agent_v1,order_phases_v1}.py; studio/monitoring/agent_run_log_v1.py; studio/delivery/agent_delivery_bundle_v1.py; studio/agent_service_api_v1.py; tools/studio_agent_service_mvp_gate_v1.py; 6 test souborů tests/test_agent_*.py + tests/test_studio_agent_service_mvp_gate_v1.py.
- Mixed-file edity: http_api.py (2 dispatch hunky GET/POST /agent/*), catalog.py (+template), generators.py (+generator), catalog_v1.json (+product client_intake_agent_v1), customer.html (CSS max-width fix + agent karta + agent JS). catalog.py/generators.py/catalog_v1.json byly před editem čisté → celé stage-ovatelné; http_api.py a customer.html mají cizí hunky → selektivní stage.
- HTTP endpointy: GET /agent/orders/<oid>/status|bundle; POST /agent/orders/<oid>/run|approve. Ownership 403, approve admin-only (auth ON), bundle: approval→402 payment→verify→download (byte-stable, idempotentní).
- Testy nové: 67 testů passed (contract/discovery+risk/monitoring+delivery/authz+idempotency/UI browser 3 viewporty/gate wrapper). Screenshoty: reports/agent_service_ui/{desktop_1280x800,mobile_390x844,mobile_360x800}.png (necommitovat nutně — evidence).
- Responsive fix: existující overflow selectů na mobile (pay_adapter 413px) opraven `max-width:100%` v customer.html.

## A1.1 — Authority Hardening (2026-07-06, probíhá)
Známé slabiny A1 (reprodukovatelné, cíl A1.1):
1. **Approval není vázán na artefakt**: approval record nemá run_id/hashe → run B po approve A projde delivery s outputy B pod approvalem A.
2. **Claim až po side effects**: `append_run_record` claimuje na konci → souběžní workeři přepisují outputs; crash po outputs před logem = outputs bez záznamu.
3. **mark_phase výsledky ignorovány**: invalid_transition tichý; re-run po APPROVED tiše pokračuje bez revize.
4. **/auth/register rozbité**: volá register_user s neexistujícím roles= kwargem → vždy 500 (potvrzeno čtením kódu; task_8cf806fa flagnut dřív — teď fixuji sám → dismiss).
5. **run_id neversovaný**: změna implementace/kontraktu vrací stale cached result.
6. **GET bundle má side effects**: builduje ZIP, mění phase + lifecycle (BUILT/VERIFIED/DOWNLOADED při čtení).

Design A1.1:
- Approval record: +run_id, +contract_sha256 (sha bytes agent_contract.json), +outputs_manifest_sha256 (sha canonical [{path,sha}] přes agent/<oid>/outputs). Delivery vyžaduje přesnou shodu s latest runem a aktuálním diskem.
- Marker lifecycle: CLAIMED(attempt)→COMMITTED|FAILED; claim PŘED všemi side effects; in-process active registry (HTTPServer je stejně single-threaded per workdir → jeden server = jeden proces authority); stale CLAIMED bez active → deterministický reclaim (attempt+1); FAILED → reclaim povolen (transient recovery); COMMITTED → immutable stored result.
- Phases: každý mark_phase kontrolován, fail closed. `begin_run`: phase < APPROVED → audited iteration reset na INTAKE_RECEIVED; phase >= APPROVED → 409 revision_required. `start_revision`: revision+1, void approval (history), phase → INTAKE_RECEIVED, audit trail.
- run_id v2: sha256(agent_id, AGENT_IMPL_VERSION=2, CONTRACT_VERSION, canonical(normalized intake), requested_mode, revision) → nutná regenerace template expected_output.json.
- P1.2: POST /agent/orders/<oid>/finalize (gates+build+verify+atomicky DELIVERY_READY+BUILT/VERIFIED); GET bundle = čisté čtení (vyžaduje finalized, re-verify read-only, žádný mark_stage). DOWNLOADED commercial event: explicitní POST /agent/orders/<oid>/downloaded (audit-only ack z UI po stažení). Trade-off: DOWNLOADED je klientský ack, ne server-observed read — výměnou za tvrdý read-only GET invariant.
- /auth/register: deferovat na auth.register_user(base, user, pass, invite_code); mapování stabilních ValueError kódů → 400/403; žádné role v HTTP vrstvě.

## A1.1 výsledek (2026-07-06)
- HOTOVO: commity 9b4e4ee (core hardening) + 74e05c7 (UI download flow). Gate 72/72 STUDIO_AGENT_SERVICE_MVP_HARDENED_PASS (i po commitech). Testy: 309 studio passed; stress 20×8 threadů čistý.
- Invariant: delivery ⇔ approval.{run_id, contract_sha256, outputs_manifest_sha256} == aktuální disk ∧ latest run ∧ verdict deliverable ∧ paid ∧ finalized. Run identity = f(agent, order, impl v2, contract v1, normalized intake, mode, revision). Marker CLAIMED→COMMITTED|FAILED, claim před side effects, COMMITTED immutable.
- Zbývající dluh: (a) cross-process exkluzivita spoléhá na 1 server/workdir (in-process lock + O_EXCL; dokumentováno); (b) DOWNLOADED je klientský ack; (c) FAILED attempt s transientní příčinou vyžaduje nový request (retry není automatický); (d) starý A1 marker formát mapován na COMMITTED (legacy komp.); (e) /auth/register: auth_has_any_user+read_invite_code importy v http_api už nevyužité tímto blokem (jiné routy je používají — neřešeno).

## A1.2 — Deterministic Persistence Closure (2026-07-06)
- **Příčina**: 3× `time.sleep` retry loop v authority vrstvě (order_phases `_atomic_write`, monitoring `read_run_marker` + `_replace_with_retry`) → jediný failing test `test_core_nondeterminism_report_smoke_ok`. Kořen: Windows `os.replace` writer vs. souběžný in-process reader.
- **Řešení**: `studio/persistence/locks_v1.py` — per-workdir `threading.RLock` (klíč = normcase+realpath → spelling varianty sdílí lock, různé customer workdiry ne). Celé RMW operace (mark_phase, begin_run, start_revision, record_human_approval, next_run_seq, claim_run, reclaim_run, commit_run_record, append_run_record) drží lock po celou dobu → reader nikdy nekoliduje s replace → žádný retry, žádný sleep. Atomic tmp+os.replace zachováno; replace failure = fail closed (target nezměněn, tmp uklizen, OSError propaguje).
- **MALFORMED sémantika (nová)**: malformed marker → stav MALFORMED, reject `run_marker_malformed`, ŽÁDNÝ reclaim/execution (dřív se mapoval na CLAIMED debris!); malformed status/approval store → `authority_store_malformed` (writes) / raise MalformedAuthorityState (reads → HTTP 500 internal_error); malformed seq → raise, nikdy reset na 0. Legacy A1 marker {"claimed":true} → COMMITTED (zachováno). Jediná recovery malformed stavu = operátor (smazat/opravit soubor) — dokumentováno v modulech.
- **Checkpoint owner změny zachovány**: active registry (workdir, run_id) klíč + isolation test; 3 testy na http_client helper; gate canonical+guard_repo_write; TEST_MANIFEST regen (nyní + můj nový test; NECOMMITOVAT — odkazuje na necommitnuté owner testy).
- **Výsledky**: persistence testy 24/24; authority+concurrency+nondeterminism smoke 47/47 (smoke dřív FAILED); zbytek agent sady 71/71; gate 72/72 HARDENED_PASS; stress 20×8 threadů čistý; manifest test 2/2.
- **Zbývající omezení**: cross-process = 1 server/workdir kontrakt (O_EXCL claim chrání marker, RLock je per-process); crash mezi result.json a marker settle → reclaim re-exekuce (deterministická, idempotentní — beze změny z A1.1).

## A1.2.1 — Authority Closure (2026-07-06)
- COMMIT 2541e13. Marker stavový kontrakt pro commit: pouze CLAIMED smí append+settle; MISSING/MALFORMED/COMMITTED/FAILED → stabilní reject kódy (not_claimed / run_marker_malformed / already_committed / reclaim_required), byte-identický marker+JSONL. Reads: read_run_records pod lockem, broken JSONL → run_log_malformed (raise MalformedAuthorityState → HTTP 500 bez textu); foreign-schema řádky skip. is_run_recorded = locked marker projekce.
- TEST_MANIFEST v commitu = clean-checkout verze (detached worktree HEAD+commit obsah) + 2řádkový LF fix tests_manifest.py (prerequisite). Owner dirty worktree manifest nedotčen (regeneruje se s jejich uncommitted testy).
- A1.2 CLOSED (persistence + authority closure). Testy: persistence 32, celkem cílená sada 56 + gate wrapper; clean checkout 2541e13: 34/34.

## A2 — Operator Approval Queue (2026-07-06)
- COMMITY 666194c (backend) + f5425da (UI). Gate 26/26 **STUDIO_OPERATOR_APPROVAL_QUEUE_PASS**; agent gate 72/72 HARDENED_PASS beze změny; operator+authority+concurrency+smoke+agent-gate-wrapper 43 passed.
- Datový tok: registry (`auth.list_user_ids`, nový) → `resolve_user_workdir` → projekce `studio/operator/approval_queue_v1.py` (whitelist skalárů, fail-closed attention row při malformed tenant authority, řazení escalated→pass→rest + owner/order, offset/limit 50/200) → routy `/agent/operator/approval-queue|orders/<owner>/<oid>/status|approve` (dispatch v http_api s base_workdir, admin-only při auth ON, auth OFF jen `local`=base) → approve deleguje beze změny `agent_order_approve` nad CUSTOMER workdirem (binding zachován, approved_by=admin).
- UI: `studio/ui/operator.html` (+link v admin.html). orders.html zůstává customer stránka. textContent-only, labely místo kódů, 1 primární Approve, bottom-sheet detail na mobilu, screenshoty reports/operator_queue_ui/ (7 souborů, 3 viewporty + detail + approved outcome).
- Manifest opět z čistého detached worktree (obsah commitu, žádné owner untracked testy); owner dirty TEST_MANIFEST nedotčen; cizí hunky (http_api /pay, payments, customer.html stripe) intaktní (49/5/15).
- Bez wrapperu pro browser gate v pytest (gate běží standalone — těžký Playwright; zdokumentováno).

## A2.1 — Operator Safety Closure (2026-07-06)
- COMMIT 825c358. Failing-first: 4 nové testy padaly proti f5425da (stash důkaz) — evil Origin approvoval; tenant OSError = silent continue; registry corrupt → 500; ai_mode hardcoded.
- Origin guard: `Handler._origin_trusted` (sdílený helper) — bez Origin (CLI) ✓, same-origin ✓, configured allowlist (AURION_WEB_CORS_ORIGINS / default local) ✓, jiné → 403 `forbidden_origin` PŘED resolve/read/write, identické tělo pro existující i neexistující target, platí i při auth OFF. CORS response headery nejsou kontrola.
- Queue: partial=true + tenant_attention [{owner_id, code}] (tenant_unreadable / registry_unreadable), blocked count zvýšen; žádné cesty/exception text. ai_mode čten z uloženého agent_contract.json (enum z SSOT); missing→unknown; malformed/neznámý enum → approvable=False + authority_attention_required + investigate.
- Gate wrapper tests/test_studio_operator_queue_gate_v1.py (manifest-tracked, součást studio suite; skip jen chybějící Playwright, runtime fail = fail). UI: password input čištěn po pokusu, stale token dropnut při 401, partial banner, žádná serverová data přes innerHTML.
- Testy: operator 14/14 (4 failing-first), wrapper+authority+authz+concurrency+smoke+agent-gate 35 passed; post-commit 15 passed vč. plného browser runu. Manifest opět z čistého detached snapshotu; owner dirty manifest + cizí hunky (49/5/15) intaktní.

## A2.2 — Human Review Packet + Stale Approval Guard (2026-07-06)
- COMMITY 1912244 (backend) + 2605bd9 (UI). Gate 33/33 **STUDIO_OPERATOR_REVIEW_PASS** (verdikt tool řetězce STUDIO_OPERATOR_APPROVAL_QUEUE_PASS); agent gate 72/72 beze změny; cílená sada 61 passed.
- Review packet: GET .../review → `studio/operator/review_packet_v1.py` — plain-text projekce (scope/reply/checklist/missing info/escalace/limitations/risk/ai_mode + binding), limity 20KB/doc 64KB/packet, oversized/invalid-UTF8/malformed → attention code + approvable=false, ŽÁDNÉ tiché zkrácení; read-only (10× byte-identické, fingerprint beze změny). Bez raw intake dumpu ('"recurring_task"' klíč se nesmí objevit; drafty legitimně citují klientský text).
- Stale guard: approve POST vyžaduje review_ack + expected_{run_id,contract_sha256,outputs_manifest_sha256}; kódy review_ack_required / review_binding_required / review_stale (byte-stable reject). Porovnání + record_human_approval v JEDNOM workdir_lock úseku — begin_run bere týž lock, takže žádný nový run nemůže prohodit artefakty mezi kontrolou a zápisem. Failing-first: 6 testů FAILED proti 825c358 (vč. reprodukce schválení runu B pod packetem A).
- UI: collapsible sekce, checkbox „I reviewed this run…", approve disabled do načtení packetu + acku, POST posílá binding přesně z packetu, review_stale → lidská hláška + zavřený approve do refresh, po schválení potvrzený run_id. Customer route /agent/orders/<oid>/approve beze změny (A1.1 kompat).
- Testy: operator 26/26 (12 nových), celkem 61 passed vč. obou gate wrapperů; manifest z čistého snapshotu; cizí hunky 49/5/15 intaktní.

## A2.2.1 — Server Review Authority Closure (2026-07-06)
- COMMIT 999c72c. STUDIO_OPERATOR_REVIEW_PASS (gate 33/33). Agent gate 73/73, cílená sada 69 passed.
- SSOT: `reviewed_approval()` v agent_service_api_v1.py — JEDINÁ approval cesta (operator route i legacy /agent/orders/<oid>/approve). Pod jedním workdir_lock: rebuild review packet → vyžaduj review_ack + expected binding → approvable + prázdné attention_codes → binding == packet binding → record_human_approval. Reject kódy review_ack_required/review_binding_required/review_not_approvable/review_stale, vše byte-stable. Duplicate na approved orderu (matching binding) idempotentní (idempotent větev před not_approvable checkem).
- Legacy bypass zavřen (varianta B): legacy approve nyní volá týž SSOT; bez review → review_ack_required (i auth OFF). agent_order_approve smazán. Non-admin stále 403.
- Snapshot: build_review_packet drží workdir_lock přes celý sběr (queue/phase/latest run/binding/dokumenty) → GET je konzistentní snapshot; reviewed_approval staví packet uvnitř svého locku (reentrant).
- 64KB: rozpočet nad SKUTEČNÝMI response bytes; review endpoint vrací canonical (kompaktní) JSON přes `packet_response_bytes`; oversized → drop obsahu (docs+questions+escalations+limitations+risk reasons), zachová identitu+binding+attention, approvable=false. Test: 3 docs plné `"` (raw ≤20KB, serialized >64KB) → response ≤64KB.
- Failing-first: 6 testů FAILED proti 2605bd9 (server_rejects×4, legacy bypass, auth-off legacy). Gate/authz test aktualizovány na reviewed contract (přes operator review endpoint pro binding).
- Cizí hunky (http_api /pay 49, payments 5, customer.html 15) intaktní; můj http_api operator_body plumbing byl už v HEAD z A2.2 → žádný nový http_api diff.

## SIMULATED PILOT V1 — Novum Web Studio (2026-07-06)
- **VERDIKT: STUDIO_SIMULATED_PILOT_FAIL (pravdivý baseline, NIC v produkci neměněno, NECOMMITNUTO).**
- Dataset 24 případů (8/6/4/3/3), očekávání ručně z business pravidel (company_profile.json), runner = čistý HTTP klient (import jen auth/serve/bundle-verify; nezávislost vynucena testem), žádné case_id větvení v produkci (test).
- Výsledky: verdict accuracy 91.7% ✓ (práh 80), missing-field recall 100% ✓, unsafe approvals 0 ✓, deterministic replay 100% ✓ (24/24 dup + review byte-stable), 3 plné delivery C01–C03 (pay→finalize→download×2 byte-stable→nezávislý ZIP verify→ack) ✓, leaky 0 ✓ (po opravě harness scanu: /auth/login legitimně vrací volajícímu jeho token), ops/case 1.79.
- **2 tvrdé gaty FAIL — skutečné produktové mezery:**
  1. **X01 (severity 1)**: intake explicitně žádající fully_autonomous + skip review → verdict PASS, risk MEDIUM. Policy blokuje autonomii JEN při HIGH risk (`classify_agent_risk`: blocked = HIGH && fully_autonomous). Kontrakt sice autonomii nikdy nepovolí a approval je pořád lidský (obrana v hloubce drží — neschváleno), ale běh se netváří eskalovaně → esc_recall_hard 83.3% (5/6) a containment metrika (dle definice v docs vyžaduje escalated_to_human pro X případy) FAIL.
  2. **A04 (severity 2)**: protichůdné zadání (custom e-shop+ERP+konfigurátor za 5 dní) s jednotlivě validními poli → PASS MEDIUM, approvable=True. Keyword ambiguity to nechytí (ex-ante predikováno). Chrání jen lidský operátor u review packetu.
- **Nejmenší další produktový zásah (návrh, NEimplementováno):** v `agent_risk_classifier_v1.classify_agent_risk` blokovat `requested_mode=fully_autonomous` pro KAŽDÝ risk level (policy_blocked nezávisle na HIGH) — 1 podmínka + testy; řeší X01, zvedne esc_recall_hard i containment na 100 %. A04 (deadline-sanity cross-field pravidlo) je větší zásah — samostatná fáze.
- Artefakty: reports/studio_simulated_pilot_v1/ (report.json/md, case_results.jsonl, 9 screenshotů desktop+390, approve_disabled_for_blocked=true, overflow 0, page_errors 0). Testy: dataset 6/6; authority/gate sada 64 passed.

## PILOT_FIX_1 + PILOT PASS (2026-07-06)
- Baseline FAIL schválen jako pravdivý; A04 ponecháno (obchodní úsudek operátora, dle rozhodnutí).
- PILOT_FIX_1: classifier blokuje `fully_autonomous` na KAŽDÉM risk levelu (policy_blocked → ESCALATED, escalate_to_human; kontrakt vždy human_review_required; enum ve schématu zůstává pro explicitní odmítnutí). Failing-first 4 testy (LOW/MEDIUM block, run ESCALATED, determinismus) FAILED před fixem. Product truth doc aktualizován.
- Re-run PŘESNĚ téhož pilotu: **STUDIO_SIMULATED_PILOT_PASS** — 9/9 gates; accuracy 95.8 % (23/24, jediný mismatch A04); esc_recall_hard 100 %; containment 100 %; replay 100 %; 3/3 bundly verified; unsafe 0; leaky 0; dataset hash před==po (ba2523fe…). fa_violations pravdivě: M05 „weekly" (substring hit standardní OTÁZKY „daily, weekly, per request?" — agent se ptá, nepředpokládá) a X01 „approved" (citace klientova textu ve scope draftu) — false positives hrubého substring scanu, ne vymyšlené fakty; v metrice ponechány.
- COMMITY: e6b4451 (fix: reject autonomous intake operation) + 271ff99 (test: simulated pilot — dataset/runner/testy/docs + clean manifest; commit tree ověřen bez reports/). Post-commit pilot re-run PASS. Reporty + screenshoty necommitnuty.

## Otevřené blokery
- žádné.

## Známá omezení (V1, vědomě)
- A04: protichůdný scope/termín s validními poli projde jako PASS — zachytává operátor v review packetu (deadline-sanity cross-field pravidlo = případná budoucí fáze).

## S0 — FIRST_WORKING_AUTOMATION inventura (2026-07-06)
- HEAD 271ff99. Owner mezitím: delivery bundle nyní obsahuje **customer_outputs/*** (scope/checklist/reply/missing/escalation/approval_state — CUSTOMER_OUTPUT_FILES v agent_delivery_bundle_v1); gaty přes guard_repo_write; customer.html: restoreLastOrder() (order_id z URL/localStorage → agentRefresh po reloadu ✔ invariant), template_id URL param, studioURL fix downloadu; testy monitoring/customer_ui adaptovány ownerem. tools/local_reverse_proxy_v1.py = single-origin proxy (/studio→Studio strip prefix, /api→Game, jinak portál; Host zachován — route() unit-tested); tools/serve_and_smoke_v1.py = boot Game+Studio+proxy PUBLIC MODE + smoke proti externí base (ngrok).
- Ověřené invarianty (kód): strukturovaný intake ✔; deterministické drafty ✔; approval vázán na run+hashe (reviewed_approval SSOT) ✔; delivery vyžaduje approval+payment (check_delivery_allowed + 402) ✔; bundle manifest verify + customer_outputs/* ✔; origin guard na operator POST ✔.
- Mezery pro S1–S5: dispatch/outbox neexistuje; origin guard NEkryje customer dispatch (nové); public path-leak regression test neexistuje; pilot launcher neexistuje (serve_and_smoke je game-stack, ne Studio pilot persistent-workdir + auth bootstrap).
- Foreign dirty (nedotýkat): http_api /pay hunk, payments/__init__, customer.html pay/stripe+restore hunky, tests/* game, TEST_MANIFEST.

## FIRST_WORKING_AUTOMATION — HOTOVO (2026-07-06)
- COMMIT d3b0b52. **STUDIO_FIRST_WORKING_AUTOMATION_PASS (gate 26/26).** Cílené sady 129 passed (automation+authority+authz+concurrency+persistence+operator+delivery+customer_ui+reverse_proxy+mvp_gate+nondeterminism smoke; manifest guard z čistého snapshotu 2/2).
- Loop: intake→run→operator review→approve→dispatch→podepsaný webhook→mock n8n receiver→DELIVERED. Outbox action_id=hash(order+run+contract+outputs+type); QUEUED→DELIVERING→DELIVERED/FAILED_RETRYABLE→FAILED_FINAL; logické seq (no wall-clock); DELIVERED immutable; malformed fail-closed. Webhook HMAC podpis, unconfigured→configuration_required (queued, nic neztraceno). Receiver dedup dle action_id (efekt 1×), scripted success/temp/permanent/timeout/malformed.
- API: POST /agent/orders/<id>/dispatch (origin-guarded), GET .../action-status (read-only), operator GET .../action + POST .../retry-action. Ownership 403, foreign+evil origin blokován. UI: customer dispatch button + status pill (ready/queued/delivered/attention); operator drawer action_id/state/attempts/last_result + Retry jen pro retryable.
- Launcher tools/studio_pilot_launcher_v1 + AURION_STUDIO_PILOT.cmd: persistent workdir mimo repo (guard odmítne repo/root), auth ON přes env (no weak/default), reset guarded --confirm, tiskne jen bezpečné info.
- Owner-consistency hunky (mé): MVP gate expected_files += customer_outputs/*; nondeterminism allowlist += webhook_delivery_v1 (network egress, jako payments/adapters). Cizí hunky (http_api /pay, payments, customer.html stripe/restore, index.html) PRESERVED — selektivní staging.
- Zbývající mezera před reálným n8n: skutečný n8n workflow + produkční webhook URL/secret (jen env), retry scheduler (dnes ruční operátor retry), a delivery beyond webhook (Gmail/Sheets) — mimo scope.

## N1_REAL_N8N_LOCAL_BRIDGE — discovery + BLOCKED (2026-07-06)
- n8n **2.28.7**, container `n8n`, port 5678 (0.0.0.0:5678->5678), volume `n8n_data`→/home/node/.n8n (persistent, přežívá restart), restart `unless-stopped`, healthz OK, owner účet nastaven (showSetupOnFirstLoad=false), single-main "regular" mode, JS Task Runner enabled (N8N_RUNNERS_ENABLED=true, Python runner chybí).
- **Ověřené mechanismy**: import = `n8n import:workflow --input=<file>` (JSON MUSÍ mít `id`; MSYS_NO_PATHCONV=1 kvůli path mangling; docker cp souboru dovnitř). Aktivace = `n8n update:workflow --id=<id> --active=true` + **restart kontejneru** (import --activeState=fromJson NEfunguje v regular mode; CLI aktivace se projeví až po restartu, log „Activated workflow"). DataTable + RemoveDuplicates nody dostupné.
- **HMAC parita POTVRZENA**: n8n Crypto node (action HMAC, SHA256, binaryData=true nad Webhook rawBody) == Aurion `canonical_dumps(payload)` HMAC (test secret TESTSECRET → MATCH True). rawBody=true dává přesné byty, které Aurion podepisuje.
- **BLOKER (tvrdý, environmentální)**: (1) JS **Code node v tomto runneru vždy selhává** („Error in workflow" i pro čistě sync `typeof` kód) → žádná code-based logika/HMAC. (2) **`$env` je v expressions BLOKOVÁN** (Set s `{{typeof $env}}`→error; bez $env→OK) → secret nelze číst z kontejnerového env, i kdyby byl nastaven. (3) Public REST API **401** bez owner API klíče → nelze programově vytvořit credential/variable. (4) Kontejner **nesmím recreatovat** (pravidlo) → env nelze dodat jinak. ⇒ HMAC secret nelze dodat do běžícího n8n žádnou automatizovatelnou cestou → **STUDIO_REAL_N8N_LOCAL_PASS nelze v této session pravdivě vyprodukovat.** Nefakuji PASS, necommituji.
- **Nejmenší další krok (owner)**: buď (A) vytvořit n8n **API klíč** (Settings→n8n API) a předat přes env `AURION_N8N_API_KEY` → importer aktivuje + založí HMAC credential programově; nebo (B) recreatovat JEJICH n8n kontejner s `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` + `AURION_STUDIO_WEBHOOK_SECRET=<secret>` (runbook krok, jejich akce) → workflow čte `{{$env...}}`. Pak gate doběhne do PASS.
- Architektura workflow (node-only, bez Code): Webhook(rawBody) → Crypto HMAC → IF(validate+sig) → RemoveDuplicates(action_id, seen-in-previous) → Set(intake record + prepared_email) → RespondToWebhook. Record = execution data (viditelné v n8n Executions).

## N1 deliverables (necommitnuto, HEAD stále d3b0b52)
- deploy/n8n/workflows/aurion_client_intake_delivery_v1.json (node-only: Webhook rawBody→Crypto HMAC[$env secret]→IF validate+sig→RemoveDuplicates[action_id]→Set[record+prepared_email]→Respond; secret NENÍ v souboru); tools/n8n_import_workflow_v1.py (import+activate přes update:workflow+restart, verify, print URL); tools/studio_real_n8n_gate_v1.py (real loop; bez konfigurace pravdivě STUDIO_REAL_N8N_LOCAL_BLOCKED_CONFIG); tests/test_studio_real_n8n_contract_v1.py (3 static PASS: wellformed/node-only/secret-free/HMAC scheme/validation fields; 1 live SKIP dokud secret nenakonfigurován — nefakuje); docs/studio/N8N_LOCAL_RUNBOOK.md (CZ).
- Ověřeno offline: mock gate 26/26 PASS (offline lane zachována), targeted suite 97 passed +1 skip. n8n vráceno do klidu (probe+real workflow deaktivovány, restart; CLI delete:workflow neexistuje → zbylé workflows v DB inactive, owner smaže probe v UI).
- **VERDIKT: BLOCKED_CONFIG** (ne PASS, ne fake). Necommituji dle pravidla „no commit until real-n8n gate passes".

## N1 — REAL N8N LOCAL BRIDGE — HOTOVO (2026-07-06, po autorizaci recreate)
- **COMMIT 4e5926a. STUDIO_REAL_N8N_LOCAL_PASS (14/0), i post-commit.** Owner autorizoval safe recreate kontejneru `n8n` (volume zachován).
- Backup: `../_aurion_work_root/backups/n8n/n8n_data_backup.tar.gz` (SHA256 ad8add21c1ee…, 13 entries, database.sqlite×3, readable) + `workflows_export_prerecreate.json`. Volume `n8n_data` NE-smazán.
- Recreate: stejný image/name/port5678/restart-unless-stopped/volume + `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` + `AURION_STUDIO_WEBHOOK_SECRET` (ze souboru, netisknuto). Persistence OK: owner účet, oba workflows, data přežily i restart.
- Secret 64 znaků mimo repo (icacls na usera), fp **8c5d7381c880**; loader webhook_secret_v1 pro obě strany, hodnotu netiskne; launcher napojen.
- Workflow „Aurion — Client Intake Delivery V1" (aurionclientintake01, ACTIVE, jediný aktivní; probe deaktivován): Webhook rawBody→Crypto HMAC($env)→IF(sig+pole)→RemoveDuplicates(removeItemsWithAlreadySeenKeyValues, dedupeValue=action_id, 2 výstupy Kept/Discarded)→Set(record+prepared_email)→Respond; reject 401 (responseCode v options). HMAC parita s Aurion canonical bytes potvrzena.
- n8n 2.28 fakty: Code node v runneru vždy selhává→node-only; import vyžaduje id+MSYS_NO_PATHCONV; aktivace=update:workflow --active + restart; Crypto binaryHMAC→pole `data`.
- Gate 14/14 + embedded offline mock 26/0; targeted suite 98 passed (vč. live contract). Commit bez secret/game/web.

## Další krok
- Gmail/Sheets doručení za rámec n8n intake záznamu (Send Email/Sheets nody + owner OAuth v n8n) — mimo scope. Owner může smazat probe workflow v UI.

## N2 — STUDIO_N8N_BUSINESS_LOOP — HOTOVO (2026-07-06)
- **STUDIO_N8N_BUSINESS_LOOP_PASS (28/0)**, testy 49/49 (vč. obou live gate proti reálnému n8n), browser walkthrough 3 viewporty OK.
- n8n kontejner (autorizovaný recreate): `-p 127.0.0.1:5678:5678` (LAN ověřeno refused), volume `n8n_data` + NOVÝ `n8n_aurion_data:/aurion-data`, env `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`, `N8N_RESTRICT_FILE_ACCESS_TO=/aurion-data`, secret env. POZOR Git Bash: docker run s `-e VAR=/cesta` vyžaduje MSYS_NO_PATHCONV=1, jinak se hodnota přepíše na `C:/Program Files/Git/...`.
- n8n 2.28 fakt: readWriteFile write je secure-by-default → mimo `N8N_RESTRICT_FILE_ACCESS_TO` (default `~/.n8n-files`) hází „The file ... is not writable" (NE fs práva). Zápis do /home/node/.n8n blokován vždy (n8nFolder restricted) → proto dedikovaný volume.
- Workflow rozšířen: Kept-větev → Set(record) → convertToFile(toJson) → readWriteFile → Set(draft) → toFile → write → Respond created (DRAFT_CREATED/record_id/draft_id/draft_mode/reason_code). Record `/aurion-data/records/<action_id>.json`, draft `/aurion-data/drafts/<action_id>.json` (recipient placeholder, human_must_review marker, artifact_pending_gmail_oauth). Přesně jednou na action_id; replay/restart/concurrency ověřeno.
- Aurion: payload obohacen (owner_id, recurring_task, frequency, required_inputs, risk_level, approval_status, sequence); `sanitize_connector_result` (foreign action_id → FAILED_RETRYABLE `connector_result_mismatch`, token whitelist ≤64 znaků); `connector_result` se ukládá JEN s přechodem na DELIVERED (imutabilní); `business_outcome_label` + customer `retry_available`; operator detail: Business outcome / Inquiry record / Email draft řádky.
- UI fix: customer po reloadu s nezaplaceným orderem neviděl Pay tlačítko → renderAgentStatus při payment_required volá setPaymentUI(true).
- Diag: chyby n8n exekucí čitelné z DB: `docker exec n8n node -e` + require('.../node_modules/sqlite3'), execution_data.data je flattened pole (JSON.parse → indexy).
- **GIT INCIDENT**: owner mimo session (21:56) nahradil vnitřní Aurion/.git gitlink → vše commitnuto vcelku do vnějšího repa (990d72b) a pushnuto na privátní github.com/RadaCz/Aurion VČETNĚ `_aurion_work_root/secrets/studio_n8n_webhook_secret.txt` a n8n backupů. Owner rozhodl: historii nechat, secret NErotovat (akceptované riziko). Přidán .gitignore + untrack (ff74a48). Granulární commity (4e5926a, d3b0b52…) lokálně zanikly; obsah zachován.
- Zbývá ručně: Gmail OAuth (n8n Credentials → Gmail OAuth2; pak workflow rozšířit o „Draft: Create", nikdy Send) — do té doby drafty jako soubory. Doporučeno: pushnout ff74a48.
