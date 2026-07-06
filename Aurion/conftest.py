"""Pytest configuration.

This repository intentionally carries legacy source snapshots under
`legacy_factory_src/` for reference and manual extraction.

Those snapshots may contain their own test suites and package layouts that are
not meant to be imported or collected in the main project test run.

We therefore exclude them from test collection.
"""

# Prevent pytest from collecting any tests under the legacy snapshot directory.
collect_ignore_glob = [
    "legacy_factory_src/*",
]
