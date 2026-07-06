"""
AURION FACTORY RUN v1.0 - Single Authoritative Entry Point

Official runner: python -m aurion factory-run ...

This is the ONE and ONLY canonical runner.
All other entry points are wrappers.
"""
import json
import logging
import os
import platform
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List

logger = logging.getLogger(__name__)

# Exit codes (MANDATORY)
EXIT_PASS = 0
EXIT_FAIL_SAFE = 1
EXIT_INCONCLUSIVE = 2
EXIT_HARD_FAIL = 3


class FactoryRun:
    """
    Factory Run - Single authoritative entry point
    
    Creates:
    - RUN_ID (timestamp + suffix)
    - work/runs/<RUN_ID>/
    - run_context.json (OS, python, cwd, git status, env summary)
    - config_snapshot.json
    - proof.json (mandatory)
    - ledger entry (mandatory)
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
        """Generate unique RUN_ID (timestamp + suffix)"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid.uuid4())[:8]
        return f"run_{timestamp}_{unique_id}"
    
    def create_run_directory(self, run_id: str) -> Path:
        """Create work/runs/<RUN_ID>/ directory"""
        run_dir = self.runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_dir
    
    def collect_run_context(self) -> Dict[str, Any]:
        """
        Collect run context (OS, python, cwd, git status, env summary)
        
        Returns:
            Run context dictionary
        """
        context = {
            "os": platform.system(),
            "os_version": platform.version(),
            "python_version": sys.version,
            "python_executable": sys.executable,
            "cwd": str(Path.cwd()),
            "env_summary": {}
        }
        
        # Collect relevant env vars (sanitized)
        env_vars = ["PATH", "PYTHONPATH", "AURION_IGNORE_TERMINAL"]
        for var in env_vars:
            if var in os.environ:
                value = os.environ[var]
                # Truncate long values
                if len(value) > 200:
                    value = value[:200] + "..."
                context["env_summary"][var] = value
        
        # Git status
        from aurion.utils.git_ops import is_git_repo, get_head_hash
        if is_git_repo(self.target_repo):
            context["git_repo"] = True
            context["git_head"] = get_head_hash(self.target_repo)
            
            # Git status summary
            try:
                result = subprocess.run(
                    ["git", "status", "--porcelain"],
                    cwd=str(self.target_repo),
                    capture_output=True,
                    text=True,
                    timeout=10,
                    shell=False
                )
                if result.returncode == 0:
                    context["git_status"] = "clean" if not result.stdout.strip() else "dirty"
            except Exception:
                context["git_status"] = "unknown"
        else:
            context["git_repo"] = False
        
        return context
    
    def save_run_context(self, context: Dict[str, Any]) -> None:
        """Save run_context.json"""
        if not self.run_dir:
            raise RuntimeError("Run directory not created")
        
        context_path = self.run_dir / "run_context.json"
        with open(context_path, 'w', encoding='utf-8') as f:
            json.dump(context, f, indent=2, ensure_ascii=False)
        logger.info(f"[FACTORY_RUN] Saved run context: {context_path}")
    
    def save_config_snapshot(self, config: Dict[str, Any]) -> None:
        """Save config_snapshot.json"""
        if not self.run_dir:
            raise RuntimeError("Run directory not created")
        
        config_path = self.run_dir / "config_snapshot.json"
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        logger.info(f"[FACTORY_RUN] Saved config snapshot: {config_path}")
    
    def run(
        self,
        mode: str = "normal",  # normal, dry-run, soak, ci
        n_cycles: Optional[int] = None,
        **kwargs
    ) -> int:
        """
        Run factory cycle
        
        Args:
            mode: Run mode (normal, dry-run, soak, ci)
            n_cycles: Number of cycles to run (None = 1 for normal, unlimited for soak)
            **kwargs: Additional arguments for factory
        
        Returns:
            Exit code (0=PASS, 1=FAIL_SAFE, 2=INCONCLUSIVE, 3=HARD_FAIL)
        """
        # Generate RUN_ID
        self.run_id = self.generate_run_id()
        self.run_dir = self.create_run_directory(self.run_id)
        
        logger.info("=" * 60)
        logger.info("AURION FACTORY RUN v1.0 - Single Authoritative Entry Point")
        logger.info(f"   RUN_ID: {self.run_id}")
        logger.info(f"   Run directory: {self.run_dir}")
        logger.info(f"   Mode: {mode}")
        logger.info(f"   Project root: {self.project_root}")
        logger.info(f"   Target repo: {self.target_repo}")
        logger.info("=" * 60)
        
        # Collect and save run context
        self.run_context = self.collect_run_context()
        self.run_context.update({
            "run_id": self.run_id,
            "start_time": datetime.now().isoformat() + "Z",
            "mode": mode,
            "project_root": str(self.project_root),
            "target_repo": str(self.target_repo),
            "work_root": str(self.work_root),
            "n_cycles": n_cycles,
            "kwargs": kwargs
        })
        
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
            logger.exception(f"[FACTORY_RUN] Hard fail: {e}")
            self._update_run_context({
                "end_time": datetime.now().isoformat() + "Z",
                "exit_code": EXIT_HARD_FAIL,
                "failure_reason": str(e)
            })
            return EXIT_HARD_FAIL
    
    def _run_dry_run(self, n_cycles: Optional[int], **kwargs) -> int:
        """
        Run in dry-run mode (no changes applied).
        
        Note: This method returns EXIT_INCONCLUSIVE (2) because dry-run
        does not apply changes and cannot determine a definitive result.
        This is EXPECTED BEHAVIOR - do not "fix" this exit code.
        """
        logger.info("[FACTORY_RUN] DRY-RUN mode: No changes will be applied")
        
        # Extension hooks (snapshot-only, fail-open)
        # Watchdog health snapshot
        try:
            from aurion.extensions.watchdog.hook import take_health_snapshot
            take_health_snapshot(
                project_root=self.project_root,
                work_root=self.work_root,
                config=self.config_snapshot
            )
        except Exception as e:
            logger.warning(f"[FACTORY_RUN] Watchdog health snapshot failed: {e}")
        
        # Self-Ops plan snapshot
        try:
            from aurion.extensions.self_ops.hook import take_self_ops_snapshot
            take_self_ops_snapshot(
                project_root=self.project_root,
                work_root=self.work_root,
                config=self.config_snapshot
            )
        except Exception as e:
            logger.warning(f"[FACTORY_RUN] Self-Ops plan snapshot failed: {e}")
        
        # Token Economy ledger snapshot
        try:
            from aurion.extensions.token_economy.hook import take_token_ledger_snapshot
            take_token_ledger_snapshot(
                project_root=self.project_root,
                work_root=self.work_root,
                config=self.config_snapshot
            )
        except Exception as e:
            logger.warning(f"[FACTORY_RUN] Token Economy ledger snapshot failed: {e}")
        
        # Extension hook: A1111 job processing (synchronous, fail-open, job-based, mock transport only)
        try:
            from aurion.extensions.studio_a1111.hook import process_a1111_jobs
            process_a1111_jobs(
                project_root=self.project_root,
                work_root=self.work_root,
                config=self.config_snapshot
            )
        except Exception as e:
            # Fail-open: log warning, continue (do not block factory)
            logger.warning(f"[FACTORY_RUN] A1111 job processing failed: {e}")
            # Do NOT raise - factory continues normally
        
        # TODO: Implement dry-run logic
        self._update_run_context({
            "end_time": datetime.now().isoformat() + "Z",
            "exit_code": EXIT_INCONCLUSIVE,
            "failure_reason": "Dry-run not yet implemented"
        })
        return EXIT_INCONCLUSIVE
    
    def _run_soak(self, **kwargs) -> int:
        """Run in soak mode (continuous until stop conditions)"""
        logger.info("[FACTORY_RUN] SOAK mode: Running continuously with stop conditions")
        from aurion.factory.factory import run_factory_loop
        result = run_factory_loop(
            work_root=self.work_root,
            project_root=self.project_root,
            target_repo=self.target_repo,
            loop_forever=True,
            factory_config=self.config_snapshot,  # Pass config for products.enabled flags
            **kwargs
        )
        # KROK 8: Use FactoryLoopResult
        exit_code = result.to_exit_code()
        end_time = datetime.now().isoformat() + "Z"
        self._update_run_context({"end_time": end_time, "exit_code": exit_code})
        
        # Extension hook: Observability & Memory (run summary generation, fail-open)
        try:
            from aurion.extensions.observability.run_summary import RunSummaryGenerator
            # Check if enabled in config
            observability_enabled = False
            if self.config_snapshot:
                extensions_config = self.config_snapshot.get("extensions", {})
                observability_config = extensions_config.get("observability", {})
                observability_enabled = observability_config.get("enabled", False)
            
            if observability_enabled:
                summary_generator = RunSummaryGenerator(
                    work_root=self.work_root,
                    enabled=True
                )
                summary_generator.generate_summary(
                    run_id=self.run_id,
                    run_context=self.run_context,
                    factory_result={
                        "jobs_processed": result.jobs_processed,
                        "status": result.status.value,
                        "failure_reason": result.failure_reason
                    },
                    timestamp=self.run_context.get("start_time")  # Deterministic from input
                )
        except Exception as e:
            # Fail-open: log warning, continue (do not block factory)
            logger.warning(f"[FACTORY_RUN] Observability summary generation failed: {e}")
            # Do NOT raise - factory continues normally
        
        return exit_code
    
    def _run_ci(self, **kwargs) -> int:
        """Run in CI mode (single cycle, strict validation)"""
        logger.info("[FACTORY_RUN] CI mode: Single cycle with strict validation")
        from aurion.factory.factory import run_factory_loop
        result = run_factory_loop(
            work_root=self.work_root,
            project_root=self.project_root,
            target_repo=self.target_repo,
            once=True,
            factory_config=self.config_snapshot,  # Pass config for products.enabled flags
            **kwargs
        )
        # KROK 8: Use FactoryLoopResult
        exit_code = result.to_exit_code()
        end_time = datetime.now().isoformat() + "Z"
        self._update_run_context({"end_time": end_time, "exit_code": exit_code})
        
        # Extension hook: Observability & Memory (run summary generation, fail-open)
        try:
            from aurion.extensions.observability.run_summary import RunSummaryGenerator
            # Check if enabled in config
            observability_enabled = False
            if self.config_snapshot:
                extensions_config = self.config_snapshot.get("extensions", {})
                observability_config = extensions_config.get("observability", {})
                observability_enabled = observability_config.get("enabled", False)
            
            if observability_enabled:
                summary_generator = RunSummaryGenerator(
                    work_root=self.work_root,
                    enabled=True
                )
                summary_generator.generate_summary(
                    run_id=self.run_id,
                    run_context=self.run_context,
                    factory_result={
                        "jobs_processed": result.jobs_processed,
                        "status": result.status.value,
                        "failure_reason": result.failure_reason
                    },
                    timestamp=self.run_context.get("start_time")  # Deterministic from input
                )
        except Exception as e:
            # Fail-open: log warning, continue (do not block factory)
            logger.warning(f"[FACTORY_RUN] Observability summary generation failed: {e}")
            # Do NOT raise - factory continues normally
        
        return exit_code
    
    def _run_normal(self, n_cycles: Optional[int], **kwargs) -> int:
        """Run in normal mode with full proof/ledger integration"""
        start_time = datetime.now().isoformat() + "Z"
        
        # Initialize workspace jail
        from aurion.factory.workspace_jail import WorkspaceJail
        jail = WorkspaceJail(self.target_repo, self.work_root, self.project_root)
        
        # Create snapshot before cycle
        snapshot_success, snapshot_id = jail.create_snapshot()
        if not snapshot_success:
            logger.warning(f"[FACTORY_RUN] Failed to create snapshot, continuing anyway")
        
        # Ensure audit hygiene
        from aurion.factory.audit_hygiene import ensure_audit_directory, check_root_audits, migrate_root_audits
        audits_dir = ensure_audit_directory(self.work_root)
        has_root_audits, root_audits = check_root_audits(self.project_root)
        if has_root_audits:
            logger.warning(f"[FACTORY_RUN] Found audit files in root: {root_audits}, migrating...")
            migrated = migrate_root_audits(self.project_root, audits_dir)
            logger.info(f"[FACTORY_RUN] Migrated {migrated} audit files")
        
        # Choose goal using policy
        from aurion.factory.goal_policy import choose_goal_source_policy
        goal_policy = kwargs.get("goal_policy", "mixed")
        
        try:
            goal_source, goal_id, goal_text, why_this_goal = choose_goal_source_policy(
                policy=goal_policy,
                project_root=self.project_root,
                work_root=self.work_root,
                contract_path=kwargs.get("contract_path")
            )
        except RuntimeError as e:
            # Unknown policy → HARD FAIL
            logger.error(f"[FACTORY_RUN] HARD FAIL: {e}")
            end_time = datetime.now().isoformat() + "Z"
            self._update_run_context({
                "end_time": end_time,
                "exit_code": EXIT_HARD_FAIL,
                "failure_reason": str(e)
            })
            return EXIT_HARD_FAIL
        
        # Update run context with goal
        self._update_run_context({
            "goal_source": goal_source,
            "goal_id": goal_id,
            "goal_text": goal_text,
            "why_this_goal": why_this_goal
        })
        
        # If no goal, return INCONCLUSIVE
        if not goal_source:
            logger.warning("[FACTORY_RUN] No goal available, returning INCONCLUSIVE")
            end_time = datetime.now().isoformat() + "Z"
            
            # Create proof even for INCONCLUSIVE
            from aurion.factory.proof import create_proof
            try:
                create_proof(
                    run_id=self.run_id,
                    run_dir=self.run_dir,
                    goal_source="none",
                    goal_id=None,
                    goal_text="No goal available",
                    mode="normal",
                    exit_code=EXIT_INCONCLUSIVE,
                    failure_reason=why_this_goal or "No goal available",
                    start_time=start_time,
                    end_time=end_time
                )
            except Exception as e:
                logger.error(f"[FACTORY_RUN] Failed to create proof: {e}")
                return EXIT_HARD_FAIL
            
            # Verify proof
            from aurion.factory.proof import verify_runtime_proof
            is_valid, error = verify_runtime_proof(self.run_dir)
            if not is_valid:
                logger.error(f"[FACTORY_RUN] Proof verification failed: {error}")
                return EXIT_HARD_FAIL
            
            self._update_run_context({
                "end_time": end_time,
                "exit_code": EXIT_INCONCLUSIVE,
                "failure_reason": why_this_goal or "No goal available"
            })
            return EXIT_INCONCLUSIVE
        
        # Extension hook: Watchdog health snapshot (synchronous, fail-open)
        try:
            from aurion.extensions.watchdog.hook import take_health_snapshot
            take_health_snapshot(
                project_root=self.project_root,
                work_root=self.work_root,
                config=self.config_snapshot
            )
        except Exception as e:
            # Fail-open: log warning, continue (do not block factory)
            logger.warning(f"[FACTORY_RUN] Watchdog health snapshot failed: {e}")
            # Do NOT raise - factory continues normally
        
        # Extension hook: Self-Ops plan snapshot (synchronous, fail-open, snapshot-only)
        try:
            from aurion.extensions.self_ops.hook import take_self_ops_snapshot
            take_self_ops_snapshot(
                project_root=self.project_root,
                work_root=self.work_root,
                config=self.config_snapshot
            )
        except Exception as e:
            # Fail-open: log warning, continue (do not block factory)
            logger.warning(f"[FACTORY_RUN] Self-Ops plan snapshot failed: {e}")
            # Do NOT raise - factory continues normally
        
        # Extension hook: Token Economy ledger snapshot (synchronous, fail-open, ledger+snapshot only)
        try:
            from aurion.extensions.token_economy.hook import take_token_ledger_snapshot
            take_token_ledger_snapshot(
                project_root=self.project_root,
                work_root=self.work_root,
                config=self.config_snapshot
            )
        except Exception as e:
            # Fail-open: log warning, continue (do not block factory)
            logger.warning(f"[FACTORY_RUN] Token Economy ledger snapshot failed: {e}")
            # Do NOT raise - factory continues normally
        
        # Extension hook: A1111 job processing (synchronous, fail-open, job-based, mock transport only)
        try:
            from aurion.extensions.studio_a1111.hook import process_a1111_jobs
            process_a1111_jobs(
                project_root=self.project_root,
                work_root=self.work_root,
                config=self.config_snapshot
            )
        except Exception as e:
            # Fail-open: log warning, continue (do not block factory)
            logger.warning(f"[FACTORY_RUN] A1111 job processing failed: {e}")
            # Do NOT raise - factory continues normally
        
        try:
            # Run factory
            from aurion.factory.factory import run_factory_loop
            max_jobs = n_cycles if n_cycles else 1
            result = run_factory_loop(
                work_root=self.work_root,
                project_root=self.project_root,
                target_repo=self.target_repo,
                max_jobs=max_jobs,
                factory_config=self.config_snapshot,  # Pass config for products.enabled flags
                **{k: v for k, v in kwargs.items() if k not in ["goal_policy", "contract_path"]}
            )
            
            end_time = datetime.now().isoformat() + "Z"
            # KROK 8: Use FactoryLoopResult
            exit_code = result.to_exit_code()
            
            # Compute diff summary
            from aurion.factory.proof import compute_diff_summary, compute_git_diff_hash
            diff_summary = compute_diff_summary(self.target_repo)
            git_diff_hash = compute_git_diff_hash(self.target_repo)
            
            # Check for rollback
            rollback_performed = False
            if exit_code == EXIT_FAIL_SAFE:
                rollback_success, rollback_error = jail.rollback()
                rollback_performed = rollback_success
                if not rollback_success:
                    logger.error(f"[FACTORY_RUN] Rollback failed: {rollback_error}")
                    exit_code = EXIT_HARD_FAIL
            
            # Create proof
            from aurion.factory.proof import create_proof
            proof_path = create_proof(
                run_id=self.run_id,
                run_dir=self.run_dir,
                goal_source=goal_source,
                goal_id=goal_id,
                goal_text=goal_text,
                mode="normal",
                diff_summary=diff_summary,
                git_diff_hash=git_diff_hash,
                exit_code=exit_code,
                failure_reason=None if exit_code == EXIT_PASS else "Factory returned non-zero",
                start_time=start_time,
                end_time=end_time,
                rollback_performed=rollback_performed,
                snapshot_id=snapshot_id
            )
            
            # Verify proof (MANDATORY GATE)
            from aurion.factory.proof import verify_runtime_proof
            is_valid, error = verify_runtime_proof(self.run_dir)
            if not is_valid:
                logger.error(f"[FACTORY_RUN] Proof verification failed: {error}")
                exit_code = EXIT_HARD_FAIL
            
            # Extension hook: Observability & Memory (run summary generation, fail-open)
            try:
                from aurion.extensions.observability.run_summary import RunSummaryGenerator
                # Check if enabled in config
                observability_enabled = False
                if self.config_snapshot:
                    extensions_config = self.config_snapshot.get("extensions", {})
                    observability_config = extensions_config.get("observability", {})
                    observability_enabled = observability_config.get("enabled", False)
                
                if observability_enabled:
                    summary_generator = RunSummaryGenerator(
                        work_root=self.work_root,
                        enabled=True
                    )
                    # Use deterministic timestamp from run_context (not datetime.now())
                    summary_generator.generate_summary(
                        run_id=self.run_id,
                        run_context=self.run_context,
                        factory_result={
                            "jobs_processed": result.jobs_processed,
                            "status": result.status.value,
                            "failure_reason": result.failure_reason
                        },
                        timestamp=self.run_context.get("start_time")  # Deterministic from input
                    )
            except Exception as e:
                # Fail-open: log warning, continue (do not block factory)
                logger.warning(f"[FACTORY_RUN] Observability summary generation failed: {e}")
                # Do NOT raise - factory continues normally
            
            # Append to ledger (MANDATORY)
            from aurion.factory.ledger import append_to_ledger, compute_proof_hash
            ledger_dir = self.work_root / "ledger"
            proof_hash = compute_proof_hash(proof_path)
            outcome = ["PASS", "FAIL_SAFE", "INCONCLUSIVE", "HARD_FAIL"][exit_code]
            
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
                    exit_code=exit_code
                )
            except RuntimeError as e:
                # Cannot write ledger → HARD FAIL
                logger.error(f"[FACTORY_RUN] Cannot write ledger: {e}")
                exit_code = EXIT_HARD_FAIL
            
            self._update_run_context({
                "end_time": end_time,
                "exit_code": exit_code,
                "proof_path": str(proof_path),
                "rollback_performed": rollback_performed
            })
            
            return exit_code
        
        except Exception as e:
            logger.exception(f"[FACTORY_RUN] Hard fail: {e}")
            end_time = datetime.now().isoformat() + "Z"
            
            # Try to create proof even on failure
            try:
                from aurion.factory.proof import create_proof
                import traceback
                traceback_content = traceback.format_exc()
                traceback_path = None
                
                # Save traceback to file
                if self.run_dir:
                    traceback_path_file = self.run_dir / "traceback.txt"
                    traceback_path_file.write_text(traceback_content, encoding='utf-8')
                    traceback_path = str(traceback_path_file)
                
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
                    end_time=end_time,
                    traceback_path=traceback_path
                )
            except Exception as proof_error:
                logger.error(f"[FACTORY_RUN] Failed to create proof on hard fail: {proof_error}")
            
            # Rollback on hard fail
            try:
                jail.rollback()
            except Exception:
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

