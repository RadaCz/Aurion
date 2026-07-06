"""
Backlog Sanitization

Quarantines malformed backlog items before processing.
"""
import json
import logging
import shutil
from pathlib import Path
from typing import Dict, Any, Tuple
from dataclasses import dataclass

from aurion.work.work_item import WorkItem, WorkItemStatus, WorkItemSource

logger = logging.getLogger(__name__)


@dataclass
class SanitizeStats:
    """Statistics from backlog sanitization"""
    total_files: int = 0
    quarantined: int = 0
    ok: int = 0
    errors: Dict[str, str] = None  # filename -> error message
    
    def __post_init__(self):
        if self.errors is None:
            self.errors = {}


def sanitize_backlog(work_root: Path) -> SanitizeStats:
    """
    Sanitize backlog by moving invalid items to work/failed/
    
    For each work/backlog/*.json:
    - Try to load and validate as WorkItem
    - If fails: move to work/failed/<same filename>
    - Write work/failed/<name>.error.txt with exception message
    
    Args:
        work_root: Work root directory
        
    Returns:
        SanitizeStats with counts
    """
    stats = SanitizeStats()
    
    backlog_dir = work_root / "backlog"
    failed_dir = work_root / "failed"
    
    # Create directories
    backlog_dir.mkdir(parents=True, exist_ok=True)
    failed_dir.mkdir(parents=True, exist_ok=True)
    
    # Process each JSON file in backlog
    for item_file in backlog_dir.glob("*.json"):
        stats.total_files += 1
        
        try:
            # Try to load and validate
            # WorkItem.load() may raise ValueError for invalid source/status
            work_item = WorkItem.load(item_file)
            
            # Basic validation: check that required fields exist
            if not work_item.id:
                raise ValueError("WorkItem missing required field: id")
            if not work_item.goal:
                raise ValueError("WorkItem missing required field: goal")
            # Note: status and source are already validated by WorkItem.__post_init__ and from_dict
            # But we check enum membership explicitly for safety
            if not isinstance(work_item.status, WorkItemStatus):
                raise ValueError(f"WorkItem has invalid status: {work_item.status}")
            if not isinstance(work_item.source, WorkItemSource):
                raise ValueError(f"WorkItem has invalid source: {work_item.source}")
            
            # Item is valid
            stats.ok += 1
            logger.debug(f"[SANITIZE] OK: {item_file.name}")
            
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            # Item is invalid - quarantine it
            error_msg = str(e)
            stats.quarantined += 1
            stats.errors[item_file.name] = error_msg
            
            logger.warning(f"[SANITIZE] Quarantining invalid item: {item_file.name} - {error_msg}")
            
            # Move to failed directory
            failed_file = failed_dir / item_file.name
            try:
                shutil.move(str(item_file), str(failed_file))
                
                # Write error file
                error_file = failed_dir / f"{item_file.stem}.error.txt"
                with open(error_file, 'w', encoding='utf-8') as f:
                    f.write(f"Error loading WorkItem: {error_msg}\n")
                    f.write(f"Original file: {item_file}\n")
                    f.write(f"Quarantined at: {failed_file}\n")
                
                logger.info(f"[SANITIZE] Moved {item_file.name} to {failed_file}")
                
            except Exception as move_error:
                logger.error(f"[SANITIZE] Failed to move {item_file.name} to failed/: {move_error}")
                # Don't crash - continue with next file
    
    if stats.quarantined > 0:
        logger.warning(f"[SANITIZE] Quarantined {stats.quarantined} invalid item(s) from backlog")
    
    logger.info(f"[SANITIZE] Backlog sanitization complete: {stats.ok} OK, {stats.quarantined} quarantined, {stats.total_files} total")
    
    return stats

