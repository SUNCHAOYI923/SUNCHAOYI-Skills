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
from statement_style import MULTI_CASE_INTRO, default_output_root, normalize_statement_text

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "assets" / "templates"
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


def render_statement(spec: dict[str, Any], partial: bool) -> str:
    language = "zh-CN"
    st = spec.get("statement", {})
    notes_range_layout = st.get("layout", "notes-range") == "notes-range"
    fence = st.get("sample_fence", "text")
    headings = {
        "background": "题目背景",
        "description": "题目描述",
        "input": "输入格式",
        "output": "输出格式",
        "sample_group": "输入输出样例",
        "sample_input": "输入",
        "sample_output": "输出",
        "sample_explanation": "样例解释",
        "notes": "说明/提示",
        "constraints": "限制条件",
        "subtasks": "子任务",
    }

    samples: list[str] = []
    for i, sample in enumerate(st.get("samples", []), 1):
        group_heading = f"## {headings['sample_group']} #{i}"
        block = [
            group_heading,
            "",
            f"### {headings['sample_input']} #{i}",
            "",
            f"```{fence}",
            (f"参见 {sample['input_ref']}" if sample.get("input_ref") else str(sample.get("input", "")).rstrip("\n")),
            "```",
            "",
            f"### {headings['sample_output']} #{i}",
            "",
            f"```{fence}",
            (f"参见 {sample['output_ref']}" if sample.get("output_ref") else str(sample.get("output", "")).rstrip("\n")),
            "```",
            "",
        ]
        explanation = str(sample.get("explanation", "")).strip()
        if explanation and not notes_range_layout:
            block.extend([f"### {headings['sample_explanation']} #{i}", "", explanation, ""])
        samples.append("\n".join(block))

    notes = str(st.get("notes", "")).strip() or "无。"
    if notes_range_layout:
        explanations = [
            f"**【样例 {i} 解释】**\n\n{sample['explanation'].strip()}"
            for i, sample in enumerate(st.get("samples", []), 1)
            if str(sample.get("explanation", "")).strip()
        ]
        notes = "\n\n".join(explanations + ([notes] if notes != "无。" else []))
    partial_cfg = spec.get("partial_scoring", {})
    data_range = str(st.get("data_range_markdown", "")).strip()
    if notes_range_layout and not data_range:
        items = [str(x).strip().rstrip("。；，") for x in st.get("constraints", []) if str(x).strip()]
        data_range = ("对于 $100\\%$ 的数据，满足 " + "，".join(items) + "。") if items else "待补充完整数据范围。"
        if partial:
            subtasks = partial_cfg.get("subtasks", [])
            if partial_cfg.get("bundled", False):
                data_range += "\n\n**本题采用捆绑测试。**"
                if subtasks:
                    rows = ["| 子任务编号 | 分值 | 限制条件 |", "|:--:|:--:|:--|"]
                    for sub in subtasks:
                        conditions = "；".join(map(str, sub.get("constraints", []))) or "无额外限制"
                        rows.append(f"| {sub.get('id')} | {sub.get('score', 0)} 分 | {conditions} |")
                    data_range += "\n\n" + "\n".join(rows)
                else:
                    data_range += "\n\n待补充子任务分布。"
            else:
                data_range += "\n\n待补充测试点编号表。"
    if partial and not notes_range_layout:
        if partial_cfg.get("bundled", False):
            subtasks = partial_cfg.get("subtasks", [])
            lines = ["**本题采用捆绑测试。**", ""]
            if subtasks:
                for sub in subtasks:
                    constraints = "；".join(map(str, sub.get("constraints", []))) or "无额外限制"
                    lines.append(f"- 子任务 {sub.get('id')}（{sub.get('score', 0)} 分）：{constraints}。")
            else:
                lines.append("待补充子任务分布。")
        else:
            lines = ["待补充测试点编号表。"]
        notes += "\n\n" + "\n".join(lines)
    if notes_range_layout and data_range:
        notes = (notes + "\n\n----\n\n" if notes else "") + "**【数据范围】**\n\n" + data_range

    background = str(st.get("background", "")).strip()
    background_section = f"## {headings['background']}\n\n{background}\n\n" if background else ""
    description = str(st.get("description", "待补充。"))
    constraints = md_list(st.get("constraints", []), "- 未设置公开限制。")

    raw_input_format = str(st.get("input_format", "TODO")).strip()
    if bool(st.get("multiple_test_cases", False)):
        variable = str(st.get("test_count_variable", "t")).strip() or "t"
        case_format = str(st.get("case_input_format", "")).strip() or raw_input_format
        canonical = (
            "**本题含有多组数据。**\n\n"
            f"第一行，一个正整数 ${variable}$，表示数据组数。\n\n"
            "对于每组数据："
        )
        if re.search(MULTI_CASE_INTRO, raw_input_format) or "multiple test cases" in raw_input_format.lower():
            input_format = raw_input_format
        else:
            input_format = canonical + "\n\n" + case_format
    else:
        input_format = raw_input_format

    sample_text = "\n".join(samples)
    constraints_section = "" if notes_range_layout and data_range else f"## {headings['constraints']}\n\n{constraints}\n"
    statement = (
        f"# {spec.get('id', 'PROBLEM_ID')} {spec.get('title', '题目标题')}\n\n"
        f"{background_section}"
        f"## {headings['description']}\n\n{description}\n\n"
        f"## {headings['input']}\n\n{input_format}\n\n"
        f"## {headings['output']}\n\n{st.get('output_format', '待补充。')}\n\n"
        f"{sample_text}"
        f"\n## {headings['notes']}\n\n{notes}\n\n"
        f"{constraints_section}"
    )
    return normalize_statement_text(statement, language)


