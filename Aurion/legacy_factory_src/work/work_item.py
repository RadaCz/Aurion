"""
AURION AUTONOMOUS WORKER v1.0 - WorkItem

WorkItem = jednotka práce pro Aurion.
WorkItem → generuje kontrakt → spouští Core.
"""
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional
import json
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import ForwardRef


class WorkItemSource(Enum):
    """Zdroj WorkItemu"""
    MANUAL = "manual"  # Vytvořený ručně
    FACTORY = "factory"  # Z factory loop
    TEST = "test"  # Pro testy
    LEGACY_SCAN = "legacy_scan"  # Z legacy scan
    SEED_LEGACY = "seed_legacy"  # Z legacy seed
    PRODUCT_SEED = "product_seed"  # Z product seed


class WorkItemStatus(Enum):
    """Stav WorkItemu"""
    PENDING = "pending"  # V backlogu
    IN_PROGRESS = "in_progress"  # Právě zpracováváno
    DONE = "done"  # Úspěšně dokončeno (FREEZE)
    FAILED = "failed"  # Selhalo (ROLLBACK)


def _normalize_work_item_source(source_str: str) -> WorkItemSource:
    """
    Normalize WorkItemSource string to enum with backward compatibility.
    
    Handles:
    - Case insensitivity
    - Legacy aliases (legacy_scan -> SEED_LEGACY, legacy -> SEED_LEGACY, etc.)
    - Historical variants
    
    Args:
        source_str: Source string from JSON/legacy data
        
    Returns:
        WorkItemSource enum value
    """
    if not isinstance(source_str, str):
        return WorkItemSource.MANUAL
    
    # Normalize: lower, strip
    normalized = source_str.lower().strip()
    
    # Alias map for backward compatibility
    alias_map = {
        "legacy_scan": WorkItemSource.LEGACY_SCAN,  # Map legacy_scan to LEGACY_SCAN (enum exists)
        "legacy": WorkItemSource.SEED_LEGACY,
        "legacy-mining": WorkItemSource.SEED_LEGACY,
        "legacy_mining": WorkItemSource.SEED_LEGACY,
        "scan": WorkItemSource.SEED_LEGACY,
    }
    
    # Check alias map first
    if normalized in alias_map:
        return alias_map[normalized]
    
    # Try direct enum lookup
    try:
        return WorkItemSource(normalized)
    except ValueError:
        # Try case-insensitive lookup
        for enum_val in WorkItemSource:
            if enum_val.value.lower() == normalized:
                return enum_val
        
        # Fallback to MANUAL if nothing matches
        return WorkItemSource.MANUAL


@dataclass
class WorkItem:
    """
    WorkItem - jednotka práce pro Aurion
    
    WorkItem není kontrakt.
    WorkItem → generuje kontrakt → spouští Core.
    """
    id: str
    goal: str  # Co chceme dosáhnout
    scope: List[str]  # Které soubory/cesty můžeme měnit
    constraints: Dict[str, Any] = field(default_factory=dict)  # Omezení (např. "no breaking changes")
    success_criteria: List[str] = field(default_factory=list)  # Kdy je práce hotová
    max_iterations: int = 10  # Maximální počet iterací
    priority: int = 0  # Priorita (vyšší = důležitější)
    source: WorkItemSource = WorkItemSource.MANUAL
    status: WorkItemStatus = WorkItemStatus.PENDING
    no_op_policy: str = "strict"  # "strict" or "allow_if_validations_pass" - backward compatible
    
    def __post_init__(self):
        """Normalizovat source na enum (pokud je string)"""
        # Pokud source je string, přemapovat na enum
        if isinstance(self.source, str):
            self.source = _normalize_work_item_source(self.source)
    
    # Metadata
    created_at: str = field(default_factory=lambda: datetime.now().isoformat() + "Z")
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat() + "Z")
    
    # Výsledek (vyplní se po dokončení)
    result_verdict: Optional[str] = None  # FREEZE | ROLLBACK
    result_reason: Optional[str] = None  # Proč to skončilo takhle
    result_audit_path: Optional[str] = None  # Cesta k auditu
    result_iterations: Optional[int] = None  # Kolik iterací proběhlo
    
    def to_dict(self) -> Dict[str, Any]:
        """Převést na dict pro serializaci"""
        data = asdict(self)
        data["source"] = self.source.value
        data["status"] = self.status.value
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WorkItem":
        """Vytvořit z dict"""
        # Povinná pole
        required = {
            "id": data.get("id"),
            "goal": data.get("goal"),
            "scope": data.get("scope", [])
        }
        
        # Volitelná pole
        optional = {
            "constraints": data.get("constraints", {}),
            "success_criteria": data.get("success_criteria", []),
            "max_iterations": data.get("max_iterations", 10),
            "priority": data.get("priority", 0),
            "no_op_policy": data.get("no_op_policy", "strict"),  # Backward compatible default
            "created_at": data.get("created_at"),
            "updated_at": data.get("updated_at"),
            "result_verdict": data.get("result_verdict"),
            "result_reason": data.get("result_reason"),
            "result_audit_path": data.get("result_audit_path"),
            "result_iterations": data.get("result_iterations")
        }
        
        # Převést enumy s backward compatibility pro legacy hodnoty
        source = data.get("source", "manual")
        if isinstance(source, str):
            source = _normalize_work_item_source(source)
        
        status = data.get("status", "pending")
        if isinstance(status, str):
            try:
                status = WorkItemStatus(status)
            except ValueError:
                status = WorkItemStatus.PENDING
        
        # Vytvořit WorkItem (ignorovat neznámá pole jako "metadata")
        return cls(
            **required,
            **optional,
            source=source,
            status=status
        )
    
    def to_json(self) -> str:
        """Převést na JSON"""
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)
    
    @classmethod
    def from_json(cls, json_str: str) -> "WorkItem":
        """Vytvořit z JSON"""
        data = json.loads(json_str)
        return cls.from_dict(data)
    
    def save(self, path: Path) -> None:
        """Uložit do souboru"""
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(self.to_json())
    
    @classmethod
    def load(cls, path: Path) -> "WorkItem":
        """Načíst ze souboru"""
        with open(path, 'r', encoding='utf-8') as f:
            return cls.from_json(f.read())
    
    @classmethod
    def create(
        cls,
        goal: str,
        scope: List[str],
        constraints: Optional[Dict[str, Any]] = None,
        success_criteria: Optional[List[str]] = None,
        max_iterations: int = 10,
        priority: int = 0,
        source: WorkItemSource = WorkItemSource.MANUAL
    ) -> "WorkItem":
        """Vytvořit nový WorkItem"""
        return cls(
            id=str(uuid.uuid4()),
            goal=goal,
            scope=scope,
            constraints=constraints or {},
            success_criteria=success_criteria or [],
            max_iterations=max_iterations,
            priority=priority,
            source=source,
            status=WorkItemStatus.PENDING
        )

