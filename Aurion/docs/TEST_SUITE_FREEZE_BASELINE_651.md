# Test Suite Freeze — Baseline 651 (v29)

This repository contains a **frozen baseline** of 651 pytest tests.

Rules:
- Do not delete, relax, or rewrite existing invariants/tests.
- New tests may be added only as additive gates.
- Any failing of baseline tests is a release blocker.

Purpose:
- The baseline protects deterministic Core/Studio/Game invariants.
- New work should focus on **player-belief / trust** flows (human signal), not rewriting correctness proofs.
