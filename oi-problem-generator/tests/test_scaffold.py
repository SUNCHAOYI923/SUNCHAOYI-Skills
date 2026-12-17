"""Exercise scaffold creation and replacement through the public CLI."""
import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "assets/problem-spec.example.json"


class ScaffoldTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.package = self.root / "测试题"

    def scaffold(self, *args, spec=EXAMPLE):
        return subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/scaffold_problem.py"),
             "--spec", str(spec), "--out-root", str(self.root),
             "--folder-name", self.package.name, *args],
            capture_output=True, timeout=20,
        )

    def test_force_preserves_other_files_and_reuses_local_sources(self):
        self.assertEqual(self.scaffold().returncode, 0)
        source = self.package / "std.cpp"
        source.write_bytes(b"int main() {}\n")
        self.assertNotEqual(self.scaffold().returncode, 0)
        extra = self.package / "data.zip"
        extra.write_bytes(b"keep")
        self.assertNotEqual(self.scaffold("--force").returncode, 0)
        self.assertEqual(extra.read_bytes(), b"keep")
        extra.unlink()
        self.assertEqual(self.scaffold("--force", "--std", str(source)).returncode, 0)
        self.assertEqual(source.read_bytes(), b"int main() {}\n")

    def test_invalid_inputs_preserve_existing_work(self):
        self.package.mkdir()
        note = self.package / "info.md"
        note.write_bytes(b"original")
        for args in [("--checker-template", "float"), ("--val", str(self.root / "missing.cpp"))]:
            with self.subTest(args=args):
                self.assertNotEqual(self.scaffold("--force", *args).returncode, 0)
                self.assertEqual(list(self.package.iterdir()), [note])
                self.assertEqual(note.read_bytes(), b"original")

    def test_template_like_sample_text_survives_render_and_lint(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        sample = "中文ABC\n{{NOTES}}\n## 输出格式\n"
        spec["statement"]["samples"][0]["input"] = sample
        cfg = self.root / "example.json"
        cfg.write_text(json.dumps(spec), encoding="utf-8")
        self.assertEqual(self.scaffold(spec=cfg).returncode, 0)
        text = self.package / "problem.md"
        self.assertIn(sample, text.read_text(encoding="utf-8"))
        proc = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/lint_statement.py"),
                               str(text), "--strict"], capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_example_answers_by_exhaustive_search(self):
        for sample in json.loads(EXAMPLE.read_text(encoding="utf-8"))["statement"]["samples"]:
            n, text = sample["input"].split()
            self.assertEqual(len(text), 2 * int(n))
            count = 0
            for red in itertools.product([False, True], repeat=len(text)):
                left = [x for x, r in zip(text, red) if r]
                right = [x for x, r in zip(text, red) if not r]
                count += left == right[::-1]
            self.assertEqual(count, int(sample["output"]))
