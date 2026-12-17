#!/usr/bin/env python3
"""Shared statement typography helpers for OI-Problem Generator."""
from __future__ import annotations

import os
import re
from pathlib import Path

HAN = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
MULTI_CASE_INTRO = r"本题(?:含有|有|包含)多组(?:测试)?数据"
TOKEN_RE = re.compile(r"(`[^`\n]+`|\$\$.*?\$\$|\$[^$\n]+\$)", re.S)
FENCE_RE = re.compile(r"(^```[^\n]*\n.*?^```[ \t]*\r?$)", re.M | re.S)
RAW_LITERAL_RE = re.compile(r"(?<![`A-Za-z])(?P<word>Yes|No)(?![A-Za-z`])")
UNESCAPED_PERCENT_RE = re.compile(r"(?<!\\)%")
COMMON_PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME)\b|待实现|待补充|<fill[^>]*>|PROBLEM_ID|Problem Title", re.I)
TEMPLATE_FIELD_RE = re.compile(r"\{\{([A-Z][A-Z_0-9]+)\}\}")
PLACEHOLDER_RE = re.compile(f"(?i:{COMMON_PLACEHOLDER_RE.pattern})|{TEMPLATE_FIELD_RE.pattern}")


def _normalize_plain_zh(text: str) -> str:
    # Exact output literals are prose code, not mathematical symbols.
    text = RAW_LITERAL_RE.sub(lambda m: f"`{m.group('word')}`", text)
    # Chinese and raw ASCII letters/digits or newly inserted code spans should not touch directly.
    text = re.sub(fr"([{HAN}])([A-Za-z0-9`])", r"\1 \2", text)
    text = re.sub(fr"([A-Za-z0-9`])([{HAN}])", r"\1 \2", text)
    return text


def _needs_space(left: str, right: str) -> bool:
    if not left or not right or left.isspace() or right.isspace():
        return False
    left_han = bool(re.match(fr"[{HAN}]", left))
    right_han = bool(re.match(fr"[{HAN}]", right))
    left_ascii_or_token = left.isascii() and (left.isalnum() or left in "$`")
    right_ascii_or_token = right.isascii() and (right.isalnum() or right in "$`")
    return (left_han and right_ascii_or_token) or (left_ascii_or_token and right_han)


def normalize_zh_prose(text: str) -> str:
    normalized: list[str] = []
    for part in TOKEN_RE.split(text):
        if not part:
            continue
        if not TOKEN_RE.fullmatch(part):
            part = _normalize_plain_zh(part)
        elif part.startswith("$"):
            part = UNESCAPED_PERCENT_RE.sub(r"\\%", part)
        if normalized and _needs_space(normalized[-1][-1:], part[:1]):
            normalized.append(" ")
        normalized.append(part)
    return "".join(normalized)


def normalize_statement_text(text: str, language: object = "zh-CN") -> str:
    """Normalize prose while preserving fenced sample/code blocks byte-for-byte."""
    return "".join(chunk if FENCE_RE.fullmatch(chunk) else normalize_zh_prose(chunk)
                   for chunk in FENCE_RE.split(text))


def default_output_root(cwd: Path | None = None) -> Path:
    """Prefer the active work directory; fall back to the user's Desktop."""
    override = os.environ.get("OI_PROBLEM_OUTPUT_ROOT")
    if override:
        return Path(override).expanduser().resolve()

    current = (cwd or Path.cwd()).resolve()
    skill_markers = {"oi-problem-generator", "skills", ".agents", ".codex"}
    suspicious = any(part.lower() in skill_markers for part in current.parts[-4:])
    if not suspicious and current.is_dir() and os.access(current, os.W_OK):
        return current

    for key in ("OneDrive", "USERPROFILE", "HOME"):
        if value := os.environ.get(key):
            desktop = Path(value).expanduser() / "Desktop"
            if desktop.is_dir():
                return desktop.resolve()

    # Last resort: use/create Desktop under the home directory.
    fallback = Path.home() / "Desktop"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback.resolve()
