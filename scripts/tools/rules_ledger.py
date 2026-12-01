#!/usr/bin/env python3
"""Rules ledger access for the v10.0.2 rules system (frozen interface, SPEC section 2.1).

`presets/rules_ledger.json` lists every rule with its severity, thresholds (code constants stay canonical, the ledger holds
mirrors), enforcement symbols and controls. Every gate records a violation through `report()`; `verdict()` is the only
verdict function (compile_and_verify, master_gate and look_s_render all call it).

There is deliberately no environment variable that changes the ledger path or disables a rule. Tests that need a temporary
ledger monkeypatch `LEDGER_PATH` or pass `path=` to `load()`.

CLI: `rules_ledger.py --check [--ledger PATH]` validates the ledger and prints its sha256; `--ids` lists the rule ids.
"""

from __future__ import annotations

import argparse
import ast
import copy
import datetime as _dt
import hashlib
import json
import re
import sys
from pathlib import Path

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from gate_api import (  # noqa: E402
    EXIT_INPUT, EXIT_OK, EXIT_REJECTED, EXIT_WAIVED, SEVERITIES, TRACKS, Finding, InputError, RuleViolation,
)

SKILL_ROOT = _TOOLS.parent.parent
LEDGER_PATH = SKILL_ROOT / "presets" / "rules_ledger.json"

RULE_ID_RE = re.compile(r"^[A-Z][0-9]+[a-z]?\.[a-z0-9_]+$")
MEASURED_ON = ("rendered_frames", "rendered_audio", "plan", "static_code", "docs")
STATUSES = ("active", "calibrating", "pending_user")        # never "waived"
OWNER_GROUPS = ("G1", "G2", "G3", "G4")
RULE_KEYS = ("id", "statement", "severity", "measured_on", "applies_to", "owner_group", "status", "thresholds",
             "enforced_by", "negative_controls", "positive_controls", "waiver_flags")
TOP_KEYS = ("ledger_version", "rules", "flags", "entrypoints", "sampling", "version_historical", "changelog")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Breach 3: a rule's severity is pinned HERE, in code. Editing the ledger alone (error -> advisory) makes load() fail; weakening a
# rule needs this constant, the ledger, the changelog and a reviewer's eyes on one diff. Every rule is an error today.
SEVERITY_PIN: dict[str, str] = {rid: "error" for rid in (
    "M1.ledger_complete", "M2.verdict_severity", "M3.waivers", "M4.delivery_chokepoint", "M5.threshold_pin",
    "M6.no_silent_skip", "M7.runner", "M8.gate_fail_closed", "R6.hygiene_ratchet", "G0.binding", "G0.fidelity", "G0.budget",
    "R1a.text_clear_exact", "R1b.text_clear_measured", "R1c.behind_subject_occlusion", "R1d.text_safe_plan",
    "R2a.contrast_rendered", "R2b.polarity_derived", "R3a.voice_prep", "R3b.stem_gate_blocking", "R3c.master_loudness",
    "R3d.look_s_profile_lock", "R4a.hook_motion_master", "R4b.flash_master", "R5a.broll_plan_preflight", "R5b.broll_rendered",
    "R7a.skill_structure", "R7b.version_sync", "R7c.cli_doc_parity", "R7d.recipe_single_source", "R7e.render_manifest_contract",
    "R8a.fonts_manifest_resolves", "R8b.rendered_fonts_declared", "R9a.audio_binding", "R9b.ink_reconciliation",
    "R9c.mirror_parity", "R10a.matte_source_islands", "R10b.matte_edge_jitter", "R10c.card_edges_specks", "R11a.luma_legal",
    "R11b.source_spec")}
FINDING_KW = ("t", "scene", "value", "limit", "bbox", "evidence")

_CACHE: dict[str, tuple[tuple[int, int], dict]] = {}


