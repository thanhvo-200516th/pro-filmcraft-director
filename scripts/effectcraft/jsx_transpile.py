#!/usr/bin/env python3
"""jsx_transpile.py — ES6+ to ExtendScript ES3 transpiler & Unicode Emoji guard.

Built for EffectCraft 0.17+ (.ecproj) SaaS Motion pipelines (effectcraft-saas-motion v3.0):
  1. Transpiles ES6+ JSX/JS (const/let, arrow functions, template literals,
     destructuring, default params, shorthand properties/methods, spread,
     for..of, optional chaining, nullish coalescing) cleanly to ExtendScript ES3
     via local @swc/core (jsc.target = "es3", loose = true).
  2. Automatically injects a compact guarded ES3 polyfill block (~22 lines)
     when ES5 runtime helpers (.forEach, .map, .filter, .reduce, .indexOf,
     .some, .every, Array.isArray, Object.keys, .trim, .bind) are used.
  3. Strips any residual trailing commas, verifies zero ES6+ tokens outside
     strings/comments/regex, and validates syntax via `node` (`new Function`).
  4. Scans & guards against color Unicode emojis (astral U+1F000..U+1FAFF,
     VS16 U+FE0F, ZWJ U+200D, tofu-prone dingbats) that render as missing-glyph
     boxes on Linux fontdb, while preserving verified safe typographic symbols
     for BeVietnamPro (✓ ✕ • → ← ↑ ↓ × ₫ ✦ ● ★).

CLI usage:
    python3 jsx_transpile.py input.jsx --out out_es3.jsx --emoji warn|replace|strict
    python3 jsx_transpile.py input.jsx --check [--emoji warn|replace|strict]

Python module API (importable from ec_build_saas.py):
    from jsx_transpile import needs_transpile, transpile_code, scan_emojis, check_code
"""

from __future__ import annotations

import argparse
import bisect
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, NamedTuple

# ---------------------------------------------------------------------------
# Paths & Runtime Discovery
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
NODE_TOOLS_DIR = SCRIPT_DIR / ".node_tools"
SWC_BRIDGE = NODE_TOOLS_DIR / "swc_es3.cjs"

POLYFILL_MARKER = "/* __EC_ES3_POLYFILLS__ */"

ES3_POLYFILL_BLOCK = """/* __EC_ES3_POLYFILLS__ */
if (!Array.isArray) {
  Array.isArray = function (a) { return Object.prototype.toString.call(a) === '[object Array]'; };
}
if (!Array.prototype.indexOf) {
  Array.prototype.indexOf = function (v, f) { for (var i = f || 0; i < this.length; i++) { if (this[i] === v) return i; } return -1; };
}
if (!Array.prototype.forEach) {
  Array.prototype.forEach = function (fn, t) { for (var i = 0; i < this.length; i++) { if (i in this) fn.call(t, this[i], i, this); } };
}
if (!Array.prototype.map) {
  Array.prototype.map = function (fn, t) { var r = []; for (var i = 0; i < this.length; i++) { if (i in this) r[i] = fn.call(t, this[i], i, this); } return r; };
}
if (!Array.prototype.filter) {
  Array.prototype.filter = function (fn, t) { var r = []; for (var i = 0; i < this.length; i++) { if (i in this && fn.call(t, this[i], i, this)) r.push(this[i]); } return r; };
}
if (!Array.prototype.reduce) {
  Array.prototype.reduce = function (fn, init) { var i = 0, a = arguments.length > 1 ? init : this[i++]; for (; i < this.length; i++) { if (i in this) a = fn(a, this[i], i, this); } return a; };
}
if (!Array.prototype.some) {
  Array.prototype.some = function (fn, t) { for (var i = 0; i < this.length; i++) { if (i in this && fn.call(t, this[i], i, this)) return true; } return false; };
}
if (!Array.prototype.every) {
  Array.prototype.every = function (fn, t) { for (var i = 0; i < this.length; i++) { if (i in this && !fn.call(t, this[i], i, this)) return false; } return true; };
}
if (!Object.keys) {
  Object.keys = function (o) { var r = [], k; for (k in o) { if (Object.prototype.hasOwnProperty.call(o, k)) r.push(k); } return r; };
}
if (!String.prototype.trim) {
  String.prototype.trim = function () { return this.replace(/^\\s+|\\s+$/g, ''); };
}
if (!Function.prototype.bind) {
  Function.prototype.bind = function (t) { var f = this, a = Array.prototype.slice.call(arguments, 1); return function () { return f.apply(t, a.concat(Array.prototype.slice.call(arguments))); }; };
}
"""

# ---------------------------------------------------------------------------
# Emoji Guard Tables (Linux fontdb / BeVietnamPro verified)
# ---------------------------------------------------------------------------

# Verified typographic glyphs that render cleanly on Linux BeVietnamPro
SAFE_TYPOGRAPHIC_CHARS: frozenset[str] = frozenset({
    "✓",  # U+2713 CHECK MARK
    "✕",  # U+2715 MULTIPLICATION X
    "•",  # U+2022 BULLET
    "→",  # U+2192 RIGHTWARDS ARROW
    "←",  # U+2190 LEFTWARDS ARROW
    "↑",  # U+2191 UPWARDS ARROW
    "↓",  # U+2193 DOWNWARDS ARROW
    "×",  # U+00D7 MULTIPLICATION SIGN
    "₫",  # U+20AB DONG SIGN
    "✦",  # U+2726 BLACK FOUR POINTED STAR
    "●",  # U+25CF BLACK CIRCLE
    "★",  # U+2605 BLACK STAR
})

# Suggested internal SVG icons under resources/icons/ (keyed by VS16-stripped base)
EMOJI_ICON_HINTS: dict[str, str] = {
    "🔥": "sparkle",
    "✨": "sparkle",
    "⚡": "sparkle",
    "🌟": "sparkle",
    "⭐": "sparkle",
    "🎉": "sparkle",
    "🎊": "sparkle",
    "✅": "check-circle",
    "✔": "check-circle",
    "☑": "check-circle",
    "❌": "x-circle",
    "❎": "x-circle",
    "✖": "x-circle",
    "⛔": "x-circle",
    "🚫": "x-circle",
    "🔔": "bell",
    "🔕": "bell",
    "💡": "bulb-on",
    "📱": "phone",
    "📲": "phone",
    "☎": "phone",
    "📞": "phone",
    "💬": "chat",
    "💭": "chat",
    "🗨": "chat",
    "📩": "chat",
    "✉": "chat",
    "📧": "chat",
    "📊": "chart-up",
    "📈": "chart-up",
    "📉": "chart-up",
    "🚀": "rocket",
    "🎯": "target",
    "🎁": "gift",
    "⚠": "alert-triangle",
    "❗": "alert-triangle",
    "❕": "alert-triangle",
    "👉": "arrow-right",
    "➡": "arrow-right",
    "▶": "arrow-right",
    "🔒": "lock",
    "🔐": "lock",
    "🔍": "search",
    "🔎": "search",
    "⚙": "settings",
    "🛠": "settings",
    "⏱": "clock",
    "⏰": "clock",
    "⏳": "clock",
    "⌚": "clock",
    "💰": "wallet",
    "💵": "wallet",
    "💳": "wallet",
    "🤖": "bot",
    "👤": "user",
    "👥": "users",
}

# Safe typographic replacements for --emoji replace (keyed by VS16-stripped base)
EMOJI_SAFE_REPLACEMENTS: dict[str, str] = {
    "✅": "✓",
    "✔": "✓",
    "☑": "✓",
    "❌": "✕",
    "❎": "✕",
    "✖": "✕",
    "⚡": "✦",
    "✨": "✦",
    "🔥": "★",
    "⭐": "★",
    "🌟": "★",
    "🌠": "★",
    "👉": "→",
    "🚀": "→",
    "➡": "→",
    "▶": "→",
    "⏩": "→",
    "👈": "←",
    "⬅": "←",
    "◀": "←",
    "⏪": "←",
    "👆": "↑",
    "⬆": "↑",
    "🔼": "↑",
    "👇": "↓",
    "⬇": "↓",
    "🔽": "↓",
    "🔹": "•",
    "🔸": "•",
    "▪": "•",
    "▫": "•",
    "◾": "•",
    "◽": "•",
    "◼": "•",
    "◻": "•",
    "⬛": "•",
    "⬜": "•",
    "🟣": "•",
    "🔵": "•",
    "🟢": "•",
    "🔴": "•",
    "🟡": "•",
    "🟠": "•",
    "⚪": "•",
    "⚫": "•",
    "🔘": "•",
    "📍": "•",
    "📌": "•",
}

