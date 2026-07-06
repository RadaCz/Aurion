"""
AURION AUTONOMOUS WORKER v1.0 - Worker

Zpracovává WorkItemy z backlogu.
"""
import logging
import os
import sys
from pathlib import Path
from typing import Optional

from aurion.work.backlog import BacklogManager
from aurion.work.work_item import WorkItem
from aurion.work.work_item_to_contract import work_item_to_contract
from aurion.runner.runner import AurionRunner
from aurion.runner.defaults import CommandValidator
from aurion.runner.adapters.openai_planner import OpenAIPlanner
from aurion.runner.adapters.cursor_executor import CursorExecutor

logger = logging.getLogger(__name__)


def run_self_check(project_root: Path) -> bool:
    """
    Spustit self-check před prací
    
    Returns:
        True pokud self-check prošel, False jinak
    """
    try:
        import subprocess
        self_check_script = project_root / "tools" / "self_check.py"
        if not self_check_script.exists():
            # Zkusit najít v dist/aurion_core_dist
            dist_root = project_root.parent if project_root.name == "dist" else project_root
            self_check_script = dist_root / "tools" / "self_check.py"
        
        if not self_check_script.exists():
            logger.warning("self_check.py not found, skipping self-check")
            return True  # Pokud není self-check, pokračuj (ale varuj)
        
        result = subprocess.run(
            [sys.executable, str(self_check_script)],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=300
        )
        
        if result.returncode == 0:
            logger.info("Self-check passed")
            return True
        else:
            logger.error(f"Self-check failed: {result.stderr}")
            return False
    except Exception as e:
        logger.error(f"Self-check error: {e}")
        return False


