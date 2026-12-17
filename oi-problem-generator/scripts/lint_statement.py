#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
from pathlib import Path

from statement_style import HAN, MULTI_CASE_INTRO

PLACEHOLDERS = re.compile(r"\b(?:TODO|TBD|FIXME)\b|待实现|待补充|<fill[^>]*>|\{\{[^}]+\}\}", re.I)
FENCE_RE = re.compile(r"^```[^\n]*\n.*?^```\s*$", re.M | re.S)
MATH_RE = re.compile(r"\$\$.*?\$\$|\$[^$\n]+\$", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")

ZH_REQUIRED = ["## 题目描述", "## 输入格式", "## 输出格式", "## 说明/提示"]


def strip_fences(text: str) -> str:
    return FENCE_RE.sub("", text)


def strip_protected(text: str) -> str:
    text = strip_fences(text)
    text = INLINE_CODE_RE.sub("", text)
    return MATH_RE.sub("", text)


def check_heading_order(text: str, required: list[str], errors: list[str]) -> None:
    positions: list[int] = []
    for heading in required:
        matches = list(re.finditer(rf"^{re.escape(heading)}$", text, re.M))
        if not matches:
            errors.append(f"missing required heading: {heading}")
            positions.append(-1)
        else:
            if len(matches) > 1:
                errors.append(f"duplicate required heading: {heading}")
            positions.append(matches[0].start())
    present = [p for p in positions if p >= 0]
    if len(present) == len(required) and present != sorted(present):
        errors.append("required headings are not in canonical order")


def check_background(text: str, language: str, errors: list[str]) -> None:
    heading = "## 题目背景"
    description = "## 题目描述"
    matches = list(re.finditer(rf"^{re.escape(heading)}$", text, re.M))
    if len(matches) > 1:
        errors.append(f"duplicate optional heading: {heading}")
    if not matches:
        return
    pos = matches[0].start()
    description_pos = text.find(description)
    title_match = re.search(r"^#\s+\S+\s+.+$", text, re.M)
    title_end = title_match.end() if title_match else -1
    if not (title_end < pos < description_pos):
        errors.append(f"{heading} must appear after the title and before {description}")
    body_start = matches[0].end()
    body_end = description_pos if description_pos >= 0 else len(text)
    if not text[body_start:body_end].strip():
        errors.append(f"{heading} is present but empty")


def check_math_percent(text: str, errors: list[str]) -> None:
    for match in MATH_RE.finditer(strip_fences(text)):
        token = match.group(0)
        if re.search(r"(?<!\\)%", token):
            line = text.count("\n", 0, match.start()) + 1
            errors.append(f"unescaped '%' in LaTeX math near line {line}; write \\% (for example $100\\%$)")


def check_zh_typography(text: str, errors: list[str], warnings: list[str]) -> None:
    prose = strip_fences(text)

    adjacency_patterns = [
        (fr"[{HAN}][A-Za-z0-9]", "missing space between Chinese and an ASCII letter/digit"),
        (fr"[A-Za-z0-9][{HAN}]", "missing space between an ASCII letter/digit and Chinese"),
        (fr"[{HAN}][`$]", "missing space between Chinese and inline code/LaTeX"),
        (fr"[`$][{HAN}]", "missing space between inline code/LaTeX and Chinese"),
    ]
    for pattern, message in adjacency_patterns:
        match = re.search(pattern, prose)
        if match:
            line = prose.count("\n", 0, match.start()) + 1
            errors.append(f"{message} near line {line}: {match.group(0)!r}")

    unprotected = strip_protected(text)
    raw_literal = re.search(r"(?<![A-Za-z`])(Yes|No)(?![A-Za-z`])", unprotected)
    if raw_literal:
        line = unprotected.count("\n", 0, raw_literal.start()) + 1
        errors.append(f"output literal {raw_literal.group(1)!r} must use inline code near line {line}, e.g. `{raw_literal.group(1)}`")

    raw_percent = re.search(r"(?<![$\\])\b\d+(?:\.\d+)?%|\b\d+(?:\.\d+)?\\%(?!\$)", unprotected)
    if raw_percent:
        line = unprotected.count("\n", 0, raw_percent.start()) + 1
        errors.append(f"percentage near line {line} must be LaTeX, e.g. $100\\%$")

    # Heuristic only: common mathematical variables in prose should normally be delimited.
    common_var = re.search(r"(?<![A-Za-z0-9_$`])(?:n|m|k|q|t|N|M|K|Q|T)(?![A-Za-z0-9_$`])", unprotected)
    if common_var:
        line = unprotected.count("\n", 0, common_var.start()) + 1
        warnings.append(f"possible mathematical variable outside $...$ near line {line}: {common_var.group(0)!r}")

    latex_outside = re.search(r"\\(?:le|ge|sum|frac|times|cdot|gcd|operatorname)\b", unprotected)
    if latex_outside:
        line = unprotected.count("\n", 0, latex_outside.start()) + 1
        errors.append(f"LaTeX command outside math delimiters near line {line}: {latex_outside.group(0)}")


def check_multiple_cases(text: str, language: str, variable: str, errors: list[str]) -> None:
    input_section = re.search(r"(?ms)^## 输入格式\s*\n(.*?)(?=^## |\Z)", text)
    body = input_section.group(1) if input_section else ""
    has_intro = re.search(rf"(?m)^\*\*{MULTI_CASE_INTRO}。\*\*$", body)
    has_count = re.search(rf"(?m)^第一行[^\n]*\${re.escape(variable)}\$[^\n]*(?:组数|数量)", body)
    has_case = re.search(r"对于每组(?:测试)?数据[\s：:,，。]*[^\s：:,，。]", body)
    if not (has_intro and has_count and has_case):
        errors.append("multiple-test-case input must state the group count and per-group format")


def check_point_table_headers(text: str, errors: list[str]) -> None:
    lines = text.splitlines()
    for line_number, line in enumerate(lines, 1):
        if line.lstrip().startswith("|") and "测试点编号" in line and "分值" in line:
            errors.append(f"test-point table must not list scores near line {line_number}; only bundled subtask tables may list scores")
        if not (line.lstrip().startswith("|") and "测试点编号" in line):
            continue
        headers = [cell.strip() for cell in line.strip().strip("|").split("|")]
        bare_variables = [i for i, cell in enumerate(headers) if re.fullmatch(r"\$[A-Za-z](?:_[A-Za-z0-9{}]+)?\$", cell)]
        if not bare_variables:
            continue
        for row in lines[line_number + 1:]:  # skip the Markdown alignment row
            if not row.lstrip().startswith("|"):
                break
            cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
            for i in bare_variables:
                if i >= len(cells):
                    continue
                upper_only = re.fullmatch(r"\$\s*\d+(?:\s*\^\s*\{?\d+\}?)?(?:\s*\\(?:times|cdot)\s*10\s*\^\s*\{?\d+\}?)?\s*\$", cells[i])
                variable = headers[i][1:-1]
                missing_lower = re.match(rf"\$\s*{re.escape(variable)}\s*\\le", cells[i])
                if upper_only or missing_lower:
                    errors.append(f"bare variable table header near line {line_number} hides the lower bound; use '$1 \\le n \\le$' style or write the full range in each cell")
                    break
            else:
                continue
            break


def check_data_range_notation(text: str, errors: list[str], warnings: list[str]) -> None:
    marker = re.search(r"\*\*【数据范围】\*\*|^## 限制条件$", text, re.M)
    if not marker:
        return
    section = strip_fences(text[marker.end():])
    if re.search(r"(?<![A-Za-z0-9])\d+(?:\.\d+)?[eE][+-]?\d+(?![A-Za-z0-9])", section):
        errors.append("data range uses e notation; write powers of ten in LaTeX, e.g. $2 \\times 10^5$")
    for match in re.finditer(r"(?<![A-Za-z0-9])\d{4,}(?![A-Za-z0-9])", section):
        number = match.group(0)
        if len(number.rstrip("0")) <= 2 and len(number) - len(number.rstrip("0")) >= 3:
            warnings.append(f"large rounded bound {number} in data range; prefer a power of ten such as $10^5$ or $2 \\times 10^5$")


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint an OI problem statement")
    parser.add_argument("statement", type=Path)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--language", default="auto", choices=["auto", "zh-CN", "en", "en-US"])
    parser.add_argument("--multiple-test-cases", action="store_true")
    parser.add_argument("--test-count-variable", default="t")
    args = parser.parse_args()

    text = args.statement.read_text(encoding="utf-8")
    language = "zh-CN"

    errors: list[str] = []
    warnings: list[str] = []

    if not re.search(r"^#\s+\S+\s+.+$", text, re.M):
        errors.append("missing '# <problem-id> <title>' heading")

    required = ZH_REQUIRED
    check_heading_order(text, required, errors)
    check_background(text, language, errors)
    if "## 限制条件" not in text and "【数据范围】" not in text:
        errors.append("missing data-range section (## 限制条件 or 【数据范围】)")

    sample_heading = r"^## 输入输出样例 #1$"
    if not re.search(sample_heading, text, re.M):
        warnings.append("no sample #1 found")
    if "```" not in text:
        warnings.append("sample/code blocks are missing")
    if PLACEHOLDERS.search(text):
        errors.append("statement contains placeholders")
    if "由 ChatGPT" in text or "Translated by ChatGPT" in text:
        warnings.append("statement contains ChatGPT attribution; keep only if requested")

    check_math_percent(text, errors)
    check_zh_typography(text, errors, warnings)
    check_point_table_headers(text, errors)
    check_data_range_notation(text, errors, warnings)
    if args.multiple_test_cases:
        check_multiple_cases(text, language, args.test_count_variable, errors)

    for item in dict.fromkeys(warnings):
        print(f"warning: {item}")
    for item in dict.fromkeys(errors):
        print(f"error: {item}")

    if errors or (args.strict and warnings):
        return 1
    print("statement lint passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