# ----------------------------------------------------------------------------- load / validate
def _validate(doc: dict) -> list[str]:
    errs: list[str] = []
    if not isinstance(doc, dict):
        return ["ledger root is not an object"]
    errs += [f"missing top-level key {k!r}" for k in TOP_KEYS if k not in doc]
    if errs:
        return errs
    ids: set[str] = set()
    finding_ids: set[str] = set()
    th_names: set[str] = set()
    for i, r in enumerate(doc["rules"]):
        rid = r.get("id", f"#{i}") if isinstance(r, dict) else f"#{i}"
        if not isinstance(r, dict):
            errs.append(f"rule {rid}: not an object")
            continue
        errs += [f"rule {rid}: missing {k!r}" for k in RULE_KEYS if k not in r]
        if not RULE_ID_RE.match(str(rid)):
            errs.append(f"rule {rid}: id does not match {RULE_ID_RE.pattern}")
        if rid in ids or rid in finding_ids:
            errs.append(f"rule {rid}: duplicate id")
        ids.add(rid)
        if not str(r.get("statement", "")).strip():
            errs.append(f"rule {rid}: empty statement")
        if r.get("severity") not in SEVERITIES:
            errs.append(f"rule {rid}: severity {r.get('severity')!r} not in {SEVERITIES}")
        elif rid not in SEVERITY_PIN:
            errs.append(f"rule {rid}: not in rules_ledger.SEVERITY_PIN (a new rule needs its pinned severity in code)")
        elif r["severity"] != SEVERITY_PIN[rid]:
            errs.append(f"rule {rid}: ledger severity {r['severity']!r} != the pinned {SEVERITY_PIN[rid]!r} "
                        "(rules_ledger.SEVERITY_PIN; a rule is never weakened by editing the ledger alone)")
        if r.get("measured_on") not in MEASURED_ON:
            errs.append(f"rule {rid}: measured_on {r.get('measured_on')!r} not in {MEASURED_ON}")
        if r.get("status") not in STATUSES:
            errs.append(f"rule {rid}: status {r.get('status')!r} not in {STATUSES}")
        if r.get("owner_group") not in OWNER_GROUPS:
            errs.append(f"rule {rid}: owner_group {r.get('owner_group')!r} not in {OWNER_GROUPS}")
        at = r.get("applies_to")
        if not isinstance(at, list) or not at or any(t not in TRACKS for t in at):
            errs.append(f"rule {rid}: applies_to {at!r} must be a non-empty subset of {TRACKS}")
        for k in ("enforced_by", "negative_controls", "positive_controls", "waiver_flags"):
            if not isinstance(r.get(k, []), list) or any(not isinstance(x, str) or not x for x in r.get(k, [])):
                errs.append(f"rule {rid}: {k} must be a list of non-empty strings")
        for th in r.get("thresholds", []) if isinstance(r.get("thresholds"), list) else []:
            if not isinstance(th, dict) or set(th) != {"name", "value", "mirror"}:
                errs.append(f"rule {rid}: threshold {th!r} must have exactly name / value / mirror")
                continue
            if th["name"] in th_names:
                errs.append(f"rule {rid}: threshold {th['name']} is listed twice in the ledger")
            th_names.add(th["name"])
            if "::" not in str(th["mirror"]):
                errs.append(f"rule {rid}: threshold {th['name']} mirror {th['mirror']!r} is not 'path::symbol'")
        for fid in r.get("finding_ids", []):
            if fid in ids or fid in finding_ids:
                errs.append(f"rule {rid}: finding id {fid} duplicates another id")
            finding_ids.add(fid)
        if r.get("severity") == "error" and "advisory_when" in r and not str(r["advisory_when"]).strip():
            errs.append(f"rule {rid}: advisory_when is empty")
    errs += [f"rules_ledger.SEVERITY_PIN names {rid} but the ledger has no such rule" for rid in SEVERITY_PIN if rid not in ids]
    waiver_map: dict[str, set[str]] = {}
    seen_flags: set[tuple[str, str]] = set()
    for fl in doc["flags"]:
        key = (fl.get("tool"), fl.get("flag"))
        if not all(isinstance(x, str) and x for x in key):
            errs.append(f"flag {fl!r}: tool and flag are required")
            continue
        if key in seen_flags:
            errs.append(f"flag {key}: listed twice")
        seen_flags.add(key)
        if fl.get("kind") == "waiver":
            rules = fl.get("rules")
            if not isinstance(rules, list) or not rules:
                errs.append(f"flag {key}: waiver without rules")
                continue
            errs += [f"flag {key}: unknown rule {x}" for x in rules if x not in ids]
            waiver_map[f"{key[0]}:{key[1]}"] = set(rules)
        elif fl.get("kind") == "non_waiver":
            if not str(fl.get("reason", "")).strip():
                errs.append(f"flag {key}: non_waiver without a reason")
        else:
            errs.append(f"flag {key}: kind {fl.get('kind')!r} not waiver / non_waiver")
    for r in doc["rules"]:
        if not isinstance(r, dict):
            continue
        for wf in r.get("waiver_flags", []):
            if r.get("id") not in waiver_map.get(wf, set()):
                errs.append(f"rule {r.get('id')}: waiver_flags {wf} is not a ledger waiver flag covering this rule")
    for wf, rules in waiver_map.items():
        for rid in rules:
            rr = next((x for x in doc["rules"] if isinstance(x, dict) and x.get("id") == rid), {})
            if wf not in rr.get("waiver_flags", []):
                errs.append(f"flag {wf}: waives {rid} but that rule does not list it in waiver_flags")
    if not isinstance(doc["sampling"], dict):
        errs.append("sampling is not an object")
    for c in doc["changelog"]:
        if not (isinstance(c, dict) and DATE_RE.match(str(c.get("date", ""))) and c.get("change") and c.get("reason")):
            errs.append(f"changelog entry {c!r} needs date (YYYY-MM-DD), change and reason")
    return errs


