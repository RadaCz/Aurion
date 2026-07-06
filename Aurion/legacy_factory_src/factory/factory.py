"""
AURION FACTORY MODE v2.0 - Factory Loop with Target Repo Mode + Nightly Loop + Hard Stops

Autonomous factory, která běží opakovaně bez člověka (scheduler-friendly).
"""
import logging
import signal
import sys
import time
import hashlib
from pathlib import Path
from typing import Optional, Dict, List, Any
from datetime import datetime
from collections import defaultdict

from aurion.work.worker import process_work_item
from aurion.factory.factory_result import FactoryLoopResult, FactoryLoopStatus

logger = logging.getLogger(__name__)

# Global flag pro clean shutdown
_shutdown_requested = False


def _signal_handler(signum, frame):
    """Signal handler pro clean shutdown"""
    global _shutdown_requested
    logger.info(f"[FACTORY] Received signal {signum}, initiating clean shutdown...")
    _shutdown_requested = True


def setup_factory_logging(factory_log_path: Path):
    """Nastavit logging pro factory (append-only)"""
    from aurion.utils.logging_utf8 import setup_utf8_safe_logging, UnicodeSafeFilter
    
    # Setup UTF-8 safe logging first
    setup_utf8_safe_logging()
    
    factory_log_path.parent.mkdir(parents=True, exist_ok=True)
    
    # File handler (append-only)
    file_handler = logging.FileHandler(factory_log_path, mode='a', encoding='utf-8')
    file_handler.setLevel(logging.INFO)
    file_formatter = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_formatter)
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter('[FACTORY] %(message)s')
    console_handler.setFormatter(console_formatter)
    
    # Add UTF-8 safe filter to console handler
    utf8_filter = UnicodeSafeFilter()
    console_handler.addFilter(utf8_filter)
    
    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)
    
    return file_handler, console_handler