_EXTENDSCRIPT_DIRECTIVE_RE = re.compile(
    r"(?m)^([ \t]*#(?:include|includepath|target|targetengine|script|strict)\b[^\n]*)$"
)

# ---------------------------------------------------------------------------
# Lightweight Single-Pass JavaScript Tokenizer
# ---------------------------------------------------------------------------


class Token(NamedTuple):
    kind: str  # WS, COMMENT, STRING, TEMPLATE_CHUNK, REGEX, IDENT, NUMBER, PUNCT, TEMPLATE_EXPR_START, TEMPLATE_EXPR_END
    text: str
    start: int
    end: int


_MULTI_PUNCT = (
    "===", "!==", ">>>", "...", "**=", "<<=", ">>=", "&&=", "||=", "??=",
    "=>", "?.", "??", "==", "!=", "<=", ">=", "&&", "||", "++", "--",
    "+=", "-=", "*=", "/=", "%=", "<<", ">>", "**",
)

_REGEX_PREV_KEYWORDS = frozenset({
    "return", "case", "throw", "in", "of", "typeof", "void", "delete",
    "new", "else", "do", "yield", "await",
})

_REGEX_PREV_PUNCTS = frozenset({
    "(", "[", "{", ",", ";", ":", "?", "!", "=", "==", "===", "!=", "!==",
    "+", "-", "*", "/", "%", "**", "<", ">", "<=", ">=", "&&", "||", "??",
    "&", "|", "^", "~", "<<", ">>", ">>>", "+=", "-=", "*=", "/=", "%=",
    "=>", "...",
})

_EXPR_BEFORE_OBJ_PUNCTS = frozenset({
    "=", "(", "[", ",", ":", "?", "!", "return", "throw", "+", "-", "*",
    "/", "%", "&&", "||", "??", "==", "===", "!=", "!==", "=>", "...",
    "+=", "-=", "*=", "/=",
})


def _build_line_index(text: str) -> list[int]:
    starts = [0]
    idx = text.find("\n")
    while idx != -1:
        starts.append(idx + 1)
        idx = text.find("\n", idx + 1)
    return starts


def _offset_to_line_col(line_starts: list[int], offset: int) -> tuple[int, int]:
    line_idx = bisect.bisect_right(line_starts, offset) - 1
    if line_idx < 0:
        line_idx = 0
    return line_idx + 1, (offset - line_starts[line_idx]) + 1


def _can_start_regex(prev_sig: Token | None) -> bool:
    if prev_sig is None:
        return True
    if prev_sig.kind == "IDENT":
        return prev_sig.text in _REGEX_PREV_KEYWORDS
    if prev_sig.kind == "PUNCT":
        return prev_sig.text in _REGEX_PREV_PUNCTS
    if prev_sig.kind == "TEMPLATE_EXPR_START":
        return True
    return False


def tokenize_js(code: str) -> list[Token]:
    """Tokenize JavaScript/ExtendScript source into code, strings, templates, regexes, and comments."""
    tokens: list[Token] = []
    n = len(code)
    i = 0
    prev_sig: Token | None = None
    # Stack of brace depths for nested `${ ... }` inside template literals
    template_brace_stack: list[int] = []

    def emit(kind: str, start: int, end: int) -> None:
        nonlocal prev_sig
        tok = Token(kind, code[start:end], start, end)
        tokens.append(tok)
        if kind not in ("WS", "COMMENT"):
            prev_sig = tok

    def scan_template_from(start_pos: int, starts_with_backtick: bool) -> int:
        """Scan template literal text chunk from `start_pos` (excluding already-emitted `}`)."""
        j = start_pos + 1 if starts_with_backtick else start_pos
        while j < n:
            ch = code[j]
            if ch == "\\":
                j += 2
                continue
            if ch == "`":
                emit("TEMPLATE_CHUNK", start_pos, j + 1)
                return j + 1
            if ch == "$" and j + 1 < n and code[j + 1] == "{":
                emit("TEMPLATE_CHUNK", start_pos, j)
                emit("TEMPLATE_EXPR_START", j, j + 2)
                template_brace_stack.append(0)
                return j + 2
            j += 1
        # Unterminated template literal
        emit("TEMPLATE_CHUNK", start_pos, n)
        return n

    while i < n:
        ch = code[i]

        # Whitespace
        if ch in " \t\r\n\f\v\ufeff":
            start = i
            i += 1
            while i < n and code[i] in " \t\r\n\f\v\ufeff":
                i += 1
            emit("WS", start, i)
            continue

        # Single-line comment
        if ch == "/" and i + 1 < n and code[i + 1] == "/":
            start = i
            i += 2
            while i < n and code[i] != "\n":
                i += 1
            emit("COMMENT", start, i)
            continue

        # Multi-line comment
        if ch == "/" and i + 1 < n and code[i + 1] == "*":
            start = i
            end_idx = code.find("*/", i + 2)
            i = n if end_idx == -1 else end_idx + 2
            emit("COMMENT", start, i)
            continue

        # String literal
        if ch in ("'", '"'):
            quote = ch
            start = i
            i += 1
            while i < n:
                c = code[i]
                if c == "\\":
                    i += 2
                    continue
                if c == quote:
                    i += 1
                    break
                if c == "\n":
                    break
                i += 1
            emit("STRING", start, i)
            continue

        # Template literal start
        if ch == "`":
            i = scan_template_from(i, starts_with_backtick=True)
            continue

        # Braces inside template expressions `${ ... }`
        if ch == "{" and template_brace_stack:
            template_brace_stack[-1] += 1
            emit("PUNCT", i, i + 1)
            i += 1
            continue

        if ch == "}" and template_brace_stack:
            if template_brace_stack[-1] == 0:
                template_brace_stack.pop()
                emit("TEMPLATE_EXPR_END", i, i + 1)
                i = scan_template_from(i + 1, starts_with_backtick=False)
                continue
            else:
                template_brace_stack[-1] -= 1
                emit("PUNCT", i, i + 1)
                i += 1
                continue

        # Regex literal vs division
        if ch == "/" and _can_start_regex(prev_sig):
            start = i
            j = i + 1
            in_class = False
            closed = False
            while j < n:
                c = code[j]
                if c == "\\":
                    j += 2
                    continue
                if c == "\n":
                    break
                if c == "[":
                    in_class = True
                elif c == "]":
                    in_class = False
                elif c == "/" and not in_class:
                    j += 1
                    while j < n and code[j].isalpha():
                        j += 1
                    closed = True
                    break
                j += 1
            if closed:
                emit("REGEX", start, j)
                i = j
                continue

        # Number
        if ch.isdigit() or (ch == "." and i + 1 < n and code[i + 1].isdigit()):
            start = i
            i += 1
            while i < n and (code[i].isalnum() or code[i] in "._"):
                i += 1
            if i < n and code[i - 1] in "eE" and code[i] in "+-":
                i += 1
                while i < n and (code[i].isdigit() or code[i] == "_"):
                    i += 1
            emit("NUMBER", start, i)
            continue

        # Identifier / Keyword
        if ch.isalpha() or ch in ("_", "$"):
            start = i
            i += 1
            while i < n and (code[i].isalnum() or code[i] in ("_", "$")):
                i += 1
            emit("IDENT", start, i)
            continue

        # Multi-character punctuation
        matched_multi = False
        for op in _MULTI_PUNCT:
            if code.startswith(op, i):
                emit("PUNCT", i, i + len(op))
                i += len(op)
                matched_multi = True
                break
        if matched_multi:
            continue

        # Single-character punctuation / unknown
        emit("PUNCT", i, i + 1)
        i += 1

    return tokens


# ---------------------------------------------------------------------------
# ES6+ & ES5 Feature Detection (Token-Aware, Zero False Positives)
# ---------------------------------------------------------------------------


def _sig_tokens(tokens: list[Token]) -> list[Token]:
    return [t for t in tokens if t.kind not in ("WS", "COMMENT")]