def _load_cached(path: Path) -> dict:
    p = Path(path).resolve()
    try:
        st = p.stat()
        raw = p.read_bytes()
    except OSError as exc:
        raise InputError(f"rules ledger not readable: {p}: {exc}") from exc
    key = (st.st_mtime_ns, st.st_size)
    hit = _CACHE.get(str(p))
    sha = hashlib.sha256(raw).hexdigest()
    if hit and hit[0] == key and hit[1].get("_sha256") == sha:
        return hit[1]
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"rules ledger is not valid UTF-8 JSON: {p}: {exc}") from exc
    errs = _validate(doc)
    if errs:
        raise InputError(f"rules ledger {p} is invalid ({len(errs)} problems):\n  " + "\n  ".join(errs))
    doc["_sha256"] = sha
    doc["_path"] = str(p)
    _CACHE[str(p)] = (key, doc)
    return doc


def load(path: Path | None = None) -> dict:
    """presets/rules_ledger.json (validated), sha256 of the file bytes attached as ["_sha256"]. Returns a private copy."""
    return copy.deepcopy(_load_cached(Path(path) if path is not None else LEDGER_PATH))


def rule(rule_id: str, path: Path | None = None) -> dict:
    """The ledger rule for an id or one of its `finding_ids`. Unknown id -> KeyError."""
    doc = _load_cached(Path(path) if path is not None else LEDGER_PATH)
    for r in doc["rules"]:
        if r["id"] == rule_id or rule_id in r.get("finding_ids", []):
            return copy.deepcopy(r)
    raise KeyError(f"rule id {rule_id!r} is not in the rules ledger {doc['_path']}")


# ----------------------------------------------------------------------------- findings / verdict
def report(rule_id: str, ok: bool, detail: str, **kw) -> Finding | None:
    """One rule outcome. ok -> None; otherwise a Finding whose severity comes from the ledger.

    Unknown id -> KeyError, even when ok (fail loud). `severity="advisory"` is accepted only for a rule whose ledger entry
    documents the case in `advisory_when`; `severity="error"` may always tighten an advisory rule."""
    r = rule(rule_id)
    if not isinstance(ok, bool):
        raise TypeError(f"report({rule_id!r}): ok must be a bool, got {type(ok).__name__}")
    sev = kw.pop("severity", None)
    unknown = sorted(set(kw) - set(FINDING_KW))
    if unknown:
        raise TypeError(f"report({rule_id!r}): unknown keyword(s) {unknown}; allowed {FINDING_KW + ('severity',)}")
    if ok:
        return None
    severity = r["severity"]
    if sev is not None:
        if sev not in SEVERITIES:
            raise ValueError(f"report({rule_id!r}): severity {sev!r} not in {SEVERITIES}")
        if sev == "advisory" and severity == "error" and not str(r.get("advisory_when", "")).strip():
            raise ValueError(f"report({rule_id!r}): the ledger does not allow an advisory finding for this error rule")
        severity = sev
    bbox = kw.get("bbox")
    if bbox is not None:
        kw["bbox"] = tuple(int(v) for v in bbox)
    return Finding(rule=rule_id, severity=severity, detail=str(detail), **kw)


def raise_if_error(findings: list[Finding]) -> None:
    """Plan-time tools: RuleViolation on any error finding (None entries from report() are ignored)."""
    errors = [f for f in findings if f is not None and f.severity != "advisory"]
    if errors:
        raise RuleViolation(errors[0], errors)


