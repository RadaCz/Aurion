"""
AURION CORE 1.0 - Enforcement Providers

Plugin rozhraní pro FREEZE a ROLLBACK enforcement.
Default implementace bez externích závislostí.
"""
import hashlib
import json
import logging
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Protocol

logger = logging.getLogger(__name__)


class FreezeProvider(Protocol):
    """
    Plugin rozhraní pro FREEZE enforcement
    
    FREEZE = vytvoření "gold" stavu, referenční základna
    """
    def freeze(
        self,
        decision: Any,  # CoreDecision
        project_root: Path,
        audit: Any  # AuditLog nebo None
    ) -> Dict[str, Any]:
        """
        Vytvořit freeze (gold stav)
        
        Returns:
            {
                "freeze_id": str,
                "success": bool,
                "reason": str,
                "snapshot": Optional[Dict[str, Any]]
            }
        """
        ...


class RollbackProvider(Protocol):
    """
    Plugin rozhraní pro ROLLBACK enforcement
    
    ROLLBACK = bezpečnostní brzda, automatický, plně auditovaný
    """
    def rollback(
        self,
        decision: Any,  # CoreDecision
        project_root: Path,
        audit: Any,  # AuditLog nebo None
        snapshot: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Vykonat rollback
        
        Returns:
            {
                "rollback_id": str,
                "success": bool,
                "reason": str
            }
        
        Raises:
            RuntimeError: Pokud rollback selže (kritická chyba systému)
        """
        ...


class DefaultFreezeProvider:
    """
    Default implementace FREEZE (bez dev_orchestrator)
    
    Vytvoří:
    - freeze manifest JSON
    - workspace snapshot (metadata: seznam souborů + sha256)
    - git commit hash (pokud je repo git)
    """
    
    def freeze(
        self,
        decision: Any,
        project_root: Path,
        audit: Any = None
    ) -> Dict[str, Any]:
        """
        Vytvořit freeze (gold stav)
        """
        try:
            freeze_id = f"freeze_{decision.decision_id}"
            freezes_dir = project_root / "logs" / "aurion_core" / "freezes"
            freezes_dir.mkdir(parents=True, exist_ok=True)
            
            # Vytvořit workspace snapshot (metadata)
            snapshot = self._create_workspace_snapshot(project_root)
            
            # Vytvořit freeze manifest
            freeze_manifest = {
                "freeze_id": freeze_id,
                "decision_id": decision.decision_id,
                "contract_id": decision.contract_id,
                "timestamp": datetime.now().isoformat() + "Z",
                "repository_state_hash": decision.repository_state_hash,
                "snapshot": snapshot,
                "reasoning": decision.reasoning
            }
            
            freeze_file = freezes_dir / f"{freeze_id}.json"
            with open(freeze_file, 'w', encoding='utf-8') as f:
                json.dump(freeze_manifest, f, indent=2, ensure_ascii=False)
            
            logger.info(f"[AURION_CORE] FREEZE created: {freeze_id}")
            
            return {
                "freeze_id": freeze_id,
                "success": True,
                "reason": "Gold state created",
                "snapshot": snapshot
            }
        except Exception as e:
            logger.exception(f"[AURION_CORE] Failed to enforce FREEZE: {e}")
            return {
                "freeze_id": f"freeze_{decision.decision_id}",
                "success": False,
                "reason": f"Failed to create freeze: {str(e)}",
                "snapshot": None
            }
    
    def _create_workspace_snapshot(self, project_root: Path) -> Dict[str, Any]:
        """
        Vytvořit workspace snapshot (metadata: seznam souborů + sha256)
        
        Nezkopíruje gigabajty, jen metadata.
        """
        snapshot = {
            "timestamp": datetime.now().isoformat() + "Z",
            "project_root": str(project_root),
            "git_commit": self._get_git_commit_hash(project_root),
            "files": {}
        }
        
        # Projít soubory a vytvořit hash metadata
        # Ignorovat .git, logs, __pycache__, atd.
        ignore_patterns = {'.git', 'logs', '__pycache__', '.pytest_cache', '*.pyc', 'dist', 'build'}
        
        try:
            for file_path in project_root.rglob('*'):
                if file_path.is_file():
                    # Zkontrolovat, zda není ignorován
                    relative_path = file_path.relative_to(project_root)
                    if any(part in ignore_patterns or part.startswith('.') for part in relative_path.parts):
                        continue
                    
                    try:
                        # Vypočítat hash souboru
                        file_hash = self._hash_file(file_path)
                        snapshot["files"][str(relative_path)] = {
                            "hash": file_hash,
                            "size": file_path.stat().st_size
                        }
                    except Exception as e:
                        logger.warning(f"Failed to hash file {relative_path}: {e}")
        except Exception as e:
            logger.warning(f"Failed to create full snapshot: {e}")
        
        return snapshot
    
    def _get_git_commit_hash(self, project_root: Path) -> Optional[str]:
        """Získat git commit hash (pokud je repo git)"""
        try:
            result = subprocess.run(
                ['git', 'rev-parse', 'HEAD'],
                cwd=project_root,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except (subprocess.TimeoutExpired, FileNotFoundError, Exception):
            pass
        return None
    
    def _hash_file(self, file_path: Path) -> str:
        """Vypočítat SHA256 hash souboru"""
        sha256 = hashlib.sha256()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b''):
                sha256.update(chunk)
        return sha256.hexdigest()


class DefaultRollbackProvider:
    """
    Default implementace ROLLBACK (bez dev_orchestrator)
    
    Pokud je git repo:
    - git reset --hard HEAD
    - git clean -fd
    
    Pokud není git:
    - raise RuntimeError (kritická chyba)
    """
    
    def rollback(
        self,
        decision: Any,
        project_root: Path,
        audit: Any = None,
        snapshot: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Vykonat rollback
        
        Raises:
            RuntimeError: Pokud rollback selže (kritická chyba systému)
        """
        try:
            # Zkontrolovat, zda je git repo
            if not self._is_git_repo(project_root):
                raise RuntimeError(
                    f"[AURION_CORE] CRITICAL: Rollback requires git repository. "
                    f"Project root {project_root} is not a git repository."
                )
            
            # Vykonat git reset --hard HEAD
            result = subprocess.run(
                ['git', 'reset', '--hard', 'HEAD'],
                cwd=project_root,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode != 0:
                raise RuntimeError(
                    f"[AURION_CORE] CRITICAL: git reset --hard HEAD failed: {result.stderr}"
                )
            
            # Vykonat git clean -fd
            # Ignorovat warnings (např. otevřené soubory na Windows)
            result = subprocess.run(
                ['git', 'clean', '-fd'],
                cwd=project_root,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            # git clean může vracet non-zero kvůli warnings (např. otevřené soubory)
            # Zkontrolovat, zda je to skutečná chyba nebo jen warning
            if result.returncode != 0:
                # Pokud stderr obsahuje jen warnings, ignorovat
                stderr_lower = result.stderr.lower() if result.stderr else ""
                if "warning:" in stderr_lower or "failed to remove" in stderr_lower:
                    # Je to jen warning (např. otevřený soubor), pokračovat
                    logger.warning(f"[AURION_CORE] git clean warnings (ignored): {result.stderr}")
                else:
                    # Skutečná chyba
                    raise RuntimeError(
                        f"[AURION_CORE] CRITICAL: git clean -fd failed: {result.stderr}"
                    )
            
            # Uložit rollback audit
            rollback_id = f"rollback_{decision.decision_id}"
            rollbacks_dir = project_root / "logs" / "aurion_core" / "rollbacks"
            rollbacks_dir.mkdir(parents=True, exist_ok=True)
            
            rollback_audit = {
                "rollback_id": rollback_id,
                "decision_id": decision.decision_id,
                "contract_id": decision.contract_id,
                "timestamp": datetime.now().isoformat() + "Z",
                "reasoning": decision.reasoning,
                "success": True,
                "git_commit_after": self._get_git_commit_hash(project_root)
            }
            
            rollback_file = rollbacks_dir / f"{rollback_id}.json"
            with open(rollback_file, 'w', encoding='utf-8') as f:
                json.dump(rollback_audit, f, indent=2, ensure_ascii=False)
            
            logger.info(f"[AURION_CORE] ROLLBACK executed: {rollback_id}")
            
            return {
                "rollback_id": rollback_id,
                "success": True,
                "reason": "Changes rolled back"
            }
        except RuntimeError:
            # Re-raise RuntimeError (kritická chyba)
            raise
        except Exception as e:
            # Jakákoliv jiná chyba = kritická chyba systému
            logger.exception(f"[AURION_CORE] CRITICAL: Rollback exception: {e}")
            raise RuntimeError(
                f"[AURION_CORE] CRITICAL: Rollback exception - {str(e)}"
            ) from e
    
    def _is_git_repo(self, project_root: Path) -> bool:
        """Zkontrolovat, zda je project_root git repository"""
        git_dir = project_root / ".git"
        return git_dir.exists() and git_dir.is_dir()
    
    def _get_git_commit_hash(self, project_root: Path) -> Optional[str]:
        """Získat git commit hash"""
        try:
            result = subprocess.run(
                ['git', 'rev-parse', 'HEAD'],
                cwd=project_root,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except (subprocess.TimeoutExpired, FileNotFoundError, Exception):
            pass
        return None