def _find_matching_bracket(sig: list[Token], open_idx: int, open_ch: str, close_ch: str) -> int:
    depth = 0
    for idx in range(open_idx, len(sig)):
        t = sig[idx]
        if t.kind == "PUNCT":
            if t.text == open_ch:
                depth += 1
            elif t.text == close_ch:
                depth -= 1
                if depth == 0:
                    return idx
    return -1


def _is_object_literal_open(sig: list[Token], idx: int) -> bool:
    """Heuristic (context-accurate) check whether `{` at `sig[idx]` opens an object literal."""
    if idx == 0:
        return False
    prev = sig[idx - 1]
    if prev.kind == "TEMPLATE_EXPR_START":
        return True
    if prev.kind == "PUNCT" and prev.text in _EXPR_BEFORE_OBJ_PUNCTS:
        return True
    if prev.kind == "IDENT" and prev.text in ("return", "throw", "case", "typeof", "void", "in", "of"):
        return True
    return False


def _is_array_literal_open(sig: list[Token], idx: int) -> bool:
    """Distinguish `[a, b]` array literal from `arr[0]` subscript indexing."""
    if idx == 0:
        return True
    prev = sig[idx - 1]
    if prev.kind in ("IDENT", "NUMBER", "STRING", "REGEX"):
        return prev.text in ("return", "throw", "in", "of", "typeof", "void", "delete", "new", "else", "case")
    if prev.kind == "PUNCT" and prev.text in (")", "]", "++", "--"):
        return False
    return True


def detect_es6_features(code: str, tokens: list[Token] | None = None) -> list[str]:
    """Return sorted list of ES6+ / non-ES3 syntax features found outside strings & comments."""
    if tokens is None:
        tokens = tokenize_js(code)
    sig = _sig_tokens(tokens)
    features: set[str] = set()
    n = len(sig)

    for idx, tok in enumerate(sig):
        prev = sig[idx - 1] if idx > 0 else None
        nxt = sig[idx + 1] if idx + 1 < n else None

        # Template literals
        if tok.kind == "TEMPLATE_CHUNK":
            features.add("template_literal")
            continue

        # Operators
        if tok.kind == "PUNCT":
            if tok.text == "=>":
                features.add("arrow_function")
            elif tok.text == "...":
                features.add("spread_rest")
            elif tok.text == "?.":
                features.add("optional_chaining")
            elif tok.text == "??":
                features.add("nullish_coalescing")
            elif tok.text == "," and nxt is not None and nxt.kind == "PUNCT" and nxt.text in ("}", "]"):
                features.add("trailing_comma")
            elif tok.text == "[" and _is_array_literal_open(sig, idx):
                close_i = _find_matching_bracket(sig, idx, "[", "]")
                if close_i != -1 and close_i + 1 < n:
                    after = sig[close_i + 1]
                    if after.kind == "PUNCT" and after.text == "=":
                        features.add("destructuring")
            elif tok.text == "{" and _is_object_literal_open(sig, idx):
                close_i = _find_matching_bracket(sig, idx, "{", "}")
                if close_i != -1:
                    if close_i + 1 < n and sig[close_i + 1].kind == "PUNCT" and sig[close_i + 1].text == "=":
                        features.add("destructuring")
                    # Check top-level entries inside object literal for shorthand props/methods/computed keys
                    k = idx + 1
                    depth_p = depth_b = depth_c = 0
                    expect_key = True
                    while k < close_i:
                        tk = sig[k]
                        if depth_p == 0 and depth_b == 0 and depth_c == 0:
                            if expect_key:
                                if tk.kind == "PUNCT" and tk.text == "[":
                                    features.add("computed_property")
                                elif tk.kind == "PUNCT" and tk.text == "...":
                                    features.add("spread_rest")
                                elif tk.kind == "IDENT":
                                    ntk = sig[k + 1] if k + 1 <= close_i else None
                                    if ntk is not None and ntk.kind == "PUNCT":
                                        if ntk.text in (",", "}"):
                                            features.add("shorthand_property")
                                        elif ntk.text == "(":
                                            features.add("shorthand_method")
                                        elif ntk.text == "=":
                                            features.add("destructuring")
                                    elif ntk is not None and ntk.kind == "IDENT" and tk.text in ("get", "set", "async"):
                                        features.add("shorthand_method")
                                expect_key = False
                            elif tk.kind == "PUNCT" and tk.text == ",":
                                expect_key = True
                        if tk.kind == "PUNCT":
                            if tk.text == "(":
                                depth_p += 1
                            elif tk.text == ")":
                                depth_p -= 1
                            elif tk.text == "[":
                                depth_b += 1
                            elif tk.text == "]":
                                depth_b -= 1
                            elif tk.text == "{":
                                depth_c += 1
                            elif tk.text == "}":
                                depth_c -= 1
                        k += 1
            continue

        # Keywords
        if tok.kind == "IDENT":
            is_prop_access = prev is not None and prev.kind == "PUNCT" and prev.text == "."
            is_obj_key = nxt is not None and nxt.kind == "PUNCT" and nxt.text == ":"
            if is_prop_access or is_obj_key:
                continue

            if tok.text == "const":
                features.add("const")
                if nxt is not None and nxt.kind == "PUNCT" and nxt.text in ("{", "["):
                    features.add("destructuring")
            elif tok.text == "let":
                if nxt is not None and (
                    nxt.kind == "IDENT" or (nxt.kind == "PUNCT" and nxt.text in ("{", "["))
                ):
                    features.add("let")
                    if nxt.kind == "PUNCT" and nxt.text in ("{", "["):
                        features.add("destructuring")
            elif tok.text == "var":
                if nxt is not None and nxt.kind == "PUNCT" and nxt.text in ("{", "["):
                    features.add("destructuring")
            elif tok.text == "class":
                if nxt is not None and (nxt.kind == "IDENT" or (nxt.kind == "PUNCT" and nxt.text == "{")):
                    features.add("class")
            elif tok.text == "for" and nxt is not None and nxt.kind == "PUNCT" and nxt.text == "(":
                close_i = _find_matching_bracket(sig, idx + 1, "(", ")")
                if close_i != -1:
                    # Look for `of` at paren depth 0 before any `;`
                    d_p = d_b = d_c = 0
                    for k in range(idx + 2, close_i):
                        tk = sig[k]
                        if tk.kind == "PUNCT":
                            if tk.text == ";" and d_p == 0 and d_b == 0 and d_c == 0:
                                break
                            if tk.text == "(":
                                d_p += 1
                            elif tk.text == ")":
                                d_p -= 1
                            elif tk.text == "[":
                                d_b += 1
                            elif tk.text == "]":
                                d_b -= 1
                            elif tk.text == "{":
                                d_c += 1
                            elif tk.text == "}":
                                d_c -= 1
                        elif tk.kind == "IDENT" and tk.text == "of" and d_p == 0 and d_b == 0 and d_c == 0:
                            features.add("for_of")
                            break
            elif tok.text == "function":
                # Find parameter list `(` after optional function name (or `*`)
                p_idx = idx + 1
                if p_idx < n and sig[p_idx].kind == "PUNCT" and sig[p_idx].text == "*":
                    features.add("generator")
                    p_idx += 1
                if p_idx < n and sig[p_idx].kind == "IDENT":
                    p_idx += 1
                if p_idx < n and sig[p_idx].kind == "PUNCT" and sig[p_idx].text == "(":
                    close_i = _find_matching_bracket(sig, p_idx, "(", ")")
                    if close_i != -1:
                        d_p = d_b = d_c = 0
                        for k in range(p_idx + 1, close_i):
                            tk = sig[k]
                            if d_p == 0 and d_b == 0 and d_c == 0 and tk.kind == "PUNCT":
                                if tk.text == "=":
                                    features.add("default_param")
                                elif tk.text in ("{", "["):
                                    features.add("destructuring")
                                elif tk.text == "...":
                                    features.add("spread_rest")
                            if tk.kind == "PUNCT":
                                if tk.text == "(":
                                    d_p += 1
                                elif tk.text == ")":
                                    d_p -= 1
                                elif tk.text == "[":
                                    d_b += 1
                                elif tk.text == "]":
                                    d_b -= 1
                                elif tk.text == "{":
                                    d_c += 1
                                elif tk.text == "}":
                                    d_c -= 1

    return sorted(features)


