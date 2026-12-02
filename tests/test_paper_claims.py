import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("paper_check_claims", ROOT / "paper" / "check_claims.py")
check_claims = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_claims)


class TestPaperEvidenceManifest(unittest.TestCase):
    def test_current_source_matches_checked_in_manifest(self):
        manifest = check_claims.load_manifest()
        _matches, missing, unexpected, mismatched = check_claims.compare_source_manifest(ROOT, manifest)
        self.assertEqual(missing, [])
        self.assertEqual(unexpected, [])
        self.assertEqual(mismatched, [])

    def test_load_manifest_rejects_non_object_and_wrong_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.json"
            path.write_text("[]\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                check_claims.load_manifest(path)

            path.write_text(json.dumps({
                "version": check_claims.MANIFEST_VERSION,
                "snapshot": "wrong-snapshot",
                "files": {"pyproject.toml": "0" * 64},
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                check_claims.load_manifest(path)

            path.write_text(json.dumps({
                "version": True,
                "snapshot": check_claims.MANIFEST_SNAPSHOT,
                "files": {"pyproject.toml": "0" * 64},
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                check_claims.load_manifest(path)

            path.write_text(json.dumps({
                "version": check_claims.MANIFEST_VERSION,
                "snapshot": check_claims.MANIFEST_SNAPSHOT,
                "files": {},
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                check_claims.load_manifest(path)

    def test_missing_pyproject_is_structured_not_a_hashing_exception(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "nakedagent"
            package.mkdir()
            (package / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
            manifest = {"files": {"pyproject.toml": "0" * 64}}
            _matches, missing, unexpected, mismatched = check_claims.compare_source_manifest(root, manifest)
            self.assertEqual(missing, ["pyproject.toml"])
            self.assertEqual(unexpected, ["nakedagent/a.py"])
            self.assertEqual(mismatched, [])

    def test_main_reports_structured_manifest_sets_and_budget_predicates(self):
        output = io.StringIO()
        with redirect_stdout(output):
            status = check_claims.main([])
        report = json.loads(output.getvalue())
        self.assertEqual(status, 0)
        self.assertEqual(report["missing"], [])
        self.assertEqual(report["unexpected"], [])
        self.assertEqual(report["mismatched"], [])
        self.assertTrue(report["checks"]["budget_2_step_count_terminal"])
        self.assertTrue(report["checks"]["budget_3_step_count_terminal"])

    def test_source_drift_returns_structured_json_before_runtime_import_or_parse(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "nakedagent"
            package.mkdir()
            (package / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
            paper = root / "paper"
            paper.mkdir()
            checker = paper / "check_claims.py"
            checker.write_text((ROOT / "paper" / "check_claims.py").read_text(encoding="utf-8"), encoding="utf-8")
            manifest = check_claims.build_manifest(root)
            (paper / "evidence-manifest-v0.2.0.json").write_text(json.dumps(manifest), encoding="utf-8")

            (package / "a.py").write_text("def broken(:\n", encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(checker)],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )

            self.assertEqual(completed.returncode, 1, completed.stderr)
            report = json.loads(completed.stdout)
            self.assertEqual(report["mismatched"], ["nakedagent/a.py"])
            self.assertEqual(report["checks"], {})
            self.assertIn("source differs from evidence manifest", report["failures"][0])

    def test_compare_detects_mismatch_and_unexpected_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "nakedagent"
            package.mkdir()
            (package / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
            manifest = check_claims.build_manifest(root)

            (package / "a.py").write_text("VALUE = 2\n", encoding="utf-8")
            (package / "new.py").write_text("NEW = True\n", encoding="utf-8")
            subpackage = package / "subpackage"
            subpackage.mkdir()
            (subpackage / "injected.py").write_text("INJECTED = True\n", encoding="utf-8")
            _matches, missing, unexpected, mismatched = check_claims.compare_source_manifest(root, manifest)

            self.assertEqual(missing, [])
            self.assertEqual(unexpected, ["nakedagent/new.py", "nakedagent/subpackage/injected.py"])
            self.assertEqual(mismatched, ["nakedagent/a.py"])

    def test_manifest_writer_is_deterministic(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "nakedagent"
            package.mkdir()
            (package / "a.py").write_text("VALUE = 1\r\n", encoding="utf-8", newline="")
            (root / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
            first = root / "first.json"
            second = root / "second.json"
            check_claims.write_manifest(first, root)
            check_claims.write_manifest(second, root)
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_checker_has_no_git_object_dependency(self):
        source = (ROOT / "paper" / "check_claims.py").read_text(encoding="utf-8")
        self.assertNotIn("git show", source)
        self.assertNotIn("subprocess", source)


if __name__ == "__main__":
    unittest.main()