def verdict(findings: list[Finding], waivers_used: list[dict], approved: list[dict]) -> tuple[str, int]:
    """-> ("VERIFIED" | "DONE_WITH_CONCERNS" | "WAIVED" | "REJECTED", exit code).

    REJECTED (1): an error finding on a rule that no waiver flag in use covers.
    WAIVED (3): a waiver flag is in use without a matching user-approved entry (rule + flag) in work/waivers.json.
    DONE_WITH_CONCERNS (0): only advisory findings, and / or waived findings whose waivers are all user-approved.
    VERIFIED (0): no finding and no waiver in use. A finding with an unknown severity counts as an error."""
    real = [f for f in findings if f is not None]
    try:
        used = [(str(w["rule"]), str(w["flag"])) for w in waivers_used]
        ok_pairs = {(str(a["rule"]), str(a["flag"])) for a in approved}
    except (KeyError, TypeError) as exc:
        raise InputError(f"waiver entries need 'rule' and 'flag': {exc}") from exc
    waived_rules = {r for r, _ in used}
    errors = [f for f in real if f.severity != "advisory"]
    if any(f.rule not in waived_rules for f in errors):
        return "REJECTED", EXIT_REJECTED
    if any(u not in ok_pairs for u in used):
        return "WAIVED", EXIT_WAIVED
    if real or used:
        return "DONE_WITH_CONCERNS", EXIT_OK
    return "VERIFIED", EXIT_OK


# ----------------------------------------------------------------------------- waivers
def _tool_name(tool: str) -> str:
    name = Path(str(tool)).name
    return name if name.endswith((".py", ".sh", ".mjs")) else f"{name}.py"


def _flag_in_use(tool: str, flag: str, args: argparse.Namespace) -> bool:
    opt, _, value = flag.partition(" ")
    dest = opt.lstrip("-").replace("-", "_")
    if value:
        if not hasattr(args, dest):
            raise KeyError(f"{tool}: ledger flag {flag!r} has no argparse dest {dest!r}")
        return str(getattr(args, dest)) == value
    if hasattr(args, dest):
        return bool(getattr(args, dest))
    if opt.startswith("--no-"):
        pos = opt[5:].replace("-", "_")
        if hasattr(args, pos):
            return getattr(args, pos) is False
    raise KeyError(f"{tool}: ledger flag {flag!r} has no argparse dest {dest!r}")


def collect_waivers(tool: str, args: argparse.Namespace) -> list[dict]:
    """[{rule, flag, tool}] for every ledger waiver flag of `tool` that is in use in `args` (one entry per waived rule)."""
    name = _tool_name(tool)
    out: list[dict] = []
    for fl in _load_cached(LEDGER_PATH)["flags"]:
        if fl["tool"] == name and fl["kind"] == "waiver" and _flag_in_use(name, fl["flag"], args):
            out += [{"rule": r, "flag": fl["flag"], "tool": name} for r in fl["rules"]]
    return out


def load_approved_waivers(path: Path) -> list[dict]:
    """User-authored work/waivers.json. Missing file -> []. Every entry needs rule, flag, approved_by == "user", a
    YYYY-MM-DD date and the user's quote, and must name a ledger waiver flag that covers that rule; else InputError."""
    p = Path(path)
    if not p.exists():
        return []
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"{p}: not readable JSON: {exc}") from exc
    if not isinstance(doc, list):
        raise InputError(f"{p}: must be a JSON list of waiver entries")
    led = _load_cached(LEDGER_PATH)
    covers = {(r, fl["flag"]) for fl in led["flags"] if fl["kind"] == "waiver" for r in fl["rules"]}
    out: list[dict] = []
    for i, e in enumerate(doc):
        where = f"{p} entry {i}"
        if not isinstance(e, dict):
            raise InputError(f"{where}: not an object")
        missing = [k for k in ("rule", "flag", "approved_by", "date", "quote") if not str(e.get(k, "")).strip()]
        if missing:
            raise InputError(f"{where}: missing {missing}")
        if e["approved_by"] != "user":
            raise InputError(f"{where}: approved_by must be \"user\" (the agent never approves a waiver)")
        try:
            if not DATE_RE.match(str(e["date"])):
                raise ValueError(e["date"])
            _dt.date.fromisoformat(str(e["date"]))
        except ValueError as exc:
            raise InputError(f"{where}: date must be YYYY-MM-DD, got {e['date']!r}") from exc
        if (e["rule"], e["flag"]) not in covers:
            raise InputError(f"{where}: {e['flag']!r} is not a ledger waiver flag for rule {e['rule']!r}")
        out.append({k: e[k] for k in ("rule", "flag", "approved_by", "date", "quote")})
    return out


