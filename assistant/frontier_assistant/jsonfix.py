"""Pull one JSON object out of free-form model output and repair the usual small-model mistakes."""

from __future__ import annotations

import ast
import json
import re
from typing import Any

_FENCE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)
_TRAILING_COMMA = re.compile(r",\s*([}\]])")
_PY_LITERALS = {r"\bTrue\b": "true", r"\bFalse\b": "false", r"\bNone\b": "null"}


def _balanced_object(text: str) -> str | None:
    start = text.find("{")
    if start < 0:
        return None
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        c = text[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return _close_truncated(text[start:])


def _close_truncated(fragment: str) -> str:
    """Close a JSON object cut off by max_new_tokens: drop the partial last item, close brackets."""
    stack, in_str, esc = [], False, False
    last_safe = 0
    for i, c in enumerate(fragment):
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c in "{[":
            stack.append("}" if c == "{" else "]")
        elif c in "}]":
            if stack:
                stack.pop()
            last_safe = i + 1
        elif c == ",":
            last_safe = i
    body = fragment[:last_safe] if last_safe else fragment
    stack, in_str, esc = [], False, False
    for c in body:
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c in "{[":
            stack.append("}" if c == "{" else "]")
        elif c in "}]" and stack:
            stack.pop()
    if in_str:
        body += '"'
    return body + "".join(reversed(stack))


def _attempts(candidate: str):
    yield candidate
    fixed = _TRAILING_COMMA.sub(r"\1", candidate)
    yield fixed
    for pat, rep in _PY_LITERALS.items():
        fixed = re.sub(pat, rep, fixed)
    yield fixed
    fixed = fixed.replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'")
    yield fixed


def parse_model_json(text: str | None) -> dict[str, Any] | None:
    """Return the first JSON object found in `text`, or None if nothing usable is there."""
    if not text:
        return None
    sources = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for src in sources:
        candidate = _balanced_object(src)
        if not candidate:
            continue
        for attempt in _attempts(candidate):
            try:
                obj = json.loads(attempt)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                return obj
        try:
            obj = ast.literal_eval(candidate)
            if isinstance(obj, dict):
                return obj
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            pass
    return None
