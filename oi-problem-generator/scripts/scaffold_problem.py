#!/usr/bin/env python3
"""Create a single-problem source scaffold in the final delivery layout.

The scaffold intentionally omits data.zip until run_pipeline.py succeeds.
"""

from __future__ import annotations

import argparse
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from run_pipeline import DEVICE_NAME, load_json, validate_cases
from statement_style import (MULTI_CASE_INTRO, TEMPLATE_FIELD_RE, default_output_root,
                             normalize_statement_text)

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "assets" / "templates"
CHECKER_TEMPLATES = ("float", "unordered_tokens", "constructive")
INVALID_FS_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_folder_name(value: str) -> str:
    value = INVALID_FS_CHARS.sub("_", value).strip().rstrip(".")
    value = re.sub(r"\s+", " ", value)
    if not value or DEVICE_NAME.match(value):
        raise ValueError("problem title does not produce a valid cross-platform folder name")
    return value


def md_list(items: list[Any], empty: str = "无。") -> str:
    vals = [str(x).strip() for x in items if str(x).strip()]
    return "\n".join(f"- {x}" for x in vals) if vals else empty


def render_template(name: str, fields: dict[str, Any]) -> str:
    template = (TEMPLATES / name).read_text(encoding="utf-8")
    # Substitute once so a sample containing a template field remains literal.
    return TEMPLATE_FIELD_RE.sub(lambda m: str(fields[m[1]]), template)


def render_input(st: dict[str, Any]) -> str:
    raw = str(st.get("input_format", "TODO")).strip()
    if not st.get("multiple_test_cases") or re.search(MULTI_CASE_INTRO, raw) or "multiple test cases" in raw.lower():
        return raw
    variable = str(st.get("test_count_variable", "t")).strip() or "t"
    case = str(st.get("case_input_format", "")).strip() or raw
    return ("**本题含有多组数据。**\n\n"
            f"第一行，一个正整数 ${variable}$，表示数据组数。\n\n"
            f"对于每组数据：\n\n{case}")


def render_samples(st: dict[str, Any], legacy: bool) -> tuple[str, list[str]]:
    """Legacy statements explain each sample inline. New ones group explanations under notes."""
    blocks, explanations = [], []
    fence = st.get("sample_fence", "text")
    for i, sample in enumerate(st.get("samples", []), 1):
        blocks.append(f"## 输入输出样例 #{i}")
        for key, label in (("input", "输入"), ("output", "输出")):
            ref = sample.get(f"{key}_ref")
            value = f"参见 {ref}" if ref else str(sample.get(key, "")).replace("\r\n", "\n").rstrip("\n")
            blocks.append(f"### {label} #{i}\n\n```{fence}\n{value}\n```")
        explanation = str(sample.get("explanation", "")).strip()
        if explanation:
            if legacy:
                blocks.append(f"### 样例解释 #{i}\n\n{explanation}")
            else:
                explanations.append(f"**【样例 {i} 解释】**\n\n{explanation}")
    return "\n\n".join(blocks), explanations


def table_row(*cells: Any) -> str:
    return "| " + " | ".join(str(c).replace("|", "\\|").replace("\n", "<br>") for c in cells) + " |"


def subtask_conditions(sub: dict[str, Any]) -> str:
    return "；".join(map(str, sub.get("constraints", []))) or "无额外限制"


def render_scoring(cfg: dict[str, Any], legacy: bool) -> str:
    if not cfg.get("bundled"):
        return "待补充测试点编号表。"
    lines = ["**本题采用捆绑测试。**", ""]
    subtasks = cfg.get("subtasks", [])
    if not subtasks:
        lines.append("待补充子任务分布。")
    elif not legacy:
        lines.extend(["| 子任务编号 | 分值 | 限制条件 |", "|:--:|:--:|:--|"])
    for sub in subtasks:
        sid, score = sub.get("id"), sub.get("score", 0)
        conditions = subtask_conditions(sub)
        lines.append(f"- 子任务 {sid}（{score} 分）：{conditions}。" if legacy
                     else table_row(sid, f"{score} 分", conditions))
    return "\n".join(lines)