# ----------------------------------------------------------------------------- threshold inventory (breaches 5 / 6)
# Every module whose numeric UPPER_CASE constants can change a gate verdict. A constant here is either a ledger threshold
# (`thresholds[].mirror` = "path::NAME") or listed below with the reason it is not one; anything else fails `inventory_problems`.
GATE_THRESHOLD_MODULES = ("scripts/tools/master_gate.py", "scripts/tools/render_checks.py", "scripts/tools/occupancy.py",
                          "scripts/tools/motion_gate.py", "scripts/tools/delivery_checks.py", "scripts/tools/look_s_render.py")
NON_THRESHOLD_CONSTANTS: dict[str, str] = {
    "scripts/tools/master_gate.py::PROBE_TIMEOUT_S": "ffprobe timeout; exceeding it is an input error, not a rule outcome",
    "scripts/tools/master_gate.py::PUBLISH_TIMEOUT_S": "metadata-strip timeout; exceeding it refuses the publish",
    "scripts/tools/render_checks.py::DECODE_TIMEOUT_S": "ffmpeg decode timeout; exceeding it is a TimeoutError -> M8.internal_error",
    "scripts/tools/render_checks.py::MAX_FINDINGS_PER_RULE": "report cap per rule; the verdict is decided by the first finding",
    "scripts/tools/occupancy.py::GATE_VERSION": "sidecar format version, not a measurement limit",
    "scripts/tools/occupancy.py::LAYERS": "layer bit ids",
    "scripts/tools/motion_gate.py::SPACE_EM": "Be Vietnam Pro U+0020 advance, a font metric used to compute entrances",
    "scripts/tools/delivery_checks.py::MASTER_FPS": "mirror of master_gate.MASTER_FPS (test_master_gate pins the equality)",
    "scripts/tools/delivery_checks.py::TICKS_PER_SECOND": ".fcproj time base",
    "scripts/tools/delivery_checks.py::FFMPEG_TIMEOUT_S": "ffmpeg timeout",
    "scripts/tools/delivery_checks.py::PROBE_TIMEOUT_S": "ffprobe timeout",
    "scripts/tools/look_s_render.py::FFMPEG_TIMEOUT_S": "ffmpeg timeout",
    "scripts/tools/look_s_render.py::TOL_S": "float comparison epsilon",
    "scripts/tools/look_s_render.py::HOOK_GLINT": "hook glint effect parameters (a render effect, excluded from R5b by GLINT_EXCLUDE_WEIGHT)",
    "scripts/tools/look_s_render.py::HOOK_PUNCH": "hook zoom-punch schedule (a render effect; its outcome is measured by R4a)",
    "scripts/tools/look_s_render.py::BROLL_SEARCH_NODES": "backtracking budget of the B-roll planner",
}


def _is_number_tree(v: object) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return True
    if isinstance(v, (tuple, list, set, frozenset)):
        return bool(v) and all(_is_number_tree(x) for x in v)
    if isinstance(v, dict):
        return bool(v) and all(_is_number_tree(x) for x in v.values())
    return False


def _literal(node: ast.AST) -> tuple[bool, object]:
    """(True, value) when `node` is a plain literal, (False, None) for an expression (alias, call, Path join)."""
    try:
        return True, ast.literal_eval(node)
    except (ValueError, SyntaxError):
        return False, None


