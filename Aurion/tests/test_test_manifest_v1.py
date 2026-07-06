from __future__ import annotations

import json
from pathlib import Path

from tools.tests_manifest import build_manifest


def _canonical_json(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"


def test_test_manifest_is_up_to_date_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    manifest_path = repo_root / "tests" / "TEST_MANIFEST.json"
    assert manifest_path.exists()

    expected = _canonical_json(build_manifest(repo_root))
    actual = manifest_path.read_text(encoding="utf-8")
    assert actual == expected


def test_historical_experiment_tests_have_docstring_contract_v1() -> None:
    """Only enforces docstring contract for tests explicitly tagged as historical/experiment.

    Tagging convention (inside test function docstring):
      CATEGORY: historical
      or
      CATEGORY: experiment

    Required fields in the same docstring:
      WHY:
      BREAKS_IF:
      REMOVE_WHEN:
    """

    repo_root = Path(__file__).resolve().parents[1]
    manifest = build_manifest(repo_root)

    # Walk manifest deterministically
    for f in manifest["files"]:
        for t in f["tests"]:
            doc = t.get("docstring") or ""
            doc_lines = [ln.strip() for ln in doc.splitlines() if ln.strip()]
            tag = None
            for ln in doc_lines:
                if ln.startswith("CATEGORY:"):
                    tag = ln.split(":", 1)[1].strip().lower()
                    break

            if tag not in ("historical", "experiment"):
                continue

            required = ("WHY:", "BREAKS_IF:", "REMOVE_WHEN:")
            for r in required:
                assert any(ln.startswith(r) for ln in doc_lines), (
                    f"Missing '{r}' in docstring contract for {t['function']} in {f['file']}"
                )