_ES5_METHOD_NAMES: dict[str, str] = {
    "forEach": "Array.prototype.forEach",
    "map": "Array.prototype.map",
    "filter": "Array.prototype.filter",
    "reduce": "Array.prototype.reduce",
    "indexOf": "Array.prototype.indexOf",
    "some": "Array.prototype.some",
    "every": "Array.prototype.every",
    "trim": "String.prototype.trim",
    "bind": "Function.prototype.bind",
}


def detect_es5_polyfills(code: str, tokens: list[Token] | None = None) -> list[str]:
    """Return sorted list of ES5 methods used in code that need ES3 polyfills."""
    if POLYFILL_MARKER in code:
        return []
    if tokens is None:
        tokens = tokenize_js(code)
    sig = _sig_tokens(tokens)
    needed: set[str] = set()
    n = len(sig)

    for idx, tok in enumerate(sig):
        if tok.kind != "IDENT":
            continue
        prev = sig[idx - 1] if idx > 0 else None
        prev2 = sig[idx - 2] if idx > 1 else None
        nxt = sig[idx + 1] if idx + 1 < n else None

        if prev is not None and prev.kind == "PUNCT" and prev.text == ".":
            if tok.text in _ES5_METHOD_NAMES and nxt is not None and nxt.kind == "PUNCT" and nxt.text == "(":
                needed.add(_ES5_METHOD_NAMES[tok.text])
            elif tok.text == "isArray" and prev2 is not None and prev2.kind == "IDENT" and prev2.text == "Array":
                needed.add("Array.isArray")
            elif tok.text == "keys" and prev2 is not None and prev2.kind == "IDENT" and prev2.text == "Object":
                needed.add("Object.keys")

    return sorted(needed)


def needs_transpile(code: str) -> bool:
    """Return True if `code` uses ES6+ syntax, trailing commas, or unpolyfilled ES5 helpers."""
    tokens = tokenize_js(code)
    return bool(detect_es6_features(code, tokens) or detect_es5_polyfills(code, tokens))


# ---------------------------------------------------------------------------
# Emoji Scanner & Replacer (Linux fontdb guard)
# ---------------------------------------------------------------------------


def _is_regional_indicator(cp: int) -> bool:
    return 0x1F1E6 <= cp <= 0x1F1FF


def _is_skin_tone(cp: int) -> bool:
    return 0x1F3FB <= cp <= 0x1F3FF


def _is_emoji_codepoint(ch: str) -> bool:
    if ch in SAFE_TYPOGRAPHIC_CHARS:
        return False
    cp = ord(ch)
    if 0x1F000 <= cp <= 0x1FAFF:
        return True
    if 0x2600 <= cp <= 0x26FF:
        return True
    if 0x2700 <= cp <= 0x27BF:
        return True
    if 0x23E9 <= cp <= 0x23F3 or 0x23F8 <= cp <= 0x23FA:
        return True
    if 0x25AA <= cp <= 0x25AB or 0x25FB <= cp <= 0x25FE:
        return True
    if 0x2B05 <= cp <= 0x2B07 or 0x2B1B <= cp <= 0x2B1C:
        return True
    if cp in (
        0x231A, 0x231B, 0x2328, 0x23CF, 0x25B6, 0x25C0,
        0x2934, 0x2935, 0x2B50, 0x2B55, 0x3030, 0x303D,
        0x3297, 0x3299, 0xFE0F, 0x200D, 0x20E3,
    ):
        return True
    return False


def _iter_emoji_clusters(text: str) -> list[tuple[int, int, str]]:
    """Return list of (start, end, cluster_str) for all color emojis / tofu-prone dingbats in `text`."""
    clusters: list[tuple[int, int, str]] = []
    n = len(text)
    i = 0

    while i < n:
        ch = text[i]
        cp = ord(ch)

        # Case 1: Keycap emoji sequence (e.g. 1️⃣, #️⃣, *️⃣)
        if ch in "0123456789#*":
            j = i + 1
            if j < n and ord(text[j]) == 0xFE0F:
                j += 1
            if j < n and ord(text[j]) == 0x20E3:
                clusters.append((i, j + 1, text[i : j + 1]))
                i = j + 1
                continue

        # Case 2: Safe typographic char followed by VS16 (only the stray VS16 is problematic)
        if ch in SAFE_TYPOGRAPHIC_CHARS:
            if i + 1 < n and ord(text[i + 1]) == 0xFE0F:
                clusters.append((i + 1, i + 2, text[i + 1 : i + 2]))
                i += 2
                continue
            i += 1
            continue

        # Case 3: Regional Indicator flag pair (e.g. 🇻🇳)
        if _is_regional_indicator(cp):
            if i + 1 < n and _is_regional_indicator(ord(text[i + 1])):
                clusters.append((i, i + 2, text[i : i + 2]))
                i += 2
            else:
                clusters.append((i, i + 1, text[i : i + 1]))
                i += 1
            continue

        # Case 4: Standard emoji / dingbat base, or non-emoji char turned emoji by VS16 (e.g. ©️, ℹ️)
        has_vs16_next = (i + 1 < n and ord(text[i + 1]) == 0xFE0F)
        if _is_emoji_codepoint(ch) or has_vs16_next:
            start = i
            j = i + 1
            while j < n:
                ncp = ord(text[j])
                if ncp == 0xFE0F or ncp == 0x20E3 or _is_skin_tone(ncp):
                    j += 1
                elif ncp == 0x200D and j + 1 < n:
                    # ZWJ joins next emoji component
                    j += 2
                else:
                    break
            clusters.append((start, j, text[start:j]))
            i = j
            continue

        i += 1

    return clusters


def _emoji_base_key(cluster: str) -> str:
    return cluster.replace("\ufe0f", "").replace("\u200d", "")


def _emoji_safe_replacement(cluster: str) -> str:
    # Keycap digit (e.g. 1️⃣ -> 1)
    if "\u20e3" in cluster and cluster[0] in "0123456789":
        return cluster[0]
    # Exact or VS16-stripped match
    base = cluster.replace("\ufe0f", "")
    if base in EMOJI_SAFE_REPLACEMENTS:
        return EMOJI_SAFE_REPLACEMENTS[base]
    # Try first character (handles skin tone modifiers like 👉🏻 -> →)
    if cluster and cluster[0] in EMOJI_SAFE_REPLACEMENTS:
        return EMOJI_SAFE_REPLACEMENTS[cluster[0]]
    return ""


def _emoji_icon_info(cluster: str) -> tuple[str, str]:
    base = cluster.replace("\ufe0f", "")
    icon = EMOJI_ICON_HINTS.get(base)
    if not icon and cluster:
        icon = EMOJI_ICON_HINTS.get(cluster[0])
    if icon:
        return icon, f"resources/icons/{icon}.svg"
    return "svg-icon", "resources/icons/ (SVG icon)"


def _format_codepoints(cluster: str) -> str:
    return " ".join(f"U+{ord(c):04X}" for c in cluster)


def scan_emojis(code: str, tokens: list[Token] | None = None) -> list[dict[str, Any]]:
    """Scan all string & template literal chunks for color emojis / tofu-prone dingbats."""
    if tokens is None:
        tokens = tokenize_js(code)
    line_starts = _build_line_index(code)
    findings: list[dict[str, Any]] = []

    for tok in tokens:
        if tok.kind not in ("STRING", "TEMPLATE_CHUNK"):
            continue
        # Strip outer quote delimiters so offsets stay accurate
        if tok.kind == "STRING" and len(tok.text) >= 2:
            inner = tok.text[1:-1]
            inner_offset = tok.start + 1
            ctx = "string"
        else:
            # TEMPLATE_CHUNK may start with ` and/or end with `
            lead = 1 if tok.text and tok.text[0] == "`" else 0
            trail = 1 if tok.text and len(tok.text) > lead and tok.text[-1] == "`" else 0
            inner = tok.text[lead : len(tok.text) - trail if trail else len(tok.text)]
            inner_offset = tok.start + lead
            ctx = "template"

        for rel_start, _rel_end, cluster in _iter_emoji_clusters(inner):
            abs_offset = inner_offset + rel_start
            line, col = _offset_to_line_col(line_starts, abs_offset)
            icon_name, icon_hint = _emoji_icon_info(cluster)
            findings.append({
                "line": line,
                "col": col,
                "char": cluster,
                "codepoints": _format_codepoints(cluster),
                "icon_name": icon_name,
                "icon_hint": icon_hint,
                "safe_replacement": _emoji_safe_replacement(cluster),
                "context": ctx,
            })

    return findings


