<!-- MIRROR — auto-copied from .agents/fable/STUDIO_PLAN.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/STUDIO_PLAN.md (gitignored) -->

# STUDIO PLAN — SIMULATED PILOT V1 (aktuální)

Základ: 999c72c (A2.2.1 CLOSED). Produktová validace, ŽÁDNÉ úpravy produkce.
- [ ] Dataset Novum Web Studio: 24 případů (8 pass / 6 missing / 4 ambiguous / 3 high-risk / 3 adversarial), očekávání ručně dle obchodních pravidel
- [ ] Runner tools/studio_simulated_pilot_v1.py — čistý HTTP klient (žádné importy classifieru/agenta), fresh workdir, auth ON (novum + operator)
- [ ] Baseline běh → metriky → PRAVDIVÝ verdikt (FAIL = seřadit mezery, nefixovat)
- [ ] 3 plné delivery (ack+binding→approve→pay→finalize→download→verify→ack)
- [ ] Browser evidence (representativní cesta, desktop+390)
- [ ] Testy: dataset schema, nezávislost očekávání, no case_id branching v produkci, replay
- [ ] Reporty do reports/studio_simulated_pilot_v1/ (necommitovat)
- Predikované mezery (ex-ante, poctivě): A04 (kontradikce bez marker slov) agent pravděpodobně PASSne → očekávaná ztráta verdict accuracy ~1 případ; out-of-scope-benign detekce neexistuje (do datasetu nedávám, zapíšu do report gaps)

# STUDIO PLAN — A1.1 Approval, Run and Delivery Authority Hardening

Základ: commity 13085c4 + 7f28c31 (A1 slice, gate 47/47 PASS).

- [x] Failing-first reprodukce všech 5 defektů (scratchpad repro_a11.py, výstupy ve WORKLOGu)
- [x] P0.1 approval vázán na run_id + contract_sha256 + outputs_manifest_sha256; delivery vyžaduje přesnou shodu
- [x] P0.2 claim PŘED side effects; CLAIMED→COMMITTED|FAILED; in-progress/duplicate; deterministický reclaim; 8 souběžných → 1 sada outputů + 1 committed log (stress 20 trialů)
- [x] P0.3 mark_phase autoritativní (fail closed); start_revision + revision number + void approval + audit (agent_phase_audit.jsonl); begin_run = jediný auditovaný iteration reset pod APPROVED
- [x] P0.4 /auth/register deferuje na auth.register_user; bootstrap admin / invite 403 / duplicate 400; žádný exception text
- [x] P1.1 compute_run_id: agent_id + order_id + impl v2 + contract v1 + normalized intake + mode + revision; expected_output.json regenerován (run_id 2ac6d6e74d2dff97)
- [x] P1.2 POST /finalize; GET /bundle čisté čtení (10× byte-identické, workdir fingerprint beze změny); POST /downloaded ack; UI finalize→GET→ack
- [x] P1.3 failure injection (5 crash bodů) + healing approval-před-phase + Windows PermissionError retry hardening
- [x] Testy: test_agent_authority_v1 (param), test_agent_concurrency_recovery_v1, test_studio_auth_register_v1; úpravy authz testu
- [x] Gate 72/72 → STUDIO_AGENT_SERVICE_MVP_HARDENED_PASS; agent testy 92 passed
- [x] pytest -k studio: 309 passed → selektivní staging → commity 9b4e4ee (core) + 74e05c7 (UI) → gate re-run po commitech 72/72 HARDENED_PASS
- A1.1 HOTOVO.
