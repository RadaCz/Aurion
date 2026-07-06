from __future__ import annotations

import pytest

pytestmark = [pytest.mark.t0]

from aurion_core.canonical_json import canonical_dumps, canonical_hash

def test_canonical_dumps_is_stable_for_same_object():
    obj = {"b": 1, "a": {"y": 2, "x": 3}, "list": [{"k": 1}, {"k": 2}]}
    s1 = canonical_dumps(obj)
    s2 = canonical_dumps(obj)
    assert s1 == s2
    assert canonical_hash(obj) == canonical_hash(obj)

def test_canonical_dumps_ignores_dict_insertion_order():
    obj1 = {"b": 1, "a": 2}
    obj2 = {"a": 2, "b": 1}
    assert canonical_dumps(obj1) == canonical_dumps(obj2)
    assert canonical_hash(obj1) == canonical_hash(obj2)

def test_canonical_dumps_changes_only_when_content_changes():
    base = {"a": 1, "b": 2}
    changed = {"a": 1, "b": 3}
    assert canonical_dumps(base) != canonical_dumps(changed)
    assert canonical_hash(base) != canonical_hash(changed)
