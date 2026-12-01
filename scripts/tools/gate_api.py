#!/usr/bin/env python3
"""Shared gate types for the v10.0.2 rules system (frozen interface, SPEC section 2.1).

No heavy imports: numpy is referenced only for type checking, so plan-time tools can import this module for free.

Exit codes are the same in compile_and_verify, master_gate, look_s_render, voice_prep and the glue tools:
  0 EXIT_OK        VERIFIED, or DONE_WITH_CONCERNS (advisory findings or user-approved waivers only)
  1 EXIT_REJECTED  an error rule was violated, a gate raised, or the time budget ran out
  2 EXIT_INPUT     input / provenance / binding error
  3 EXIT_WAIVED    an escape flag was used without a user-approved waiver (not deliverable)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Iterator, Protocol, Sequence

if TYPE_CHECKING:  # pragma: no cover
    import numpy as np

EXIT_OK, EXIT_REJECTED, EXIT_INPUT, EXIT_WAIVED = 0, 1, 2, 3

SEVERITIES = ("error", "advisory")
VERDICTS = ("VERIFIED", "DONE_WITH_CONCERNS", "WAIVED", "REJECTED")
TRACKS = ("A", "B")


class InputError(Exception):
    """Bad input, provenance or binding. Tools map it to exit 2 (EXIT_INPUT)."""


@dataclass(frozen=True)
class Finding:
    rule: str                     # ledger id, e.g. "R1a.text_clear_exact"
    severity: str                 # "error" | "advisory" (filled from the ledger by rules_ledger.report)
    detail: str
    t: float | None = None        # master seconds
    scene: str | None = None
    value: float | None = None
    limit: float | None = None
    bbox: tuple[int, int, int, int] | None = None   # full-res x0, y0, x1, y1
    evidence: str | None = None   # path of a contact crop


class RuleViolation(Exception):
    """Raised by rules_ledger.raise_if_error() in plan-time tools when a severity=error finding exists.

    `finding` is the first error; `findings` holds every error finding of that call."""

    def __init__(self, finding: Finding, findings: Sequence[Finding] | None = None) -> None:
        self.finding: Finding = finding
        self.findings: tuple[Finding, ...] = tuple(findings) if findings else (finding,)
        extra = f" (+{len(self.findings) - 1} more)" if len(self.findings) > 1 else ""
        super().__init__(f"{finding.rule}: {finding.detail}{extra}")


@dataclass(frozen=True)
class Check:
    rules: tuple[str, ...]
    fn: Callable[["GateContext"], list[Finding]]
    tracks: tuple[str, ...] = ("B",)        # "A", "B"


class GateContext(Protocol):                # the concrete class lives in master_gate.py (G1)
    master: Path
    master_sha256: str
    work: Path
    track: str
    probe: dict                             # ffprobe streams / format
    manifest: dict                          # <master>.render.json
    summary: dict                           # look_s_render final summary
    overlays: list[dict]                    # overlays_final.json
    scenes: list[dict]                      # scenes_final.json
    compile_summary: dict | None

    def y_frames(self) -> Iterator[tuple[int, "np.ndarray"]]: ...      # cached full-res Y plane

    def sample_frames(self, idx: Sequence[int], half: bool = True) -> dict[int, "np.ndarray"]: ...  # BGR

    def segment_frames(self, scene_id: str, idx: Sequence[int]) -> dict[int, "np.ndarray"]: ...
