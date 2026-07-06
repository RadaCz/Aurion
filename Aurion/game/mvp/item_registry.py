from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

@dataclass(frozen=True)
class ItemTemplate:
    kind: str  # "exact" | "prefix"
    id: str | None
    prefix: str | None
    type: str
    tradeable: bool
    sources: Tuple[str, ...]
    caps: Dict[str, int]
    effects: Dict[str, Any]

    def matches(self, item_id: str) -> bool:
        if self.kind == "exact":
            return self.id == item_id
        if self.kind == "prefix":
            assert self.prefix is not None
            return item_id.startswith(self.prefix)
        return False


def _registry_path() -> Path:
    # game/mvp/item_registry.py -> game/config/item_registry_v1.json
    return Path(__file__).resolve().parents[1] / "config" / "item_registry_v1.json"


def load_item_registry() -> Dict[str, Any]:
    p = _registry_path()
    try:
        raw = p.read_text(encoding="utf-8")
        doc = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise AssertionError("ITEM_REGISTRY_LOAD_FAILED") from e
    if not isinstance(doc, dict) or doc.get("schema") != "item_registry_v1":
        raise AssertionError("ITEM_REGISTRY_SCHEMA_INVALID")
    return doc


def iter_templates(doc: Dict[str, Any]) -> Iterable[ItemTemplate]:
    templates = doc.get("templates")
    if not isinstance(templates, list):
        raise AssertionError("ITEM_REGISTRY_TEMPLATES_INVALID")
    for t in templates:
        if not isinstance(t, dict):
            continue
        kind = str(t.get("kind") or "")
        if kind not in ("exact", "prefix"):
            continue
        tid = t.get("id")
        prefix = t.get("prefix")
        if kind == "exact" and not isinstance(tid, str):
            continue
        if kind == "prefix" and not isinstance(prefix, str):
            continue
        typ = str(t.get("type") or "")
        tradeable = bool(t.get("tradeable"))
        sources = t.get("sources")
        if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
            sources = []
        caps = t.get("caps")
        if not isinstance(caps, dict):
            caps = {}
        eff = t.get("effects")
        if not isinstance(eff, dict):
            eff = {}
        # deterministic: stable-copy effects shallowly
        eff2: Dict[str, Any] = {str(k): eff[k] for k in sorted(eff.keys())}
        # deterministic: normalize caps to int
        caps2: Dict[str, int] = {}
        for k, v in sorted(caps.items()):
            try:
                caps2[str(k)] = int(v)
            except (TypeError, ValueError) as e:
                raise AssertionError("ITEM_REGISTRY_CAPS_PARSE_FAILED") from e
        yield ItemTemplate(
            kind=kind,
            id=str(tid) if kind == "exact" else None,
            prefix=str(prefix) if kind == "prefix" else None,
            type=typ,
            tradeable=tradeable,
            sources=tuple(sources),
            caps=caps2,
            effects=eff2,
        )


def resolve_template(item_id: str) -> ItemTemplate | None:
    doc = load_item_registry()
    # deterministic: prefer exact before prefix; within same kind, stable order as in file
    exact: List[ItemTemplate] = []
    pref: List[ItemTemplate] = []
    for t in iter_templates(doc):
        if t.kind == "exact":
            exact.append(t)
        else:
            pref.append(t)
    for t in exact:
        if t.matches(item_id):
            return t
    for t in pref:
        if t.matches(item_id):
            return t
    return None


def require_tradeable_item_id(item_id: str) -> ItemTemplate:
    t = resolve_template(item_id)
    if t is None:
        raise AssertionError(f"ITEM_REGISTRY_NOT_FOUND:{item_id}")
    if not t.tradeable:
        raise AssertionError(f"ITEM_REGISTRY_NOT_TRADEABLE:{item_id}")

    # Gear Law guard: prevent accidental listing/trading of gear keys via the fungible item market.
    # Equipment trading (if enabled later) must be implemented via a dedicated, law-gated surface.
    try:
        from game.gear.gear_law import load_game_law_registry, load_gear_law_contract, classify_item_key

        repo_root = Path(__file__).resolve().parents[2]
        _ = load_game_law_registry(repo_root=repo_root)
        law = load_gear_law_contract(repo_root=repo_root)
        cls = classify_item_key(key=str(item_id), repo_root=repo_root, law=law)
        ic = str(cls.get("item_class") or "")
        if ic == "SQUAD_GEAR":
            raise AssertionError(f"ITEM_REGISTRY_GEAR_TRADE_FORBIDDEN_SQUAD:{item_id}")
        if ic == "HERO_GEAR":
            raise AssertionError(f"ITEM_REGISTRY_GEAR_TRADE_FORBIDDEN_HERO:{item_id}")
    except ImportError as e:
        raise AssertionError("ITEM_REGISTRY_GEAR_LAW_IMPORT_FAILED") from e
    return t


def require_registered_item_id(*, workdir: str, item_id: str) -> ItemTemplate:
    """Fail-closed: item_id must exist in registry templates.

    The workdir parameter is accepted to keep call-sites uniform, but registry is repo-scoped.
    """
    _ = str(workdir)  # explicit unused
    t = resolve_template(str(item_id))
    if t is None:
        raise AssertionError(f"ITEM_REGISTRY_NOT_FOUND:{item_id}")
    return t
