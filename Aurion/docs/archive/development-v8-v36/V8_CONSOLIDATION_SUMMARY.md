# Aurion ZIP v8 Consolidation Summary

This build applies the verdict-focused stabilization pass:

- Product scope lock for game-only closed alpha.
- Public-copy lock removing third-party comparison wording from visible UI/docs.
- 10-minute playtest checklist.
- T0 oracle timeout test fix.
- Test subprocess timeout guard.
- Pytest shard CLI alias fix (`--shard-size`, `--shard-from`, `--shard-to`) plus shard/collect timeouts.
- Player top navigation reduced visually to Map / Village / Quests / Reports / More while preserving legacy DOM IDs for compatibility tests.

No Core truth-state rules were changed.