def render_statement(spec: dict[str, Any], partial: bool) -> str:
    st = spec.get("statement", {})
    legacy = st.get("layout", "notes-range") != "notes-range"
    samples, notes = render_samples(st, legacy)
    background = str(st.get("background", "")).strip()
    extra = str(st.get("notes", "")).strip() or "无。"
    constraints = st.get("constraints", [])
    scoring = spec.get("partial_scoring", {})
    if legacy:
        notes.append(extra)
        if partial:
            notes.append(render_scoring(scoring, legacy))
        notes.extend(["## 限制条件", md_list(constraints, "- 未设置公开限制。")])
    else:
        if extra != "无。":
            notes.append(extra)
        if notes:
            notes.append("----")
        notes.append("**【数据范围】**")
        custom = str(st.get("data_range_markdown", "")).strip()
        if custom:
            notes.append(custom)
        else:
            limits = "，".join(str(x).strip().rstrip("。；，") for x in constraints if str(x).strip())
            notes.append(f"对于 $100\\%$ 的数据，满足 {limits}。" if limits else "待补充完整数据范围。")
            if partial:
                notes.append(render_scoring(scoring, legacy))

    statement = render_template("statement.md.tpl", {
        "ID": spec.get("id", "PROBLEM_ID"), "TITLE": spec.get("title", "题目标题"),
        "BACKGROUND_SECTION": f"## 题目背景\n\n{background}\n\n" if background else "",
        "DESCRIPTION": st.get("description", "待补充。"),
        "INPUT_FORMAT": render_input(st),
        "OUTPUT_FORMAT": st.get("output_format", "待补充。"),
        "SAMPLES": samples + "\n\n" if samples else "",
        "NOTES": "\n\n".join(notes),
    })
    return normalize_statement_text(statement)