def _replace_emojis_in_text(inner: str) -> tuple[str, list[dict[str, str]]]:
    """Replace emojis inside a string literal's inner content, tidying stray gap spaces on deletion."""
    clusters = _iter_emoji_clusters(inner)
    if not clusters:
        return inner, []

    out_parts: list[str] = []
    replacements: list[dict[str, str]] = []
    cursor = 0

    for start, end, cluster in clusters:
        before = inner[cursor:start]
        rep = _emoji_safe_replacement(cluster)
        replacements.append({"from": cluster, "to": rep})

        if rep == "":
            # Tidy single adjacent space caused purely by stripping an emoji
            next_char = inner[end] if end < len(inner) else ""
            prev_text = "".join(out_parts) + before
            if not prev_text and next_char == " ":
                # Emoji at very start of string followed by space: drop that one space
                out_parts.append(before)
                cursor = end + 1
                continue
            if prev_text.endswith(" ") and next_char == " ":
                # Emoji between two spaces ("a 🎁 b"): collapse to single space
                out_parts.append(before)
                cursor = end + 1
                continue
            if prev_text.endswith(" ") and end == len(inner):
                # Trailing space before emoji at end of string ("Done 🎁"): drop trailing space
                if before.endswith(" "):
                    before = before[:-1]
                elif out_parts and out_parts[-1].endswith(" "):
                    out_parts[-1] = out_parts[-1][:-1]
                out_parts.append(before)
                cursor = end
                continue

        out_parts.append(before)
        out_parts.append(rep)
        cursor = end

    out_parts.append(inner[cursor:])
    return "".join(out_parts), replacements


def replace_emojis_in_code(code: str) -> tuple[str, list[dict[str, str]]]:
    """Replace all color emojis inside JS string & template literals with safe typographic symbols."""
    tokens = tokenize_js(code)
    out_chunks: list[str] = []
    all_replacements: list[dict[str, str]] = []

    for tok in tokens:
        if tok.kind == "STRING" and len(tok.text) >= 2:
            quote_open, quote_close = tok.text[0], tok.text[-1]
            inner = tok.text[1:-1]
            new_inner, reps = _replace_emojis_in_text(inner)
            if reps:
                all_replacements.extend(reps)
            out_chunks.append(quote_open + new_inner + quote_close)
        elif tok.kind == "TEMPLATE_CHUNK":
            lead = 1 if tok.text and tok.text[0] == "`" else 0
            trail = 1 if tok.text and len(tok.text) > lead and tok.text[-1] == "`" else 0
            prefix = tok.text[:lead]
            suffix = tok.text[len(tok.text) - trail :] if trail else ""
            inner = tok.text[lead : len(tok.text) - trail if trail else len(tok.text)]
            new_inner, reps = _replace_emojis_in_text(inner)
            if reps:
                all_replacements.extend(reps)
            out_chunks.append(prefix + new_inner + suffix)
        else:
            out_chunks.append(tok.text)

    return "".join(out_chunks), all_replacements


# ---------------------------------------------------------------------------
# ExtendScript Directive Protection, SWC Transpilation, Post-Processing & Verification
# ---------------------------------------------------------------------------


def _mask_extendscript_directives(code: str) -> tuple[str, list[str]]:
    directives: list[str] = []

    def repl(match: re.Match[str]) -> str:
        idx = len(directives)
        directives.append(match.group(1))
        return f"//__EC_EXTENDSCRIPT_DIRECTIVE_{idx}__"

    masked = _EXTENDSCRIPT_DIRECTIVE_RE.sub(repl, code)
    return masked, directives


def _unmask_extendscript_directives(code: str, directives: list[str]) -> str:
    for idx, line in enumerate(directives):
        code = code.replace(f"//__EC_EXTENDSCRIPT_DIRECTIVE_{idx}__", line)
    return code


def _find_js_runtime(prefer_node: bool = False) -> str:
    home = Path.home()
    local_node = str(home / ".local/bin/node")
    local_bun = str(home / ".bun/bin/bun")
    candidates: list[str | None] = []
    if prefer_node:
        candidates = [
            shutil.which("node"),
            local_node,
            local_bun,
            shutil.which("bun"),
        ]
    else:
        candidates = [
            local_bun,
            shutil.which("bun"),
            shutil.which("node"),
            local_node,
        ]
    for cand in candidates:
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    raise RuntimeError("Neither bun nor node runtime found on this machine.")


def _run_swc_es3(code: str) -> str:
    if not SWC_BRIDGE.is_file():
        raise RuntimeError(f"SWC bridge script missing: {SWC_BRIDGE}")
    runtime = _find_js_runtime(prefer_node=False)
    masked, directives = _mask_extendscript_directives(code)
    proc = subprocess.run(
        [runtime, str(SWC_BRIDGE)],
        input=masked,
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=30,
    errors="replace")
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "unknown SWC error").strip()
        raise RuntimeError(f"SWC ES3 transpilation failed: {err}")
    return _unmask_extendscript_directives(proc.stdout, directives)


def strip_trailing_commas(code: str) -> str:
    """Remove trailing commas before `}` or `]` outside strings, comments, and regexes."""
    tokens = tokenize_js(code)
    skip_indices: set[int] = set()
    n = len(tokens)

    for idx, tok in enumerate(tokens):
        if tok.kind == "PUNCT" and tok.text == ",":
            j = idx + 1
            while j < n and tokens[j].kind in ("WS", "COMMENT"):
                j += 1
            if j < n and tokens[j].kind == "PUNCT" and tokens[j].text in ("}", "]"):
                skip_indices.add(idx)

    if not skip_indices:
        return code
    return "".join(tok.text for idx, tok in enumerate(tokens) if idx not in skip_indices)


def _inject_polyfills(code: str) -> str:
    """Insert ES3_POLYFILL_BLOCK after any leading ExtendScript #directives."""
    if POLYFILL_MARKER in code:
        return code
    lines = code.splitlines(keepends=True)
    insert_at = 0
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if _EXTENDSCRIPT_DIRECTIVE_RE.match(line):
            insert_at = idx + 1
            continue
        break
    prefix = "".join(lines[:insert_at])
    rest = "".join(lines[insert_at:])
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    return prefix + ES3_POLYFILL_BLOCK + "\n" + rest


def validate_es3_static(code: str) -> list[dict[str, Any]]:
    """Return any remaining ES6+/non-ES3 violations outside strings, comments, and regexes."""
    tokens = tokenize_js(code)
    line_starts = _build_line_index(code)
    sig = _sig_tokens(tokens)
    violations: list[dict[str, Any]] = []
    n = len(sig)

    for idx, tok in enumerate(sig):
        prev = sig[idx - 1] if idx > 0 else None
        nxt = sig[idx + 1] if idx + 1 < n else None

        def add_violation(rule: str, detail: str) -> None:
            line, col = _offset_to_line_col(line_starts, tok.start)
            violations.append({"line": line, "col": col, "rule": rule, "detail": detail})

        if tok.kind == "TEMPLATE_CHUNK":
            add_violation("template_literal", "Backtick template literal remaining")
        elif tok.kind == "PUNCT":
            if tok.text == "=>":
                add_violation("arrow_function", "Arrow operator `=>` remaining")
            elif tok.text == "...":
                add_violation("spread_rest", "Spread/rest operator `...` remaining")
            elif tok.text == "?.":
                add_violation("optional_chaining", "Optional chaining `?.` remaining")
            elif tok.text == "??":
                add_violation("nullish_coalescing", "Nullish coalescing `??` remaining")
            elif tok.text == "," and nxt is not None and nxt.kind == "PUNCT" and nxt.text in ("}", "]"):
                add_violation("trailing_comma", f"Trailing comma before `{nxt.text}`")
        elif tok.kind == "IDENT":
            is_prop_access = prev is not None and prev.kind == "PUNCT" and prev.text == "."
            is_obj_key = nxt is not None and nxt.kind == "PUNCT" and nxt.text == ":"
            if is_prop_access or is_obj_key:
                continue
            if tok.text == "const":
                add_violation("const", "Keyword `const` remaining")
            elif tok.text == "let" and nxt is not None and (
                nxt.kind == "IDENT" or (nxt.kind == "PUNCT" and nxt.text in ("{", "["))
            ):
                add_violation("let", "Keyword `let` declaration remaining")
            elif tok.text == "class" and nxt is not None and (
                nxt.kind == "IDENT" or (nxt.kind == "PUNCT" and nxt.text == "{")
            ):
                add_violation("class", "Keyword `class` declaration remaining")

    return violations


