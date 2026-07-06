"""
Vision Backlog - Autonomous backlog synthesis from Vision config
"""
import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

# YAML support (optional - fallback to JSON if not available)
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False
    # Fallback: use JSON instead
    import json as yaml_fallback

from aurion.work.work_item import WorkItem, WorkItemSource, WorkItemStatus
from aurion.work.backlog import BacklogManager

logger = logging.getLogger(__name__)


@dataclass
class VisionEpic:
    """Vision epic definition"""
    id: str
    name: str
    priority: int
    allowed_scope: List[str]
    forbidden: List[str]
    milestones: List[str]
    task_templates: List[Dict[str, Any]]


@dataclass
class VisionConfig:
    """Vision configuration"""
    version: str
    name: str
    description: str
    epics: List[VisionEpic]


@dataclass
class BacklogMaintainerConfig:
    """Configuration for backlog maintainer"""
    target_backlog_min: int = 10
    target_backlog_target: int = 30
    target_backlog_max: int = 60
    cooldown_minutes: int = 5
    in_progress_threshold: int = 3


class VisionBacklogMaintainer:
    """
    Maintains backlog by generating work items from Vision config
    
    Deterministic: same repo state + same vision config → same generated backlog IDs
    """
    
    def __init__(
        self,
        work_root: Path,
        vision_config_path: Path,
        config: BacklogMaintainerConfig
    ):
        """
        Args:
            work_root: Work root directory
            vision_config_path: Path to vision.yaml
            config: Backlog maintainer configuration
        """
        self.work_root = Path(work_root)
        self.vision_config_path = Path(vision_config_path)
        self.config = config
        self.backlog_manager = BacklogManager(work_root)
        self.vision_config: Optional[VisionConfig] = None
        self.last_generation_time: Optional[datetime] = None
        
    def load_vision_config(self) -> VisionConfig:
        """Load vision config from YAML or JSON file"""
        if not self.vision_config_path.exists():
            raise FileNotFoundError(f"Vision config not found: {self.vision_config_path}")
        
        # Try YAML first, fallback to JSON
        with open(self.vision_config_path, 'r', encoding='utf-8') as f:
            if HAS_YAML and self.vision_config_path.suffix in ['.yaml', '.yml']:
                data = yaml.safe_load(f)
            else:
                # Fallback to JSON
                data = json.load(f)
        
        epics = []
        for epic_data in data.get("epics", []):
            epic = VisionEpic(
                id=epic_data["id"],
                name=epic_data["name"],
                priority=epic_data.get("priority", 0),
                allowed_scope=epic_data.get("allowed_scope", []),
                forbidden=epic_data.get("forbidden", []),
                milestones=epic_data.get("milestones", []),
                task_templates=epic_data.get("task_templates", [])
            )
            epics.append(epic)
        
        vision_config = VisionConfig(
            version=data.get("version", "1.0"),
            name=data.get("name", "Unknown"),
            description=data.get("description", ""),
            epics=epics
        )
        
        self.vision_config = vision_config
        return vision_config
    
    def _check_item_exists(self, item_id: str) -> bool:
        """Check if work item exists in any work directory"""
        work_dirs = {
            "backlog": self.work_root / "backlog",
            "in_progress": self.work_root / "in_progress",
            "done": self.work_root / "done",
            "failed": self.work_root / "failed",
            "quarantine": self.work_root / "quarantine"
        }
        
        for dir_name, dir_path in work_dirs.items():
            if dir_path.exists():
                item_file = dir_path / f"{item_id}.json"
                if item_file.exists():
                    return True
        return False
    
    def _generate_deterministic_id(self, epic_id: str, template_idx: int, feature_idx: int) -> str:
        """Generate deterministic work item ID"""
        # Format: vision_<epic>_<nnn> (stable ordering)
        # Use template and feature indices for deterministic ordering
        counter = template_idx * 1000 + feature_idx
        return f"vision_{epic_id.lower()}_{counter:03d}"
    
    def _generate_work_item_from_template(
        self,
        epic: VisionEpic,
        template: Dict[str, Any],
        feature: str,
        template_idx: int,
        feature_idx: int
    ) -> Optional[WorkItem]:
        """Generate a WorkItem from a template and feature"""
        item_id = self._generate_deterministic_id(epic.id, template_idx, feature_idx)
        
        # Check if already exists
        if self._check_item_exists(item_id):
            return None
        
        # Generate goal from template
        goal = template.get("goal_template", "").format(feature=feature)
        
        # Get scope from template (use allowed_scope from epic as fallback)
        scope = template.get("scope_template", epic.allowed_scope)
        
        # Build constraints
        constraints = {
            "forbidden": epic.forbidden,
            "no_breaking_changes": True,
            "real_validations": []
        }
        
        # Add validations from template
        for val_template in template.get("validations", []):
            constraints["real_validations"].append({
                "id": val_template.get("id", f"validation_{len(constraints['real_validations'])}"),
                "command": val_template.get("command", ""),
                "timeout": val_template.get("timeout", 900),
                "required": val_template.get("required", True)
            })
        
        # Add no-op guard validation
        constraints["real_validations"].append({
            "id": "no_op_guard",
            "command": 'python -c "import subprocess; r=subprocess.run([\'git\',\'status\',\'--porcelain\'],capture_output=True,text=True); assert r.stdout.strip(), \'No changes made (NO-OP)\'"',
            "timeout": 60,
            "required": True
        })
        
        # Build success criteria
        success_criteria = []
        for sc_template in template.get("success_criteria", []):
            success_criteria.append(sc_template.format(feature=feature))
        
        # Create WorkItem
        work_item = WorkItem(
            id=item_id,
            goal=goal,
            scope=scope,
            constraints=constraints,
            success_criteria=success_criteria,
            max_iterations=10,
            priority=epic.priority,
            source=WorkItemSource.FACTORY,
            status=WorkItemStatus.PENDING,
            no_op_policy="strict"  # Vision items use strict by default
        )
        
        return work_item
    
    def _should_generate(self) -> Tuple[bool, str]:
        """Check if we should generate new items"""
        # Check backlog size
        backlog_items = self.backlog_manager.list_backlog()
        backlog_size = len(backlog_items)
        
        # Check in_progress
        in_progress_items = self.backlog_manager.list_in_progress()
        in_progress_size = len(in_progress_items)
        
        # If backlog is above max, don't generate
        if backlog_size >= self.config.target_backlog_max:
            return False, f"Backlog at max ({backlog_size} >= {self.config.target_backlog_max})"
        
        # If backlog is above target and in_progress is low, don't generate
        if backlog_size >= self.config.target_backlog_target and in_progress_size < self.config.in_progress_threshold:
            return False, f"Backlog sufficient ({backlog_size} >= {self.config.target_backlog_target})"
        
        # If backlog is below min, always generate (unless cooldown)
        if backlog_size < self.config.target_backlog_min:
            # Check cooldown
            if self.last_generation_time:
                elapsed = datetime.now() - self.last_generation_time
                if elapsed < timedelta(minutes=self.config.cooldown_minutes):
                    return False, f"Cooldown active ({elapsed.total_seconds() / 60:.1f} < {self.config.cooldown_minutes} min)"
            return True, f"Backlog below min ({backlog_size} < {self.config.target_backlog_min})"
        
        # If backlog is between min and target, generate if in_progress is empty or low
        if backlog_size < self.config.target_backlog_target:
            if in_progress_size == 0 or in_progress_size < self.config.in_progress_threshold:
                # Check cooldown
                if self.last_generation_time:
                    elapsed = datetime.now() - self.last_generation_time
                    if elapsed < timedelta(minutes=self.config.cooldown_minutes):
                        return False, f"Cooldown active"
                return True, f"Backlog below target ({backlog_size} < {self.config.target_backlog_target})"
        
        return False, "No generation needed"
    
    def maintain_backlog(self) -> Dict[str, Any]:
        """
        Maintain backlog by generating items from Vision config
        
        Returns:
            Dict with generation results
        """
        if not self.vision_config:
            self.load_vision_config()
        
        should_generate, reason = self._should_generate()
        if not should_generate:
            logger.debug(f"[VISION_BACKLOG] Not generating: {reason}")
            return {
                "generated": 0,
                "skipped": 0,
                "reason": reason
            }
        
        logger.info(f"[VISION_BACKLOG] Generating items: {reason}")
        
        # Generate items from all epics
        generated = 0
        skipped = 0
        
        # Sort epics by priority (descending)
        sorted_epics = sorted(self.vision_config.epics, key=lambda e: e.priority, reverse=True)
        
        for epic in sorted_epics:
            # Generate items until we reach target
            backlog_size = len(self.backlog_manager.list_backlog())
            if backlog_size >= self.config.target_backlog_target:
                break
            
            for template_idx, template in enumerate(epic.task_templates):
                features = template.get("features", [])
                
                for feature_idx, feature in enumerate(features):
                    # Check if we've reached target
                    backlog_size = len(self.backlog_manager.list_backlog())
                    if backlog_size >= self.config.target_backlog_target:
                        break
                    
                    # Generate work item
                    work_item = self._generate_work_item_from_template(
                        epic=epic,
                        template=template,
                        feature=feature,
                        template_idx=template_idx,
                        feature_idx=feature_idx
                    )
                    
                    if work_item is None:
                        skipped += 1
                        continue
                    
                    # Add to backlog
                    try:
                        self.backlog_manager.add_work_item(work_item)
                        generated += 1
                        logger.info(f"[VISION_BACKLOG] Generated {work_item.id}: {work_item.goal}")
                    except Exception as e:
                        logger.error(f"[VISION_BACKLOG] Failed to add {work_item.id}: {e}")
                        skipped += 1
                
                if backlog_size >= self.config.target_backlog_target:
                    break
        
        self.last_generation_time = datetime.now()
        
        result = {
            "generated": generated,
            "skipped": skipped,
            "reason": reason
        }
        
        logger.info(f"[VISION_BACKLOG] Generated {generated} items, skipped {skipped}")
        
        return result


class VisionLLMExpander:
    """
    Optional LLM-based task expansion
    
    Only used if OPENAI_API_KEY is present; otherwise falls back to deterministic templates
    """
    
    def __init__(self, vision_config: VisionConfig):
        self.vision_config = vision_config
        self.api_key = os.getenv("OPENAI_API_KEY")
    
    def expand_tasks(self, epic: VisionEpic, context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Expand tasks using LLM (if available) or return empty list for fallback
        
        Args:
            epic: Epic to expand
            context: Context about current state
            
        Returns:
            List of task proposals (validated and normalized)
        """
        if not self.api_key:
            # No API key, return empty (will use deterministic templates)
            return []
        
        # TODO: Implement LLM expansion
        # For now, return empty to use deterministic templates
        # This is "task ideation", not code implementation
        return []

