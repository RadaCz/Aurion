"""
Canonical Hashing Utilities

Všechny JSON soubory: canonical JSON (sorted keys, UTF-8) → SHA256
"""
import hashlib
import json
from pathlib import Path
from typing import Dict, Any


def canonical_json_dumps(obj: Dict[str, Any]) -> bytes:
    """
    Canonical JSON serialization:
    - stable key ordering (sorted keys)
    - no whitespace
    - UTF-8 encoding
    
    Args:
        obj: Dictionary to serialize
        
    Returns:
        UTF-8 encoded bytes
    """
    return json.dumps(
        obj,
        sort_keys=True,
        ensure_ascii=False,
        separators=(',', ':'),  # No whitespace
        allow_nan=False
    ).encode('utf-8')


def hash_json(obj: Dict[str, Any]) -> str:
    """
    Vypočítat SHA256 hash z canonical JSON.
    
    Args:
        obj: Dictionary to hash
        
    Returns:
        SHA256 hash (hex string)
    """
    canonical_json = canonical_json_dumps(obj)
    hash_obj = hashlib.sha256(canonical_json)
    return hash_obj.hexdigest()


def hash_file(file_path: Path) -> str:
    """
    Vypočítat SHA256 hash ze souboru.
    
    Args:
        file_path: Path to file
        
    Returns:
        SHA256 hash (hex string)
    """
    hash_obj = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b''):
            hash_obj.update(chunk)
    return hash_obj.hexdigest()


def hash_directory(dir_path: Path, exclude: set = None) -> Dict[str, str]:
    """
    Vypočítat hashe všech souborů v adresáři.
    
    Args:
        dir_path: Path to directory
        exclude: Set of filenames to exclude (e.g., {'checksums.json'})
        
    Returns:
        Dict mapping filename → hash
    """
    if exclude is None:
        exclude = set()
    
    hashes = {}
    dir_path = Path(dir_path).resolve()
    
    if not dir_path.exists():
        return hashes
    
    for file_path in sorted(dir_path.rglob('*')):
        if file_path.is_file():
            rel_path = file_path.relative_to(dir_path)
            if rel_path.name not in exclude:
                hashes[str(rel_path)] = hash_file(file_path)
    
    return hashes


def compute_bundle_hash(file_hashes: Dict[str, str]) -> str:
    """
    Vypočítat bundle hash z hashe všech souborů.
    
    bundle_hash = sha256(concat(all file hashes in sorted order))
    
    Args:
        file_hashes: Dict mapping filename → hash
        
    Returns:
        Bundle hash (hex string)
    """
    # Seřadit podle filename
    sorted_items = sorted(file_hashes.items())
    
    # Zřetězit všechny hashe
    concatenated = ''.join(f"{filename}:{hash_val}" for filename, hash_val in sorted_items)
    
    # SHA256
    hash_obj = hashlib.sha256(concatenated.encode('utf-8'))
    return hash_obj.hexdigest()

