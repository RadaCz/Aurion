"""
AURION AUDIT HYGIENE v1.0 - Enforced Audit Location

Single directory: work/audits/

Root repo MUST NOT contain audit_*.jsonl

Rotation + index: audits/index.json
"""
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import glob

logger = logging.getLogger(__name__)


def ensure_audit_directory(work_root: Path) -> Path:
    """
    Ensure work/audits/ directory exists
    
    Args:
        work_root: Work root
    
    Returns:
        Path to audits directory
    """
    audits_dir = work_root / "audits"
    audits_dir.mkdir(parents=True, exist_ok=True)
    return audits_dir


def check_root_audits(project_root: Path) -> Tuple[bool, List[str]]:
    """
    Check if root contains audit files (MUST NOT)
    
    Args:
        project_root: Project root
    
    Returns:
        (has_audits, audit_files)
    """
    audit_files = []
    
    # Check for audit_*.jsonl in root
    for pattern in ["audit_*.jsonl", "audit_*.json"]:
        matches = list(project_root.glob(pattern))
        audit_files.extend([str(f.relative_to(project_root)) for f in matches])
    
    # Also check for audit directories in root (except canonical logs/)
    for audit_dir in project_root.glob("audit*"):
        if audit_dir.is_dir() and "logs" not in str(audit_dir):
            audit_files.append(str(audit_dir.relative_to(project_root)))
    
    return len(audit_files) > 0, audit_files


def migrate_root_audits(project_root: Path, audits_dir: Path) -> int:
    """
    Migrate audit files from root to work/audits/
    
    Args:
        project_root: Project root
        audits_dir: Audits directory
    
    Returns:
        Number of files migrated
    """
    has_audits, audit_files = check_root_audits(project_root)
    
    if not has_audits:
        return 0
    
    migrated = 0
    for audit_file in audit_files:
        source = project_root / audit_file
        if source.exists():
            try:
                # Move to audits directory
                dest = audits_dir / source.name
                if dest.exists():
                    # Add timestamp to avoid collision
                    from datetime import datetime
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    dest = audits_dir / f"{source.stem}_{timestamp}{source.suffix}"
                
                source.rename(dest)
                logger.info(f"[AUDIT_HYGIENE] Migrated: {audit_file} → {dest.name}")
                migrated += 1
            except Exception as e:
                logger.warning(f"[AUDIT_HYGIENE] Failed to migrate {audit_file}: {e}")
    
    return migrated


def update_audit_index(audits_dir: Path) -> None:
    """
    Update audits/index.json with audit file list
    
    Args:
        audits_dir: Audits directory
    """
    index_path = audits_dir / "index.json"
    
    # Find all audit files
    audit_files = []
    for pattern in ["*.jsonl", "*.json"]:
        for audit_file in audits_dir.glob(pattern):
            if audit_file.name != "index.json":
                try:
                    stat = audit_file.stat()
                    audit_files.append({
                        "filename": audit_file.name,
                        "size": stat.st_size,
                        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat() + "Z"
                    })
                except Exception:
                    pass
    
    # Sort by modified time (newest first)
    audit_files.sort(key=lambda x: x["modified"], reverse=True)
    
    index = {
        "version": "1.0",
        "updated": datetime.now().isoformat() + "Z",
        "count": len(audit_files),
        "audits": audit_files
    }
    
    with open(index_path, 'w', encoding='utf-8') as f:
        json.dump(index, f, indent=2, ensure_ascii=False)
    
    logger.debug(f"[AUDIT_HYGIENE] Updated audit index: {len(audit_files)} files")


def rotate_audits(audits_dir: Path, keep_days: int = 30) -> int:
    """
    Rotate old audit files (archive or delete)
    
    Args:
        audits_dir: Audits directory
        keep_days: Keep audits for N days
    
    Returns:
        Number of files rotated
    """
    from datetime import datetime, timedelta
    
    cutoff = datetime.now() - timedelta(days=keep_days)
    rotated = 0
    
    archive_dir = audits_dir / "archive"
    archive_dir.mkdir(exist_ok=True)
    
    for audit_file in audits_dir.glob("*.jsonl"):
        if audit_file.name == "index.json":
            continue
        
        try:
            stat = audit_file.stat()
            modified = datetime.fromtimestamp(stat.st_mtime)
            
            if modified < cutoff:
                # Move to archive
                archive_path = archive_dir / audit_file.name
                if archive_path.exists():
                    archive_path = archive_dir / f"{audit_file.stem}_{modified.strftime('%Y%m%d_%H%M%S')}{audit_file.suffix}"
                
                audit_file.rename(archive_path)
                logger.debug(f"[AUDIT_HYGIENE] Rotated: {audit_file.name}")
                rotated += 1
        except Exception as e:
            logger.warning(f"[AUDIT_HYGIENE] Failed to rotate {audit_file.name}: {e}")
    
    return rotated