def render_data_table(cases: list[dict[str, Any]]) -> str:
    if not cases:
        return "尚未配置测试点。"
    rows = [
        "| 测试名 | 生成参数 | 规模 | 分布/结构 | 目的 | 针对错误 | 子任务 |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in cases:
        args = " ".join(map(str, c.get("args", []))) or "（无）"
        targets = "；".join(map(str, c.get("targets", []))) or "-"
        subtasks = ", ".join(map(str, c.get("subtasks", []))) or "-"
        rows.append(table_row(c.get("name", ""), f"`{args}`", c.get("scale", ""),
                              c.get("distribution", ""), c.get("purpose", ""), targets, subtasks))
    return "\n".join(rows)


def render_gradient(cases: list[dict[str, Any]]) -> str:
    if not cases:
        return "尚未配置。"
    lines = []
    for i, c in enumerate(cases, 1):
        lines.append(
            f"{i}. **{c.get('name', '')}**：规模为 {c.get('scale', '未说明')}；"
            f"结构/分布为 {c.get('distribution', '未说明')}；目的为 {c.get('purpose', '未说明')}。"
        )
    return "\n".join(lines)


def render_subtasks(cfg: dict[str, Any]) -> str:
    if not cfg.get("enabled", False):
        return "未启用部分分。"
    subs = cfg.get("subtasks", [])
    if not subs:
        return "已启用部分分，但尚未配置子任务。"
    rows = ["| ID | 分值 | 公开限制 | 依赖 | 测试点 |", "|---|---:|---|---|---|"]
    for s in subs:
        rows.append(table_row(s.get("id", ""), s.get("score", 0), subtask_conditions(s),
                              ", ".join(map(str, s.get("depends_on", []))) or "-",
                              ", ".join(map(str, s.get("tests", []))) or "-"))
    rows.append("")
    rows.append(f"总分：{cfg.get('total_score', 100)}。")
    return "\n".join(rows)


def render_info(spec: dict[str, Any], folder_name: str) -> str:
    solution = spec.get("solution", {})
    checker = spec.get("checker", {})
    partial = spec.get("partial_scoring", {})
    data_plan = spec.get("data_plan", {})
    cases = data_plan.get("cases", [])
    if cases and partial.get("enabled"):
        cases = validate_cases(spec)
    return render_template("info.md.tpl", {
        "ADAPTATION": "\n".join([
            "### 改编说明", "",
            *[f"- {label}：{spec['adaptation'].get(key, '未记录')}"
              for key, label in [("source", "来源"), ("learning_goal", "教学目标"),
                                 ("preserved_core", "保留核心"), ("changes", "主要变化"),
                                 ("algorithm_impact", "算法影响")]],
        ]) if spec.get("adaptation") else "",
        "ID": spec.get("id", "PROBLEM_ID"),
        "TITLE": spec.get("title", "Problem Title"),
        "FOLDER_NAME": folder_name,
        "TIME_LIMIT_MS": spec.get("time_limit_ms", "未设置"),
        "MEMORY_LIMIT_MB": spec.get("memory_limit_mb", "未设置"),
        "CPP_STANDARD": spec.get("cpp_standard", "gnu++17"),
        "CHECKER_MODE": checker.get("mode", "standard"),
        "PARTIAL_SCORING": "启用" if partial.get("enabled", False) else "未启用",
        "SOLUTION_SUMMARY": solution.get("summary", "待补充：算法概述。"),
        "SOLUTION_PROOF": solution.get("proof", "待补充：正确性要点。"),
        "SOLUTION_COMPLEXITY": solution.get("complexity", "待补充：时间与空间复杂度。"),
        "IMPLEMENTATION_NOTES": md_list(solution.get("implementation_notes", [])),
        "LIMIT_RATIONALE": spec.get("limit_rationale", "待补充：标程最坏情况运行时间、内存估计，以及当前限制为何足够但不过宽。"),
        "GLOBAL_SEED": data_plan.get("global_seed", 1),
        "TEST_NAMING": data_plan.get("naming", "未说明"),
        "DATA_CASES_TABLE": render_data_table(cases),
        "DATA_GRADIENT": render_gradient(cases),
        "CORNER_CASES": md_list(data_plan.get("corner_cases", [])),
        "WRONG_SOLUTIONS": md_list(data_plan.get("wrong_solutions", [])),
        "VALIDATOR_CHECKS": md_list(spec.get("validator_checks", [])),
        "CHECKER_DESCRIPTION": checker.get("description", "使用标准精确输出比较。"),
        "SUBTASKS": render_subtasks(partial),
        "ASSUMPTIONS": md_list(spec.get("assumptions", [])),
        "UNRESOLVED_ISSUES": md_list(spec.get("unresolved_issues", [])),
    })


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a final-layout problem source scaffold")
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--out-root", type=Path, help="Output root. Defaults to the current work directory, or Desktop when the current directory is unsuitable.")
    parser.add_argument("--folder-name")
    parser.add_argument("--std", type=Path)
    parser.add_argument("--gen", type=Path)
    parser.add_argument("--val", type=Path)
    checker_group = parser.add_mutually_exclusive_group()
    checker_group.add_argument("--checker", type=Path)
    checker_group.add_argument("--checker-template", choices=CHECKER_TEMPLATES)
    parser.add_argument("--force", action="store_true",
                        help="Replace scaffold files only. Refuse directories containing other files.")
    args = parser.parse_args()

    spec = load_json(args.spec)
    folder_name = sanitize_folder_name(
        args.folder_name or str(spec.get("folder_name") or spec.get("title") or spec.get("id") or "problem")
    )
    out_root = args.out_root.expanduser().resolve() if args.out_root else default_output_root()
    out = out_root / folder_name
    sources = {f"{name}.cpp": getattr(args, name) or TEMPLATES / f"{name}.cpp"
               for name in ("std", "gen", "val")}
    checker_mode = str(spec.get("checker", {}).get("mode", "standard"))
    if checker_mode == "standard" and (args.checker or args.checker_template):
        raise SystemExit("a checker was supplied, but spec checker mode is standard")
    if args.checker:
        sources["checker.cpp"] = args.checker
    elif checker_mode != "standard":
        mode = args.checker_template or checker_mode
        template = mode if mode in CHECKER_TEMPLATES else "constructive"
        sources["checker.cpp"] = TEMPLATES / "checkers" / f"{template}.cpp"

    if out.is_symlink() or out.resolve() != out:
        raise SystemExit(f"output directory must not be a link: {out}")
    if out.exists():
        expected = {"problem.md", "info.md", *sources}
        for item in out.iterdir():
            if not args.force:
                raise SystemExit(f"output directory is not empty: {out}")
            if item.name not in expected or item.is_symlink() or not item.is_file():
                raise SystemExit(f"refusing to overwrite a non-scaffold entry: {item}")

    # Finish rendering and reading every input before replacing any existing file.
    out_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_root) as temp:
        staged = Path(temp)
        partial = bool(spec.get("partial_scoring", {}).get("enabled", False))
        (staged / "problem.md").write_text(render_statement(spec, partial), encoding="utf-8")
        (staged / "info.md").write_text(render_info(spec, folder_name), encoding="utf-8")
        for name, source in sources.items():
            shutil.copy2(source, staged / name)
        out.mkdir(exist_ok=True)
        for item in list(staged.iterdir()):
            item.replace(out / item.name)

    print(out)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