def numeric_constants(path: Path) -> dict[str, object]:
    """Module-level `UPPER_CASE = <number | tuple / list / dict of numbers>` of a Python file (AST, no import)."""
    out: dict[str, object] = {}
    for node in ast.parse(Path(path).read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                and re.match(r"^[A-Z][A-Z0-9_]*$", node.targets[0].id):
            is_literal, val = _literal(node.value)
            if is_literal and _is_number_tree(val):
                out[node.targets[0].id] = val
    return out


def inventory_problems(ledger: dict | None = None, root: Path | None = None, modules: tuple[str, ...] = GATE_THRESHOLD_MODULES,
                       non_thresholds: dict[str, str] | None = None) -> list[str]:
    """Breaches 5 / 6: every numeric constant of the gate modules is a ledger threshold or a documented non-threshold, every
    non-threshold entry and every ledger mirror still exists in code, and no constant is claimed twice."""
    led = ledger if ledger is not None else load()
    base = Path(root) if root is not None else SKILL_ROOT
    skip = NON_THRESHOLD_CONSTANTS if non_thresholds is None else non_thresholds
    mirrors = {t["mirror"] for r in led["rules"] for t in r.get("thresholds", [])}
    probs: list[str] = []
    seen: set[str] = set()
    for rel in modules:
        for name in numeric_constants(base / rel):
            key = f"{rel}::{name}"
            seen.add(key)
            if key in mirrors and key in skip:
                probs.append(f"{key}: is both a ledger threshold and listed in NON_THRESHOLD_CONSTANTS")
            elif key not in mirrors and key not in skip:
                probs.append(f"{key}: numeric gate constant that is neither a ledger threshold (rule.thresholds[].mirror) nor in "
                             "rules_ledger.NON_THRESHOLD_CONSTANTS (a loosened value would go unnoticed)")
    probs += [f"NON_THRESHOLD_CONSTANTS lists {k} but no such numeric constant exists" for k in skip if k not in seen]
    probs += [f"ledger mirror {m} points into the gate modules but is not a numeric constant there" for m in sorted(mirrors)
              if m.split("::")[0] in modules and m not in seen]
    return probs


# ----------------------------------------------------------------------------- mandatory controls (breach 4)
def mandatory_control_problems(ledger: dict, mandatory: dict[str, dict[str, list[str]]], root: Path | None = None) -> list[str]:
    """`mandatory` = {rule id: {"negative": [nodes], "positive": [nodes]}} (the frozen list lives in tests/test_rules_ledger.py).
    Every node must be listed on that rule in the ledger and its test function must exist, so deleting a control from the ledger
    or deleting its test function fails; the number of controls cannot shrink unnoticed."""
    base = Path(root) if root is not None else SKILL_ROOT
    rules = {r["id"]: r for r in ledger["rules"]}
    probs: list[str] = []
    for rid, kinds in mandatory.items():
        if rid not in rules:
            probs.append(f"{rid}: mandatory-control rule is not in the ledger")
            continue
        for kind, key in (("negative", "negative_controls"), ("positive", "positive_controls")):
            for node in kinds.get(kind, []):
                path, _, fn = node.partition("::")
                if node not in rules[rid][key]:
                    probs.append(f"{rid}: mandatory {kind} control {node} is not listed in the ledger")
                    continue
                f = base / path
                if not f.is_file() or not any(isinstance(n, ast.FunctionDef) and n.name == fn
                                              for n in ast.walk(ast.parse(f.read_text(encoding="utf-8")))):
                    probs.append(f"{rid}: mandatory {kind} control {node} has no test function")
    return probs


# ----------------------------------------------------------------------------- delivery chokepoint, derived (breach 11)
MASTER_PRODUCER_CALLS = ("compose_master_mp4_via_ffmpeg",)
MASTER_PRODUCER_NAMES = ("Master_v95_60fps.mp4",)
MASTER_PRODUCER_LIBRARIES = ("scripts/tools/fast_studio_compositor.py",)     # defines the composer; callers are the producers
MASTER_NAME_READERS = ("scripts/tools/rules_ledger.py", "scripts/tools/meta_checks.py", "scripts/tools/master_gate.py")  # name the file, never write it
MASTER_PRODUCER_SCRIPTS = ("scene_graph_compiler.py", "look_s_render.py")   # a shell wrapper that runs one of these is a producer
ENV_ACCESS = ("environ", "getenv")


def producer_files(root: Path | None = None) -> list[str]:
    """Scripts that can produce a master, derived from the code (not from the ledger): a Python file that calls the master composer
    or names Master_v95_60fps.mp4 (a file name given only to a docstring does not count), or a shell script that runs the Track A
    compiler / look_s_render. Repo-relative paths."""
    base = Path(root) if root is not None else SKILL_ROOT
    out: list[str] = []
    for p in sorted((base / "scripts").rglob("*")):
        rel = p.relative_to(base).as_posix()
        if p.suffix == ".sh":
            text = p.read_text(encoding="utf-8")
            if any(ln.strip() and not ln.lstrip().startswith("#") and name in ln for ln in text.splitlines()
                   for name in MASTER_PRODUCER_SCRIPTS):
                out.append(rel)
        elif p.suffix == ".py" and rel not in MASTER_PRODUCER_LIBRARIES:
            tree = ast.parse(p.read_text(encoding="utf-8"))
            doc_nodes = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef))
                         and n.body and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)}
            for n in ast.walk(tree):
                if isinstance(n, ast.Call):
                    f = n.func
                    nm = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
                    if nm in MASTER_PRODUCER_CALLS:
                        out.append(rel)
                        break
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc_nodes and rel not in MASTER_NAME_READERS \
                        and any(n.value.endswith(x) for x in MASTER_PRODUCER_NAMES):
                    out.append(rel)
                    break
    return out