def process_work_item(
    work_root: Optional[Path] = None,
    project_root: Optional[Path] = None,
    target_repo: Optional[Path] = None,
    skip_self_check: bool = False,
    allow_core_changes: bool = False
) -> int:
    """
    Zpracovat jeden WorkItem z backlogu
    
    Args:
        work_root: Root adresář pro work systém (default: work/)
        project_root: Root projektu (default: CWD) - aurion runtime
        target_repo: Cílová repository, kde se aplikují změny (default: project_root)
        skip_self_check: Přeskočit self-check (not recommended)
        allow_core_changes: Povolit změny v posvátných core souborech (default: False)
    
    Returns:
        0 pokud úspěch, 1 pokud chyba
    """
    try:
        # Nastavit project root
        if project_root is None:
            project_root = Path.cwd()
        project_root = Path(project_root)
        
        # Nastavit work root
        if work_root is None:
            from aurion.work.work_root import get_work_root
            work_root = get_work_root(project_root)
        work_root = Path(work_root).resolve()
        
        # Initialize Registry/Proof/Ledger directories (even if run fails)
        # This ensures work/contracts, work/proofs, work/ledger exist
        from aurion.work.registry import ContractRegistry, RunLedger
        from aurion.work.proof import ProofPackager
        
        # Initialize (this creates directories)
        registry = ContractRegistry(work_root)
        ledger = RunLedger(work_root)
        proof_packager = ProofPackager(work_root)
        
        # Nastavit target_repo (default: project_root)
        if target_repo is None:
            target_repo = project_root
        target_repo = Path(target_repo)
        
        print(f"[WORK] Autonomous Worker v1.0")
        print(f"   Work root: {work_root}")
        print(f"   Project root: {project_root} (aurion runtime)")
        print(f"   Target repo: {target_repo} (where changes are applied)")
        print()
        
        # Self-trust gate
        if not skip_self_check:
            print("[WORK] Running self-check...")
            if not run_self_check(project_root):
                print("[FAIL] Self-check failed. Refusing to work.")
                print("   Fix self-check issues before processing work items.")
                print("   Use --skip-self-check to bypass (not recommended).")
                return 1
            print("[OK] Self-check passed")
            print()
        
        # Vytvořit backlog manager
        backlog = BacklogManager(work_root)
        
        # Získat další WorkItem
        work_item = backlog.get_next_work_item()
        if not work_item:
            print("[INFO] No work items in backlog")
            print("   Add WorkItem JSON files to work/backlog/ to start processing")
            return 0
        
        print(f"[WORK] Processing WorkItem: {work_item.id}")
        print(f"   Goal: {work_item.goal}")
        print(f"   Scope: {work_item.scope}")
        print()
        
        # Přesunout do in_progress
        backlog.move_to_in_progress(work_item)
        
        try:
            # Převést WorkItem na Contract
            # DŮLEŽITÉ: project_root je runtime root (dist root), target_repo je kde se aplikují změny
            # Pro normalizaci cest musíme použít project_root (dist root), aby tools/self_check.py fungoval
            contract = work_item_to_contract(work_item, target_repo, project_root=project_root)
            
            # Vytvořit pluginy (autonomous mode: openai:local + cursor)
            planner = OpenAIPlanner(mode="local")
            executor = CursorExecutor(
                project_root=target_repo,  # Executor aplikuje změny v target_repo
                cmd_bridge=os.getenv("CURSOR_BRIDGE_CMD", "python tools/cursor_bridge.py")
            )
            validator = CommandValidator()
            
            # Vytvořit runner (s core lock - default: no core changes allowed)
            # Runner používá target_repo pro aplikaci změn, ale project_root pro audit/logs
            runner = AurionRunner(
                project_root=target_repo,  # Runner pracuje v target_repo
                planner=planner,
                executor=executor,
                validator=validator,
                allow_core_changes=allow_core_changes
            )
            
            # Vytvořit unikátní audit filename (timestamp + workitem id)
            # Audit zůstává v project_root (aurion runtime), ne v target_repo
            from datetime import datetime
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            audit_filename = f"audit_work_{work_item.id}_{timestamp}.jsonl"
            audit_out = project_root / "logs" / "aurion_core" / "audit" / audit_filename
            # Vytvořit adresář před spuštěním runneru (aby git clean ho nesmazal)
            audit_out.parent.mkdir(parents=True, exist_ok=True)
            # Vytvořit prázdný soubor, aby git clean ho nesmazal
            audit_out.touch()
            
            # Spustit běh
            result = runner.run(
                contract=contract,
                max_iterations=work_item.max_iterations,
                audit_out=audit_out,
                overwrite_audit=True,  # Vždy nový audit pro work item
                append_audit=False  # Nikdy neappendovat pro work items
            )
            
            # Získat audit path
            audit_path = result.get("audit_path")
            verdict = result.get("verdict")
            iterations = result.get("iterations", 0)
            final_decision = result.get("final_decision")
            run_id = result.get("run_id", f"work_{work_item.id}")
            
            # Aktualizovat work_item s výsledky
            work_item.result_verdict = verdict
            work_item.result_iterations = iterations
            
            # Vytvořit proof bundle a zapsat do ledgeru (i při ROLLBACK)
            try:
                from datetime import datetime
                from aurion.work.registry import LedgerEntry
                
                # Registrovat kontrakt
                contract_id = registry.register(contract, source="worker")
                
                # Vytvořit ledger entry
                started_at = result.get("started_at", datetime.now().isoformat() + "Z")
                ended_at = result.get("ended_at", datetime.now().isoformat() + "Z")
                duration_ms = result.get("duration_ms", 0)
                
                ledger_entry = LedgerEntry(
                    run_id=run_id,
                    started_at=started_at,
                    ended_at=ended_at,
                    duration_ms=duration_ms,
                    mode="worker",
                    contract_id=contract_id,
                    goal_summary=work_item.goal[:100] if work_item.goal else "",
                    verdict=verdict,
                    validation_summary=result.get("validation_summary", {"passed": 0, "failed": 0, "skipped": 0}),
                    diff_summary=result.get("diff_summary", {"files_changed": 0}),
                    audit_path=str(audit_path) if audit_path else None,
                    stop_reason=result.get("stop_reason")
                )
                
                # Zapsat do ledgeru
                ledger.append(ledger_entry)
                
                # Vytvořit proof bundle (i při ROLLBACK)
                audit_paths = [Path(audit_path)] if audit_path and Path(audit_path).exists() else None
                proof_packager.create_bundle(
                    run_id=run_id,
                    contract=contract.to_dict(),
                    ledger_entry=ledger_entry.to_dict(),
                    audit_paths=audit_paths,
                    started_at=started_at,
                    ended_at=ended_at,
                    duration_ms=duration_ms,
                    verdict=verdict
                )
                logger.info(f"[WORK] Created proof bundle and ledger entry for run {run_id}")
            except Exception as e:
                logger.error(f"[WORK] Failed to create proof bundle/ledger entry: {e}")
                # Necháme pokračovat, ale logujeme chybu
            
            # Přesunout podle výsledku
            if verdict == "FREEZE":
                backlog.move_to_done(work_item, audit_path)
                print(f"[OK] WorkItem {work_item.id} completed (FREEZE)")
                print(f"   Audit: {audit_path}")
                return 0
            else:
                # Získat reason z final_decision nebo default
                reason = "Unknown reason"
                if final_decision:
                    if isinstance(final_decision, dict):
                        reason = final_decision.get("reasoning") or final_decision.get("justification", "Unknown reason")
                    else:
                        reason = str(final_decision)
                
                backlog.move_to_failed(work_item, reason, audit_path)
                print(f"[FAIL] WorkItem {work_item.id} failed (ROLLBACK)")
                print(f"   Reason: {reason}")
                print(f"   Audit: {audit_path}")
                return 1
                
        except Exception as e:
            # Při chybě přesunout do failed
            error_msg = f"Exception during work: {str(e)}"
            logger.exception(error_msg)
            backlog.move_to_failed(work_item, error_msg, None)
            print(f"[ERROR] WorkItem {work_item.id} failed with exception")
            print(f"   Error: {error_msg}")
            return 1
            
    except Exception as e:
        print(f"[ERROR] Worker failed: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1