def escape_table_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", "<br>")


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
        rows.append(
            "| " + " | ".join(
                escape_table_cell(x)
                for x in [
                    c.get("name", ""),
                    f"`{args}`",
                    c.get("scale", ""),
                    c.get("distribution", ""),
                    c.get("purpose", ""),
                    targets,
                    subtasks,
                ]
            ) + " |"
        )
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
        rows.append(
            "| " + " | ".join(
                escape_table_cell(x)
                for x in [
                    s.get("id", ""),
                    s.get("score", 0),
                    "；".join(map(str, s.get("constraints", []))) or "无额外限制",
                    ", ".join(map(str, s.get("depends_on", []))) or "-",
                    ", ".join(map(str, s.get("tests", []))) or "-",
                ]
            ) + " |"
        )
    rows.append("")
    rows.append(f"总分：{cfg.get('total_score', 100)}。")
    return "\n".join(rows)


def render_info(spec: dict[str, Any], folder_name: str) -> str:
    template = (TEMPLATES / "info.md.tpl").read_text(encoding="utf-8")
    solution = spec.get("solution", {})
    checker = spec.get("checker", {})
    partial = spec.get("partial_scoring", {})
    data_plan = spec.get("data_plan", {})
    cases = data_plan.get("cases", [])
    if cases and partial.get("enabled"):
        cases = validate_cases(spec)
    replacements = {
        "{{ADAPTATION}}": "\n".join([
            "### 改编说明", "",
            *[f"- {label}：{escape_table_cell(spec['adaptation'].get(key, '未记录'))}"
              for key, label in [("source", "来源"), ("learning_goal", "教学目标"),
                                 ("preserved_core", "保留核心"), ("changes", "主要变化"),
                                 ("algorithm_impact", "算法影响")]],
        ]) if spec.get("adaptation") else "",
        "{{ID}}": str(spec.get("id", "PROBLEM_ID")),
        "{{TITLE}}": str(spec.get("title", "Problem Title")),
        "{{FOLDER_NAME}}": folder_name,
        "{{TIME_LIMIT_MS}}": str(spec.get("time_limit_ms", "未设置")),
        "{{MEMORY_LIMIT_MB}}": str(spec.get("memory_limit_mb", "未设置")),
        "{{CPP_STANDARD}}": str(spec.get("cpp_standard", "gnu++17")),
        "{{CHECKER_MODE}}": str(checker.get("mode", "standard")),
        "{{PARTIAL_SCORING}}": "启用" if partial.get("enabled", False) else "未启用",
        "{{SOLUTION_SUMMARY}}": str(solution.get("summary", "待补充：算法概述。")),
        "{{SOLUTION_PROOF}}": str(solution.get("proof", "待补充：正确性要点。")),
        "{{SOLUTION_COMPLEXITY}}": str(solution.get("complexity", "待补充：时间与空间复杂度。")),
        "{{IMPLEMENTATION_NOTES}}": md_list(solution.get("implementation_notes", [])),
        "{{LIMIT_RATIONALE}}": str(spec.get("limit_rationale", "待补充：标程最坏情况运行时间、内存估计，以及当前限制为何足够但不过宽。")),
        "{{GLOBAL_SEED}}": str(data_plan.get("global_seed", 1)),
        "{{TEST_NAMING}}": str(data_plan.get("naming", "未说明")),
        "{{DATA_CASES_TABLE}}": render_data_table(cases),
        "{{DATA_GRADIENT}}": render_gradient(cases),
        "{{CORNER_CASES}}": md_list(data_plan.get("corner_cases", [])),
        "{{WRONG_SOLUTIONS}}": md_list(data_plan.get("wrong_solutions", [])),
        "{{VALIDATOR_CHECKS}}": md_list(spec.get("validator_checks", [])),
        "{{CHECKER_DESCRIPTION}}": str(checker.get("description", "使用标准精确输出比较。")),
        "{{SUBTASKS}}": render_subtasks(partial),
        "{{ASSUMPTIONS}}": md_list(spec.get("assumptions", [])),
        "{{UNRESOLVED_ISSUES}}": md_list(spec.get("unresolved_issues", [])),
    }
    for key, value in replacements.items():
        template = template.replace(key, value)
    return template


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
    checker_group.add_argument("--checker-template", choices=["float", "unordered_tokens", "constructive"])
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
    elif checker_mode != "standard" or args.checker_template:
        template_mode = args.checker_template or checker_mode
        mapping = {
            "float": "float.cpp",
            "unordered_tokens": "unordered_tokens.cpp",
            "constructive": "constructive.cpp",
            "custom": "constructive.cpp",
        }
        template = mapping.get(template_mode, "constructive.cpp")
        sources["checker.cpp"] = TEMPLATES / "checkers" / template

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
