"""
AURION FACTORY MODE v1.0 - Configuration

Načítá factory.yaml (JSON format) config pro production factory loop.
"""
import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


def load_factory_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Načíst factory config z factory.yaml (JSON format)
    
    Args:
        config_path: Cesta k factory.yaml (default: project_root/factory.yaml)
    
    Returns:
        Dict s config hodnotami (defaults pokud soubor neexistuje)
    """
    defaults = {
        "poll_interval": 60,
        "max_jobs": 0,  # 0 = unlimited
        "once": False,
        "loop_forever": False,  # Nightly loop mode
        "skip_self_check": False,
        "allow_core_changes": False,
        "work_root": None,  # None = project_root/work
        "target_repo": None,  # None = project_root
        "self_improve_enabled": False,
        "self_improve_max_backlog": 3,
        "self_improve_cooldown_hours": 6,
        "self_improve_max_chain_depth": 3,
        "extensions": {
            "watchdog": {
                "enabled": False  # DEFAULT OFF
            },
            "self_ops": {
                "enabled": False  # DEFAULT OFF
            },
            "token_economy": {
                "enabled": False  # DEFAULT OFF
            },
            "studio_a1111": {
                "enabled": False  # DEFAULT OFF
            }
        },
        "products": {
            "studio_custom_dev": {
                "enabled": False  # DEFAULT OFF
            },
            "game_dao": {
                "enabled": False  # DEFAULT OFF
            },
            "game_travian": {
                "enabled": False  # DEFAULT OFF
            }
        }
    }
    
    if config_path is None:
        # Zkusit najít factory.yaml v CWD nebo project root
        cwd = Path.cwd()
        config_path = cwd / "factory.yaml"
        if not config_path.exists():
            # Zkusit v dist/aurion_core_dist
            dist_path = cwd / "dist" / "aurion_core_dist" / "factory.yaml"
            if dist_path.exists():
                config_path = dist_path
    
    if not config_path or not config_path.exists():
        logger.info(f"Factory config not found at {config_path}, using defaults")
        return defaults
    
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            content = f.read()
            # Odstranit komentáře (řádky začínající # nebo obsahující # před hodnotou)
            lines = []
            for line in content.split('\n'):
                # Odstranit inline komentáře (ale zachovat # v string hodnotách)
                if '#' in line and not (line.strip().startswith('"') or line.strip().startswith("'")):
                    # Zkontrolovat, zda # není v stringu
                    comment_pos = line.find('#')
                    if comment_pos >= 0:
                        # Zkontrolovat, zda před # není lichý počet uvozovek
                        before_comment = line[:comment_pos]
                        if before_comment.count('"') % 2 == 0 and before_comment.count("'") % 2 == 0:
                            line = before_comment.rstrip()
                line = line.strip()
                if line and not line.startswith('#'):
                    lines.append(line)
            
            cleaned_content = '\n'.join(lines)
            if cleaned_content.strip():
                config = json.loads(cleaned_content)
            else:
                config = {}
        
        # Merge s defaults
        result = defaults.copy()
        result.update(config)
        
        logger.info(f"Loaded factory config from {config_path}")
        return result
    except Exception as e:
        logger.warning(f"Failed to load factory config: {e}, using defaults")
        return defaults

