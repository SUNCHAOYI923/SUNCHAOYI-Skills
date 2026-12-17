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

from lint_statement import lint_statement
from run_pipeline import (compile_cpp, load_json, sha256_file, validate_case_names,
                          validate_cases, validate_checker)
from statement_style import COMMON_PLACEHOLDER_RE, FENCE_RE, PLACEHOLDER_RE

SAMPLE_REFERENCE = re.compile(r"参见 ([A-Za-z0-9_-]+)/[A-Za-z0-9_.-]+\.(?:in|ans)")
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


def sample_sections(statement: str) -> list[tuple[str, dict[str, str]]]:
    """Read headings only from prose. Preserve the contents of each following fence."""
    parts = FENCE_RE.split(statement)
    sections = []
    number = None
    for i in range(0, len(parts), 2):
        prose = parts[i]
        for title in re.findall(r"^## (.+)$", prose, re.M):
            heading = re.fullmatch(r"输入输出样例 #(\d+)\s*", title)
            number = heading[1] if heading else None
            if number:
                blocks = {}
                sections.append((number, blocks))
        if not number or i + 1 == len(parts):
            continue
        label = re.search(r"^### (输入|输出) #(\d+)\s*\Z", prose, re.M)
        if label and label[2] == number:
            body = parts[i + 1].partition("\n")[2].rpartition("\n")[0]
            blocks[label[1]] = body.replace("\r\n", "\n").rstrip("\n")
    return sections


def verify_statement_samples(statement: str, spec: dict[str, Any], problem_dir: Path) -> list[str]:
    """Catch manuscript examples that diverge from the authored JSON examples."""
    errors: list[str] = []
    samples = spec.get("statement", {}).get("samples", [])
    if not isinstance(samples, list):
        return ["spec.statement.samples must be a list"]
    sections = sample_sections(statement)
    headings = [index for index, _ in sections]
    expected = [str(i) for i in range(1, len(samples) + 1)]
    if headings != expected:
        return [f"statement sample headings {headings} do not match spec samples {expected}"]
    for (index, blocks), sample in zip(sections, samples):
        if not isinstance(sample, dict):
            errors.append(f"spec sample #{index} must be an object")
            continue
        for label, key in (("输入", "input"), ("输出", "output")):
            if label not in blocks:
                errors.append(f"statement sample #{index} is missing its {label} text block")
                continue
            actual = blocks[label]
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


def inspect_manifest(zf: zipfile.ZipFile, names: set[str]) -> tuple[list[str], list[str], dict[str, Any] | None]:
    """Check pair membership and digests without extracting archive paths."""
    try:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
    except ValueError as exc:
        return [f"invalid data.zip manifest: {exc}"], [], None
    if not isinstance(manifest, dict):
        return ["data.zip manifest root is not an object"], [], None
    cases = manifest.get("cases", [])
    if not isinstance(cases, list) or any(not isinstance(c, dict) for c in cases):
        return ["manifest cases must be a list of objects"], [], None

    errors, warnings = [], []
    case_names = [str(c.get("name", "")) for c in cases]
    try:
        validate_case_names(case_names)
    except ValueError as exc:
        errors.append(f"manifest: {exc}")
    if manifest.get("case_count") != len(cases):
        errors.append("manifest case_count does not match cases length")

    inputs = {n.removesuffix(".in") for n in names if n.endswith(".in")}
    answers = {n.removesuffix(".ans") for n in names if n.endswith(".ans")}
    if not inputs:
        errors.append("data.zip contains no root-level .in files")
    if inputs - answers:
        errors.append(f"inputs missing answers: {sorted(inputs - answers)}")
    if answers - inputs:
        errors.append(f"answers missing inputs: {sorted(answers - inputs)}")
    if set(case_names) != inputs:
        errors.append("manifest case names do not match .in/.ans pairs")
    unexpected = sorted(n for n in names if n != "manifest.json" and not n.endswith((".in", ".ans")))
    if unexpected:
        warnings.append(f"unexpected entries in data.zip: {unexpected}")

    for name, case in zip(case_names, cases):
        for suffix, kind in ((".in", "input"), (".ans", "answer")):
            if name + suffix not in names:
                continue
            raw = zf.read(name + suffix)
            if hashlib.sha256(raw).hexdigest() != case.get(f"{kind}_sha256"):
                errors.append(f"{kind} checksum mismatch for {name}")
            if len(raw) != case.get(f"{kind}_bytes"):
                errors.append(f"{kind} size mismatch for {name}")
    return errors, warnings, manifest


