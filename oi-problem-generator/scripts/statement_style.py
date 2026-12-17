#!/usr/bin/env python3
"""Shared statement typography helpers for OI-Problem Generator."""
from __future__ import annotations

import re
from pathlib import Path

HAN = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
MULTI_CASE_INTRO = r"本题(?:含有|有|包含)多组(?:测试)?数据"
TOKEN_RE = re.compile(r"(`[^`\n]+`|\$\$.*?\$\$|\$[^$\n]+\$)", re.S)
FENCE_RE = re.compile(r"(^```[^\n]*\n.*?^```\s*$)", re.M | re.S)
RAW_LITERAL_RE = re.compile(r"(?<![`A-Za-z])(?P<word>Yes|No)(?![A-Za-z`])")
UNESCAPED_PERCENT_RE = re.compile(r"(?<!\\)%")


def normalize_language(value: object) -> str:
    return "zh-CN"


def escape_percent_in_math(token: str) -> str:
    if token.startswith("$"):
        return UNESCAPED_PERCENT_RE.sub(r"\\%", token)
    return token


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
    parts = TOKEN_RE.split(text)
    normalized: list[str] = []
    for i, part in enumerate(parts):
        if not part:
            continue
        if TOKEN_RE.fullmatch(part):
            part = escape_percent_in_math(part)
        else:
            part = _normalize_plain_zh(part)
        if normalized and _needs_space(normalized[-1][-1:], part[:1]):
            normalized.append(" ")
        normalized.append(part)
    return "".join(normalized)


def normalize_statement_text(text: str, language: object = "zh-CN") -> str:
    """Normalize prose while preserving fenced sample/code blocks byte-for-byte."""
    lang = normalize_language(language)
    chunks = FENCE_RE.split(text)
    out: list[str] = []
    for chunk in chunks:
        if not chunk:
            continue
        if FENCE_RE.fullmatch(chunk):
            out.append(chunk)
        elif lang == "zh-CN":
            out.append(normalize_zh_prose(chunk))
        else:
            out.append(TOKEN_RE.sub(lambda m: escape_percent_in_math(m.group(0)), chunk))
    return "".join(out)


def default_output_root(cwd: Path | None = None) -> Path:
    """Prefer the active work directory; fall back to the user's Desktop."""
    import os

    override = os.environ.get("OI_PROBLEM_OUTPUT_ROOT")
    if override:
        return Path(override).expanduser().resolve()

    current = (cwd or Path.cwd()).resolve()
    skill_markers = {"oi-problem-generator", "skills", ".agents", ".codex"}
    suspicious = any(part.lower() in skill_markers for part in current.parts[-4:])
    try:
        writable = current.is_dir() and os.access(current, os.W_OK)
    except OSError:
        writable = False
    if writable and not suspicious:
        return current

    candidates: list[Path] = []
    for key in ("OneDrive", "USERPROFILE", "HOME"):
        value = os.environ.get(key)
        if value:
            candidates.append(Path(value).expanduser() / "Desktop")
    candidates.append(Path.home() / "Desktop")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate.resolve()

    # Last resort: use/create Desktop under the home directory.
    fallback = Path.home() / "Desktop"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback.resolve()
