from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


_ALLOWED_EFFECT_KINDS = {"NOOP", "GIVE_GOLD", "GIVE_SHARD_TOKEN", "ADD_HERO_PERK_POINTS", "MINT_ITEM"}


def _read_json(p: Path) -> Dict[str, Any]:
    import json

    return json.loads(p.read_text(encoding="utf-8"))


def export_game_expeditions_proof(*, repo_root: Path, work_root: Path) -> None:
    """Validate expeditions content deterministically and write reports/game_expeditions_proof.json."""

    report: Dict[str, Any] = {
        "schema": "game_expeditions_proof_v1",
        "ok": True,
        "violations_total": 0,
        "violations": [],
    }
    violations: List[Dict[str, Any]] = []

    content_path = repo_root / "game" / "content" / "expeditions" / "expeditions_v1.json"
    if not content_path.exists():
        violations.append({"code": "missing_content", "path": str(content_path)})
    else:
        try:
            doc = _read_json(content_path)
        except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError) as e:
            violations.append({"code": "content_read_failed", "path": str(content_path), "detail": str(e)})
            doc = {}
        if not isinstance(doc, dict) or doc.get("schema") != "expeditions_v1":
            violations.append({"code": "bad_schema", "path": str(content_path), "have": (doc.get("schema") if isinstance(doc, dict) else None)})

        nodes = doc.get("nodes") if isinstance(doc, dict) else None
        if not isinstance(nodes, dict) or not nodes:
            violations.append({"code": "missing_nodes", "path": str(content_path)})
        else:
            for node_id in sorted(nodes.keys()):
                node = nodes.get(node_id)
                if not isinstance(node_id, str) or not node_id:
                    violations.append({"code": "bad_node_id", "node_id": str(node_id)})
                    continue
                if not isinstance(node, dict):
                    violations.append({"code": "bad_node", "node_id": node_id})
                    continue
                txt = node.get("text")
                if not isinstance(txt, str) or not txt.strip():
                    violations.append({"code": "missing_text", "node_id": node_id})
                choices = node.get("choices")
                if not isinstance(choices, dict) or not choices:
                    violations.append({"code": "missing_choices", "node_id": node_id})
                    continue
                # 2..3 choices, keys A/B/C subset
                keys = [k for k in choices.keys() if isinstance(k, str) and k in ("A", "B", "C")]
                keys_sorted = sorted(keys)
                if len(keys_sorted) < 2 or len(keys_sorted) > 3:
                    violations.append({"code": "bad_choice_count", "node_id": node_id, "have": len(keys_sorted)})
                for ck in keys_sorted:
                    cdoc = choices.get(ck)
                    if not isinstance(cdoc, dict):
                        violations.append({"code": "bad_choice", "node_id": node_id, "choice": ck})
                        continue
                    ctext = cdoc.get("text")
                    if not isinstance(ctext, str) or not ctext.strip():
                        violations.append({"code": "missing_choice_text", "node_id": node_id, "choice": ck})
                    effs = cdoc.get("effects")
                    if not isinstance(effs, list):
                        violations.append({"code": "missing_effects", "node_id": node_id, "choice": ck})
                        continue
                    for i, eff in enumerate(effs):
                        if not isinstance(eff, dict):
                            violations.append({"code": "bad_effect", "node_id": node_id, "choice": ck, "index": int(i)})
                            continue
                        kind = str(eff.get("kind") or "")
                        if kind not in _ALLOWED_EFFECT_KINDS:
                            violations.append({"code": "unknown_effect_kind", "node_id": node_id, "choice": ck, "index": int(i), "kind": kind})
                        if kind == "GIVE_GOLD":
                            amt = eff.get("amount")
                            if not isinstance(amt, int) or int(amt) < 0:
                                violations.append({"code": "bad_gold_amount", "node_id": node_id, "choice": ck, "index": int(i), "have": amt})
                        if kind == "GIVE_SHARD_TOKEN":
                            token = eff.get("token")
                            amt = eff.get("amount")
                            if not isinstance(token, str) or not token:
                                violations.append({"code": "bad_shard_token", "node_id": node_id, "choice": ck, "index": int(i)})
                            if not isinstance(amt, int) or int(amt) < 0:
                                violations.append({"code": "bad_shard_amount", "node_id": node_id, "choice": ck, "index": int(i), "have": amt})

                        if kind == "ADD_HERO_PERK_POINTS":
                            amt = eff.get("amount")
                            if not isinstance(amt, int) or int(amt) < 0:
                                violations.append({"code": "bad_perk_points_amount", "node_id": node_id, "choice": ck, "index": int(i), "have": amt})

                        if kind == "MINT_ITEM":
                            item_id = eff.get("item_id")
                            qty = eff.get("qty")
                            if not isinstance(item_id, str) or not item_id:
                                violations.append({"code": "bad_mint_item_id", "node_id": node_id, "choice": ck, "index": int(i)})
                            if not isinstance(qty, int) or int(qty) < 0:
                                violations.append({"code": "bad_mint_qty", "node_id": node_id, "choice": ck, "index": int(i), "have": qty})

    report["violations"] = violations
    report["violations_total"] = int(len(violations))
    report["ok"] = bool(len(violations) == 0)

    out_dir = Path(str(work_root)) / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "game_expeditions_proof.json"
    out_path.write_text(canonical_dumps(report) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    export_game_expeditions_proof(repo_root=repo_root, work_root=Path(str(args.work_root)))