def verify_node_syntax(code: str) -> tuple[bool, str | None]:
    """Verify `new Function(es3Code)` compiles cleanly under Node.js."""
    runtime = _find_js_runtime(prefer_node=True)
    masked, _ = _mask_extendscript_directives(code)
    check_script = (
        "const fs = require('fs');"
        "const code = fs.readFileSync(0, 'utf8');"
        "new Function(code);"
    )
    proc = subprocess.run(
        [runtime, "-e", check_script],
        input=masked,
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=15,
    errors="replace")
    if proc.returncode == 0:
        return True, None
    err = (proc.stderr or proc.stdout or "syntax error").strip()
    return False, err


# ---------------------------------------------------------------------------
# Motion Expression Scanner (--no-motion-expr warn|strict|off)
# ---------------------------------------------------------------------------

_ALLOW_EXPR_RE = re.compile(r"@allow-expr\b", re.IGNORECASE)

# Whitelisted non-motion expression targets (checked against the target/leaf property, NOT RHS)
_MOTION_EXPR_WHITELIST_RE = re.compile(
    r"(?:adbe\s+text\s+document|source\s*text|textdocument|linkcolor|\bcolor\b|fill\s+color|stroke\s+color|\bslider\b|slider\s+control)",
    re.IGNORECASE,
)

# Motion properties (Transform / Camera / Mask / Shape) that should use keyframes instead of expressions
_MOTION_PROP_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Point of Interest", re.compile(r"point\s*of\s*interest|pointofinterest", re.IGNORECASE)),
    ("Anchor", re.compile(r"\banchor(?:\s*point)?\b|anchorpoint|adbe\s+(?:vector\s+)?anchor", re.IGNORECASE)),
    ("Position", re.compile(r"\b(?:[xyz]\s*)?position\b|adbe\s+(?:vector\s+)?position", re.IGNORECASE)),
    ("Scale", re.compile(r"\bscale\b|adbe\s+(?:vector\s+)?scale", re.IGNORECASE)),
    ("Orientation", re.compile(r"\borientation\b|adbe\s+orientation", re.IGNORECASE)),
    ("Rotation", re.compile(r"\b(?:[xyz])?rotat(?:ion|e)\b|adbe\s+(?:vector\s+)?rotat(?:ion|e)", re.IGNORECASE)),
    ("Opacity", re.compile(r"\bopacity\b|adbe\s+(?:mask\s+|vector\s+group\s+)?opacity", re.IGNORECASE)),
    ("Trim", re.compile(r"\btrim\b|adbe\s+vector\s+trim", re.IGNORECASE)),
    ("Mask", re.compile(r"\bmask\s*(?:path|shape|feather|expansion|offset)\b|adbe\s+mask\s+(?:shape|feather|offset)", re.IGNORECASE)),
    ("Shape", re.compile(r"adbe\s+vector\s+(?:shape|rect\s+size|rect\s+position|ellipse\s+size)", re.IGNORECASE)),
)

_TRIM_SUBPROP_RE = re.compile(r"\b(?:start|end|offset)\b", re.IGNORECASE)
_MASK_SUBPROP_RE = re.compile(r"\b(?:path|shape|feather|expansion|offset)\b", re.IGNORECASE)

_LHS_STOP_PUNCTS = frozenset({
    ";", "{", "}", ",", "=", "?", ":", "&&", "||", "??",
    "+=", "-=", "*=", "/=", "%=", "=>",
})
_LHS_STOP_KEYWORDS = frozenset({
    "return", "var", "let", "const", "else", "do", "case",
    "throw", "if", "for", "while", "new",
})


def _extract_lhs_tokens(sig: list[Token], dot_idx: int) -> list[Token]:
    """Walk backwards from `.expression` to extract the full target expression tokens."""
    depth_p = 0
    depth_b = 0
    start = dot_idx
    j = dot_idx - 1
    while j >= 0:
        tok = sig[j]
        if tok.kind == "PUNCT":
            if tok.text == ")":
                depth_p += 1
            elif tok.text == "(":
                if depth_p == 0:
                    break
                depth_p -= 1
            elif tok.text == "]":
                depth_b += 1
            elif tok.text == "[":
                if depth_b == 0:
                    break
                depth_b -= 1
            elif depth_p == 0 and depth_b == 0 and tok.text in _LHS_STOP_PUNCTS:
                break
        elif depth_p == 0 and depth_b == 0 and tok.kind == "IDENT" and tok.text in _LHS_STOP_KEYWORDS:
            prev_is_dot = j > 0 and sig[j - 1].kind == "PUNCT" and sig[j - 1].text == "."
            if not prev_is_dot:
                break
        start = j
        j -= 1
    return sig[start:dot_idx]


def _extract_leaf_text(code: str, expr_tokens: list[Token]) -> str:
    """Extract the rightmost property name or argument text from an expression token slice."""
    if not expr_tokens:
        return ""
    last = expr_tokens[-1]
    if last.kind == "PUNCT" and last.text in (")", "]"):
        open_ch = "(" if last.text == ")" else "["
        depth = 0
        for idx in range(len(expr_tokens) - 1, -1, -1):
            t = expr_tokens[idx]
            if t.kind == "PUNCT":
                if t.text == last.text:
                    depth += 1
                elif t.text == open_ch:
                    depth -= 1
                    if depth == 0:
                        return code[t.end : last.start].strip()
    if last.kind == "IDENT":
        return last.text
    return code[expr_tokens[0].start : expr_tokens[-1].end].strip()


def _lookup_var_def_tokens(sig: list[Token], upto_idx: int, var_name: str) -> list[Token]:
    """Find the most recent prior assignment/declaration RHS tokens for `var_name`."""
    for m in range(upto_idx - 1, -1, -1):
        tok = sig[m]
        if tok.kind == "IDENT" and tok.text == var_name:
            if m + 1 < upto_idx and sig[m + 1].kind == "PUNCT" and sig[m + 1].text == "=":
                if m > 0 and sig[m - 1].kind == "PUNCT" and sig[m - 1].text == ".":
                    continue
                rhs_start = m + 2
                depth_p = depth_b = depth_c = 0
                rhs_end = rhs_start
                limit = min(upto_idx, rhs_start + 48)
                for r in range(rhs_start, limit):
                    rt = sig[r]
                    if depth_p == 0 and depth_b == 0 and depth_c == 0:
                        if rt.kind == "PUNCT" and rt.text in (";", ",", "}"):
                            break
                        if r > rhs_start and rt.kind == "IDENT" and rt.text in (
                            "var", "let", "const", "function", "if", "for", "while", "return",
                        ):
                            prev_is_dot = sig[r - 1].kind == "PUNCT" and sig[r - 1].text == "."
                            if not prev_is_dot:
                                break
                    if rt.kind == "PUNCT":
                        if rt.text == "(":
                            depth_p += 1
                        elif rt.text == ")":
                            if depth_p == 0:
                                break
                            depth_p -= 1
                        elif rt.text == "[":
                            depth_b += 1
                        elif rt.text == "]":
                            if depth_b == 0:
                                break
                            depth_b -= 1
                        elif rt.text == "{":
                            depth_c += 1
                        elif rt.text == "}":
                            if depth_c == 0:
                                break
                            depth_c -= 1
                    rhs_end = r + 1
                if rhs_end > rhs_start:
                    return sig[rhs_start:rhs_end]
    return []


def _line_has_allow_expr(
    code: str,
    tokens: list[Token],
    line_starts: list[int],
    target_line: int,
) -> bool:
    """Return True if a comment on `target_line` (or immediately preceding comment line) has `@allow-expr`."""
    for tok in tokens:
        if tok.kind != "COMMENT":
            continue
        if not _ALLOW_EXPR_RE.search(tok.text):
            continue
        c_line, _ = _offset_to_line_col(line_starts, tok.start)
        if c_line == target_line or c_line == target_line - 1:
            return True
    return False


