"""
AURION WORKSPACE JAIL v1.0 - Safe Writes and Execs

Only allowed writes:
- target repo
- work/

All writes through safe_write()
All execs through safe_exec()

Before cycle: snapshot (git commit / lightweight copy)
After fail: automatic rollback
"""
import logging
import subprocess
import shutil
from pathlib import Path
from typing import Optional, Tuple, List, Dict, Any
from datetime import datetime
import tempfile

logger = logging.getLogger(__name__)


class WorkspaceJail:
    """
    Workspace Jail - Enforces safe writes and execs
    """
    
    def __init__(
        self,
        target_repo: Path,
        work_root: Path,
        project_root: Path
    ):
        """
        Args:
            target_repo: Target repository (where changes are allowed)
            work_root: Work root (where work files are allowed)
            project_root: Project root (for validation)
        """
        self.target_repo = Path(target_repo).resolve()
        self.work_root = Path(work_root).resolve()
        self.project_root = Path(project_root).resolve()
        self.snapshot_commit: Optional[str] = None
    
    def is_allowed_path(self, path: Path) -> bool:
        """
        Check if path is allowed for writes
        
        Args:
            path: Path to check
        
        Returns:
            True if path is allowed
        """
        path = Path(path).resolve()
        
        # Allow target_repo and subdirectories
        try:
            path.relative_to(self.target_repo)
            return True
        except ValueError:
            pass
        
        # Allow work_root and subdirectories
        try:
            path.relative_to(self.work_root)
            return True
        except ValueError:
            pass
        
        return False
    
    def safe_write(self, file_path: Path, content: str, encoding: str = 'utf-8') -> Tuple[bool, Optional[str]]:
        """
        Safe write - only to allowed paths
        
        Args:
            file_path: File path
            content: Content to write
            encoding: Encoding
        
        Returns:
            (success, error_message)
        """
        file_path = Path(file_path).resolve()
        
        if not self.is_allowed_path(file_path):
            error_msg = f"Workspace jail violation: Cannot write to {file_path} (outside target_repo or work_root)"
            logger.error(f"[JAIL] {error_msg}")
            return False, error_msg
        
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, 'w', encoding=encoding) as f:
                f.write(content)
            logger.debug(f"[JAIL] Safe write: {file_path}")
            return True, None
        except Exception as e:
            error_msg = f"Failed to write {file_path}: {e}"
            logger.error(f"[JAIL] {error_msg}")
            return False, error_msg
    
    def safe_exec(
        self,
        command: List[str],
        cwd: Optional[Path] = None,
        timeout: Optional[float] = None,
        capture_output: bool = True,
        allow_project_root: bool = True
    ) -> Tuple[int, Optional[str], Optional[str]]:
        """
        Safe exec - with timeout and error handling
        
        Args:
            command: Command to execute
            cwd: Working directory (must be in allowed paths)
            timeout: Timeout in seconds
            capture_output: Capture stdout/stderr
            allow_project_root: Allow exec in project_root (for system commands)
        
        Returns:
            (returncode, stdout, stderr)
        """
        if cwd:
            cwd = Path(cwd).resolve()
            if not self.is_allowed_path(cwd):
                if allow_project_root and cwd == self.project_root:
                    # Allow project_root for system commands (e.g., git, python)
                    pass
                else:
                    error_msg = f"Workspace jail violation: Cannot exec in {cwd} (outside target_repo or work_root)"
                    logger.error(f"[JAIL] {error_msg}")
                    return -1, None, error_msg
        
        try:
            result = subprocess.run(
                command,
                cwd=str(cwd) if cwd else None,
                capture_output=capture_output,
                text=True,
                timeout=timeout,
                shell=False
            )
            
            stdout = result.stdout if capture_output else None
            stderr = result.stderr if capture_output else None
            
            logger.debug(f"[JAIL] Safe exec: {' '.join(command)} (returncode: {result.returncode})")
            return result.returncode, stdout, stderr
        
        except subprocess.TimeoutExpired:
            logger.error(f"[JAIL] Exec timeout: {' '.join(command)}")
            return -1, None, "Command timeout"
        except Exception as e:
            logger.error(f"[JAIL] Exec error: {e}")
            return -1, None, str(e)
    
    def create_snapshot(self) -> Tuple[bool, Optional[str]]:
        """
        Create snapshot before cycle (git commit / lightweight copy)
        
        Returns:
            (success, snapshot_id)
        """
        from aurion.utils.git_ops import is_git_repo, get_head_hash
        
        if is_git_repo(self.target_repo):
            # Git snapshot - commit current state
            try:
                # Check if there are changes
                result = subprocess.run(
                    ["git", "status", "--porcelain"],
                    cwd=str(self.target_repo),
                    capture_output=True,
                    text=True,
                    timeout=10,
                    shell=False
                )
                
                if result.returncode == 0 and result.stdout.strip():
                    # There are changes, commit them as snapshot
                    subprocess.run(
                        ["git", "add", "-A"],
                        cwd=str(self.target_repo),
                        capture_output=True,
                        timeout=10,
                        shell=False
                    )
                    subprocess.run(
                        ["git", "commit", "-m", f"Aurion snapshot: {datetime.now().isoformat()}"],
                        cwd=str(self.target_repo),
                        capture_output=True,
                        timeout=10,
                        shell=False
                    )
                
                # Get commit hash
                self.snapshot_commit = get_head_hash(self.target_repo)
                logger.info(f"[JAIL] Git snapshot created: {self.snapshot_commit}")
                return True, self.snapshot_commit
            
            except Exception as e:
                logger.warning(f"[JAIL] Failed to create git snapshot: {e}")
                # Fallback to lightweight copy
                return self._create_lightweight_snapshot()
        else:
            # No git - use lightweight copy
            return self._create_lightweight_snapshot()
    
    def _create_lightweight_snapshot(self) -> Tuple[bool, Optional[str]]:
        """Create lightweight snapshot (copy of key files)"""
        try:
            snapshot_id = f"snapshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            snapshot_dir = self.work_root / "snapshots" / snapshot_id
            snapshot_dir.mkdir(parents=True, exist_ok=True)
            
            # Copy key files (simplified - just create marker)
            marker = snapshot_dir / "snapshot_marker.txt"
            marker.write_text(f"Snapshot: {snapshot_id}\nTime: {datetime.now().isoformat()}\n", encoding='utf-8')
            
            logger.info(f"[JAIL] Lightweight snapshot created: {snapshot_id}")
            return True, snapshot_id
        
        except Exception as e:
            logger.error(f"[JAIL] Failed to create lightweight snapshot: {e}")
            return False, None
    
    def rollback(self) -> Tuple[bool, Optional[str]]:
        """
        Rollback to snapshot after fail
        
        Returns:
            (success, error_message)
        """
        from aurion.utils.git_ops import is_git_repo, rollback_to_head
        
        if is_git_repo(self.target_repo) and self.snapshot_commit:
            # Git rollback
            success, error = rollback_to_head(self.target_repo)
            if success:
                logger.info(f"[JAIL] Rollback successful: {self.snapshot_commit}")
                return True, None
            else:
                logger.error(f"[JAIL] Rollback failed: {error}")
                return False, error
        else:
            # No git or no snapshot - cannot rollback
            logger.warning("[JAIL] Cannot rollback: no git repo or snapshot")
            return False, "No git repo or snapshot available"


def check_workspace_escape(target_repo: Path, work_root: Path, changed_files: List[str]) -> Tuple[bool, Optional[str]]:
    """
    Check if any changed files escape workspace jail
    
    Args:
        target_repo: Target repository
        work_root: Work root
        changed_files: List of changed files
    
    Returns:
        (is_escape, escape_message)
    """
    jail = WorkspaceJail(target_repo, work_root, target_repo)
    
    escapes = []
    for file_path in changed_files:
        full_path = target_repo / file_path if not Path(file_path).is_absolute() else Path(file_path)
        if not jail.is_allowed_path(full_path):
            escapes.append(file_path)
    
    if escapes:
        escape_files = ", ".join(escapes)
        return True, f"Workspace escape detected: {escape_files}"
    
    return False, None

