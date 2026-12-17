#!/usr/bin/env python3
"""Verify the exact final single-problem delivery layout."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from run_pipeline import compile_cpp, load_json, sha256_file, validate_case_names, validate_cases

PLACEHOLDER = re.compile(r"\b(?:TODO|TBD|FIXME)\b|待实现|待补充|PROBLEM_ID|Problem Title", re.I)
REQUIRED = {"problem.md", "data.zip", "std.cpp", "gen.cpp", "val.cpp", "info.md"}
OPTIONAL = {"checker.cpp"}
INFO_HEADINGS = [
    "## 基本信息",
    "## 标准解法",
    "## 时空限制依据",
    "## 数据生成总览",
    "## 数据梯度与结构分布",
    "## 边界情况",
    "## 重点针对的错误做法",
    "## 校验器检查项",
    "## 自定义判题说明",
    "## 部分分配置",
    "## 数据复现方式",
]


def verify_statement_samples(statement: str, spec: dict[str, Any], problem_dir: Path) -> list[str]:
    """Catch manuscript examples that diverge from the authored JSON examples."""
    errors: list[str] = []
    samples = spec.get("statement", {}).get("samples", [])
    if not isinstance(samples, list):
        return ["spec.statement.samples must be a list"]
    headings = re.findall(r"^## 输入输出样例 #(\d+)\s*$", statement, re.M)
    expected = [str(i) for i in range(1, len(samples) + 1)]
    if headings != expected:
        errors.append(f"statement sample headings {headings} do not match spec samples {expected}")
    for index, sample in enumerate(samples, 1):
        if not isinstance(sample, dict):
            errors.append(f"spec sample #{index} must be an object")
            continue
        group = re.search(rf"^## 输入输出样例 #{index}\s*$\n(.*?)(?=^## |\Z)", statement, re.M | re.S)
        if not group:
            continue
        for label, key in [("输入", "input"), ("输出", "output")]:
            # Keep the opening fence on its own line so an empty first data line survives.
            block = re.search(rf"^### {label} #{index}[ \t]*\n(?:[ \t]*\n)*[ \t]*```[^`\n]*\n(.*?)^```[ \t]*$",
                              group.group(1), re.M | re.S)
            if not block:
                errors.append(f"statement sample #{index} is missing its {label} text block")
                continue
            actual = block.group(1).replace("\r\n", "\n").rstrip("\n")
            authored = sample.get(key)
            reference = sample.get(f"{key}_ref")
            if reference is not None:
                if actual != f"参见 {reference}":
                    errors.append(f"statement sample #{index} {label} reference differs from spec")
                    continue
                parts = reference.split("/") if isinstance(reference, str) else []
                if len(parts) != 2 or any(not p or p in {".", ".."} or "\\" in p for p in parts):
                    errors.append(f"unsafe sample reference: {reference}")
                    continue
                archive = problem_dir / f"{parts[0]}.zip"
                try:
                    with zipfile.ZipFile(archive) as zf:
                        actual = zf.read(parts[1]).decode("utf-8").replace("\r\n", "\n").rstrip("\n")
                except (OSError, KeyError, UnicodeError, zipfile.BadZipFile) as exc:
                    errors.append(f"statement sample #{index} {label} archive error: {exc}")
                    continue
            if not isinstance(authored, str) or actual != authored.replace("\r\n", "\n").rstrip("\n"):
                errors.append(f"statement sample #{index} {label} differs from spec")
    return errors


def inspect_data_zip(path: Path) -> tuple[list[str], list[str], dict[str, Any] | None]:
    errors: list[str] = []
    warnings: list[str] = []
    manifest: dict[str, Any] | None = None
    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
            if not names:
                return ["data.zip is empty"], warnings, None
            for entry in zf.infolist():
                if entry.filename.endswith((".in", ".ans", ".out")) and entry.file_size == 0:
                    errors.append(f"empty test file in data.zip: {entry.filename}")
            if len(names) != len(set(names)):
                errors.append("data.zip contains duplicate entry names")
            for name in names:
                p = Path(name)
                if p.is_absolute() or ".." in p.parts or "\\" in name or "/" in name:
                    errors.append(f"unsafe path in data.zip: {name}")
            if "manifest.json" not in names:
                numbered = {n for n in names if re.fullmatch(r"[1-9][0-9]*\.(?:in|out)", n)}
                if numbered != set(names):
                    errors.append("data.zip has neither a manifest nor only numbered .in/.out pairs")
                else:
                    count = len(names) // 2
                    expected = {f"{i}.{ext}" for i in range(1, count + 1) for ext in ("in", "out")}
                    if set(names) != expected:
                        errors.append("data.zip numbered input/output pairs are incomplete")
                if zf.testzip() is not None:
                    errors.append("data.zip failed CRC verification")
                return errors, warnings, None
            else:
                try:
                    parsed = json.loads(zf.read("manifest.json").decode("utf-8"))
                    if isinstance(parsed, dict):
                        manifest = parsed
                    else:
                        errors.append("data.zip manifest root is not an object")
                except Exception as exc:
                    errors.append(f"invalid data.zip manifest: {exc}")
            inputs = {Path(n).stem for n in names if n.endswith(".in") and "/" not in n}
            answers = {Path(n).stem for n in names if n.endswith(".ans") and "/" not in n}
            if not inputs:
                errors.append("data.zip contains no root-level .in files")
            if inputs != answers:
                if inputs - answers:
                    errors.append(f"inputs missing answers: {sorted(inputs - answers)}")
                if answers - inputs:
                    errors.append(f"answers missing inputs: {sorted(answers - inputs)}")
            unexpected = [n for n in names if n != "manifest.json" and not (n.endswith(".in") or n.endswith(".ans"))]
            if unexpected:
                warnings.append(f"unexpected entries in data.zip: {unexpected}")
            if manifest is not None:
                cases = manifest.get("cases", [])
                if not isinstance(cases, list) or any(not isinstance(c, dict) for c in cases):
                    errors.append("manifest cases must be a list of objects")
                    return errors, warnings, None
                case_names = [str(c.get("name", "")) for c in cases]
                try:
                    validate_case_names(case_names)
                except ValueError as exc:
                    errors.append(f"manifest: {exc}")
                manifest_names = set(case_names)
                if manifest.get("case_count") != len(cases):
                    errors.append("manifest case_count does not match cases length")
                if manifest_names != inputs:
                    errors.append("manifest case names do not match .in/.ans pairs")
                for c in cases:
                    name = str(c.get("name", ""))
                    in_name, ans_name = f"{name}.in", f"{name}.ans"
                    if in_name in names:
                        raw = zf.read(in_name)
                        if hashlib.sha256(raw).hexdigest() != c.get("input_sha256"):
                            errors.append(f"input checksum mismatch for {name}")
                        if len(raw) != c.get("input_bytes"):
                            errors.append(f"input size mismatch for {name}")
                    if ans_name in names:
                        raw = zf.read(ans_name)
                        if hashlib.sha256(raw).hexdigest() != c.get("answer_sha256"):
                            errors.append(f"answer checksum mismatch for {name}")
                        if len(raw) != c.get("answer_bytes"):
                            errors.append(f"answer size mismatch for {name}")
    except (OSError, zipfile.BadZipFile) as exc:
        errors.append(f"data.zip is not a valid ZIP archive: {exc}")
    return errors, warnings, manifest


def verify_sources(root: Path, hashes: dict[str, str]) -> list[str]:
    expected = {"std.cpp", "gen.cpp", "val.cpp"}
    if (root / "checker.cpp").is_file():
        expected.add("checker.cpp")
    if set(hashes) != expected:
        return ["data.zip source file list differs from the current package"]
    return [f"data.zip is stale relative to {name}" for name in sorted(expected)
            if not (root / name).is_file() or hashes[name] != sha256_file(root / name)]


def verify_numbered_answers(path: Path, root: Path, spec: dict[str, Any],
                            manifest: dict[str, Any] | None = None) -> list[str]:
    """Recompute each numbered answer from the current standard solution."""
    errors: list[str] = []
    cases = spec.get("data_plan", {}).get("cases", [])
    original = {case["name"]: case for case in manifest["cases"]} if manifest else {}
    with tempfile.TemporaryDirectory(prefix="oi-numbered-verify-") as temp:
        exe = Path(temp) / ("std.exe" if sys.platform == "win32" else "std")
        standard = str(spec.get("cpp_standard", "gnu++17"))
        try:
            compile_cpp(root / "std.cpp", exe, None, standard)
        except (OSError, RuntimeError) as exc:
            return [f"cannot compile std.cpp for numbered ZIP verification: {exc}"]
        with zipfile.ZipFile(path) as zf:
            if len(zf.namelist()) != 2 * len(cases):
                errors.append("numbered data.zip test count differs from spec")
            for i, case in enumerate(cases, 1):
                try:
                    inp, expected = zf.read(f"{i}.in"), zf.read(f"{i}.out")
                except KeyError:
                    errors.append(f"numbered data.zip lacks test {i}")
                    continue
                if manifest:
                    name = str(case["name"])
                    record = original.get(name)
                    if (not record or hashlib.sha256(inp).hexdigest() != record["input_sha256"]
                            or hashlib.sha256(expected).hexdigest() != record["answer_sha256"]):
                        errors.append(f"numbered test {i} differs from pipeline case {name}")
                try:
                    actual = subprocess.run([str(exe)], input=inp, capture_output=True, timeout=30)
                except subprocess.TimeoutExpired:
                    errors.append(f"std.cpp timed out at numbered test {i}")
                    continue
                if actual.returncode or actual.stdout.split() != expected.split():
                    errors.append(f"numbered data.zip answer differs from std.cpp at test {i}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a final-layout problem package")
    parser.add_argument("problem_dir", type=Path)
    parser.add_argument("--spec", type=Path)
    parser.add_argument("--pipeline-zip", type=Path,
                        help="Original pipeline ZIP for byte and ordering checks on a numbered ZIP")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    root = args.problem_dir.resolve()
    errors: list[str] = []
    warnings: list[str] = []

    if not root.is_dir():
        raise SystemExit(f"not a directory: {root}")
    actual_files = {p.name for p in root.iterdir() if p.is_file()}
    actual_dirs = {p.name for p in root.iterdir() if p.is_dir()}
    for name in sorted(REQUIRED - actual_files):
        errors.append(f"missing required file: {name}")
    problem_text = (root / "problem.md").read_text(encoding="utf-8") if (root / "problem.md").is_file() else ""
    sample_archives = {f"{name}.zip" for name in re.findall(r"参见 ([A-Za-z0-9_-]+)/[A-Za-z0-9_.-]+\.(?:in|ans)", problem_text)}
    unexpected = actual_files - REQUIRED - OPTIONAL - sample_archives
    if unexpected:
        errors.append(f"unexpected files in final directory: {sorted(unexpected)}")
    if actual_dirs:
        errors.append(f"unexpected directories in final directory: {sorted(actual_dirs)}")

    spec: dict[str, Any] | None = None
    cases = []
    if args.spec:
        try:
            spec = load_json(args.spec)
            cases = validate_cases(spec)
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
    if spec is not None:
        checker_mode = str(spec.get("checker", {}).get("mode", "standard"))
        has_checker = "checker.cpp" in actual_files
        if checker_mode == "standard" and has_checker:
            errors.append("checker.cpp exists although spec uses standard checker")
        if checker_mode != "standard" and not has_checker:
            errors.append(f"checker mode is {checker_mode}, but checker.cpp is missing")

    problem = root / "problem.md"
    if problem.is_file():
        if spec is not None:
            errors.extend(verify_statement_samples(problem_text, spec, root))
        lint_cmd = [sys.executable, str(Path(__file__).with_name("lint_statement.py")), str(problem)]
        if spec is not None:
            language = str(spec.get("language", "zh-CN"))
            lint_cmd.extend(["--language", language])
            statement_cfg = spec.get("statement", {})
            if bool(statement_cfg.get("multiple_test_cases", False)):
                lint_cmd.append("--multiple-test-cases")
                lint_cmd.extend(["--test-count-variable", str(statement_cfg.get("test_count_variable", "t"))])
        lint = subprocess.run(
            lint_cmd,
            text=True,
            capture_output=True,
        )
        if lint.returncode != 0:
            errors.append("statement linter failed:\n" + lint.stdout.strip())
        else:
            for line in lint.stdout.splitlines():
                if line.startswith("warning:"):
                    warnings.append(line.removeprefix("warning:").strip())

    for name in ["problem.md", "info.md", "std.cpp", "gen.cpp", "val.cpp", "checker.cpp"]:
        path = root / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if PLACEHOLDER.search(text) or (name.endswith(".md") and re.search(r"\{\{[A-Z][A-Z_0-9]*\}\}", text)):
            errors.append(f"placeholder found in {name}")

    info_path = root / "info.md"
    if info_path.is_file():
        info = info_path.read_text(encoding="utf-8", errors="replace")
        last = -1
        for heading in INFO_HEADINGS:
            pos = info.find(heading)
            if pos < 0:
                errors.append(f"info.md missing section: {heading}")
            elif pos < last:
                errors.append("info.md sections are not in the expected order")
            last = max(last, pos)
        if "## 已生成数据包" not in info and "## 已生成压缩包" not in info:
            errors.append("info.md missing generated-archive section")
        if "尚未生成。" in info:
            errors.append("info.md still says data.zip has not been generated")
        zip_path = root / "data.zip"
        if zip_path.is_file():
            digest = sha256_file(zip_path)
            if digest not in info:
                errors.append("info.md does not contain the current data.zip SHA-256")
        for name in sample_archives:
            sample_path = root / name
            if not sample_path.is_file():
                errors.append(f"missing sample archive: {name}")
            elif sha256_file(sample_path) not in info:
                errors.append(f"info.md does not contain the current {name} SHA-256")

    manifest: dict[str, Any] | None = None
    zip_path = root / "data.zip"
    if zip_path.is_file():
        zip_errors, zip_warnings, manifest = inspect_data_zip(zip_path)
        errors.extend(zip_errors)
        warnings.extend(zip_warnings)
        if manifest is not None and args.pipeline_zip:
            errors.append("--pipeline-zip is only for numbered .in/.out deliveries")
        if manifest is None and not zip_errors:
            if spec is None:
                warnings.append("numbered data.zip requires --spec to verify test count and answers")
            elif not errors:
                if args.pipeline_zip:
                    original_errors, original_warnings, manifest = inspect_data_zip(args.pipeline_zip)
                    errors.extend(original_errors + original_warnings)
                    if manifest is None:
                        errors.append("--pipeline-zip must contain the original manifest.json")
                if not errors:
                    errors.extend(verify_numbered_answers(zip_path, root, spec, manifest))

    if manifest is not None:
        source_hashes = manifest.get("source_sha256")
        if not isinstance(source_hashes, dict):
            warnings.append("data.zip does not record source hashes; rerun the pipeline to verify freshness")
        else:
            errors.extend(verify_sources(root, source_hashes))
        if spec is not None:
            if manifest.get("spec_sha256") is None:
                warnings.append("data.zip does not record the spec hash; rerun the pipeline to verify freshness")
            elif manifest["spec_sha256"] != sha256_file(args.spec):
                errors.append("data.zip is stale relative to the work spec")

    if spec is not None and manifest is not None:
        expected_cases = {str(c["name"]): c for c in cases}
        actual_names = {str(c.get("name", "")) for c in manifest.get("cases", [])}
        if expected_cases.keys() != actual_names:
            errors.append("data.zip cases do not match spec.data_plan.cases")
        for case in manifest.get("cases", []):
            name = str(case.get("name", ""))
            if name in expected_cases and {str(x) for x in case.get("subtasks", [])} != \
                    {str(x) for x in expected_cases[name].get("subtasks", [])}:
                errors.append(f"data.zip subtask IDs differ from spec for {name}")
        if str(manifest.get("checker_mode")) != str(spec.get("checker", {}).get("mode", "standard")):
            errors.append("data.zip checker mode does not match spec")

    for w in dict.fromkeys(warnings):
        print("warning:", w)
    for e in dict.fromkeys(errors):
        print("error:", e)
    if errors or (args.strict and warnings):
        return 1
    print("package verification passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
