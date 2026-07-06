from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps

from game.mvp.item_registry import resolve_template
from game.mvp.items import spend_items


def apply_research_book(
    workdir: str,
    *,
    player_id: str,
    book_id: str,
    tick: int,
    client_request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Apply a research book to select a mutually-exclusive branch.

    Contract
      - Deterministic: no randomness, canonical ordering.
      - Fail-closed: unknown book_id, missing tree, or missing player -> AssertionError.
      - Book consumption: consumes exactly one book from items.json.

    Side-effects
      - Writes research.json (truth) to record selected branch.
      - Consumes book from items.json.
    """

    pid = str(player_id)
    bid = str(book_id)
    if not pid:
        raise AssertionError("RESEARCH_BOOK_PLAYER_ID_EMPTY")
    if not bid:
        raise AssertionError("RESEARCH_BOOK_ID_EMPTY")

    tpl = resolve_template(bid)
    if tpl is None:
        raise AssertionError("RESEARCH_BOOK_TEMPLATE_MISSING")
    if str(tpl.type or "") != "book":
        raise AssertionError("RESEARCH_BOOK_WRONG_TYPE")

    group_id, choice = _resolve_book_branch(workdir, bid)
    if not group_id or not choice:
        raise AssertionError("RESEARCH_TREE_BOOK_NOT_MAPPED")

    # Check prerequisites (fail-closed)
    tree = _load_tree(Path(workdir))
    books = tree.get("books") if isinstance(tree, dict) else {}
    book_def = books.get(bid) if isinstance(books, dict) else {}
    prereqs = book_def.get("prerequisites", []) if isinstance(book_def, dict) else []
    
    # Also check group-level prerequisites
    groups = tree.get("groups") if isinstance(tree, dict) else []
    if isinstance(groups, list):
        for g in groups:
            if isinstance(g, dict) and str(g.get("group_id", "")) == group_id:
                group_prereqs = g.get("prerequisites", [])
                if isinstance(group_prereqs, list):
                    prereqs = list(set(prereqs + group_prereqs))
                break
    
    if prereqs:
        rp = Path(workdir) / "research.json"
        doc = _read_json(rp, {"schema": "research_v1", "items": {}})
        items = doc.get("items") if isinstance(doc, dict) else {}
        st = items.get(pid) if isinstance(items, dict) else {}
        branches = st.get("branches") if isinstance(st, dict) else {}
        if not isinstance(branches, dict):
            branches = {}
        
        # Check if all prerequisites are satisfied
        missing = []
        for prereq_group in prereqs:
            if prereq_group not in branches:
                missing.append(prereq_group)
        
        if missing:
            raise AssertionError(f"RESEARCH_PREREQUISITES_NOT_MET: {missing}")

    # Consume book (fail-closed).
    spent = spend_items(workdir=str(workdir), player_id=pid, items={bid: 1})
    if not bool(spent.get("ok")):
        raise AssertionError("RESEARCH_BOOK_INVENTORY_INSUFFICIENT")

    # Record branch in research.json (truth).
    rp = Path(workdir) / "research.json"
    doc = _read_json(rp, {"schema": "research_v1", "items": {}})
    items = doc.get("items")
    if not isinstance(items, dict):
        raise AssertionError("RESEARCH_JSON_ITEMS_NOT_OBJECT")

    st = items.get(pid)
    if not isinstance(st, dict):
        st = {"completed": [], "active": None}
        items[pid] = st

    branches = st.get("branches")
    if not isinstance(branches, dict):
        branches = {}
        st["branches"] = branches

    # Mutual exclusivity: cannot change choice once set.
    existing = branches.get(group_id)
    if existing is not None and str(existing) != str(choice):
        raise AssertionError("RESEARCH_BRANCH_CONFLICT")
    
    # Enforce mutual exclusivity across conflicting branches (from enhanced tree)
    tree = _load_tree(Path(workdir))
    groups = tree.get("groups") if isinstance(tree, dict) else []
    if isinstance(groups, list):
        # Find current group's conflicts
        current_group_conflicts = []
        for g in groups:
            if isinstance(g, dict) and str(g.get("group_id", "")) == group_id:
                # Check if this group conflicts with others (via enhanced tree)
                # For now, check if choice conflicts with other groups' choices
                pass
        
            # Check enhanced tree for conflicts_with
            repo_root = Path(workdir)
            for _ in range(5):
                enhanced_path = repo_root / "game" / "content" / "research" / "research_tree_enhanced_v1.json"
                if enhanced_path.exists():
                    try:
                        enhanced_tree = json.loads(enhanced_path.read_text(encoding="utf-8"))
                        if isinstance(enhanced_tree, dict):
                            nodes = enhanced_tree.get("nodes", {})
                            node_id = f"{group_id}_{choice}"
                            node = nodes.get(node_id, {}) if isinstance(nodes, dict) else {}
                            conflicts_with = node.get("conflicts_with", []) if isinstance(node, dict) else []
                            # Check if any conflicting branch is already selected
                            for conflict_id in conflicts_with:
                                if isinstance(conflict_id, str):
                                    # conflict_id is like "path_b" or "military_doctrine_raiders"
                                    # Check if any branch matching this is selected
                                    for bid, bchoice in branches.items():
                                        conflict_node_id = f"{bid}_{bchoice}"
                                        if conflict_node_id == conflict_id or bid == conflict_id:
                                            raise AssertionError(f"RESEARCH_BRANCH_CONFLICTS_WITH: {group_id}_{choice} conflicts with {bid}_{bchoice}")
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, ImportError) as e:
                        raise AssertionError("RESEARCH_BOOKS_CONFLICT_CHECK_FAILED") from e
                    break
                repo_root = repo_root.parent

    branches[group_id] = str(choice)
    st["last_book_tick"] = int(tick)

    # Store effects in state (for future hooks - no core changes)
    effects = st.get("effects") if isinstance(st.get("effects"), dict) else {}
    if not isinstance(effects, dict):
        effects = {}
        st["effects"] = effects
    
    # Apply effects based on group/choice (additive, stored for hooks)
    if group_id == "production_efficiency" and choice == "farming":
        effects["production_mult_milli"] = int(effects.get("production_mult_milli") or 1000) + 100  # +10%
    elif group_id == "production_efficiency" and choice == "ore_processing":
        effects["production_mult_milli"] = int(effects.get("production_mult_milli") or 1000) + 150  # +15%
    
    if group_id == "military_doctrine" and choice == "raiders":
        effects["troop_training_speed_milli"] = int(effects.get("troop_training_speed_milli") or 1000) + 200  # +20%
    
    if group_id == "trade_networks" and choice == "merchants":
        effects["market_fee_reduction_bp"] = int(effects.get("market_fee_reduction_bp") or 0) + 50  # -5% fees
    
    st["effects"] = effects

    _write_json(rp, doc)
    
    # Research audit metrics: track to world.stats
    try:
        from game.mvp.metrics import bump_stats_int, update_world_stats
        wpath = Path(workdir) / "world.json"
        try:
            wdoc = json.loads(wpath.read_text(encoding="utf-8")) if wpath.exists() else {"schema": "world_v0", "tick": int(tick), "stats": {}}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            wdoc = {"schema": "world_v0", "tick": int(tick), "stats": {}}
        st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
        if not isinstance(st, dict):
            st = {}
        bump_stats_int(st, "research_started_total", 1)
        bump_stats_int(st, "branches_selected_total", 1)
        update_world_stats(workdir, tick=int(tick), updates=st)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("RESEARCH_BOOKS_AUDIT_METRICS_FAILED") from e
    
    return {"ok": True, "group_id": group_id, "choice": str(choice)}


def _resolve_book_branch(workdir: str, book_id: str) -> Tuple[str, str]:
    tree = _load_tree(Path(workdir))
    books = tree.get("books") if isinstance(tree, dict) else None
    if not isinstance(books, dict):
        return "", ""
    b = books.get(str(book_id))
    if not isinstance(b, dict):
        return "", ""
    return str(b.get("group_id") or ""), str(b.get("choice") or "")


def _load_tree(wd: Path) -> Dict[str, Any]:
    repo_root = wd.parent if wd.name == "workdir" else wd
    # Repo-root probing: walk up until we find game/config.
    cur = wd
    for _ in range(5):
        cand = cur / "game" / "config" / "research_tree_v1.json"
        if cand.exists():
            return _read_json(cand, {})
        cur = cur.parent
    # Fallback: try relative to cwd (tests)
    cand = Path("game") / "config" / "research_tree_v1.json"
    return _read_json(cand, {})


def _read_json(p: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not p.exists():
        return dict(default)
    obj = json.loads(p.read_text(encoding="utf-8"))
    return obj if isinstance(obj, dict) else dict(default)


def _write_json(p: Path, obj: Dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")