def inspect_data_zip(path: Path) -> tuple[list[str], list[str], dict[str, Any] | None]:
    """A missing manifest is valid only for a nonempty, contiguous numbered archive."""
    errors = []
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if not names:
                return ["data.zip is empty"], [], None
            if len(names) != len(zf.infolist()):
                errors.append("data.zip contains duplicate entry names")
            for entry in zf.infolist():
                name = entry.filename
                if "/" in name or "\\" in name or name == ".." or Path(name).is_absolute():
                    errors.append(f"unsafe path in data.zip: {name}")
                if name.endswith((".in", ".ans", ".out")) and entry.file_size == 0:
                    errors.append(f"empty test file in data.zip: {name}")
            if "manifest.json" in names:
                issues, warnings, manifest = inspect_manifest(zf, names)
                return errors + issues, warnings, manifest

            if any(not re.fullmatch(r"[1-9][0-9]*\.(?:in|out)", n) for n in names):
                errors.append("data.zip has neither a manifest nor only numbered .in/.out pairs")
            elif names != {f"{i}.{ext}" for i in range(1, len(names) // 2 + 1) for ext in ("in", "out")}:
                errors.append("data.zip numbered input/output pairs are incomplete")
            if zf.testzip() is not None:
                errors.append("data.zip failed CRC verification")
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        errors.append(f"data.zip is not a valid ZIP archive: {exc}")
    return errors, [], None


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


def verify_info(root: Path, info: str, archives: set[str]) -> list[str]:
    errors = []
    if PLACEHOLDER_RE.search(info):
        errors.append("placeholder found in info.md")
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
    for name in sorted(archives):
        archive = root / name
        if archive.is_file() and sha256_file(archive) not in info:
            errors.append(f"info.md does not contain the current {name} SHA-256")
    return errors


def verify_layout(root: Path, spec: dict[str, Any] | None) -> tuple[list[str], list[str]]:
    entries = list(root.iterdir())
    files = {p.name for p in entries if p.is_file()}
    dirs = sorted(p.name for p in entries if p.is_dir())
    errors = [f"missing required file: {name}" for name in sorted(REQUIRED - files)]
    warnings = []
    sample_archives = set()

    if "problem.md" in files:
        text = (root / "problem.md").read_text(encoding="utf-8")
        sample_archives = {f"{name}.zip" for name in SAMPLE_REFERENCE.findall(text)}
        if spec is not None:
            errors.extend(verify_statement_samples(text, spec, root))
        cfg = (spec or {}).get("statement", {})
        issues, warnings = lint_statement(text, multiple_test_cases=cfg.get("multiple_test_cases", False),
                                          test_count_variable=str(cfg.get("test_count_variable", "t")))
        errors.extend(issues)

    unexpected = files - REQUIRED - OPTIONAL - sample_archives
    if unexpected:
        errors.append(f"unexpected files in final directory: {sorted(unexpected)}")
    if dirs:
        errors.append(f"unexpected directories in final directory: {dirs}")
    errors.extend(f"missing sample archive: {name}" for name in sorted(sample_archives - files))
    for name in sorted(files & (REQUIRED | OPTIONAL)):
        if not name.endswith(".cpp"):
            continue
        if COMMON_PLACEHOLDER_RE.search((root / name).read_text(encoding="utf-8", errors="replace")):
            errors.append(f"placeholder found in {name}")
    if "info.md" in files:
        info = (root / "info.md").read_text(encoding="utf-8", errors="replace")
        errors.extend(verify_info(root, info, sample_archives | {"data.zip"}))
    return errors, warnings


def verify_manifest_spec(manifest: dict[str, Any], spec: dict[str, Any]) -> list[str]:
    def assignments(cases):
        return {str(c.get("name", "")): set(map(str, c.get("subtasks", []))) for c in cases}

    errors = []
    expected = assignments(spec["data_plan"]["cases"])
    actual = assignments(manifest["cases"])
    if expected.keys() != actual.keys():
        errors.append("data.zip cases do not match spec.data_plan.cases")
    for name in sorted(expected.keys() & actual.keys()):
        if actual[name] != expected[name]:
            errors.append(f"data.zip subtask IDs differ from spec for {name}")
    if manifest.get("checker_mode") != spec.get("checker", {}).get("mode", "standard"):
        errors.append("data.zip checker mode does not match spec")
    return errors


def verify_data(root: Path, spec: dict[str, Any] | None, spec_path: Path | None, pipeline_zip: Path | None,
                errors: list[str], warnings: list[str]) -> None:
    archive = root / "data.zip"
    if not archive.is_file():
        return
    issues, notes, manifest = inspect_data_zip(archive)
    errors.extend(issues)
    warnings.extend(notes)
    if issues:
        return

    numbered = manifest is None
    if pipeline_zip:
        if not numbered:
            errors.append("--pipeline-zip is only for numbered .in/.out deliveries")
            return
        issues, notes, manifest = inspect_data_zip(pipeline_zip)
        errors.extend(issues + notes)
        if manifest is None:
            errors.append("--pipeline-zip must contain the original manifest.json")
        if errors:
            return

    if manifest is not None:
        hashes = manifest.get("source_sha256")
        if isinstance(hashes, dict):
            errors.extend(verify_sources(root, hashes))
        else:
            warnings.append("data.zip does not record source hashes; rerun the pipeline to verify freshness")
        if spec is not None:
            if manifest.get("spec_sha256") is None:
                warnings.append("data.zip does not record the spec hash; rerun the pipeline to verify freshness")
            elif manifest["spec_sha256"] != sha256_file(spec_path):
                errors.append("data.zip is stale relative to the work spec")
            errors.extend(verify_manifest_spec(manifest, spec))

    # Never execute a numbered package's solution before its structural checks pass.
    if numbered and spec is None:
        warnings.append("numbered data.zip requires --spec to verify test count and answers")
    elif numbered and not errors:
        errors.extend(verify_numbered_answers(archive, root, spec, manifest))


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a final-layout problem package")
    parser.add_argument("problem_dir", type=Path)
    parser.add_argument("--spec", type=Path)
    parser.add_argument("--pipeline-zip", type=Path,
                        help="Original pipeline ZIP for byte and ordering checks on a numbered ZIP")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    root = args.problem_dir.resolve()
    if not root.is_dir():
        raise SystemExit(f"not a directory: {root}")
    spec = None
    if args.spec:
        try:
            spec = load_json(args.spec)
            spec["data_plan"]["cases"] = validate_cases(spec)
            validate_checker(root, spec.get("checker", {}).get("mode", "standard"))
        except (OSError, ValueError) as exc:
            print("error:", exc)
            return 1

    errors, warnings = verify_layout(root, spec)
    verify_data(root, spec, args.spec, args.pipeline_zip, errors, warnings)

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
