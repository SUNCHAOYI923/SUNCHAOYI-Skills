"""Run: python -B -m unittest discover -s tests -v

Set TESTLIB_H to an official testlib.h to enable real C++ end-to-end tests.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run_pipeline import (DATA_BEGIN, DATA_END, checker_verdict, compile_cpp, generator_args,
                          package_data, run, sha256_file, validate_cases)
from assess_solutions import assess
from scaffold_problem import render_info, render_statement, sanitize_folder_name
from lint_statement import check_data_range_notation, check_multiple_cases, check_point_table_headers
from verify_package import inspect_data_zip, verify_layout, verify_statement_samples


def run_tool(script, *args, timeout=60):
    return subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / script), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)


class RegressionTests(unittest.TestCase):
    def test_sample_fences_and_significant_blank_lines(self):
        spec = {"statement": {"sample_fence": "plaintext",
                             "samples": [{"input": "\nab\n## 输入输出样例 #2\n### 输出 #1\n", "output": "2\n"}]}}
        rendered = render_statement(spec, False)
        self.assertEqual(verify_statement_samples(rendered, spec, ROOT), [])
        changed = rendered.replace("plaintext\n\nab", "plaintext\nab")
        self.assertTrue(verify_statement_samples(changed, spec, ROOT))

    def test_multiple_case_format_survives_blank_override(self):
        one_case = "输入一个整数 $n$。"
        st = {"multiple_test_cases": True, "case_input_format": "", "input_format": one_case}
        rendered = render_statement({"statement": st}, False)
        self.assertIn(one_case, rendered)
        errors = []
        check_multiple_cases(rendered, "zh-CN", "t", errors)
        self.assertEqual(errors, [])
        check_multiple_cases(rendered.replace(one_case, ""), "zh-CN", "t", errors)
        self.assertTrue(errors)
        st["input_format"] = rendered.split("## 输入格式")[1].split("## 输出格式")[0].replace("含有多组", "有多组测试")
        self.assertEqual(render_statement({"statement": st}, False).count("对于每组数据"), 1)

    def test_bad_info_preserves_previous_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive, info = root / "data.zip", root / "info.md"
            data = root / "generated"
            data.mkdir()
            (data / "a.in").write_bytes(b"1\n")
            (data / "a.ans").write_bytes(b"2\n")
            manifest = {"case_count": 1, "cases": [{"name": "a", "input_bytes": 2, "answer_bytes": 2,
                        "input_sha256": sha256_file(data / "a.in"), "answer_sha256": sha256_file(data / "a.ans")}]}
            archive.write_bytes(b"previous")
            for text in ("missing", DATA_END + DATA_BEGIN, DATA_BEGIN + DATA_BEGIN + DATA_END):
                info.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "info.md"):
                    package_data(root, data, manifest)
                self.assertEqual(archive.read_bytes(), b"previous")
                self.assertEqual(info.read_text(encoding="utf-8"), text)
            info.write_text("intro\n" + DATA_BEGIN + DATA_END + "\nend", encoding="utf-8")
            package_data(root, data, manifest)
            self.assertEqual(inspect_data_zip(archive), ([], [], manifest))
            text = info.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("intro\n") and text.endswith("\nend"))
            self.assertIn(sha256_file(archive), text)

    def test_manifest_checks_both_files_and_preserves_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "data.zip"
            case = {"name": "x", "input_sha256": "bad", "answer_sha256": "bad",
                    "input_bytes": 1, "answer_bytes": 3}
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("manifest.json", json.dumps({"case_count": 1, "cases": [case]}))
                zf.writestr("x.in", "1")
                zf.writestr("x.ans", "2")
                zf.writestr("extra.txt", "extra")
            errors, warnings, _ = inspect_data_zip(archive)
            self.assertIn("input checksum mismatch for x", errors)
            self.assertIn("answer checksum mismatch for x", errors)
            self.assertIn("answer size mismatch for x", errors)
            self.assertNotIn("input size mismatch for x", errors)
            self.assertTrue(any("extra.txt" in message for message in warnings))

    def test_partial_scoring_uses_exact_points_and_derives_membership(self):
        spec = {"data_plan": {"cases": [{"name": "a"}, {"name": "b"}]},
                "partial_scoring": {"enabled": True, "subtasks": [
                    {"id": "1", "score": 19.5, "tests": ["a"]},
                    {"id": "2", "score": 80.5, "tests": ["b"], "depends_on": ["1"]}]}}
        cases = validate_cases(spec)
        self.assertEqual([c["subtasks"] for c in cases], [["1"], ["2"]])
        self.assertNotIn("subtasks", spec["data_plan"]["cases"][0])
        spec["data_plan"]["cases"][0]["subtasks"] = ["2"]
        with self.assertRaisesRegex(ValueError, "do not match"):
            validate_cases(spec)
        spec["data_plan"]["cases"][0]["subtasks"] = ["1"]
        first, second = spec["partial_scoring"]["subtasks"]
        for a, b in [(20.1, 80), (-1, 101)]:
            first["score"], second["score"] = a, b
            with self.assertRaisesRegex(ValueError, "score"):
                validate_cases(spec)
        first["score"], second["score"] = 20, 80
        first["depends_on"] = ["2"]
        with self.assertRaisesRegex(ValueError, "cycle"):
            validate_cases(spec)
        first["depends_on"] = []
        first["tests"] = []
        with self.assertRaisesRegex(ValueError, "non-empty"):
            validate_cases(spec)

    def test_portable_test_names(self):
        for names in (["A", "a"], ["NUL"], ["COM1.data"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                validate_cases({"data_plan": {"cases": [{"name": name} for name in names]}})

    def test_empty_and_numbered_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "data.zip"
            for files in [{}, {"1.in": b"1", "1.out": b""}, {"1.in": b"1", "2.out": b"1"}]:
                with zipfile.ZipFile(archive, "w") as zf:
                    for name, raw in files.items():
                        zf.writestr(name, raw)
                self.assertTrue(inspect_data_zip(archive)[0])
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("1.in", "1\n")
                zf.writestr("1.out", "1\n")
            self.assertEqual(inspect_data_zip(archive), ([], [], None))
            with self.assertRaisesRegex(ValueError, "original pipeline ZIP"):
                assess(Path(tmp), [], Path(tmp) / "unused.json", timeout=1,
                       checker_timeout=1, standard=None, testlib=None)

    def test_test_point_table_has_no_score_column(self):
        spec = {
            "id": "P001", "title": "示例题",
            "statement": {
                "description": "给定一个整数，输出它。",
                "input_format": "输入一个整数。",
                "output_format": "输出这个整数。",
                "constraints": ["$1 \\le n \\le 10$"],
            },
            "partial_scoring": {
                "enabled": True, "total_score": 100,
                "subtasks": [{"id": "1", "score": 100, "constraints": ["$n \\le 10$"]}],
            },
        }
        draft = render_statement(spec, True)
        self.assertIn("待补充测试点编号表。", draft)
        self.assertNotIn("| 子任务编号 |", draft)

        spec["statement"]["data_range_markdown"] = (
            "对于 $100\\%$ 的数据，满足 $1 \\le n \\le 10$。\n\n"
            "| 测试点编号 | $1 \\le n \\le$ | 特殊性质 |\n"
            "|:--:|:--:|:--:|\n"
            "| $1-10$ | $10$ | 无 |"
        )
        published = render_statement(spec, True)
        self.assertIn("| 测试点编号 | $1 \\le n \\le$ | 特殊性质 |", published)
        self.assertNotIn("待补充", published)
        errors = []
        check_point_table_headers(published, errors)
        self.assertEqual(errors, [])
        check_point_table_headers("| 测试点编号 | 分值 | $n$ |", errors)
        self.assertTrue(errors)

        errors = []
        check_point_table_headers("| 测试点编号 | $n$ |\n|:--:|:--:|\n| $1$ | $10^5$ |", errors)
        self.assertTrue(errors)
        errors = []
        check_point_table_headers("| 测试点编号 | $n$ |\n|:--:|:--:|\n| $1$ | $n \\le 10^5$ |", errors)
        self.assertTrue(errors)
        errors = []
        check_point_table_headers("| 测试点编号 | $n$ |\n|:--:|:--:|\n| $1$ | $1 \\le n \\le 10^5$ |", errors)
        self.assertEqual(errors, [])

        warnings = []
        check_data_range_notation("**【数据范围】**\n\n$1 \\le n \\le 200000$。", errors, warnings)
        self.assertTrue(warnings)
        warnings = []
        check_data_range_notation("**【数据范围】**\n\n$1 \\le n \\le 2 \\times 10^5$。", errors, warnings)
        self.assertEqual(warnings, [])
        check_data_range_notation("**【数据范围】**\n\n$1 \\le n \\le 2e5$。", errors, warnings)
        self.assertTrue(errors)

        del spec["statement"]["data_range_markdown"]
        spec["partial_scoring"]["bundled"] = True
        bundled = render_statement(spec, True)
        self.assertIn("**本题采用捆绑测试。**", bundled)
        self.assertIn("| 子任务编号 | 分值 | 限制条件 |", bundled)

    def test_testlib_options(self):
        self.assertEqual(generator_args(["mode=tiny", "--seed=8"], 9), ["--mode=tiny", "--seed=8"])
        self.assertEqual(generator_args(["--seed", "8"], 9), ["--seed", "8"])
        self.assertEqual(generator_args(["mode=min"], 9), ["--mode=min", "--seed=9"])
        with self.assertRaises(ValueError):
            generator_args(["--seed=1", "seed=2"], 9)
        with self.assertRaises(ValueError):
            generator_args(["--seed"], 9)

    def test_checker_failure_is_not_wrong_answer(self):
        self.assertEqual(checker_verdict(0), "AC")
        self.assertEqual(checker_verdict(1), "WA")
        self.assertEqual(checker_verdict(2), "WA")
        for code in [3, -11, 7, 999]:
            with self.assertRaises(RuntimeError):
                checker_verdict(code)

    def test_command_timeout(self):
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.1)

    def test_reserved_folder_names(self):
        for value in ["CON", "NUL.txt", "COM1.data", ".."]:
            with self.assertRaises(ValueError):
                sanitize_folder_name(value)
        self.assertEqual(sanitize_folder_name("区间求和"), "区间求和")

    def test_malformed_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            archive = Path(d) / "data.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("manifest.json", json.dumps({"cases": [4]}))
            errors, _, manifest = inspect_data_zip(archive)
            self.assertTrue(errors)
            self.assertIsNone(manifest)


@unittest.skipUnless(os.environ.get("TESTLIB_H") and shutil.which("g++"), "TESTLIB_H and g++ required")
class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="oi-skill-regression-")
        cls.work = Path(cls.temp.name)
        cls.package = cls.work / "求和题包"
        cls.package.mkdir()
        cls.header = Path(os.environ["TESTLIB_H"]).resolve()
        cls.spec = {
            "id": "SUM", "title": "数列求和", "time_limit_ms": 1000,
            "memory_limit_mb": 256, "limit_rationale": "线性扫描，常数额外空间。",
            "statement": {"description": "求给定数列的元素之和。",
                "input_format": "第一行，一个整数 $n$。\n\n第二行，$n$ 个整数。",
                "output_format": "输出元素之和。", "notes": "使用足够宽的整数类型。",
                "constraints": ["$1 \\le n \\le 3$", "$-10^9 \\le a_i \\le 10^9$"],
                "samples": [{"input": "1\n-7\n", "output": "-7\n", "explanation": "只有一个元素。"}]},
            "solution": {"summary": "逐项相加。", "proof": "每个元素计入一次。", "complexity": "$O(n)$"},
            "checker": {"mode": "standard"},
            "data_plan": {"global_seed": 3, "cases": [
                {"name": "01-negative", "args": ["--n=1", "--value=-7", "--seed=10"]},
                {"name": "02-overflow", "args": ["n=3", "value=1000000000"]}]}}
        cls.spec_path = cls.work / "problem.json"
        cls.save_spec()
        (cls.package / "problem.md").write_text(render_statement(cls.spec, False), encoding="utf-8")
        (cls.package / "info.md").write_text(render_info(cls.spec, cls.package.name), encoding="utf-8")
        cls.std = '#include <iostream>\nint main(){int n;std::cin>>n;long long s=0,x;while(n--){std::cin>>x;s+=x;}std::cout<<s<<"\\n";}\n'
        (cls.package / "std.cpp").write_text(cls.std, encoding="utf-8")
        (cls.package / "gen.cpp").write_text('''#include "testlib.h"
#include <iostream>
int main(int argc,char** argv){registerGen(argc,argv,1);
(void)opt<long long>("seed"); int n=opt<int>("n"); int value=opt<int>("value");
std::cout<<n<<"\\n";for(int i=0;i<n;i++)std::cout<<value<<(i+1==n?'\\n':' ');}
''', encoding="utf-8")
        (cls.package / "val.cpp").write_text('''#include "testlib.h"
int main(int argc,char** argv){registerValidation(argc,argv);int n=inf.readInt(1,3,"n");inf.readEoln();
for(int i=0;i<n;i++){inf.readInt(-1000000000,1000000000,"a");if(i+1==n)inf.readEoln();else inf.readSpace();}inf.readEof();}
''', encoding="utf-8")
        proc = cls.pipeline()
        if proc.returncode:
            raise RuntimeError(proc.stdout + proc.stderr)

    @classmethod
    def save_spec(cls):
        cls.spec_path.write_text(json.dumps(cls.spec, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def pipeline(cls):
        return run_tool("run_pipeline.py", cls.package, "--spec", cls.spec_path, "--testlib", cls.header, timeout=180)

    def verify(self, package=None, *options):
        return run_tool("verify_package.py", package or self.package, "--spec", self.spec_path, "--strict", *options)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_deterministic_pipeline_and_strict_package(self):
        before = sha256_file(self.package / "data.zip")
        proc = self.pipeline()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(before, sha256_file(self.package / "data.zip"))
        proc = self.verify()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_layout_distinguishes_source_forms_and_sample_literals(self):
        package = self.work / "layout"
        shutil.copytree(self.package, package)
        problem = package / "problem.md"
        problem.write_text(problem.read_text(encoding="utf-8").replace("-7", "TODO"), encoding="utf-8")
        source = package / "std.cpp"
        source.write_text("int a[1][1] = {{42}};", encoding="utf-8")
        self.assertEqual(verify_layout(package, None), ([], []))
        source.write_text("// TODO", encoding="utf-8")
        self.assertIn("placeholder found in std.cpp", verify_layout(package, None)[0])

    def test_float_template_allows_trailing_whitespace(self):
        checker = self.work / "float.exe"
        compile_cpp(ROOT / "assets/templates/checkers/float.cpp", checker, self.header.parent, "gnu++17")
        inp, out, ans = [self.work / f"float.{ext}" for ext in ("in", "out", "ans")]
        inp.write_bytes(b"42\n")
        ans.write_bytes(b"42.0\n")
        for content, expected in [(b"42.0\n", "AC"), (b"42.0  \r\n", "AC"),
                                  (b"42.0 23", "WA"), (b"43\n", "WA")]:
            with self.subTest(content=content):
                out.write_bytes(content)
                result = run([str(checker), str(inp), str(out), str(ans)], check=False)
                self.assertEqual(checker_verdict(result.returncode), expected, result.stderr)

    def test_numbered_conversion_checks_case_order(self):
        package = self.work / "numbered"
        shutil.copytree(self.package, package)
        original = self.package / "data.zip"
        archive = package / "data.zip"
        info = (package / "info.md").read_text(encoding="utf-8")
        cases = self.spec["data_plan"]["cases"]
        for order in (cases, cases[::-1]):
            with zipfile.ZipFile(original) as src, zipfile.ZipFile(archive, "w") as dest:
                for i, case in enumerate(order, 1):
                    dest.writestr(f"{i}.in", src.read(case["name"] + ".in"))
                    dest.writestr(f"{i}.out", src.read(case["name"] + ".ans"))
            (package / "info.md").write_text(info.replace(sha256_file(original), sha256_file(archive)),
                                             encoding="utf-8")
            proc = self.verify(package, "--pipeline-zip", original)
            if order == cases:
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                no_spec = run_tool("verify_package.py", package, "--strict")
                self.assertNotEqual(no_spec.returncode, 0)
                self.assertIn("requires --spec", no_spec.stdout)
            else:
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("numbered test 1 differs from pipeline case 01-negative", proc.stdout)

    def test_m_pipeline_rejects_incorrect_published_sample(self):
        self.spec["statement"]["samples"][0]["output"] = "0\n"
        self.save_spec()
        try:
            proc = self.pipeline()
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("sample #1", proc.stdout + proc.stderr)
            self.assertIn("published output differs", proc.stdout + proc.stderr)
        finally:
            self.spec["statement"]["samples"][0]["output"] = "-7\n"
            self.save_spec()

    def test_n_package_rejects_statement_sample_drift(self):
        statement = self.package / "problem.md"
        original = statement.read_text(encoding="utf-8")
        statement.write_text(original.replace("```text\n-7\n```", "```text\n0\n```"), encoding="utf-8")
        try:
            proc = self.verify()
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("sample #1 输出 differs", proc.stdout + proc.stderr)
        finally:
            statement.write_text(original, encoding="utf-8")

    def test_o_package_rejects_stale_source(self):
        source = self.package / "std.cpp"
        original = source.read_text(encoding="utf-8")
        source.write_text(original + "\n// edited after data generation\n", encoding="utf-8")
        try:
            proc = self.verify()
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("stale relative to std.cpp", proc.stdout + proc.stderr)
        finally:
            source.write_text(original, encoding="utf-8")

    def test_strength_distinguishes_wrong_and_surviving_solutions(self):
        wrong = self.work / "overflow.cpp"
        wrong.write_text(self.std.replace("std::cout<<s", "std::cout<<static_cast<int>(s)"), encoding="utf-8")
        report = assess(self.package, [wrong, self.package / "std.cpp"], self.work / "strength.json",
                        timeout=2, checker_timeout=5, standard="gnu++17", testlib=None)
        self.assertEqual(report["solutions"][0]["killed_by"], ["02-overflow"])
        self.assertTrue(report["solutions"][1]["survived"])
        self.assertEqual(len(report["baseline"]), 2)

    def test_surviving_candidate_cli_returns_nonzero(self):
        report_path = self.work / "survivor.json"
        proc = run_tool("assess_solutions.py", self.package, "--candidate", self.package / "std.cpp",
                        "--timeout", "2", "--report", report_path, timeout=120)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertTrue(json.loads(report_path.read_text(encoding="utf-8"))["solutions"][0]["survived"])

    def test_custom_checker_accepts_alternative_representation(self):
        package = self.work / "custom"
        shutil.copytree(self.package, package)
        # This fixture accepts answers congruent modulo 100, demonstrating that
        # custom assessment must not silently fall back to exact token equality.
        checker = package / "checker.cpp"
        checker.write_text('''#include "testlib.h"
int main(int argc,char** argv){registerTestlibCmd(argc,argv);
long long expected=ans.readLong(),actual=ouf.readLong();
if(!ouf.seekEof())quitf(_wa,"extra token");
if((actual-expected)%100)quitf(_wa,"wrong answer");quitf(_ok,"accepted");}
''', encoding="utf-8")
        archive = package / "data.zip"
        with zipfile.ZipFile(archive) as zf:
            content = {name: zf.read(name) for name in zf.namelist()}
        manifest = json.loads(content["manifest.json"])
        manifest["checker_mode"] = "custom"
        manifest["source_sha256"]["checker.cpp"] = sha256_file(checker)
        content["manifest.json"] = json.dumps(manifest).encode()
        with zipfile.ZipFile(archive, "w") as zf:
            for name, raw in content.items():
                zf.writestr(name, raw)
        candidate = self.work / "equivalent.cpp"
        candidate.write_text(self.std.replace("std::cout<<s", "std::cout<<(s+100)"), encoding="utf-8")
        report = assess(package, [candidate], self.work / "custom.json", timeout=2,
                        checker_timeout=5, standard="gnu++17", testlib=self.header)
        self.assertTrue(report["solutions"][0]["survived"])

    def test_z_checker_internal_failure_rejects_pipeline(self):
        self.spec["checker"]["mode"] = "custom"
        self.save_spec()
        checker = self.package / "checker.cpp"
        checker.write_text('''#include "testlib.h"
int main(int argc,char** argv){registerTestlibCmd(argc,argv);
long long expected=ans.readLong(),actual=ouf.readLong();
if(!ouf.seekEof())quitf(_fail,"deliberate checker bug");
if(expected!=actual)quitf(_wa,"wrong answer");quitf(_ok,"accepted");}
''', encoding="utf-8")
        try:
            proc = self.pipeline()
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("not a contestant rejection", proc.stdout + proc.stderr)
        finally:
            checker.unlink()
            self.spec["checker"]["mode"] = "standard"
            self.save_spec()


if __name__ == "__main__":
    unittest.main()