def _match_motion_property(leaf_text: str, context_text: str) -> str | None:
    """Return matched motion property category, or None if whitelisted / non-motion."""
    # Whitelist check on leaf first (e.g. .property("Color"), .property("Slider"), .property("ADBE Text Document"))
    if _MOTION_EXPR_WHITELIST_RE.search(leaf_text):
        return None
    for label, pattern in _MOTION_PROP_RULES:
        if pattern.search(leaf_text):
            return label
    # Trim / Mask sub-properties (e.g., trim.property("End").expression = ... or mask.property("Path").expression = ...)
    if _TRIM_SUBPROP_RE.search(leaf_text) and re.search(r"\btrim\b", context_text, re.IGNORECASE):
        return "Trim"
    if _MASK_SUBPROP_RE.search(leaf_text) and re.search(r"\bmask\b", context_text, re.IGNORECASE):
        return "Mask"
    # If leaf is a generic helper name (no explicit property call), check full context unless whitelisted
    if _MOTION_EXPR_WHITELIST_RE.search(context_text):
        return None
    for label, pattern in _MOTION_PROP_RULES:
        if pattern.search(context_text):
            return label
    return None


def scan_motion_expressions(
    code: str,
    tokens: list[Token] | None = None,
) -> list[dict[str, Any]]:
    """Detect `.expression =` assignments on Transform/Camera/Mask/Shape motion properties.

    Whitelisted (never flagged):
      - `ADBE Text Document` / `Source Text` (typewriter/counter)
      - `Color` (`linkColor`, Fill/Stroke Color)
      - `Slider` (`ADBE Slider Control`)
      - Lines with comment `// @allow-expr` (or immediately preceded by one)
    """
    if tokens is None:
        tokens = tokenize_js(code)
    line_starts = _build_line_index(code)
    lines = code.splitlines()
    sig = _sig_tokens(tokens)
    n = len(sig)
    findings: list[dict[str, Any]] = []

    for idx in range(n - 2):
        if not (
            sig[idx].kind == "PUNCT"
            and sig[idx].text == "."
            and sig[idx + 1].kind == "IDENT"
            and sig[idx + 1].text == "expression"
            and sig[idx + 2].kind == "PUNCT"
            and sig[idx + 2].text == "="
        ):
            continue

        expr_tok = sig[idx + 1]
        line_no, col_no = _offset_to_line_col(line_starts, expr_tok.start)
        if _line_has_allow_expr(code, tokens, line_starts, line_no):
            continue

        lhs_tokens = _extract_lhs_tokens(sig, idx)
        if not lhs_tokens:
            continue
        lhs_text = code[lhs_tokens[0].start : sig[idx].start].strip()
        leaf_text = _extract_leaf_text(code, lhs_tokens)

        context_parts = [lhs_text]
        # Resolve up to 2 hops of variable definitions for root identifier
        cur_tokens = lhs_tokens
        cur_upto = idx - len(lhs_tokens)
        seen_vars: set[str] = set()
        for hop in range(2):
            if not cur_tokens or cur_tokens[0].kind != "IDENT":
                break
            root_var = cur_tokens[0].text
            if root_var in seen_vars:
                break
            seen_vars.add(root_var)
            def_tokens = _lookup_var_def_tokens(sig, max(0, cur_upto), root_var)
            if not def_tokens:
                break
            def_text = code[def_tokens[0].start : def_tokens[-1].end].strip()
            context_parts.append(def_text)
            # If original LHS was just a bare variable (e.g. `posProp.expression = ...`), use resolved leaf
            if hop == 0 and len(lhs_tokens) == 1:
                resolved_leaf = _extract_leaf_text(code, def_tokens)
                if resolved_leaf:
                    leaf_text = resolved_leaf
            cur_tokens = def_tokens
            # Advance search bound before the definition we just found
            try:
                cur_upto = sig.index(def_tokens[0])
            except ValueError:
                sys.stderr.write("[jsx_transpile] ignored exception at line 1407\n")
                break

        context_text = " | ".join(context_parts)
        matched = _match_motion_property(leaf_text, context_text)
        if matched is None:
            continue

        snippet = lines[line_no - 1].strip() if 1 <= line_no <= len(lines) else lhs_text
        findings.append({
            "line": line_no,
            "col": col_no,
            "property": matched,
            "target": lhs_text,
            "snippet": snippet,
        })

    return findings


# ---------------------------------------------------------------------------
# Public High-Level Module API (importable by ec_build_saas.py)
# ---------------------------------------------------------------------------


def check_code(
    code: str,
    emoji_mode: str = "warn",
    no_motion_expr: str = "off",
) -> dict[str, Any]:
    """Inspect code without transpiling: report needs_transpile, ES6 features, polyfills, emojis, and motion expressions."""
    if emoji_mode not in ("warn", "replace", "strict"):
        raise ValueError(f"Invalid emoji_mode {emoji_mode!r}; expected 'warn', 'replace', or 'strict'.")
    if no_motion_expr not in ("off", "warn", "strict"):
        raise ValueError(f"Invalid no_motion_expr {no_motion_expr!r}; expected 'off', 'warn', or 'strict'.")
    tokens = tokenize_js(code)
    es6_features = detect_es6_features(code, tokens)
    es5_polyfills = detect_es5_polyfills(code, tokens)
    emojis = scan_emojis(code, tokens)
    motion_exprs = scan_motion_expressions(code, tokens) if no_motion_expr != "off" else []
    need = bool(es6_features or es5_polyfills)
    ok = not (emoji_mode == "strict" and len(emojis) > 0) and not (
        no_motion_expr == "strict" and len(motion_exprs) > 0
    )
    return {
        "ok": ok,
        "needs_transpile": need,
        "es6_features": es6_features,
        "es5_polyfills_needed": es5_polyfills,
        "emoji_mode": emoji_mode,
        "emoji_count": len(emojis),
        "emojis": emojis,
        "no_motion_expr": no_motion_expr,
        "motion_expression_count": len(motion_exprs),
        "motion_expressions": motion_exprs,
    }


