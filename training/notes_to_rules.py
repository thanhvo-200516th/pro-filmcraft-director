#!/usr/bin/env python3
"""Convert timestamped editor notes (`MM:SS [PACING|FLOW|TYPO|VISUAL|AUDIO] note`) into persistent rules in brain/ or styles/*/FRAME.md."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
NOTE_RE = re.compile(r"^\s*(?:[-*]\s*)?(\d{1,2}:\d{2})\s+\[(PACING|FLOW|TYPO|VISUAL|AUDIO)\]\s+(.+?)\s*$", re.I)

TAG_ROUTING = {
    "PACING": "brain/02_rhythm_pacing_flow.md",
    "FLOW": "brain/02_rhythm_pacing_flow.md",
    "AUDIO": "brain/02_rhythm_pacing_flow.md",
    "VISUAL": "brain/03_visual_motivation.md",
    "TYPO": "styles/dark_agency_bento/FRAME.md",
}


def parse_notes(text: str) -> list[dict[str, str]]:
    parsed: list[dict[str, str]] = []
    for line in text.splitlines():
        m = NOTE_RE.match(line)
        if m:
            parsed.append({"time": m.group(1), "tag": m.group(2).upper(), "rule": m.group(3).strip()})
    return parsed


def apply_notes(notes: list[dict[str, str]], *, style: str | None = None, style_isolated: bool = False, root: Path = SKILL_ROOT) -> dict[str, int]:
    counts: dict[str, int] = {}
    for n in notes:
        rel = TAG_ROUTING[n["tag"]]
        if style:
            rules_rel = f"styles/{style}/rules.md"
            frame_rel = f"styles/{style}/FRAME.md"
            if style_isolated and (root / rules_rel).is_file():
                rel = rules_rel
            elif n["tag"] == "TYPO":
                rel = rules_rel if (root / rules_rel).is_file() else frame_rel
        target = root / rel
        if not target.is_file():
            continue
        existing = target.read_text(encoding="utf-8")
        bullet = f"- `[{n['tag']} @ {n['time']}]` {n['rule']}"
        if bullet in existing:
            continue
        header = "\n## Editor Learned Rules\n"
        if "## Editor Learned Rules" not in existing:
            existing = existing.rstrip() + "\n" + header
        target.write_text(existing.rstrip() + "\n" + bullet + "\n", encoding="utf-8")
        counts[rel] = counts.get(rel, 0) + 1
    return counts


def main() -> int:
    ap = argparse.ArgumentParser(description="Turn timestamped editor notes into persistent rules in brain/ or styles/<style>/rules.md.")
    ap.add_argument("--notes", required=True, help="Path to notes .txt/.md file (lines: MM:SS [TAG] description)")
    ap.add_argument("--style", help="Optional style folder name for style-isolated rules (prefers rules.md if present)")
    ap.add_argument("--style-only", action="store_true", help="Route ALL tags strictly into styles/<style>/rules.md without touching global brain/")
    ap.add_argument("--dry-run", action="store_true", help="Parse and print without writing")
    args = ap.parse_args()

    notes = parse_notes(Path(args.notes).read_text(encoding="utf-8"))
    if not notes:
        print("No valid notes matched `MM:SS [PACING|FLOW|TYPO|VISUAL|AUDIO] description`.")
        return 1
    if args.dry_run:
        for n in notes:
            print(f"{n['time']} [{n['tag']}] -> {n['rule']}")
        return 0
    counts = apply_notes(notes, style=args.style, style_isolated=bool(args.style_only))
    print("Updated:", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
