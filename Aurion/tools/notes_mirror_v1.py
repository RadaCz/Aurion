"""One-way mirror of `Aurion/.agents/fable/*.md` → `Aurion/notes/agents/*.md`.

Owner directive 2026-07-15 (R11-audit follow-up): the canonical agent notes
live in `.agents/fable/` (gitignored — no backup, invisible to Obsidian
because it's a dotfolder). Mirror them into `notes/agents/` (checked in,
Obsidian-visible) at the end of every round so Radek has both a git-safe
snapshot AND a browsable copy.

Rules:
  - ONE-WAY. Source of truth stays `.agents/fable/`. Anything edited only
    in the mirror gets overwritten on next run — don't edit the mirror.
  - Each mirrored file gets a two-line banner at the top pointing back
    to the source path; agents opening the mirror by mistake read the
    banner and go edit the source instead.
  - Deletes in the source propagate: mirror files whose source no longer
    exists are removed.
  - Non-.md files are ignored (the source folder is markdown-only by
    convention; skips protect against copying accidental binaries).

Usage: run from repo root or Aurion/ — the script resolves paths from
its own location.
    python -m tools.notes_mirror_v1
"""

from __future__ import annotations

from pathlib import Path
import sys

_MIRROR_HEADER_PREFIX = "<!-- MIRROR — auto-copied from"
_MIRROR_HEADER_LINES = 3  # banner + source path + blank


def _repo_aurion_root() -> Path:
    """Return the Aurion/ folder (parent of tools/)."""
    here = Path(__file__).resolve()
    # tools/notes_mirror_v1.py  →  tools/  →  Aurion/
    return here.parent.parent


def _make_banner(source_relpath: str) -> str:
    return (
        f"{_MIRROR_HEADER_PREFIX} {source_relpath} — DO NOT EDIT HERE, "
        f"edit the source. This mirror is regenerated at the end of every round. -->\n"
        f"<!-- Source of truth: Aurion/{source_relpath} (gitignored) -->\n"
        f"\n"
    )


def _strip_stale_banner(text: str) -> str:
    """If the source file itself already starts with our mirror banner (shouldn't,
    but just in case), strip it so we don't double-prefix."""
    lines = text.split("\n", _MIRROR_HEADER_LINES)
    if lines and lines[0].startswith(_MIRROR_HEADER_PREFIX):
        return "\n".join(lines[_MIRROR_HEADER_LINES:]) if len(lines) > _MIRROR_HEADER_LINES else ""
    return text


def mirror_agent_notes() -> dict:
    """Perform the mirror. Returns a summary dict for logging."""
    aurion = _repo_aurion_root()
    source_dir = aurion / ".agents" / "fable"
    dest_dir = aurion / "notes" / "agents"

    if not source_dir.exists():
        raise SystemExit(
            f"notes_mirror_v1: source {source_dir} not found — nothing to mirror"
        )

    dest_dir.mkdir(parents=True, exist_ok=True)

    source_md = sorted(source_dir.glob("*.md"))
    source_names = {p.name for p in source_md}

    updated: list[str] = []
    unchanged: list[str] = []
    for src in source_md:
        raw = src.read_text(encoding="utf-8")
        body = _strip_stale_banner(raw)
        rel = f".agents/fable/{src.name}"
        wrapped = _make_banner(rel) + body
        dest = dest_dir / src.name
        if dest.exists() and dest.read_text(encoding="utf-8") == wrapped:
            unchanged.append(src.name)
        else:
            dest.write_text(wrapped, encoding="utf-8")
            updated.append(src.name)

    # Remove mirror files whose source is gone. Sorted iteration keeps
    # log output + removal order deterministic (arch guard
    # test_determinism_mines_scan_smoke).
    removed: list[str] = []
    for dest in sorted(dest_dir.glob("*.md")):
        if dest.name == "README.md":
            continue
        if dest.name not in source_names:
            dest.unlink()
            removed.append(dest.name)

    # Always (re)write the README so it stays in sync with the script
    readme = dest_dir / "README.md"
    readme_body = (
        "# notes/agents — one-way mirror of .agents/fable/\n"
        "\n"
        "**Do not edit files in this folder.** They are auto-copied from\n"
        "`Aurion/.agents/fable/*.md` at the end of every round by\n"
        "`Aurion/tools/notes_mirror_v1.py`.\n"
        "\n"
        "The source lives in `.agents/fable/` which is gitignored — this\n"
        "mirror gives Radek a git-tracked, Obsidian-visible copy without\n"
        "moving the source (which agents still write to as their working\n"
        "state).\n"
        "\n"
        "To regenerate manually:\n"
        "\n"
        "```\n"
        "cd Aurion && python -m tools.notes_mirror_v1\n"
        "```\n"
    )
    if not readme.exists() or readme.read_text(encoding="utf-8") != readme_body:
        readme.write_text(readme_body, encoding="utf-8")

    return {
        "source": str(source_dir),
        "dest": str(dest_dir),
        "updated": updated,
        "unchanged": unchanged,
        "removed": removed,
    }


def main() -> int:
    summary = mirror_agent_notes()
    print(f"notes_mirror_v1: source={summary['source']}")
    print(f"notes_mirror_v1: dest  ={summary['dest']}")
    print(f"notes_mirror_v1: {len(summary['updated'])} updated, "
          f"{len(summary['unchanged'])} unchanged, {len(summary['removed'])} removed")
    if summary["updated"]:
        for name in summary["updated"]:
            print(f"  updated  {name}")
    if summary["removed"]:
        for name in summary["removed"]:
            print(f"  removed  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