def producer_problems(ledger: dict | None = None, root: Path | None = None) -> list[str]:
    """Every derived master producer is a ledger entrypoint (reaches master_gate) or a documented deferred one; an entrypoint may
    not be deferred; the gate call inside an entrypoint is not behind an environment switch (see gate_call_guard_problems)."""
    led = ledger if ledger is not None else load()
    base = Path(root) if root is not None else SKILL_ROOT
    entry = set(led["entrypoints"])
    deferred = {d["path"] for d in led.get("entrypoints_deferred", [])}
    probs = [f"{p}: produces a master but is neither a ledger entrypoint nor in entrypoints_deferred (M4: it would bypass master_gate)"
             for p in producer_files(base) if p not in entry and p not in deferred]
    probs += [f"{p}: listed as entrypoint and as deferred" for p in sorted(entry & deferred)]
    probs += [f"{p}: ledger entrypoint does not exist" for p in sorted(entry) if not (base / p).is_file()]
    return probs


def _is_gate_call(n: ast.AST) -> bool:
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "run" \
        and isinstance(n.func.value, ast.Name) and n.func.value.id == "master_gate"


def gate_call_guard_problems(root: Path | None = None, rel: str = "scripts/tools/look_s_render.py") -> list[str]:
    """Breach 11: `master_gate.run(...)` in the master renderer must run unconditionally on master gear: no enclosing if / while /
    try / conditional expression may read the environment (os.environ / os.getenv), and the call must exist."""
    base = Path(root) if root is not None else SKILL_ROOT
    tree = ast.parse((base / rel).read_text(encoding="utf-8"))
    parent: dict[int, ast.AST] = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parent[id(c)] = n
    calls = [n for n in ast.walk(tree) if _is_gate_call(n)]
    if not calls:
        return [f"{rel}: no master_gate.run(...) call (a master is never published without the gate)"]
    probs: list[str] = []
    for call in calls:
        n = parent.get(id(call))
        while n is not None:
            test = getattr(n, "test", None) if isinstance(n, (ast.If, ast.While, ast.IfExp)) else None
            if test is not None and any((isinstance(x, ast.Attribute) and x.attr in ENV_ACCESS) or
                                        (isinstance(x, ast.Name) and x.id in ENV_ACCESS) for x in ast.walk(test)):
                probs.append(f"{rel}:{call.lineno}: master_gate.run is behind an environment switch (line {n.lineno})")
            n = parent.get(id(n))
    return probs


def _bound_names(n: ast.AST) -> list[str]:
    """Names a statement / expression binds (assignment targets, for / with / except / walrus / comprehension targets)."""
    targets: list[ast.AST] = []
    if isinstance(n, ast.Assign):
        targets = list(n.targets)
    elif isinstance(n, (ast.AugAssign, ast.AnnAssign, ast.For, ast.AsyncFor, ast.NamedExpr, ast.comprehension)):
        targets = [n.target]
    elif isinstance(n, (ast.With, ast.AsyncWith)):
        targets = [i.optional_vars for i in n.items if i.optional_vars is not None]
    elif isinstance(n, ast.ExceptHandler) and n.name:
        return [n.name]
    return [x.id for t in targets for x in ast.walk(t) if isinstance(x, ast.Name)]


