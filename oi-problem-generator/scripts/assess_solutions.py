#!/usr/bin/env python3
"""Measure which generated tests distinguish supplied wrong C++ solutions.

This is a local QA runner for trusted author programs, not a sandbox or OJ.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from run_pipeline import compare, compile_cpp, sha256_file, testlib_dir, validate_checker
from verify_package import inspect_data_zip, verify_sources


def execute(executable: Path, inp: Path, out: Path, timeout: float) -> tuple[str, float]:
    start = time.perf_counter()
    with inp.open("rb") as source, out.open("wb") as sink, tempfile.TemporaryFile() as err:
        try:
            proc = subprocess.run([str(executable)], stdin=source, stdout=sink, stderr=err,
                                  cwd=out.parent, timeout=timeout)
            verdict = "OK" if proc.returncode == 0 else "RE"
        except subprocess.TimeoutExpired:
            verdict = "TLE"
    return verdict, time.perf_counter() - start


def assess(package: Path, candidates: list[Path], report: Path, *, timeout: float,
           checker_timeout: float, standard: str | None, testlib: Path | None) -> dict:
    archive = package / "data.zip"
    errors, warnings, manifest = inspect_data_zip(archive)
    if errors or warnings:
        raise ValueError("invalid data package: " + "; ".join(errors + warnings))
    if manifest is None:
        raise ValueError("assess the original pipeline ZIP before converting to numbered .in/.out files")
    source_hashes = manifest.get("source_sha256")
    if not isinstance(source_hashes, dict):
        raise ValueError("data.zip lacks source hashes; rerun the pipeline")
    errors = verify_sources(package, source_hashes)
    if errors:
        raise ValueError("; ".join(errors))
    standard = standard or manifest.get("cpp_standard", "gnu++17")
    mode = manifest.get("checker_mode", "standard")
    validate_checker(package, mode)
    with tempfile.TemporaryDirectory(prefix="oi-assess-") as directory:
        work = Path(directory)
        checker = None
        if mode != "standard":
            if testlib is None:
                raise ValueError("custom checker assessment requires --testlib")
            include = testlib_dir(testlib)
            if manifest.get("testlib_sha256") and sha256_file(include / "testlib.h") != manifest["testlib_sha256"]:
                raise ValueError("testlib.h differs from the pipeline version")
            checker = work / "checker.exe"
            compile_cpp(package / "checker.cpp", checker, include, standard)
        # Copy only validated root-level pairs, without extracting archive paths.
        inputs = []
        with zipfile.ZipFile(archive) as zf:
            for i, case in enumerate(manifest["cases"]):
                inp, ans = work / f"{i}.in", work / f"{i}.ans"
                inp.write_bytes(zf.read(case["name"] + ".in"))
                ans.write_bytes(zf.read(case["name"] + ".ans"))
                if checker and compare(checker, inp, ans, ans, checker_timeout) != "AC":
                    raise RuntimeError(f"checker rejects reference answer: {case['name']}")
                inputs.append((case["name"], inp, ans))

        def evaluate(source: Path, stem: str, *, baseline: bool = False) -> list[dict]:
            executable, out = work / f"{stem}.exe", work / f"{stem}.out"
            compile_cpp(source, executable, None, standard)
            rows = []
            for name, inp, ans in inputs:
                status, elapsed = execute(executable, inp, out, timeout)
                if status == "OK":
                    status = compare(checker, inp, out, ans, checker_timeout)
                if baseline and status != "AC":
                    raise RuntimeError(f"standard solution failed baseline on {name}: {status}")
                row = {"name": name, "elapsed_seconds": round(elapsed, 6)}
                if not baseline:
                    row["verdict"] = status
                rows.append(row)
            return rows

        # Rule out a timeout that is too short even for the standard solution.
        baseline_cases = evaluate(package / "std.cpp", "baseline", baseline=True)
        results = []
        for i, source in enumerate(candidates):
            rows = evaluate(source, f"candidate-{i}")
            killed = [row["name"] for row in rows if row["verdict"] != "AC"]
            results.append({"source": str(source), "source_sha256": sha256_file(source),
                            "killed_by": killed, "survived": not killed, "cases": rows})
        result = {"data_sha256": sha256_file(archive), "source_hashes_verified": True,
                  "standard_sha256": source_hashes["std.cpp"], "checker_sha256": source_hashes.get("checker.cpp"),
                  "comparison": mode if checker else "whitespace-separated exact tokens",
                  "cpp_standard": standard, "timeout_seconds": timeout,
                  "baseline": baseline_cases, "solutions": results}
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problem_dir", type=Path)
    parser.add_argument("--candidate", type=Path, action="append", required=True, help="Wrong C++ solution; repeat for each candidate")
    parser.add_argument("--report", type=Path, required=True, help="JSON report outside the final package")
    parser.add_argument("--timeout", type=float, required=True, help="Local wall-clock seconds per solution; not an OJ benchmark")
    parser.add_argument("--checker-timeout", type=float, default=30)
    parser.add_argument("--standard", help="Override the C++ standard recorded by the pipeline")
    parser.add_argument("--testlib", type=Path)
    args = parser.parse_args()
    if any(not math.isfinite(x) or x <= 0 for x in [args.timeout, args.checker_timeout]):
        parser.error("timeouts must be finite positive numbers")
    package, report = args.problem_dir.resolve(), args.report.resolve()
    candidates = [path.resolve() for path in args.candidate]
    if report == package or package in report.parents:
        parser.error("--report must be outside the final package")
    if report in candidates or report == (args.testlib.resolve() if args.testlib else None):
        parser.error("report path overlaps an input file")
    result = assess(package, candidates, report, timeout=args.timeout,
                    checker_timeout=args.checker_timeout, standard=args.standard, testlib=args.testlib)
    survivors = [row["source"] for row in result["solutions"] if row["survived"]]
    print(f"assessed {len(candidates)} candidates; survivors: {len(survivors)}; report: {report}")
    return 1 if survivors else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(f"assessment failed: {exc}")
