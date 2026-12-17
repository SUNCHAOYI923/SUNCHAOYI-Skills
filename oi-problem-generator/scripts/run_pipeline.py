#!/usr/bin/env python3
"""Compile, generate, validate, solve, check, and package deterministic data.zip."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

SAFE_CASE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
DEVICE_NAME = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", re.I)
DATA_BEGIN = "<!-- DATA_PACKAGE_BEGIN -->"
DATA_END = "<!-- DATA_PACKAGE_END -->"


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return data


def run(cmd: list[str], *, stdin=None, stdout=None, cwd: Path | None = None, check: bool = True, timeout: float = 30) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(cmd, stdin=stdin, stdout=stdout, stderr=subprocess.PIPE, cwd=cwd, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"command timed out after {timeout:g}s: {' '.join(cmd)}") from exc
    if check and proc.returncode != 0:
        stderr = proc.stderr.decode(errors="replace")
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(cmd)}\n{stderr}")
    return proc


def compile_cpp(src: Path, out: Path, include: Path | None, standard: str) -> None:
    cmd = ["g++", f"-std={standard}", "-O2", "-pipe", "-Wall", "-Wextra", "-Wshadow", str(src), "-o", str(out)]
    if include:
        cmd.extend(["-I", str(include)])
    run(cmd, timeout=120)


def generator_args(args: list[Any], seed: int) -> list[str]:
    """Preserve explicit Testlib options; migrate legacy bare key=value options."""
    result = []
    for value in args:
        value = str(value)
        if re.match(r"^[A-Za-z][A-Za-z0-9_-]*=", value):
            value = "--" + value
        result.append(value)
    seeds = [i for i, value in enumerate(result) if value == "--seed" or value.startswith("--seed=")]
    if len(seeds) > 1:
        raise ValueError("duplicate generator --seed options")
    if not seeds:
        result.append(f"--seed={seed}")
    elif result[seeds[0]] == "--seed" and (seeds[0] + 1 == len(result) or result[seeds[0] + 1].startswith("--")):
        raise ValueError("--seed requires a value")
    return result


def checker_verdict(returncode: int) -> str:
    # Default Testlib exit codes; _fail / crash / timeout are judge errors.
    if returncode == 0:
        return "AC"
    if returncode in {1, 2, 4, 8}:
        return "WA"
    raise RuntimeError(f"checker failed with exit code {returncode}; this is not a contestant rejection")


def verify_samples(spec: dict[str, Any], build: Path, work: Path, *, checker: bool, timeout: float) -> None:
    """Exercise the published examples using the same validator and judge as data generation."""
    samples = spec.get("statement", {}).get("samples", [])
    if not isinstance(samples, list):
        raise ValueError("spec.statement.samples must be a list")
    for index, sample in enumerate(samples, 1):
        if not isinstance(sample, dict):
            raise ValueError(f"sample #{index} must be an object")
        inp = sample.get("input")
        expected = sample.get("output")
        if not isinstance(inp, str) or not inp.strip() or not isinstance(expected, str) or not expected.strip():
            raise ValueError(f"sample #{index} needs non-empty input and output strings")
        in_path = work / "sample.in"
        answer_path = work / "sample.ans"
        output_path = work / "sample.out"
        in_path.write_text(inp, encoding="utf-8")
        output_path.write_text(expected, encoding="utf-8")
        try:
            with in_path.open("rb") as source:
                run([str(build / "val")], stdin=source, timeout=timeout)
            with in_path.open("rb") as source, answer_path.open("wb") as sink:
                run([str(build / "std")], stdin=source, stdout=sink, timeout=timeout)
            if checker:
                result = run([str(build / "checker"), str(in_path), str(output_path), str(answer_path)],
                             check=False, timeout=timeout)
                if checker_verdict(result.returncode) != "AC":
                    raise RuntimeError("published output is rejected by the checker")
            elif output_path.read_bytes().split() != answer_path.read_bytes().split():
                raise RuntimeError("published output differs from the standard solution")
        except RuntimeError as exc:
            raise RuntimeError(f"sample #{index}: {exc}") from exc


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_case_names(names: list[str]) -> None:
    """Generated files must remain distinct on case-insensitive filesystems."""
    seen: set[str] = set()
    for name in names:
        if not SAFE_CASE.fullmatch(name) or ".." in name or DEVICE_NAME.match(name):
            raise ValueError(f"unsafe test name: {name!r}")
        if name.lower() in seen:
            raise ValueError(f"duplicate test name: {name}")
        seen.add(name.lower())


def validate_cases(spec: dict[str, Any]) -> list[dict[str, Any]]:
    cases = spec.get("data_plan", {}).get("cases", [])
    if not isinstance(cases, list) or not cases or any(not isinstance(c, dict) for c in cases):
        raise ValueError("spec.data_plan.cases must be a non-empty list of tests")
    validate_case_names([str(c.get("name", "")) for c in cases])
    for case in cases:
        if not isinstance(case.get("args", []), list):
            raise ValueError(f"test {case['name']}: args must be a list")
    return validate_subtasks(spec, cases)


def score_value(value: Any) -> Decimal:
    try:
        points = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"invalid score: {value!r}") from exc
    if not points.is_finite() or points < 0:
        raise ValueError(f"invalid score: {value!r}")
    return points


def validate_subtasks(spec: dict[str, Any], cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cfg = spec.get("partial_scoring", {})
    if not cfg.get("enabled", False):
        return cases
    subs = cfg.get("subtasks", [])
    if not isinstance(subs, list) or not subs or any(not isinstance(s, dict) for s in subs):
        raise ValueError("partial scoring requires a non-empty list of subtasks")
    ids = [str(s.get("id", "")) for s in subs]
    if len(ids) != len(set(ids)) or any(not x for x in ids):
        raise ValueError("subtask IDs must be non-empty and unique")
    total = sum(score_value(s.get("score")) for s in subs)
    expected = score_value(cfg.get("total_score", 100))
    if total != expected or expected <= 0:
        raise ValueError(f"subtask scores sum to {total}, expected {expected}")
    membership: dict[str, list[str]] = {str(c["name"]): [] for c in cases}
    id_set = set(ids)
    graph: dict[str, list[str]] = {}
    for sub in subs:
        sid = str(sub["id"])
        deps = [str(x) for x in sub.get("depends_on", [])]
        if any(dep not in id_set for dep in deps):
            raise ValueError(f"subtask {sid} depends on an unknown subtask")
        graph[sid] = deps
        raw_tests = sub.get("tests")
        if not isinstance(raw_tests, list) or not raw_tests:
            raise ValueError(f"subtask {sid} requires a non-empty list of tests")
        tests = [str(x) for x in raw_tests]
        if len(tests) != len(set(tests)):
            raise ValueError(f"subtask {sid} lists a test more than once")
        unknown = set(tests) - membership.keys()
        if unknown:
            raise ValueError(f"subtask {sid} refers to unknown tests: {sorted(unknown)}")
        for name in tests:
            membership[name].append(sid)
    state: dict[str, int] = {}

    def dfs(v: str) -> None:
        state[v] = 1
        for u in graph.get(v, []):
            if state.get(u) == 1:
                raise ValueError("subtask dependency graph contains a cycle")
            if state.get(u, 0) == 0:
                dfs(u)
        state[v] = 2

    for sid in ids:
        if state.get(sid, 0) == 0:
            dfs(sid)
    missing = [name for name, ids in membership.items() if not ids]
    if missing:
        raise ValueError(f"tests not assigned to any subtask: {sorted(missing)}")
    normalized = []
    for case in cases:
        name = str(case["name"])
        listed = membership[name]
        recorded = case.get("subtasks", listed)
        if not isinstance(recorded, list) or sorted(map(str, recorded)) != sorted(listed):
            raise ValueError(f"test {name} subtask IDs {recorded} do not match assigned subtasks {listed}")
        normalized.append(dict(case, subtasks=recorded))
    return normalized


def deterministic_zip(zip_path: Path, data_dir: Path, manifest: dict[str, Any]) -> None:
    compression = zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(zip_path, "w", compression=compression, compresslevel=9) as zf:
        for path in sorted(data_dir.iterdir(), key=lambda p: p.name):
            if not path.is_file():
                continue
            info = zipfile.ZipInfo(path.name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = compression
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())
        info = zipfile.ZipInfo("manifest.json", date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = compression
        info.external_attr = 0o644 << 16
        payload = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        zf.writestr(info, payload)


def read_info(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if text.count(DATA_BEGIN) != 1 or text.count(DATA_END) != 1 or text.index(DATA_BEGIN) > text.index(DATA_END):
        raise ValueError(f"info.md needs one ordered pair of {DATA_BEGIN} and {DATA_END}")
    return text


def update_info(text: str, zip_path: Path, manifest: dict[str, Any]) -> str:
    rows = [
        f"- 生成测试点数：{len(manifest['cases'])}",
        f"- `data.zip` 大小：{zip_path.stat().st_size} bytes",
        f"- `data.zip` SHA-256：`{sha256_file(zip_path)}`",
        f"- 生成时间策略：固定 ZIP 时间戳；相同源码、规格、testlib 和编译器环境下可复现。",
        "",
        "| 测试名 | 输入大小 | 答案大小 | 输入 SHA-256 | 答案 SHA-256 |",
        "|---|---:|---:|---|---|",
    ]
    for c in manifest["cases"]:
        rows.append(
            f"| {c['name']} | {c['input_bytes']} | {c['answer_bytes']} | "
            f"`{c['input_sha256']}` | `{c['answer_sha256']}` |"
        )
    replacement = DATA_BEGIN + "\n" + "\n".join(rows) + "\n" + DATA_END
    return text.partition(DATA_BEGIN)[0] + replacement + text.partition(DATA_END)[2]


def package_data(root: Path, data: Path, manifest: dict[str, Any]) -> None:
    """Prepare both files without overwriting the old ZIP if metadata generation fails."""
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        archive, info = Path(tmp) / "data.zip", Path(tmp) / "info.md"
        deterministic_zip(archive, data, manifest)
        text = update_info(read_info(root / "info.md"), archive, manifest)
        info.write_text(text, encoding="utf-8")
        archive.replace(root / archive.name)
        info.replace(root / info.name)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build data.zip from a final-layout problem directory")
    parser.add_argument("problem_dir", type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--testlib", required=True, type=Path, help="Path to testlib.h or its directory")
    parser.add_argument("--skip-negative-checker-test", action="store_true")
    parser.add_argument("--timeout", type=float, default=30, help="Seconds per generator/validator/solution/checker run; not a contest time limit")
    args = parser.parse_args()
    if not 0 < args.timeout < float("inf"):
        parser.error("--timeout must be a finite positive number")

    root = args.problem_dir.resolve()
    spec = load_json(args.spec)
    cases = validate_cases(spec)
    standard = str(spec.get("cpp_standard", "gnu++17"))

    required_sources = ["std.cpp", "gen.cpp", "val.cpp", "info.md", "problem.md"]
    for name in required_sources:
        if not (root / name).is_file():
            raise SystemExit(f"missing required file: {root / name}")
    read_info(root / "info.md")  # Check before compiling, then use the latest text at packaging time.

    include = args.testlib if args.testlib.is_dir() else args.testlib.parent
    if not (include / "testlib.h").is_file():
        raise SystemExit(f"testlib.h not found in {include}")

    checker_mode = str(spec.get("checker", {}).get("mode", "standard"))
    checker_src = root / "checker.cpp"
    if checker_mode != "standard" and not checker_src.is_file():
        raise SystemExit(f"checker mode is {checker_mode}, but checker.cpp is missing")
    if checker_mode == "standard" and checker_src.is_file():
        raise SystemExit("checker.cpp exists but spec checker mode is standard")

    with tempfile.TemporaryDirectory(prefix="problem-package-") as tmp_name:
        tmp = Path(tmp_name)
        build = tmp / "build"
        data = tmp / "data"
        build.mkdir()
        data.mkdir()

        compile_cpp(root / "std.cpp", build / "std", None, standard)
        compile_cpp(root / "gen.cpp", build / "gen", include, standard)
        compile_cpp(root / "val.cpp", build / "val", include, standard)
        if checker_src.is_file():
            compile_cpp(checker_src, build / "checker", include, standard)

        verify_samples(spec, build, tmp, checker=checker_src.is_file(), timeout=args.timeout)

        global_seed = int(spec.get("data_plan", {}).get("global_seed", 1))
        manifest_cases: list[dict[str, Any]] = []
        checker_negative_done = False

        for idx, case in enumerate(cases, 1):
            name = str(case["name"])
            gen_args = generator_args(case.get("args", []), global_seed + idx)
            in_path = data / f"{name}.in"
            ans_path = data / f"{name}.ans"

            with in_path.open("wb") as out:
                run([str(build / "gen"), *gen_args], stdout=out, timeout=args.timeout)
            if in_path.stat().st_size == 0:
                raise RuntimeError(f"generator produced an empty input for {name}")
            with in_path.open("rb") as inp:
                run([str(build / "val")], stdin=inp, timeout=args.timeout)
            with in_path.open("rb") as inp, ans_path.open("wb") as out:
                run([str(build / "std")], stdin=inp, stdout=out, timeout=args.timeout)
            if ans_path.stat().st_size == 0:
                raise RuntimeError(f"standard solution produced an empty answer for {name}")

            if checker_src.is_file():
                run([str(build / "checker"), str(in_path), str(ans_path), str(ans_path)], timeout=args.timeout)
                if not checker_negative_done and not args.skip_negative_checker_test:
                    bad_path = tmp / "deliberately-corrupt-output.txt"
                    bad_path.write_bytes(ans_path.read_bytes() + b"\n__CORRUPT_EXTRA_TOKEN__\n")
                    bad = run(
                        [str(build / "checker"), str(in_path), str(bad_path), str(ans_path)],
                        check=False,
                        timeout=args.timeout,
                    )
                    if checker_verdict(bad.returncode) == "AC":
                        raise RuntimeError("checker accepted an output with a deliberately appended invalid token")
                    checker_negative_done = True

            manifest_cases.append(
                {
                    "name": name,
                    "generator_args": gen_args,
                    "scale": case.get("scale", ""),
                    "distribution": case.get("distribution", ""),
                    "purpose": case.get("purpose", ""),
                    "targets": case.get("targets", []),
                    "subtasks": case.get("subtasks", []),
                    "input_bytes": in_path.stat().st_size,
                    "answer_bytes": ans_path.stat().st_size,
                    "input_sha256": sha256_file(in_path),
                    "answer_sha256": sha256_file(ans_path),
                }
            )
            print(f"passed {name}")

        manifest = {
            "format_version": 1,
            "problem_id": spec.get("id", ""),
            "title": spec.get("title", ""),
            "checker_mode": checker_mode,
            "cpp_standard": standard,
            "global_seed": global_seed,
            "source_sha256": {name: sha256_file(root / name) for name in
                              ["std.cpp", "gen.cpp", "val.cpp"] + (["checker.cpp"] if checker_src.is_file() else [])},
            "spec_sha256": sha256_file(args.spec),
            "testlib_sha256": sha256_file(include / "testlib.h"),
            "case_count": len(manifest_cases),
            "cases": manifest_cases,
        }
        package_data(root, data, manifest)

    print(f"pipeline passed: {len(cases)} tests -> {root / 'data.zip'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError, OSError) as exc:
        raise SystemExit(str(exc))