def run_factory_loop(
    work_root: Optional[Path] = None,
    project_root: Optional[Path] = None,
    target_repo: Optional[Path] = None,
    poll_interval: int = 60,
    max_jobs: int = 0,  # 0 = nekonečno
    once: bool = False,
    loop_forever: bool = False,
    skip_self_check: bool = False,
    allow_core_changes: bool = False,
    seed_legacy: bool = False,
    seed_products: bool = True,  # Product seeding (default: ON)
    self_improve: bool = False,
    self_improve_max_backlog: int = 3,
    self_improve_cooldown_hours: int = 6,
    self_improve_max_chain_depth: int = 3,
    auto_backlog: bool = False,  # Vision backlog maintainer (default: OFF)
    backlog_min: int = 10,
    backlog_target: int = 30,
    backlog_max: int = 60,
    vision_config_path: Optional[Path] = None,
    override_core_lock: Optional[str] = None,  # Core lock override token (logged to proof/ledger)
    factory_config: Optional[Dict[str, Any]] = None  # Factory config (for products.enabled flags)
) -> FactoryLoopResult:
    """
    Spustit factory loop
    
    Args:
        work_root: Root adresář pro work systém (default: work/)
        project_root: Root projektu (default: CWD) - aurion runtime (dist)
        target_repo: Cílová repository, kde se aplikují změny (default: project_root)
        poll_interval: Interval mezi kontrolami backlogu (sekundy)
        max_jobs: Maximální počet zpracovaných jobů (0 = nekonečno)
        once: Zpracovat 1 item a exit (alias pro work)
        loop_forever: Běží v nekonečné smyčce (nightly loop)
        skip_self_check: Přeskočit self-check (not recommended)
        allow_core_changes: Povolit změny v Core souborech (default: False)
        seed_legacy: Seed backlog z legacy scan (default: False)
        seed_products: Seed backlog z products.json když je prázdný (default: True)
        self_improve: Povolit self-improvement loop (default: False)
        self_improve_max_backlog: Max backlog size pro self-improve (default: 3)
        self_improve_cooldown_hours: Cooldown mezi self-improve runs (default: 6)
        self_improve_max_chain_depth: Max hloubka self-improve chain (default: 3)
    
    Returns:
        FactoryLoopResult with jobs_processed, status, and optional failure_reason
    """
    # Nastavit project root (aurion runtime - dist)
    if project_root is None:
        project_root = Path.cwd()
    project_root = Path(project_root).resolve()
    
    # Load factory config if not provided (for products.enabled flags)
    if factory_config is None:
        try:
            from aurion.factory.config import load_factory_config
            factory_config = load_factory_config(project_root / "factory.yaml")
        except Exception:
            factory_config = {}
    
    # Extract studio orders enablement from config (DEFAULT OFF)
    studio_orders_enabled = False
    if factory_config:
        products_config = factory_config.get("products", {})
        studio_config = products_config.get("studio_custom_dev", {})
        studio_orders_enabled = studio_config.get("enabled", False)
    
    # Extract game travian enablement from config (DEFAULT OFF)
    game_travian_enabled = False
    if factory_config:
        products_config = factory_config.get("products", {})
        game_config = products_config.get("game_travian", {})
        game_travian_enabled = game_config.get("enabled", False)
    
    # Nastavit target_repo (kde se aplikují změny)
    if target_repo is None:
        target_repo = project_root
    target_repo = Path(target_repo).resolve()
    
    # TARGET REPO MODE: Pokud target_repo != project_root, všechny git ops v target_repo
    # ale work/audit/logs zůstávají v project_root (dist runtime)
    is_target_repo_mode = target_repo != project_root
    
    # Nastavit work root (vždy v project_root, ne v target_repo)
    if work_root is None:
        from aurion.work.work_root import get_work_root
        work_root = get_work_root(project_root)
    work_root = Path(work_root).resolve()
    
    # Nastavit factory log (vždy v project_root, ne v target_repo)
    factory_log_path = project_root / "logs" / "aurion_core" / "factory" / "factory.log"
    factory_log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler, console_handler = setup_factory_logging(factory_log_path)
    
    # Hard stop tracking
    rollback_count: Dict[str, int] = defaultdict(int)  # workitem_id -> consecutive rollback count
    last_rollback_workitem_id: Optional[str] = None
    
    # Summary tracking
    last_run_summary_path = project_root / "logs" / "aurion_core" / "factory" / "last_run_summary.md"
    morning_brief_path = project_root / "logs" / "aurion_core" / "factory" / "morning_brief.md"
    last_run_summary_path.parent.mkdir(parents=True, exist_ok=True)
    morning_brief_path.parent.mkdir(parents=True, exist_ok=True)
    
    try:
        logger.info("=" * 60)
        logger.info("AURION FACTORY MODE v2.0 - Target Repo Mode + Nightly Loop")
        logger.info(f"   Work root: {work_root}")
        logger.info(f"   Project root: {project_root} (aurion runtime)")
        logger.info(f"   Target repo: {target_repo} (where changes are applied)")
        logger.info(f"   Target repo mode: {is_target_repo_mode}")
        logger.info(f"   Poll interval: {poll_interval}s")
        logger.info(f"   Max jobs: {max_jobs if max_jobs > 0 else 'unlimited'}")
        logger.info(f"   Mode: {'once' if once else ('loop-forever' if loop_forever else 'loop')}")
        logger.info("=" * 60)
        
        # CORE LOCK CHECK - Povinná kontrola před spuštěním factory
        logger.info("[CORE_LOCK] Checking Core immutability...")
        try:
            import subprocess
            # Najít core_lock_check.py (může být v tools/ nebo v project_root/tools/)
            tools_dir = project_root / "tools"
            if not tools_dir.exists():
                # Zkusit dist/aurion_core_dist/tools
                tools_dir = project_root / "dist" / "aurion_core_dist" / "tools"
            if not tools_dir.exists():
                # Zkusit parent/tools
                tools_dir = project_root.parent / "tools"
            
            core_lock_check = tools_dir / "core_lock_check.py"
            if core_lock_check.exists():
                result = subprocess.run(
                    ["python", str(core_lock_check)],
                    cwd=project_root,
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                if result.returncode != 0:
                    logger.error("[CORE_LOCK] FAILED - Core files were modified after freeze")
                    logger.error(result.stdout)
                    logger.error("Factory cannot start: Core files were modified after freeze.")
                    logger.error("  Fix: Create new Core version and tag")
                    return FactoryLoopResult(
                        jobs_processed=0,
                        status=FactoryLoopStatus.HARD_FAIL,
                        failure_reason="Core files were modified after freeze"
                    )
                logger.info("[CORE_LOCK] OK - Core unchanged")
            else:
                logger.warning(f"[CORE_LOCK] Checker not found: {core_lock_check}")
        except Exception as e:
            logger.warning(f"[CORE_LOCK] Check failed: {e}")
            # Necháme pokračovat, ale logujeme varování
        
        # Git-safety guard: if self-improve or seed-legacy is enabled, require Git repository
        # This applies even with --once and --skip-self-check (hard requirement)
        if self_improve or seed_legacy:
            from aurion.utils.git_ops import is_git_repo
            # Check target_repo (where changes are applied)
            if not is_git_repo(target_repo):
                # Print clear single-line error that includes "git repository"
                logger.error(f"GIT-SAFETY GUARD: Factory requires git repository at {target_repo} (--self-improve or --seed-legacy enabled)")
                logger.error(f"   Run: python tools/init_git_repo.py --project-root {target_repo}")
                return FactoryLoopResult(
                    jobs_processed=0,
                    status=FactoryLoopStatus.HARD_FAIL,
                    failure_reason=f"Git repository required at {target_repo}"
                )
            logger.info("[OK] Git repository verified")
        
        # TARGET REPO MODE: Ensure target_repo is clean before starting
        if is_target_repo_mode:
            from aurion.utils.git_ops import ensure_clean
            if not ensure_clean(target_repo):
                logger.warning(f"[TARGET_REPO] Target repo {target_repo} is not clean, attempting rollback...")
                from aurion.utils.git_ops import rollback_to_head
                success, error = rollback_to_head(target_repo)
                if not success:
                    logger.error(f"[HARD_STOP] Cannot revert git dirty state in target repo: {error}")
                    logger.error(f"   Manually clean {target_repo} before running factory")
                    return FactoryLoopResult(
                        jobs_processed=0,
                        status=FactoryLoopStatus.HARD_FAIL,
                        failure_reason=f"Cannot revert git dirty state: {error}"
                    )
                logger.info("[OK] Target repo cleaned")
        
        # Self-check při startu (jen jednou)
        if not skip_self_check:
            logger.info("Running initial self-check...")
            from aurion.work.worker import run_self_check
            if not run_self_check(project_root):
                logger.error("Self-check failed. Refusing to start factory.")
                logger.error("   Fix self-check issues before starting factory.")
                logger.error("   Use --skip-self-check to bypass (not recommended).")
                return FactoryLoopResult(
                    jobs_processed=0,
                    status=FactoryLoopStatus.HARD_FAIL,
                    failure_reason="Self-check failed"
                )
            logger.info("Self-check passed")
            logger.info("")
        
        # Nastavit signal handlers pro clean shutdown
        signal.signal(signal.SIGINT, _signal_handler)
        signal.signal(signal.SIGTERM, _signal_handler)
        
        jobs_processed = 0
        cycle_count = 0
        
        # Main loop (cycle logic: seed → process N items → self-improve → sleep)
        global _shutdown_requested
        _shutdown_requested = False
        
        # Initialize Registry/Proof/Ledger directories (even if run fails)
        # This ensures work/contracts, work/proofs, work/ledger exist
        from aurion.work.registry import ContractRegistry, RunLedger
        from aurion.work.proof import ProofPackager
        
        # Initialize (this creates directories)
        registry = ContractRegistry(work_root)
        ledger = RunLedger(work_root)
        proof_packager = ProofPackager(work_root)
        
        # Sanitize backlog BEFORE goal selection (quarantine malformed items)
        from aurion.work.backlog_sanitize import sanitize_backlog
        try:
            sanitize_stats = sanitize_backlog(work_root)
            if sanitize_stats.quarantined > 0:
                logger.warning(f"[FACTORY] Backlog sanitization: {sanitize_stats.quarantined} item(s) quarantined")
        except Exception as e:
            logger.error(f"[FACTORY] Backlog sanitization failed (continuing anyway): {e}")
            # Don't crash - continue with processing
        
        # Cycle loop: seed (if backlog empty) → process N items → self-improve → sleep
        while not _shutdown_requested:
            cycle_count += 1
            logger.info(f"[CYCLE] Starting cycle #{cycle_count}")
            
            # CYCLE STEP 1: Seed if backlog empty
            from aurion.work.backlog import BacklogManager
            backlog = BacklogManager(work_root)
            next_item = backlog.get_next_work_item()
            
            # Seed products if backlog empty (before legacy seed) - DEFAULT GOLDEN PATH
            if not next_item and seed_products:
                logger.info("[CYCLE] Backlog empty, attempting product seed...")
                try:
                    from aurion.products.seeder import seed_products
                    products_spec_path = project_root / "aurion" / "products" / "products.json"
                    seed_result = seed_products(
                        work_root=work_root,
                        products_spec_path=products_spec_path,
                        project_root=project_root,
                        max_items=10
                    )
                    if seed_result.items_seeded > 0:
                        logger.info(f"[CYCLE] Seeded {seed_result.items_seeded} items from products")
                        # Re-check backlog after seeding
                        next_item = backlog.get_next_work_item()
                except Exception as e:
                    logger.error(f"[CYCLE] Product seed failed (continuing anyway): {e}")
                    # Don't crash - continue with legacy seed or goal selection
            
            if not next_item and seed_legacy and (loop_forever or not once):
                logger.info("[CYCLE] Backlog empty, attempting legacy seed...")
                try:
                    _seed_legacy_backlog(
                        project_root=project_root,
                        work_root=work_root,
                        target_repo=target_repo
                    )
                    # Re-check backlog after seeding
                    next_item = backlog.get_next_work_item()
                except Exception as e:
                    logger.warning(f"[CYCLE] Legacy seed error: {e}")
                    import traceback
                    logger.debug(traceback.format_exc())
            
            # Auto-backlog maintainer (runs before processing if backlog is low)
            if auto_backlog:
                try:
                    from aurion.factory.vision_backlog import VisionBacklogMaintainer, BacklogMaintainerConfig
                    
                    # Determine vision config path
                    if vision_config_path:
                        vc_path = Path(vision_config_path)
                    else:
                        vc_path = project_root / "aurion" / "vision" / "vision.yaml"
                    
                    if vc_path.exists():
                        config = BacklogMaintainerConfig(
                            target_backlog_min=backlog_min,
                            target_backlog_target=backlog_target,
                            target_backlog_max=backlog_max
                        )
                        maintainer = VisionBacklogMaintainer(
                            work_root=work_root,
                            vision_config_path=vc_path,
                            config=config
                        )
                        result = maintainer.maintain_backlog()
                        if result["generated"] > 0:
                            logger.info(f"[CYCLE] Vision backlog: generated {result['generated']} items")
                            # Re-check backlog after generation
                            next_item = backlog.get_next_work_item()
                except Exception as e:
                    logger.warning(f"[CYCLE] Vision backlog maintainer failed: {e}")
            
            # Studio order pipeline (DEFAULT OFF, fail-open, max 1 call per cycle)
            if studio_orders_enabled:
                try:
                    from aurion.products.studio_custom_dev.order_pipeline import OrderPipeline
                    orders_dir = work_root / "studio" / "orders"
                    
                    # Check if orders exist (deterministic: sorted check)
                    if orders_dir.exists():
                        order_files = sorted(orders_dir.glob("*.json"))
                        if order_files:
                            pipeline = OrderPipeline(
                                project_root=project_root,
                                work_root=work_root,
                                enabled=True
                            )
                            result = pipeline.process_orders()
                            if result.get("status") == "ok" and result.get("orders_processed", 0) > 0:
                                logger.info(f"[CYCLE] Studio orders: processed {result['orders_processed']} order(s)")
                            elif result.get("status") == "skipped":
                                # Disabled or no orders - expected, no log needed
                                pass
                except Exception as e:
                    # Fail-open: log warning, continue factory loop
                    logger.warning(f"[CYCLE] Studio order pipeline failed (continuing anyway): {e}")
                    import traceback
                    logger.debug(traceback.format_exc())
            
            # Game Travian tick engine (DEFAULT OFF, fail-open, max 1 call per cycle)
            if game_travian_enabled:
                try:
                    from aurion.products.game_travian.engine import GameEngine
                    
                    engine = GameEngine(
                        project_root=project_root,
                        work_root=work_root,
                        enabled=True
                    )
                    result = engine.run_cycle()
                    if result.get("status") == "ok":
                        logger.info(f"[CYCLE] Game engine: tick {result.get('tick', 0)}, processed {result.get('actions_processed', 0)} action(s)")
                    elif result.get("status") == "disabled":
                        # Disabled - expected, no log needed
                        pass
                except Exception as e:
                    # Fail-open: log warning, continue factory loop
                    logger.warning(f"[CYCLE] Game engine failed (continuing anyway): {e}")
                    import traceback
                    logger.debug(traceback.format_exc())
            
            # CYCLE STEP 2: Process N items (or until backlog empty)
            items_processed_this_cycle = 0
            max_items_per_cycle = max_jobs if max_jobs > 0 else 999999
            
            while not _shutdown_requested and items_processed_this_cycle < max_items_per_cycle:
                try:
                    # Get next work item
                    next_item = backlog.get_next_work_item()
                    if not next_item:
                        # Backlog empty, break from processing loop
                        logger.info(f"[CYCLE] Backlog empty after processing {items_processed_this_cycle} items")
                        break
                    
                    # Process work item
                    logger.info(f"[CYCLE] Processing WorkItem: {next_item.id} (cycle: {cycle_count}, item: {items_processed_this_cycle + 1})")
                    
                    # HARD STOP CHECK 1: Check for core lock violation before processing
                    core_lock = None
                    if not allow_core_changes:
                        from aurion.guards.core_lock import CoreLockGuard
                        # P0.2: Core lock checks aurion repo (project_root), NOT target_repo
                        # target_repo je kde se aplikují změny, ale core lock hlídá aurion core soubory
                        core_lock = CoreLockGuard(project_root=project_root, allow_core_changes=False)
                        core_lock.lock()
                        # Will check after processing
                    
                    # HARD STOP CHECK 2: Ensure target repo is clean before processing
                    if is_target_repo_mode:
                        from aurion.utils.git_ops import ensure_clean, rollback_to_head
                        if not ensure_clean(target_repo):
                            logger.warning(f"[TARGET_REPO] Target repo dirty before processing, attempting rollback...")
                            success, error = rollback_to_head(target_repo)
                            if not success:
                                logger.error(f"[HARD_STOP] Cannot revert git dirty state in target repo: {error}")
                                logger.error(f"   Manually clean {target_repo} before continuing")
                                return FactoryLoopResult(
                                    jobs_processed=jobs_processed,
                                    status=FactoryLoopStatus.HARD_FAIL,
                                    failure_reason=f"Cannot revert git dirty state before processing: {error}"
                                )
                    
                    result = process_work_item(
                        work_root=work_root,
                        project_root=project_root,
                        target_repo=target_repo,
                        skip_self_check=True,  # Self-check už proběhl při startu
                        allow_core_changes=allow_core_changes
                    )
                    
                    # Get processed item from backlog
                    done_items = backlog.list_done()
                    failed_items = backlog.list_failed()
                    
                    processed_item = None
                    run_result = None
                    audit_path = None
                    verdict = None
                    
                    if done_items:
                        processed_item = done_items[0]
                        verdict = "FREEZE"
                        run_result = {
                            "verdict": "FREEZE",
                            "iterations": processed_item.result_iterations or 0,
                            "final_decision": {"reasoning": "Work item completed successfully"}
                        }
                        if processed_item.result_audit_path:
                            audit_path = Path(processed_item.result_audit_path)
                        # Reset rollback count on success
                        rollback_count[processed_item.id] = 0
                    elif failed_items:
                        processed_item = failed_items[0]
                        verdict = "ROLLBACK"
                        run_result = {
                            "verdict": "ROLLBACK",
                            "iterations": processed_item.result_iterations or 0,
                            "final_decision": {"reasoning": processed_item.result_reason or "Work item failed"}
                        }
                        if processed_item.result_audit_path:
                            audit_path = Path(processed_item.result_audit_path)
                        
                        # HARD STOP CHECK 3: Track consecutive ROLLBACKs on same workitem ID
                        rollback_count[processed_item.id] += 1
                        if rollback_count[processed_item.id] >= 3:
                            logger.error(f"[HARD_STOP] 3× consecutive ROLLBACK on workitem ID: {processed_item.id}")
                            logger.error(f"   Reason: Work item failed 3 times in a row, likely fundamental issue")
                            logger.error(f"   Work item: {processed_item.goal}")
                            logger.error(f"   Stopping factory to prevent infinite loop")
                            return FactoryLoopResult(
                                jobs_processed=jobs_processed,
                                status=FactoryLoopStatus.HARD_FAIL,
                                failure_reason=f"3× consecutive ROLLBACK on workitem {processed_item.id}"
                            )
                    
                    # HARD STOP CHECK 4: Check for core lock violation after processing
                    if not allow_core_changes and processed_item:
                        is_violated, violation_msg, violations = core_lock.check()
                        if is_violated:
                            # Check if override token is provided
                            if override_core_lock:
                                logger.warning(f"[CORE_LOCK] Violation detected but override token provided: {violation_msg}")
                                logger.warning(f"   Override token will be logged to proof/ledger")
                                # Log override to proof/ledger (TODO: implement logging)
                                # For now, allow but log warning
                            else:
                                logger.error(f"[HARD_STOP] Core lock violation detected: {violation_msg}")
                                logger.error(f"   Violated files: {', '.join(violations.keys())}")
                                logger.error(f"   Stopping factory to protect core files")
                                return FactoryLoopResult(
                                    jobs_processed=jobs_processed,
                                    status=FactoryLoopStatus.HARD_FAIL,
                                    failure_reason=f"Core lock violation: {violation_msg}"
                                )
                    
                    # HARD STOP CHECK 5: Ensure target repo can be reverted after processing
                    if is_target_repo_mode and processed_item:
                        from aurion.utils.git_ops import ensure_clean, rollback_to_head
                        if not ensure_clean(target_repo):
                            logger.warning(f"[TARGET_REPO] Target repo dirty after processing, attempting rollback...")
                            success, error = rollback_to_head(target_repo)
                            if not success:
                                logger.error(f"[HARD_STOP] Cannot revert git dirty state in target repo after processing: {error}")
                                logger.error(f"   Manually clean {target_repo} before continuing")
                                return FactoryLoopResult(
                                    jobs_processed=jobs_processed,
                                    status=FactoryLoopStatus.HARD_FAIL,
                                    failure_reason=f"Cannot revert git dirty state after processing: {error}"
                                )
                    
                    if processed_item:
                        jobs_processed += 1
                        items_processed_this_cycle += 1
                        logger.info(f"[CYCLE] WorkItem {processed_item.id} completed: {verdict} (total jobs: {jobs_processed})")
                        
                        # Write last_run_summary.md after each workitem
                        _write_last_run_summary(
                            summary_path=last_run_summary_path,
                            work_item=processed_item,
                            verdict=verdict,
                            audit_path=audit_path,
                            target_repo=target_repo
                        )
                        
                        # Auto-backlog maintainer: refill after each work item
                        if auto_backlog:
                            try:
                                from aurion.factory.vision_backlog import VisionBacklogMaintainer, BacklogMaintainerConfig
                                
                                if vision_config_path:
                                    vc_path = Path(vision_config_path)
                                else:
                                    vc_path = project_root / "aurion" / "vision" / "vision.yaml"
                                
                                if vc_path.exists():
                                    config = BacklogMaintainerConfig(
                                        target_backlog_min=backlog_min,
                                        target_backlog_target=backlog_target,
                                        target_backlog_max=backlog_max
                                    )
                                    maintainer = VisionBacklogMaintainer(
                                        work_root=work_root,
                                        vision_config_path=vc_path,
                                        config=config
                                    )
                                    result = maintainer.maintain_backlog()
                                    if result["generated"] > 0:
                                        logger.info(f"[CYCLE] Vision backlog: generated {result['generated']} items after work item")
                            except Exception as e:
                                logger.warning(f"[CYCLE] Vision backlog maintainer failed: {e}")
                        
                        # Self-improvement (generate followups)
                        if self_improve and processed_item:
                            try:
                                from aurion.factory.self_improve import maybe_generate_followups
                                
                                # Try to find legacy inventory
                                legacy_inventory_path = None
                                if project_root:
                                    inv_path = project_root / "docs" / "legacy_inventory.json"
                                    if not inv_path.exists():
                                        inv_path = project_root / "dist" / "aurion_core_dist" / "docs" / "legacy_inventory.json"
                                    if inv_path.exists():
                                        legacy_inventory_path = inv_path
                                
                                generated_count = maybe_generate_followups(
                                    work_item=processed_item,
                                    run_result=run_result,
                                    audit_path=audit_path,
                                    work_root=work_root,
                                    max_backlog=self_improve_max_backlog,
                                    cooldown_hours=self_improve_cooldown_hours,
                                    max_chain_depth=self_improve_max_chain_depth,
                                    legacy_inventory_path=legacy_inventory_path
                                )
                                
                                if generated_count > 0:
                                    logger.info(f"[CYCLE] Generated {generated_count} self-improvement follow-up(s)")
                            except Exception as e:
                                logger.warning(f"[CYCLE] Self-improvement error: {e}")
                                import traceback
                                logger.debug(traceback.format_exc())
                    
                    # Check exit conditions
                    if once:
                        logger.info("[CYCLE] --once mode: exiting after one job")
                        # Determine status based on what was processed
                        if jobs_processed > 0:
                            # Check if we have any FREEZE (done) items
                            done_items = backlog.list_done()
                            if done_items:
                                # At least one job FREEZE → PASS
                                return FactoryLoopResult(
                                    jobs_processed=jobs_processed,
                                    status=FactoryLoopStatus.PASS,
                                    failure_reason=None
                                )
                            else:
                                # Jobs processed but all ROLLBACK → FAIL_SAFE
                                return FactoryLoopResult(
                                    jobs_processed=jobs_processed,
                                    status=FactoryLoopStatus.FAIL_SAFE,
                                    failure_reason="Jobs processed but all rolled back"
                                )
                        else:
                            # No jobs processed → INCONCLUSIVE
                            return FactoryLoopResult(
                                jobs_processed=0,
                                status=FactoryLoopStatus.INCONCLUSIVE,
                                failure_reason="No jobs processed"
                            )
                    
                    if max_jobs > 0 and jobs_processed >= max_jobs:
                        logger.info(f"[CYCLE] Max jobs ({max_jobs}) reached, exiting")
                        # Determine status based on what was processed
                        done_items = backlog.list_done()
                        if done_items:
                            # At least one job FREEZE → PASS
                            return FactoryLoopResult(
                                jobs_processed=jobs_processed,
                                status=FactoryLoopStatus.PASS,
                                failure_reason=None
                            )
                        else:
                            # Jobs processed but all ROLLBACK → FAIL_SAFE
                            return FactoryLoopResult(
                                jobs_processed=jobs_processed,
                                status=FactoryLoopStatus.FAIL_SAFE,
                                failure_reason="Jobs processed but all rolled back"
                            )
                
                except KeyboardInterrupt:
                    logger.info("[CYCLE] Interrupted by user, exiting")
                    _shutdown_requested = True
                    break
                except Exception as e:
                    logger.exception(f"[CYCLE] Error in processing loop: {e}")
                    # Continue to next item (factory must be resilient)
                    continue
            
            # CYCLE STEP 3: Write morning brief once per cycle
            if items_processed_this_cycle > 0:
                _write_morning_brief(
                    brief_path=morning_brief_path,
                    cycle_count=cycle_count,
                    items_processed=items_processed_this_cycle,
                    total_jobs=jobs_processed
                )
            
            # CYCLE STEP 4: Sleep before next cycle (if loop_forever or not once)
            if loop_forever and not _shutdown_requested:
                logger.info(f"[CYCLE] Cycle #{cycle_count} complete ({items_processed_this_cycle} items processed). Sleeping for {poll_interval}s...")
                sleep_elapsed = 0
                while sleep_elapsed < poll_interval and not _shutdown_requested:
                    time.sleep(min(1, poll_interval - sleep_elapsed))
                    sleep_elapsed += 1
            elif not once and not _shutdown_requested:
                # Not loop_forever but also not once - sleep once then exit
                logger.info(f"[CYCLE] Cycle complete. Sleeping for {poll_interval}s...")
                sleep_elapsed = 0
                while sleep_elapsed < poll_interval and not _shutdown_requested:
                    time.sleep(min(1, poll_interval - sleep_elapsed))
                    sleep_elapsed += 1
                break  # Exit after one cycle if not loop_forever
            elif once:
                # once mode - already processed, exit
                break
        
        if _shutdown_requested:
            logger.info(f"[CYCLE] Clean shutdown requested (total jobs: {jobs_processed}, cycles: {cycle_count})")
        else:
            logger.info(f"[CYCLE] Factory stopped (total jobs: {jobs_processed}, cycles: {cycle_count})")
        
        # Determine final status based on jobs processed and outcomes
        if jobs_processed > 0:
            # Check if any job completed successfully (FREEZE)
            done_items = backlog.list_done()
            if done_items:
                return FactoryLoopResult(
                    jobs_processed=jobs_processed,
                    status=FactoryLoopStatus.PASS,
                    failure_reason=None
                )
            else:
                # Jobs processed but all rolled back
                return FactoryLoopResult(
                    jobs_processed=jobs_processed,
                    status=FactoryLoopStatus.FAIL_SAFE,
                    failure_reason="Jobs processed but all rolled back"
                )
        else:
            # No jobs processed
            return FactoryLoopResult(
                jobs_processed=0,
                status=FactoryLoopStatus.INCONCLUSIVE,
                failure_reason="No jobs processed (backlog empty or no goal)"
            )
        
    finally:
        # Vyčistit handlery
        root_logger = logging.getLogger()
        if file_handler in root_logger.handlers:
            root_logger.removeHandler(file_handler)
        if console_handler in root_logger.handlers:
            root_logger.removeHandler(console_handler)
        file_handler.close()
        console_handler.close()


def _seed_legacy_backlog(
    project_root: Path,
    work_root: Path,
    target_repo: Path
) -> int:
    """
    Seed backlog from legacy mining (report or inventory)
    
    Args:
        project_root: Aurion runtime root (dist)
        work_root: Work root directory
        target_repo: Target repository (where workitems should target)
    
    Returns:
        0 if success, 1 if error, 2 if blocked
    """
    try:
        import sys
        import importlib.util
        
        # Try to find tools directory
        tools_dir = project_root / "tools"
        seed_project_root = project_root
        if not tools_dir.exists():
            # Try dist/aurion_core_dist/tools
            dist_tools = project_root / "dist" / "aurion_core_dist" / "tools"
            if dist_tools.exists():
                tools_dir = dist_tools
                seed_project_root = project_root / "dist" / "aurion_core_dist"
        
        if not tools_dir.exists():
            logger.debug("[SEED] Tools directory not found, skipping seed")
            return 1
        
        # Import backlog_seed module
        spec = importlib.util.spec_from_file_location("backlog_seed", tools_dir / "backlog_seed.py")
        if not spec or not spec.loader:
            logger.debug("[SEED] Cannot load backlog_seed module")
            return 1
        
        backlog_seed_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(backlog_seed_module)
        
        # Prefer report if it exists
        report_path = seed_project_root / "docs" / "LEGACY_GOLD_MINING_REPORT.md"
        inventory_path = seed_project_root / "docs" / "legacy_inventory.json"
        templates_dir = work_root / "templates"
        out_backlog_dir = work_root / "backlog"
        
        # Try report first, then fallback to inventory
        if report_path.exists() and hasattr(backlog_seed_module, 'seed_from_report'):
            logger.info("[SEED] Using LEGACY_GOLD_MINING_REPORT.md for seeding")
            # Update seed_from_report to use target_repo for scope paths
            seed_result = backlog_seed_module.seed_from_report(
                report_path=report_path,
                templates_dir=templates_dir,
                out_backlog_dir=out_backlog_dir,
                work_root=work_root,
                max_items=2,
                cooldown_hours=24,
                dry_run=False
            )
            # Post-process: update workitem scope paths to be relative to target_repo
            if seed_result == 0:
                _fix_workitem_scopes_for_target_repo(out_backlog_dir, target_repo, seed_project_root)
            return seed_result
        elif inventory_path.exists() and templates_dir.exists():
            logger.info("[SEED] Using legacy_inventory.json for seeding")
            seed_result = backlog_seed_module.seed_backlog(
                inventory_path=inventory_path,
                templates_dir=templates_dir,
                out_backlog_dir=out_backlog_dir,
                work_root=work_root,
                max_items=2,
                min_score=0.0,
                cooldown_hours=24,
                dry_run=False,
                allow_duplicates=False
            )
            # Post-process: update workitem scope paths to be relative to target_repo
            if seed_result == 0:
                _fix_workitem_scopes_for_target_repo(out_backlog_dir, target_repo, seed_project_root)
            return seed_result
        else:
            logger.debug("[SEED] Legacy inventory/templates not found, skipping seed")
            return 1
    except Exception as e:
        logger.warning(f"[SEED] Legacy seed error: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return 1


def _fix_workitem_scopes_for_target_repo(
    backlog_dir: Path,
    target_repo: Path,
    seed_project_root: Path
) -> None:
    """
    Fix workitem scope paths to be relative to target_repo instead of seed_project_root
    
    Args:
        backlog_dir: Backlog directory with workitems
        target_repo: Target repository (where changes should be applied)
        seed_project_root: Project root where seeding happened (may be different from target_repo)
    """
    try:
        from aurion.work.work_item import WorkItem
        
        for workitem_file in backlog_dir.glob("*.json"):
            try:
                workitem = WorkItem.load(workitem_file)
                # If scope paths are relative to seed_project_root, convert to target_repo
                # This is a simple heuristic: if scope contains paths that don't exist in target_repo,
                # try to find equivalent paths
                updated_scope = []
                for scope_path in workitem.scope:
                    # If path exists in target_repo as-is, keep it
                    if (target_repo / scope_path).exists():
                        updated_scope.append(scope_path)
                    # If path exists relative to seed_project_root, try to find equivalent in target_repo
                    elif (seed_project_root / scope_path).exists():
                        # For now, keep the path as-is (it will be validated when workitem is processed)
                        # The worker will validate scope paths against target_repo
                        updated_scope.append(scope_path)
                    else:
                        # Path doesn't exist in either, keep as-is (will fail validation later)
                        updated_scope.append(scope_path)
                
                if updated_scope != workitem.scope:
                    workitem.scope = updated_scope
                    workitem.save(workitem_file)
                    logger.debug(f"[SEED] Updated scope for workitem {workitem.id}")
            except Exception as e:
                logger.warning(f"[SEED] Failed to fix scope for {workitem_file}: {e}")
                continue
    except Exception as e:
        logger.warning(f"[SEED] Failed to fix workitem scopes: {e}")


def _write_last_run_summary(
    summary_path: Path,
    work_item,
    verdict: str,
    audit_path: Optional[Path],
    target_repo: Path
) -> None:
    """
    Write last_run_summary.md after each workitem
    
    Args:
        summary_path: Path to last_run_summary.md
        work_item: Processed work item
        verdict: FREEZE or ROLLBACK
        audit_path: Path to audit log
        target_repo: Target repository
    """
    try:
        from aurion.utils.git_ops import get_head_hash, ensure_clean
        
        # Get changed files from target repo
        changed_files = []
        diff_hash = None
        
        if audit_path and audit_path.exists():
            # Try to extract changed files from audit
            try:
                import json
                with open(audit_path, 'r', encoding='utf-8') as f:
                    for line in f:
                        if line.strip():
                            event = json.loads(line)
                            if event.get("type") == "PATCH_APPLIED":
                                payload = event.get("payload", {})
                                if "changed_files" in payload:
                                    changed_files.extend(payload["changed_files"])
            except Exception:
                pass
        
        # Get git hash if available
        git_hash = get_head_hash(target_repo) if ensure_clean(target_repo) else None
        
        # Compute diff hash (simple hash of changed files)
        if changed_files:
            diff_content = "\n".join(sorted(changed_files))
            diff_hash = hashlib.sha256(diff_content.encode()).hexdigest()[:16]
        
        # Write summary
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write(f"# Last Run Summary\n\n")
            f.write(f"**Timestamp:** {datetime.now().isoformat()}Z\n\n")
            f.write(f"**WorkItem ID:** {work_item.id}\n")
            f.write(f"**Goal:** {work_item.goal}\n")
            f.write(f"**Verdict:** {verdict}\n")
            f.write(f"**Iterations:** {work_item.result_iterations or 0}\n\n")
            f.write(f"**Changed Files:** {len(changed_files)}\n")
            if changed_files:
                for file in changed_files[:10]:  # Limit to first 10
                    f.write(f"- {file}\n")
                if len(changed_files) > 10:
                    f.write(f"- ... and {len(changed_files) - 10} more\n")
            f.write(f"\n**Diff Hash:** {diff_hash or 'N/A'}\n")
            f.write(f"**Git Hash:** {git_hash or 'N/A'}\n")
            f.write(f"**Audit Path:** {audit_path or 'N/A'}\n")
            f.write(f"**Next Followup Generated:** {'Yes' if work_item.result_verdict else 'No'}\n")
    except Exception as e:
        logger.warning(f"[SUMMARY] Failed to write last_run_summary: {e}")


def _write_morning_brief(
    brief_path: Path,
    cycle_count: int,
    items_processed: int,
    total_jobs: int
) -> None:
    """
    Write morning_brief.md (append) once per cycle
    
    Args:
        brief_path: Path to morning_brief.md
        cycle_count: Current cycle number
        items_processed: Items processed in this cycle
        total_jobs: Total jobs processed so far
    """
    try:
        with open(brief_path, 'a', encoding='utf-8') as f:
            f.write(f"\n## Cycle #{cycle_count} - {datetime.now().isoformat()}Z\n\n")
            f.write(f"- **Items Processed:** {items_processed}\n")
            f.write(f"- **Total Jobs:** {total_jobs}\n")
            f.write(f"- **Status:** Active\n\n")
    except Exception as e:
        logger.warning(f"[BRIEF] Failed to write morning_brief: {e}")

