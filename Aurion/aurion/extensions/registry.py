
"""
Extension registry (outside locked core).
Populates aurion_core.ports.{VALIDATORS, CRITERIA, PATCHES}
"""
from aurion_core.ports import VALIDATORS, CRITERIA, PATCHES

def register_validator(name, fn):
    VALIDATORS[name] = fn

def register_criteria(name, fn):
    CRITERIA[name] = fn

def register_patch(fn):
    PATCHES.append(fn)

def clear_all():
    VALIDATORS.clear()
    CRITERIA.clear()
    PATCHES.clear()
