"""
AURION AUTONOMOUS WORKER v1.0 - Backlog Manager

Spravuje WorkItemy v backlogu/in_progress/done/failed.
"""
import shutil
from pathlib import Path
from typing import List, Optional
import logging
from datetime import datetime

from aurion.work.work_item import WorkItem, WorkItemStatus

logger = logging.getLogger(__name__)


class BacklogManager:
    """
    Backlog Manager - spravuje WorkItemy
    
    Struktura:
    work/
      backlog/     # Čekající práce
      in_progress/  # Právě zpracováváno
      done/         # Úspěšně dokončeno
      failed/       # Selhalo
    """
    
    def __init__(self, work_root: Path):
        """
        Args:
            work_root: Root adresář pro work systém (default: work/)
        """
        self.work_root = Path(work_root)
        self.backlog_dir = self.work_root / "backlog"
        self.in_progress_dir = self.work_root / "in_progress"
        self.done_dir = self.work_root / "done"
        self.failed_dir = self.work_root / "failed"
        
        # Vytvořit adresáře
        for dir_path in [self.backlog_dir, self.in_progress_dir, self.done_dir, self.failed_dir]:
            dir_path.mkdir(parents=True, exist_ok=True)
    
    def _find_work_item_file(self, work_item_id: str) -> Optional[Path]:
        """
        Najít soubor WorkItemu podle ID (nezávisle na názvu souboru)
        
        Args:
            work_item_id: ID WorkItemu
        
        Returns:
            Path k souboru nebo None pokud není nalezen
        """
        # Prohledat backlog
        for item_file in self.backlog_dir.glob("*.json"):
            try:
                work_item = WorkItem.load(item_file)
                if work_item.id == work_item_id:
                    return item_file
            except Exception as e:
                logger.warning(f"Failed to load work item {item_file}: {e}")
                continue
        
        # Prohledat in_progress
        for item_file in self.in_progress_dir.glob("*.json"):
            try:
                work_item = WorkItem.load(item_file)
                if work_item.id == work_item_id:
                    return item_file
            except Exception as e:
                logger.warning(f"Failed to load work item {item_file}: {e}")
                continue
        
        return None
    
    def get_next_work_item(self) -> Optional[WorkItem]:
        """
        Získat další WorkItem z backlogu (podle priority)
        
        Returns:
            WorkItem nebo None pokud je backlog prázdný
        """
        backlog_items = []
        
        for item_file in self.backlog_dir.glob("*.json"):
            try:
                work_item = WorkItem.load(item_file)
                if work_item.status == WorkItemStatus.PENDING:
                    backlog_items.append(work_item)
            except Exception as e:
                logger.warning(f"Failed to load work item {item_file}: {e}")
                continue
        
        if not backlog_items:
            return None
        
        # Seřadit podle priority (vyšší = důležitější)
        backlog_items.sort(key=lambda x: x.priority, reverse=True)
        
        return backlog_items[0]
    
    def move_to_in_progress(self, work_item: WorkItem) -> None:
        """Přesunout WorkItem do in_progress"""
        # Najít soubor podle ID (nezávisle na názvu)
        source_file = self._find_work_item_file(work_item.id)
        if not source_file:
            raise FileNotFoundError(f"WorkItem {work_item.id} not found in backlog or in_progress")
        
        # Vytvořit target file s ID jako názvem (pro konzistenci)
        target_file = self.in_progress_dir / f"{work_item.id}.json"
        
        work_item.status = WorkItemStatus.IN_PROGRESS
        work_item.updated_at = datetime.now().isoformat() + "Z"
        work_item.save(target_file)
        
        if source_file != target_file:
            source_file.unlink()
        
        logger.info(f"Moved WorkItem {work_item.id} to in_progress")
    
    def move_to_done(self, work_item: WorkItem, audit_path: Optional[Path] = None) -> None:
        """Přesunout WorkItem do done (FREEZE)"""
        # Najít soubor podle ID (nezávisle na názvu)
        source_file = self._find_work_item_file(work_item.id)
        if not source_file or source_file.parent != self.in_progress_dir:
            raise FileNotFoundError(f"WorkItem {work_item.id} not found in in_progress")
        
        # Vytvořit target file s ID jako názvem (pro konzistenci)
        target_file = self.done_dir / f"{work_item.id}.json"
        
        work_item.status = WorkItemStatus.DONE
        work_item.result_verdict = "FREEZE"
        work_item.updated_at = datetime.now().isoformat() + "Z"
        if audit_path:
            work_item.result_audit_path = str(audit_path)
        
        work_item.save(target_file)
        source_file.unlink()
        
        logger.info(f"Moved WorkItem {work_item.id} to done (FREEZE)")
    
    def move_to_failed(self, work_item: WorkItem, reason: str, audit_path: Optional[Path] = None) -> None:
        """Přesunout WorkItem do failed (ROLLBACK)"""
        # Najít soubor podle ID (nezávisle na názvu)
        source_file = self._find_work_item_file(work_item.id)
        if not source_file:
            # Pokud soubor není nalezen, zkusit vytvořit nový v failed/ (možná byl smazán git clean)
            logger.warning(f"WorkItem {work_item.id} not found in backlog/in_progress, creating in failed/")
            target_file = self.failed_dir / f"{work_item.id}.json"
            work_item.status = WorkItemStatus.FAILED
            work_item.result_verdict = "ROLLBACK"
            work_item.result_reason = reason
            work_item.updated_at = datetime.now().isoformat() + "Z"
            if audit_path:
                work_item.result_audit_path = str(audit_path)
            work_item.save(target_file)
            logger.info(f"Created WorkItem {work_item.id} in failed (ROLLBACK): {reason}")
            return
        
        if source_file.parent != self.in_progress_dir:
            # Pokud je v backlogu, přesunout přes in_progress
            logger.warning(f"WorkItem {work_item.id} found in {source_file.parent}, moving to failed")
        
        # Vytvořit target file s ID jako názvem (pro konzistenci)
        target_file = self.failed_dir / f"{work_item.id}.json"
        
        work_item.status = WorkItemStatus.FAILED
        work_item.result_verdict = "ROLLBACK"
        work_item.result_reason = reason
        work_item.updated_at = datetime.now().isoformat() + "Z"
        if audit_path:
            work_item.result_audit_path = str(audit_path)
        
        work_item.save(target_file)
        source_file.unlink()
        
        logger.info(f"Moved WorkItem {work_item.id} to failed (ROLLBACK): {reason}")
    
    def add_work_item(self, work_item: WorkItem) -> None:
        """Přidat WorkItem do backlogu"""
        # Použít ID jako název souboru (pro konzistenci)
        target_file = self.backlog_dir / f"{work_item.id}.json"
        work_item.status = WorkItemStatus.PENDING
        work_item.save(target_file)
        logger.info(f"Added WorkItem {work_item.id} to backlog")
    
    def list_backlog(self) -> List[WorkItem]:
        """Seznam všech WorkItemů v backlogu"""
        items = []
        for item_file in self.backlog_dir.glob("*.json"):
            try:
                work_item = WorkItem.load(item_file)
                items.append(work_item)
            except Exception as e:
                logger.warning(f"Failed to load work item {item_file}: {e}")
        return sorted(items, key=lambda x: x.priority, reverse=True)
    
    def list_in_progress(self) -> List[WorkItem]:
        """Seznam všech WorkItemů v in_progress"""
        items = []
        for item_file in self.in_progress_dir.glob("*.json"):
            try:
                work_item = WorkItem.load(item_file)
                items.append(work_item)
            except Exception as e:
                logger.warning(f"Failed to load work item {item_file}: {e}")
        return items
    
    def list_done(self) -> List[WorkItem]:
        """Seznam všech dokončených WorkItemů"""
        items = []
        for item_file in self.done_dir.glob("*.json"):
            try:
                work_item = WorkItem.load(item_file)
                items.append(work_item)
            except Exception as e:
                logger.warning(f"Failed to load work item {item_file}: {e}")
        return sorted(items, key=lambda x: x.updated_at, reverse=True)
    
    def list_failed(self) -> List[WorkItem]:
        """Seznam všech selhaných WorkItemů"""
        items = []
        for item_file in self.failed_dir.glob("*.json"):
            try:
                work_item = WorkItem.load(item_file)
                items.append(work_item)
            except Exception as e:
                logger.warning(f"Failed to load work item {item_file}: {e}")
        return sorted(items, key=lambda x: x.updated_at, reverse=True)