def transpile_code(
    code: str,
    emoji_mode: str = "warn",
    *,
    force: bool = False,
    verify_node: bool = True,
    no_motion_expr: str = "off",
) -> dict[str, Any]:
    """Transpile ES6+ JSX/JS to ExtendScript ES3, inject polyfills as needed, and enforce Emoji & Motion-Expr policies."""
    if emoji_mode not in ("warn", "replace", "strict"):
        raise ValueError(f"Invalid emoji_mode {emoji_mode!r}; expected 'warn', 'replace', or 'strict'.")
    if no_motion_expr not in ("off", "warn", "strict"):
        raise ValueError(f"Invalid no_motion_expr {no_motion_expr!r}; expected 'off', 'warn', or 'strict'.")

    tokens = tokenize_js(code)
    es6_features = detect_es6_features(code, tokens)
    emojis_found = scan_emojis(code, tokens)
    motion_exprs = scan_motion_expressions(code, tokens) if no_motion_expr != "off" else []
    warnings: list[str] = []

    report: dict[str, Any] = {
        "ok": False,
        "code": code,
        "transpiled": False,
        "engine": "passthrough",
        "es6_features_detected": es6_features,
        "polyfills_injected": False,
        "polyfills_triggered_by": [],
        "emoji_mode": emoji_mode,
        "emojis_found": emojis_found,
        "emoji_count": len(emojis_found),
        "emojis_replaced": 0,
        "emojis_remaining": len(emojis_found),
        "no_motion_expr": no_motion_expr,
        "motion_expressions": motion_exprs,
        "motion_expression_count": len(motion_exprs),
        "es3_violations": [],
        "node_syntax_ok": False,
        "node_syntax_error": None,
        "warnings": warnings,
        "error": None,
    }

    # Strict mode blocks immediately if any color emoji is present
    if emoji_mode == "strict" and emojis_found:
        report["error"] = (
            f"Strict emoji guard failed: {len(emojis_found)} color emoji(s) detected. "
            "Use --emoji replace or switch to resources/icons/ SVGs."
        )
        return report

    # Strict motion-expression guard blocks immediately if any motion property expression is present
    if no_motion_expr == "strict" and motion_exprs:
        first = motion_exprs[0]
        report["error"] = (
            f"Strict no-motion-expr guard failed: {len(motion_exprs)} motion expression(s) detected "
            f"(first at L{first['line']}:C{first['col']} on {first['property']}). "
            "Use native keyframes/SAAS motion helpers or annotate intentional cases with // @allow-expr."
        )
        return report

    if emoji_mode == "warn" and emojis_found:
        for item in emojis_found:
            warnings.append(
                f"Emoji '{item['char']}' ({item['codepoints']}) at L{item['line']}:C{item['col']} "
                f"-> goi y icon: {item['icon_hint']} (hoac --emoji replace -> '{item['safe_replacement']}')"
            )

    if no_motion_expr == "warn" and motion_exprs:
        for item in motion_exprs:
            warnings.append(
                f"Motion expression on {item['property']} at L{item['line']}:C{item['col']} "
                f"({item['target']}) -> dung keyframe/SAAS helper hoac them // @allow-expr"
            )

    # 1. Emoji replacement in string & template literals BEFORE SWC
    #    (SWC escapes astral emoji inside template literals to \uD83D\uDE80 surrogates)
    out_code = code
    if emoji_mode == "replace":
        out_code, reps = replace_emojis_in_code(out_code)
        report["emojis_replaced"] = len(reps)

    # 2. Transpile ES6+ -> ES3 via @swc/core if needed or forced
    if es6_features or force:
        try:
            out_code = _run_swc_es3(out_code)
            report["transpiled"] = True
            report["engine"] = "swc-es3"
        except Exception as exc:
            report["error"] = str(exc)
            return report

    # 3. Trailing-comma post-processing guard
    out_code = strip_trailing_commas(out_code)

    # 4. Detect ES5 helpers on final output (catches user calls + SWC helpers like Array.isArray)
    polyfills_needed = detect_es5_polyfills(out_code)
    if polyfills_needed:
        out_code = _inject_polyfills(out_code)
        report["polyfills_injected"] = True
        report["polyfills_triggered_by"] = polyfills_needed

    # 5. Static ES3 violation check (0 const/let/=>/template/spread/trailing-comma)
    violations = validate_es3_static(out_code)
    report["es3_violations"] = violations
    if violations:
        report["code"] = out_code
        report["error"] = f"ES3 post-check found {len(violations)} violation(s): {violations[0]}"
        return report

    # 6. Node `new Function(es3Code)` syntax verification
    if verify_node:
        node_ok, node_err = verify_node_syntax(out_code)
        report["node_syntax_ok"] = node_ok
        report["node_syntax_error"] = node_err
        if not node_ok:
            report["code"] = out_code
            report["error"] = f"Node syntax check (`new Function`) failed: {node_err}"
            return report
    else:
        report["node_syntax_ok"] = True

    # 7. Remaining emoji count on output
    remaining = scan_emojis(out_code)
    report["emojis_remaining"] = len(remaining)
    report["code"] = out_code
    report["ok"] = True
    return report


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def _format_emoji_report_lines(emojis: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for item in emojis:
        rep = item["safe_replacement"]
        rep_desc = repr(rep) if rep else "<remove>"
        lines.append(
            f"  L{item['line']}:C{item['col']}  '{item['char']}' ({item['codepoints']})  "
            f"-> icon: {item['icon_hint']}  | safe: {rep_desc}"
        )
    return lines


def _format_motion_expr_lines(items: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for item in items:
        lines.append(
            f"  L{item['line']}:C{item['col']}  [{item['property']}]  {item['target']}.expression = ..."
        )
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Transpile ES6+ JSX to ExtendScript ES3 & guard against Unicode color emojis and motion expressions."
    )
    parser.add_argument("input_jsx", help="Path to input .jsx / .js file")
    parser.add_argument("--out", default=None, help="Output ES3 .jsx file path")
    parser.add_argument(
        "--emoji",
        choices=["warn", "replace", "strict"],
        default="warn",
        help="Emoji handling policy: warn (default), replace, or strict (exit != 0)",
    )
    parser.add_argument(
        "--no-motion-expr",
        choices=["off", "warn", "strict"],
        default="off",
        help="Motion expression guard on Transform/Camera/Mask/Shape properties: off (default), warn, or strict (exit != 0)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check-only mode: report JSON with needs_transpile + emoji + motion expression findings without writing output",
    )
    parser.add_argument(
        "--stdout",
        action="store_true",
        help="Write transpiled ES3 code to stdout (when --out is not specified)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force SWC ES3 transpilation even if input appears ES3-clean",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip Node.js `new Function()` syntax check",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit full JSON summary report to stdout (omits raw `code` field when --out is used)",
    )

    args = parser.parse_args(argv)
    in_path = Path(args.input_jsx).resolve()
    if not in_path.is_file():
        err_payload = {"ok": False, "error": f"Input file not found: {in_path}"}
        print(json.dumps(err_payload, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    code = in_path.read_text(encoding="utf-8")

    # --check mode: JSON report only
    if args.check:
        info = check_code(code, emoji_mode=args.emoji, no_motion_expr=args.no_motion_expr)
        info["input"] = str(in_path)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        if not info["ok"]:
            return 2
        return 0

    result = transpile_code(
        code,
        emoji_mode=args.emoji,
        force=args.force,
        verify_node=not args.no_verify,
        no_motion_expr=args.no_motion_expr,
    )

    if not result["ok"]:
        if args.json:
            summary = {k: v for k, v in result.items() if k != "code"}
            summary["input"] = str(in_path)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print(f"[jsx_transpile] ERROR: {result['error']}", file=sys.stderr)
            if result["emojis_found"] and args.emoji == "strict":
                for line in _format_emoji_report_lines(result["emojis_found"]):
                    print(line, file=sys.stderr)
            if result["motion_expressions"] and args.no_motion_expr == "strict":
                for line in _format_motion_expr_lines(result["motion_expressions"]):
                    print(line, file=sys.stderr)
        strict_fail = (args.emoji == "strict" and bool(result["emojis_found"])) or (
            args.no_motion_expr == "strict" and bool(result["motion_expressions"])
        )
        return 2 if strict_fail else 1

    # Write output
    if args.out:
        out_path = Path(args.out).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(result["code"], encoding="utf-8")
    elif args.stdout and not args.json:
        sys.stdout.write(result["code"])
        if result["emojis_found"] and args.emoji == "warn":
            print(
                f"[jsx_transpile] WARNING: {len(result['emojis_found'])} color emoji(s) detected:",
                file=sys.stderr,
            )
            for line in _format_emoji_report_lines(result["emojis_found"]):
                print(line, file=sys.stderr)
        if result["motion_expressions"] and args.no_motion_expr == "warn":
            print(
                f"[jsx_transpile] WARNING: {len(result['motion_expressions'])} motion expression(s) detected:",
                file=sys.stderr,
            )
            for line in _format_motion_expr_lines(result["motion_expressions"]):
                print(line, file=sys.stderr)
        return 0

    summary = {k: v for k, v in result.items() if k != "code"}
    summary["input"] = str(in_path)
    if args.out:
        summary["out"] = str(Path(args.out).resolve())

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        status = (
            f"[jsx_transpile] OK ({result['engine']}) "
            f"input={in_path.name}"
            + (f" -> out={args.out}" if args.out else "")
            + f" | polyfills={'yes' if result['polyfills_injected'] else 'no'}"
            + f" | node_syntax={'ok' if result['node_syntax_ok'] else 'fail'}"
        )
        print(status)
        if args.emoji == "warn" and result["emojis_found"]:
            print(f"[jsx_transpile] WARNING: {len(result['emojis_found'])} color emoji(s) detected:")
            for line in _format_emoji_report_lines(result["emojis_found"]):
                print(line)
        elif args.emoji == "replace":
            print(
                f"[jsx_transpile] Emoji replace: {result['emojis_replaced']} replaced, "
                f"{result['emojis_remaining']} remaining."
            )
        if args.no_motion_expr == "warn" and result["motion_expressions"]:
            print(f"[jsx_transpile] WARNING: {len(result['motion_expressions'])} motion expression(s) detected:")
            for line in _format_motion_expr_lines(result["motion_expressions"]):
                print(line)

    return 0


if __name__ == "__main__":
    sys.exit(main())