def gate_exit_flow_problems(root: Path | None = None, rel: str = "scripts/tools/look_s_render.py") -> list[str]:
    """Breach 22: look_s_render returns master_gate's exit code unchanged. `gate_exit` is bound only by
    `gate_doc, gate_exit = master_gate.run(...)`; the only write of the "gate_exit" key is `out["gate_exit"] = gate_exit`; main()
    binds `code = int(doc.get("gate_exit", EXIT_OK))` once outside its except handlers, returns `code`, and `__main__` is
    `raise SystemExit(main())`. Any rewrite (`gate_exit = 0 if gate_exit == 1 else gate_exit`, `out["gate_exit"] = 0`, ...) fails."""
    base = Path(root) if root is not None else SKILL_ROOT
    tree = ast.parse((base / rel).read_text(encoding="utf-8"))
    probs: list[str] = []
    runs = [n for n in ast.walk(tree) if isinstance(n, ast.Assign) and _is_gate_call(n.value)]
    if len(runs) != 1 or ast.unparse(runs[0].targets[0]) not in ("(gate_doc, gate_exit)", "gate_doc, gate_exit"):
        probs.append(f"{rel}: expected exactly one `gate_doc, gate_exit = master_gate.run(...)` (found {len(runs)})")
    for n in ast.walk(tree):
        if "gate_exit" in _bound_names(n) and not (runs and n is runs[0]):
            probs.append(f"{rel}:{n.lineno}: `{ast.unparse(n)[:80]}` rebinds gate_exit after master_gate.run (the exit code must "
                         "reach sys.exit unchanged)")
        keyed = [t for t in (n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, (ast.AugAssign, ast.AnnAssign))
                             else []) if isinstance(t, ast.Subscript) and ast.unparse(t.slice) in ("'gate_exit'", '"gate_exit"')]
        if keyed and not (isinstance(n, ast.Assign) and isinstance(n.value, ast.Name) and n.value.id == "gate_exit"):
            probs.append(f"{rel}:{n.lineno}: `{ast.unparse(n)[:80]}` writes a gate exit that is not master_gate.run's")
        if isinstance(n, ast.Call) and any(k.arg == "gate_exit" for k in n.keywords):
            probs.append(f"{rel}:{n.lineno}: `{ast.unparse(n)[:80]}` writes gate_exit through a keyword")
        if isinstance(n, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "gate_exit" for k in n.keys):
            probs.append(f"{rel}:{n.lineno}: a dict literal writes the gate_exit key")
    if not any(isinstance(n, ast.Assign) and any(ast.unparse(t) in ("out['gate_exit']", 'out["gate_exit"]') for t in n.targets)
               and isinstance(n.value, ast.Name) and n.value.id == "gate_exit" for n in ast.walk(tree)):
        probs.append(f"{rel}: no `out[\"gate_exit\"] = gate_exit` (the gate's exit code never reaches main)")
    main = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main"), None)
    if main is None:
        return probs + [f"{rel}: no main()"]
    handlers = {id(x) for h in ast.walk(main) if isinstance(h, ast.ExceptHandler) for x in ast.walk(h)}
    code_binds = [n for n in ast.walk(main) if "code" in _bound_names(n) and id(n) not in handlers]
    if len(code_binds) != 1 or ast.unparse(code_binds[0].value if isinstance(code_binds[0], ast.Assign) else code_binds[0]) \
            not in ("int(doc.get('gate_exit', EXIT_OK))",):
        probs.append(f"{rel}: main() must bind `code = int(doc.get(\"gate_exit\", EXIT_OK))` once outside its except handlers "
                     f"(found {[ast.unparse(n)[:60] for n in code_binds]})")
    rets = [n for n in ast.walk(main) if isinstance(n, ast.Return)]
    if not rets or any(ast.unparse(r.value) != "code" for r in rets if r.value is not None) or any(r.value is None for r in rets):
        probs.append(f"{rel}: main() must `return code` on every path")
    if not any(isinstance(n, ast.Raise) and n.exc is not None and ast.unparse(n.exc) == "SystemExit(main())" for n in ast.walk(tree)):
        probs.append(f"{rel}: `raise SystemExit(main())` is missing (the exit code must reach the shell)")
    return probs


# ----------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate / list the pro-filmcraft-director rules ledger.")
    ap.add_argument("--ledger", type=Path, default=None, help="ledger path (default presets/rules_ledger.json)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="validate the ledger and print its sha256")
    g.add_argument("--ids", action="store_true", help="print every rule id")
    args = ap.parse_args(argv)
    try:
        doc = load(args.ledger)
    except InputError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return EXIT_INPUT
    if args.ids:
        print("\n".join(r["id"] for r in doc["rules"]))
        return EXIT_OK
    print(f"[PASS] {doc['_path']}: {len(doc['rules'])} rules, {len(doc['flags'])} flags, sha256 {doc['_sha256']}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
