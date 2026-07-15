<!-- MIRROR — auto-copied from .agents/fable/STUDIO_WORKLOG.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/STUDIO_WORKLOG.md (gitignored) -->

# STUDIO WORKLOG

## 2026-07-06 (A2 operator queue)
- Discovery → docs/studio/STUDIO_OPERATOR_QUEUE_V1.md. Klíčové: operator dispatch musí sedět na base_workdir (před per-user rewritem); owner jen z registry; žádný FS scan.
- Failing-first gate odhalil 2 vlastní chyby testu (ne produktu): page.content() matchoval label-konstanty ve vlastním <script> → čti innerText; očekávaný 403 z customer-refusal flow loguje browser jako resource error → filtrovat jen 403/401.
- Backend testy 9/9, browser gate 26/26 PASS, cílená sada 43 passed. Commity 666194c + f5425da. Post-commit oba gaty PASS.

## 2026-07-06 (A1.2.1 authority closure)
- Failing-first: 3 nové testy padaly proti a1a33f0 (stash důkaz) — commit bez claimu appendoval; double commit = 2 log řádky; broken JSONL řádek tiše přeskočen (mohl resurrectnout starší run jako latest).
- Fix: commit_run_record vyžaduje CLAIMED (MISSING→not_claimed, MALFORMED→run_marker_malformed, COMMITTED→already_committed, FAILED→reclaim_required; reject = byte-identický marker i JSONL); read_run_records celé pod lockem + broken line → raise run_log_malformed (foreign-schema řádky se skipují — forward compat); is_run_recorded přes locked marker projekci.
- Manifest: vygenerován v detached worktree (HEAD + moje soubory), NE z dirty stromu. Kořen CRLF problému: committed tests_manifest.py psal write_text (platform newline) — owner's 2řádkový LF fix zahrnut do commitu jako prerequisite (jediná výjimka z "jen vlastní hunky", zdokumentováno v commit message). Důkazy: manifest LF, obsahuje persistence test, 0 uncommitted owner testů, guard 2/2 v čistém checkoutu 2541e13; owner worktree TEST_MANIFEST zůstal dirty (jejich verze nedotčena).
- COMMIT 2541e13 „fix(studio): enforce claimed run commits". Post-commit: 56 cílených testů + gate wrapper zelené; clean checkout 34/34.

## 2026-07-06 (A1.2 persistence closure)
- COMMIT a1a33f0 „fix(studio): make agent persistence deterministic" (7 souborů, +745/−262). Obsahuje i checkpoint owner změny v client_intake_agent (workdir-scoped registry) a isolation test.
- Post-commit: nondeterminism smoke + authority + concurrency 23/23; gate 72/72 HARDENED_PASS. STUDIO_DETERMINISTIC_PERSISTENCE_PASS.
- Necommitnuté (owner, ponechat): gate canonical/guard hunky, 3 testy na http_client, TEST_MANIFEST (odkazuje na necommitnuté owner testy), cizí payment/stripe hunky.

## 2026-07-06 (A1.1 hardening)
- Start A1.1: approval binding, claim-first runner, autoritativní fáze + revize, register fix, versioned run identity, finalize/GET split, failure injection. Task chip pro register bug dismissnut (fixuji zde).
- Failing-first repro (před opravou, scratchpad repro_a11.py): (1) bundle B postaven pod approvalem A; (2) crash před log commitem → outputs+fáze AWAITING bez claimu a logu; (3) run po APPROVED tiše PASS; (4) register 500 + leak „unexpected keyword argument 'roles'"; (5) GET bundle mutoval workdir (build+BUILT/VERIFIED/DOWNLOADED při čtení).
- Nové defekty nalezené během A1.1 (gate/stress): (6) compute_run_id v2 mi vypadl order_id → cross-order kolize run_id (stored result cizí objednávky) — chyceno gate checkem bind_approved, opraveno + test order-scoped identity; (7) Windows PermissionError: os.replace writeru vs. souběžné čtení status/marker souborů → falešné AGENT_RUN_FAILED a retry-smyčka 3 commitů — opraveno retry v _atomic_write/_write_marker/next_run_seq + retry čtení markeru; admission (marker+registry+claim) sjednocena pod jeden lock (race čerstvý claim vs. stale-reclaim).
- Recovery healing: crash po zápisu approvalu před phase write → idempotentní re-approve doléčí fázi (kind=approval_recovery v audit logu).
- Výsledek: gate 72/72 STUDIO_AGENT_SERVICE_MVP_HARDENED_PASS; agent testy 92 passed; stress 20×8 threadů čistý.
- Trade-off zdokumentován (agent_service_api docstring): DOWNLOADED je explicitní klientský ack (POST /downloaded), ne side effect GETu.

## 2026-07-05
- P0: inventura hotová (viz STUDIO_STATE.md). Klíčové: order authority = workdir files + order_lifecycle monotonic stages; auth = per-user workdir; bundle vzor = receipt_bundle_v1 (fixed ZIP dt); catalog testy nefreezují počty; http_api.py + customer.html mají cizí dirty hunky.
- COMMITY: 13085c4 (backend slice, 37 souborů, jen vlastní http_api hunky), 7f28c31 (customer.html agent karta + responsive fix, jen vlastní hunky). Cizí dirty hunky (http_api /pay, payments/__init__, customer.html stripe) ponechány unstaged beze změny. Testy: 284 studio passed; gate 47/47 PASS po commitech.
- P1–P10 implementováno. Smoke HTTP flow zelený na 1. pokus až na byte-stability downloadu (run_evidence obsahoval mutující phase → odstraněno + reuse ověřeného ZIPu). Gate 47/47 PASS. Testy 67 passed. UI browser test odhalil PŘEDEXISTUJÍCÍ mobile overflow (široké selecty) → fix max-width:100%. /studio prefix v UI mimo port 8080 řešen v testu route-rewritem (produkčně jde přes portal proxy). /auth/register endpoint v http_api volá register_user s neexistujícím roles= kwargem (cizí latentní bug, neopravováno — gate používá create_user + /auth/login).
