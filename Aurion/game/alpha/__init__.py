"""Alpha gameplay layer.

MVP loop (build/train/attack/report/replay) is stable and locked by CANON.
Alpha introduces additional content loops (heroes + expeditions) while keeping:
- tick-only mutations
- append-only commands
- deterministic outcomes
"""
