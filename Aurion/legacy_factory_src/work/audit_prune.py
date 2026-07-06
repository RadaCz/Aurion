"""
AURION AUDIT PRUNE - Retention and Archival

Přesouvá staré audit soubory do archive/YYYYMMDD/ a volitelně je zipuje.
"""
import logging
import shutil
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Tuple

logger = logging.getLogger(__name__)


def audit_prune(
    audit_dir: Path,
    keep_days: int,
    zip_archives: bool = False
) -> int:
    """
    Přesunout staré audit soubory do archive/YYYYMMDD/
    
    Args:
        audit_dir: Adresář s audit soubory (logs/aurion_core/audit/)
        keep_days: Počet dní, které se mají zachovat (starší se archivují)
        zip_archives: Pokud True, zipne archivované soubory
    
    Returns:
        0 pokud úspěch, 1 pokud chyba
    """
    try:
        audit_dir = Path(audit_dir).resolve()
        
        if not audit_dir.exists():
            logger.warning(f"Audit directory does not exist: {audit_dir}")
            return 0  # Není chyba, pokud adresář neexistuje
        
        # Vypočítat cutoff date
        cutoff_date = datetime.now() - timedelta(days=keep_days)
        cutoff_timestamp = cutoff_date.timestamp()
        
        logger.info(f"[AUDIT-PRUNE] Pruning audits older than {keep_days} days (before {cutoff_date.date()})")
        logger.info(f"   Audit dir: {audit_dir}")
        
        # Najít všechny .jsonl soubory v audit_dir (ne v archive/)
        audit_files: List[Tuple[Path, datetime]] = []
        for audit_file in audit_dir.glob("*.jsonl"):
            # Přeskočit soubory v archive/ podsložkách
            if "archive" in audit_file.parts:
                continue
            
            try:
                # Získat modification time
                mtime = audit_file.stat().st_mtime
                file_date = datetime.fromtimestamp(mtime)
                
                if mtime < cutoff_timestamp:
                    audit_files.append((audit_file, file_date))
            except OSError as e:
                logger.warning(f"Failed to stat {audit_file}: {e}")
                continue
        
        if not audit_files:
            logger.info("[AUDIT-PRUNE] No old audit files to prune")
            return 0
        
        logger.info(f"[AUDIT-PRUNE] Found {len(audit_files)} audit files to archive")
        
        # Seskupit podle data (YYYYMMDD)
        files_by_date: dict[str, List[Path]] = {}
        for audit_file, file_date in audit_files:
            date_key = file_date.strftime("%Y%m%d")
            if date_key not in files_by_date:
                files_by_date[date_key] = []
            files_by_date[date_key].append(audit_file)
        
        # Přesunout do archive/YYYYMMDD/
        archive_base = audit_dir / "archive"
        archive_base.mkdir(exist_ok=True)
        
        total_moved = 0
        for date_key, files in files_by_date.items():
            archive_dir = archive_base / date_key
            archive_dir.mkdir(exist_ok=True)
            
            logger.info(f"[AUDIT-PRUNE] Archiving {len(files)} files to archive/{date_key}/")
            
            for audit_file in files:
                try:
                    dest_file = archive_dir / audit_file.name
                    # Pokud už existuje, přidat suffix
                    if dest_file.exists():
                        stem = audit_file.stem
                        suffix = audit_file.suffix
                        counter = 1
                        while dest_file.exists():
                            dest_file = archive_dir / f"{stem}_{counter}{suffix}"
                            counter += 1
                    
                    shutil.move(str(audit_file), str(dest_file))
                    total_moved += 1
                    logger.debug(f"   Moved: {audit_file.name} -> archive/{date_key}/{dest_file.name}")
                except OSError as e:
                    logger.error(f"Failed to move {audit_file}: {e}")
                    continue
            
            # Volitelně zipnout
            if zip_archives:
                zip_path = archive_dir.with_suffix('.zip')
                logger.info(f"[AUDIT-PRUNE] Zipping archive/{date_key}/ -> {zip_path.name}")
                
                try:
                    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                        for file_in_archive in archive_dir.glob("*"):
                            if file_in_archive.is_file():
                                zf.write(file_in_archive, file_in_archive.name)
                    
                    # Smazat původní adresář po úspěšném zipnutí
                    shutil.rmtree(archive_dir)
                    logger.info(f"   Zipped and removed archive/{date_key}/")
                except Exception as e:
                    logger.error(f"Failed to zip archive/{date_key}/: {e}")
                    # Pokračovat i když zip selhal
        
        logger.info(f"[AUDIT-PRUNE] Pruned {total_moved} audit files")
        return 0
        
    except Exception as e:
        logger.exception(f"[AUDIT-PRUNE] Error: {e}")
        return 1

