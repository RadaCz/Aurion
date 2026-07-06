"""
AURION CANONICAL RUNNER v1.0 - Single Authoritative Entry Point

The ONE and ONLY way to run Aurion in production.
All other entry points are wrappers, not second truth.

Exit codes (MANDATORY):
0 = PASS
1 = FAIL SAFE (rollback)
2 = INCONCLUSIVE
3 = HARD FAIL
"""
import json
import logging
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List
import hashlib

logger = logging.getLogger(__name__)

# Exit codes
EXIT_PASS = 0
EXIT_FAIL_SAFE = 1
EXIT_INCONCLUSIVE = 2
EXIT_HARD_FAIL = 3


class CanonicalRunner:
    """
    Canonical Runner - Single authoritative entry point for Aurion
    
    Creates:
    - RUN_ID
    - work/runs/<RUN_ID>/
    - run_context.json
    - config_snapshot.json
    
    Supports modes:
    - --dry-run
    - --n-cycles N
    - --soak
    - --ci
    """
    
    def __init__(
        self,
        project_root: Path,
        target_repo: Optional[Path] = None,
        work_root: Optional[Path] = None
    ):
        """
        Args:
            project_root: Aurion runtime root (dist)
            target_repo: Target repository (where changes are applied)
            work_root: Work root directory
        """
        self.project_root = Path(project_root).resolve()
        self.target_repo = Path(target_repo).resolve() if target_repo else self.project_root
        if work_root:
            self.work_root = Path(work_root).resolve()
        else:
            from aurion.work.work_root import get_work_root
            self.work_root = get_work_root(self.project_root)
        self.work_root.mkdir(parents=True, exist_ok=True)
        
        # Create runs directory
        self.runs_dir = self.work_root / "runs"
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        
        # Run context (will be set in run())
        self.run_id: Optional[str] = None
        self.run_dir: Optional[Path] = None
        self.run_context: Dict[str, Any] = {}
        self.config_snapshot: Dict[str, Any] = {}
    
    def generate_run_id(self) -> str:
        """Generate unique RUN_ID"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid.uuid4())[:8]
        return f"run_{timestamp}_{unique_id}"
    
    def create_run_directory(self, run_id: str) -> Path:
        """Create work/runs/<RUN_ID>/ directory"""
        run_dir = self.runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_dir
    
    def save_run_context(self, context: Dict[str, Any]) -> None:
        """Save run_context.json"""
        if not self.run_dir:
            raise RuntimeError("Run directory not created")
        
        context_path = self.run_dir / "run_context.json"
        with open(context_path, 'w', encoding='utf-8') as f:
            json.dump(context, f, indent=2, ensure_ascii=False)
        logger.info(f"[RUNNER] Saved run context: {context_path}")
    
    def save_config_snapshot(self, config: Dict[str, Any]) -> None:
        """Save config_snapshot.json"""
        if not self.run_dir:
            raise RuntimeError("Run directory not created")
        
        config_path = self.run_dir / "config_snapshot.json"
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        logger.info(f"[RUNNER] Saved config snapshot: {config_path}")
    
    def run(
        self,
        mode: str = "normal",  # normal, dry-run, soak, ci
        n_cycles: Optional[int] = None,
        **kwargs
    ) -> int:
        """
        Run Aurion with canonical runner
        
        Args:
            mode: Run mode (normal, dry-run, soak, ci)
            n_cycles: Number of cycles to run (None = unlimited for soak, 1 for normal)
            **kwargs: Additional arguments for factory
                - override_core_lock: Core lock override token (CLI only, normalized to override_core_lock_token)
                - All other kwargs passed to run_factory_loop
        
        Returns:
            Exit code (0=PASS, 1=FAIL_SAFE, 2=INCONCLUSIVE, 3=HARD_FAIL)
        
        CONTRACT: override_core_lock
        - canonical_runner is the ONLY entry point that accepts override_core_lock from CLI
        - It normalizes override_core_lock → override_core_lock_token
        - It uses override_token for core lock violation checks (after factory run)
        - override_core_lock_token is NOT passed to run_factory_loop (factory doesn't need it)
        - This ensures core lock is a runner-level gate, not factory-level
        """
        # Generate RUN_ID
        self.run_id = self.generate_run_id()
        self.run_dir = self.create_run_directory(self.run_id)
        
        logger.info("=" * 60)
        logger.info("AURION CANONICAL RUNNER v1.0")
        logger.info(f"   RUN_ID: {self.run_id}")
        logger.info(f"   Run directory: {self.run_dir}")
        logger.info(f"   Mode: {mode}")
        logger.info(f"   Project root: {self.project_root}")
        logger.info(f"   Target repo: {self.target_repo}")
        logger.info("=" * 60)
        
        # Create run context
        self.run_context = {
            "run_id": self.run_id,
            "start_time": datetime.now().isoformat() + "Z",
            "mode": mode,
            "project_root": str(self.project_root),
            "target_repo": str(self.target_repo),
            "work_root": str(self.work_root),
            "n_cycles": n_cycles,
            "kwargs": kwargs
        }
        
        # Load and snapshot config
        from aurion.factory.config import load_factory_config
        config = load_factory_config(self.project_root / "factory.yaml")
        self.config_snapshot = config.copy()
        self.config_snapshot["snapshot_time"] = datetime.now().isoformat() + "Z"
        
        # Save initial context and config
        self.save_run_context(self.run_context)
        self.save_config_snapshot(self.config_snapshot)
        
        try:
            # Run factory based on mode
            if mode == "dry-run":
                return self._run_dry_run(n_cycles, **kwargs)
            elif mode == "soak":
                return self._run_soak(**kwargs)
            elif mode == "ci":
                return self._run_ci(**kwargs)
            else:
                return self._run_normal(n_cycles, **kwargs)
        
        except Exception as e:
            logger.exception(f"[RUNNER] Hard fail: {e}")
            self._update_run_context({"end_time": datetime.now().isoformat() + "Z", "exit_code": EXIT_HARD_FAIL, "failure_reason": str(e)})
            return EXIT_HARD_FAIL
    
    def _run_dry_run(self, n_cycles: Optional[int], **kwargs) -> int:
        """Run in dry-run mode (no changes applied)"""
        logger.info("[RUNNER] DRY-RUN mode: No changes will be applied")
        # TODO: Implement dry-run logic
        self._update_run_context({"end_time": datetime.now().isoformat() + "Z", "exit_code": EXIT_INCONCLUSIVE, "failure_reason": "Dry-run not yet implemented"})
        return EXIT_INCONCLUSIVE
    
    def _run_soak(self, **kwargs) -> int:
        """Run in soak mode (continuous until stop conditions)"""
        logger.info("[RUNNER] SOAK mode: Running with stop conditions")
        
        # Initialize hard stop tracker
        from aurion.factory.hard_stops import HardStopTracker
        hard_stop_tracker = HardStopTracker(self.work_root)
        
        # Get soak stop conditions
        max_cycles = kwargs.get("max_soak_cycles")
        max_time_hours = kwargs.get("max_soak_time_hours")
        max_consecutive_fails = kwargs.get("max_consecutive_fails")
        max_consecutive_inconclusive = kwargs.get("max_consecutive_inconclusive")
        
        cycle_count = 0
        while True:
            cycle_count += 1
            logger.info(f"[RUNNER] SOAK cycle {cycle_count}")
            
            # Run one cycle
            cycle_exit_code = self._run_normal(n_cycles=1, **{k: v for k, v in kwargs.items() if k not in ["max_soak_cycles", "max_soak_time_hours", "max_consecutive_fails", "max_consecutive_inconclusive"]})
            
            # Check soak stop conditions
            should_stop, stop_reason = hard_stop_tracker.check_soak_stop_conditions(
                exit_code=cycle_exit_code,
                max_cycles=max_cycles,
                max_time_hours=max_time_hours,
                max_consecutive_fails=max_consecutive_fails,
                max_consecutive_inconclusive=max_consecutive_inconclusive
            )
            
            if should_stop:
                logger.info(f"[RUNNER] SOAK stop condition met: {stop_reason}")
                stats = hard_stop_tracker.get_stats()
                self._update_run_context({
                    "end_time": datetime.now().isoformat() + "Z",
                    "exit_code": cycle_exit_code,
                    "soak_stop_reason": stop_reason,
                    "soak_stats": stats
                })
                return cycle_exit_code
        
        # Should never reach here
        return EXIT_HARD_FAIL
    
    def _run_ci(self, **kwargs) -> int:
        """Run in CI mode (single cycle, strict validation)"""
        logger.info("[RUNNER] CI mode: Single cycle with strict validation")
        from aurion.factory.factory import run_factory_loop
        result = run_factory_loop(
            work_root=self.work_root,
            project_root=self.project_root,
            target_repo=self.target_repo,
            once=True,
            **kwargs
        )
        # KROK 8: Use FactoryLoopResult
        exit_code = result.to_exit_code()
        self._update_run_context({"end_time": datetime.now().isoformat() + "Z", "exit_code": exit_code})
        return exit_code
    
    def _run_normal(self, n_cycles: Optional[int], **kwargs) -> int:
        """Run in normal mode"""
        # CONTRACT: override_core_lock
        # canonical_runner is the ONLY place that accepts override_core_lock from CLI
        # It normalizes it and uses it for core lock checks (not passed to factory)
        override_token = kwargs.get("override_core_lock")
        
        # Initialize Registry/Proof/Ledger directories (even if run fails)
        # This ensures work/contracts, work/proofs, work/ledger exist
        from aurion.work.registry import ContractRegistry, RunLedger
        from aurion.work.proof import ProofPackager
        
        # Initialize (this creates directories)
        registry = ContractRegistry(self.work_root)
        ledger = RunLedger(self.work_root)
        proof_packager = ProofPackager(self.work_root)
        
        # Verify directories exist
        assert (self.work_root / "contracts").exists(), "contracts directory must exist"
        assert (self.work_root / "proofs").exists(), "proofs directory must exist"
        assert (self.work_root / "ledger").exists(), "ledger directory must exist"
        
        # Initialize workspace jail
        from aurion.factory.workspace_jail import WorkspaceJail
        jail = WorkspaceJail(self.target_repo, self.work_root, self.project_root)
        
        # Initialize hard stop tracker
        from aurion.factory.hard_stops import HardStopTracker
        hard_stop_tracker = HardStopTracker(self.work_root)
        
        # Create snapshot before cycle
        snapshot_success, snapshot_id = jail.create_snapshot()
        if not snapshot_success:
            logger.warning(f"[RUNNER] Failed to create snapshot, continuing anyway")
        
        # Audit hygiene is handled in run() method before _run_normal is called
        
        # Seed products BEFORE goal selection (if backlog empty and seeding enabled)
        seed_products = kwargs.get("seed_products", True)  # Default: ON
        products_seeded = False
        if seed_products:
            from aurion.work.backlog import BacklogManager
            backlog = BacklogManager(self.work_root)
            next_item = backlog.get_next_work_item()
            
            if not next_item:
                # Backlog empty, attempt product seed
                try:
                    from aurion.products.seeder import seed_products as seed_products_func
                    products_spec_path = self.project_root / "aurion" / "products" / "products.json"
                    
                    # Only seed if products spec exists
                    if products_spec_path.exists():
                        seed_result = seed_products_func(
                            work_root=self.work_root,
                            products_spec_path=products_spec_path,
                            project_root=self.project_root,
                            max_items=10
                        )
                        if seed_result.items_seeded > 0:
                            logger.info(f"[RUNNER] Seeded {seed_result.items_seeded} items from products before goal selection")
                            products_seeded = True
                        else:
                            logger.debug(f"[RUNNER] Product seed produced 0 items (skipped: {seed_result.items_skipped})")
                    else:
                        logger.debug(f"[RUNNER] Products spec not found: {products_spec_path}")
                except Exception as e:
                    logger.warning(f"[RUNNER] Product seed failed before goal selection (continuing anyway): {e}")
        
        # Choose goal using policy (after potential seeding)
        from aurion.factory.goal_policy import choose_goal_source_policy
        goal_policy = kwargs.get("goal_policy", "mixed")
        goal_source, goal_id, goal_text, why_this_goal = choose_goal_source_policy(
            policy=goal_policy,
            project_root=self.project_root,
            work_root=self.work_root,
            contract_path=kwargs.get("contract_path")
        )
        
        # Update run context with goal
        self._update_run_context({
            "goal_source": goal_source,
            "goal_id": goal_id,
            "goal_text": goal_text,
            "why_this_goal": why_this_goal
        })
        
        # If no goal, only return INCONCLUSIVE if:
        # - seed_products is disabled OR
        # - products spec doesn't exist OR
        # - seeding produced 0 items (and backlog still empty)
        if not goal_source:
            # Defensive check: only INCONCLUSIVE if seeding couldn't help
            should_be_inconclusive = True
            if seed_products:
                products_spec_path = self.project_root / "aurion" / "products" / "products.json"
                if products_spec_path.exists() and not products_seeded:
                    # Spec exists but seeding didn't happen - might be in_progress or other issue
                    # Re-check backlog one more time
                    from aurion.work.backlog import BacklogManager
                    backlog = BacklogManager(self.work_root)
                    next_item = backlog.get_next_work_item()
                    if next_item:
                        # Found item after re-check, update goal
                        goal_source = "backlog"
                        goal_id = next_item.id
                        goal_text = next_item.goal
                        why_this_goal = "Found WorkItem after re-check"
                        should_be_inconclusive = False
                        self._update_run_context({
                            "goal_source": goal_source,
                            "goal_id": goal_id,
                            "goal_text": goal_text,
                            "why_this_goal": why_this_goal
                        })
            
            if should_be_inconclusive:
                logger.warning("[RUNNER] No goal available, returning INCONCLUSIVE")
            end_time = datetime.now().isoformat() + "Z"
            start_time = datetime.now().isoformat() + "Z"
            
            # Create proof even for INCONCLUSIVE
            try:
                from aurion.factory.proof import create_proof, compute_diff_summary, compute_git_diff_hash
                diff_summary = compute_diff_summary(self.target_repo)
                git_diff_hash = compute_git_diff_hash(self.target_repo)
                
                proof_path = create_proof(
                    run_id=self.run_id,
                    run_dir=self.run_dir,
                    goal_source="none",
                    goal_id=None,
                    goal_text="No goal available",
                    mode="normal",
                    diff_summary=diff_summary,
                    git_diff_hash=git_diff_hash,
                    exit_code=EXIT_INCONCLUSIVE,
                    failure_reason=why_this_goal or "No goal available",
                    start_time=start_time,
                    end_time=end_time
                )
                
                # Append to ledger
                from aurion.factory.ledger import append_to_ledger, compute_proof_hash
                ledger_dir = self.work_root / "ledger"
                proof_hash = compute_proof_hash(proof_path)
                
                if proof_hash and self.run_id:
                    append_to_ledger(
                        ledger_dir=ledger_dir,
                        run_id=self.run_id,
                        goal_id=None,
                        goal_source="none",
                        diff_hash=git_diff_hash,
                        test_summary={"passed": 0, "failed": 0, "total": 0},
                        proof_hash=proof_hash,
                        outcome="INCONCLUSIVE",
                        exit_code=EXIT_INCONCLUSIVE
                    )
            except Exception as e:
                logger.error(f"[RUNNER] Failed to create proof for INCONCLUSIVE: {e}")
            
            self._update_run_context({
                "end_time": end_time,
                "exit_code": EXIT_INCONCLUSIVE,
                "failure_reason": why_this_goal or "No goal available",
                "proof_path": str(proof_path) if 'proof_path' in locals() else None
            })
            return EXIT_INCONCLUSIVE
        
        start_time = datetime.now().isoformat() + "Z"
        
        try:
            # Run factory
            from aurion.factory.factory import run_factory_loop
            from aurion.factory.kwargs_normalize import normalize_factory_kwargs
            
            max_jobs = n_cycles if n_cycles else 1
            
            # Filter out runner-specific kwargs that run_factory_loop doesn't accept
            # CONTRACT: override_core_lock is handled separately (not passed to factory)
            # seed_products is passed through (default: True)
            factory_kwargs_raw = {
                k: v for k, v in kwargs.items() 
                if k not in ["goal_policy", "contract_path", "max_soak_cycles", "max_soak_time_hours", "max_consecutive_fails", "max_consecutive_inconclusive", "override_core_lock"]
            }
            # Ensure seed_products defaults to True if not specified
            if 'seed_products' not in factory_kwargs_raw:
                factory_kwargs_raw['seed_products'] = True
            
            # Normalize kwargs (override_core_lock → override_core_lock_token, remove unknown)
            factory_kwargs = normalize_factory_kwargs(factory_kwargs_raw)
            
            result = run_factory_loop(
                work_root=self.work_root,
                project_root=self.project_root,
                target_repo=self.target_repo,
                max_jobs=max_jobs,
                **factory_kwargs
            )
            
            end_time = datetime.now().isoformat() + "Z"
            
            # KROK 8: Use FactoryLoopResult for clear semantics
            # result is now FactoryLoopResult with status and jobs_processed
            exit_code = result.to_exit_code()
            
            # Initialize rollback tracking
            rollback_performed = False
            
            # Compute diff summary and check for core lock violations
            from aurion.factory.proof import compute_diff_summary, compute_git_diff_hash
            diff_summary = compute_diff_summary(self.target_repo)
            git_diff_hash = compute_git_diff_hash(self.target_repo)
            
            # Check core lock violations
            changed_files = diff_summary.get("files", []) if diff_summary else []
            if changed_files:
                from aurion.factory.core_lock import check_core_lock_violation
                is_violated, violation_msg, token_used = check_core_lock_violation(
                    project_root=self.project_root,
                    target_repo=self.target_repo,
                    changed_files=changed_files,
                    override_token=override_token
                )
                
                if is_violated:
                    logger.error(f"[RUNNER] CORE_LOCK_VIOLATION: {violation_msg}")
                    exit_code = EXIT_HARD_FAIL
                    # Rollback immediately
                    rollback_success, rollback_error = jail.rollback()
                    if not rollback_success:
                        logger.error(f"[RUNNER] Rollback failed after core lock violation: {rollback_error}")
                elif token_used:
                    # KROK 8: Never print token, only hash
                    import hashlib
                    token_hash = hashlib.sha256(token_used.encode()).hexdigest()[:16]
                    logger.warning(f"[RUNNER] Core lock override token used (hash: {token_hash}...)")
                    # Token will be logged in proof and ledger (but not printed)
            
            # Create proof (MANDATORY - if this fails, it's a HARD FAIL)
            if not self.run_id or not self.run_dir:
                raise RuntimeError(f"Cannot create proof: run_id={self.run_id}, run_dir={self.run_dir}")
            
            from aurion.factory.proof import create_proof
            try:
                proof_path = create_proof(
                    run_id=self.run_id,
                    run_dir=self.run_dir,
                    goal_source=goal_source,
                    goal_id=goal_id,
                    goal_text=goal_text or "unknown",
                    mode="normal",
                    diff_summary=diff_summary,
                    git_diff_hash=git_diff_hash,
                    exit_code=exit_code,
                    failure_reason=result.failure_reason,
                    start_time=start_time,
                    end_time=end_time,
                    rollback_performed=rollback_performed,
                    snapshot_id=snapshot_id,
                    core_lock_override_token=override_token if override_token else None
                )
                # Verify proof was actually created
                if not proof_path.exists():
                    raise RuntimeError(f"Proof file was not created: {proof_path}")
                logger.info(f"[RUNNER] Proof created successfully: {proof_path}")
            except Exception as e:
                logger.error(f"[RUNNER] Failed to create proof: {e}", exc_info=True)
                exit_code = EXIT_HARD_FAIL
                # Try to create a minimal proof for debugging
                try:
                    proof_path = create_proof(
                        run_id=self.run_id,
                        run_dir=self.run_dir,
                        goal_source=goal_source or "unknown",
                        goal_id=goal_id,
                        goal_text=goal_text or "unknown",
                        mode="normal",
                        exit_code=EXIT_HARD_FAIL,
                        failure_reason=f"Proof creation failed: {e}",
                        start_time=start_time,
                        end_time=end_time
                    )
                    if not proof_path.exists():
                        raise RuntimeError(f"Minimal proof file was not created: {proof_path}")
                    logger.warning(f"[RUNNER] Created minimal proof after failure: {proof_path}")
                except Exception as e2:
                    logger.error(f"[RUNNER] Failed to create even minimal proof: {e2}", exc_info=True)
                    raise RuntimeError("Cannot create proof - HARD FAIL") from e
            
            # Verify proof (MANDATORY - if this fails, it's a HARD FAIL)
            if not self.run_dir:
                raise RuntimeError("Cannot verify proof: run_dir is None")
            from aurion.factory.proof import verify_runtime_proof
            is_valid, error = verify_runtime_proof(self.run_dir)
            if not is_valid:
                logger.error(f"[RUNNER] Proof verification failed: {error}")
                exit_code = EXIT_HARD_FAIL
            
            # Verify proof still exists before using it (defensive check)
            if not proof_path.exists():
                logger.error(f"[RUNNER] Proof file disappeared after creation: {proof_path}")
                exit_code = EXIT_HARD_FAIL
                # Try to recreate proof
                try:
                    proof_path = create_proof(
                        run_id=self.run_id,
                        run_dir=self.run_dir,
                        goal_source=goal_source or "unknown",
                        goal_id=goal_id,
                        goal_text=goal_text or "unknown",
                        mode="normal",
                        exit_code=EXIT_HARD_FAIL,
                        failure_reason="Proof file disappeared after creation",
                        start_time=start_time,
                        end_time=end_time
                    )
                    logger.warning(f"[RUNNER] Recreated proof: {proof_path}")
                except Exception as e:
                    logger.error(f"[RUNNER] Failed to recreate proof: {e}")
                    raise RuntimeError("Proof file disappeared and cannot be recreated - HARD FAIL") from e
            
            # Append to ledger
            from aurion.factory.ledger import append_to_ledger, compute_proof_hash
            ledger_dir = self.work_root / "ledger"
            proof_hash = compute_proof_hash(proof_path)
            if proof_hash is None:
                logger.error(f"[RUNNER] Cannot compute proof hash (proof missing?): {proof_path}")
                exit_code = EXIT_HARD_FAIL
            outcome = ["PASS", "FAIL_SAFE", "INCONCLUSIVE", "HARD_FAIL"][exit_code]
            
            if not self.run_id:
                raise RuntimeError("Cannot append to ledger: run_id is None")
            try:
                append_to_ledger(
                    ledger_dir=ledger_dir,
                    run_id=self.run_id,
                    goal_id=goal_id,
                    goal_source=goal_source,
                    diff_hash=git_diff_hash,
                    test_summary={"passed": 0, "failed": 0, "total": 0},  # TODO: Get actual test results
                    proof_hash=proof_hash,
                    outcome=outcome,
                    exit_code=exit_code,
                    core_lock_override_token=override_token
                )
            except RuntimeError as e:
                # Cannot write ledger → HARD FAIL
                logger.error(f"[RUNNER] Cannot write ledger: {e}")
                exit_code = EXIT_HARD_FAIL
            
            # If fail, rollback
            rollback_performed = False
            if exit_code == EXIT_FAIL_SAFE:
                rollback_success, rollback_error = jail.rollback()
                rollback_performed = rollback_success
                if not rollback_success:
                    logger.error(f"[RUNNER] Rollback failed: {rollback_error}")
                    exit_code = EXIT_HARD_FAIL
                
                # Check hard stop: 3 consecutive rollbacks on same workitem
                should_stop, stop_reason = hard_stop_tracker.check_hard_stop_rollback(
                    workitem_id=goal_id,
                    run_id=self.run_id,
                    exit_code=exit_code
                )
                if should_stop:
                    logger.error(f"[RUNNER] HARD STOP triggered: {stop_reason}")
                    exit_code = EXIT_HARD_FAIL
                    # Update proof with hard stop reason
                    try:
                        proof_data = json.loads(proof_path.read_text())
                        proof_data["hard_stop_reason"] = stop_reason
                        proof_data["rollback_performed"] = rollback_performed
                        proof_path.write_text(json.dumps(proof_data, indent=2, ensure_ascii=False))
                    except:
                        pass
            
            # Final verification: proof MUST exist before updating context
            if not proof_path.exists():
                logger.error(f"[RUNNER] CRITICAL: Proof file missing before context update: {proof_path}")
                # Try to recreate one last time
                try:
                    proof_path = create_proof(
                        run_id=self.run_id,
                        run_dir=self.run_dir,
                        goal_source=goal_source or "unknown",
                        goal_id=goal_id,
                        goal_text=goal_text or "unknown",
                        mode="normal",
                        exit_code=EXIT_HARD_FAIL,
                        failure_reason="Proof file was missing before context update",
                        start_time=start_time,
                        end_time=end_time
                    )
                    if not proof_path.exists():
                        raise RuntimeError(f"Cannot create proof file: {proof_path}")
                    logger.warning(f"[RUNNER] Recreated proof before context update: {proof_path}")
                    exit_code = EXIT_HARD_FAIL
                except Exception as e:
                    logger.error(f"[RUNNER] Cannot create proof before context update: {e}")
                    raise RuntimeError("Proof file is missing and cannot be created - HARD FAIL") from e
            
            self._update_run_context({
                "end_time": end_time,
                "exit_code": exit_code,
                "proof_path": str(proof_path)
            })
            
            # P0.2: Update audit index and rotate after each run
            try:
                from aurion.factory.audit_hygiene import update_audit_index, rotate_audits, ensure_audit_directory
                audits_dir = ensure_audit_directory(self.work_root)
                update_audit_index(audits_dir)
                rotated = rotate_audits(audits_dir, keep_days=30)
                if rotated > 0:
                    logger.info(f"[RUNNER] Rotated {rotated} old audit file(s)")
            except Exception as e:
                logger.warning(f"[RUNNER] Failed to update audit index/rotate: {e}")
            
            return exit_code
        
        except Exception as e:
            logger.exception(f"[RUNNER] Hard fail: {e}")
            end_time = datetime.now().isoformat() + "Z"
            
            # Try to create proof even on failure
            if self.run_id and self.run_dir:
                try:
                    from aurion.factory.proof import create_proof
                    create_proof(
                        run_id=self.run_id,
                        run_dir=self.run_dir,
                        goal_source=goal_source or "unknown",
                        goal_id=goal_id,
                        goal_text=goal_text or "unknown",
                        mode="normal",
                        exit_code=EXIT_HARD_FAIL,
                        failure_reason=str(e),
                        start_time=start_time,
                        end_time=end_time
                    )
                except Exception as e2:
                    logger.error(f"[RUNNER] Failed to create proof in except block: {e2}")
            
            # Rollback on hard fail
            try:
                jail.rollback()
            except:
                pass
            
            self._update_run_context({
                "end_time": end_time,
                "exit_code": EXIT_HARD_FAIL,
                "failure_reason": str(e)
            })
            return EXIT_HARD_FAIL
    
    def _update_run_context(self, updates: Dict[str, Any]) -> None:
        """Update run context with new values"""
        self.run_context.update(updates)
        if self.run_dir:
            self.save_run_context(self.run_context)

